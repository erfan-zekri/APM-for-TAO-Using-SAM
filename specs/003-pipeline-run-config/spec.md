# Feature Specification: Pipeline Run Configuration & Parameter Documentation

**Feature Branch**: `003-pipeline-run-config`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "please create a new branch out of fix/major-revision, then I want to have a configuration file which configures each run. We have a lot of hard-coded values in our code in each step (e.g. hough circle transform, ratio, and etc.). I want to have a file to configure them. I also want to know what does each parameter do, so store their usage somewhere good and easy-to-access."

## Clarifications

### Session 2026-12-02

- Q: When a setting is defined in both the run configuration file and `.env` / environment variables, which source should take precedence? → A: Strict split with no overlap — `.env` holds only machine-specific paths, and the run configuration file exclusively holds all run toggles and algorithmic parameters.
- Q: How should a user choose which run configuration file to use when launching the pipeline? → A: Specify a config path via CLI argument (highest priority), fall back to an environment variable if set, or use the project's default config file when neither is provided.
- Q: When result saving is enabled, how should the effective configuration snapshot be stored in the results directory? → A: Per-run timestamped subfolder — place each run's outputs and its configuration snapshot together inside a new timestamped subfolder under the results directory.
- Q: Where and how should parameter usage documentation be stored so it is easiest for you to access? → A: Dedicated parameter guide linked from the project README, paired with concise inline descriptions in the default configuration file.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Configure Every Pipeline Step for a Run (Priority: P1)

Researchers and clinicians can specify a run configuration file before executing the proptosis measurement pipeline so they can adjust parameters across all processing stages—batch/run controls, 3D head-tilt rotation correction, CT image windowing and preprocessing, anatomical landmark detection and slice symmetry filtering, eye-region cropping, Hough circle detection, globe segmentation and circularity filtering, and clinical ophthalmopathy classification—without editing source code.

**Why this priority**: Eliminating hard-coded parameters across the pipeline is the core requirement; without externalized per-run configuration, every experiment or parameter sensitivity study requires modifying code and risks inconsistent runs.

**Independent Test**: Can be fully tested by executing a pipeline run with the default configuration (verifying identical outputs to the baseline) and executing a second run with a custom configuration file overriding parameters across stages (verifying the overridden values govern execution).

**Acceptance Scenarios**:

1. **Given** a cohort of patient CT cases and the default run configuration, **When** the user executes the pipeline without custom overrides, **Then** the pipeline produces the exact same slice selections, segmentation quality scores, proptosis distances, and ophthalmopathy classifications as the pre-change baseline.
2. **Given** a custom configuration file that overrides parameters in one or more stages (such as Hough circle radius bounds, slice symmetry ratio bounds, CT windowing values, or clinical distance threshold), **When** the user runs the pipeline with that configuration file, **Then** every affected stage uses the configured values rather than any fixed value.
3. **Given** a partial configuration file that specifies only a subset of parameters, **When** the user runs the pipeline, **Then** all omitted parameters automatically fall back to their documented default values.

---

### User Story 2 - Understand Parameter Purpose and Impact via Accessible Documentation (Priority: P2)

Researchers and clinicians can open an easy-to-find parameter reference guide (as well as concise inline descriptions in the default configuration file) to see what each parameter does, which pipeline step uses it, its default value, its valid range or allowed values, and how increasing or decreasing it affects pipeline behavior and clinical measurements.

**Why this priority**: Exposing dozens of imaging, registration, and segmentation parameters without clear explanations would make tuning error-prone; accessible documentation ensures researchers can tune runs safely without reading source code.

**Independent Test**: Can be fully tested by reviewing the parameter reference guide and default configuration file to verify that every configurable parameter is documented with its stage, plain-language purpose, default value, valid constraints, and practical impact.

**Acceptance Scenarios**:

