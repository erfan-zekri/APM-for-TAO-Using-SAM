from enum import Enum
import logging
import os
import math
from matplotlib.backends.backend_agg import FigureCanvasAgg

import matplotlib.pyplot as plt
import numpy as np
import cv2

from common.all_enums import EyeSide


class FarLowPointSide(Enum):
    ABOVE = -1
    ON_THE_LINE = 0
    BELOW = 1


class Eye:
    def __init__(
        self, circle, masks, confidences, eye_side: EyeSide, is_circle
    ) -> None:
        self.circle = circle
        self.masks = masks
        self.confidences = confidences
        self.eye_side = eye_side
        self.is_circle = is_circle

        self.title = "Right" if eye_side == EyeSide.RIGHT else "Left"
        self.mask_areas = [mask.sum() for mask in masks]
        self.far_low_point = self._far_low_point()

        self.pixel_distance = None
        self.mm_distance = None


    def create_image(self, bone_img, horizontal_point1, horizontal_point2):
        fig, axs = plt.subplots()

        # Display the images and scatter points
        axs.imshow(bone_img, cmap="gray")
        axs.imshow(self.masks[0], cmap="jet", alpha=0.5)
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

        # Convert canvas to FigureCanvasAgg (which supports tostring_argb)
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        
        # Get canvas dimensions
        width, height = canvas.get_width_height()
        
        # Get ARGB buffer from the canvas and convert it into a NumPy array
        argb_buffer = canvas.tostring_argb()
        argb_array = np.frombuffer(argb_buffer, dtype=np.uint8).reshape((height, width, 4))
        
        # Convert ARGB to RGB by discarding the alpha channel (first channel)
        self.image_data = argb_array[:, :, 1:]
        
        plt.close(fig)


    def save_image(self, file_path):
        # Create directory if it does not exist
        directory = os.path.dirname(file_path)
        if directory and not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)

        # Save the current figure to a file
        img = cv2.cvtColor(self.image_data, cv2.COLOR_BGR2RGB)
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
        true_indices = np.argwhere(self.masks[0])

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
