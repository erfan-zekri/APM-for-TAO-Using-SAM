# Implementation Plan: Pipeline Run Configuration & Parameter Documentation

**Branch**: `003-pipeline-run-config` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-pipeline-run-config/spec.md`

## Summary

Externalize all 51 previously hard-coded algorithmic and run parameters across all 7 pipeline stages into a validated TOML run configuration (`config.default.toml` + user-specified `--config` / `CONFIG_PATH`), enforce a strict split where `.env` holds only machine-specific paths, persist per-run timestamped results subfolders containing `effective_config.toml`, and provide an accessible `docs/parameters.md` guide linked from `README.md`.

## Technical Context

**Language/Version**: Python 3.12+ (uses stdlib `tomllib`, `dataclasses`, `argparse`, `unittest`)

**Primary Dependencies**: Existing stack only (`torch`, `segment-anything`, `SimpleITK`, `pydicom`, `opencv-python`, `numpy`, `pandas`, `matplotlib`, `psutil`, `python-dotenv`, `tqdm`); zero new third-party dependencies

**Storage**: Local filesystem (TOML configuration files, Markdown parameter guide, per-run timestamped results subfolders with CSVs, `metadata.txt`, PNGs, and `effective_config.toml`)

**Testing**: Python `unittest` (`tests/test_config.py`) for CPU-only config/validation/snapshot/doc-parity tests; `scripts/evaluate.py` for end-to-end clinical regression verification

**Target Platform**: Linux (local & Docker), Google Colab, Kaggle notebooks, and Windows clinical workstations

**Project Type**: CLI batch medical image processing pipeline (`src/main.py`)

**Performance Goals**: Startup config loading & validation `< 50 ms` before SAM checkpoint load (`~2.4 GB`) or patient case processing

**Constraints**: Strict separation between `.env` (paths only) and TOML config (all run toggles and algorithmic parameters); 0% baseline regression with default config; adhere to `.flake8` (`max-line-length = 88`) and Constitution memory lifecycle rules

**Scale/Scope**: 7 pipeline stage sections, 51 configurable parameters, 1 new `src/config/` package, updates to `src/main.py`, `src/models/*`, `src/common/segmentation.py`, `README.md`, `.env.example`, `config.default.toml`, and `docs/parameters.md`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Clinical & Anatomical Measurement Fidelity (NON-NEGOTIABLE)**: **PASS** — Every default in `RunConfig` matches the current baseline algorithm values 1:1; physical DICOM metadata (`PixelSpacing`, `ImageOrientationPatient`, etc.) remains unchanged.
- **II. Modular Domain-Driven Pipeline Architecture**: **PASS** — Config schema, loading/validation, and serialization live in a dedicated `src/config/` package and are explicitly injected into `RotationCorrection`, `Case`, `Slice`, `Eye`, and `segmentation.py`.
- **III. Deterministic Memory & Resource Lifecycle Management**: **PASS** — Lazy SAM initialization ensures invalid configs fail before GPU/memory allocation; existing `.close()`, `plt.close(fig)`, and `gc.collect()` lifecycles are preserved.
- **IV. Multi-Environment Reproducibility & Configuration-Driven Execution**: **AMENDMENT NOTED** — Constitution v1.0.0 lists run toggles (`APPLY_CORRECTION`, `SAVE_RESULTS`, `DISEASED_THRESHOLD`, `TOP_K_EYES`, etc.) as `.env` variables, whereas Clarification Q1 mandates a strict split (`.env` for machine-specific paths only; TOML config for all run toggles and algorithmic parameters). See Complexity Tracking below; `.specify/memory/constitution.md` should be bumped to v1.1.0 during implementation.
- **V. Quantitative Evaluation, Visual Auditability & Fault-Tolerant Observability**: **PASS** — Per-run timestamped subfolders (`<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/`) store `{group_type}.csv`, `metadata.txt`, visual audit PNGs, and `effective_config.toml` together; `scripts/evaluate.py` can evaluate any run subfolder directly.

*Post-Design Re-check*: All 5 principles remain satisfied after Phase 1 (`data-model.md`, `contracts/cli-and-config-contract.md`, `quickstart.md`), with the Principle IV amendment tracked below.

## Project Structure

### Documentation (this feature)

```text
specs/003-pipeline-run-config/
├── plan.md                                  # This file (/speckit-plan command output)
├── research.md                              # Phase 0 technical decisions
├── data-model.md                            # Phase 1 schema, defaults, and validation rules
├── quickstart.md                            # Phase 1 validation guide
├── contracts/
│   └── cli-and-config-contract.md           # Phase 1 CLI, env, TOML, output, and doc contracts
└── tasks.md                                 # Phase 2 output (/speckit-tasks - not created here)
```

### Source Code (repository root)

```text
config.default.toml                          # Complete default TOML config with inline comments
docs/
└── parameters.md                            # Standalone parameter reference guide (7 stages)
README.md                                    # Updated with prominent link to docs/parameters.md
.env.example                                 # Updated to machine-specific paths + CONFIG_PATH only

src/
├── config/
│   ├── __init__.py                          # Public exports (RunConfig, EnvironmentPaths, load_run_config, etc.)
│   ├── schema.py                            # 7 stage dataclasses + RunConfig + EnvironmentPaths
│   ├── loader.py                            # CLI/env/TOML resolution, strict split & recursive validation
│   └── serializer.py                        # Deterministic TOML writer for effective_config.toml
├── common/
│   └── segmentation.py                      # Lazy SAM initialization via configure_segmentation(model_type, device)
├── models/
│   ├── rotation_correction.py               # Accepts RotationCorrectionConfig
│   ├── case.py                              # Accepts RunConfig / stage configs
│   ├── slice.py                             # Accepts PreprocessingConfig, SliceFilteringConfig, CircleDetectionConfig
│   └── eye.py                               # Accepts SegmentationConfig, ClassificationConfig
└── main.py                                  # --config CLI arg, startup validation, timestamped run folder

tests/
└── test_config.py                           # Unit & contract tests (defaults, overrides, validation, snapshot, doc parity)
```

**Structure Decision**: Single-project layout extending the existing `src/` and `tests/` directories with a focused `src/config/` package, root `config.default.toml`, and `docs/parameters.md`.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Constitution Principle IV amendment (moving run toggles/thresholds out of `.env` into TOML config) | User-approved Clarification Q1 mandates a strict, non-overlapping split: `.env` holds machine-specific paths only, and TOML holds all run toggles and algorithmic parameters | Keeping run toggles in `.env` alongside TOML creates overlapping precedence rules and risks silent `.env` overrides during experiments |
