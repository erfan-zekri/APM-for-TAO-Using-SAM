import pydicom
import os

import pandas as pd


root_path = r"E:\Work\MedicalScience\Projects\ophthalmology\Data\merged"

group_types = [
    d for d in os.listdir(root_path) if os.path.isdir(os.path.join(root_path, d))
]

df = pd.DataFrame(columns=["Case", "Age", "Sex"])

index = 0

for group_type in group_types:
    group_path = os.path.join(root_path, group_type)
    for idx, case in enumerate(os.listdir(group_path)):
        case_path = os.path.join(group_path, case)
        # Load the DICOM file
        ds = pydicom.dcmread(rf"{case_path}\1.dcm")

        # Try to get Patient's Age
        if "PatientAge" in ds:
            age_str = ds.PatientAge  # e.g., '030Y', '045Y', '005M'
            # print("Raw Patient Age:", age_str)

            # Extract numeric value
            age_value = int(age_str[:3])
            age_unit = age_str[3]  # 'Y' = years, 'M' = months, 'D' = days

            # Convert all to years if needed
            if age_unit == "Y":
                age_in_years = age_value
            elif age_unit == "M":
                age_in_years = age_value / 12
            elif age_unit == "D":
                age_in_years = age_value / 365
            else:
                age_in_years = None  # Unknown format

            df.loc[index] = [case, age_in_years, ds.PatientSex]
        else:
            print(case, "No PatientAge field in DICOM.")
            df.loc[index] = [case, "", ds.PatientSex]
        index += 1

df.to_csv("age_sex.csv", index=False)
