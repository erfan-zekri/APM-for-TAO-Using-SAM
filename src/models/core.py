import os
import logging

import SimpleITK as sitk


class Core:
    def __init__(self):
        correction_source_path = os.getenv("CORRECTION_SOURCE_PATH")

        if not correction_source_path:
            logging.error("Variable CORRECTION_SOURCE_PATH not set!")
            raise Exception("Variable CORRECTION_SOURCE_PATH not set!")

        self.correction_source, _ = self._get_largest_dicom_series(correction_source_path)

    def _get_largest_dicom_series(self, directory):
        reader = sitk.ImageSeriesReader()
        series_IDs = reader.GetGDCMSeriesIDs(directory)
        if not series_IDs:
            raise ValueError(f"No DICOM series found in {directory}")

        # Get the series with the most slices
        largest_series = max(
            series_IDs,
            key=lambda sid: len(reader.GetGDCMSeriesFileNames(directory, sid)),
        )
        file_names = reader.GetGDCMSeriesFileNames(directory, largest_series)
        reader.SetFileNames(file_names)
        return reader.Execute(), file_names

    def correct_rotation(self, patient_img_path: str):
        moving_image, best_series_file_names = self._get_largest_dicom_series(
            patient_img_path
        )

        # Threshold to only include values above 150 (for bones/landmarks) up to 3000 (max bone intensity)
        threshold_value = 150
        upper_threshold_value = 3000  # Set to 3000 based on your DICOM image range

        # Apply threshold: only keep values between 150 and 3000
        fixed_image_thresholded = sitk.BinaryThreshold(
            self.correction_source, threshold_value, upper_threshold_value
        )
        moving_image_thresholded = sitk.BinaryThreshold(
            moving_image, threshold_value, upper_threshold_value
        )

        # Print image sizes
        print(f"Fixed Image Size: {self.correction_source.GetSize()}")
        print(f"Moving Image Size: {moving_image.GetSize()}")

        # Convert images to float32 type (required for registration)
        self.correction_source = sitk.Cast(self.correction_source, sitk.sitkFloat32)
        moving_image = sitk.Cast(moving_image, sitk.sitkFloat32)

        fixed_image_thresholded = sitk.Cast(fixed_image_thresholded, sitk.sitkFloat32)
        moving_image_thresholded = sitk.Cast(moving_image_thresholded, sitk.sitkFloat32)

        # Initialize transform with rotation and translation (Euler3DTransform)
        initial_transform = sitk.CenteredTransformInitializer(
            fixed_image_thresholded,
            moving_image_thresholded,
            sitk.Euler3DTransform(),
            sitk.CenteredTransformInitializerFilter.GEOMETRY,
        )

        # Set up registration
        registration_method = sitk.ImageRegistrationMethod()
        registration_method.SetMetricAsMattesMutualInformation(50)
        registration_method.SetMetricSamplingStrategy(registration_method.RANDOM)
        registration_method.SetMetricSamplingPercentage(0.01)
        registration_method.SetInterpolator(sitk.sitkLinear)
        registration_method.SetOptimizerAsGradientDescent(
            learningRate=1.0,
            numberOfIterations=100,
            convergenceMinimumValue=1e-6,
            convergenceWindowSize=10,
        )
        registration_method.SetOptimizerScalesFromPhysicalShift()
        registration_method.SetShrinkFactorsPerLevel([4, 2, 1])
        registration_method.SetSmoothingSigmasPerLevel([2, 1, 0])
        registration_method.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
        registration_method.SetInitialTransform(initial_transform)

        # Run registration
        final_transform = registration_method.Execute(
            fixed_image_thresholded, moving_image_thresholded
        )

        # Extract rotation angles from the final transform
        angle_x = final_transform.GetAngleX()
        angle_y = final_transform.GetAngleY()
        angle_z = final_transform.GetAngleZ()

        # Create a new transform that keeps only rotation (no translation)
        rotation_only = sitk.Euler3DTransform()
        rotation_only.SetCenter(final_transform.GetCenter())
        rotation_only.SetRotation(angle_x, angle_y, angle_z)

        # Apply the transform to the original moving image (without threshold)
        resampler = sitk.ResampleImageFilter()
        resampler.SetSize(moving_image.GetSize())
        resampler.SetOutputSpacing(moving_image.GetSpacing())
        resampler.SetOutputOrigin(moving_image.GetOrigin())
        resampler.SetOutputDirection(moving_image.GetDirection())
        resampler.SetInterpolator(sitk.sitkLinear)
        resampler.SetDefaultPixelValue(0)  # or any value you want for empty space
        resampler.SetTransform(rotation_only)
        resampled_image = resampler.Execute(moving_image)

        resampled_image_array = sitk.GetArrayFromImage(resampled_image)
        return resampled_image_array, best_series_file_names


core = Core()

def get_core():
    return core