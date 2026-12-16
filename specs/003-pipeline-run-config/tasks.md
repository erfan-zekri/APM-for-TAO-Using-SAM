---

description: "Task list for Pipeline Run Configuration & Parameter Documentation"
---

# Tasks: Pipeline Run Configuration & Parameter Documentation

**Input**: Design documents from `/specs/003-pipeline-run-config/`

**Prerequisites**: `plan.md` (required), `spec.md` (required for user stories), `research.md`, `data-model.md`, `contracts/cli-and-config-contract.md`, `quickstart.md`

**Tests**: Unit and contract tests are included for configuration loading, validation, snapshot serialization, and documentation parity (`tests/test_config.py`).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `US1`, `US2`, `US3`)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `tests/`, `docs/` at repository root

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize package and directory layout and align environment template with the strict path-only `.env` split.

- [X] T001 Create `src/config/` package directory (`src/config/__init__.py`) and `docs/` directory per `specs/003-pipeline-run-config/plan.md`
- [X] T002 [P] Update `.env.example` to contain only machine-specific paths (`ROOT_PATH`, `MODEL_PATH`, `CORRECTION_SOURCE_PATH`, `RESULTS_PATH`, and optional `CONFIG_PATH`) with comments noting that run toggles and algorithmic parameters moved to `config.default.toml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core configuration schema, loader, and lazy SAM initialization that block all user stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Define `EnvironmentPaths`, `RunSectionConfig`, `RotationCorrectionConfig`, `PreprocessingConfig`, `SliceFilteringConfig`, `CircleDetectionConfig`, `SegmentationConfig`, `ClassificationConfig`, and `RunConfig` dataclasses in `src/config/schema.py` with all 51 baseline defaults from `specs/003-pipeline-run-config/data-model.md`
- [X] T004 Implement TOML loading, 3-tier config path resolution (`--config` > `CONFIG_PATH` > `config.default.toml`), partial override merging into defaults, and `load_environment_paths()` (logging a startup warning when legacy env vars `APPLY_CORRECTION`, `SAVE_CORRECTED`, `SAVE_RESULTS`, `DISEASED_THRESHOLD`, `CASE_FILTERS`, `START_CASE`, `END_CASE`, `TOP_K_EYES` are set) in `src/config/loader.py`, and export the public API in `src/config/__init__.py`
- [X] T005 [P] Refactor `src/common/segmentation.py` to remove import-time `load_model()` execution and provide lazy initialization via `configure_segmentation(model_type, device, model_path)` so startup validation runs before loading the SAM checkpoint and domain modules can be imported in CPU-only tests

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Configure Every Pipeline Step for a Run (Priority: P1) 🎯 MVP

**Goal**: Externalize all hard-coded algorithmic and run parameters across all 7 pipeline stages into `RunConfig` and `config.default.toml` with 100% baseline parity.

**Independent Test**: Execute the pipeline with `config.default.toml` (producing identical outputs to the baseline) and with a partial custom TOML file overriding stage parameters (verifying overridden values govern execution while omitted parameters inherit defaults).

### Implementation for User Story 1

- [X] T006 [P] [US1] Refactor `src/models/rotation_correction.py` to accept `RotationCorrectionConfig` and `correction_source_path: Path`, replacing all 11 hard-coded registration and thresholding constants (`150`, `3000`, `100`, `0.1`, `0.5`, `400`, `1e-7`, `20`, `[4, 2, 1]`, `[2, 1, 0]`, `0`)
- [X] T007 [P] [US1] Refactor `src/models/eye.py` to accept `SegmentationConfig` (`circle_score_threshold`) and `ClassificationConfig` (`diseased_threshold_mm`), removing module-level `DISEASED_THRESHOLD` env read and hard-coded `self.CIRCLE_THRESHOLD = 0.8`
- [X] T008 [P] [US1] Refactor `src/models/slice.py` to accept `PreprocessingConfig`, `SliceFilteringConfig`, `CircleDetectionConfig`, `SegmentationConfig`, `ClassificationConfig`, and `apply_correction: bool`, replacing all hard-coded windowing, ratio clipping (`170`, `1000`), bone window thresholding (`200`, `2000`), Gaussian blur (`5`), binary threshold (`250`), Canny (`250`, `255`, dilation `5`, iterations `1`), contour distance (`100`), zygomatic tolerance (`25`), symmetry ratio (`0.8`, `1.2`), triangle area ratio (`1.2`), eye-region padding ratios (`0.75`, `0.5`, `0.5`), and Hough circle constants (`5`, `1`, `rows / 4`, `50`, `30`, `20`, `50`), and removing `os.getenv("APPLY_CORRECTION")`
- [X] T009 [US1] Refactor `src/models/case.py` to accept `RunConfig`, replacing module-level `TOP_K_EYES` env read, `os.getenv("SAVE_CORRECTED")`, hard-coded `slice.process(400, 20, ...)`, and `num_of_acceptable_bad = 0` with values from `RunConfig`
- [X] T010 [US1] Refactor `src/main.py` to parse `--config` via `argparse`, load `EnvironmentPaths` and `RunConfig` via `src/config/`, call `configure_segmentation()`, instantiate `RotationCorrection` when `config.run.apply_correction` is true, and pass `RunConfig` to `Case` (removing legacy env reads for `SAVE_RESULTS`, `CASE_FILTERS`, `START_CASE`, `END_CASE`, `APPLY_CORRECTION`)
- [X] T011 [US1] Create `config.default.toml` at repository root containing all 7 TOML tables (`[run]`, `[rotation_correction]`, `[preprocessing]`, `[slice_filtering]`, `[circle_detection]`, `[segmentation]`, `[classification]`) and all 51 baseline default values matching `src/config/schema.py`

**Checkpoint**: User Story 1 is fully functional and testable independently.

---

## Phase 4: User Story 2 - Understand Parameter Purpose and Impact via Accessible Documentation (Priority: P2)

**Goal**: Provide clear, accessible documentation explaining every parameter's purpose, default, valid range, and practical effect without requiring source code inspection.

**Independent Test**: Review `docs/parameters.md`, `config.default.toml`, and `README.md` to confirm all 51 parameters across all 7 stages are documented with purpose, default, valid constraints, and increasing/decreasing impact.

### Implementation for User Story 2

- [X] T012 [P] [US2] Write `docs/parameters.md` organized by the 7 pipeline stages, documenting all 51 parameters with dotted name, default value, type and valid range, plain-language purpose, and practical effect of increasing or decreasing it
- [X] T013 [P] [US2] Add concise `#` inline comments for every section and parameter in `config.default.toml`, plus a header note linking directly to `docs/parameters.md`
- [X] T014 [P] [US2] Update `README.md` with a prominent link to `docs/parameters.md`, documentation of the `.env` (machine-specific paths only) vs. `config.toml` (run toggles and algorithmic parameters) split, and `--config` / `CONFIG_PATH` usage examples

