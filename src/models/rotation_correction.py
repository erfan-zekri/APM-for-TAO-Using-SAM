import logging
import os
from pathlib import Path

import SimpleITK as sitk

from config.schema import RotationCorrectionConfig
from utils.dicom_utils import get_largest_dicom_series


class RotationCorrection:
    def __init__(
        self,
        config: RotationCorrectionConfig | None = None,
        correction_source_path: str | Path | None = None,
    ):
        self.config = config or RotationCorrectionConfig()
        resolved_source = (
            str(correction_source_path)
            if correction_source_path is not None
            else os.getenv("CORRECTION_SOURCE_PATH")
        )

        if not resolved_source:
            logging.error("Variable CORRECTION_SOURCE_PATH not set!")
            raise Exception("Variable CORRECTION_SOURCE_PATH not set!")

        self.correction_source, _, _ = get_largest_dicom_series(resolved_source)

    def correct(self, patient_img_path: str, save=False):
        moving_image, _, best_series_file_names = get_largest_dicom_series(
            patient_img_path
        )

        # Threshold to only include bone intensity values
        threshold_value = self.config.bone_threshold_min
        upper_threshold_value = self.config.bone_threshold_max

        # Apply threshold: only keep values between min and max bone intensity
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
        fixed_image = sitk.Cast(self.correction_source, sitk.sitkFloat32)
        moving_image = sitk.Cast(moving_image, sitk.sitkFloat32)

        fixed_image_thresholded = sitk.Cast(fixed_image_thresholded, sitk.sitkFloat32)
        moving_image_thresholded = sitk.Cast(moving_image_thresholded, sitk.sitkFloat32)

        # Initialize transform with rotation and translation (Euler3DTransform)
        initial_transform = sitk.CenteredTransformInitializer(
            fixed_image_thresholded,
            moving_image_thresholded,
            sitk.Euler3DTransform(),
            sitk.CenteredTransformInitializerFilter.MOMENTS,
        )

        # Set up registration
        registration_method = sitk.ImageRegistrationMethod()
        registration_method.SetMetricAsMattesMutualInformation(
            self.config.mi_histogram_bins
        )
        registration_method.SetMetricSamplingStrategy(registration_method.RANDOM)
        registration_method.SetMetricSamplingPercentage(
            self.config.metric_sampling_percentage
        )
        registration_method.SetInterpolator(sitk.sitkLinear)
        registration_method.SetOptimizerAsGradientDescent(
            learningRate=self.config.learning_rate,
            numberOfIterations=self.config.number_of_iterations,
            convergenceMinimumValue=self.config.convergence_minimum_value,
            convergenceWindowSize=self.config.convergence_window_size,
        )
        registration_method.SetOptimizerScalesFromJacobian()
        registration_method.SetShrinkFactorsPerLevel(
            self.config.shrink_factors_per_level
        )
        registration_method.SetSmoothingSigmasPerLevel(
            self.config.smoothing_sigmas_per_level
        )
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
        resampler.SetDefaultPixelValue(self.config.default_pixel_value)
        resampler.SetTransform(rotation_only)
        resampled_image = resampler.Execute(moving_image)

        if save:
            output_path = os.path.join(patient_img_path, "rotation_corrected.nii")
            sitk.WriteImage(resampled_image, output_path)
            logging.info(f"Saved rotation-corrected image to: {output_path}")

        resampled_image_array = sitk.GetArrayFromImage(resampled_image)
        return resampled_image_array, best_series_file_names
