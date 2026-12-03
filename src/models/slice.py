import logging
import math
import platform
import os
import gc

import cv2
from matplotlib import pyplot as plt
import SimpleITK as sitk
import pydicom as dcm
from pydicom import FileDataset
import numpy as np

from common.segmentation import sam_segment_manual_point
from config.schema import (
    CircleDetectionConfig,
    ClassificationConfig,
    PreprocessingConfig,
    SegmentationConfig,
    SliceFilteringConfig,
)
from models.circle import Circle
from models.eye import Eye, EyeSide
from utils.dicom_utils import convert_to_uint8

os_name = platform.system()


class Slice:
    def __init__(
        self,
        path,
        preprocessing_config: PreprocessingConfig | None = None,
        slice_filtering_config: SliceFilteringConfig | None = None,
        circle_detection_config: CircleDetectionConfig | None = None,
        segmentation_config: SegmentationConfig | None = None,
        classification_config: ClassificationConfig | None = None,
        apply_correction: bool = False,
    ) -> None:
        if os_name == "Windows":
            path = os.path.normpath(path)
        self.img_path = path

        self.preprocessing_config = preprocessing_config or PreprocessingConfig()
        self.slice_filtering_config = (
            slice_filtering_config or SliceFilteringConfig()
        )
        self.circle_detection_config = (
            circle_detection_config or CircleDetectionConfig()
        )
        self.segmentation_config = segmentation_config or SegmentationConfig()
        self.classification_config = classification_config or ClassificationConfig()
        self.apply_correction = apply_correction

        self.dc: FileDataset = dcm.dcmread(path)
        self.img_view = self._get_orientation()
        self.patient_id = f"{self.dc.PatientID}_{self.dc.StudyInstanceUID}"
        self.series_number = self.dc.SeriesNumber
        self.instance_number = self.dc.InstanceNumber

        self.ratio = None
        self.overlay_image = None
        self.rotation_corrected_image = None

    def __del__(self):
        # Best-effort cleanup when object is collected
        try:
            self.close()
        except Exception:
            # Avoid raising in __del__
            pass

    @property
    def ratio_is_fine(self):
        if self.ratio is None:
            raise ValueError("Ratio has not been calculated yet.")
        return self._ratio_is_fine(self.ratio)

    def _get_orientation(self):
        orientation = self.dc.get("ImageOrientationPatient", None)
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

    def _visualize(
        self,
        axs,
        group_name,
        img,
        regular_thresh,
        canny_thresh,
        img_draw,
        eye_region,
        circle_img,
        ok,
        area_ratio,
    ):
        axs[0, 0].imshow(img, cmap="gray")
        axs[0, 0].set_title(f"{self.img_view} | {group_name}")
        axs[0, 1].imshow(regular_thresh, cmap="gray")
        axs[0, 1].set_title("Regular Threshold")
        axs[1, 0].imshow(canny_thresh, cmap="gray")
        axs[1, 0].set_title("Canny Threshold")
        axs[1, 1].imshow(img_draw, cmap="gray")
        axs[1, 1].set_title(
            f"{'Good Slice' if ok else 'Bad Slice'} | Area Ratio: {area_ratio: 0.2f}",
            fontsize=9,
        )
        axs[2, 0].imshow(eye_region, cmap="gray")
        axs[2, 0].set_title("Eye Region")
        axs[2, 1].imshow(circle_img, cmap="gray")
        axs[2, 1].set_title("Circle Detection")
        plt.show()

    def _get_img_arr(self) -> np.ndarray:
        image: sitk.Image = sitk.ReadImage(self.img_path)
        img_arr: np.ndarray = sitk.GetArrayFromImage(image)[0]
        return img_arr

    def ـcalculate_triangle_area(self, pt1, pt2, pt3):
        x1, y1 = pt1
        x2, y2 = pt2
        x3, y3 = pt3

        area = 0.5 * abs(x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
        return area

    def _ratio_is_fine(self, ratio):
        return (
            self.slice_filtering_config.symmetry_ratio_min
            < ratio
            < self.slice_filtering_config.symmetry_ratio_max
        )

    def _good_slice(self, eval_dict_regular, eval_dict_canny):
        ok = False
        area_ratio = self.ـcalculate_triangle_area(
            *eval_dict_regular["points"]
        ) / self.ـcalculate_triangle_area(*eval_dict_canny["points"])
        if self._ratio_is_fine(eval_dict_regular["ratio"]) and self._ratio_is_fine(
            eval_dict_canny["ratio"]
        ):
            ok = area_ratio >= self.slice_filtering_config.triangle_area_ratio_min

        return ok, area_ratio

    def _regular_threshold(self, img):
        ksize = self.preprocessing_config.regular_blur_kernel_size
        blurred = cv2.GaussianBlur(img, (ksize, ksize), 0)
        _, thresholded = cv2.threshold(
            blurred,
            self.preprocessing_config.regular_binary_threshold,
            255,
            cv2.THRESH_BINARY,
        )
        return thresholded

    def _filter_eye_region(self, regular_dict, canny_dict, img):
        bone_mask = self._regular_threshold(img)
        bone_mask = cv2.bitwise_not(bone_mask)

        left_bone = regular_dict["points"][1]  # Left bone tip
        right_bone = regular_dict["points"][2]  # Right bone tip
        nose_tip = canny_dict["points"][0]  # Nose tip

        # Calculate height between nose tip and right bone
        y_distance = abs(nose_tip[1] - right_bone[1])

        bottom_offset = int(
            y_distance * self.circle_detection_config.eye_region_bottom_offset_ratio
        )
        horiz_pad = int(
            y_distance * self.circle_detection_config.eye_region_horizontal_padding_ratio
        )
        top_pad = int(
            y_distance * self.circle_detection_config.eye_region_top_padding_ratio
        )

        # Adjust fourth point (move it higher than right bone tip)
        fourth_point = (nose_tip[0], right_bone[1] + bottom_offset)

        # Define rectangle coordinates
        x_min = min(left_bone[0], right_bone[0]) - horiz_pad
        x_max = max(left_bone[0], right_bone[0]) + horiz_pad
        y_min = min(nose_tip[1], fourth_point[1]) - top_pad
        y_max = max(nose_tip[1], fourth_point[1])

        # Create mask and draw rectangle
        mask = np.zeros_like(img, dtype=np.uint8)
        cv2.rectangle(mask, (x_min, y_min), (x_max, y_max), 255, thickness=-1)

        # Apply mask to the original image
        masked_img = cv2.bitwise_and(img, mask)

        return masked_img

    def _detect_circles(self, gray, img):
        ksize = self.circle_detection_config.blur_kernel_size
        gray = cv2.GaussianBlur(gray, (ksize, ksize), 0)
        src = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)

        rows = gray.shape[0]
        circles = cv2.HoughCircles(
            gray,
            cv2.HOUGH_GRADIENT,
            self.circle_detection_config.hough_dp,
            rows / self.circle_detection_config.hough_min_dist_divisor,
            param1=self.circle_detection_config.hough_param1,
            param2=self.circle_detection_config.hough_param2,
            minRadius=self.circle_detection_config.hough_min_radius,
            maxRadius=self.circle_detection_config.hough_max_radius,
        )

        if circles is not None:
            circles = np.uint16(np.around(circles))
            for circle in circles[0, :]:
                center_x, center_y, radius = circle
                center = (center_x, center_y)
                cv2.circle(src, center, 1, (0, 100, 100), 3)  # center
                cv2.circle(src, center, radius, (255, 0, 255), 3)  # outline

            logging.info(f"Number of circles: {len(circles[0, :])}")
        return src, circles

    def _largest_connected_component_mask(self, mask):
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

    def _check_circles(self, eye_region, circles):
        if circles is None or len(circles[0]) == 0:
            # No circles detected
            return []
        img_height, img_width = eye_region.shape[:2]
        eyes = []
        for circle in circles[0]:
            x, y, r = circle
            input_point = np.array(
                [[x, y], [x - r, y + r], [x + r, y + r], [x - r, y - r], [x - r, y + r]]
            )
            input_label = np.array([1, 0, 0, 0, 0])
            masks, confidences = sam_segment_manual_point(
                eye_region, input_point, input_label
            )
            for i, mask in enumerate(masks):
                masks[i] = self._largest_connected_component_mask(mask)

            eyes.append(
                Eye(
                    Circle(x, y, r),
                    masks,
                    confidences,
                    EyeSide.RIGHT if circle[0] < img_width / 2 else EyeSide.LEFT,
                    slice_number=int(self.instance_number),
                    segmentation_config=self.segmentation_config,
                    classification_config=self.classification_config,
                )
            )

        return eyes

    def _analyze_eye_region(self, eval_dict_regular, eval_dict_canny, img):
        eye_region = self._filter_eye_region(eval_dict_regular, eval_dict_canny, img)
        circle_img, circles = self._detect_circles(eye_region, eye_region)
        eyes = self._check_circles(eye_region, circles)

        return eye_region, circle_img, eyes

    def _point_line_distance_show(
        self,
        bone_image,
        horizontal_point1,
        horizontal_point2,
        eye: Eye,
        axs,
    ):
        axs.imshow(bone_image, cmap="gray")
        axs.imshow(eye.mask, cmap="jet", alpha=0.5)
        axs.scatter(eye.far_low_point[0], eye.far_low_point[1], c="red")
        axs.plot(
            [horizontal_point1[0], horizontal_point2[0]],
            [horizontal_point1[1], horizontal_point2[1]],
            marker="o",
            color="g",
            linestyle="-",
            linewidth=2,
        )
        axs.set_title(
            f"{eye.title} Eye Distance: {eye.pixel_distance} pixels, {eye.mm_distance} mm"
        )

    def _analyze_and_annotate_eyes(
        self,
        img_draw,
        eyes: list[Eye],
        eval_dict_regular,
        pixel_spacing,
        show=False,
        axs=None,
    ):
        if not eyes:
            if show and axs:
                axs[3, 0].remove()
                axs[3, 1].remove()
            return eyes

        horizontal_point1 = eval_dict_regular["points"][1]
        horizontal_point2 = eval_dict_regular["points"][2]

        for idx, eye in enumerate(eyes):
            eye.calculate_distance(pixel_spacing, horizontal_point1, horizontal_point2)
            eye.create_image(img_draw, horizontal_point1, horizontal_point2)
            if show and axs:
                self._point_line_distance_show(
                    img_draw, horizontal_point1, horizontal_point2, eye, axs[3, idx]
                )

        return eyes

    def _apply_window_level(
        self, image, window_width=None, window_level=None
    ):
        if window_width is None:
            window_width = self.preprocessing_config.window_width
        if window_level is None:
            window_level = self.preprocessing_config.window_level

        min_val = window_level - (window_width / 2)
        max_val = window_level + (window_width / 2)

        windowed_image = np.clip(image, min_val, max_val)

        windowed_image = ((windowed_image - min_val) / (max_val - min_val)) * 255.0
        windowed_image = windowed_image.astype(np.uint8)

        return windowed_image

    def _canny_threshold(self, img):
        ksize = self.preprocessing_config.canny_blur_kernel_size
        blurred = cv2.GaussianBlur(img, (ksize, ksize), 0)
        edges = cv2.Canny(
            blurred,
            self.preprocessing_config.canny_threshold_low,
            self.preprocessing_config.canny_threshold_high,
        )

        dilation_k = self.preprocessing_config.canny_dilation_kernel_size
        kernel = np.ones((dilation_k, dilation_k), np.uint8)
        img = cv2.dilate(
            edges,
            kernel,
            iterations=self.preprocessing_config.canny_dilation_iterations,
        )
        return img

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
        min_top_dist = self.slice_filtering_config.contour_min_top_distance
        for cont in contours:
            for pt in cont.squeeze(1):
                dist = np.sqrt((pt[0]) ** 2 + (pt[1]) ** 2)
                dist_tp = np.sqrt((tp_pt[0] - pt[0]) ** 2 + (tp_pt[1] - pt[1]) ** 2)
                if dist < min_dist and dist_tp > min_top_dist:
                    min_dist = dist
                    lt_pt = pt
        return tuple(lt_pt)

    def _right_most_contour(self, contours, tp_pt):
        img_size = 512
        rt_pt = np.array([img_size, img_size])
        min_dist = np.sqrt(img_size**2 + img_size**2)
        min_top_dist = self.slice_filtering_config.contour_min_top_distance
        for cont in contours:
            for pt in cont.squeeze(1):
                dist = np.sqrt((img_size - pt[0]) ** 2 + (pt[1]) ** 2)
                dist_tp = np.sqrt((tp_pt[0] - pt[0]) ** 2 + (tp_pt[1] - pt[1]) ** 2)
                if dist < min_dist and dist_tp > min_top_dist:
                    min_dist = dist
                    rt_pt = pt
        return tuple(rt_pt)

    def _find_zygomatic_tips(
        self, contours, image=None, tolerance=None, visualize=True
    ):
        if tolerance is None:
            tolerance = self.slice_filtering_config.zygomatic_tip_tolerance
        # Step 1: Find the top of the head
        top_point = self._top_most_contour(contours)

        # Step 2: Get rough zygomatic estimates using your original logic
        rough_left = self._left_most_contour(contours, top_point)
        rough_right = self._right_most_contour(contours, top_point)

        # Step 3: Get all points
        all_points = np.concatenate([c.squeeze(1) for c in contours], axis=0)

        # Step 4: Filter by ±tolerance window around the rough x values
        left_candidates = all_points[
            np.abs(all_points[:, 0] - rough_left[0]) <= tolerance
        ]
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

    def _mark_bones(self, bone_thresh, src, color, verbose=False, bone=None):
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
        top_point = self._top_most_contour(contours) if bone is None else bone
        left_point, right_point = self._find_zygomatic_tips(
            contours,
            image=src_rgb,
            tolerance=self.slice_filtering_config.zygomatic_tip_tolerance,
            visualize=False,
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
            # vector_left = (left_point[0] - top_point[0], left_point[1] - top_point[1])
            # vector_right = (
            #     right_point[0] - top_point[0],
            #     right_point[1] - top_point[1],
            # )

            # dot_product = (vector_left[0] * vector_right[0]) + (
            #     vector_left[1] * vector_right[1]
            # )
            # magnitude_left = math.sqrt(vector_left[0] ** 2 + vector_left[1] ** 2)
            # magnitude_right = math.sqrt(vector_right[0] ** 2 + vector_right[1] ** 2)

            #         if magnitude_left != 0 and magnitude_right != 0:
            #             cos_angle = dot_product / (magnitude_left * magnitude_right)
            #             eval_dict['angle'] = math.degrees(math.acos(cos_angle))
            #         else:
            #             angle = 0.0
            if verbose:
                logging.info(f"{'-' * 10} {color} {'-' * 10}")
                logging.info(f"Length of left leg: {eval_dict['length_left']:0.2f}")
                logging.info(f"Length of right leg: {eval_dict['length_right']:0.2f}")
                logging.info(
                    f"Ratio of lengths (left/right): {eval_dict['ratio']:0.2f}"
                )
        #             logging.info(f"Angle between the legs: {eval_dict['angle']:0.2f}\n")

        return src_rgb, eval_dict

    def _apply_thresholds_and_mark_bones(self, img, window_width, window_level):
        img = self._apply_window_level(img, window_width, window_level)
        regular_thresh = self._regular_threshold(img)
        canny_thresh = self._canny_threshold(img)
        img_draw, eval_dict_regular = self._mark_bones(
            regular_thresh, img, "green", True
        )
        img_draw, eval_dict_canny = self._mark_bones(
            canny_thresh, img_draw, "red", True, bone=eval_dict_regular["points"][0]
        )

        return (
            img_draw,
            img,
            regular_thresh,
            canny_thresh,
            eval_dict_regular,
            eval_dict_canny,
        )

    def _set_bone_window_threshold(
        self, image, lower_threshold=None, upper_threshold=None
    ):
        if lower_threshold is None:
            lower_threshold = self.preprocessing_config.bone_window_lower_threshold
        if upper_threshold is None:
            upper_threshold = self.preprocessing_config.bone_window_upper_threshold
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

    def process(
        self,
        window_width=None,
        window_level=None,
        pixel_spacing=None,
        show=False,
        group_name="",
    ):
        if window_width is None:
            window_width = self.preprocessing_config.window_width
        if window_level is None:
            window_level = self.preprocessing_config.window_level

        if self.apply_correction:
            img: np.ndarray = self.rotation_corrected_image
            img[img == 0] = np.min(
                img
            )  # to delete borders created by rotation correction
        else:
            img: np.ndarray = self._get_img_arr()

        axs = None
        if show:
            fig, axs = plt.subplots(4, 2, figsize=(20, 90))

        (
            img_draw,
            img,
            regular_thresh,
            canny_thresh,
            eval_dict_regular,
            eval_dict_canny,
        ) = self._apply_thresholds_and_mark_bones(img, window_width, window_level)

        ok, area_ratio = self._good_slice(eval_dict_regular, eval_dict_canny)

        if not ok:
            return []

        eye_region, circle_img, eyes = self._analyze_eye_region(
            eval_dict_regular, eval_dict_canny, img
        )

        eyes = self._analyze_and_annotate_eyes(
            img_draw, eyes, eval_dict_regular, pixel_spacing, show=show, axs=axs
        )

        if show:
            self._visualize(
                axs,
                group_name,
                img,
                regular_thresh,
                canny_thresh,
                img_draw,
                eye_region,
                circle_img,
                ok,
                area_ratio,
            )

        return eyes

    def calculate_ratio_and_overlay_image(self, uint8_image, raw_image):
        if len(uint8_image.shape) == 2:
            gray_image = uint8_image
        else:
            gray_image = cv2.cvtColor(uint8_image, cv2.COLOR_BGR2GRAY)

        windowed = np.clip(
            raw_image,
            self.preprocessing_config.ratio_clip_min,
            self.preprocessing_config.ratio_clip_max,
        )
        windowed_unit8 = convert_to_uint8(windowed)
        thresholded_image = self._set_bone_window_threshold(windowed_unit8)
        contours = self._find_contours(thresholded_image)

        if not contours:
            logging.warning("No contours found")
            return None, gray_image, thresholded_image, gray_image

        top_point = self._top_most_contour(contours)
        left_point, right_point = self._find_zygomatic_tips(contours)

        self.ratio = self._calculate_line_ratio(left_point, top_point, right_point)

        overlay_image = cv2.cvtColor(gray_image, cv2.COLOR_GRAY2BGR)
        cv2.line(overlay_image, left_point, top_point, (255, 0, 0), 2)
        cv2.line(overlay_image, top_point, right_point, (255, 0, 0), 2)
        cv2.line(overlay_image, left_point, right_point, (255, 0, 0), 2)

        for point in [left_point, top_point, right_point]:
            cv2.circle(overlay_image, point, 5, (0, 255, 0), -1)

        status_text = f"Ratio: {self.ratio:.2f}"
        if self.ratio_is_fine:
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

        self.overlay_image = overlay_image

        return True

    def set_rotation_corrected_image(self, corrected_image):
        self.rotation_corrected_image = corrected_image

    def close(self):
        """Explicit cleanup: release large attributes and close any file handles."""
        try:
            # If pydicom Dataset has a fileobj or file handle, close it first
            if hasattr(self.dc, "fileobj") and getattr(self.dc, "fileobj") is not None:
                try:
                    self.dc.fileobj.close()
                except Exception:
                    pass

            # Remove references to large objects so GC can reclaim them
            self.dc = None
            self.img_view = None
            self.overlay_image = None
            self.rotation_corrected_image = None
            self.ratio = None
        finally:
            # hint to GC (optional)
            gc.collect()
