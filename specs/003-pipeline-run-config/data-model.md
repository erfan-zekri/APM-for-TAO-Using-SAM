# Data Model: Pipeline Run Configuration & Parameter Documentation

**Feature**: `003-pipeline-run-config` | **Date**: 2026-12-02

## 1. Overview

The configuration system separates **machine-specific paths** (`EnvironmentPaths`, sourced exclusively from `.env` / environment variables) from **run and algorithmic parameters** (`RunConfig`, sourced exclusively from a TOML configuration file with built-in baseline defaults).

```text
.env / OS Env (paths only) ──▶ EnvironmentPaths ──┐
                                                  ├──▶ Pipeline Startup (fail-fast validation)
CLI --config / CONFIG_PATH / config.default.toml ─┴──▶ RunConfig (7 stage sections, 39 fields)
                                                          │
                                                          ▼ (when run.save_results = true)
                                      <RESULTS_PATH>/run_YYYYMMDD_HHMMSS/effective_config.toml
```

---

## 2. `EnvironmentPaths`

| Field | Env Var | Type | Default | Constraint |
|---|---|---|---|---|
| `root_path` | `ROOT_PATH` | `Path` | *Required* | Must exist and be a directory |
| `model_path` | `MODEL_PATH` | `Path` | *Required* | Must exist and be a file |
| `correction_source_path` | `CORRECTION_SOURCE_PATH` | `Path \| None` | `None` | Required directory when `run.apply_correction = true` |
| `results_path` | `RESULTS_PATH` | `Path` | `Path("results")` | Writable parent directory when `run.save_results = true` |
| `config_path` | `CONFIG_PATH` | `Path \| None` | `None` | Optional fallback if `--config` CLI arg is omitted |

---

## 3. `RunConfig` (39 Parameters across 7 Stage Sections)

All defaults below match the pre-change pipeline baseline 1:1.

### 3.1 `[run]` — `RunSectionConfig` (7 fields)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `apply_correction` | `bool` | `False` | Must be `bool` |
| `save_corrected` | `bool` | `False` | Must be `bool` |
| `save_results` | `bool` | `False` | Must be `bool` |
| `case_filters` | `list[str]` | `[]` | List of non-empty strings |
| `start_case` | `str` | `""` | String |
| `end_case` | `str` | `""` | String |
| `top_k_eyes` | `int` | `1` | Integer `>= 1` |

### 3.2 `[rotation_correction]` — `RotationCorrectionConfig` (11 fields)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `bone_threshold_min` | `float` | `150.0` | Finite number; `< bone_threshold_max` |
| `bone_threshold_max` | `float` | `3000.0` | Finite number; `> bone_threshold_min` |
| `mi_histogram_bins` | `int` | `100` | Integer `>= 1` |
| `metric_sampling_percentage` | `float` | `0.1` | `0.0 < value <= 1.0` |
| `learning_rate` | `float` | `0.5` | `> 0.0` |
| `number_of_iterations` | `int` | `400` | Integer `>= 1` |
| `convergence_minimum_value` | `float` | `1e-7` | `> 0.0` |
| `convergence_window_size` | `int` | `20` | Integer `>= 1` |
| `shrink_factors_per_level` | `list[int]` | `[4, 2, 1]` | Non-empty list of ints `>= 1`; same length as `smoothing_sigmas_per_level` |
| `smoothing_sigmas_per_level` | `list[float]` | `[2.0, 1.0, 0.0]` | Non-empty list of floats `>= 0.0`; same length as `shrink_factors_per_level` |
| `default_pixel_value` | `float` | `0.0` | Finite number |

### 3.3 `[preprocessing]` — `PreprocessingConfig` (13 fields)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `window_width` | `float` | `400.0` | `> 0.0` |
| `window_level` | `float` | `20.0` | Finite number |
| `ratio_clip_min` | `float` | `170.0` | Finite number; `< ratio_clip_max` |
| `ratio_clip_max` | `float` | `1000.0` | Finite number; `> ratio_clip_min` |
| `bone_window_lower_threshold` | `int` | `200` | Integer `>= 0`; `< bone_window_upper_threshold` |
| `bone_window_upper_threshold` | `int` | `2000` | Integer `> bone_window_lower_threshold` |
| `regular_blur_kernel_size` | `int` | `5` | Odd integer `>= 1` |
| `regular_binary_threshold` | `int` | `250` | Integer in `[0, 255]` |
| `canny_blur_kernel_size` | `int` | `5` | Odd integer `>= 1` |
| `canny_threshold_low` | `int` | `250` | Integer in `[0, 255]`; `< canny_threshold_high` |
| `canny_threshold_high` | `int` | `255` | Integer in `[0, 255]`; `> canny_threshold_low` |
| `canny_dilation_kernel_size` | `int` | `5` | Integer `>= 1` |
| `canny_dilation_iterations` | `int` | `1` | Integer `>= 0` |

### 3.4 `[slice_filtering]` — `SliceFilteringConfig` (6 fields)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `contour_min_top_distance` | `float` | `100.0` | `>= 0.0` |
| `zygomatic_tip_tolerance` | `int` | `25` | Integer `>= 0` |
| `symmetry_ratio_min` | `float` | `0.8` | `> 0.0`; `< symmetry_ratio_max` |
| `symmetry_ratio_max` | `float` | `1.2` | `> symmetry_ratio_min` |
| `triangle_area_ratio_min` | `float` | `1.2` | `> 0.0` |
| `acceptable_bad_slices_in_streak` | `int` | `0` | Integer `>= 0` |

### 3.5 `[circle_detection]` — `CircleDetectionConfig` (10 fields)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `eye_region_bottom_offset_ratio` | `float` | `0.75` | `>= 0.0` |
| `eye_region_horizontal_padding_ratio` | `float` | `0.5` | `>= 0.0` |
| `eye_region_top_padding_ratio` | `float` | `0.5` | `>= 0.0` |
| `blur_kernel_size` | `int` | `5` | Odd integer `>= 1` |
| `hough_dp` | `float` | `1.0` | `> 0.0` |
| `hough_min_dist_divisor` | `float` | `4.0` | `> 0.0` |
| `hough_param1` | `float` | `50.0` | `> 0.0` |
| `hough_param2` | `float` | `30.0` | `> 0.0` |
| `hough_min_radius` | `int` | `20` | Integer `>= 1`; `< hough_max_radius` |
| `hough_max_radius` | `int` | `50` | Integer `> hough_min_radius` |

### 3.6 `[segmentation]` — `SegmentationConfig` (3 fields)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `model_type` | `str` | `"vit_h"` | One of `{"vit_h", "vit_l", "vit_b"}` |
| `device` | `str` | `"cuda"` | `"cuda"`, `"cpu"`, or `"cuda:<non-negative int>"` |
| `circle_score_threshold` | `float` | `0.8` | `0.0 < value <= 1.0` |

### 3.7 `[classification]` — `ClassificationConfig` (1 field)

| Field | Type | Default | Validation Rules |
|---|---|---|---|
| `diseased_threshold_mm` | `float` | `5.0` | Finite number |

---

## 4. `EffectiveRunSnapshot`

- **Representation**: Deterministic TOML serialization of the resolved `RunConfig` (all 7 sections and 51 total fields above — note: 7+11+13+6+10+3+1 = 51 fields across 7 sections).
- **Header Comments**: Includes UTC/local generation timestamp and the source configuration file path.
- **Storage Location**: `<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/effective_config.toml` when `run.save_results = true`.
