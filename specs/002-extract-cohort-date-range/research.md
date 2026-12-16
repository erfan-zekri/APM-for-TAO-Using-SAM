# Research & Technical Decisions: Extract Cohort Date Ranges for Healthy, Diseased, and All Data

**Feature**: `002-extract-cohort-date-range`
**Date**: 2026-12-01

## 1. Fast, Bounded-Memory DICOM Header Reading

- **Decision**: Read each discovered `.dcm` file using `pydicom.dcmread(dcm_path, stop_before_pixels=True, specific_tags=DATE_TAG_PRIORITY)` (default `force=False`), where `DATE_TAG_PRIORITY = ("StudyDate", "AcquisitionDate", "SeriesDate")`, immediately extracting scalar string values and letting the `FileDataset` go out of scope; invoke `gc.collect()` after each patient case.
- **Rationale**:
  - Verified against installed `pydicom==3.0.1` in `.venv` (Python 3.12.16): passing both `stop_before_pixels=True` and `specific_tags=["StudyDate", "AcquisitionDate", "SeriesDate"]` parses only group `0008` date tags near the front of the file and skips pixel buffers completely.
  - Across hundreds of orbital CT patient cases (~150–300 slices/case = 30k–100k+ `.dcm` files), skipping pixel payloads cuts I/O by >100x and keeps peak memory minimal, satisfying **SC-004** (<2 minutes) and **Constitution Principle III** (bounded memory & prompt file-handle release).
  - Keeping `force=False` ensures corrupted or non-DICOM files disguised with a `.dcm` extension raise `InvalidDicomError` and are explicitly caught and logged rather than silently parsed into an empty dataset.
- **Alternatives Considered**:
  - *Full `pydicom.dcmread(path)` (used by legacy `scripts/patient_age_gender_extractor.py`)*: Rejected because reading pixel data across tens of thousands of slices wastes gigabytes of I/O and risks breaching the 2-minute performance target and memory limits.
  - *Reading only `1.dcm` per case (legacy script behavior)*: Rejected because real patient folders may use arbitrary filenames, nested subdirectories, corrupted first slices, or multiple scan dates (**FR-001**, **FR-006**, **FR-007**).
  - *SimpleITK `ImageSeriesReader`*: Rejected because it adds unnecessary series-grouping overhead and heavy image-volume setup when only DICOM header date tags are needed.

## 2. Case-Level DICOM Date Tag Precedence & Multi-Date Handling

- **Decision**: Scan all files with case-insensitive `.dcm` suffix recursively under each patient case directory (`case_dir.rglob("*")`, sorted deterministically). For every readable DICOM file, collect valid parsed dates per tag (`StudyDate`, `AcquisitionDate`, `SeriesDate`) independently, ignoring `ContentDate`, `InstanceCreationDate`, and filesystem timestamps. Resolve the patient case's date set by selecting the **highest-priority tag** in `("StudyDate", "AcquisitionDate", "SeriesDate")` that has at least one valid date across the case's readable slices. If that winning tag yields 2 or more distinct valid dates, mark the case status as `multi_date`, record all sorted distinct dates, and include both the case's earliest and latest dates in cohort start/end computation.
- **Rationale**:
  - Satisfies **FR-002** (user clarification Q1: Option A) and **FR-007** while guaranteeing every valid case has a single, unambiguous `Date Source` field (`StudyDate`, `AcquisitionDate`, or `SeriesDate`).
  - Avoids false `multi_date` noise if one scout/derived slice in a case lacks `StudyDate` while carrying a slightly different `SeriesDate`, yet still captures every multi-visit patient folder where multiple scans share the primary date tag.
  - Strictly excludes `ContentDate` and filesystem timestamps so PACS re-exports or anonymization timestamps cannot corrupt clinical study period reporting (**Constitution Principle I**).
- **Alternatives Considered**:
  - *Per-slice fallback merged across tags*: Rejected because mixing `StudyDate` from one slice with `SeriesDate` from another slice inside the same patient folder blurs tag provenance and can trigger false multi-date alerts.
  - *Stopping after the first readable slice*: Rejected because it would fail to detect multi-date patient folders (**FR-007**).

## 3. DICOM Date Validation & Suspicious Bounds Policy

- **Decision**: Validate raw tag values strictly against DICOM `DA` 8-digit format (`^\d{8}$`, stripped of surrounding whitespace) and parse with `datetime.strptime(raw, "%Y%m%d").date()`, rejecting empty values, non-8-digit strings, placeholders like `00000000`, and impossible calendar dates (e.g., `20230230`). Format all valid dates as ISO 8601 (`YYYY-MM-DD`). Flag any syntactically valid calendar date earlier than `1990-01-01` (configurable via `--min-plausible-year`) or later than the current local date (`date.today()`) with `suspicious_date = True` and a `WARNING` log while retaining it in the cohort calculation so the researcher explicitly sees and audits anonymized/placeholder dates (e.g., `1900-01-01`) rather than having them silently altered.
- **Rationale**:
  - Directly fulfills **FR-003** and **Constitution Principle I & V** (transparent clinical auditability without silent data fabrication or silent dropping).
