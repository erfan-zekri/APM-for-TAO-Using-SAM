# Feature Specification: Store Selected Slices and Best Eye Slice for Ground Truth Comparison

**Feature Branch**: `001-export-selected-slices`

**Created**: 2026-11-05

**Status**: Draft

**Input**: User description: "I want to store both selected slices for processing and the best eye slice selected to compare it with ground truth which is written by expert."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record Selected Slices and Best Eye Slice in Case Outputs (Priority: P1)

Researchers and clinicians running the ophthalmopathy assessment pipeline need each processed patient case to record both the sequence of anatomically selected slices (the candidate slices chosen for eye segmentation processing) and the specific slice selected as the best left eye and best right eye measurement slice, so they can directly compare the automated slice selection against expert-written ground truth records.

**Why this priority**: Without recording which slices were selected for processing and which slice yielded the final left and right eye measurements, researchers cannot verify whether measurement discrepancies against expert ground truth stem from slice selection or from globe segmentation/landmark placement.

**Independent Test**: Can be fully tested by running the pipeline on a single patient case with result saving enabled and verifying that the generated summary table and per-case metadata output contain the list/range of selected processing slices as well as the exact slice identifiers for the best left eye and best right eye.

**Acceptance Scenarios**:

1. **Given** a patient CT series with valid orbital slices and result saving enabled, **When** the pipeline completes processing the case, **Then** the cohort summary output records the selected processing slice identifiers and the best left and right eye slice identifiers alongside the proptosis distance and classification measurements.
2. **Given** a patient case where the best left eye and best right eye originate from different CT slices, **When** results are saved, **Then** the left eye slice identifier and right eye slice identifier are recorded independently and accurately reflect each eye's source slice.
3. **Given** a patient case where no valid eye segmentation is found for one or both eyes despite having selected slices for processing, **When** results are saved, **Then** the selected slices for processing are still recorded and the missing best eye slice field is left empty without causing a pipeline error.

---

### User Story 2 - Record Candidate Slice Numbers and Selected Sequence in Case Metadata (Priority: P2)

Clinicians auditing pipeline behavior need the per-case metadata report in the case results directory to record the sequence of selected candidate slices for processing and associate each saved top-K eye candidate and best eye selection with its source slice number, enabling rapid cross-referencing between saved eye images (`Left_{idx}.png`, `Right_{idx}.png`) and expert annotations.

**Why this priority**: While cohort-level summary columns enable automated comparison across all patients, per-case metadata records allow clinical experts to see which slice each top-K candidate came from and inspect the full range of candidate slices when investigating false positives, false negatives, or slice selection mismatches.

**Independent Test**: Can be tested independently by inspecting a processed case's metadata file under the results directory and confirming that the selected processing slice numbers and the slice number for each saved top-K eye candidate and best eye are clearly recorded.

**Acceptance Scenarios**:

1. **Given** a patient case processed with result saving enabled, **When** the case results are written to the case output folder, **Then** the per-case metadata report identifies the source slice number (`InstanceNumber`) for each saved top-K eye candidate alongside its circularity score and marks the selected best left and right eye slice numbers.
2. **Given** a patient case with a consecutive sequence of selected ("green") slices, **When** results are saved, **Then** the selected slice numbers for processing are recorded in both the cohort summary report and the per-case metadata report so an auditor can see all slices that entered the segmentation stage.

---

### User Story 3 - Compare Automated Slice Selection Against Expert Ground Truth in Evaluation (Priority: P3)

Researchers running the offline evaluation workflow against expert-annotated ground truth spreadsheets need to compare the pipeline's selected slices for processing and best left/right eye slices against the expert's reference slice columns (`left_selected_slice` and `right_selected_slice`), quantifying slice selection agreement alongside proptosis classification and distance regression metrics.

**Why this priority**: Automating the comparison between stored slice selections and expert ground truth turns the newly stored slice data into actionable evaluation metrics across the Healthy and Diseased cohorts.

**Independent Test**: Can be tested by running the evaluation workflow with a prediction file containing the stored slice columns and a ground truth file containing `left_selected_slice` and `right_selected_slice` columns, verifying that slice agreement, slice offset error, and containment within the selected processing slices are reported without breaking backward compatibility when ground truth slice columns are absent.

### Acceptance Scenarios:

1. **Given** predicted results containing selected processing slices and best eye slice numbers and an expert ground truth spreadsheet containing `left_selected_slice` and `right_selected_slice`, **When** the evaluation workflow is executed, **Then** it reports slice comparison metrics for left, right, and combined eyes (including Selected Slice Range Coverage/Recall of whether the expert ground truth slice is covered within `Selected Slices`, Precision/F1 or hit rate, exact match rate with the best eye slice, and slice distance error such as MAE/MSE/RMSE in slice numbers).
2. **Given** an expert ground truth file that does not include `left_selected_slice` or `right_selected_slice` columns, **When** the evaluation workflow is executed, **Then** it still completes standard classification and distance regression evaluation without failing.

