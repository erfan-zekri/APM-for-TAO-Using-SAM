import os
import platform
import logging
from glob import glob
from pathlib import Path
from collections import defaultdict

import cv2
from tqdm import tqdm
from matplotlib import pyplot as plt
import pydicom as dcm
from pydicom import FileDataset
import numpy as np

from models.eye import Eye, EyeSide
from models.slice import Slice
from models.core import get_core


class Case:
    def __init__(self, path) -> None:
        self.path = path
        self.all_paths = self._get_all_image_paths()
        self.group_name = Path(self.all_paths[0]).parts[-3]
        self.pixel_spacing = self._get_pixel_spacing(self.all_paths)
        self.slices = self._load_all_slices()

    def _get_all_image_paths(self):
        all_paths = glob(f"{self.path}/**/*.dcm", recursive=True)
        logging.info(f"All Images: {len(all_paths)}, Sample Path: {all_paths[0]}")

        return all_paths

    def _get_pixel_spacing(self, file_paths):
        ds: FileDataset = dcm.dcmread(file_paths[0])

        # Check if Pixel Spacing attribute is available
        if "PixelSpacing" not in ds:
            raise ValueError(
                "Pixel Spacing information is not available in the DICOM file."
            )

        # Get pixel spacing (row spacing, column spacing) in mm
        return ds.PixelSpacing

    def _load_all_slices(self):
        slices = [Slice(path) for path in tqdm(self.all_paths)]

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

    def _convert_to_uint8(self, image_array):
        min_val = np.min(image_array)
        max_val = np.max(image_array)
        uint8_image_array = np.interp(image_array, (min_val, max_val), (0, 255)).astype(
            np.uint8
        )
        return uint8_image_array

    def _ratio_is_fine(self, ratio):
        return ratio > 0.8 and ratio < 1.2

    def _find_longest_consecutive_green_sequence(self, ratios):
        max_length = 0
        max_start = 0
        current_length = 0
        current_start = 0

        for i, ratio in enumerate(ratios):
            if ratio is None or not np.isfinite(ratio):
                continue
            if self._ratio_is_fine(ratio):
                if current_length == 0:
                    current_start = i
                current_length += 1
            else:
                if current_length > max_length:
                    max_length = current_length
                    max_start = current_start
                current_length = 0

        if current_length > max_length:
            max_length = current_length
            max_start = current_start

        return max_start, max_length

    def _process_dicom_images(self):
        # series_paths = get_dicom_series_paths(folder_path)
        best_raw_series, best_series_file_names = get_core().correct_rotation(
            patient_img_path=self.path
        )

        if best_raw_series is None:
            logging.warning("No DICOM series found.")
            return [], []

        uint8_series = self._convert_to_uint8(best_raw_series)

        ratios = []
        images = []
        valid_image_paths = []  # List to store paths of valid slices

        for slice_index in range(uint8_series.shape[0]):
            uint8_image = uint8_series[slice_index]
            raw_image = best_raw_series[slice_index]
            file_name = best_series_file_names[slice_index]
            slice = Slice(file_name)
            overlay_image = slice.calculate_ratio(uint8_image, raw_image)

            if slice.ratio is not None:
                ratios.append(slice.ratio)
                images.append(overlay_image)
                valid_image_paths.append(
                    best_series_file_names[slice_index]
                )  # Store the path if ratio is valid

                logging.info(f"Slice {slice_index}: Calculated ratio: {slice.ratio}")
            else:
                ratios.append(None)
                images.append(None)

        start, length = self._find_longest_consecutive_green_sequence(ratios)

        if length > 0:
            logging.info(
                f"Longest consecutive green sequence starts at index {start} with length {length}."
            )
            green_images = images[start : start + length]
            green_image_paths = valid_image_paths[
                start : start + length
            ]  # Get paths of the green images
            return (
                green_images,
                green_image_paths,
            )  # Return both green images and their paths
        else:
            logging.warning("No consecutive green sequences found.")
            return [], []

    def process(self, show=False) -> tuple[Eye | None, Eye | None] | None:
        green_images, green_image_paths = self._process_dicom_images()

        if not green_images:
            logging.warning("No green images to display.")
            return

        # Normalize paths if on Windows
        os_name = platform.system()
        if os_name == "Windows":
            green_image_paths = [os.path.normpath(path) for path in green_image_paths]
            for slice in self.slices:
                slice.img_path = os.path.normpath(slice.img_path)

        # Filter slices
        selected_slices: list[Slice] = [
            slice for slice in self.slices if slice.img_path in green_image_paths
        ]

        slides_count = len(selected_slices)
        all_eyes = []
        for slice in tqdm(
            selected_slices, desc="Processing Slices", total=slides_count
        ):
            try:
                eyes, _ = slice.process(
                    400, 20, self.pixel_spacing, show, self.group_name
                )
                all_eyes.extend(eyes)
                if show:
                    plt.waitforbuttonpress()
                    plt.close()
            except Exception as e:
                logging.error(f"Failed to process slide {i}: {e}")

        best_left_eye = self._eye_with_most_area(all_eyes, EyeSide.LEFT)
        best_right_eye = self._eye_with_most_area(all_eyes, EyeSide.RIGHT)

        return best_left_eye, best_right_eye
