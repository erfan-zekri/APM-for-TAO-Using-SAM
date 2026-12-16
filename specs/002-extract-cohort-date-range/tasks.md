---

description: "Task list for Extract Cohort Date Ranges for Healthy, Diseased, and All Data"
---

# Tasks: Extract Cohort Date Ranges for Healthy, Diseased, and All Data

**Input**: Design documents from `/specs/002-extract-cohort-date-range/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/cli-and-output-contracts.md, quickstart.md

**Tests**: Automated `unittest` unit and integration tests using synthetic real `pydicom` files in `tests/test_cohort_date_range.py` are included to validate all functional requirements, edge cases, CSV/CLI contracts, and backward compatibility with `tests/test_slice_tracking_and_eval.py`.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `scripts/`, `tests/` at repository root

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Prepare the standalone script module and synthetic DICOM test scaffolding per `plan.md`.

- [X] T001 Initialize standalone module skeleton in `scripts/extract_cohort_date_ranges.py` with `from __future__ import annotations`, module docstring, `_PROJECT_ROOT` resolution via `pathlib.Path`, standard library and `pydicom` imports, optional graceful `python-dotenv` import, and zero import-time logging or filesystem side effects (adhering to `.flake8`: `max-line-length = 88`, `extend-ignore = E501,E203`)
- [X] T002 [P] Create synthetic DICOM test fixture scaffolding in `tests/test_cohort_date_range.py` using `unittest.TestCase`, `tempfile.TemporaryDirectory`, and a reusable `write_synthetic_dicom(...)` helper built with `pydicom.dataset.FileDataset` (`enforce_file_format=True`) supporting configurable `StudyDate`, `AcquisitionDate`, `SeriesDate`, and `ContentDate` tags

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core constants, typed domain entities, and strict DICOM calendar date validation required by all user stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Define constants and typed data model classes in `scripts/extract_cohort_date_ranges.py` matching `data-model.md`: `DATE_TAG_PRIORITY: tuple[str, ...] = ("StudyDate", "AcquisitionDate", "SeriesDate")`, `DEFAULT_COHORTS: tuple[str, ...] = ("Healthy", "Diseased")`, `DEFAULT_MIN_PLAUSIBLE_YEAR: int = 1990`, `CaseStatus(str, Enum)` with exact values `VALID = "valid"`, `MULTI_DATE = "multi_date"`, `MISSING_DATE = "missing_date"`, `EMPTY = "empty"`, `UNREADABLE = "unreadable"`, and dataclasses `CaseDateRecord` (`group: str`, `case: str`, `status: CaseStatus`, `start_date: date | None`, `end_date: date | None`, `all_dates: tuple[date, ...]`, `date_source: str` in `{"StudyDate", "AcquisitionDate", "SeriesDate", ""}`, `dicom_files_found: int`, `readable_dicom_files: int`, `suspicious_date: bool`, `notes: str`), `CohortDateSummary` (`cohort: str`, `start_date: date | None`, `end_date: date | None`, `total_cases: int`, `valid_date_cases: int`, `missing_date_cases: int`, `multi_date_cases: int`, `suspicious_date_cases: int`), and `ExtractionReport` (`root_path: Path`, `cohort_summaries: list[CohortDateSummary]`, `case_records: list[CaseDateRecord]`, `missing_cohort_dirs: list[str]`), storing zero `pydicom.FileDataset` references
- [X] T004 Implement strict DICOM date parsing and clinical bounds helpers in `scripts/extract_cohort_date_ranges.py`: `parse_dicom_date(raw_value: object) -> date | None` validating stripped 8-digit ASCII strings (`^\d{8}$`) via `datetime.strptime(val, "%Y%m%d").date()` (rejecting `None`, blank strings, non-8-digit strings, `00000000`, and impossible calendar dates such as `20230230`), and `is_suspicious_date(value: date, min_plausible_year: int = DEFAULT_MIN_PLAUSIBLE_YEAR, reference_today: date | None = None) -> bool` returning `True` iff `value < date(min_plausible_year, 1, 1)` or `value > (reference_today or date.today())`

**Checkpoint**: Foundation ready — typed data entities, tag precedence constants, and strict DICOM date validation are available for all user stories.

---

## Phase 3: User Story 1 - Extract Start and End Dates for Healthy, Diseased, and All Cohorts (Priority: P1) 🎯 MVP

**Goal**: Recursively discover patient DICOM files under `Healthy` and `Diseased`, extract clinical dates using `StudyDate` -> `AcquisitionDate` -> `SeriesDate` precedence (excluding `ContentDate`/filesystem timestamps), compute exact start/end dates (`YYYY-MM-DD`) and case counts for `Healthy`, `Diseased`, and `All`, and render a formatted console summary table.

**Independent Test**: Run `extract_cohort_date_ranges()` and `format_console_summary()` against a temporary dataset with `Healthy` and `Diseased` patient directories containing arbitrary `.dcm`/`.DCM` filenames and nested subfolders with known `StudyDate`, `AcquisitionDate`, `SeriesDate`, and `ContentDate` values; verify reported `Start Date`, `End Date`, and counts for `Healthy`, `Diseased`, and `All` match ground truth exactly and `ContentDate` is never used.

### Implementation for User Story 1

- [X] T005 [US1] Implement recursive `.dcm` discovery and fast header-only per-case date extraction in `scripts/extract_cohort_date_ranges.py`: `discover_dicom_files(case_dir: Path) -> list[Path]` returning sorted files matching case-insensitive `.dcm` suffix recursively via `case_dir.rglob("*")`, and `extract_case_dates(group: str, case_dir: Path, min_plausible_year: int = DEFAULT_MIN_PLAUSIBLE_YEAR, reference_today: date | None = None) -> CaseDateRecord` reading each file via `pydicom.dcmread(dcm_path, stop_before_pixels=True, specific_tags=DATE_TAG_PRIORITY)` (default `force=False`), collecting valid dates per tag in `DATE_TAG_PRIORITY` (strictly excluding `ContentDate`, `InstanceCreationDate`, and filesystem timestamps), resolving the highest-priority tag with >= 1 valid date as `date_source`, immediately discarding `FileDataset` references, and calling `gc.collect()` after each patient case
- [X] T006 [US1] Implement cohort aggregation and dataset orchestration in `scripts/extract_cohort_date_ranges.py`: `summarize_cohort(cohort: str, records: list[CaseDateRecord]) -> CohortDateSummary` enforcing all invariants from `data-model.md` (`total_cases == valid_date_cases + missing_date_cases`, `0 <= multi_date_cases <= valid_date_cases`, `0 <= suspicious_date_cases <= valid_date_cases`, `start_date is None` iff `end_date is None` iff `valid_date_cases == 0`, `start_date <= end_date` when valid), and `extract_cohort_date_ranges(root_path: Path, cohorts: tuple[str, ...] = DEFAULT_COHORTS, min_plausible_year: int = DEFAULT_MIN_PLAUSIBLE_YEAR, reference_today: date | None = None) -> ExtractionReport` scanning only direct subdirectories of each configured cohort sorted alphabetically (ignoring non-cohort folders in `root_path` and non-directory files inside cohort folders) and computing the combined `All` summary where `All.start_date == min(...)`, `All.end_date == max(...)`, and all counts equal the exact sums across cohorts
- [X] T007 [US1] Implement aligned console table formatter `format_console_summary(report: ExtractionReport, summary_csv_path: Path | None = None, cases_csv_path: Path | None = None) -> str` in `scripts/extract_cohort_date_ranges.py` displaying `Cohort`, `Start Date`, `End Date` (`YYYY-MM-DD`, or `N/A` when `None`), `Total Cases`, `Valid Dates`, `Missing Dates`, `Multi-Date`, and `Suspicious` rows for `Healthy`, `Diseased`, and `All`, plus output CSV file paths per `contracts/cli-and-output-contracts.md` Section 2

**Checkpoint**: User Story 1 is independently functional and testable (MVP) — core cohort date-range extraction works end-to-end across `Healthy`, `Diseased`, and `All`.

---

## Phase 4: User Story 2 - Handle Missing, Malformed, or Multi-Date Patient Cases Transparently (Priority: P2)

**Goal**: Handle empty directories, corrupted/unreadable `.dcm` files, missing/malformed dates, clinically suspicious dates (`< 1990` or `> today`), multi-date patient folders, and missing cohort subdirectories without aborting, while logging diagnostic context and surfacing anomalies clearly in records and console output.

**Independent Test**: Run `extract_cohort_date_ranges()` on a mixed dataset containing an empty folder, a folder with only corrupted `.dcm` files, a folder mixing corrupted and valid `.dcm` files, a folder with missing/`00000000`/`20230230` dates, a folder with only `ContentDate`, a folder with two distinct valid `StudyDate` values, a folder with `19000101` (suspicious), and a dataset missing one cohort folder; verify zero crashes, exact `CaseStatus` assignments, both multi-date endpoints included in cohort start/end, and clear anomaly summaries.

### Implementation for User Story 2

- [X] T008 [US2] Implement fault-tolerant per-file and per-case anomaly handling in `extract_case_dates` and `extract_cohort_date_ranges` in `scripts/extract_cohort_date_ranges.py`: catch `InvalidDicomError`, `OSError`, and unexpected read errors per `.dcm` file with `WARNING` logs containing the file path while continuing to remaining files in the case; assign exact `CaseStatus` (`empty` when `dicom_files_found == 0`, `unreadable` when `dicom_files_found > 0` and `readable_dicom_files == 0`, `missing_date` when `readable_dicom_files > 0` and no valid date in `DATE_TAG_PRIORITY`, `valid` when 1 distinct date, `multi_date` when >= 2 distinct dates); set `suspicious_date = True` and log `WARNING` for dates outside `[min_plausible_year-01-01, reference_today]`; populate `"; "`-joined diagnostic `notes` (unreadable slice count, multi-date count, suspicious-date alert); and record missing configured cohort directories in `ExtractionReport.missing_cohort_dirs` with a `WARNING` log while continuing to summarize remaining cohorts and `All`
- [X] T009 [US2] Enhance `format_console_summary` in `scripts/extract_cohort_date_ranges.py` to append a missing-cohort warning line when `report.missing_cohort_dirs` is non-empty and a concise anomaly summary block whenever any `missing_date`, `empty`, `unreadable`, `multi_date`, or `suspicious_date` cases exist, referencing `case_dates.csv` for per-case inspection per `contracts/cli-and-output-contracts.md` Section 2

**Checkpoint**: User Stories 1 AND 2 both work independently — anomalous cases and missing cohorts are handled fault-tolerantly and reported transparently.

---

## Phase 5: User Story 3 - Configurable Dataset Location and Reusable Reporting Output (Priority: P3)

**Goal**: Provide a cross-platform CLI with `.env` default loading (`ROOT_PATH`, `RESULTS_PATH`), explicit isolation from pipeline resume variables (`START_CASE`, `END_CASE`, `CASE_FILTERS`), centralized logging in `main()`, and UTF-8 CSV exports for both aggregate cohort summaries (`cohort_date_ranges.csv`) and per-case audit records (`case_dates.csv`).

**Independent Test**: Invoke `scripts/extract_cohort_date_ranges.py` via CLI both with `--root-path`/`--output-dir` overrides and with `ROOT_PATH`/`RESULTS_PATH` environment variables while `START_CASE`/`END_CASE`/`CASE_FILTERS` are also set; verify full cohorts are scanned, both CSVs match exact header and value contracts in `contracts/cli-and-output-contracts.md`, exit code is `0` on success, and exit code is non-zero (`1`/`2`) when root path is missing or invalid.

### Implementation for User Story 3

- [X] T010 [US3] Implement UTF-8 CSV serialization helpers using stdlib `csv.DictWriter` (`newline=""`) in `scripts/extract_cohort_date_ranges.py`: `write_cohort_summary_csv(summaries: list[CohortDateSummary], output_path: Path) -> Path` writing exact 8 columns in order (`Cohort`, `Start Date`, `End Date`, `Total Cases`, `Valid Date Cases`, `Missing Date Cases`, `Multi-Date Cases`, `Suspicious Date Cases`, using `""` when date is `None` and zero patient identifiers), and `write_case_dates_csv(records: list[CaseDateRecord], output_path: Path) -> Path` writing exact 11 columns in order (`Group`, `Case`, `Status`, `Start Date`, `End Date`, `All Dates`, `Date Source`, `DICOM Files Found`, `Readable DICOM Files`, `Suspicious Date`, `Notes`, with `"; "`-separated ISO `YYYY-MM-DD` dates in `All Dates`) per `contracts/cli-and-output-contracts.md` Sections 3–4
- [X] T011 [US3] Implement CLI argument parsing (`build_arg_parser`), centralized logging setup helper (`configure_logging` delegating to `src/logs/loggging_format.py` `set_logging_format()` with fallback to `logging.basicConfig`), and `main(argv: list[str] | None = None) -> int` in `scripts/extract_cohort_date_ranges.py`: load `_PROJECT_ROOT / ".env"` inside `main()`, resolve `--root-path` (fallback `ROOT_PATH`), `--output-dir` (fallback `RESULTS_PATH`, default `"results"`), `--cohorts` (default `("Healthy", "Diseased")`), and `--min-plausible-year` (default `1990`) using `pathlib.Path`, explicitly ignore `START_CASE`/`END_CASE`/`CASE_FILTERS`, auto-create `output_dir`, write `cohort_date_ranges.csv` and `case_dates.csv`, print console summary, and return exit code `0` on success or non-zero (`1`/`2`) on missing/invalid root directory or unwritable output directory

**Checkpoint**: All user stories (US1, US2, US3) are independently functional and satisfy all contracts in `contracts/cli-and-output-contracts.md`.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Comprehensive unit/integration verification, quickstart validation, hygiene checks, and code style compliance.

- [X] T012 [P] Complete comprehensive unit and integration test suite in `tests/test_cohort_date_range.py` covering: `parse_dicom_date` valid/invalid/malformed strings and `is_suspicious_date` bounds; tag precedence (`StudyDate` > `AcquisitionDate` > `SeriesDate`) and strict exclusion of `ContentDate` and filesystem timestamps; recursive `.dcm`/`.DCM` discovery across nested subfolders and ignoring non-DICOM files and non-cohort directories; all 5 `CaseStatus` outcomes (`valid`, `multi_date`, `missing_date`, `empty`, `unreadable`) including mixed corrupted and valid slices; single-case cohort, missing single cohort, and zero-valid-dates edge cases with exact `All` invariants; end-to-end CLI execution verifying `--root-path`/`--output-dir`, `.env`/env fallbacks, explicit ignoring of `START_CASE`/`END_CASE`/`CASE_FILTERS`, exact `cohort_date_ranges.csv` and `case_dates.csv` schemas, and non-zero exit code on missing/invalid root path
- [X] T013 Run full test suite (`PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -v`), run end-to-end `quickstart.md` CLI verification against a temporary synthetic dataset, confirm zero stray `app_*.log` or patient CSV files remain in the repository root, and verify `.flake8` style compliance (`max-line-length = 88`, `extend-ignore = E501,E203`) across `scripts/extract_cohort_date_ranges.py` and `tests/test_cohort_date_range.py`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately (`T001` and `T002` in parallel)
- **Foundational (Phase 2)**: Depends on `T001` — BLOCKS User Stories 1, 2, and 3
- **User Story 1 (Phase 3, P1)**: Depends on Foundational (`T003`, `T004`)
- **User Story 2 (Phase 4, P2)**: Depends on User Story 1 core functions (`T005`–`T007`) because it hardens the same extraction and console-summary functions in `scripts/extract_cohort_date_ranges.py`
- **User Story 3 (Phase 5, P3)**: Depends on Phase 2 (`T003`) for CSV writers (`T010`) and on Phases 3–4 (`T006`–`T009`) for CLI orchestration (`T011`)
- **Polish (Phase 6)**: `T012` can begin once function signatures stabilize after `T006`/`T010` and finishes after `T011`; `T013` runs final end-to-end verification after `T011` and `T012`

### User Story Dependencies

- **User Story 1 (P1)**: Depends only on Phase 2 (`T003`, `T004`) — complete standalone MVP
- **User Story 2 (P2)**: Builds fault-tolerance and anomaly reporting directly into US1's scanning and summary functions
- **User Story 3 (P3)**: Wraps US1 and US2 with CSV artifact export and configurable `.env`/CLI invocation

### Parallel Opportunities

- **Phase 1**: `T001` (`scripts/extract_cohort_date_ranges.py`) and `T002` (`tests/test_cohort_date_range.py`) modify separate files and can run in parallel.
- **Phase 5 + Phase 6**: Once `T003`–`T009` are complete, `T012` (`tests/test_cohort_date_range.py`) for US1/US2 scenarios can be authored in parallel with `T010`–`T011` (`scripts/extract_cohort_date_ranges.py`).

---

## Parallel Example: Setup & Test Authoring

```bash
# Phase 1 — separate files in parallel:
Task T001: "Initialize standalone module skeleton in scripts/extract_cohort_date_ranges.py"
Task T002: "Create synthetic DICOM test fixture scaffolding in tests/test_cohort_date_range.py"

