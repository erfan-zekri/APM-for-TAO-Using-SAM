# Data Model: Extract Cohort Date Ranges for Healthy, Diseased, and All Data

**Feature**: `002-extract-cohort-date-range`
**Date**: 2026-12-01

## Constants & Enumerations

### 1. `DATE_TAG_PRIORITY`
Ordered tuple of DICOM metadata keywords inspected per patient case:
```text
("StudyDate", "AcquisitionDate", "SeriesDate")
```
- `ContentDate`, `InstanceCreationDate`, and filesystem timestamps are strictly excluded.

### 2. `CaseStatus` (`str, Enum`)
Mutually exclusive classification of every patient case directory discovered inside a cohort folder:

| Value | Meaning | Counts as Valid Date? | Counts as Missing Date? |
|-------|---------|-----------------------|-------------------------|
| `valid` | >= 1 readable `.dcm` file with exactly 1 distinct valid date from the winning priority tag | Yes | No |
| `multi_date` | >= 1 readable `.dcm` file with >= 2 distinct valid dates from the winning priority tag | Yes | No |
| `missing_date` | >= 1 readable `.dcm` file, but none contained a valid date in `DATE_TAG_PRIORITY` | No | Yes |
| `empty` | Patient directory contained 0 `.dcm` files (recursively) | No | Yes |
| `unreadable` | Patient directory contained >= 1 `.dcm` file, but 0 were readable as valid DICOM files | No | Yes |

---

## Core Entities (`scripts/extract_cohort_date_ranges.py`)

### 3. `CaseDateRecord` (dataclass)
Represents the extracted date metadata and audit status for a single patient directory.

| Field | Type | Constraints / Validation | Description |
|-------|------|--------------------------|-------------|
| `group` | `str` | Non-empty (`"Healthy"` or `"Diseased"`, or configured cohort name) | Cohort directory containing this patient case |
| `case` | `str` | Non-empty directory basename | Patient case folder identifier |
| `status` | `CaseStatus` | One of the 5 enum values above | Extraction outcome status |
| `start_date` | `date \| None` | `min(all_dates)` if non-empty else `None` | Earliest valid examination date for this case |
| `end_date` | `date \| None` | `max(all_dates)` if non-empty else `None` | Latest valid examination date for this case |
| `all_dates` | `tuple[date, ...]` | Sorted ascending unique valid `datetime.date` values | All distinct valid examination dates found under the winning tag |
| `date_source` | `str` | One of `"StudyDate"`, `"AcquisitionDate"`, `"SeriesDate"`, or `""` | Winning DICOM tag that supplied `all_dates` (`""` when no valid date) |
| `dicom_files_found` | `int` | `>= 0` | Total `.dcm` files discovered recursively under the patient folder |
| `readable_dicom_files` | `int` | `0 <= readable_dicom_files <= dicom_files_found` | Count of `.dcm` files successfully parsed by `pydicom` |
| `suspicious_date` | `bool` | `True` iff any `d in all_dates` has `d < date(min_plausible_year, 1, 1)` or `d > reference_today` | Flags syntactically valid but clinically anomalous dates for researcher audit |
| `notes` | `str` | Human-readable diagnostic note(s), `"; "`-joined if multiple, or `""` | Summarizes unreadable slices, multi-date findings, or suspicious-date warnings |

**Validation & State Rules**:
- If `dicom_files_found == 0` -> `status = CaseStatus.EMPTY`, `readable_dicom_files = 0`, `all_dates = ()`, `date_source = ""`.
- If `dicom_files_found > 0` and `readable_dicom_files == 0` -> `status = CaseStatus.UNREADABLE`, `all_dates = ()`, `date_source = ""`.
- If `readable_dicom_files > 0` and no tag in `DATE_TAG_PRIORITY` yielded a valid calendar date -> `status = CaseStatus.MISSING_DATE`, `all_dates = ()`, `date_source = ""`.
- If winning tag yields `len(all_dates) == 1` -> `status = CaseStatus.VALID`, `start_date == end_date == all_dates[0]`.
- If winning tag yields `len(all_dates) >= 2` -> `status = CaseStatus.MULTI_DATE`, `start_date == all_dates[0]`, `end_date == all_dates[-1]`.
- No `pydicom.FileDataset` reference is stored on `CaseDateRecord`, guaranteeing bounded memory across cohorts.

---

### 4. `CohortDateSummary` (dataclass)
Represents the aggregated date span and completeness counts for a single cohort (`Healthy`, `Diseased`, or `All`).

| Field | Type | Invariants / Derivation | Description |
|-------|------|-------------------------|-------------|
| `cohort` | `str` | `"Healthy"`, `"Diseased"`, or `"All"` | Cohort label |
| `start_date` | `date \| None` | `min(r.start_date for r in valid_records)` or `None` | Earliest valid examination date in cohort |
| `end_date` | `date \| None` | `max(r.end_date for r in valid_records)` or `None` | Latest valid examination date in cohort |
| `total_cases` | `int` | `len(cohort_records)` (`>= 0`) | Total patient case directories discovered |
| `valid_date_cases` | `int` | Count with `status in {VALID, MULTI_DATE}` | Cases contributing at least one valid date |
| `missing_date_cases` | `int` | Count with `status in {MISSING_DATE, EMPTY, UNREADABLE}` | Cases lacking any valid date |
| `multi_date_cases` | `int` | Count with `status == MULTI_DATE` | Subset of `valid_date_cases` having >= 2 distinct dates |
| `suspicious_date_cases` | `int` | Count with `suspicious_date is True` | Subset of `valid_date_cases` with dates outside plausible clinical bounds |

**Mathematical Invariants**:
1. `total_cases == valid_date_cases + missing_date_cases`
2. `0 <= multi_date_cases <= valid_date_cases`
3. `0 <= suspicious_date_cases <= valid_date_cases`
4. `start_date is None` iff `end_date is None` iff `valid_date_cases == 0`
5. When `valid_date_cases >= 1`: `start_date <= end_date`
6. For `All`:
   - Every count field equals the exact sum across all individual cohort summaries (`Healthy` + `Diseased`).
   - `All.start_date == min(c.start_date for c in cohorts if c.start_date is not None)` (or `None` if all cohorts have 0 valid dates).
   - `All.end_date == max(c.end_date for c in cohorts if c.end_date is not None)` (or `None` if all cohorts have 0 valid dates).

---

### 5. `ExtractionReport` (dataclass)
Top-level container returned by the extraction orchestrator for rendering console output and writing CSV artifacts.

| Field | Type | Description |
|-------|------|-------------|
| `root_path` | `Path` | Resolved dataset root directory scanned |
| `cohort_summaries` | `list[CohortDateSummary]` | Ordered summaries: individual cohorts (`Healthy`, `Diseased`) followed by `All` |
| `case_records` | `list[CaseDateRecord]` | All per-case records ordered by cohort order, then sorted alphabetically by `case` |
| `missing_cohort_dirs` | `list[str]` | Configured cohort names whose subdirectory was missing under `root_path` |
