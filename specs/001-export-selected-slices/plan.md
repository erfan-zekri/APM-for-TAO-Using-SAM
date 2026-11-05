# Implementation Plan: Store Selected Slices and Best Eye Slice for Ground Truth Comparison

**Branch**: `001-export-selected-slices` | **Date**: 2026-11-05 | **Spec**: [specs/001-export-selected-slices/spec.md](spec.md)

**Input**: Feature specification from `/specs/001-export-selected-slices/spec.md`

## Summary

Record both the consecutive symmetric CT slices selected for processing ("green sequence") and the specific slice selected as the best left eye and best right eye measurement slice using each slice's DICOM `InstanceNumber`. Persist these slice identifiers into the cohort summary CSV (`{group_type}.csv`) and per-case `metadata.txt`, and extend `scripts/evaluate.py` to compare the stored slice selections against the expert ground truth columns (`left_selected_slice`, `right_selected_slice`).

## Technical Context

**Language/Version**: Python >= 3.8 (3.12 in Docker / local `.venv`)

**Primary Dependencies**: `pydicom==3.0.1`, `pandas==2.3.2`, `numpy==2.2.6`, `scikit-learn==1.7.2`, `openpyxl==3.1.5`, `opencv-python==4.12.0.88`, `matplotlib==3.10.6`, `simpleitk==2.5.2`, `segment-anything` (`vit_h`)

**Storage**: Local filesystem outputs (`{RESULTS_PATH}/{group_type}.csv` and `{RESULTS_PATH}/{group_type}/{case_name}/metadata.txt`)

**Testing**: `pytest` / `unittest` unit tests for domain models (`Eye`, `Slice`, `Case`) and evaluation script (`scripts/evaluate.py`), plus `flake8` linting

**Target Platform**: Linux / Windows local workstations, Docker (`python3.12`), Kaggle notebooks, and Google Colab

**Project Type**: Clinical computer-vision batch pipeline and CLI evaluation tool

**Performance Goals**: Zero measurable overhead on per-slice segmentation runtime; instantaneous slice evaluation in `scripts/evaluate.py`

**Constraints**: Bounded memory across batch cases (`Case.close()`, `Slice.close()`, `Eye.close()` must release all references); zero regression on existing proptosis distance and classification outputs; `.flake8` compliance (`max-line-length = 88`, `extend-ignore = E501,E203`)

**Scale/Scope**: 4 source files modified (`src/models/eye.py`, `src/models/slice.py`, `src/models/case.py`, `src/main.py`), 1 evaluation script updated (`scripts/evaluate.py`), plus unit/integration tests in `tests/`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|-----------|-------------------|--------------------|--------------------|
| **I. Clinical & Anatomical Measurement Fidelity** | PASS | PASS | Uses physical DICOM `InstanceNumber` (`self.dc.InstanceNumber`) and does not alter CT windowing, landmark ratios, Hough circle prompts, SAM masks, or mm/pixel distance math. |
| **II. Modular Domain-Driven Pipeline Architecture** | PASS | PASS | `Slice` passes scalar `slice_number` to `Eye`; `Case` aggregates `selected_slice_numbers` and best eye slice numbers; `src/main.py` writes CSV columns; `scripts/evaluate.py` performs offline ground truth evaluation. No I/O leaks into anatomical methods. |
| **III. Deterministic Memory & Resource Lifecycle Management** | PASS | PASS | Only lightweight `int` slice numbers are stored on `Eye` and `Case` (never a reference to `Slice` or `pydicom.FileDataset`). `Eye.close()` clears `self.slice_number = None` and `Case.close()` clears `self.selected_slice_numbers = None`. |
| **IV. Multi-Environment Reproducibility & Configuration-Driven Execution** | PASS | PASS | Uses `pathlib.Path` / `os.path` consistently, requires no new mandatory environment variables, and preserves compatibility across Kaggle, Colab, Docker, and local runs. |
| **V. Quantitative Evaluation, Visual Auditability & Fault-Tolerant Observability** | PASS | PASS | Enriches `{group_type}.csv` and `metadata.txt` with slice traceability and extends `scripts/evaluate.py` to report slice exact match, MAE/MSE/RMSE offset, and selected-sequence containment against `left_selected_slice` and `right_selected_slice`. |

## Project Structure

### Documentation (this feature)

```text
specs/001-export-selected-slices/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
│   └── output-and-evaluation-contracts.md
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── main.py                      # Batch orchestrator & cohort CSV writer
├── models/
│   ├── case.py                  # Case pipeline, green slice tracking, metadata.txt & best_eyes_info
│   ├── slice.py                 # DICOM Slice processing & Eye instantiation with instance_number
│   ├── eye.py                   # Eye candidate model holding slice_number & close() cleanup
│   ├── circle.py                # Hough circle data model
│   └── rotation_correction.py   # 3D head-tilt registration
├── common/
│   ├── functions.py
│   ├── segmentation.py
│   ├── slider.py
│   └── utils.py
├── logs/
│   └── loggging_format.py
└── utils/
    └── dicom_utils.py

scripts/
├── evaluate.py                  # Offline evaluation against expert ground truth (proptosis + slices)
└── patient_age_gender_extractor.py

tests/
└── test_slice_tracking_and_eval.py  # Unit & integration tests for slice tracking, export, and evaluation
```

**Structure Decision**: Single-project modular domain architecture matching the existing `src/`, `scripts/`, and `tests/` layout required by Principle II of the Constitution.

## Complexity Tracking

No constitution violations introduced.
