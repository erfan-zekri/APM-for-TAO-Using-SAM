<!--
Sync Impact Report
- Version change: N/A (template) → 1.0.0
- Modified principles:
  - [PRINCIPLE_1_NAME] → I. Clinical & Anatomical Measurement Fidelity (NON-NEGOTIABLE)
  - [PRINCIPLE_2_NAME] → II. Modular Domain-Driven Pipeline Architecture
  - [PRINCIPLE_3_NAME] → III. Deterministic Memory & Resource Lifecycle Management
  - [PRINCIPLE_4_NAME] → IV. Multi-Environment Reproducibility & Configuration-Driven Execution
  - [PRINCIPLE_5_NAME] → V. Quantitative Evaluation, Visual Auditability & Fault-Tolerant Observability
- Added sections:
  - Technical Stack & Clinical Data Constraints
  - Development Workflow & Quality Gates
- Removed sections: None
- Follow-up TODOs: None
-->
# APM-for-TAO-Using-SAM Constitution

## Core Principles

### I. Clinical & Anatomical Measurement Fidelity (NON-NEGOTIABLE)
- All proptosis measurements MUST be derived from physical DICOM metadata (`PixelSpacing`,
  `ImageOrientationPatient`, `StudyInstanceUID`, `SeriesNumber`, `InstanceNumber`) and MUST
  NOT rely solely on uncalibrated pixel counts for clinical classification.
- Slice selection MUST filter for the largest valid orbital CT series and select the longest
  consecutive sequence of anatomically symmetric slices ("green sequence") validated by
  zygomatic-nasal landmark ratios (`0.8 < ratio < 1.2`) and regular-to-Canny triangle area
  ratios (`>= 1.2`).
- Optional 3D head-tilt registration (`RotationCorrection` via SimpleITK `Euler3DTransform`
  and Mattes Mutual Information on bone-windowed 150 to 3000 HU volumes) MUST preserve
  physical spacing, origin, and direction without introducing translation distortion.
- Globe segmentation MUST combine geometric priors (Hough Circle detection for positive
  center and negative bounding-corner point prompts) with SAM (`vit_h`), retain the largest
  connected component, and enforce a minimum circularity threshold (`circle_score >= 0.8`).
- Proptosis distance MUST be computed as a signed Euclidean distance in both millimeters
  and pixels from the interzygomatic line to the posterior-most ("far-low") globe point,
  classifying ophthalmopathy against a configurable clinical threshold
  (`DISEASED_THRESHOLD`, default 5 mm).

**Rationale**: Clinical trustworthiness in Thyroid-Associated Ophthalmopathy (TAO)
diagnosis depends on reproducible anatomical landmarks, calibrated physical unit accuracy,
and protection against off-axis slices or fragmented segmentation masks.

### II. Modular Domain-Driven Pipeline Architecture
- The codebase MUST maintain a strict separation of responsibilities across domain models
  (`src/models/`: `Case`, `Slice`, `Eye`, `Circle`, `RotationCorrection`), shared
  computer-vision and segmentation utilities (`src/common/`, `src/utils/`), batch
  orchestration (`src/main.py`), and offline evaluation (`scripts/`).
- Domain classes MUST encapsulate their own stage of the anatomical hierarchy
  (`Case` -> `Slice` -> `Eye` -> `Circle`) and MUST NOT leak CLI or batch I/O concerns into
  anatomical or geometric calculation methods.
- All new pipeline stages (such as alternative CT windowing strategies, SAM1/SAM2
  backbones, or landmark refiners) MUST be implemented as modular, swappable components in
  `src/` rather than inline scripts or notebook-only code.

**Rationale**: Modular boundaries enable independent unit testing, debugging, and ablation
studies of individual pipeline stages (registration, slice filtering, circle detection,
SAM prompting, and distance geometry).

### III. Deterministic Memory & Resource Lifecycle Management
- Every domain object holding DICOM datasets, SimpleITK volumes, NumPy image arrays, or
  Matplotlib buffers (`Case`, `Slice`, `Eye`) MUST implement and invoke an explicit
  `.close()` method that releases object references and closes underlying file handles.
- Matplotlib figures MUST use a non-interactive backend (`Agg`) during batch execution and
  MUST be explicitly closed (`plt.close(fig)`) immediately after rendering to RGB buffers.
- Batch case processing MUST isolate each patient case inside a `try/except/finally` block
  that guarantees `case.close()`, `gc.collect()`, and memory telemetry (`tracemalloc` and
  `psutil` RSS snapshots) between cases.

**Rationale**: Orbital CT volumes and `vit_h` SAM inference operate under tight memory
ceilings (>= 6 GB VRAM and constrained system RAM on Kaggle and Google Colab); unreleased
buffers across sequential patient cases will cause out-of-memory failures.

### IV. Multi-Environment Reproducibility & Configuration-Driven Execution
- The pipeline MUST remain executable across all three supported environments: Kaggle
  notebooks, Google Colab, and local or Dockerized environments (`Python >= 3.8` / `3.12`,
  CUDA GPU `>= 6 GB`).
