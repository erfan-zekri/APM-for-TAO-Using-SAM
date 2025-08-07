import logging

import cv2
import numpy as np
import SimpleITK as sitk


def base_point(nose_tip, left_bone, right_bone):
    x_base = (left_bone[0] + right_bone[0]) // 2
    y_base = left_bone[1] + right_bone[1] - nose_tip[1] + 30

    return (x_base, y_base)


def get_left_link(left_eye, left_bone):
    x_link = left_eye[0]
    y_link = 2 * left_bone[1] - left_eye[1]
    return (x_link, y_link)


def get_right_link(right_eye, right_bone):
    x_link = right_eye[0]
    y_link = 2 * right_bone[1] - right_eye[1]
    return (x_link, y_link)


def adaptive_threshold(img):
    blurred = cv2.GaussianBlur(img, (7, 7), 0)
    th = cv2.adaptiveThreshold(
        img, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )

    return th


def order_left_right_eyes(circles):
    first_circle_x = int(circles[0, 0, 0])
    second_circle_x = int(circles[0, 1, 0])

    if first_circle_x > second_circle_x:
        # It must change
        tmp = circles[0, 0].copy()
        circles[0, 0] = circles[0, 1]
        circles[0, 1] = tmp

    return circles


def set_raw_bone_window_threshold(image, lower_threshold=200, upper_threshold=2000):
    # Create a new int32 array for the thresholded image
    thresh_image = np.zeros_like(image, dtype=np.uint8)

    # Apply the thresholding
    thresh_image[(image >= lower_threshold) & (image <= upper_threshold)] = 255

    return thresh_image


def get_dicom_series_paths(folder_path):
    series_ids = sitk.ImageSeriesReader.GetGDCMSeriesIDs(folder_path)
    series_paths = []
    for series_id in series_ids:
        series_file_names = sitk.ImageSeriesReader.GetGDCMSeriesFileNames(
            folder_path, series_id
        )
        series_paths.append(series_file_names)
    return series_paths


def load_dicom_series(file_names):
    reader = sitk.ImageSeriesReader()
    reader.SetFileNames(file_names)
    image = reader.Execute()
    image_array = sitk.GetArrayFromImage(image)
    return image_array


def find_series_with_most_slices(series_paths):
    max_slices = 0
    best_series = None
    best_series_file_names = None  # To store file paths of the best series
    for file_names in series_paths:
        image_array = load_dicom_series(file_names)
        num_slices = image_array.shape[0]
        if num_slices > max_slices:
            max_slices = num_slices
            best_series = image_array
            best_series_file_names = file_names
    return (
        best_series,
        best_series_file_names,
    )
