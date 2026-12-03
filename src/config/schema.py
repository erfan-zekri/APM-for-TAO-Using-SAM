"""Typed configuration schema and validation rules for the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import re

VALID_SAM_MODEL_TYPES = frozenset({"vit_h", "vit_l", "vit_b"})
_CUDA_DEVICE_RE = re.compile(r"^cuda(:\d+)?$")


class ConfigValidationError(ValueError):
    """Raised when configuration loading or validation fails."""


def _is_finite_number(value: float) -> bool:
    return math.isfinite(float(value))


@dataclass(frozen=True)
class EnvironmentPaths:
    """Machine-specific paths sourced exclusively from .env / environment."""

    root_path: Path
    model_path: Path
    correction_source_path: Path | None = None
    results_path: Path = Path("results")
    config_path: Path | None = None


@dataclass(frozen=True)
class RunSectionConfig:
    """Batch execution controls and case selection settings."""

    apply_correction: bool = False
    save_corrected: bool = False
    save_results: bool = False
    case_filters: list[str] = field(default_factory=list)
    start_case: str = ""
    end_case: str = ""
    top_k_eyes: int = 1

    def validate(self) -> None:
        if self.top_k_eyes < 1:
            raise ConfigValidationError("run.top_k_eyes must be >= 1.")
        for idx, name in enumerate(self.case_filters):
            if not name.strip():
                raise ConfigValidationError(
                    f"run.case_filters[{idx}] must be a non-empty string."
                )


@dataclass(frozen=True)
class RotationCorrectionConfig:
    """Parameters for 3D head-tilt rotation registration."""

    bone_threshold_min: float = 150.0
    bone_threshold_max: float = 3000.0
    mi_histogram_bins: int = 100
    metric_sampling_percentage: float = 0.1
    learning_rate: float = 0.5
    number_of_iterations: int = 400
    convergence_minimum_value: float = 1e-7
    convergence_window_size: int = 20
    shrink_factors_per_level: list[int] = field(default_factory=lambda: [4, 2, 1])
    smoothing_sigmas_per_level: list[float] = field(
        default_factory=lambda: [2.0, 1.0, 0.0]
    )
    default_pixel_value: float = 0.0

    def validate(self) -> None:
        if not _is_finite_number(self.bone_threshold_min):
            raise ConfigValidationError(
                "rotation_correction.bone_threshold_min must be finite."
            )
        if not _is_finite_number(self.bone_threshold_max):
            raise ConfigValidationError(
                "rotation_correction.bone_threshold_max must be finite."
            )
        if self.bone_threshold_min >= self.bone_threshold_max:
            raise ConfigValidationError(
                "rotation_correction.bone_threshold_min must be < "
                "rotation_correction.bone_threshold_max."
            )
        if self.mi_histogram_bins < 1:
            raise ConfigValidationError(
                "rotation_correction.mi_histogram_bins must be >= 1."
            )
        if not (0.0 < self.metric_sampling_percentage <= 1.0):
            raise ConfigValidationError(
                "rotation_correction.metric_sampling_percentage must be in (0.0, 1.0]."
            )
        if not (_is_finite_number(self.learning_rate) and self.learning_rate > 0.0):
            raise ConfigValidationError(
                "rotation_correction.learning_rate must be > 0.0."
            )
        if self.number_of_iterations < 1:
            raise ConfigValidationError(
                "rotation_correction.number_of_iterations must be >= 1."
            )
        if not (
            _is_finite_number(self.convergence_minimum_value)
            and self.convergence_minimum_value > 0.0
        ):
            raise ConfigValidationError(
                "rotation_correction.convergence_minimum_value must be > 0.0."
            )
        if self.convergence_window_size < 1:
            raise ConfigValidationError(
                "rotation_correction.convergence_window_size must be >= 1."
            )
        if not self.shrink_factors_per_level:
            raise ConfigValidationError(
                "rotation_correction.shrink_factors_per_level must be non-empty."
            )
        if any(f < 1 for f in self.shrink_factors_per_level):
            raise ConfigValidationError(
                "rotation_correction.shrink_factors_per_level elements must be >= 1."
            )
        if not self.smoothing_sigmas_per_level:
            raise ConfigValidationError(
                "rotation_correction.smoothing_sigmas_per_level must be non-empty."
            )
        if any(
            not _is_finite_number(s) or s < 0.0 for s in self.smoothing_sigmas_per_level
        ):
            raise ConfigValidationError(
                "rotation_correction.smoothing_sigmas_per_level elements must be "
                ">= 0.0 and finite."
            )
        if len(self.shrink_factors_per_level) != len(self.smoothing_sigmas_per_level):
            raise ConfigValidationError(
                "rotation_correction.shrink_factors_per_level and "
                "rotation_correction.smoothing_sigmas_per_level must have the same "
                "length."
            )
        if not _is_finite_number(self.default_pixel_value):
            raise ConfigValidationError(
                "rotation_correction.default_pixel_value must be finite."
            )


@dataclass(frozen=True)
class PreprocessingConfig:
    """Parameters for CT windowing, thresholding, and edge detection."""

    window_width: float = 400.0
    window_level: float = 20.0
    ratio_clip_min: float = 170.0
    ratio_clip_max: float = 1000.0
    bone_window_lower_threshold: int = 200
    bone_window_upper_threshold: int = 2000
    regular_blur_kernel_size: int = 5
    regular_binary_threshold: int = 250
    canny_blur_kernel_size: int = 5
    canny_threshold_low: int = 250
    canny_threshold_high: int = 255
    canny_dilation_kernel_size: int = 5
    canny_dilation_iterations: int = 1

    def validate(self) -> None:
        if not (_is_finite_number(self.window_width) and self.window_width > 0.0):
            raise ConfigValidationError("preprocessing.window_width must be > 0.0.")
        if not _is_finite_number(self.window_level):
            raise ConfigValidationError("preprocessing.window_level must be finite.")
        if not _is_finite_number(self.ratio_clip_min):
            raise ConfigValidationError("preprocessing.ratio_clip_min must be finite.")
        if not _is_finite_number(self.ratio_clip_max):
            raise ConfigValidationError("preprocessing.ratio_clip_max must be finite.")
        if self.ratio_clip_min >= self.ratio_clip_max:
            raise ConfigValidationError(
                "preprocessing.ratio_clip_min must be < preprocessing.ratio_clip_max."
            )
        if self.bone_window_lower_threshold < 0:
            raise ConfigValidationError(
                "preprocessing.bone_window_lower_threshold must be >= 0."
            )
        if self.bone_window_lower_threshold >= self.bone_window_upper_threshold:
            raise ConfigValidationError(
                "preprocessing.bone_window_lower_threshold must be < "
                "preprocessing.bone_window_upper_threshold."
            )
        if (
            self.regular_blur_kernel_size < 1
            or self.regular_blur_kernel_size % 2 == 0
        ):
            raise ConfigValidationError(
                "preprocessing.regular_blur_kernel_size must be an odd integer >= 1."
            )
        if not (0 <= self.regular_binary_threshold <= 255):
            raise ConfigValidationError(
                "preprocessing.regular_binary_threshold must be in [0, 255]."
            )
        if self.canny_blur_kernel_size < 1 or self.canny_blur_kernel_size % 2 == 0:
            raise ConfigValidationError(
                "preprocessing.canny_blur_kernel_size must be an odd integer >= 1."
            )
        if not (0 <= self.canny_threshold_low <= 255):
            raise ConfigValidationError(
                "preprocessing.canny_threshold_low must be in [0, 255]."
            )
        if not (0 <= self.canny_threshold_high <= 255):
            raise ConfigValidationError(
                "preprocessing.canny_threshold_high must be in [0, 255]."
            )
        if self.canny_threshold_low >= self.canny_threshold_high:
            raise ConfigValidationError(
                "preprocessing.canny_threshold_low must be < "
                "preprocessing.canny_threshold_high."
            )
        if self.canny_dilation_kernel_size < 1:
            raise ConfigValidationError(
                "preprocessing.canny_dilation_kernel_size must be >= 1."
            )
        if self.canny_dilation_iterations < 0:
            raise ConfigValidationError(
                "preprocessing.canny_dilation_iterations must be >= 0."
            )


@dataclass(frozen=True)
class SliceFilteringConfig:
    """Parameters for landmark detection and valid slice sequence selection."""

    contour_min_top_distance: float = 100.0
    zygomatic_tip_tolerance: int = 25
    symmetry_ratio_min: float = 0.8
    symmetry_ratio_max: float = 1.2
    triangle_area_ratio_min: float = 1.2
    acceptable_bad_slices_in_streak: int = 0

    def validate(self) -> None:
        if not (
            _is_finite_number(self.contour_min_top_distance)
            and self.contour_min_top_distance >= 0.0
        ):
            raise ConfigValidationError(
                "slice_filtering.contour_min_top_distance must be >= 0.0."
            )
        if self.zygomatic_tip_tolerance < 0:
            raise ConfigValidationError(
                "slice_filtering.zygomatic_tip_tolerance must be >= 0."
            )
        if not (
            _is_finite_number(self.symmetry_ratio_min)
            and self.symmetry_ratio_min > 0.0
        ):
            raise ConfigValidationError(
                "slice_filtering.symmetry_ratio_min must be > 0.0."
            )
        if not _is_finite_number(self.symmetry_ratio_max):
            raise ConfigValidationError(
                "slice_filtering.symmetry_ratio_max must be finite."
            )
        if self.symmetry_ratio_min >= self.symmetry_ratio_max:
            raise ConfigValidationError(
                "slice_filtering.symmetry_ratio_min must be < "
                "slice_filtering.symmetry_ratio_max."
            )
        if not (
            _is_finite_number(self.triangle_area_ratio_min)
            and self.triangle_area_ratio_min > 0.0
        ):
            raise ConfigValidationError(
                "slice_filtering.triangle_area_ratio_min must be > 0.0."
            )
        if self.acceptable_bad_slices_in_streak < 0:
            raise ConfigValidationError(
                "slice_filtering.acceptable_bad_slices_in_streak must be >= 0."
            )


@dataclass(frozen=True)
class CircleDetectionConfig:
    """Parameters for orbital eye-region cropping and Hough circle detection."""

    eye_region_bottom_offset_ratio: float = 0.75
    eye_region_horizontal_padding_ratio: float = 0.5
    eye_region_top_padding_ratio: float = 0.5
    blur_kernel_size: int = 5
    hough_dp: float = 1.0
    hough_min_dist_divisor: float = 4.0
    hough_param1: float = 50.0
    hough_param2: float = 30.0
    hough_min_radius: int = 20
    hough_max_radius: int = 50

    def validate(self) -> None:
        for attr in (
            "eye_region_bottom_offset_ratio",
            "eye_region_horizontal_padding_ratio",
            "eye_region_top_padding_ratio",
        ):
            val = getattr(self, attr)
            if not (_is_finite_number(val) and val >= 0.0):
                raise ConfigValidationError(f"circle_detection.{attr} must be >= 0.0.")
        if self.blur_kernel_size < 1 or self.blur_kernel_size % 2 == 0:
            raise ConfigValidationError(
                "circle_detection.blur_kernel_size must be an odd integer >= 1."
            )
        for attr in (
            "hough_dp",
            "hough_min_dist_divisor",
            "hough_param1",
            "hough_param2",
        ):
            val = getattr(self, attr)
            if not (_is_finite_number(val) and val > 0.0):
                raise ConfigValidationError(f"circle_detection.{attr} must be > 0.0.")
        if self.hough_min_radius < 1:
            raise ConfigValidationError(
                "circle_detection.hough_min_radius must be >= 1."
            )
        if self.hough_min_radius >= self.hough_max_radius:
            raise ConfigValidationError(
                "circle_detection.hough_min_radius must be < "
                "circle_detection.hough_max_radius."
            )


@dataclass(frozen=True)
class SegmentationConfig:
    """Parameters for SAM globe segmentation and circularity filtering."""

    model_type: str = "vit_h"
    device: str = "cuda"
    circle_score_threshold: float = 0.8

    def validate(self) -> None:
        if self.model_type not in VALID_SAM_MODEL_TYPES:
            raise ConfigValidationError(
                "segmentation.model_type must be one of "
                f"{sorted(VALID_SAM_MODEL_TYPES)}."
            )
        if self.device != "cpu" and not _CUDA_DEVICE_RE.match(self.device):
            raise ConfigValidationError(
                "segmentation.device must be 'cpu', 'cuda', or 'cuda:<index>'."
            )
        if not (
            _is_finite_number(self.circle_score_threshold)
            and 0.0 < self.circle_score_threshold <= 1.0
        ):
            raise ConfigValidationError(
                "segmentation.circle_score_threshold must be in (0.0, 1.0]."
            )


@dataclass(frozen=True)
class ClassificationConfig:
    """Parameters for clinical ophthalmopathy classification."""

    diseased_threshold_mm: float = 5.0

    def validate(self) -> None:
        if not _is_finite_number(self.diseased_threshold_mm):
            raise ConfigValidationError(
                "classification.diseased_threshold_mm must be finite."
            )


@dataclass(frozen=True)
class RunConfig:
    """Top-level configuration object composing all 7 pipeline stages."""

    run: RunSectionConfig = field(default_factory=RunSectionConfig)
    rotation_correction: RotationCorrectionConfig = field(
        default_factory=RotationCorrectionConfig
    )
    preprocessing: PreprocessingConfig = field(default_factory=PreprocessingConfig)
    slice_filtering: SliceFilteringConfig = field(default_factory=SliceFilteringConfig)
    circle_detection: CircleDetectionConfig = field(
        default_factory=CircleDetectionConfig
    )
    segmentation: SegmentationConfig = field(default_factory=SegmentationConfig)
    classification: ClassificationConfig = field(default_factory=ClassificationConfig)

    def validate(self) -> None:
        self.run.validate()
        self.rotation_correction.validate()
        self.preprocessing.validate()
        self.slice_filtering.validate()
        self.circle_detection.validate()
        self.segmentation.validate()
        self.classification.validate()
