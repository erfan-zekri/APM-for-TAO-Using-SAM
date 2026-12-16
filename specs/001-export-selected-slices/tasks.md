---

description: "Task list for Store Selected Slices and Best Eye Slice for Ground Truth Comparison"
---

# Tasks: Store Selected Slices and Best Eye Slice for Ground Truth Comparison

**Input**: Design documents from `/specs/001-export-selected-slices/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/output-and-evaluation-contracts.md, quickstart.md

**Tests**: Automated unit and integration tests in `tests/test_slice_tracking_and_eval.py` are included in the Polish phase to verify domain model slice propagation, resource cleanup, CSV/metadata contracts, and ground truth slice evaluation.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `scripts/`, `tests/` at repository root

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify test and linting environment and prepare the `tests/` directory per implementation plan.

- [X] T001 Create `tests/` directory and `tests/__init__.py` for slice tracking and evaluation verification tests

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core domain model slice identifier propagation (`Slice` -> `Eye` -> `Case`) and memory cleanup lifecycle required by User Stories 1 and 2.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T002 [P] Update `Eye.__init__` to accept optional `slice_number: int | None = None` (`int | None`, default `None`, representing the source slice's DICOM `InstanceNumber`) and clear `self.slice_number = None` in `Eye.close()` in `src/models/eye.py`
- [X] T003 [P] Update `Slice._check_circles` to pass `slice_number=int(self.instance_number)` when instantiating each `Eye` candidate in `src/models/slice.py`
- [X] T004 Initialize `self.selected_slice_numbers: list[int] = []` in `Case.__init__`, populate `self.selected_slice_numbers = [int(s.instance_number) for s in selected_slices]` in `Case.process()`, and clear `self.selected_slice_numbers = None` in `Case.close()` in `src/models/case.py`

**Checkpoint**: Foundation ready — `Eye` carries its source `slice_number` (`int | None`) and `Case` retains `selected_slice_numbers` (`list[int] | None`) with deterministic `.close()` cleanup.

---

## Phase 3: User Story 1 - Record Selected Slices and Best Eye Slice in Case Outputs (Priority: P1) 🎯 MVP

**Goal**: Record the selected processing slice numbers (`Selected Slices`) and best left/right eye slice numbers (`Left Eye Slice Number`, `Right Eye Slice Number`) in the cohort summary CSV (`{RESULTS_PATH}/{group_type}.csv`).

**Independent Test**: Run `Case.process()` and `Case.retrieve_best_eyes_info()` (or `src/main.py` with `SAVE_RESULTS=1`) on a case and verify that the cohort summary DataFrame/CSV contains the 12 contract columns in exact order, including `Left Eye Slice Number`, `Right Eye Slice Number`, and `Selected Slices`, and handles missing left/right eyes gracefully with `""`.

### Implementation for User Story 1

- [X] T005 [US1] Extend `Case.retrieve_best_eyes_info` in `src/models/case.py` to return `"best_left_eye_slice_number"` (`best_left_eye.slice_number` if `best_left_eye` and `best_left_eye.slice_number is not None` else `""`), `"best_right_eye_slice_number"` (`best_right_eye.slice_number` if `best_right_eye` and `best_right_eye.slice_number is not None` else `""`), and `"selected_slices"` (comma-separated string of `self.selected_slice_numbers`, e.g., `"110, 111, 112"`, or `""` if empty)
- [X] T006 [US1] Update cohort summary DataFrame columns and row assignment in `src/main.py` to append `"Left Eye Slice Number"`, `"Right Eye Slice Number"`, and `"Selected Slices"` (in exact contract order 10, 11, 12) populated from `best_eyes_info`

**Checkpoint**: At this point, User Story 1 is fully functional and testable independently — `{RESULTS_PATH}/{group_type}.csv` records both the selected slices for processing and the best left/right eye slice numbers.

---

## Phase 4: User Story 2 - Record Candidate Slice Numbers and Selected Sequence in Case Metadata (Priority: P2)

**Goal**: Record `SELECTED SLICES: <comma-separated slice numbers>`, `Best Slice: <slice_number>`, and per-candidate `<idx> (Slice <slice_number>): <circle_score>` in per-case `{RESULTS_PATH}/{group_type}/{case_name}/metadata.txt`.

**Independent Test**: Invoke `Case.save_results()` on a processed case and verify that `{RESULTS_PATH}/{group_type}/{case_name}/metadata.txt` includes the `SELECTED SLICES:` header, `Best Slice:` lines under `LEFT EYE` and `RIGHT EYE` (`Best Slice: None` when no candidate is found), and `<idx> (Slice <slice_number>): <circle_score>` for each saved top-K eye candidate.

### Implementation for User Story 2

- [X] T007 [US2] Update `Case.save_results` in `src/models/case.py` to write `SELECTED SLICES: <comma-separated self.selected_slice_numbers>` at the top of `metadata.txt`, write `Best Slice: <slice_number | None>` under `LEFT EYE` and `RIGHT EYE`, and format each candidate line as `{idx} (Slice {e.slice_number}): {e.circle_score}` before calling `e.close()`

**Checkpoint**: At this point, User Stories 1 AND 2 work independently and both cohort CSV and per-case `metadata.txt` outputs satisfy `contracts/output-and-evaluation-contracts.md`.

---

## Phase 5: User Story 3 - Compare Automated Slice Selection Against Expert Ground Truth in Evaluation (Priority: P3)

**Goal**: Compare predicted `Left Eye Slice Number`, `Right Eye Slice Number`, and `Selected Slices` against expert ground truth columns `left_selected_slice` and `right_selected_slice` in `scripts/evaluate.py`, reporting:
1. **Selected Slice Range Coverage Metrics**: Whether the ground truth slice number is covered within the predicted `Selected Slices` range, including Coverage / Recall (`TP / (TP + FN)`), Precision (both case-level `TP / (TP + FP)` and slice-range precision `1 / |selected_slices|` when covered), F1 score, and the list of uncovered cases.
2. **Best Eye Slice Comparison Metrics**: Exact slice match accuracy (`pred_slice == gt_slice`), slice offset regression metrics (`MAE`, `MSE`, `RMSE`), and missing-slice case lists, while maintaining backward compatibility when slice columns are absent.

**Independent Test**: Run `python scripts/evaluate.py` with predicted CSV(s) and ground truth Excel file(s) both with and without `left_selected_slice` / `right_selected_slice` columns, verifying that Selected Slice Range Coverage (Recall, Precision, F1, uncovered cases), Best Eye Slice exact match rate, and MAE/MSE/RMSE offset are printed when present and standard evaluation succeeds without error when absent.

### Implementation for User Story 3

- [X] T008 [US3] Implement helper functions in `scripts/evaluate.py` to parse `"Selected Slices"` strings (supporting comma-separated integers like `"110, 111, 112"` and hyphen ranges like `"110-112"`) and compute Selected Slice Range Coverage metrics: whether `gt_slice` is covered in `Selected Slices`, Coverage / Recall (`TP / (TP + FN)`), Precision (case-level `TP / (TP + FP)` and mean range precision `1 / len(selected_slices)` when covered), F1 score, and list of uncovered cases
- [X] T009 [US3] Implement Best Eye Slice comparison helper in `scripts/evaluate.py` to compute exact slice match accuracy (`pred_slice == gt_slice`), numeric slice offset regression (`MAE`, `MSE`, `RMSE`), and missing slice cases
- [X] T010 [US3] Integrate Selected Slice Range Coverage and Best Eye Slice evaluation into `evaluate()` and `evaluate_all()` in `scripts/evaluate.py` for Right Eye (`right_selected_slice` vs `Right Eye Slice Number` & `Selected Slices`), Left Eye (`left_selected_slice` vs `Left Eye Slice Number` & `Selected Slices`), and Combined eyes when the columns exist in ground truth and predicted files

**Checkpoint**: All user stories (US1, US2, US3) are now independently functional.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end verification tests, memory lifecycle checks, and code style compliance across all modified files.

- [X] T011 [P] Create unit and integration tests in `tests/test_slice_tracking_and_eval.py` covering `Eye.slice_number` propagation and `.close()`, `Case.selected_slice_numbers` and `Case.save_results()` metadata format, `Case.retrieve_best_eyes_info()`, and `scripts/evaluate.py` slice comparison (Selected Slice Range Coverage/Recall/Precision/F1 and Best Eye Slice exact match + MAE/MSE/RMSE, with and without `left_selected_slice`/`right_selected_slice`)
- [X] T012 Run `pytest` and `flake8 src/ scripts/ tests/` to verify all tests pass and code adheres to `.flake8` rules

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS User Stories 1 and 2
- **User Story 1 (Phase 3, P1)**: Depends on Foundational (Phase 2)
- **User Story 2 (Phase 4, P2)**: Depends on Foundational (Phase 2); touches `src/models/case.py` (`save_results` method) so run sequentially after T005 or in coordination
- **User Story 3 (Phase 5, P3)**: Modifies `scripts/evaluate.py` only — can run in parallel with Phase 2, Phase 3, and Phase 4
- **Polish (Phase 6)**: Depends on Phases 2–5 completion

### User Story Dependencies

- **User Story 1 (P1)**: Depends on Phase 2 (`Eye.slice_number` and `Case.selected_slice_numbers`)
- **User Story 2 (P2)**: Depends on Phase 2 (`Eye.slice_number` and `Case.selected_slice_numbers`); independent of US1 CSV changes in `src/main.py`
- **User Story 3 (P3)**: Independent of `src/` changes (operates on CSV/Excel files in `scripts/evaluate.py`)

### Parallel Opportunities

- Within Phase 2: `T002` (`src/models/eye.py`) and `T003` (`src/models/slice.py`) and `T004` (`src/models/case.py`) touch three separate files and can be executed in parallel.
- Across Stories: User Story 3 (`T008`, `T009`, `T010` in `scripts/evaluate.py`) touches a completely separate file from User Stories 1 and 2 (`src/models/case.py`, `src/main.py`) and can be developed in parallel.

---

## Parallel Example: Foundational + User Story 3

```bash
# Foundational model updates across separate files in parallel:
Task T002: "Update Eye.__init__ and Eye.close() in src/models/eye.py"
Task T003: "Update Slice._check_circles in src/models/slice.py"
Task T004: "Track selected_slice_numbers in Case.process() and Case.close() in src/models/case.py"

# Evaluation script updates in parallel with src/ changes:
Task T008: "Implement Selected Slice Range Coverage (Recall, Precision, F1) helpers in scripts/evaluate.py"
Task T009: "Implement Best Eye Slice comparison helpers in scripts/evaluate.py"
Task T010: "Integrate slice evaluation into evaluate() and evaluate_all() in scripts/evaluate.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`)
2. Complete Phase 2: Foundational (`T002`–`T004`)
3. Complete Phase 3: User Story 1 (`T005`–`T006`)
4. **STOP and VALIDATE**: Confirm cohort CSV records `Left Eye Slice Number`, `Right Eye Slice Number`, and `Selected Slices`

### Incremental Delivery

1. Setup + Foundational → `Eye` and `Case` track DICOM `InstanceNumber`s cleanly
2. Add User Story 1 → Cohort CSV exports best eye slices and selected processing slices (MVP)
3. Add User Story 2 → Per-case `metadata.txt` exports candidate slice numbers and selected slice sequence
4. Add User Story 3 → `scripts/evaluate.py` evaluates predicted slices against `left_selected_slice` and `right_selected_slice`
5. Polish → Run unit/integration suite (`tests/test_slice_tracking_and_eval.py`) and `flake8`
