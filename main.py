from matplotlib import pyplot as plt
import logging
import platform
import os

from tqdm import tqdm
import pandas as pd

from common.load_data import get_all_image_paths, load_all_images
from common.utils import process_dicom_images
from processor import process
from common.all_enums import EyeSide
from common.eye import Eye
from common.utils import get_pixel_spacing

os_name = platform.system()

logging.basicConfig(
    filename='app.log',  # Name of the log file
    filemode='w',        # Append mode; use 'w' to overwrite
    format='%(asctime)s - %(levelname)s - %(message)s',  # Log message format
    level=logging.DEBUG   # Set the logging level
)


DISEASED_THRESHOLD = 5
RESULTS_PATH = "results"


def eye_with_most_area(eyes: list[Eye], side: EyeSide):
    max_area = 0
    max_area_eye = None
    for eye in eyes:
        if eye.eye_side == side and eye.is_circle:
            if max_area < eye.mask_area:
                max_area = eye.mask_area
                max_area_eye = eye
    return max_area_eye


def process_case(path, show=False):
    all_paths = get_all_image_paths(path)

    green_images, green_image_paths = process_dicom_images(path)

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
        eyes, _ = process(serie_df, i, 400, 20, pixel_spacing, show)
        all_eyes.extend(eyes)
        if show:
            plt.waitforbuttonpress()
            plt.close()

    best_left_eye = eye_with_most_area(all_eyes, EyeSide.LEFT)
    best_right_eye = eye_with_most_area(all_eyes, EyeSide.RIGHT)

    return best_left_eye, best_right_eye


def main():
    group_type = "CTOrbitHealthy"
    root_path = rf"E:\Work\MedicalScience\Projects\ophthalmology\Data\all\{group_type}"
    df = pd.DataFrame(
        columns=[
            "Case",
            "Left Eye mm Distance",
            "Right Eye mm Distance",
            "Left Eye Pixel Distance",
            "Right Eye Pixel Distance",
            "Left Eye Result Path",
            "Right Eye Result Path",
            "Left Eye Ophthalmopathy",
            "Right Eye Ophthalmopathy",
        ]
    )
    idx = 0
    for idx, case in enumerate(os.listdir(root_path)):
        # if case != "ABDIAMIRHOSEIN":
        #     continue

        case_path = os.path.join(root_path, case)
        try:
            best_left_eye, best_right_eye = process_case(case_path, show=False)
            if not bool(int(os.getenv("SAVE_RESULTS"))):
                continue
            # Save results
            if best_left_eye:
                left_eye_result_path = os.path.join(
                    RESULTS_PATH, group_type, case, "Left.png"
                )
                best_left_eye.save_image(left_eye_result_path)

            if best_right_eye:
                right_eye_result_path = os.path.join(
                    RESULTS_PATH, group_type, case, "Right.png"
                )
                best_right_eye.save_image(right_eye_result_path)

            df.loc[idx] = [
                case,
                best_left_eye.mm_distance if best_left_eye else "",
                best_right_eye.mm_distance if best_right_eye else "",
                best_left_eye.pixel_distance if best_left_eye else "",
                best_right_eye.pixel_distance if best_right_eye else "",
                left_eye_result_path if best_left_eye else "",
                right_eye_result_path if best_right_eye else "",
                ("True" if best_left_eye.mm_distance < DISEASED_THRESHOLD else "False")
                if best_left_eye
                else "",
                ("True" if best_right_eye.mm_distance < DISEASED_THRESHOLD else "False")
                if best_right_eye
                else "",
            ]
            idx += 1
        except Exception as e:
            logging.error(f"This error happened: {e}")

    if bool(int(os.getenv("SAVE_RESULTS"))):
        df.to_csv(f"{RESULTS_PATH}/{group_type}.csv", index=False)


if __name__ == "__main__":
    main()