**Checkpoint**: User Story 2 is complete and independently verifiable.

---

## Phase 5: User Story 3 - Validate Configuration Early and Record Settings per Run (Priority: P3)

**Goal**: Fail fast at startup on any invalid configuration input and persist an `effective_config.toml` snapshot inside a per-run timestamped subfolder whenever `run.save_results = true`.

**Independent Test**: Supply invalid TOML/types/bounds/unknown keys to verify immediate startup rejection with dotted key names, run with `save_results = true` to verify `<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/effective_config.toml` creation, and run `tests/test_config.py`.

### Implementation for User Story 3

- [X] T015 [P] [US3] Implement strict startup validation in `src/config/loader.py` and `src/config/schema.py` enforcing all `specs/003-pipeline-run-config/data-model.md` constraints: strict types (`bool` distinct from `int`), rejecting unknown sections/keys and machine-path keys (`root_path`, `model_path`, `correction_source_path`, `results_path`, `config_path`), `top_k_eyes >= 1`, `bone_threshold_min < bone_threshold_max`, `mi_histogram_bins >= 1`, `0.0 < metric_sampling_percentage <= 1.0`, `learning_rate > 0`, `number_of_iterations >= 1`, `convergence_minimum_value > 0`, `convergence_window_size >= 1`, non-empty equal-length `shrink_factors_per_level` (`>= 1`) and `smoothing_sigmas_per_level` (`>= 0.0`), `window_width > 0`, `ratio_clip_min < ratio_clip_max`, `0 <= bone_window_lower_threshold < bone_window_upper_threshold`, odd `>= 1` blur kernels, `0 <= regular_binary_threshold <= 255`, `0 <= canny_threshold_low < canny_threshold_high <= 255`, `canny_dilation_kernel_size >= 1`, `canny_dilation_iterations >= 0`, `contour_min_top_distance >= 0`, `zygomatic_tip_tolerance >= 0`, `0 < symmetry_ratio_min < symmetry_ratio_max`, `triangle_area_ratio_min > 0`, `acceptable_bad_slices_in_streak >= 0`, non-negative eye-region padding ratios, positive `hough_dp`/`hough_min_dist_divisor`/`hough_param1`/`hough_param2`, `1 <= hough_min_radius < hough_max_radius`, `model_type in {"vit_h", "vit_l", "vit_b"}`, `device` in `{"cuda", "cpu"}` or `cuda:<non-negative int>`, `0.0 < circle_score_threshold <= 1.0`, and finite `diseased_threshold_mm` — reporting clear dotted-path error messages
- [X] T016 [P] [US3] Implement deterministic TOML serializer (`serialize_run_config` and `write_effective_config`) in `src/config/serializer.py` writing header comments (timestamp and source config path) plus all 7 sections and 51 fields in round-trip-valid TOML
- [X] T017 [US3] Update `src/main.py` to fail fast with a clear error message and non-zero exit code on any config or environment validation error before loading SAM or patient cases, and when `config.run.save_results` is true, create a unique per-run timestamped subfolder `<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/` (appending `_1`, `_2`, ... on same-second collision), write `effective_config.toml` immediately, and route all `{group_type}.csv` and `Case.save_results()` outputs into that subfolder
- [X] T018 [US3] Create CPU-only unit and contract test suite in `tests/test_config.py` covering baseline default parity, partial override merging, 3-tier path resolution (`--config` > `CONFIG_PATH` > `config.default.toml`), strict `.env` split and legacy-env warning, fail-fast validation for all error classes (missing/malformed file, unknown keys, machine-path keys in TOML, wrong types, out-of-range and contradictory bounds), `effective_config.toml` round-trip, timestamped subfolder creation, and 100% parameter parity across `RunConfig`, `config.default.toml`, and `docs/parameters.md`

