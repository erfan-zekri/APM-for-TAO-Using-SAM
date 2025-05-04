import logging
import pandas as pd
import pydicom as dcm
from glob import glob
from pathlib import Path
import numpy as np
import tqdm


def get_all_image_paths(root_path=None):
    if not root_path:
        root_path = r"E:\Work\MedicalScience\Projects\ophthalmology\Data\archive"

    all_paths = glob(f"{root_path}/**/*.dcm", recursive=True)

    logging.info(f"All Images: {len(all_paths)}, Sample Path: {all_paths[0]}")

    return all_paths


def get_orientation(dc):
    orientation = dc.get("ImageOrientationPatient", None)
    if orientation is None:
        return "Unknown"

    axial = [1, 0, 0, 0, 1, 0]
    coronal = [1, 0, 0, 0, 0, -1]
    sagittal = [0, 1, 0, 0, 0, -1]

    axial_similarity = np.dot(orientation, axial) / (
        np.linalg.norm(orientation) * np.linalg.norm(axial)
    )
    coronal_similarity = np.dot(orientation, coronal) / (
        np.linalg.norm(orientation) * np.linalg.norm(coronal)
    )
    sagittal_similarity = np.dot(orientation, sagittal) / (
        np.linalg.norm(orientation) * np.linalg.norm(sagittal)
    )

    if (
        max([axial_similarity, coronal_similarity, sagittal_similarity])
        == axial_similarity
    ):
        return "Axial"
    elif (
        max([axial_similarity, coronal_similarity, sagittal_similarity])
        == coronal_similarity
    ):
        return "Coronal"
    else:
        return "Sagittal"


def load_all_images(all_paths=None):
    images_df = pd.DataFrame()

    if not all_paths:
        all_paths = get_all_image_paths()

    for i, img_path in enumerate(tqdm.tqdm(all_paths)):
        dc = dcm.dcmread(img_path)

        df_row = pd.DataFrame(
            {
                # Some patients have multiple study records
                "Patient ID": f"{dc.PatientID}_{dc.StudyInstanceUID}",
                "Group": Path(img_path).parts[4],
                "Series Number": dc.SeriesNumber,
                "View": get_orientation(dc),
                "Instance Number": dc.InstanceNumber,
                "Path": img_path,
            },
            index=[i],
        )

        images_df = pd.concat([images_df, df_row])

    grouped_df = (
        images_df.groupby(["Patient ID", "Series Number", "View"])
        .filter(lambda x: len(x) > 1)
        .sort_values(by=["Patient ID", "Series Number", "View", "Instance Number"])
    )
    sorted_df = grouped_df.reset_index(drop=True)
    sorted_df.head(10)

    return images_df, sorted_df


def load_dataframe():
    images_df, sorted_df = load_all_images()

    all_pts = images_df["Patient ID"].unique()
    pt_df = sorted_df.loc[sorted_df["Patient ID"] == all_pts[0]]
    pt_gps = pt_df.groupby(["Patient ID", "Series Number", "View"])
    gp_keys, serie_df = next(iter(pt_gps))

    return all_pts, serie_df
