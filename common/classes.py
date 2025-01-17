import logging
import os

import matplotlib.pyplot as plt
import numpy as np
import cv2

from common.all_enums import EyeSide


class Eye:
    def __init__(self, circle, masks, confidences, eye_side: EyeSide, is_circle) -> None:
        self.circle = circle
        self.masks = masks
        self.confidences = confidences
        self.eye_side = eye_side
        self.is_circle = is_circle

        self.title = "Right" if eye_side == EyeSide.RIGHT else "Left"
        self.mask_areas = [mask.sum() for mask in masks]
        
        self.distance = None
        
    def create_image(self, bone_img, far_low_x, far_low_y, horizontal_point1, horizontal_point2):
        fig, axs = plt.subplots()
        
        # Clear previous axes
        axs.clear()

        # Display the images and scatter points
        axs.imshow(bone_img, cmap='gray')
        axs.imshow(self.masks[0], cmap="jet", alpha=0.5)
        axs.scatter(far_low_x, far_low_y, c="red")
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
        self.image_data = self.image_data.reshape(fig.canvas.get_width_height()[::-1] + (3,))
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
        