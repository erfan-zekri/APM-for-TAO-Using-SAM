from matplotlib import pyplot as plt
import logging
import platform
import os

from common.load_data import get_all_image_paths, load_all_images
from common.utils import process_dicom_images
from processor import process

os_name = platform.system()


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
    for i in range(slides_count):
        eyes, _ = process(serie_df, i, 400, 20)
        
        if show:
            plt.waitforbuttonpress()
            plt.close()


if __name__ == "__main__":
    main()
