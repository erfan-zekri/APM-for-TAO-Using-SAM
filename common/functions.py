from __future__ import annotations
import cv2
import numpy as np
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from common.eye import Eye


def point_line_distance_show(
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


def check_is_circle(mask, threshold=0.9):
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
