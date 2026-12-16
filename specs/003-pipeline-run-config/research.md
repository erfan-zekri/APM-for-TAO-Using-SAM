# Phase 0 Research: Pipeline Run Configuration & Parameter Documentation

**Feature**: `003-pipeline-run-config` | **Date**: 2026-12-02

## 1. Configuration File Format

- **Decision**: Use **TOML** (`config.default.toml` and user-supplied `*.toml` files) parsed via Python 3.12's built-in `tomllib`, paired with a lightweight deterministic TOML serializer in `src/config/serializer.py` for writing `effective_config.toml` snapshots.
- **Rationale**:
  - `pyproject.toml` specifies `requires-python = ">=3.12"`, where `tomllib` is in the Python standard library (zero new dependencies across local `.venv`, Docker, Kaggle, and Colab).
  - Neither `PyYAML` nor `pydantic` is currently installed in the project environment.
  - TOML natively supports `#` inline comments (required by FR-009), `[section]` tables matching the 7 pipeline stages (FR-002), and strict typed literals (`bool`, `int`, `float`, `str`, arrays).
- **Alternatives considered**:
  - **YAML**: Requires adding `PyYAML` to `pyproject.toml` and `requirements.txt` and carries implicit type coercion pitfalls (e.g., unquoted `on`/`off`/`yes`/`no`).
  - **JSON**: Built into stdlib, but does not support comments, violating FR-009's inline-documentation requirement.

## 2. Schema Definition & Startup Validation

- **Decision**: Define `RunConfig` and 7 typed stage dataclasses in `src/config/schema.py` with a strict recursive validator (`src/config/loader.py`).
- **Rationale**:
  - Zero third-party dependencies.
  - Establishes a single source of truth for all 39 baseline defaults (FR-011).
  - Enforces strict type checks (explicitly distinguishing `bool` from `int` in Python since `isinstance(True, int)` is `True`), rejects unknown sections/keys and machine-path keys, and validates per-field bounds plus cross-field constraints (e.g., `hough_min_radius < hough_max_radius`, `symmetry_ratio_min < symmetry_ratio_max`, matching pyramid list lengths) with dotted-path error messages before any patient case or GPU model is loaded (FR-006).
- **Alternatives considered**:
  - **Pydantic**: Not installed in `.venv`; adds a heavy dependency for 39 static fields.
  - **jsonschema**: Not installed and duplicates default values outside the Python dataclass definitions.

## 3. Configuration Injection & Lazy SAM Initialization

- **Decision**: Pass `RunConfig` (or stage-specific config objects) explicitly into `main()`, `RotationCorrection`, `Case`, `Slice`, and `Eye`, and replace import-time SAM loading in `src/common/segmentation.py` with lazy initialization via `configure_segmentation(model_type, device)`.
- **Rationale**:
  - Currently `src/common/segmentation.py` loads `vit_h` on `cuda` at module import time, which prevents `model_type` and `device` from being configured per run, blocks fast startup validation before loading the ~2.4 GB checkpoint, and prevents CPU-only unit tests from importing `Slice` or `Case`.
  - Explicit injection aligns with Constitution Principle II (Modular Domain-Driven Pipeline Architecture).
- **Alternatives considered**:
  - **Global mutable config singleton**: Couples domain models (`Case`, `Slice`, `Eye`, `RotationCorrection`) to global state and complicates unit testing.

## 4. Strict `.env` vs. Run Configuration Separation

- **Decision**: `.env` / environment variables hold **only** machine-specific paths (`ROOT_PATH`, `MODEL_PATH`, `CORRECTION_SOURCE_PATH`, `RESULTS_PATH`, plus optional `CONFIG_PATH`). Legacy run/algorithmic environment variables (`APPLY_CORRECTION`, `SAVE_CORRECTED`, `SAVE_RESULTS`, `DISEASED_THRESHOLD`, `CASE_FILTERS`, `START_CASE`, `END_CASE`, `TOP_K_EYES`) are no longer read for execution; if detected in the environment at startup, the loader logs a clear warning directing the user to set them in the run configuration file. Any machine-path key placed inside the TOML config file is rejected at startup.
- **Rationale**: Directly implements Clarification Q1 (strict split with no overlap) and eliminates silent overrides from stale `.env` values.
- **Alternatives considered**:
  - **Precedence-based overlap**: Rejected in Clarification Q1 because it risks silent mismatches between `.env` and experiment config files.

## 5. Per-Run Timestamped Results Subfolder

- **Decision**: When `run.save_results = true`, create `<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/` (appending `_1`, `_2`, etc. if a directory with that timestamp already exists) at run startup, write `effective_config.toml` into it immediately, and store `{group_type}.csv` and `{group_type}/{case_name}/` (`metadata.txt`, `Left_{idx}.png`, `Right_{idx}.png`) inside that subfolder.
- **Rationale**: Directly implements Clarification Q3 (FR-010); isolates each experiment's artifacts and configuration snapshot so runs never overwrite each other. `scripts/evaluate.py` can be pointed at any run subfolder.
- **Alternatives considered**:
  - **Flat timestamped config file in `RESULTS_PATH`**: Rejected in Clarification Q3 in favor of full per-run isolation.

## 6. Parameter Documentation Architecture

- **Decision**: Create `docs/parameters.md` organized by the 7 pipeline stages, link it prominently from `README.md`, and include concise `#` inline comments in `config.default.toml` pointing to `docs/parameters.md`. Add an automated parity test verifying that every field in `RunConfig` appears in both `config.default.toml` and `docs/parameters.md`.
- **Rationale**: Directly implements Clarification Q4 (FR-008, FR-009) and prevents documentation drift as parameters evolve.
- **Alternatives considered**:
  - **Inline comments only**: Too cramped for explaining clinical/geometric effects of changing each parameter.
  - **CLI `--describe` flag**: Extra surface area not requested by the user.
