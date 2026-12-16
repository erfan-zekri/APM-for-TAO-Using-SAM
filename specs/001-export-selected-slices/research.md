# Research & Technical Decisions: Store Selected Slices and Best Eye Slice for Ground Truth Comparison

**Feature**: `001-export-selected-slices`
**Date**: 2026-11-05

## 1. Slice Identifier Propagated from `Slice` to `Eye`

- **Decision**: Pass `slice_number: int = int(self.instance_number)` into `Eye(...)` during `Slice._check_circles()` and store it as an integer attribute `self.slice_number` on `Eye`. Clear `self.slice_number = None` inside `Eye.close()`.
- **Rationale**:
  - `Slice.__init__` already extracts `self.instance_number = self.dc.InstanceNumber`.
  - Storing only the scalar `int(self.instance_number)` on `Eye` avoids holding a reference to the parent `Slice` object or its `pydicom.FileDataset` (`self.dc`), complying with Principle III (Deterministic Memory & Resource Lifecycle Management).
  - Existing `results/Healthy.csv` already demonstrates integer `InstanceNumber` values (`115`, `113`) under `Left Eye Slice Number` and `Right Eye Slice Number`.
- **Alternatives Considered**:
  - *Store reference to `Slice` on `Eye`*: Rejected because keeping `Eye.slice` alive for top-K eyes after `Slice` processing could prevent garbage collection of `Slice` buffers until `Case.close()`.
  - *Use 0-based series array index*: Rejected per user clarification (Q2: Option A — DICOM `InstanceNumber` matches expert clinical ground truth).

## 2. Tracking Selected Processing Slices ("Green Sequence") on `Case`

- **Decision**: In `Case.process()`, capture the ordered list of DICOM instance numbers for the selected green sequence (`self.selected_slice_numbers: list[int] = [int(s.instance_number) for s in selected_slices]`) and also track the subset of green slices that passed the secondary `_good_slice` area-ratio filter during segmentation if needed, while storing the selected green sequence slice numbers in `self.selected_slice_numbers`. Clear `self.selected_slice_numbers = None` in `Case.close()`.
- **Rationale**:
  - `Case._process_dicom_images()` returns `green_slices`, which are the consecutive symmetric slices selected for processing (`selected_slices` in `Case.process()`).
  - Recording `[int(s.instance_number) for s in selected_slices]` as a comma-separated string (e.g., `"110, 111, 112, 113, 114, 115"`) in the CSV column `Selected Slices` and in `metadata.txt` makes it unambiguous to parse in `scripts/evaluate.py` even if a sequence has non-unit step or a single slice, while remaining human-readable in Excel/CSV viewers.
- **Alternatives Considered**:
  - *Range string only (`110-115`)*: Slightly shorter, but if a DICOM series has missing instance numbers or tolerance skips, a range string hides gaps. However, supporting both comma-separated lists (e.g. `"110, 111, 112"`) and range notation (`"110-112"`) in the parser of `scripts/evaluate.py` is trivial and ensures robustness. We will format `Selected Slices` as comma-separated instance numbers (e.g., `"110, 111, 112"`) and support both comma-separated and hyphen-range parsing in `scripts/evaluate.py`.

## 3. Cohort CSV (`{group_type}.csv`) and Per-Case `metadata.txt` Schema

- **Decision**:
  1. **Cohort CSV (`{group_type}.csv`)**: Extend the DataFrame columns in `src/main.py` to:
     - `Case`
     - `Left Eye mm Distance`
     - `Right Eye mm Distance`
     - `Left Eye Pixel Distance`
     - `Right Eye Pixel Distance`
     - `Left Eye Result Path`
     - `Right Eye Result Path`
     - `Left Eye Ophthalmopathy`
     - `Right Eye Ophthalmopathy`
     - `Left Eye Slice Number`
     - `Right Eye Slice Number`
     - `Selected Slices`
  2. **Per-case `metadata.txt`**: Include:
     - `SELECTED SLICES: <comma-separated slice numbers>` at the top of `metadata.txt`
     - Under `LEFT EYE`: `Best Slice: <slice_number>` and per candidate `<idx> (Slice <slice_number>): <circle_score>`
     - Under `RIGHT EYE`: `Best Slice: <slice_number>` and per candidate `<idx> (Slice <slice_number>): <circle_score>`
- **Rationale**:
  - Matches existing column naming conventions in `results/Healthy.csv` (`Left Eye Slice Number`, `Right Eye Slice Number`) and adds `Selected Slices` right after them, preserving all existing columns in their exact positions so existing scripts/spreadsheets never break.
  - Enriches `metadata.txt` so clinicians inspecting a case folder immediately see all selected slices, each top-K candidate's slice number and circle score, and the winning best slice per eye.
- **Alternatives Considered**:
  - *Separate CSV file for slice numbers*: Rejected because keeping all case-level predictions in `{group_type}.csv` allows single-file inspection and direct loading in `scripts/evaluate.py`.

## 4. Ground Truth Slice Comparison in `scripts/evaluate.py`

- **Decision**: Enhance `scripts/evaluate.py` (both `evaluate()` and `evaluate_all()`) to check if ground truth DataFrame contains `left_selected_slice` and `right_selected_slice` and predicted DataFrame contains `Left Eye Slice Number` and `Right Eye Slice Number` (and optionally `Selected Slices`). When present, compute and print:
  - **Best Eye Slice Comparison** (per eye and combined):
    - Exact Match Accuracy (% of valid cases where predicted best eye slice == expert slice)
    - Slice Offset Regression Metrics: MAE, MSE, RMSE (in slice numbers) using existing `evaluate_eye_regression`
    - Missing / No-value cases list
  - **Selected Slices Containment** (when `Selected Slices` column is present):
    - Containment Rate (% of valid cases where the expert's `left_selected_slice` / `right_selected_slice` is contained within the pipeline's `Selected Slices` list)
    - List of cases where the expert slice fell outside `Selected Slices`
- **Rationale**:
  - Directly satisfies User Story 3 and FR-005 using the exact column names provided by the user (`right_selected_slice`, `left_selected_slice`).
  - Gracefully skips slice evaluation if either the ground truth Excel file or a legacy predicted CSV lacks the slice columns, preserving 100% backward compatibility.
- **Alternatives Considered**:
  - *Separate evaluation script*: Rejected per user clarification Q3: Option A.
