import platform
import os

import SimpleITK as sitk
import numpy as np

os_name = platform.system()


def get_largest_dicom_series(directory):
    reader = sitk.ImageSeriesReader()
    series_IDs = reader.GetGDCMSeriesIDs(directory)
    if not series_IDs:
        raise ValueError(f"No DICOM series found in {directory}")

    # Get the series with the most slices
    largest_series = max(
        series_IDs,
        key=lambda sid: len(reader.GetGDCMSeriesFileNames(directory, sid)),
    )
    file_names = reader.GetGDCMSeriesFileNames(directory, largest_series)
    reader.SetFileNames(file_names)

    # Normalize paths if on Windows
    if os_name == "Windows":
        file_names = [os.path.normpath(path) for path in file_names]

    image = reader.Execute()
    image_array = sitk.GetArrayFromImage(image)
    return image, image_array, file_names


def convert_to_uint8(image_array):
    min_val = np.min(image_array)
    max_val = np.max(image_array)
    uint8_image_array = np.interp(image_array, (min_val, max_val), (0, 255)).astype(
        np.uint8
    )
    return uint8_image_array
