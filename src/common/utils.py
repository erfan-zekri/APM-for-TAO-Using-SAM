import logging

import cv2
import numpy as np
import SimpleITK as sitk

from models.core import get_core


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


def find_longest_consecutive_green_sequence(ratios):
    max_length = 0
    max_start = 0
    current_length = 0
    current_start = 0

    for i, ratio in enumerate(ratios):
        if ratio is None or not np.isfinite(ratio):
            continue
        if ratio_is_fine(ratio):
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


def set_bone_window_threshold(image, lower_threshold=200, upper_threshold=2000):
    _, thresh_image = cv2.threshold(
        image, lower_threshold, upper_threshold, cv2.THRESH_BINARY
    )
    return thresh_image


def set_raw_bone_window_threshold(image, lower_threshold=200, upper_threshold=2000):
    # Create a new int32 array for the thresholded image
    thresh_image = np.zeros_like(image, dtype=np.uint8)

    # Apply the thresholding
    thresh_image[(image >= lower_threshold) & (image <= upper_threshold)] = 255

    return thresh_image


def find_contours(thresholded_image):
    contours, _ = cv2.findContours(
        thresholded_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    return contours


def calculate_line_ratio(p1, p2, p3):
    length1 = np.linalg.norm(np.array(p1) - np.array(p2))
    length2 = np.linalg.norm(np.array(p2) - np.array(p3))
    if length2 == 0:
        return float("inf")
    return length1 / length2


def process_image(image, raw_image):
    if len(image.shape) == 2:
        gray_image = image
    else:
        gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    windowed = np.clip(raw_image, 170, 1000)
    windowed_unit8 = convert_to_uint8(windowed)
    thresholded_image = set_bone_window_threshold(windowed_unit8)
    contours = find_contours(thresholded_image)

    if not contours:
        logging.warning("No contours found")
        return None, gray_image, thresholded_image, gray_image

    top_point = top_most_contour(contours)
    right_point = right_most_contour(contours, top_point)
    left_point = left_most_contour(contours, top_point)

    ratio = calculate_line_ratio(left_point, top_point, right_point)

    overlay_image = cv2.cvtColor(gray_image, cv2.COLOR_GRAY2BGR)
    cv2.line(overlay_image, left_point, top_point, (255, 0, 0), 2)
    cv2.line(overlay_image, top_point, right_point, (255, 0, 0), 2)
    cv2.line(overlay_image, left_point, right_point, (255, 0, 0), 2)

    for point in [left_point, top_point, right_point]:
        cv2.circle(overlay_image, point, 5, (0, 255, 0), -1)

    status_text = f"Ratio: {ratio:.2f}"
    if ratio_is_fine(ratio):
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


def convert_to_uint8(image_array):
    min_val = np.min(image_array)
    max_val = np.max(image_array)
    uint8_image_array = np.interp(image_array, (min_val, max_val), (0, 255)).astype(
        np.uint8
    )
    return uint8_image_array


def process_dicom_images(folder_path):
    # series_paths = get_dicom_series_paths(folder_path)
    best_raw_series, best_series_file_names = get_core().correct_rotation(
        patient_img_path=folder_path
    )

    if best_raw_series is None:
        logging.warning("No DICOM series found.")
        return [], []

    uint8_series = convert_to_uint8(best_raw_series)

    ratios = []
    images = []
    valid_image_paths = []  # List to store paths of valid slices

    for slice_index in range(uint8_series.shape[0]):
        uint8_image = uint8_series[slice_index]
        raw_image = best_raw_series[slice_index]
        ratio, original_image, thresholded_image, overlay_image = process_image(
            uint8_image, raw_image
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

    start, length = find_longest_consecutive_green_sequence(ratios)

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