**Checkpoint**: All three user stories are complete and independently testable.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Governance alignment, linting compliance, and end-to-end quickstart validation.

- [X] T019 [P] Amend `.specify/memory/constitution.md` (v1.0.0 → v1.1.0 with Sync Impact Report) so Principle IV reflects the strict `.env` (machine-specific paths) vs. `config.toml` (run toggles and algorithmic parameters) split
- [X] T020 [P] Audit all modified/added Python files (`src/config/`, `src/main.py`, `src/models/`, `src/common/segmentation.py`, `tests/test_config.py`) against `.flake8` rules (`max-line-length = 88`) and verify zero hard-coded algorithmic constants remain duplicated in pipeline logic
- [X] T021 Execute validation scenarios in `specs/003-pipeline-run-config/quickstart.md` including `.venv/bin/python -m unittest discover -s tests -p "test_config*.py" -v`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Setup (`T001`) — BLOCKS all user stories (`US1`, `US2`, `US3`).
- **User Story 1 (Phase 3)**: Depends on Foundational (`T003`–`T005`).
- **User Story 2 (Phase 4)**: `T012` and `T014` depend on `T003` (field list); `T013` depends on `T011` (`config.default.toml` created).
- **User Story 3 (Phase 5)**: `T015` and `T016` depend on `T003`–`T004`; `T017` depends on `T010`, `T015`, and `T016`; `T018` depends on `T011`, `T012`, `T015`, `T016`, and `T017`.
- **Polish (Phase 6)**: Depends on completion of all user story phases.

### Parallel Opportunities

```bash
# Phase 3 (US1) — model refactors can run in parallel:
T006: src/models/rotation_correction.py
T007: src/models/eye.py
T008: src/models/slice.py

# Phase 4 (US2) — documentation tasks can run in parallel (after T011):
T012: docs/parameters.md
T013: config.default.toml (inline comments)
T014: README.md

# Phase 5 (US3) — validation & serializer can run in parallel:
T015: src/config/loader.py & src/config/schema.py
T016: src/config/serializer.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`–`T002`)
2. Complete Phase 2: Foundational (`T003`–`T005`)
3. Complete Phase 3: User Story 1 (`T006`–`T011`)
4. **STOP and VALIDATE**: Run with `config.default.toml` and a custom partial TOML override to confirm baseline parity and configurability.

### Incremental Delivery

1. Setup + Foundational → Core config schema, loader, and lazy SAM ready.
2. User Story 1 (MVP) → All 7 pipeline stages configurable via TOML.
3. User Story 2 → Accessible parameter reference (`docs/parameters.md`, inline comments, `README.md`).
4. User Story 3 → Fail-fast validation, per-run timestamped `effective_config.toml` snapshots, and automated test suite.
5. Polish → Constitution v1.1.0 amendment, `.flake8` audit, and `quickstart.md` verification.

---

## Notes

- `[P]` tasks touch different files with no incomplete dependencies.
- `[US#]` labels map tasks to specific user stories from `specs/003-pipeline-run-config/spec.md`.
- Every task includes exact file paths so it can be executed directly during `/speckit-implement`.
