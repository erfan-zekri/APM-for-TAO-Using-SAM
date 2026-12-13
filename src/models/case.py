import os
import logging
from glob import glob
from pathlib import Path
from collections import defaultdict
import gc
from typing import Tuple, Union

from tqdm import tqdm
from matplotlib import pyplot as plt
import numpy as np

from config.schema import RunConfig
from models.eye import Eye, EyeSide
from models.rotation_correction import RotationCorrection
from models.slice import Slice
from utils.dicom_utils import convert_to_uint8, get_largest_dicom_series


class Case:
    def __init__(
        self,
        path: str,
        group_name: str,
        name: str,
        rotation_correction: Union[RotationCorrection, None] = None,
        config: RunConfig | None = None,
    ) -> None:
        self.config: RunConfig = config or RunConfig()
        self.path: str = path
        self.all_slices_path = self._get_all_image_paths()
        self.group_name = group_name
        self.name = name
        self.slices: list[Slice] = self._load_all_slices()
        self.pixel_spacing = self._get_pixel_spacing()
        self.rotation_correction = rotation_correction
        self.selected_slice_numbers: Union[list[int], None] = []

    def __del__(self):
        # Best-effort cleanup on garbage collection. Avoid raising exceptions here.
        try:
            self.close()
        except Exception:
            pass

    def _get_all_image_paths(self):
        all_paths = glob(f"{self.path}/**/*.dcm", recursive=True)
        logging.info(f"All Images: {len(all_paths)}, Sample Path: {all_paths[0]}")

        return all_paths

    def _get_pixel_spacing(self):
        # Check if Pixel Spacing attribute is available
        if "PixelSpacing" not in self.slices[0].dc:
            raise ValueError(
                "Pixel Spacing information is not available in the DICOM file."
            )

        # Get pixel spacing (row spacing, column spacing) in mm
        return self.slices[0].dc.PixelSpacing

    def _load_all_slices(self):
        slices = [
            Slice(
                path,
                preprocessing_config=self.config.preprocessing,
                slice_filtering_config=self.config.slice_filtering,
                circle_detection_config=self.config.circle_detection,
                segmentation_config=self.config.segmentation,
                classification_config=self.config.classification,
                apply_correction=self.config.run.apply_correction,
            )
            for path in tqdm(self.all_slices_path)
        ]

        # Group by (Patient ID, Series Number, View)
        groups = defaultdict(list)
        for s in slices:
            key = (s.patient_id, s.series_number, s.img_view)
            groups[key].append(s)

        # Filter groups with more than one slice and sort each group
        filtered_slices = []
        for group in groups.values():
            if len(group) > 1:
                sorted_group = sorted(group, key=lambda s: s.instance_number)
                filtered_slices.extend(sorted_group)

        # Final sort like the original .sort_values
        filtered_slices = sorted(
            filtered_slices,
            key=lambda s: (
                s.patient_id,
                s.series_number,
                s.img_view,
                s.instance_number,
            ),
        )

        return filtered_slices

    def _eye_with_most_area(self, eyes: list[Eye], side: EyeSide):
        max_area = 0
        max_area_eye = None
        for eye in eyes:
            if eye.eye_side == side and eye.is_circle:
                if max_area < eye.mask_area:
                    max_area = eye.mask_area
                    max_area_eye = eye
        return max_area_eye

    def _top_k_eyes_sorted_by_area(self, eyes: list[Eye], side: EyeSide, k: int):
        filtered_eyes = [eye for eye in eyes if eye.eye_side == side and eye.is_circle]
        return sorted(filtered_eyes, key=lambda e: e.mask_area, reverse=True)[:k]

    def _find_longest_consecutive_green_sequence(self, slices: list[Slice]):
        max_length = 0
        max_start = 0
        current_length = 0
        current_start = None
        bad_count = 0
        num_of_acceptable_bad = (
            self.config.slice_filtering.acceptable_bad_slices_in_streak
        )

        for i, slice in enumerate(slices):
            if slice.ratio is None or not np.isfinite(slice.ratio):
                continue
            if slice.ratio_is_fine:
                if current_length == 0:
                    current_start = i
                current_length += 1
                bad_count = 0
            else:
                bad_count += 1
                if bad_count <= num_of_acceptable_bad:
                    # tolerate the first bad slice
                    if current_length == 0:
                        # don’t let the first slice of the streak be bad
                        bad_count = 0
                    else:
                        current_length += 1
                else:
                    # 2nd bad slice → streak ends
                    if current_length > max_length:
                        max_length = current_length
                        max_start = current_start
                    current_length = 0
                    current_start = None
                    bad_count = 0  # reset tolerance after breaking

        # check last streak at the end
        if current_length > max_length:
            max_length = current_length
            max_start = current_start

        return max_start, max_length

    def _process_dicom_images(self):
        # series_paths = get_dicom_series_paths(folder_path)
        if self.rotation_correction:
            best_raw_series, best_series_file_names = self.rotation_correction.correct(
                patient_img_path=self.path,
                save=self.config.run.save_corrected,
            )
        else:
            _, best_raw_series, best_series_file_names = get_largest_dicom_series(
                self.path
            )

        best_uint8_series = convert_to_uint8(best_raw_series)

        if best_raw_series is None:
            logging.warning("No DICOM series found.")
            return [], []

        slices: list[Slice] = [
            slice for slice in self.slices if slice.img_path in best_series_file_names
        ]
        valid_slices: list[Slice] = []

        for slice_index, slice in enumerate(slices):
            if self.rotation_correction:
                slice.set_rotation_corrected_image(best_raw_series[slice_index])

            slice.calculate_ratio_and_overlay_image(
                best_uint8_series[slice_index], best_raw_series[slice_index]
            )

            if slice.ratio is not None:
                valid_slices.append(slice)  # Store the slice if ratio is valid
                logging.info(f"Slice {slice_index}: Calculated ratio: {slice.ratio}")

        start, length = self._find_longest_consecutive_green_sequence(valid_slices)

        if length > 0:
            logging.info(
                f"Longest consecutive green sequence starts at index {start} with length {length}."
            )
            green_slices = valid_slices[start : start + length]
            return green_slices
        else:
            logging.warning("No consecutive green sequences found.")
            return []

    def process(self, show=False) -> tuple[list[Eye], list[Eye]]:
        selected_slices: list[Slice] = self._process_dicom_images()

        if not selected_slices:
            logging.warning("No green images to display.")
            raise ValueError("No green images to display.")

        self.selected_slice_numbers = [
            int(slice.instance_number) for slice in selected_slices
        ]

        slides_count = len(selected_slices)
        all_eyes = []
        for slice in tqdm(
            selected_slices, desc="Processing Slices", total=slides_count
        ):
            try:
                eyes = slice.process(
                    self.config.preprocessing.window_width,
                    self.config.preprocessing.window_level,
                    self.pixel_spacing,
                    show,
                    self.group_name,
                )
                all_eyes.extend(eyes)
                if show:
                    plt.waitforbuttonpress()
                    plt.close()
            except Exception as e:
                logging.error(f"Failed to process slide: {e}")

        top_k = self.config.run.top_k_eyes
        left_eyes_sorted = self._top_k_eyes_sorted_by_area(
            all_eyes, EyeSide.LEFT, top_k
        )
        right_eyes_sorted = self._top_k_eyes_sorted_by_area(
            all_eyes, EyeSide.RIGHT, top_k
        )

        for e in all_eyes:
            if e in left_eyes_sorted or e in right_eyes_sorted:
                continue
            try:
                e.close()
            except Exception:
                pass

        # Optionally also free the list container
        all_eyes = None

        return left_eyes_sorted, right_eyes_sorted

    def best_eye(self, eyes: list[Eye]) -> Tuple[int | None, Eye | None]:
        if not eyes:
            return None, None

        return 0, eyes[0]

        # return min(enumerate(eyes), key=lambda e: e[1].mm_distance)

    def save_results(
        self,
        left_eyes_sorted: list[Eye],
        right_eyes_sorted: list[Eye],
        best_left_eye_idx: int,
        best_right_eye_idx: int,
        results_path,
    ):
        metadata_file = (
            Path(results_path) / self.group_name / self.name / "metadata.txt"
        )
        metadata_file.parent.mkdir(parents=True, exist_ok=True)

        selected_slices_str = (
            ", ".join(str(s) for s in self.selected_slice_numbers)
            if self.selected_slice_numbers
            else ""
        )
        metadata_lines = [f"SELECTED SLICES: {selected_slices_str}\n\nLEFT EYE\n"]

        best_left_slice = (
            left_eyes_sorted[best_left_eye_idx].slice_number
            if best_left_eye_idx is not None
            and 0 <= best_left_eye_idx < len(left_eyes_sorted)
            and left_eyes_sorted[best_left_eye_idx].slice_number is not None
            else "None"
        )
        metadata_lines.append(f"Best Slice: {best_left_slice}\n")

        left_eye_result_path = ""
        for idx, e in enumerate(left_eyes_sorted):
            eye_result_path = os.path.join(
                results_path,
                self.group_name,
                self.name,
                f"Left_{idx}.png",
            )
            e.save_image(eye_result_path)
            metadata_lines.append(f"{idx} (Slice {e.slice_number}): {e.circle_score}\n")

            if idx == best_left_eye_idx:  # Best left eye
                left_eye_result_path = eye_result_path

            e.close()
            del e

        # Right Eye
        metadata_lines.append("\nRIGHT EYE\n")
        best_right_slice = (
            right_eyes_sorted[best_right_eye_idx].slice_number
            if best_right_eye_idx is not None
            and 0 <= best_right_eye_idx < len(right_eyes_sorted)
            and right_eyes_sorted[best_right_eye_idx].slice_number is not None
            else "None"
        )
        metadata_lines.append(f"Best Slice: {best_right_slice}\n")

        right_eye_result_path = ""
        for idx, e in enumerate(right_eyes_sorted):
            eye_result_path = os.path.join(
                results_path,
                self.group_name,
                self.name,
                f"Right_{idx}.png",
            )
            e.save_image(eye_result_path)
            metadata_lines.append(f"{idx} (Slice {e.slice_number}): {e.circle_score}\n")

            if idx == best_right_eye_idx:  # Best right eye
                right_eye_result_path = eye_result_path

            e.close()
            del e

        metadata_file.write_text("".join(metadata_lines))

        return (
            left_eye_result_path,
            right_eye_result_path,
        )

    def retrieve_best_eyes_info(
        self, left_eyes_sorted: list[Eye], right_eyes_sorted: list[Eye]
    ):
        best_left_eye_idx, best_left_eye = self.best_eye(left_eyes_sorted)
        best_right_eye_idx, best_right_eye = self.best_eye(right_eyes_sorted)

        return {
            "best_left_eye_index": best_left_eye_idx,
            "best_right_eye_index": best_right_eye_idx,
            "best_left_eye_mm_distance": best_left_eye.mm_distance
            if best_left_eye
            else "",
            "best_right_eye_mm_distance": best_right_eye.mm_distance
            if best_right_eye
            else "",
            "best_left_eye_pixel_distance": best_left_eye.pixel_distance
            if best_left_eye
            else "",
            "best_right_eye_pixel_distance": best_right_eye.pixel_distance
            if best_right_eye
            else "",
            "best_left_eye_is_proptosis_positive": (
                "True" if best_left_eye.is_proptosis_positive else "False"
            )
            if best_left_eye
            else "",
            "best_right_eye_is_proptosis_positive": (
                "True" if best_right_eye.is_proptosis_positive else "False"
            )
            if best_right_eye
            else "",
            "best_left_eye_slice_number": (
                best_left_eye.slice_number
                if best_left_eye and best_left_eye.slice_number is not None
                else ""
            ),
            "best_right_eye_slice_number": (
                best_right_eye.slice_number
                if best_right_eye and best_right_eye.slice_number is not None
                else ""
            ),
            "selected_slices": (
                ", ".join(str(s) for s in self.selected_slice_numbers)
                if self.selected_slice_numbers
                else ""
            ),
        }

    def close(self):
        """Explicit cleanup: close contained Slice objects and remove large references."""
        try:
            # If Slice has a close method, call it; otherwise attempt best-effort cleanup.
            for s in getattr(self, "slices", []) or []:
                try:
                    if hasattr(s, "close") and callable(s.close):
                        s.close()
                    else:
                        # drop references on common large attributes if present
                        for attr in (
                            "dc",
                            "img_view",
                            "overlay_image",
                            "rotation_corrected_image",
                        ):
                            if hasattr(s, attr):
                                try:
                                    setattr(s, attr, None)
                                except Exception:
                                    pass
                except Exception:
                    # isolate one failing slice from affecting others
                    pass

            # Clear container references
            self.slices = None
            self.all_slices_path = None
            self.pixel_spacing = None
            self.group_name = None
            self.name = None
            self.path = None
            self.selected_slice_numbers = None
        finally:
            # Hint to GC (optional)
            try:
                gc.collect()
            except Exception:
                pass
