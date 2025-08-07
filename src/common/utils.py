import math
import logging

import cv2
import numpy as np
import pydicom
from pydicom import FileDataset
import SimpleITK as sitk
from matplotlib import pyplot as plt

from models.eye import Eye, EyeSide
from common.segmentation import sam_segment_manual_point
from models.core import get_core


def get_img_arr(path):
    image = sitk.ReadImage(path)
    img_arr = sitk.GetArrayFromImage(image)[0]
    return img_arr


def apply_window_level(image, window_width=400, window_level=20):
    min_val = window_level - (window_width / 2)
    max_val = window_level + (window_width / 2)

    windowed_image = np.clip(image, min_val, max_val)

    windowed_image = ((windowed_image - min_val) / (max_val - min_val)) * 255.0
    windowed_image = windowed_image.astype(np.uint8)

    return windowed_image


def regular_threshold(img):
    blurred = cv2.GaussianBlur(img, (5, 5), 0)
    _, thresholded = cv2.threshold(blurred, 250, 255, cv2.THRESH_BINARY)
    return thresholded


def canny_threshold(img):
    blurred = cv2.GaussianBlur(img, (5, 5), 0)
    edges = cv2.Canny(blurred, 250, 255)

    kernel = np.ones((5, 5), np.uint8)
    img = cv2.dilate(edges, kernel, iterations=1)
    return img


def top_most_contour(contours):
    top_point = np.array([1000, 1000])
    for cont in contours:
        for pt in cont.squeeze(1):
            if pt[1] < top_point[1]:
                top_point = pt
    return tuple(top_point)


def left_most_contour(contours, tp_pt):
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


def right_most_contour(contours, tp_pt):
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


def find_zygomatic_tips(contours, image=None, tolerance=25, visualize=True):
    # Step 1: Find the top of the head
    top_point = top_most_contour(contours)

    # Step 2: Get rough zygomatic estimates using your original logic
    rough_left = left_most_contour(contours, top_point)
    rough_right = right_most_contour(contours, top_point)

    # Step 3: Get all points
    all_points = np.concatenate([c.squeeze(1) for c in contours], axis=0)

    # Step 4: Filter by ±tolerance window around the rough x values
    left_candidates = all_points[np.abs(all_points[:, 0] - rough_left[0]) <= tolerance]
    right_candidates = all_points[
        np.abs(all_points[:, 0] - rough_right[0]) <= tolerance
    ]

    # If empty fallback (unlikely)
    if len(left_candidates) == 0:
        left_candidates = np.array([rough_left])
    if len(right_candidates) == 0:
        right_candidates = np.array([rough_right])

    # Step 5: From those, pick the lowest point (max y)
    refined_left = left_candidates[np.argmin(left_candidates[:, 1])]
    refined_right = right_candidates[np.argmin(right_candidates[:, 1])]

    # Optional visualization
    if image is not None and visualize:
        for pt in left_candidates:
            cv2.circle(image, tuple(pt.astype(int)), 2, (0, 255, 255), -1)
        for pt in right_candidates:
            cv2.circle(image, tuple(pt.astype(int)), 2, (0, 255, 255), -1)
        cv2.circle(image, tuple(refined_left.astype(int)), 5, (0, 0, 250), -1)
        cv2.circle(image, tuple(refined_right.astype(int)), 5, (0, 0, 250), -1)
        plt.imshow(image)
        plt.axis("off")
        plt.title("Refined Zygomatic Tips")
        plt.show()

    return tuple(refined_left.astype(int)), tuple(refined_right.astype(int))


