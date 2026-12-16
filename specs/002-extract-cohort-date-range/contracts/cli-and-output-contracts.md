# CLI & Output Contracts: Extract Cohort Date Ranges

**Feature**: `002-extract-cohort-date-range`
**Date**: 2026-12-01
**Entry Point**: `scripts/extract_cohort_date_ranges.py`

## 1. CLI Invocation & Configuration Contract

### Command Signature
```bash
python scripts/extract_cohort_date_ranges.py [OPTIONS]
```

### Options & Environment Resolution

| CLI Option | Environment Fallback | Default | Description |
|------------|----------------------|---------|-------------|
| `--root-path PATH` | `ROOT_PATH` (from env / `.env`) | *(required if `ROOT_PATH` unset)* | Dataset root directory containing `Healthy/` and `Diseased/` subdirectories |
| `--output-dir PATH` | `RESULTS_PATH` (from env / `.env`) | `results` | Directory where `cohort_date_ranges.csv` and `case_dates.csv` are written (auto-created if absent) |
| `--cohorts NAME [NAME ...]` | *(none)* | `Healthy Diseased` | Cohort subdirectory names to scan and aggregate into `All` |
| `--min-plausible-year INT` | *(none)* | `1990` | Lower-bound year below which valid calendar dates trigger a suspicious-date warning |

### Behavioral Guarantees
1. `.env` in the repository root is loaded automatically before reading environment fallbacks (`ROOT_PATH`, `RESULTS_PATH`).
2. Partial batch pipeline environment variables (`START_CASE`, `END_CASE`, `CASE_FILTERS`) are **explicitly ignored** so the full cohort is always evaluated.
3. Non-cohort subdirectories or stray files inside `--root-path` are ignored (not included in `All`).
4. Non-directory files directly inside `Healthy/` or `Diseased/` (e.g., `.DS_Store`, `Thumbs.db`, `.csv`) are ignored.
5. All paths are handled via `pathlib.Path` (cross-platform Linux/Windows support).

### Exit Codes
- `0`: Extraction completed cleanly and outputs were written (including when individual cases or a single cohort had missing/unreadable dates, which are reported transparently).
- `1` or `2`: Configuration/usage error (missing `--root-path`/`ROOT_PATH`, non-existent root directory, invalid CLI arguments, or unwritable output directory).

---

## 2. Console Summary Output Contract

Printed to `stdout` upon completion in a clean aligned table, followed by output file paths and an anomaly summary (when any missing-date, multi-date, or suspicious-date cases exist):

```text
Cohort Date Range Summary (Root: /path/to/data)
====================================================================================================
Cohort    | Start Date | End Date   | Total Cases | Valid Dates | Missing Dates | Multi-Date | Suspicious
----------|------------|------------|-------------|-------------|---------------|------------|-----------
Healthy   | 2020-01-14 | 2023-08-22 |          60 |          59 |             1 |          0 |          0
Diseased  | 2019-11-03 | 2024-02-10 |          65 |          65 |             0 |          1 |          0
All       | 2019-11-03 | 2024-02-10 |         125 |         124 |             1 |          1 |          0
====================================================================================================
Cohort summary CSV : results/cohort_date_ranges.csv
Per-case audit CSV : results/case_dates.csv
```

- When a cohort has `0` valid-date cases, `Start Date` and `End Date` display as `N/A` in the console table.
- When `missing_cohort_dirs` is non-empty, a warning line explicitly lists missing cohort subdirectories.
- When anomalous cases exist (`missing_date`, `empty`, `unreadable`, `multi_date`, or `suspicious_date`), a concise diagnostic block lists affected counts and references `case_dates.csv` for per-case inspection.

---

## 3. Cohort Date-Range Summary CSV Contract (`<output_dir>/cohort_date_ranges.csv`)

UTF-8 encoded CSV with header row and exactly `len(cohorts) + 1` data rows (default: `Healthy`, `Diseased`, `All`). Contains **zero patient-identifying fields**.

### Columns (in exact order)

| # | Column Name | Type / Format | Example | Description |
|---|-------------|---------------|---------|-------------|
| 1 | `Cohort` | `str` | `Healthy` / `Diseased` / `All` | Cohort identifier |
| 2 | `Start Date` | `YYYY-MM-DD \| ""` | `2020-01-14` | Earliest valid examination date (empty string if 0 valid cases) |
| 3 | `End Date` | `YYYY-MM-DD \| ""` | `2023-08-22` | Latest valid examination date (empty string if 0 valid cases) |
| 4 | `Total Cases` | `int` | `60` | Total patient case directories discovered |
| 5 | `Valid Date Cases` | `int` | `59` | Cases with >= 1 valid examination date (`valid` + `multi_date`) |
| 6 | `Missing Date Cases` | `int` | `1` | Cases with no valid date (`missing_date` + `empty` + `unreadable`) |
| 7 | `Multi-Date Cases` | `int` | `0` | Valid-date cases having >= 2 distinct examination dates |
| 8 | `Suspicious Date Cases` | `int` | `0` | Valid-date cases with dates outside plausible clinical bounds |

---

## 4. Per-Case Audit CSV Contract (`<output_dir>/case_dates.csv`)

UTF-8 encoded CSV with header row and one row per discovered patient case directory, sorted by cohort order (`Healthy`, then `Diseased`) and alphabetically by `Case`.

### Columns (in exact order)

| # | Column Name | Type / Format | Example | Description |
|---|-------------|---------------|---------|-------------|
| 1 | `Group` | `str` | `Healthy` | Cohort directory name |
| 2 | `Case` | `str` | `PATIENT_001` | Patient case directory name |
| 3 | `Status` | `valid \| multi_date \| missing_date \| empty \| unreadable` | `valid` | Case extraction status |
| 4 | `Start Date` | `YYYY-MM-DD \| ""` | `2020-01-14` | Earliest valid date extracted for this case |
| 5 | `End Date` | `YYYY-MM-DD \| ""` | `2020-01-14` | Latest valid date extracted for this case |
| 6 | `All Dates` | `str` (`"; "`-separated ISO dates or `""`) | `2020-01-14; 2021-03-05` | All distinct sorted valid dates extracted from the winning tag |
| 7 | `Date Source` | `StudyDate \| AcquisitionDate \| SeriesDate \| ""` | `StudyDate` | Winning DICOM tag supplying the date(s) |
| 8 | `DICOM Files Found` | `int` | `180` | Total `.dcm` files discovered recursively in the case folder |
| 9 | `Readable DICOM Files` | `int` | `180` | Total `.dcm` files successfully read without error |
| 10 | `Suspicious Date` | `True \| False` | `False` | Whether any extracted date fell outside plausible clinical bounds |
| 11 | `Notes` | `str` | `Multiple dates found (2)` | Diagnostic details for unreadable slices, multi-date scans, or suspicious dates |

### Privacy Contract
- `<output_dir>` defaults to `RESULTS_PATH` / `results/`, which is excluded from version control via `.gitignore` (`results/`).
- Neither `case_dates.csv` nor any patient DICOM directory shall ever be committed to git.
