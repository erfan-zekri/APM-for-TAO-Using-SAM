from matplotlib import pyplot as plt
import logging

from common.load_data import get_all_image_paths, load_all_images
from common.utils import process_dicom_images
from processor import process


def main():
    root_path = r"E:\Work\MedicalScience\Projects\ophthalmology\Data\archive"
    all_paths = get_all_image_paths(root_path)

    folder_path = root_path + "/" + root_path.split("/")[-1]
    green_images, green_image_paths = process_dicom_images(folder_path)
    
    if not green_images:
        logging.warning("No green images to display.")
        return
    
    # Load images
    _, sorted_df = load_all_images(all_paths)
    
    # Filter the dataframe to include only the rows where the 'Path' is in 'green_image_paths'
    serie_df = sorted_df[sorted_df['Path'].isin(green_image_paths)]
    
    process(serie_df, 21, 400, 20)
    plt.waitforbuttonpress()


if __name__ == "__main__":
    main()
