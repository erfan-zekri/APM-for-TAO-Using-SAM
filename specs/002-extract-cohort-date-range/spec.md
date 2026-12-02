# Feature Specification: Extract Cohort Date Ranges for Healthy, Diseased, and All Data

**Feature Branch**: `feature/extract-cohort-date-range`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "please create a new branch out of fix/major-revision and I want an script to extract start to end date of Healthy, Diseased, and All data"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Extract Start and End Dates for Healthy, Diseased, and All Cohorts (Priority: P1)

Clinical researchers preparing study documentation and manuscript revisions need to determine the earliest (start) and latest (end) examination dates across the `Healthy` patient cohort, the `Diseased` patient cohort, and the combined `All` dataset so they can accurately report the study enrollment and data collection period for each group.

**Why this priority**: Reporting the exact study collection period for Healthy controls, Diseased patients, and the full cohort is the core objective of the request and is routinely required for clinical manuscript submissions and peer-review revisions.

**Independent Test**: Can be fully tested by running the date-range extraction utility against a dataset organized into `Healthy` and `Diseased` patient folders containing DICOM studies with known examination dates, and verifying that the reported start date, end date, and case counts for `Healthy`, `Diseased`, and `All` match the ground truth dates exactly.

**Acceptance Scenarios**:

1. **Given** a dataset containing `Healthy` and `Diseased` patient directories with valid DICOM examination dates, **When** the researcher runs the date-range extraction utility, **Then** the system reports the earliest date (start date), latest date (end date), total patient count, and valid-date patient count separately for `Healthy`, `Diseased`, and `All`.
2. **Given** `Healthy` cases spanning an earlier or narrower date window than `Diseased` cases (or vice versa), **When** the combined `All` summary is computed, **Then** the `All` start date equals the earliest valid date across both cohorts and the `All` end date equals the latest valid date across both cohorts.
3. **Given** patient directories whose DICOM slices use arbitrary filenames or are organized inside nested subdirectories, **When** the extraction runs, **Then** every patient directory is discovered and read without relying on fixed filenames.

---

### User Story 2 - Handle Missing, Malformed, or Multi-Date Patient Cases Transparently (Priority: P2)

Clinical researchers auditing dataset quality need the extraction utility to handle missing date fields, malformed dates, unreadable DICOM files, empty patient folders, or patient folders containing scans from multiple dates without crashing, while clearly summarizing affected cases so anomalies can be verified before reporting figures in a manuscript.

**Why this priority**: Real-world hospital DICOM archives frequently contain partially anonymized headers, corrupted slices, empty folders, or follow-up scans mixed into a patient folder; silently skipping or crashing on one case would either block reporting or produce misleading study periods.

**Independent Test**: Can be tested independently by running the utility on a mixed test dataset containing valid cases alongside cases with missing date tags, invalid calendar values (e.g., `00000000`), unreadable files, empty folders, and a patient folder with two distinct scan dates, verifying that extraction completes cleanly and flags every anomalous case accurately.

**Acceptance Scenarios**:

1. **Given** a dataset where one or more patient cases contain corrupted or unreadable DICOM files or empty directories, **When** the extraction runs, **Then** the system logs diagnostic context for the affected cases, counts them as missing/unreadable, and completes extraction for all remaining cases without aborting.
2. **Given** a patient case whose DICOM date attribute is absent, blank, or not a valid calendar date, **When** the extraction runs, **Then** that invalid value is rejected (not included in start/end calculations) and the case is counted under missing/invalid dates.
3. **Given** a single patient directory containing valid DICOM slices with more than one distinct examination date (e.g., multiple visits), **When** the extraction runs, **Then** the case's earliest and latest dates are both accounted for in the cohort span and the case is flagged as a multi-date patient for researcher review.

---

### User Story 3 - Configurable Dataset Location and Reusable Reporting Output (Priority: P3)

Clinical collaborators working across different workstations and cloud environments need to point the extraction utility at any dataset location without editing source code, and obtain standardized date outputs (`YYYY-MM-DD`) in a format suited for both immediate reading and audit verification without risking patient privacy in version control.

**Why this priority**: Researchers run utilities on local Linux/Windows workstations and shared compute environments where dataset locations differ and partial pipeline run settings may already exist in the workspace configuration.

**Independent Test**: Can be tested independently by invoking the utility with an explicit dataset location (and when workspace batch-processing start/end case filters are configured), confirming that the full `Healthy` and `Diseased` cohorts are scanned completely and outputs are produced cleanly without modifying source files.

**Acceptance Scenarios**:

1. **Given** a researcher specifies a dataset root path via configuration or invocation option, **When** the utility runs, **Then** it reads patient cohorts from that location without requiring any code edits and operates consistently regardless of operating system path conventions.
2. **Given** workspace pipeline settings include partial batch-processing bounds (such as starting or stopping at a particular patient case), **When** the date-range extraction utility runs, **Then** it ignores those partial pipeline bounds by default and evaluates all cases in `Healthy` and `Diseased`.

---

### Edge Cases