---

### Edge Cases

- What happens when a patient case has no valid consecutive symmetric ("green") sequence of slices? The case logs a warning, skips eye extraction without crashing the batch run, and does not write corrupted slice entries.
- What happens when one eye (e.g., Left Eye) yields a valid circular segmentation mask on a selected slice, but the other eye (Right Eye) yields no valid mask across all selected slices? The selected processing slices and the valid eye's best slice number are still recorded, while the missing eye's best slice number is recorded as empty.
- What happens when a ground truth row has a missing or non-numeric value in `left_selected_slice` or `right_selected_slice`? The evaluation workflow excludes that eye from slice comparison metrics (analogous to missing distance/proptosis values) and logs the case under missing slice values without crashing.
- What happens when the selected ("green") sequence contains a single slice vs. multiple slices? Both single-slice and multi-slice sequences are formatted consistently so downstream evaluation can parse the complete list/range of selected slice numbers.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST retain the association between each extracted eye candidate and the source CT slice's DICOM `InstanceNumber` from which it was segmented.
- **FR-002**: When saving case results, System MUST record the best left eye's slice number (`Left Eye Slice Number`), the best right eye's slice number (`Right Eye Slice Number`), and the list/range of selected processing slice numbers (`Selected Slices`) in the cohort summary report (`{group_type}.csv`).
- **FR-003**: When saving case results, System MUST record the list/range of selected processing slice numbers and the source slice number (`InstanceNumber`) for each top-K left and right eye candidate in the per-case metadata report (`metadata.txt`) without exporting extra raw/overlay slice image files.
- **FR-004**: System MUST use the DICOM `InstanceNumber` attribute of each slice as the canonical slice identifier across cohort summary reports, per-case metadata, and ground truth comparisons.
- **FR-005**: When `left_selected_slice` and `right_selected_slice` columns are present in the expert ground truth file, the evaluation workflow MUST compare them against the predicted best eye slice numbers and selected processing slice range (`Selected Slices`), reporting for Left Eye, Right Eye, and combined cohorts: (a) Selected Slice Range Coverage / Recall (whether the expert ground truth slice is covered inside the predicted `Selected Slices` range), Precision (proportion of predicted `Selected Slices` matching the expert ground truth slice, or case-level Precision/Recall/F1 of covering the ground truth slice), and list of uncovered cases, and (b) Best Eye Slice Exact Match Accuracy and numeric slice offset metrics (MAE, MSE, RMSE) between the predicted best eye slice and the expert slice.
- **FR-006**: All slice tracking and export operations MUST release memory and file handles upon case completion so that retaining slice metadata does not increase memory consumption across multi-case batch runs.

### Key Entities *(include if feature involves data)*

- **Slice**: Represents an individual orbital CT cross-section; holds anatomical symmetry ratio, orientation, slice identifier, file path, and extracted eye candidates.
- **Selected Slices for Processing ("Green Sequence")**: The longest consecutive sequence of anatomically symmetric slices within a patient's largest orbital CT series that pass landmark ratio validation and are forwarded to globe segmentation.
- **Best Eye Slice**: The specific slice from the selected processing slices that produced the chosen best left or right eye measurement candidate (selected by largest valid circular globe area among top-K candidates).
- **Expert Ground Truth Record**: Clinical reference data authored by an expert containing ground truth proptosis classifications, millimeter distances, and reference slice selections per patient case.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of successfully processed patient cases with result saving enabled include both the selected processing slice information and the best left/right eye slice identifiers in the generated output artifacts.
- **SC-002**: Researchers can identify for 100% of evaluated cases whether the expert-selected slice falls within the pipeline's selected processing slices and how many slices apart the pipeline's best eye slice is from the expert ground truth slice.
- **SC-003**: Batch processing memory footprint across consecutive cases remains bounded with zero unreleased slice or figure resources after each case completes.
- **SC-004**: Existing proptosis distance calculations (millimeter and pixel distances) and ophthalmopathy classifications remain 100% identical (zero regression) when slice storage is enabled.

## Assumptions

- Each eye candidate is created during slice processing and can carry lightweight scalar slice identifiers without retaining heavy image data after the slice is closed.
- Both left and right eyes are evaluated independently and may originate from either the same CT slice or two different CT slices within the selected green sequence.
- Existing configuration settings for result saving, output paths, and top-K candidate count continue to govern where and when case output artifacts are written.
