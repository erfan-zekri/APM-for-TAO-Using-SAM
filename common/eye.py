import logging
import os
import math

import matplotlib.pyplot as plt
import numpy as np
import cv2

from common.all_enums import EyeSide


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

        self.distance = None

    def create_image(self, bone_img, horizontal_point1, horizontal_point2):
        fig, axs = plt.subplots()

        # Clear previous axes
        axs.clear()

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
        axs.set_title(f"{self.title} Eye Distance: {self.distance} pixels")

        # Save the figure to a buffer
        fig.canvas.draw()
        self.image_data = np.frombuffer(fig.canvas.tostring_rgb(), dtype=np.uint8)
        self.image_data = self.image_data.reshape(
            fig.canvas.get_width_height()[::-1] + (3,)
        )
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

    def calculate_distance(self, horizontal_point1, horizontal_point2):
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
        self.distance = numerator / denominator

    def _far_low_point(self):
        # Find indices where mask is True
        true_indices = np.argwhere(self.mask[0])

        # Find the index with the maximum y (the last row)
        # Assuming y corresponds to the second axis (row) and x to the first axis (column)
        lowest_point = true_indices[true_indices[:, 0].argmax()]

        # Extract (x, y) coordinates
        return lowest_point[1], lowest_point[0]  # (x, y) format
