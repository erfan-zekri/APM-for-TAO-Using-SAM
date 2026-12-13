# Pipeline Configuration & Parameter Reference Guide

This guide documents every configurable parameter in the Automated Proptosis Measurement (APM) pipeline, organized by processing stage.

## How Configuration Works

- **Machine-specific paths** (`ROOT_PATH`, `MODEL_PATH`, `CORRECTION_SOURCE_PATH`, `RESULTS_PATH`, and optional `CONFIG_PATH`) are stored exclusively in `.env` / environment variables.
- **Run toggles and algorithmic parameters** are stored exclusively in a TOML configuration file (default: [`config.default.toml`](../config.default.toml)).
- **Partial overrides**: Any omitted section or key automatically inherits its baseline default.
- **Resolution order**: `--config <path>` CLI argument → `CONFIG_PATH` environment variable → `config.default.toml`.
- **Reproducibility snapshots**: When `run.save_results = true`, each run writes to `<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/` and saves `effective_config.toml` alongside the CSVs, `metadata.txt`, and visual audit images.

---

## Stage 1: `[run]` — Batch Execution & Run Controls

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `run.apply_correction` | `false` | `bool` (`true`/`false`) | Enables 3D head-tilt rotation registration against `CORRECTION_SOURCE_PATH` before slice selection. | `true` aligns tilted heads (slower, requires `CORRECTION_SOURCE_PATH`); `false` uses raw DICOM slices. |
| `run.save_corrected` | `false` | `bool` | Writes the rotation-corrected 3D volume as `rotation_corrected.nii` inside each patient folder. | `true` aids visual debugging of registration at the cost of extra disk usage. |
| `run.save_results` | `false` | `bool` | Creates a timestamped run folder under `RESULTS_PATH` and saves CSVs, `metadata.txt`, audit PNGs, and `effective_config.toml`. | `true` persists full outputs; `false` runs inference without writing result artifacts. |
| `run.case_filters` | `[]` | `list[str]` (non-empty strings) | Restricts processing to the listed patient directory names. | Non-empty list runs only those cases; `[]` processes all cases. |
| `run.start_case` | `""` | `str` | Starts processing once sorted case iteration reaches this case name (inclusive). | Useful for resuming interrupted batches; `""` starts from the first case. |
| `run.end_case` | `""` | `str` | Stops processing once sorted case iteration reaches this case name (exclusive). | Useful for bounded batch slices; `""` runs through the last case. |
| `run.top_k_eyes` | `1` | `int` (`>= 1`) | Number of highest-area valid eye candidates retained per side (`Left`/`Right`) per case. | Increasing keeps more candidate slices/eyes in `metadata.txt` and PNG outputs. |

---

## Stage 2: `[rotation_correction]` — 3D Head-Tilt Registration

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `rotation_correction.bone_threshold_min` | `150.0` | `float` (`< bone_threshold_max`) | Lower Hounsfield Unit (HU) bound for extracting the skull bone mask prior to registration. | Raising excludes softer bone/cartilage; lowering includes denser soft tissue. |
| `rotation_correction.bone_threshold_max` | `3000.0` | `float` (`> bone_threshold_min`) | Upper HU bound for the registration bone mask. | Lowering clips metallic/dental artifacts; raising includes extreme high-intensity voxels. |
| `rotation_correction.mi_histogram_bins` | `100` | `int` (`>= 1`) | Number of histogram bins used by Mattes Mutual Information similarity metric. | More bins capture finer intensity detail but require more samples and compute. |
| `rotation_correction.metric_sampling_percentage` | `0.1` | `float` (`(0.0, 1.0]`) | Fraction of voxels randomly sampled to evaluate registration metric per iteration. | Increasing improves stability/accuracy at linear runtime cost; decreasing speeds up registration. |
| `rotation_correction.learning_rate` | `0.5` | `float` (`> 0.0`) | Step size for the gradient descent optimizer. | Too high causes oscillation/divergence; too low slows convergence. |
| `rotation_correction.number_of_iterations` | `400` | `int` (`>= 1`) | Maximum optimizer iterations per multi-resolution pyramid level. | Higher allows more refinement on large tilts; lower caps registration runtime. |
| `rotation_correction.convergence_minimum_value` | `1e-7` | `float` (`> 0.0`) | Minimum metric change threshold for early stopping. | Smaller values demand tighter convergence; larger values stop sooner. |
| `rotation_correction.convergence_window_size` | `20` | `int` (`>= 1`) | Number of recent iterations evaluated to check convergence stability. | Larger window prevents premature stopping on noisy steps. |
| `rotation_correction.shrink_factors_per_level` | `[4, 2, 1]` | `list[int]` (non-empty, each `>= 1`, same length as `smoothing_sigmas_per_level`) | Downsampling factors from coarse to fine pyramid levels. | Coarser initial levels handle larger head rotations before fine alignment. |
| `rotation_correction.smoothing_sigmas_per_level` | `[2.0, 1.0, 0.0]` | `list[float]` (non-empty, each `>= 0.0`, same length as `shrink_factors_per_level`) | Gaussian smoothing sigmas (in physical mm) applied at each pyramid level. | Larger early sigmas smooth local optima; `0.0` at final level preserves full detail. |
| `rotation_correction.default_pixel_value` | `0.0` | `float` | Intensity assigned to out-of-bounds voxels after resampling. | Should match background bone/air floor handling in downstream slicing. |

