from matplotlib import pyplot as plt
import logging
import platform
import os

from tqdm import tqdm

from common.load_data import get_all_image_paths, load_all_images
from common.utils import process_dicom_images
from processor import process
from common.all_enums import EyeSide
from common.classes import Eye

os_name = platform.system()


def eye_with_most_area(eyes: list[Eye], side: EyeSide):
    max_area = 0
    max_area_eye = None
    for eye in eyes:
        if eye.eye_side == side and eye.is_circle:
            if max_area < eye.mask_areas[0]:
                max_area = eye.mask_areas[0]
                max_area_eye = eye
    return max_area_eye


def main():
    root_path = r"E:\Work\MedicalScience\Projects\ophthalmology\Data\archive\Diseased\ALIZADESAMANE"
    show = False

    all_paths = get_all_image_paths(root_path)

    if os_name == "Windows":
        folder_path = root_path + "\\" + root_path.split("\\")[-1]
    elif os_name == "Linux":
        folder_path = root_path + "\\" + root_path.split("\\")[-1]

    green_images, green_image_paths = process_dicom_images(folder_path)

    if not green_images:
        logging.warning("No green images to display.")
        return

    # Load images
    _, sorted_df = load_all_images(all_paths)

    # Filter the dataframe to include only the rows where the 'Path' is in 'green_image_paths'
    if os_name == "Windows":
        green_image_paths = [os.path.normpath(path) for path in green_image_paths]
        sorted_df["Path"] = [os.path.normpath(path) for path in sorted_df["Path"]]
        serie_df = sorted_df[sorted_df["Path"].isin(green_image_paths)]
    elif os_name == "Linux":
        serie_df = sorted_df[sorted_df["Path"].isin(green_image_paths)]

    slides_count = serie_df.shape[0]
    all_eyes = []
    for i in tqdm(range(slides_count)):
        eyes, _ = process(serie_df, i, 400, 20)
        all_eyes.extend(eyes)
        if show:
            plt.waitforbuttonpress()
            plt.close()

    best_left_eye = eye_with_most_area(all_eyes, EyeSide.LEFT)
    best_right_eye = eye_with_most_area(all_eyes, EyeSide.RIGHT)
    
    pass


if __name__ == "__main__":
    main()