# After Phase 4 — CLI/CSV implementation and test authoring in parallel across separate files:
Task T010/T011: "Implement CSV writers and CLI main() in scripts/extract_cohort_date_ranges.py"
Task T012: "Complete unit and integration tests in tests/test_cohort_date_range.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`–`T002`)
2. Complete Phase 2: Foundational (`T003`–`T004`)
3. Complete Phase 3: User Story 1 (`T005`–`T007`)
4. **STOP and VALIDATE**: Verify `extract_cohort_date_ranges()` and `format_console_summary()` accurately compute start-to-end date ranges for `Healthy`, `Diseased`, and `All` using `StudyDate` -> `AcquisitionDate` -> `SeriesDate` precedence.

### Incremental Delivery

1. Setup + Foundational (`T001`–`T004`) → Data model, tag precedence, and strict DICOM date parsing ready
2. Add User Story 1 (`T005`–`T007`) → Core recursive DICOM scanner, cohort/`All` aggregation, and console summary (MVP)
3. Add User Story 2 (`T008`–`T009`) → Full fault tolerance for empty/unreadable/missing/multi-date/suspicious cases and missing cohort directories
4. Add User Story 3 (`T010`–`T011`) → Configurable `.env`/CLI entry point (ignoring resume bounds) and UTF-8 `cohort_date_ranges.csv` + `case_dates.csv` exports
5. Polish (`T012`–`T013`) → Full synthetic DICOM test suite, quickstart validation, and `.flake8` verification

---

## Notes

- All tasks touching `scripts/extract_cohort_date_ranges.py` run sequentially to avoid same-file edit conflicts; `[P]` is reserved strictly for independent work across `scripts/extract_cohort_date_ranges.py` and `tests/test_cohort_date_range.py`.
- Verify zero regressions on existing `tests/test_slice_tracking_and_eval.py` when running `PYTHONPATH=src:. .venv/bin/python -m unittest discover -s tests -v`.
- Keep all generated CSV outputs inside git-ignored `results/` (or temporary test directories); never commit patient-identifying CSVs or DICOM files.