1. **Given** a user wants to adjust circle detection or slice filtering behavior, **When** they consult the parameter reference guide, **Then** they can locate the relevant pipeline step, read what each parameter controls, see its default value and valid range, and understand the effect of increasing or decreasing it without inspecting source code.
2. **Given** a user opens the default configuration file to create a custom run profile, **When** they read the file, **Then** each section and parameter includes a concise inline description and a direct pointer to the full parameter reference guide.

---

### User Story 3 - Validate Configuration Early and Record Settings per Run (Priority: P3)

Before processing any patient cases, the system validates the supplied configuration (rejecting unknown keys, wrong types, or out-of-range values with clear messages identifying the parameter and problem), and when run results are saved, records the exact effective configuration used for that run alongside the outputs so experiments remain reproducible and auditable.

**Why this priority**: Failing fast on invalid configuration prevents wasted compute time on long CT batches, and saving the effective configuration per run guarantees that experimental results can always be traced and reproduced.

**Independent Test**: Can be fully tested by supplying invalid configuration inputs (verifying early rejection with a clear message before case processing) and by running a case with result saving enabled (verifying an effective configuration snapshot is written alongside the output artifacts).

**Acceptance Scenarios**:

1. **Given** a configuration file containing an unknown parameter name, wrong value type, or contradictory bounds (such as a minimum radius greater than or equal to the maximum radius), **When** the user starts the pipeline, **Then** execution stops before processing any patient case and reports a clear error identifying the offending parameter and expected constraint.
2. **Given** a valid configuration file and result saving enabled, **When** the pipeline completes a run, **Then** a new timestamped subfolder is created under the results directory containing both that run's output artifacts and a snapshot of the exact effective configuration used for that run.

---

### Edge Cases

- What happens when the specified configuration file path does not exist or cannot be read? The system stops immediately with a clear error indicating the missing or unreadable path before processing any cases.
- What happens when a configuration file is malformed, empty, or cannot be parsed? The system stops immediately with a clear syntax/parsing error rather than silently falling back to defaults.
- What happens when a partial configuration file omits an entire stage section or individual parameters within a section? Omitted sections and parameters safely inherit their documented defaults.
- What happens when a parameter value violates domain or mathematical constraints (e.g., negative radius, `min_radius >= max_radius`, lower symmetry ratio `>=` upper symmetry ratio, non-positive thresholds, non-positive window width, or unknown/misspelled parameter names)? Validation rejects the configuration at startup and names the invalid parameter and rule violated.
- What happens when a user places a run toggle or algorithmic parameter in environment settings or places a machine-specific path in the run configuration file? Because responsibilities are strictly separated with no overlap, the system ignores legacy run/algorithmic environment variables (or warns if set) and rejects unexpected path keys in the run configuration file during startup validation.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST allow users to configure a pipeline run using a single human-readable configuration file without modifying source code.
- **FR-002**: System MUST externalize previously hard-coded operational and algorithmic parameters across all pipeline stages into the configuration file, organized logically by pipeline stage:
  1. Run and batch controls (cohort/case filtering, case range bounds, result saving toggles, top-K candidate selection)
  2. 3D head-tilt rotation correction (bone intensity bounds, registration metric and sampling settings, optimizer iterations, learning rate, and convergence settings, multi-resolution pyramid levels, default resampled fill value)
  3. CT preprocessing and thresholding (window width and level, smoothing kernel sizes, binary bone threshold, edge-detection lower and upper thresholds, morphological dilation kernel size and iterations)
  4. Anatomical landmark detection and slice filtering (minimum landmark separation distance, zygomatic tip refinement tolerance, symmetry ratio lower and upper bounds, regular-to-edge triangle area ratio minimum, consecutive valid slice tolerance)
  5. Eye-region cropping and circle detection (bounding-box padding and offset ratios, smoothing kernel, Hough circle accumulator resolution, minimum center distance factor, edge and accumulator thresholds, minimum and maximum circle radius)
  6. Globe segmentation and quality validation (segmentation model variant, compute device selection, minimum circularity score threshold)
  7. Clinical proptosis classification (ophthalmopathy distance threshold in millimeters)
