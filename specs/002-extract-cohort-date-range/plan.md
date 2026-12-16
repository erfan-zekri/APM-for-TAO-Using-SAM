# Implementation Plan: Extract Cohort Date Ranges for Healthy, Diseased, and All Data

**Branch**: `feature/extract-cohort-date-range` | **Date**: 2026-12-01 | **Spec**: [specs/002-extract-cohort-date-range/spec.md](spec.md)

**Input**: Feature specification from `/specs/002-extract-cohort-date-range/spec.md`

## Summary

Implement a standalone, fault-tolerant offline CLI utility (`scripts/extract_cohort_date_ranges.py`) that recursively scans patient DICOM studies under `Healthy` and `Diseased` cohorts, extracts clinical examination dates from DICOM headers (`StudyDate` primary, falling back in order to `AcquisitionDate` then `SeriesDate`, explicitly excluding `ContentDate` and filesystem timestamps), validates calendar integrity and plausible clinical bounds, computes start-to-end date ranges (`YYYY-MM-DD`) and completeness counts for `Healthy`, `Diseased`, and `All`, prints a formatted console summary table, and exports both an aggregate cohort CSV (`cohort_date_ranges.csv`) and a per-case audit CSV (`case_dates.csv`) to a configurable git-ignored output directory.

## Technical Context

**Language/Version**: Python >= 3.12 (verified `3.12.16` in `.venv`; compatible with Python >= 3.8 via `from __future__ import annotations`)

**Primary Dependencies**: `pydicom==3.0.1`, `python-dotenv>=1.0.0` (optional graceful fallback), plus Python standard library (`argparse`, `csv`, `dataclasses`, `datetime`, `enum`, `gc`, `logging`, `os`, `pathlib`, `re`, `sys`). Zero new third-party dependencies added.

**Storage**: Read-only DICOM filesystem inputs (`<ROOT_PATH>/{Healthy|Diseased}/{PatientCase}/**/*.dcm`); structured UTF-8 CSV outputs in configurable `--output-dir` / `RESULTS_PATH` (`cohort_date_ranges.csv` and `case_dates.csv`, default `results/`).

**Testing**: Standard-library `unittest` (`PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -v`) compatible with `pytest`, using temporary synthetic real `.dcm` datasets created with `pydicom.dataset.FileDataset`; `.flake8` linting (`max-line-length = 88`, `extend-ignore = E501,E203`).

**Target Platform**: Linux and Windows local clinical workstations, Docker (`python3.12`), Kaggle notebooks, and Google Colab (CPU-only; no GPU or SAM checkpoint required).

**Project Type**: Standalone offline CLI reporting utility within an existing clinical computer-vision repository.

**Performance Goals**: Complete extraction across hundreds of orbital CT patient cases (tens of thousands of `.dcm` slices) in under 2 minutes (**SC-004**) via header-only parsing (`stop_before_pixels=True`, `specific_tags=("StudyDate", "AcquisitionDate", "SeriesDate")`).

**Constraints**: Bounded memory and prompt file-handle release per case (**Constitution Principle III**); OS-agnostic `pathlib.Path` handling with no hardcoded local paths (**Principle IV**); explicit isolation from batch pipeline resume env vars (`START_CASE`, `END_CASE`, `CASE_FILTERS`); zero regression to `src/` segmentation pipeline; no patient-identifying artifacts committed to version control.

**Scale/Scope**: 1 new script (`scripts/extract_cohort_date_ranges.py`), 1 new comprehensive test suite (`tests/test_cohort_date_range.py`); zero modifications to existing `src/` pipeline modules.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|-----------|-------------------|--------------------|--------------------|
| **I. Clinical & Anatomical Measurement Fidelity** | PASS | PASS | Reads clinical DICOM metadata strictly in `StudyDate` -> `AcquisitionDate` -> `SeriesDate` precedence (excluding `ContentDate`/export timestamps), validates real calendar dates, flags clinically suspicious dates (`< 1990` or `> today`), and does not alter any segmentation or proptosis measurement code in `src/`. |
| **II. Modular Domain-Driven Pipeline Architecture** | PASS | PASS | Placed in `scripts/extract_cohort_date_ranges.py` alongside `scripts/evaluate.py` and `scripts/patient_age_gender_extractor.py`, cleanly separating typed data structures and pure parsing/scanning/aggregation functions from CLI I/O while keeping `src/models/` untouched. |
| **III. Deterministic Memory & Resource Lifecycle Management** | PASS | PASS | Uses `pydicom.dcmread(..., stop_before_pixels=True, specific_tags=DATE_TAG_PRIORITY)`, discards each `FileDataset` immediately after reading scalar tag strings, stores only lightweight `datetime.date`/`str` primitives on `CaseDateRecord`, and calls `gc.collect()` per patient case. |
| **IV. Multi-Environment Reproducibility & Configuration-Driven Execution** | PASS | PASS | Uses `pathlib.Path` throughout (Linux/Windows/Docker/Kaggle/Colab), loads `ROOT_PATH`/`RESULTS_PATH` from `.env` with CLI overrides (`--root-path`, `--output-dir`), ignores `START_CASE`/`END_CASE`/`CASE_FILTERS`, introduces zero hardcoded paths and zero new dependencies. |
| **V. Quantitative Evaluation, Visual Auditability & Fault-Tolerant Observability** | PASS | PASS | Uses centralized logging (`src/logs/loggging_format.py`) in CLI `main()`, isolates every file and patient case inside fault-tolerant `try/except` blocks, prints a clear summary table, and writes both aggregate (`cohort_date_ranges.csv`) and per-case audit (`case_dates.csv`) CSVs into the git-ignored output directory (`results/`). |
| **Patient Privacy & Licensing** | PASS | PASS | Aggregate `cohort_date_ranges.csv` contains zero patient identifiers; per-case `case_dates.csv` is written to configurable git-ignored `RESULTS_PATH`/`results/` and never committed to git. |

## Project Structure

### Documentation (this feature)

```text
specs/002-extract-cohort-date-range/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
│   └── cli-and-output-contracts.md
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
scripts/
├── evaluate.py                        # Existing offline evaluation script
├── patient_age_gender_extractor.py    # Existing legacy demographics script
└── extract_cohort_date_ranges.py      # NEW: Cohort start-to-end date range CLI & reusable functions

src/
└── logs/
    └── loggging_format.py             # Reused by CLI main() for centralized daily rotating logging

tests/
├── test_slice_tracking_and_eval.py    # Existing unit tests (must remain passing)
└── test_cohort_date_range.py          # NEW: Unit & integration tests with synthetic DICOM datasets
```

**Structure Decision**: Single-project modular layout matching the existing repository structure (`src/`, `scripts/`, `tests/`) per **Constitution Principle II**. Placing the new utility in `scripts/extract_cohort_date_ranges.py` isolates offline dataset metadata reporting from GPU/SAM pipeline modules in `src/` while keeping all parsing, scanning, aggregation, and reporting functions cleanly importable and unit-testable.

## Complexity Tracking

No constitution violations introduced.
