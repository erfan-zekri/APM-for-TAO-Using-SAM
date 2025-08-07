import os
import platform
import logging

from tqdm import tqdm
from matplotlib import pyplot as plt

from models.eye import Eye, EyeSide
from common.load_data import get_all_image_paths, load_all_images
from common.utils import process_dicom_images, get_pixel_spacing, eye_with_most_area
from processor import process_slice


class Case:
    def __init__(self, path) -> None:
        self.path = path

    def process(self, show=False) -> tuple[Eye | None, Eye | None] | None:
        all_paths = get_all_image_paths(self.path)

        green_images, green_image_paths = process_dicom_images(self.path)

        if not green_images:
            logging.warning("No green images to display.")
            return

        # Load images
        _, sorted_df = load_all_images(all_paths)

        # Filter the dataframe to include only the rows where the 'Path' is in 'green_image_paths'
        os_name = platform.system()

        if os_name == "Windows":
            green_image_paths = [os.path.normpath(path) for path in green_image_paths]
            sorted_df["Path"] = [os.path.normpath(path) for path in sorted_df["Path"]]

        serie_df = sorted_df[sorted_df["Path"].isin(green_image_paths)]

        slides_count = serie_df.shape[0]
        pixel_spacing = get_pixel_spacing(green_image_paths)
        all_eyes = []
        for i in tqdm(range(slides_count)):
            try:
                eyes, _ = process_slice(serie_df, i, 400, 20, pixel_spacing, show)
                all_eyes.extend(eyes)
                if show:
                    plt.waitforbuttonpress()
                    plt.close()
            except Exception as e:
                logging.error(f"Failed to process slide {i}: {e}")

        best_left_eye = eye_with_most_area(all_eyes, EyeSide.LEFT)
        best_right_eye = eye_with_most_area(all_eyes, EyeSide.RIGHT)

        return best_left_eye, best_right_eye
