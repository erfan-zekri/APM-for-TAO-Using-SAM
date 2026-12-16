# Quickstart & Validation Guide: Extract Cohort Date Ranges

**Feature**: `002-extract-cohort-date-range`
**Date**: 2026-12-01

## Prerequisites

- Python >= 3.12 virtual environment (`.venv`) with project dependencies installed (`pydicom`, `python-dotenv`; no GPU or SAM checkpoint required)
- Orbital CT dataset organized under `<ROOT_PATH>/Healthy/<PatientCase>/*.dcm` and `<ROOT_PATH>/Diseased/<PatientCase>/*.dcm` (nested subdirectories and arbitrary `.dcm` filenames are supported)
- Optional `.env` configured with `ROOT_PATH` and `RESULTS_PATH` (see [CLI & Output Contracts](contracts/cli-and-output-contracts.md))

## 1. Run Unit & Integration Tests (No Real Patient Data Required)

Verify date parsing, tag precedence (`StudyDate` -> `AcquisitionDate` -> `SeriesDate`, excluding `ContentDate`), recursive discovery, multi-date handling, fault tolerance, resume-variable isolation, and CSV output schemas using synthetic DICOM datasets:

```bash
PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -v
```

### Expected Outcomes
- All tests in `tests/test_cohort_date_range.py` and existing tests in `tests/test_slice_tracking_and_eval.py` pass with zero failures.
- No stray log files or temporary patient files remain in the repository root.

## 2. Extract Cohort Date Ranges Using Workspace `.env`

When `ROOT_PATH` (and optionally `RESULTS_PATH`) are already set in `.env`:

```bash
.venv/bin/python scripts/extract_cohort_date_ranges.py
```

Note: Any `START_CASE`, `END_CASE`, or `CASE_FILTERS` entries present in `.env` are automatically ignored so the full `Healthy`, `Diseased`, and `All` cohorts are scanned.

## 3. Extract Cohort Date Ranges with Explicit Paths

Override the dataset root and output directory directly via CLI flags (no source edits needed):

```bash
.venv/bin/python scripts/extract_cohort_date_ranges.py \
  --root-path /path/to/Data \
  --output-dir results/date_ranges
```

### Expected Outcomes
1. Console displays a formatted table with `Start Date`, `End Date` (`YYYY-MM-DD`, or `N/A` if empty), and case completeness counts for `Healthy`, `Diseased`, and `All` (see [CLI & Output Contracts](contracts/cli-and-output-contracts.md)).
2. `<output-dir>/cohort_date_ranges.csv` contains the aggregate cohort table for `Healthy`, `Diseased`, and `All` with `All.Start Date == min(Healthy, Diseased)` and `All.End Date == max(Healthy, Diseased)`.
3. `<output-dir>/case_dates.csv` lists every patient case with its `Status`, `Start Date`, `End Date`, `All Dates`, `Date Source`, file counts, `Suspicious Date` flag, and diagnostic `Notes` (see [Data Model](data-model.md)).
4. Individual empty folders, corrupted `.dcm` files, missing dates, or multi-date cases are reported transparently without aborting the run.

## 4. Code Style & Quality Check

Verify `.flake8` compliance (`max-line-length = 88`, `extend-ignore = E501,E203`) when `flake8` is available:

```bash
flake8 scripts/extract_cohort_date_ranges.py tests/test_cohort_date_range.py
```