---

## Stage 3: `[preprocessing]` — CT Windowing, Thresholding & Edge Detection

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `preprocessing.window_width` | `400.0` | `float` (`> 0.0`) | CT window width (HU span) used when rendering orbital slices to 8-bit grayscale. | Wider window increases dynamic range but reduces soft-tissue contrast; narrower sharpens contrast. |
| `preprocessing.window_level` | `20.0` | `float` | CT window center (HU) for orbital soft-tissue rendering. | Shifting up emphasizes denser structures; shifting down emphasizes orbital fat/globe boundaries. |
| `preprocessing.ratio_clip_min` | `170.0` | `float` (`< ratio_clip_max`) | Lower HU clip applied before bone-contour extraction during slice symmetry scoring. | Raising suppresses non-bony structures; lowering retains thinner orbital bone edges. |
| `preprocessing.ratio_clip_max` | `1000.0` | `float` (`> ratio_clip_min`) | Upper HU clip applied before bone-contour extraction during slice symmetry scoring. | Lowering reduces glare from dense cortical bone/implants; raising preserves full bone range. |
| `preprocessing.bone_window_lower_threshold` | `200` | `int` (`>= 0`, `< bone_window_upper_threshold`) | Lower binary threshold on the 8-bit clipped bone image for slice ratio evaluation. | Raising isolates only the brightest bone contours; lowering includes fainter bone rims. |
| `preprocessing.bone_window_upper_threshold` | `2000` | `int` (`> bone_window_lower_threshold`) | Upper/maxval argument passed to `cv2.threshold` for bone-window binarization. | Kept above `255` for standard binary thresholding behavior. |
| `preprocessing.regular_blur_kernel_size` | `5` | `int` (odd, `>= 1`) | Gaussian blur kernel size applied before regular binary bone thresholding. | Larger kernels reduce pixel noise but can round sharp zygomatic tips. |
| `preprocessing.regular_binary_threshold` | `250` | `int` (`[0, 255]`) | Intensity cutoff on blurred windowed CT image to produce the regular bone mask. | Raising keeps only peak-intensity bone; lowering expands the bone mask. |
| `preprocessing.canny_blur_kernel_size` | `5` | `int` (odd, `>= 1`) | Gaussian blur kernel size applied before Canny edge detection. | Larger kernels suppress fine texture edges; `1` or `3` preserves finer edges. |
| `preprocessing.canny_threshold_low` | `250` | `int` (`[0, 255]`, `< canny_threshold_high`) | Lower hysteresis threshold for Canny edge detection. | Lowering connects weaker edges; raising keeps only strong bone boundaries. |
| `preprocessing.canny_threshold_high` | `255` | `int` (`[0, 255]`, `> canny_threshold_low`) | Upper hysteresis threshold for Canny edge detection. | Controls which strong edges seed hysteresis linking. |
| `preprocessing.canny_dilation_kernel_size` | `5` | `int` (`>= 1`) | Square morphological kernel size used to dilate Canny edges. | Larger kernels bridge wider gaps in broken bone contours. |
| `preprocessing.canny_dilation_iterations` | `1` | `int` (`>= 0`) | Number of dilation passes applied to the Canny edge map. | Increasing thickens and merges nearby edges; `0` disables dilation. |

---

## Stage 4: `[slice_filtering]` — Anatomical Landmarks & Slice Selection

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `slice_filtering.contour_min_top_distance` | `100.0` | `float` (`>= 0.0`) | Minimum Euclidean distance (px) required between the nose tip and each rough zygomatic tip. | Raising prevents picking points too close to the nose tip; lowering allows smaller heads. |
| `slice_filtering.zygomatic_tip_tolerance` | `25` | `int` (`>= 0`) | Horizontal search window (`±tolerance` px) around rough zygomatic estimates to refine tips. | Larger window searches wider laterally; `0` disables lateral refinement. |
| `slice_filtering.symmetry_ratio_min` | `0.8` | `float` (`> 0.0`, `< symmetry_ratio_max`) | Minimum acceptable left-to-right landmark leg length ratio for a symmetric ("green") slice. | Raising tightens symmetry requirement (fewer, straighter slices). |
| `slice_filtering.symmetry_ratio_max` | `1.2` | `float` (`> symmetry_ratio_min`) | Maximum acceptable left-to-right landmark leg length ratio for a symmetric slice. | Lowering tightens symmetry requirement; widening tolerates mild head tilt. |
| `slice_filtering.triangle_area_ratio_min` | `1.2` | `float` (`> 0.0`) | Minimum ratio of regular-threshold landmark triangle area to Canny triangle area. | Raising filters out slices where Canny and regular landmarks collapse together. |
| `slice_filtering.acceptable_bad_slices_in_streak` | `0` | `int` (`>= 0`) | Number of consecutive non-green slices tolerated inside the longest green slice sequence. | `0` requires strictly contiguous green slices; `>= 1` bridges isolated noisy slices. |

