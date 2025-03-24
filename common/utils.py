import math

import cv2
import numpy as np
import pydicom
from pydicom import FileDataset
import SimpleITK as sitk

from common.segmentation import mask_generator
from common.all_enums import EyeSide
from common.eye import Eye
from common.segmentation import sam_segment_manual_point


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
    _, th = cv2.threshold(blurred, 250, 255, cv2.THRESH_BINARY)
    return th


def canny_threshold(img):
    blurred = cv2.GaussianBlur(img, (5, 5), 0)
    edges = cv2.Canny(blurred, 250, 255)

    kernel = np.ones((5, 5), np.uint8)
    img = cv2.dilate(edges, kernel, iterations=1)
    return img


def top_most_contour(contours):
    top_cont = contours[0]
    top_point = np.array([1000, 1000])
    for cont in contours:
        for pt in cont.squeeze(1):
            if pt[1] < top_point[1]:
                top_cont = cont
                top_point = pt

    return tuple(top_point)


def left_most_contour(contours, tp_pt):
    img_size = 512
    lt_ct = contours[0]
    lt_pt = np.array([img_size, img_size])
    min_dist = np.sqrt(img_size**2 + img_size**2)
    for cont in contours:
        for pt in cont.squeeze(1):
            dist = np.sqrt((pt[0]) ** 2 + (pt[1]) ** 2)
            dist_tp = np.sqrt((tp_pt[0] - pt[0]) ** 2 + (tp_pt[1] - pt[1]) ** 2)
            if dist < min_dist and dist_tp > 100:
                min_dist = dist
                lt_ct = cont
                lt_pt = pt
    return tuple(lt_pt)


def right_most_contour(contours, tp_pt):
    img_size = 512
    rt_ct = contours[0]
    rt_pt = np.array([img_size, img_size])
    min_dist = np.sqrt(img_size**2 + img_size**2)
    for cont in contours:
        for pt in cont.squeeze(1):
            dist = np.sqrt((img_size - pt[0]) ** 2 + (pt[1]) ** 2)
            dist_tp = np.sqrt((tp_pt[0] - pt[0]) ** 2 + (tp_pt[1] - pt[1]) ** 2)
            if dist < min_dist and dist_tp > 100:
                min_dist = dist
                rt_ct = cont
                rt_pt = pt

    return tuple(rt_pt)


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
    left_point = left_most_contour(contours, top_point)
    right_point = right_most_contour(contours, top_point)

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
            print(f"{'-' * 10} {color} {'-' * 10}")
            print(f"Length of left leg: {eval_dict['length_left']:0.2f}")
            print(f"Length of right leg: {eval_dict['length_right']:0.2f}")
            print(f"Ratio of lengths (left/right): {eval_dict['ratio']:0.2f}")
    #             print(f"Angle between the legs: {eval_dict['angle']:0.2f}\n")

    return src_rgb, eval_dict


def calculate_triangle_area(pt1, pt2, pt3):
    x1, y1 = pt1
    x2, y2 = pt2
    x3, y3 = pt3

    area = 0.5 * abs(x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    return area


def ratio_is_fine(ratio):
    return ratio > 0.9 and ratio < 1.1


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

    left_bone = regular_dict["points"][1]
    left_eye = canny_dict["points"][1]
    nose_tip = canny_dict["points"][0]
    right_bone = regular_dict["points"][2]
    right_eye = canny_dict["points"][2]
    base = base_point(nose_tip, left_bone, right_bone)
    left_link = get_left_link(left_eye, left_bone)
    right_link = get_right_link(right_eye, right_bone)

    # Define the points of the polygon
    points = np.array(
        [
            left_eye,
            nose_tip,
            right_eye,
            right_bone,
            right_link,
            base,
            left_link,
            left_bone,
        ],
        dtype=np.int32,
    )

    # Create a mask image
    mask = np.zeros_like(img)

    # Fill the polygon
    cv2.fillPoly(mask, [points], 255)

    # Apply the mask to the original image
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

        print("Number of circles: ", len(circles[0, :]))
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


def preprocess_mask(mask):
    """
    Preprocess the mask to ensure it is a binary image with a single channel.

    Parameters:
    mask (numpy.ndarray): The original mask.

    Returns:
    numpy.ndarray: The processed mask ready for contour detection.
    """
    # Check the number of channels and dimensions
    if len(mask.shape) > 2:
        if mask.shape[0] > 1:
            # If the mask has multiple channels, take the first one or convert it to grayscale
            # mask = cv2.cvtColor(
            #     mask, cv2.COLOR_BGR2GRAY
            # )  # Alternatively, cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
            mask = mask[0]
        else:
            # If the mask is 3D but has a single channel (e.g., shape (height, width, 1)), squeeze the channel
            mask = np.squeeze(mask, axis=-1)

    # Ensure the mask is binary (0s and 255s)
    if mask.dtype != np.uint8:
        mask = mask.astype(np.uint8) * 255
        # mask = cv2.normalize(mask, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)

    _, binary_mask = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)

    return binary_mask


