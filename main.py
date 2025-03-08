from matplotlib import pyplot as plt
import logging
import platform
import os

from tqdm import tqdm
import pandas as pd
os.environ["SAVE_RESULTS"] = "1"

from common.load_data import get_all_image_paths, load_all_images
from common.utils import process_dicom_images
from processor import process
from common.all_enums import EyeSide
from common.eye import Eye
from common.utils import get_pixel_spacing

os_name = platform.system()

GROUP_TYPES = ["Healthy", "Diseased"]


def eye_with_most_area(eyes: list[Eye], side: EyeSide):
    max_area = 0
    max_area_eye = None
    for eye in eyes:
        if eye.eye_side == side and eye.is_circle:
            if max_area < eye.mask_areas[0]:
                max_area = eye.mask_areas[0]
                max_area_eye = eye
    return max_area_eye


def process_case(path, show=False):
    all_paths = get_all_image_paths(path)

    if os_name == "Windows":
        folder_path = path + "\\" + path.split("\\")[-1]
    elif os_name == "Linux":
        folder_path = path + "\\" + path.split("\\")[-1]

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
    pixel_spacing = get_pixel_spacing(green_image_paths)
    all_eyes = []
    for i in tqdm(range(slides_count)):
        eyes, _ = process(serie_df, i, 100, 50, pixel_spacing, show)
        all_eyes.extend(eyes)
        if show:
            plt.waitforbuttonpress()
            plt.close()

    best_left_eye = eye_with_most_area(all_eyes, EyeSide.LEFT)
    best_right_eye = eye_with_most_area(all_eyes, EyeSide.RIGHT)

    return best_left_eye, best_right_eye


def main():
    for group_type in GROUP_TYPES:
        
        root_path = (
            rf"C:\Users\farza\Desktop\New folder\Thyroid\Image repo2\{group_type}"
        )
        df = pd.DataFrame(
            columns=[
                "Case",
                "Left Eye mm Distance",
                "Right Eye mm Distance",
                "Left Eye Pixel Distance",
                "Right Eye Pixel Distance",
                "Left Eye Result Path",
                "Right Eye Result Path",
            ]
        )
        idx = 0
        for idx, case in enumerate(os.listdir(root_path)):
            # if idx < 6:
            #     continue

            case_path = os.path.join(root_path, case)
            try:
                best_left_eye, best_right_eye = process_case(case_path, show=False)
                if not bool(int(os.getenv("SAVE_RESULTS"))):
                    continue
                # Save results
                left_eye_result_path = os.path.join("dist", group_type, case, "Left.png")
                right_eye_result_path = os.path.join("dist", group_type, case, "Right.png")
                best_left_eye.save_image(left_eye_result_path)
                best_right_eye.save_image(right_eye_result_path)

                df.loc[idx] = [
                    case,
                    best_left_eye.mm_distance,
                    best_right_eye.mm_distance,
                    best_left_eye.pixel_distance,
                    best_right_eye.pixel_distance,
                    left_eye_result_path,
                    right_eye_result_path,
                ]
                idx += 1
            except Exception as e:
                logging.error(f"This error happened: {e}")

        if bool(int(os.getenv("SAVE_RESULTS"))):
            df.to_csv(f"dist/{group_type}.csv", index=False)


if __name__ == "__main__":
    main()