---

## Stage 5: `[circle_detection]` — Eye-Region Cropping & Hough Circle Transform

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `circle_detection.eye_region_bottom_offset_ratio` | `0.75` | `float` (`>= 0.0`) | Extends the orbital crop box below the zygomatic tip by `ratio * nose_to_zygomatic_y`. | Increasing includes more posterior orbital space; decreasing tightens the crop. |
| `circle_detection.eye_region_horizontal_padding_ratio` | `0.5` | `float` (`>= 0.0`) | Pads left/right crop bounds beyond the zygomatic tips by `ratio * nose_to_zygomatic_y`. | Increasing widens the search box laterally. |
| `circle_detection.eye_region_top_padding_ratio` | `0.5` | `float` (`>= 0.0`) | Pads top crop bound above the nose tip by `ratio * nose_to_zygomatic_y`. | Increasing extends the crop further anteriorly. |
| `circle_detection.blur_kernel_size` | `5` | `int` (odd, `>= 1`) | Gaussian blur kernel size applied to the cropped eye region before `cv2.HoughCircles`. | Larger kernels suppress noisy false circles; smaller kernels preserve sharp globe rims. |
| `circle_detection.hough_dp` | `1.0` | `float` (`> 0.0`) | Inverse ratio of Hough accumulator resolution to image resolution. | `1.0` uses full resolution; `> 1.0` coarsens accumulator (faster, less precise). |
| `circle_detection.hough_min_dist_divisor` | `4.0` | `float` (`> 0.0`) | Minimum distance between detected circle centers, computed as `image_rows / divisor`. | Larger divisor allows closer circles; smaller divisor enforces wider separation. |
| `circle_detection.hough_param1` | `50.0` | `float` (`> 0.0`) | Higher Canny edge threshold passed internally to `cv2.HoughCircles`. | Raising requires stronger globe edges; lowering detects fainter globe boundaries. |
| `circle_detection.hough_param2` | `30.0` | `float` (`> 0.0`) | Accumulator vote threshold for circle center detection. | Lowering finds more candidate circles (more false positives); raising is stricter. |
| `circle_detection.hough_min_radius` | `20` | `int` (`>= 1`, `< hough_max_radius`) | Minimum globe circle radius (px). | Raising rejects small non-globe artifacts; lowering allows smaller/pediatric globes. |
| `circle_detection.hough_max_radius` | `50` | `int` (`> hough_min_radius`) | Maximum globe circle radius (px). | Lowering rejects oversized orbital bone arcs; raising allows larger globes. |

---

## Stage 6: `[segmentation]` — SAM Inference & Circularity Filter

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `segmentation.model_type` | `"vit_h"` | `str` (`"vit_h"`, `"vit_l"`, `"vit_b"`) | Selects the Segment Anything Model (SAM) encoder architecture matching `MODEL_PATH`. | Must match the checkpoint file; smaller variants use less VRAM at potential accuracy tradeoff. |
| `segmentation.device` | `"cuda"` | `str` (`"cuda"`, `"cuda:<idx>"`, `"cpu"`) | PyTorch device used to run SAM inference. | Use `"cuda"` / `"cuda:0"` for GPU acceleration or `"cpu"` for CPU-only execution. |
| `segmentation.circle_score_threshold` | `0.8` | `float` (`(0.0, 1.0]`) | Minimum mask circularity (`contour_area / min_enclosing_circle_area`) to accept a globe mask. | Raising rejects irregular/leaking masks; lowering accepts slightly elongated masks. |

---

## Stage 7: `[classification]` — Proptosis Threshold

| Parameter | Default | Type & Valid Range | What It Does | Effect of Changing |
|---|---|---|---|---|
| `classification.proptosis_threshold_mm` | `5.0` | `float` (finite) | Signed distance cutoff (mm) from the interzygomatic line to the posterior-most globe point. Values below the cutoff are Proptosis Positive. | Raising the cutoff includes milder protrusion in the positive class. Lowering it requires more protrusion. |