- **Alternatives Considered**:
  - *Silently discarding dates before 1990 or in the future*: Rejected because an anonymized dataset with shifted dates could appear empty without clear explanation; flagging loudly while reporting allows clinician verification.
  - *Permissive date parsing (`dateutil` / arbitrary separators)*: Rejected to avoid introducing external dependencies and misinterpreting ambiguous formats; DICOM Part 5 specifies `DA` as `YYYYMMDD`.

## 4. Script Location, Zero New Dependencies & CSV Serialization

- **Decision**: Implement as a standalone, importable CLI script at `scripts/extract_cohort_date_ranges.py` using only `pydicom` (already in `pyproject.toml`/`requirements.txt`), optional `python-dotenv` (already installed, with graceful fallback if unavailable), and Python standard library modules (`argparse`, `csv`, `dataclasses`, `datetime`, `enum`, `gc`, `logging`, `os`, `pathlib`, `re`, `sys`). Write both `cohort_date_ranges.csv` and `case_dates.csv` using stdlib `csv.DictWriter` with UTF-8 encoding and `newline=""`.
- **Rationale**:
  - Matches **Constitution Principle II** (`scripts/` hosts offline evaluation and dataset reporting tools like `scripts/evaluate.py` and `scripts/patient_age_gender_extractor.py`, keeping `src/` anatomical models completely untouched with zero regression risk).
  - Using stdlib `csv.DictWriter` avoids heavy `pandas` import overhead and guarantees deterministic string formatting (no accidental `NaN`/float coercion of dates or counts).
  - Introduces zero new third-party dependencies, working seamlessly across Linux, Windows, Docker, Kaggle, and Colab (**Constitution Principle IV**).
- **Alternatives Considered**:
  - *Placing date extraction inside `src/utils/` or `src/main.py`*: Rejected because date-range extraction is an offline cohort reporting task decoupled from GPU SAM proptosis inference; coupling it to `src/main.py` would require PyTorch/SAM imports just to inspect DICOM dates.
  - *Using `pandas.DataFrame.to_csv`*: Viable, but unnecessary overhead for two flat tabular outputs where stdlib `csv.DictWriter` is lighter, faster, and explicitly deterministic.

## 5. Configuration Precedence, Resume-Bound Isolation & Privacy

- **Decision**: Auto-load `.env` from the repository root (`_PROJECT_ROOT / ".env"`) via `python-dotenv` inside `main()` (never hardcoding local machine paths). Resolve input root from `--root-path` CLI option, falling back to `ROOT_PATH` environment variable. Resolve output directory from `--output-dir` CLI option, falling back to `RESULTS_PATH` environment variable, then default `"results"`. Explicitly ignore pipeline batch resume variables (`START_CASE`, `END_CASE`, `CASE_FILTERS`). Keep `cohort_date_ranges.csv` strictly aggregate (zero patient identifiers) and place both CSVs inside the configured output directory (`results/` is already in `.gitignore`).
- **Rationale**:
  - Verified `.env` in this workspace currently sets `START_CASE=PARVIZIREZA` and `RESULTS_PATH=results/08-11-2026`. Ignoring `START_CASE`, `END_CASE`, and `CASE_FILTERS` directly prevents partial cohort truncation (**FR-009**, **SC-001**).
  - Defaulting outputs into `RESULTS_PATH` / `results/` aligns with existing `.gitignore` (`results/`) and **Constitution Patient Privacy**, ensuring per-case patient folder names in `case_dates.csv` are never committed to version control (**FR-008**).
- **Alternatives Considered**:
  - *Writing `case_dates.csv` to repository root (like legacy `age_sex.csv`)*: Rejected because root-level CSVs risk accidental `git add` of patient folder names.

## 6. Centralized Logging & Unit Test Isolation

- **Decision**: Configure centralized logging via `src/logs/loggging_format.py` (`set_logging_format()`) only inside the CLI `main()` entry point (with graceful fallback to `logging.basicConfig`), never at module import time. Write unit and integration tests using `unittest.TestCase` in `tests/test_cohort_date_range.py`, creating synthetic real `.dcm` files in `tempfile.TemporaryDirectory` via `pydicom.dataset.FileDataset` with `enforce_file_format=True` (`pydicom==3.0.1` API).
- **Rationale**:
  - Calling `set_logging_format()` only in `main()` complies with **Constitution Principle V** during CLI runs while preventing unit tests from creating stray `app_YYYY-MM-DD.log` files in the workspace.
  - Verified `.venv` has `python3 -m unittest` (while `pytest`/`flake8` are optional dev tools not pre-installed in `.venv`), and verified all 6 existing tests in `tests/test_slice_tracking_and_eval.py` pass cleanly when real `pydicom` is imported alongside `tests/test_cohort_date_range.py` (`PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -v`).
- **Alternatives Considered**:
  - *Mocking `pydicom` globally in tests*: Rejected because testing against real synthetic `pydicom` files verifies actual `stop_before_pixels=True`, `specific_tags=...`, and `InvalidDicomError` behavior on `pydicom==3.0.1`.