- What happens when one cohort directory (`Healthy` or `Diseased`) is missing or contains zero cases with valid dates? The utility reports an unavailable/empty date range for that cohort with a clear warning, while still computing valid start and end dates for the other cohort and for `All`.
- What happens when neither cohort contains any valid dates? The utility completes gracefully without crashing, reports unavailable date ranges for `Healthy`, `Diseased`, and `All`, and summarizes the count of missing/unreadable cases.
- What happens when the dataset root directory contains additional folders or stray files alongside `Healthy` and `Diseased`? By default, only the `Healthy` and `Diseased` cohorts are aggregated into the cohort report and `All` summary, and non-directory files inside cohort folders are safely ignored.
- What happens when a patient directory contains a mix of valid DICOM files and non-DICOM or corrupted files? Unreadable or non-DICOM files are skipped gracefully so valid DICOM files in the same patient folder can still supply the examination date.
- What happens when a DICOM header contains an implausible calendar date (e.g., malformed string like `00000000` or impossible date like February 30)? Invalid calendar dates are rejected and counted as missing/invalid; syntactically valid dates outside expected clinical bounds (e.g., before 1990 or in the future) are flagged with a warning for manual review.
- What happens when a patient cohort has only one case with a valid date? Both the start date and end date for that cohort equal that single date.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST scan all patient case directories inside the `Healthy` and `Diseased` cohort folders under a configurable dataset root directory, discovering DICOM files recursively regardless of filename or nested folder depth.
- **FR-002**: System MUST extract patient examination dates from DICOM metadata using `StudyDate` as the primary field, falling back in order to `AcquisitionDate` and then `SeriesDate` only when `StudyDate` is missing or invalid (explicitly excluding non-clinical export/content timestamps such as `ContentDate`), and MUST record which metadata field supplied each case's date.
- **FR-003**: System MUST validate every extracted raw DICOM date string as a real calendar date, normalize valid dates to ISO 8601 format (`YYYY-MM-DD`), reject blank or invalid calendar dates, and warn on syntactically valid but clinically suspicious dates (e.g., before 1990 or after the current date).
- **FR-004**: System MUST compute and report for each of `Healthy`, `Diseased`, and `All` (the combined union of `Healthy` and `Diseased`): the earliest examination date (Start Date), the latest examination date (End Date), total number of patient cases found, number of cases with valid dates, and number of cases missing valid dates.
- **FR-005**: System MUST deliver extraction results by printing a formatted cohort date-range summary (`Healthy`, `Diseased`, and `All`) to the console AND writing two structured tabular reports to a configurable output directory: (a) a cohort date-range summary file containing start date, end date, and case completeness counts for `Healthy`, `Diseased`, and `All`, and (b) a per-case extracted dates audit file recording cohort, case identifier, extracted date(s), supplying date field, and case status.
- **FR-006**: System MUST handle per-case and per-file failures (empty directories, non-DICOM files, unreadable/corrupted DICOM files, or missing date metadata) with fault-tolerant diagnostic logging so that failures on individual cases never abort processing of the remaining cohort.
- **FR-007**: System MUST inspect all distinct examination dates within a patient directory (or cleanly handle multi-date cases) so that if a patient folder contains multiple distinct valid dates, both the patient's earliest and latest dates contribute to the cohort range and the case is flagged in diagnostics.
- **FR-008**: System MUST release file handles and per-case metadata objects promptly after reading each case so memory usage remains bounded across large multi-hundred-case datasets, and MUST NOT hardcode machine-specific local paths or commit patient-identifying output artifacts into version control.
- **FR-009**: System MUST ignore partial pipeline execution resume bounds (such as single-run start/end case offsets) by default so that the extracted date range always reflects the complete `Healthy`, `Diseased`, and `All` dataset unless the user explicitly targets a different dataset root.

### Key Entities *(include if feature involves data)*

- **Cohort (`Healthy`, `Diseased`, `All`)**: A logical grouping of patient cases; `Healthy` and `Diseased` correspond to dataset subdirectories, and `All` represents their combined union. Attributes include cohort name, start date, end date, total case count, valid-date case count, missing-date case count, and multi-date case count.
- **Patient Case**: A single patient directory within a cohort containing one or more orbital CT DICOM slices. Attributes include case identifier (folder name), assigned cohort (`Healthy` or `Diseased`), extracted examination date(s), date source metadata attribute, and status (valid, missing date, unreadable/empty, or multi-date).
- **Date Range Summary**: The final reported summary across `Healthy`, `Diseased`, and `All` giving the inclusive start-to-end date span (`YYYY-MM-DD`) and cohort completeness counts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of patient directories inside `Healthy` and `Diseased` containing at least one readable DICOM file with a valid examination date are included in the corresponding cohort and `All` date-range calculations, with zero cases dropped due to non-standard filenames, nested subfolders, or unrelated pipeline resume settings.
- **SC-002**: The reported `All` start date and `All` end date match the exact minimum and maximum valid examination dates across `Healthy` and `Diseased` with 100% consistency.
- **SC-003**: 100% of anomalous cases (empty folders, unreadable files, missing or malformed dates, and multi-date patient folders) are explicitly counted and reported without terminating execution for remaining cases.
- **SC-004**: A researcher can obtain complete, standardized (`YYYY-MM-DD`) start-to-end date ranges for `Healthy`, `Diseased`, and `All` cohorts across a full clinical dataset (hundreds of patient cases) in a single run completing in under 2 minutes without editing source code.

## Assumptions

- Input datasets follow the project's standard directory hierarchy (`<DatasetRoot>/Healthy/<PatientCase>/*.dcm` and `<DatasetRoot>/Diseased/<PatientCase>/*.dcm`), while tolerating nested subdirectories and arbitrary `.dcm` filenames within each `<PatientCase>` directory.
- Examination dates are stored inside DICOM header metadata in standard DICOM date format (`YYYYMMDD`) and are normalized to `YYYY-MM-DD` for reporting.
- Existing workspace dataset root configuration can serve as the default input location when no explicit path is supplied at invocation time, while remaining overridable for portability across local Linux/Windows workstations and cloud notebooks.
- Any generated files containing patient folder identifiers will be written only to configurable, non-version-controlled output locations to maintain patient privacy compliance.