- **FR-003**: System MUST provide a complete default configuration whose values match the current baseline pipeline behavior so runs without custom overrides produce equivalent clinical measurements.
- **FR-004**: System MUST support partial configuration overrides where any omitted section or parameter automatically inherits its documented default value.
- **FR-005**: System MUST resolve the run configuration file path in the following priority order: (1) an explicit CLI argument provided at launch, (2) a designated configuration-path environment variable if set, and (3) the project's default configuration file when neither is provided.
- **FR-006**: System MUST validate all configuration values at startup before processing any patient cases, failing fast with a clear, human-readable error message naming the offending parameter, the reason it is invalid, and the expected constraint (including rejecting unknown/misspelled parameter names and cross-field contradictions such as a lower bound exceeding an upper bound).
- **FR-007**: System MUST enforce a strict, non-overlapping separation of responsibilities: environment-level settings (such as `.env` / environment variables) hold only machine-specific paths (dataset root, model checkpoint, reference volume, results output directory, and optional run configuration file path) across local, Colab, and Kaggle environments, while the run configuration file exclusively governs all run toggles, case filters, and algorithmic parameters.
- **FR-008**: System MUST provide a dedicated, standalone parameter reference document (linked prominently from the project README) organized by pipeline step that documents every configurable parameter's name, pipeline stage, plain-language purpose, default value, valid type/range, and practical effect of changing it.
- **FR-009**: The default/template configuration file MUST include concise inline descriptions for each section and parameter and point directly to the full parameter reference document.
- **FR-010**: When saving run results is enabled, the system MUST create a new per-run timestamped subfolder under the results directory and store both that run's output artifacts (CSVs, metadata, visual audit images) and a copy of the exact effective configuration used for that run together inside that subfolder so every experiment is isolated, self-documenting, and reproducible.
- **FR-011**: System MUST guarantee that no hard-coded algorithmic thresholds or magic numbers remain duplicated in pipeline logic once moved into the configuration model, establishing a single source of truth for defaults.

### Key Entities

- **Run Configuration**: The complete, structured set of parameters governing a single pipeline execution, grouped by pipeline stage.
- **Parameter Definition**: Metadata describing a single configurable setting, including its identifier, pipeline stage, plain-language purpose, default value, allowed range/constraints, and behavioral impact.
- **Parameter Reference Guide**: The human-readable documentation artifact cataloging all Parameter Definitions for researchers and clinicians.
- **Effective Run Snapshot**: The resolved run configuration (defaults merged with user overrides) persisted inside the run's timestamped results subfolder alongside the run's outputs for auditability and reproducibility.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of previously hard-coded algorithmic parameters across all 7 pipeline stages are controllable through the configuration file without editing any source code.
- **SC-002**: Running the pipeline with the default configuration produces identical clinical classification and proptosis measurements (0% regression in distance measurements and classifications) compared to the pre-change baseline on the same input cases.
- **SC-003**: A researcher can locate any pipeline parameter's purpose, default value, valid range, and effect in under 1 minute using the parameter reference guide without inspecting source code.
- **SC-004**: 100% of invalid configuration inputs (unknown keys, wrong types, out-of-range values, or contradictory min/max pairs) are detected and reported before patient case processing begins, with error messages identifying the exact parameter name.
- **SC-005**: 100% of saved pipeline runs include an effective configuration snapshot enabling exact reproduction of the run's parameter settings.

## Assumptions

- Users are researchers or clinical collaborators running the pipeline locally, in containers, or in notebook environments (Kaggle/Colab) who need to tune parameters across experiments without modifying code.
- Machine-specific deployment paths remain managed via environment settings for portability across local, container, Kaggle, and Colab environments, while all run toggles, case filters, and algorithmic parameters live exclusively in the run configuration file.
- Parameter defaults will preserve current baseline clinical behavior; tuning or optimizing the default values themselves is out of scope for this feature.
- Offline evaluation scripts and purely cosmetic visualization styling (such as plot colors or line widths) are out of scope unless they directly affect clinical measurements or pipeline stage outputs.
