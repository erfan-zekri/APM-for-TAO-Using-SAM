# Quickstart & Validation Guide: Store Selected Slices and Best Eye Slice

**Feature**: `001-export-selected-slices`
**Date**: 2026-11-05

## Prerequisites

- Python environment with dependencies from `requirements.txt` installed (`.venv` active)
- SAM checkpoint (`sam_vit_h_4b8939.pth`) configured via `MODEL_PATH` when running full DICOM cases
- `flake8` for code style verification

## 1. Run Unit / Smoke Verification on Slice Tracking & Evaluation

You can validate the `Eye` -> `Slice` -> `Case` slice number propagation, `metadata.txt` formatting, CSV output schema, and `scripts/evaluate.py` slice comparison without needing full GPU inference by running the verification test suite:

```bash
pytest tests/
```

## 2. Run Pipeline on a Patient Case with Result Saving

```bash
export ROOT_PATH="/path/to/Data"
export MODEL_PATH="/path/to/sam_vit_h_4b8939.pth"
export RESULTS_PATH="results"
export SAVE_RESULTS=1
export CASE_FILTERS="ABASIMOHAMAD"

python src/main.py
```

### Expected Outcomes
1. `results/{group_type}.csv` contains columns `Left Eye Slice Number`, `Right Eye Slice Number`, and `Selected Slices` populated with the DICOM `InstanceNumber`s.
2. `results/{group_type}/{case_name}/metadata.txt` lists `SELECTED SLICES: ...`, `Best Slice: ...`, and the slice number for each top-K candidate.

## 3. Run Ground Truth Evaluation (`scripts/evaluate.py`)

### Single Cohort Evaluation
```bash
python scripts/evaluate.py results/Healthy.csv /path/to/Healthy_GT.xlsx
```

### Combined Cohort Evaluation (Diseased + Healthy)
```bash
python scripts/evaluate.py \
  results/Diseased.csv /path/to/Diseased_GT.xlsx \
  results/Healthy.csv /path/to/Healthy_GT.xlsx
```

### Expected Outcomes
- Standard proptosis classification and millimeter distance regression metrics are printed.
- When `right_selected_slice` and `left_selected_slice` are present in the ground truth Excel file(s), `scripts/evaluate.py` additionally prints:
  - Exact slice match rate for Right Eye, Left Eye, and Combined
  - Slice offset MAE, MSE, and RMSE
  - Selected slices containment rate (whether the expert's slice is inside `Selected Slices`) and any out-of-range cases

## 4. Code Quality Check

```bash
flake8 src/ scripts/
```
