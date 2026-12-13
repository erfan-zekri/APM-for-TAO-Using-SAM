from enum import Enum
import logging
import os
import math

import matplotlib.pyplot as plt
import numpy as np
import cv2

from common.functions import calculate_circle_score
from config.schema import ClassificationConfig, SegmentationConfig
from models.circle import Circle


class FarLowPointSide(Enum):
    ABOVE = -1
    ON_THE_LINE = 0
    BELOW = 1


class EyeSide(Enum):
    LEFT = 1
    RIGHT = 2


class Eye:
    def __init__(
        self,
        circle: Circle,
        masks,
        confidences,
        eye_side: EyeSide,
        slice_number: int | None = None,
        segmentation_config: SegmentationConfig | None = None,
        classification_config: ClassificationConfig | None = None,
    ) -> None:
        self.segmentation_config = segmentation_config or SegmentationConfig()
        self.classification_config = classification_config or ClassificationConfig()
        self.CIRCLE_THRESHOLD = self.segmentation_config.circle_score_threshold

        self.circle: Circle = circle
        self.confidences = confidences
        self.eye_side = eye_side
        self.slice_number = slice_number

        self.title = "Right" if eye_side == EyeSide.RIGHT else "Left"
        self.mask = self._best_mask(masks)
        self.circle_score: float = calculate_circle_score(self.mask)
        self.mask_area = self.mask.sum()
        self.far_low_point = self._far_low_point()

        self.pixel_distance = None
        self.mm_distance: float
        self.image_data = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            # never let __del__ raise, or GC will skip cleanup
            pass

    @property
    def is_circle(self, circle_score=None) -> bool:
        return (
            self.circle_score >= self.CIRCLE_THRESHOLD
            if circle_score is None
            else circle_score >= self.CIRCLE_THRESHOLD
        )

    def _best_mask(self, masks) -> np.ndarray:
        return masks[0]

        for mask in masks:
            circle_score = calculate_circle_score(mask)
            if self.is_circle(circle_score):
                return mask
        return masks[0]

    def create_image(self, bone_img, horizontal_point1, horizontal_point2):
        fig, axs = plt.subplots()

        # Clear previous axes
        axs.clear()

        # Display the images and scatter points
        axs.imshow(bone_img, cmap="gray")
        axs.imshow(self.mask, cmap="jet", alpha=0.5)
        axs.scatter(self.far_low_point[0], self.far_low_point[1], c="red")
        axs.plot(
            [horizontal_point1[0], horizontal_point2[0]],
            [horizontal_point1[1], horizontal_point2[1]],
            marker="o",
            color="g",
            linestyle="-",
            linewidth=2,
        )
        axs.set_title(
            f"{self.title} Eye Distance: {self.pixel_distance} pixels, {self.mm_distance} mm"
        )

        # Draw circle
        axs.add_patch(
            plt.Circle(
                (self.circle.x, self.circle.y),
                self.circle.radius,
                color="yellow",
                fill=False,
                linewidth=1,
            )
        )
        axs.scatter(self.circle.x, self.circle.y, c="yellow", marker="p", linewidth=1)

        axs.scatter(
            self.circle.x + self.circle.radius,
            self.circle.y + self.circle.radius,
            c="yellow",
            marker="x",
            linewidth=1,
        )
        axs.scatter(
            self.circle.x - self.circle.radius,
            self.circle.y + self.circle.radius,
            c="yellow",
            marker="x",
            linewidth=1,
        )
        axs.scatter(
            self.circle.x + self.circle.radius,
            self.circle.y - self.circle.radius,
            c="yellow",
            marker="x",
            linewidth=1,
        )
        axs.scatter(
            self.circle.x - self.circle.radius,
            self.circle.y - self.circle.radius,
            c="yellow",
            marker="x",
            linewidth=1,
        )

        # Save the figure to a buffer
        fig.canvas.draw()
        w, h = fig.canvas.get_width_height()
        try:
            # Newer Matplotlib (>=3.6): use buffer_rgba()
            buf = np.frombuffer(fig.canvas.buffer_rgba(), dtype=np.uint8).reshape(
                h, w, 4
            )
            self.image_data = buf[:, :, :3].copy()
        except AttributeError:
            # Older Matplotlib: use tostring_rgb()
            buf = np.frombuffer(fig.canvas.tostring_rgb(), dtype=np.uint8).reshape(
                h, w, 3
            )
            self.image_data = buf.copy()

        plt.close(fig)
        del fig, axs, buf

    def save_image(self, file_path):
        # Create directory if it does not exist
        directory = os.path.dirname(file_path)
        if directory and not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)

        if self.image_data is None:
            logging.warning("No image_data to save.")
            return

        # Save the current figure to a file
        img = cv2.cvtColor(self.image_data, cv2.COLOR_RGB2BGR)
        cv2.imwrite(file_path, img)
        logging.info(f"Image saved to {file_path}")

    def calculate_distance(self, pixel_spacing, horizontal_point1, horizontal_point2):
        distance_sign = self._point_side_of_line(
            horizontal_point1, horizontal_point2
        ).value
        self.pixel_distance = distance_sign * self._calculate_pixel_distance(
            horizontal_point1, horizontal_point2
        )
        self.mm_distance = distance_sign * self._calculate_mm_distance(
            pixel_spacing, horizontal_point1, horizontal_point2
        )

    def _calculate_mm_distance(
        self, pixel_spacing, horizontal_point1, horizontal_point2
    ):
        intersection_point = self._perpendicular_intersection(
            horizontal_point1, horizontal_point2
        )
        row_spacing = float(pixel_spacing[0])  # Spacing between rows
        col_spacing = float(pixel_spacing[1])  # Spacing between columns

        # Extract pixel coordinates
        row1, col1 = self.far_low_point
        row2, col2 = intersection_point

        # Calculate the physical distance using the Euclidean formula
        distance_mm = (
            (row_spacing * (row2 - row1)) ** 2 + (col_spacing * (col2 - col1)) ** 2
        ) ** 0.5

        return distance_mm

    def _calculate_pixel_distance(self, horizontal_point1, horizontal_point2):
        x1 = horizontal_point1[0]
        y1 = horizontal_point1[1]
        x2 = horizontal_point2[0]
        y2 = horizontal_point2[1]
        xp = self.far_low_point[0]
        yp = self.far_low_point[1]

        # Calculate the numerator and denominator separately for clarity
        numerator = abs((y2 - y1) * xp - (x2 - x1) * yp + x2 * y1 - y2 * x1)
        denominator = math.sqrt((y2 - y1) ** 2 + (x2 - x1) ** 2)

        # Calculate the distance
        return numerator / denominator

    def _far_low_point(self):
        # Find indices where mask is True
        true_indices = np.argwhere(self.mask)

        # Find the index with the maximum y (the last row)
        # Assuming y corresponds to the second axis (row) and x to the first axis (column)
        lowest_point = true_indices[true_indices[:, 0].argmax()]

        # Extract (x, y) coordinates
        return lowest_point[1], lowest_point[0]  # (x, y) format

    def _perpendicular_intersection(self, horizontal_point1, horizontal_point2):
        x1 = horizontal_point1[0]
        y1 = horizontal_point1[1]
        x2 = horizontal_point2[0]
        y2 = horizontal_point2[1]
        xp = self.far_low_point[0]
        yp = self.far_low_point[1]

        # Line equation: y = mx + c
        if x1 == x2:  # Vertical line case
            return x1, yp

        m = (y2 - y1) / (x2 - x1)  # Slope of the given line
        c = y1 - m * x1  # Intercept

        # Perpendicular slope
        if m == 0:  # Horizontal line case
            return xp, y1

        m_perp = -1 / m
        c_perp = yp - m_perp * xp

        # Solve for intersection: mx + c = m_perp * x + c_perp
        x_intersect = (c_perp - c) / (m - m_perp)
        y_intersect = m * x_intersect + c

        return x_intersect, y_intersect

    def _point_side_of_line(
        self, horizontal_point_left, horizontal_point_right
    ) -> FarLowPointSide:
        """
        Determine which side of the line (p1, p2) the point p is on.

        :param horizontal_point_left: Tuple (x1, y1), first point of the line
        :param horizontal_point_right: Tuple (x2, y2), second point of the line
        :return:  >0 if p is on the left, <0 if on the right, 0 if on the line
        """
        (x1, y1), (x2, y2) = horizontal_point_left, horizontal_point_right
        px, py = self.far_low_point

        # Compute the determinant (cross product)
        value = (x2 - x1) * (y1 - py) - (y1 - y2) * (px - x1)

        return (
            FarLowPointSide.ABOVE
            if value > 0
            else FarLowPointSide.BELOW
            if value < 0
            else FarLowPointSide.ON_THE_LINE
        )

    @property
    def is_proptosis_positive(self) -> bool:
        if self.mm_distance is None:
            raise ValueError("mm_distance is not calculated yet.")
        return self.mm_distance < self.classification_config.proptosis_threshold_mm

    def close(self):
        """Release large arrays and references to help GC."""
        self.circle = None
        self.confidences = None
        self.eye_side = None
        self.slice_number = None
        self.title = None
        self.mask = None
        self.mask_area = None
        self.far_low_point = None
        self.pixel_distance = None
        self.mm_distance = None
        self.image_data = None