- All runtime paths, model checkpoints, thresholds, and execution toggles (`ROOT_PATH`,
  `MODEL_PATH`, `CORRECTION_SOURCE_PATH`, `APPLY_CORRECTION`, `SAVE_CORRECTED`,
  `SAVE_RESULTS`, `DISEASED_THRESHOLD`, `RESULTS_PATH`, `CASE_FILTERS`, `START_CASE`,
  `END_CASE`, `TOP_K_EYES`) MUST be externalized via environment variables documented in
  `.env.example` with safe fallback defaults.
- File path handling MUST be OS-agnostic (`pathlib.Path` or `os.path.normpath`) to support
  both Linux containers and Windows clinical workstations, and hardcoded local paths MUST
  NOT be introduced in `src/` or `scripts/`.

**Rationale**: Clinical collaborators and researchers execute the pipeline across diverse
cloud and local environments without modifying source code.

### V. Quantitative Evaluation, Visual Auditability & Fault-Tolerant Observability
- Every processed case when `SAVE_RESULTS=1` MUST produce both structured quantitative
  outputs (`{group_type}.csv` with bilateral pixel/mm distances and ophthalmopathy flags,
  plus per-case `metadata.txt` logging `circle_score` values) and visual audit artifacts
  (`Left_{idx}.png`, `Right_{idx}.png` overlaying the bone image, interzygomatic line,
  Hough circle prompt, SAM mask, and posterior globe point).
- Pipeline changes affecting segmentation or landmark geometry MUST be evaluated against
  clinical ground truth using `scripts/evaluate.py`, reporting classification metrics
  (Accuracy, Precision, Recall, F1, Confusion Matrix, FP/FN case lists) and regression
  metrics (MAE, MSE, RMSE) for Left Eye, Right Eye, and combined cohorts.
- Logging MUST use the centralized daily rotating file and console handler
  (`src/logs/loggging_format.py`), and a failure on an individual slice or patient case
  MUST be logged with diagnostic context without aborting the remaining cohort run.

**Rationale**: Medical AI systems require transparent visual evidence for clinician review
and rigorous quantitative regression tracking across healthy and diseased cohorts.

## Technical Stack & Clinical Data Constraints

- **Language & Core Stack**: Python >= 3.8 (3.12 in Docker), PyTorch + TorchVision (CUDA),
  Segment Anything (`segment-anything`, `vit_h` checkpoint), SimpleITK, pydicom, OpenCV
  (`opencv-python`), NumPy, Pandas, scikit-learn, Matplotlib, and psutil.
- **Input Data Contract**: Input datasets MUST follow the
  `Data/{Healthy|Diseased}/{PatientCase}/*.dcm` directory hierarchy containing orbital CT
  DICOM slices with valid `PixelSpacing` and `ImageOrientationPatient` tags.
- **Patient Privacy & Licensing**: Patient DICOM files and raw clinical ground-truth
  spreadsheets containing protected health information MUST NOT be committed to version
  control. All source code modifications MUST comply with the GNU Affero General Public
  License v3 (AGPL-3.0).

## Development Workflow & Quality Gates

- **Code Style & Linting**: All Python code MUST adhere to `.flake8` rules
  (`max-line-length = 88`, ignoring `E501,E203` for Black compatibility) and use explicit
  type annotations on public classes and methods.
- **Clinical Regression Gate**: Any modification to CT windowing, thresholding, landmark
  contour detection, circle detection, or SAM prompting MUST be benchmarked via
  `scripts/evaluate.py` across both `Diseased` and `Healthy` cohorts to verify no
  unintended degradation in False Positives, False Negatives, MAE/RMSE, or `None` ratio
  slices.
- **Resource Lifecycle Gate**: Modifications to `Case`, `Slice`, or `Eye` processing loops
  MUST verify via `mem_snapshot` logs that RSS and `tracemalloc` peak memory remain bounded
  across multi-case runs.

## Governance

- **Supremacy**: This Constitution supersedes ad-hoc conventions in notebooks or scratch
  scripts.
- **Amendment Procedure**: Any amendment to this Constitution MUST update
  `.specify/memory/constitution.md`, include a Sync Impact Report documenting modified
  principles and rationale, and be reviewed alongside dependent workflow templates.
- **Versioning Policy**: `CONSTITUTION_VERSION` follows Semantic Versioning (`MAJOR.MINOR.PATCH`):
  - `MAJOR`: Backward-incompatible governance changes, principle removals, or redefinitions.
  - `MINOR`: Addition of a new principle or section, or materially expanded requirements.
  - `PATCH`: Wording clarifications, typo fixes, or non-semantic refinements.
- **Compliance Review**: All feature specifications (`spec.md`), implementation plans
  (`plan.md`), task breakdowns (`tasks.md`), and code reviews MUST verify compliance with
  the Core Principles and Quality Gates defined in this document.

**Version**: 1.0.0 | **Ratified**: 2026-11-05 | **Last Amended**: 2026-11-05
