import os
import platform
import logging
from glob import glob
from pathlib import Path

from tqdm import tqdm
from matplotlib import pyplot as plt
import pandas as pd
import pydicom as dcm
from pydicom import FileDataset
import numpy as np

from models.eye import Eye, EyeSide
from models.slice import Slice
from common.utils import process_dicom_images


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
                    "Group": Path(img_path).parts[4],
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

    def process(self, show=False) -> tuple[Eye | None, Eye | None] | None:
        green_images, green_image_paths = process_dicom_images(self.path)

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
