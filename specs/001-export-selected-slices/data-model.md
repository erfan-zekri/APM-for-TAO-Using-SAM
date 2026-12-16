# Data Model: Store Selected Slices and Best Eye Slice for Ground Truth Comparison

**Feature**: `001-export-selected-slices`
**Date**: 2026-11-05

## Domain Entities & Attributes

### 1. `Slice` (`src/models/slice.py`)
Represents a single orbital CT DICOM cross-section.

| Attribute | Type | Source / Lifecycle | Description |
|-----------|------|--------------------|-------------|
| `img_path` | `str` | `__init__` | Normalized file path to the `.dcm` file |
| `dc` | `pydicom.FileDataset \| None` | `__init__` → cleared in `close()` | Loaded DICOM dataset |
| `instance_number` | `int` | `int(self.dc.InstanceNumber)` | Canonical DICOM slice number (`InstanceNumber`), retained as lightweight `int` |
| `ratio` | `float \| None` | `calculate_ratio_and_overlay_image()` | Symmetry ratio between left and right zygomatic-nasal lines |
| `ratio_is_fine` | `bool` | `@property` | `0.8 < ratio < 1.2` |

**Validation & Behavior**:
- When `Slice._check_circles()` instantiates `Eye` candidates, it passes `slice_number=int(self.instance_number)` to `Eye.__init__()`.
- `Slice.close()` releases heavy objects (`dc`, `overlay_image`, `rotation_corrected_image`).

---

### 2. `Eye` (`src/models/eye.py`)
Represents a segmented ocular globe candidate (Left or Right) extracted from a `Slice`.

| Attribute | Type | Source / Lifecycle | Description |
|-----------|------|--------------------|-------------|
| `circle` | `Circle \| None` | `__init__` → cleared in `close()` | Hough circle prompt (`x, y, radius`) |
| `masks` / `mask` | `np.ndarray \| None` | `__init__` → cleared in `close()` | Best connected-component SAM mask |
| `confidences` | `np.ndarray \| None` | `__init__` → cleared in `close()` | SAM confidence scores |
| `eye_side` | `EyeSide \| None` | `__init__` → cleared in `close()` | `EyeSide.LEFT` or `EyeSide.RIGHT` |
| `slice_number` | `int \| None` | `__init__(..., slice_number=None)` → cleared in `close()` | **NEW**: Source slice's DICOM `InstanceNumber` |
| `circle_score` | `float` | `__init__` | Circularity score of `self.mask` |
| `mask_area` | `int \| None` | `__init__` → cleared in `close()` | Pixel area of `self.mask` |
| `pixel_distance` | `float \| None` | `calculate_distance()` → cleared in `close()` | Signed pixel distance from interzygomatic line to posterior globe point |
| `mm_distance` | `float \| None` | `calculate_distance()` → cleared in `close()` | Signed physical millimeter distance |
| `is_diseased` | `bool` | `@property` | `self.mm_distance < DISEASED_THRESHOLD` |

**Validation & Behavior**:
- `slice_number` is an optional `int | None` (default `None` for backward compatibility) representing the DICOM `InstanceNumber`.
- `create_image()` includes the slice number in the figure title or keeps the title informative while `Case.save_results()` writes `slice_number` to `metadata.txt`.
- `Eye.close()` sets `self.slice_number = None` along with all other attributes.

---

### 3. `Case` (`src/models/case.py`)
Encapsulates a single patient's orbital CT study and orchestrates slice selection, eye segmentation, best-eye selection, and result persistence.

| Attribute | Type | Source / Lifecycle | Description |
|-----------|------|--------------------|-------------|
| `path` | `str \| None` | `__init__` → cleared in `close()` | Patient case folder path |
| `group_name` | `str \| None` | `__init__` → cleared in `close()` | Cohort group name (e.g., `Healthy`, `Diseased`) |
| `name` | `str \| None` | `__init__` → cleared in `close()` | Patient case identifier |
| `slices` | `list[Slice] \| None` | `__init__` → cleared in `close()` | All loaded slices in the case |
| `selected_slice_numbers` | `list[int] \| None` | **NEW**: `process()` → cleared in `close()` | Ordered list of DICOM `InstanceNumber`s for the selected consecutive "green" slices |

**Best Eyes Info Dictionary (`Case.retrieve_best_eyes_info()`)**:
Extended with:
- `best_left_eye_slice_number`: `int | str` (`best_left_eye.slice_number` if `best_left_eye` and `best_left_eye.slice_number is not None` else `""`)
- `best_right_eye_slice_number`: `int | str` (`best_right_eye.slice_number` if `best_right_eye` and `best_right_eye.slice_number is not None` else `""`)
- `selected_slices`: `str` (comma-separated string of `self.selected_slice_numbers`, e.g., `"110, 111, 112, 113, 114, 115"`, or `""` if empty)

---

### 4. Ground Truth & Evaluation Data Model (`scripts/evaluate.py`)

| Column / Field | File | Type | Description |
|----------------|------|------|-------------|
| `Left Eye Slice Number` | Predicted CSV (`{group_type}.csv`) | `int \| NaN` | Predicted `InstanceNumber` for best left eye |
| `Right Eye Slice Number` | Predicted CSV (`{group_type}.csv`) | `int \| NaN` | Predicted `InstanceNumber` for best right eye |
| `Selected Slices` | Predicted CSV (`{group_type}.csv`) | `str` | Comma-separated `InstanceNumber`s of selected green slices |
| `left_selected_slice` | Ground Truth Excel (`.xlsx`) | `int \| float \| NaN` | Expert-annotated reference slice number for left eye |
| `right_selected_slice` | Ground Truth Excel (`.xlsx`) | `int \| float \| NaN` | Expert-annotated reference slice number for right eye |