def mark_bones(bone_thresh, src, color, verbose=False, bone=None):
    eval_dict = {}

    # Find contours
    contours, _ = cv2.findContours(
        bone_thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    if len(src.shape) == 2:
        src_rgb = cv2.cvtColor(src, cv2.COLOR_GRAY2RGB)
    else:
        src_rgb = src

    if len(contours) == 0:
        return src_rgb, {}

    # Assume the topmost, leftmost, and rightmost pieces have unique positions
    top_point = top_most_contour(contours) if bone is None else bone
    left_point, right_point = find_zygomatic_tips(
        contours, image=src_rgb, tolerance=25, visualize=False
    )

    eval_dict["points"] = (top_point, left_point, right_point)

    colors = {"green": (0, 255, 0), "red": (255, 0, 0), "blue": (0, 0, 255)}

    # Draw lines from the top center to left and right centers
    if top_point and left_point:
        cv2.line(src_rgb, top_point, left_point, colors[color], 2)

    if top_point and right_point:
        cv2.line(src_rgb, top_point, right_point, colors[color], 2)

    if right_point and left_point:
        cv2.line(src_rgb, left_point, right_point, colors[color], 2)

    # Calculate lengths of the lines
    def calculate_distance(pt1, pt2):
        return math.sqrt((pt1[0] - pt2[0]) ** 2 + (pt1[1] - pt2[1]) ** 2)

    if top_point and left_point and right_point:
        eval_dict["length_left"] = calculate_distance(top_point, left_point)
        eval_dict["length_right"] = calculate_distance(top_point, right_point)
        eval_dict["ratio"] = (
            eval_dict["length_left"] / eval_dict["length_right"]
            if eval_dict["length_right"] != 0
            else float("inf")
        )

        # Calculate angle between the lines
        vector_left = (left_point[0] - top_point[0], left_point[1] - top_point[1])
        vector_right = (right_point[0] - top_point[0], right_point[1] - top_point[1])

        dot_product = (vector_left[0] * vector_right[0]) + (
            vector_left[1] * vector_right[1]
        )
        magnitude_left = math.sqrt(vector_left[0] ** 2 + vector_left[1] ** 2)
        magnitude_right = math.sqrt(vector_right[0] ** 2 + vector_right[1] ** 2)

        #         if magnitude_left != 0 and magnitude_right != 0:
        #             cos_angle = dot_product / (magnitude_left * magnitude_right)
        #             eval_dict['angle'] = math.degrees(math.acos(cos_angle))
        #         else:
        #             angle = 0.0
        if verbose:
            logging.info(f"{'-' * 10} {color} {'-' * 10}")
            logging.info(f"Length of left leg: {eval_dict['length_left']:0.2f}")
            logging.info(f"Length of right leg: {eval_dict['length_right']:0.2f}")
            logging.info(f"Ratio of lengths (left/right): {eval_dict['ratio']:0.2f}")
    #             logging.info(f"Angle between the legs: {eval_dict['angle']:0.2f}\n")

    return src_rgb, eval_dict


def calculate_triangle_area(pt1, pt2, pt3):
    x1, y1 = pt1
    x2, y2 = pt2
    x3, y3 = pt3

    area = 0.5 * abs(x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    return area


def ratio_is_fine(ratio):
    return ratio > 0.8 and ratio < 1.2


def good_slice(eval_dict_regular, eval_dict_canny):
    ok = False
    area_ratio = calculate_triangle_area(
        *eval_dict_regular["points"]
    ) / calculate_triangle_area(*eval_dict_canny["points"])
    if ratio_is_fine(eval_dict_regular["ratio"]) and ratio_is_fine(
        eval_dict_canny["ratio"]
    ):
        ok = area_ratio >= 1.2

    return ok, area_ratio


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


def filter_eye_region(regular_dict, canny_dict, img):
    bone_mask = regular_threshold(img)
    bone_mask = cv2.bitwise_not(bone_mask)

    left_bone = regular_dict["points"][1]  # Left bone tip
    right_bone = regular_dict["points"][2]  # Right bone tip
    nose_tip = canny_dict["points"][0]  # Nose tip

    # Calculate height between nose tip and right bone
    y_distance = abs(nose_tip[1] - right_bone[1])

    # Adjust fourth point (move it higher than right bone tip)
    fourth_point = (nose_tip[0], right_bone[1] + int(y_distance * 0.75))

    # Define rectangle coordinates
    x_min = min(left_bone[0], right_bone[0])
    x_max = max(left_bone[0], right_bone[0])
    y_min = min(nose_tip[1], fourth_point[1])
    y_max = max(nose_tip[1], fourth_point[1])

    # Create mask and draw rectangle
    mask = np.zeros_like(img, dtype=np.uint8)
    cv2.rectangle(mask, (x_min, y_min), (x_max, y_max), 255, thickness=-1)

    # Apply mask to the original image
    masked_img = cv2.bitwise_and(img, mask) * bone_mask

    return masked_img


def adaptive_threshold(img):
    blurred = cv2.GaussianBlur(img, (7, 7), 0)
    th = cv2.adaptiveThreshold(
        img, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )

    return th


def detect_circles(gray, img):
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    src = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)

    rows = gray.shape[0]
    circles = cv2.HoughCircles(
        gray,
        cv2.HOUGH_GRADIENT,
        1,
        rows / 4,
        param1=50,
        param2=30,
        minRadius=20,
        maxRadius=50,
    )

    if circles is not None:
        circles = np.uint16(np.around(circles))
        for c in circles[0, :]:
            center_x, center_y, radius = c
            center = (center_x, center_y)
            cv2.circle(src, center, 1, (0, 100, 100), 3)  # center
            cv2.circle(src, center, radius, (255, 0, 255), 3)  # outline

        logging.info(f"Number of circles: {len(circles[0, :])}")
    return src, circles


def order_left_right_eyes(circles):
    first_circle_x = int(circles[0, 0, 0])
    second_circle_x = int(circles[0, 1, 0])

    if first_circle_x > second_circle_x:
        # It must change
        tmp = circles[0, 0].copy()
        circles[0, 0] = circles[0, 1]
        circles[0, 1] = tmp

    return circles


def largest_connected_component_mask(mask):
    # Find connected components
    num_labels, labels_im = cv2.connectedComponents(mask.astype(np.uint8))

    # Variable to track the largest component
    largest_component_size = 0
    largest_component_label = 0

    # Loop through each component
    for label in range(1, num_labels):  # Start from 1 to skip the background
        # Create a mask for the current component
        component_mask = (labels_im == label).astype(np.uint8)

        # Calculate the size of the component
        component_size = np.sum(component_mask)

        # Check if this component is the largest found so far
        if component_size > largest_component_size:
            largest_component_size = component_size
            largest_component_label = label

    # Create a mask for the largest component
    if largest_component_label > 0:
        return labels_im == largest_component_label

    return mask


def check_circles(eye_region, circles):
    if circles is None or len(circles[0]) == 0:
        # No circles detected
        return []
    img_height, img_width = eye_region.shape[:2]
    eyes = []
    for circle in circles[0]:
        input_point = np.array([[circle[0], circle[1]]])
        input_label = np.array([1])
        masks, confidences = sam_segment_manual_point(
            eye_region, input_point, input_label
        )
        for i, mask in enumerate(masks):
            masks[i] = largest_connected_component_mask(mask)

        eyes.append(
            Eye(
                circle,
                masks,
                confidences,
                EyeSide.RIGHT if circle[0] < img_width / 2 else EyeSide.LEFT,
            )
        )

    return eyes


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


def get_pixel_spacing(file_paths):
    ds: FileDataset = pydicom.dcmread(file_paths[0])

    # Check if Pixel Spacing attribute is available
    if "PixelSpacing" not in ds:
        raise ValueError(
            "Pixel Spacing information is not available in the DICOM file."
        )

    # Get pixel spacing (row spacing, column spacing) in mm
    return ds.PixelSpacing


def eye_with_most_area(eyes: list[Eye], side: EyeSide):
    max_area = 0
    max_area_eye = None
    for eye in eyes:
        if eye.eye_side == side and eye.is_circle:
            if max_area < eye.mask_area:
                max_area = eye.mask_area
                max_area_eye = eye
    return max_area_eye
