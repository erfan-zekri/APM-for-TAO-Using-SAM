import os
import platform
import logging
from glob import glob
from pathlib import Path

import cv2
from tqdm import tqdm
from matplotlib import pyplot as plt
import pandas as pd
import pydicom as dcm
from pydicom import FileDataset
import numpy as np

from models.eye import Eye, EyeSide
from models.slice import Slice
from models.core import get_core


class Case:
    def __init__(self, path) -> None:
        self.path = path

        self.group_name = None
        self.pixel_spacing = None

    def _get_all_image_paths(self):
        all_paths = glob(f"{self.path}/**/*.dcm", recursive=True)
        logging.info(f"All Images: {len(all_paths)}, Sample Path: {all_paths[0]}")

        return all_paths

    def _get_orientation(self, dc):
        orientation = dc.get("ImageOrientationPatient", None)
        if orientation is None:
            return "Unknown"

        axial = [1, 0, 0, 0, 1, 0]
        coronal = [1, 0, 0, 0, 0, -1]
        sagittal = [0, 1, 0, 0, 0, -1]

        axial_similarity = np.dot(orientation, axial) / (
            np.linalg.norm(orientation) * np.linalg.norm(axial)
        )
        coronal_similarity = np.dot(orientation, coronal) / (
            np.linalg.norm(orientation) * np.linalg.norm(coronal)
        )
        sagittal_similarity = np.dot(orientation, sagittal) / (
            np.linalg.norm(orientation) * np.linalg.norm(sagittal)
        )

        if (
            max([axial_similarity, coronal_similarity, sagittal_similarity])
            == axial_similarity
        ):
            return "Axial"
        elif (
            max([axial_similarity, coronal_similarity, sagittal_similarity])
            == coronal_similarity
        ):
            return "Coronal"
        else:
            return "Sagittal"

    def _get_pixel_spacing(self, file_paths):
        ds: FileDataset = dcm.dcmread(file_paths[0])

        # Check if Pixel Spacing attribute is available
        if "PixelSpacing" not in ds:
            raise ValueError(
                "Pixel Spacing information is not available in the DICOM file."
            )

        # Get pixel spacing (row spacing, column spacing) in mm
        return ds.PixelSpacing

    def _load_all_images(self):
        all_paths = self._get_all_image_paths()
        self.pixel_spacing = self._get_pixel_spacing(all_paths)

        images_df = pd.DataFrame()
        for i, img_path in enumerate(tqdm(all_paths)):
            dc = dcm.dcmread(img_path)

            df_row = pd.DataFrame(
                {
                    # Some patients have multiple study records
                    "Patient ID": f"{dc.PatientID}_{dc.StudyInstanceUID}",
                    "Group": Path(img_path).parts[-3],
                    "Series Number": dc.SeriesNumber,
                    "View": self._get_orientation(dc),
                    "Instance Number": dc.InstanceNumber,
                    "Path": img_path,
                },
                index=[i],
            )

            images_df = pd.concat([images_df, df_row])

        grouped_df = (
            images_df.groupby(["Patient ID", "Series Number", "View"])
            .filter(lambda x: len(x) > 1)
            .sort_values(by=["Patient ID", "Series Number", "View", "Instance Number"])
        )
        sorted_df = grouped_df.reset_index(drop=True)
        sorted_df.head(10)

        return images_df, sorted_df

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

    def _set_bone_window_threshold(
        self, image, lower_threshold=200, upper_threshold=2000
    ):
        _, thresh_image = cv2.threshold(
            image, lower_threshold, upper_threshold, cv2.THRESH_BINARY
        )
        return thresh_image

    def _find_contours(self, thresholded_image):
        contours, _ = cv2.findContours(
            thresholded_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        return contours

    def _calculate_line_ratio(self, p1, p2, p3):
        length1 = np.linalg.norm(np.array(p1) - np.array(p2))
        length2 = np.linalg.norm(np.array(p2) - np.array(p3))
        if length2 == 0:
            return float("inf")
        return length1 / length2

    def _top_most_contour(self, contours):
        top_point = np.array([1000, 1000])
        for cont in contours:
            for pt in cont.squeeze(1):
                if pt[1] < top_point[1]:
                    top_point = pt
        return tuple(top_point)

    def _left_most_contour(self, contours, tp_pt):
        img_size = 512
        lt_pt = np.array([img_size, img_size])
        min_dist = np.sqrt(img_size**2 + img_size**2)
        for cont in contours:
            for pt in cont.squeeze(1):
                dist = np.sqrt((pt[0]) ** 2 + (pt[1]) ** 2)
                dist_tp = np.sqrt((tp_pt[0] - pt[0]) ** 2 + (tp_pt[1] - pt[1]) ** 2)
                if dist < min_dist and dist_tp > 100:
                    min_dist = dist
                    lt_pt = pt
        return tuple(lt_pt)

    def _right_most_contour(self, contours, tp_pt):
        img_size = 512
        rt_pt = np.array([img_size, img_size])
        min_dist = np.sqrt(img_size**2 + img_size**2)
        for cont in contours:
            for pt in cont.squeeze(1):
                dist = np.sqrt((img_size - pt[0]) ** 2 + (pt[1]) ** 2)
                dist_tp = np.sqrt((tp_pt[0] - pt[0]) ** 2 + (tp_pt[1] - pt[1]) ** 2)
                if dist < min_dist and dist_tp > 100:
                    min_dist = dist
                    rt_pt = pt
        return tuple(rt_pt)

    def _ratio_is_fine(self, ratio):
        return ratio > 0.8 and ratio < 1.2

    def _process_image(self, image, raw_image):
        if len(image.shape) == 2:
            gray_image = image
        else:
            gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        windowed = np.clip(raw_image, 170, 1000)
        windowed_unit8 = self._convert_to_uint8(windowed)
        thresholded_image = self._set_bone_window_threshold(windowed_unit8)
        contours = self._find_contours(thresholded_image)

        if not contours:
            logging.warning("No contours found")
            return None, gray_image, thresholded_image, gray_image

        top_point = self._top_most_contour(contours)
        right_point = self._right_most_contour(contours, top_point)
        left_point = self._left_most_contour(contours, top_point)

        ratio = self._calculate_line_ratio(left_point, top_point, right_point)

        overlay_image = cv2.cvtColor(gray_image, cv2.COLOR_GRAY2BGR)
        cv2.line(overlay_image, left_point, top_point, (255, 0, 0), 2)
        cv2.line(overlay_image, top_point, right_point, (255, 0, 0), 2)
        cv2.line(overlay_image, left_point, right_point, (255, 0, 0), 2)

        for point in [left_point, top_point, right_point]:
            cv2.circle(overlay_image, point, 5, (0, 255, 0), -1)

        status_text = f"Ratio: {ratio:.2f}"
        if self._ratio_is_fine(ratio):
            status_text += " (OK)"
            flag_color = (0, 255, 0)
        else:
            status_text += " (Not OK)"
            flag_color = (0, 0, 255)

        cv2.putText(
            overlay_image,
            status_text,
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            flag_color,
            2,
            cv2.LINE_AA,
        )

        return ratio, gray_image, thresholded_image, overlay_image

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
            ratio, original_image, thresholded_image, overlay_image = (
                self._process_image(uint8_image, raw_image)
            )

            if ratio is not None:
                ratios.append(ratio)
                images.append(overlay_image)
                valid_image_paths.append(
                    best_series_file_names[slice_index]
                )  # Store the path if ratio is valid

                logging.info(f"Slice {slice_index}: Calculated ratio: {ratio}")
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

        # Load images
        _, sorted_df = self._load_all_images()

        # Filter the dataframe to include only the rows where the 'Path' is in 'green_image_paths'
        os_name = platform.system()

        if os_name == "Windows":
            green_image_paths = [os.path.normpath(path) for path in green_image_paths]
            sorted_df["Path"] = [os.path.normpath(path) for path in sorted_df["Path"]]

        serie_df = sorted_df[sorted_df["Path"].isin(green_image_paths)]

        self.group_name = serie_df["Group"].iloc[0]
        slides_count = serie_df.shape[0]
        all_eyes = []
        for i in tqdm(range(slides_count)):
            try:
                slice_info = serie_df.iloc[i]
                slice = Slice(slice_info)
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