def is_circle(mask, threshold=0.9):
    mask = preprocess_mask(mask)  # Preprocess the mask before finding contours

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if len(contours) == 0:
        return False, 0.0

    cnt = max(contours, key=cv2.contourArea)
    contour_area = cv2.contourArea(cnt)
    (x, y), radius = cv2.minEnclosingCircle(cnt)
    circle_area = np.pi * (radius**2)
    circularity = contour_area / circle_area
    is_circle = circularity >= threshold

    return is_circle, circularity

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
        return (labels_im == largest_component_label)
    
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
        masks, confidences = sam_segment_manual_point(eye_region, input_point, input_label)
        # TODO: apply largest connected component on each generated mask
        for mask in masks:
            mask = largest_connected_component_mask(mask)
        is_circle_, _ = is_circle(masks, threshold=0.8)
        eye = Eye(
            circle,
            masks,
            confidences,
            EyeSide.RIGHT if circle[0] < img_width / 2 else EyeSide.LEFT,
            is_circle_,
        )

        eyes.append(eye)

    return eyes


def check_masks(mask1, mask2, threshold=0.9):
    is_circle1, _ = is_circle(mask1, threshold)
    is_circle2, _ = is_circle(mask2, threshold)

    return is_circle1, is_circle2


def find_longest_consecutive_green_sequence(ratios):
    max_length = 0
    max_start = 0
    current_length = 0
    current_start = 0

    for i, ratio in enumerate(ratios):
        if 0.88 <= ratio <= 1.1:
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

    thresholded_image = set_raw_bone_window_threshold(raw_image)
    contours = find_contours(thresholded_image)

    if not contours:
        print("No contours found")
        return None, gray_image, thresholded_image, gray_image

    top_point = top_most_contour(contours)
    right_point = right_most_contour(contours, top_point)
    left_point = left_most_contour(contours, top_point)

    overlay_image = cv2.cvtColor(gray_image, cv2.COLOR_GRAY2BGR)
    cv2.line(overlay_image, left_point, top_point, (255, 0, 0), 2)
    cv2.line(overlay_image, top_point, right_point, (255, 0, 0), 2)
    cv2.line(overlay_image, left_point, right_point, (255, 0, 0), 2)

    for point in [left_point, top_point, right_point]:
        cv2.circle(overlay_image, point, 5, (0, 255, 0), -1)

    ratio = calculate_line_ratio(left_point, top_point, right_point)

    status_text = f"Ratio: {ratio:.2f}"
    if 0.88 <= ratio <= 1.1:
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
            best_series_file_names = (
                file_names  # Store the file paths of the current best series
            )
    return (
        best_series,
        best_series_file_names,
    )  # Return both the image array and file paths


def convert_to_uint8(image_array):
    min_val = np.min(image_array)
    max_val = np.max(image_array)
    uint8_image_array = np.interp(image_array, (min_val, max_val), (0, 255)).astype(
        np.uint8
    )
    return uint8_image_array


def process_dicom_images(folder_path):
    series_paths = get_dicom_series_paths(folder_path)
    best_raw_series, best_series_file_names = find_series_with_most_slices(series_paths)

    if best_raw_series is not None:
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

                print(f"Slice {slice_index}: Calculated ratio: {ratio}")
            else:
                ratios.append(None)
                images.append(None)

        start, length = find_longest_consecutive_green_sequence(ratios)

        if length > 0:
            print(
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
            print("No consecutive green sequences found.")
            return [], []
    else:
        print("No DICOM series found.")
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
