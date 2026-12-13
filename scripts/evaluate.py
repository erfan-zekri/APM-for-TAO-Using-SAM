import argparse
from pathlib import Path
import sys
import re

import pandas as pd
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
)


def parse_selected_slices_string(raw_val) -> set[int]:
    """Parse comma-separated and/or hyphen-range slice numbers into a set of integers."""
    if raw_val is None or pd.isna(raw_val):
        return set()
    val_str = str(raw_val).strip()
    if not val_str:
        return set()

    result = set()
    # Split by commas or semicolons
    parts = re.split(r"[,;]+", val_str)
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # Check range pattern: e.g. 110-115
        range_match = re.match(r"^(\d+)\s*-\s*(\d+)$", part)
        if range_match:
            start_num, end_num = int(range_match.group(1)), int(range_match.group(2))
            step = 1 if start_num <= end_num else -1
            result.update(range(start_num, end_num + step, step))
        else:
            try:
                result.add(int(float(part)))
            except ValueError:
                continue
    return result


def evaluate_selected_slice_range(
    gt_slices: pd.Series, selected_slices_series: pd.Series, cases: pd.Series
):
    """
    Evaluate Selected Slice Range Coverage of expert ground truth slices.

    Metrics computed:
    - Coverage / Recall: TP / (TP + FN), where TP = cases where gt_slice in selected_slices,
      FN = valid gt cases where gt_slice NOT in selected_slices.
    - Case-level Precision: TP / (TP + FP), where FP = cases with non-empty selected_slices
      that failed to cover gt_slice.
    - Mean Range Precision: average of (1 / len(selected_slices)) for covered cases, 0 otherwise.
    - F1 Score: 2 * (Precision * Recall) / (Precision + Recall)
    - Uncovered cases list.
    """
    valid_mask = []
    covered_mask = []
    uncovered_cases = []
    range_precisions = []

    for gt_val, sel_val, case_name in zip(gt_slices, selected_slices_series, cases):
        if pd.isna(gt_val) or str(gt_val).strip() == "" or str(gt_val).strip().lower() == "nan":
            valid_mask.append(False)
            continue

        try:
            gt_slice = int(float(gt_val))
        except (ValueError, TypeError):
            valid_mask.append(False)
            continue

        valid_mask.append(True)
        sel_set = parse_selected_slices_string(sel_val)
        is_covered = gt_slice in sel_set
        covered_mask.append(is_covered)

        if is_covered:
            range_precisions.append(1.0 / len(sel_set) if len(sel_set) > 0 else 0.0)
        else:
            uncovered_cases.append(case_name)
            range_precisions.append(0.0)

    total_valid = sum(valid_mask)
    if total_valid == 0:
        return None

    tp = sum(covered_mask)
    fn = total_valid - tp
    # FP is any case where selected slices were predicted but did not cover GT
    fp = fn

    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    f1 = (
        2 * (precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    mean_range_precision = float(np.mean(range_precisions)) if range_precisions else 0.0

    print("  Selected Slice Range Coverage:")
    print(f"    Coverage (Recall)   : {recall:.4f} ({tp}/{total_valid})")
    print(f"    Case-level Precision: {precision:.4f}")
    print(f"    Mean Range Precision: {mean_range_precision:.4f}")
    print(f"    F1 Score            : {f1:.4f}")
    if uncovered_cases:
        print(f"    Uncovered Cases ({len(uncovered_cases)}): {uncovered_cases}")

    return {
        "total_valid": total_valid,
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "recall": recall,
        "precision": precision,
        "f1": f1,
        "mean_range_precision": mean_range_precision,
        "uncovered_cases": uncovered_cases,
    }


def evaluate_best_eye_slice(
    gt_slices: pd.Series, pred_slices: pd.Series, cases: pd.Series
):
    """
    Evaluate Best Eye Slice exact match accuracy and numeric offset regression (MAE, MSE, RMSE).
    """
    clean_gt = []
    clean_pred = []
    clean_cases = []
    missing_cases = []

    for gt_val, pred_val, case_name in zip(gt_slices, pred_slices, cases):
        is_gt_valid = not (
            pd.isna(gt_val)
            or str(gt_val).strip() == ""
            or str(gt_val).strip().lower() == "nan"
        )
        is_pred_valid = not (
            pd.isna(pred_val)
            or str(pred_val).strip() == ""
            or str(pred_val).strip().lower() == "nan"
        )

        if not is_gt_valid or not is_pred_valid:
            if is_gt_valid or is_pred_valid:
                missing_cases.append(case_name)
            continue

        try:
            gt_num = float(gt_val)
            pred_num = float(pred_val)
            clean_gt.append(gt_num)
            clean_pred.append(pred_num)
            clean_cases.append(case_name)
        except (ValueError, TypeError):
            missing_cases.append(case_name)
            continue

    if not clean_gt:
        return None

    clean_gt_arr = np.array(clean_gt)
    clean_pred_arr = np.array(clean_pred)

    exact_matches = clean_gt_arr == clean_pred_arr
    exact_accuracy = float(np.mean(exact_matches))

    mae = mean_absolute_error(clean_gt_arr, clean_pred_arr)
    mse = mean_squared_error(clean_gt_arr, clean_pred_arr)
    rmse = float(np.sqrt(mse))

    print("  Best Eye Slice Accuracy & Offset:")
    print(f"    Exact Match Accuracy: {exact_accuracy:.4f} ({sum(exact_matches)}/{len(clean_gt)})")
    print(f"    Slice Offset MAE    : {mae:.4f}")
    print(f"    Slice Offset MSE    : {mse:.4f}")
    print(f"    Slice Offset RMSE   : {rmse:.4f}")
    if missing_cases:
        print(f"    Missing Slice Cases : {missing_cases}")

    return {
        "exact_accuracy": exact_accuracy,
        "mae": mae,
        "mse": mse,
        "rmse": rmse,
        "clean_gt": clean_gt_arr,
        "clean_pred": clean_pred_arr,
        "missing_cases": missing_cases,
    }


def normalize_to_bool(df: pd.Series) -> pd.Series:
    """Convert proptosis labels and boolean-like values to True/False."""

    def convert_value(val):
        val = str(val).strip().lower()
        if val in ["proptosis positive", "positive", "true", "1", "yes"]:
            return True
        elif val in ["proptosis negative", "negative", "false", "0", "no"]:
            return False
        elif val == "" or val == "nan":
            return None
        else:
            raise ValueError(f"Invalid value in file: {val}")

    return df.map(convert_value)


def error_indexes(y_true, y_pred, mask):
    fp_idx = []
    fn_idx = []
    for i, (t, p) in enumerate(zip(y_true, y_pred)):
        if not mask[i]:
            continue
        if t and not p:  # False Negative
            fn_idx.append(i)
        elif not t and p:  # False Positive
            fp_idx.append(i)
    return fn_idx, fp_idx


def evaluate_eye_regression(y_true, y_pred):
    # Ensure numeric conversion
    y_true_num = pd.to_numeric(y_true, errors="coerce")
    y_pred_num = pd.to_numeric(y_pred, errors="coerce")

    mask = (~y_true_num.isna()) & (~y_pred_num.isna())
    y_true_clean = y_true_num[mask]
    y_pred_clean = y_pred_num[mask]

    # MAE
    mae = mean_absolute_error(y_true_clean, y_pred_clean)

    # MSE
    mse = mean_squared_error(y_true_clean, y_pred_clean)

    # RMSE
    rmse = np.sqrt(mse)

    return mae, mse, rmse


def evaluate_eye_classification(y_true, y_pred):
    """Evaluate one eye and print detailed metrics."""
    mask = [(a is not None) and (b is not None) for a, b in zip(y_true, y_pred)]
    y_true_clean = y_true[mask].astype(bool)
    y_pred_clean = y_pred[mask].astype(bool)

    acc = accuracy_score(y_true_clean, y_pred_clean)
    prec = precision_score(y_true_clean, y_pred_clean, zero_division=0)
    rec = recall_score(y_true_clean, y_pred_clean, zero_division=0)
    f1 = f1_score(y_true_clean, y_pred_clean, zero_division=0)

    tn, fp, fn, tp = confusion_matrix(y_true_clean, y_pred_clean).ravel()

    print(f"  Accuracy : {acc:.4f}")
    print(f"  Precision: {prec:.4f}")
    print(f"  Recall   : {rec:.4f}")
    print(f"  F1 Score : {f1:.4f}")
    print("  Confusion Matrix:")
    print(f"    TP={tp}, TN={tn}, FP={fp}, FN={fn}")

    return mask, error_indexes(y_true, y_pred, mask)


def load_ground_truth(file_path: Path) -> pd.DataFrame:
    """Load ground truth file (supporting both CSV and Excel) and normalize column names."""
    path_str = str(file_path).lower()
    if path_str.endswith(".csv"):
        df = pd.read_csv(file_path)
    elif path_str.endswith((".xlsx", ".xls")):
        df = pd.read_excel(file_path)
    else:
        # Fallback: try excel first, then csv
        try:
            df = pd.read_excel(file_path)
        except Exception:
            df = pd.read_csv(file_path)

    # Normalize column names: replace underscores with spaces for known keys
    rename_map = {
        "L_proptosis": "L proptosis",
        "R_proptosis": "R proptosis",
        "L_mm_distance": "L mm distance",
        "R_mm_distance": "R mm distance",
        "Patient_name": "Patient name",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    return df


def load_predictions(file_path: Path) -> pd.DataFrame:
    """Load current prediction CSVs and normalize legacy proptosis column names."""
    df = pd.read_csv(file_path)
    return df.rename(
        columns={
            f"{side} Eye Ophthalmopathy": f"{side} Eye Proptosis Positive"
            for side in ("Left", "Right")
            if f"{side} Eye Proptosis Positive" not in df.columns
        }
    )


def evaluate(predicted_path: Path, ground_truth_path: Path):
    # Load files
    try:
        pred_df = load_predictions(predicted_path)
        gt_df = load_ground_truth(ground_truth_path)
    except Exception as e:
        print(f"❌ Error reading files: {e}")
        sys.exit(1)

    # Align predictions and ground truth if case identifiers match
    pred_case_col = "Case" if "Case" in pred_df.columns else pred_df.columns[0]
    gt_case_col = (
        "Patient name"
        if "Patient name" in gt_df.columns
        else ("Patient_name" if "Patient_name" in gt_df.columns else gt_df.columns[0])
    )

    def norm_key(s):
        return s.astype(str).str.replace(r"[^a-zA-Z0-9]", "", regex=True).str.lower()

    pred_copy = pred_df.copy()
    gt_copy = gt_df.copy()
    pred_copy["_norm_key"] = norm_key(pred_copy[pred_case_col])
    gt_copy["_norm_key"] = norm_key(gt_copy[gt_case_col])

    merged = pd.merge(pred_copy, gt_copy, on="_norm_key", suffixes=("_pred", "_gt"))
    if len(merged) > 0:
        pred_df = merged[[c for c in pred_copy.columns if c != "_norm_key"]].reset_index(drop=True)
        gt_df = merged[[c for c in gt_copy.columns if c != "_norm_key"]].reset_index(drop=True)

    pred_right_eye = normalize_to_bool(pred_df.loc[:, "Right Eye Proptosis Positive"])
    gt_right_eye = normalize_to_bool(gt_df.loc[:, "R proptosis"])

    pred_left_eye = normalize_to_bool(pred_df.loc[:, "Left Eye Proptosis Positive"])
    gt_left_eye = normalize_to_bool(gt_df.loc[:, "L proptosis"])

    # Right eye
    print("Right Eye Evaluation:")
    evaluate_eye_classification(gt_right_eye, pred_right_eye)

    # Left eye
    print("\nLeft Eye Evaluation:")
    evaluate_eye_classification(gt_left_eye, pred_left_eye)

    # Slice evaluation if slice columns are present
    cases_series = pred_df["Case"] if "Case" in pred_df.columns else pd.Series(range(len(pred_df)))
    has_rt_gt_slice = "right_selected_slice" in gt_df.columns
    has_lt_gt_slice = "left_selected_slice" in gt_df.columns
    has_rt_pred_slice = "Right Eye Slice Number" in pred_df.columns
    has_lt_pred_slice = "Left Eye Slice Number" in pred_df.columns
    has_sel_slices = "Selected Slices" in pred_df.columns

    if (has_rt_gt_slice and (has_rt_pred_slice or has_sel_slices)) or (
        has_lt_gt_slice and (has_lt_pred_slice or has_sel_slices)
    ):
        print("\n===============================")
        print("Slice Selection Evaluation:")
        print("===============================")

        if has_rt_gt_slice:
            print("Right Eye Slices:")
            if has_rt_pred_slice:
                evaluate_best_eye_slice(
                    gt_df["right_selected_slice"],
                    pred_df["Right Eye Slice Number"],
                    cases_series,
                )
            if has_sel_slices:
                evaluate_selected_slice_range(
                    gt_df["right_selected_slice"],
                    pred_df["Selected Slices"],
                    cases_series,
                )

        if has_lt_gt_slice:
            print("\nLeft Eye Slices:")
            if has_lt_pred_slice:
                evaluate_best_eye_slice(
                    gt_df["left_selected_slice"],
                    pred_df["Left Eye Slice Number"],
                    cases_series,
                )
            if has_sel_slices:
                evaluate_selected_slice_range(
                    gt_df["left_selected_slice"],
                    pred_df["Selected Slices"],
                    cases_series,
                )


def print_reports(no_values, fn_idx, fp_idx, df, mae, mse, rmse):
    print("No values:")
    print([df.iloc[i]["Case"] for i, v in enumerate(no_values) if not v])
    print("False Negatives:")
    print([df.iloc[i]["Case"] for i in fn_idx])
    print("False Positives:")
    print([df.iloc[i]["Case"] for i in fp_idx])
    print("Regression Metrics:")
    print(f"  MAE : {mae:.4f}")
    print(f"  MSE : {mse:.4f}")
    print(f"  RMSE: {rmse:.4f}")
    print("\n")


def evaluate_all(
    positive_predicted_path: Path,
    positive_ground_truth_path: Path,
    negative_predicted_path: Path,
    negative_ground_truth_path: Path,
):
    # Load files
    try:
        positive_pred_df = load_predictions(positive_predicted_path)
        positive_gt_df = load_ground_truth(positive_ground_truth_path)
        negative_pred_df = load_predictions(negative_predicted_path)
        negative_gt_df = load_ground_truth(negative_ground_truth_path)
    except Exception as e:
        print(f"❌ Error reading files: {e}")
        sys.exit(1)

    def align_pred_and_gt(pred_df: pd.DataFrame, gt_df: pd.DataFrame):
        """Align predicted and ground truth DataFrames on patient/case name."""
        pred_case_col = "Case" if "Case" in pred_df.columns else pred_df.columns[0]
        gt_case_col = (
            "Patient name"
            if "Patient name" in gt_df.columns
            else ("Patient_name" if "Patient_name" in gt_df.columns else gt_df.columns[0])
        )

        def norm_key(s):
            return s.astype(str).str.replace(r"[^a-zA-Z0-9]", "", regex=True).str.lower()

        pred_copy = pred_df.copy()
        gt_copy = gt_df.copy()
        pred_copy["_norm_key"] = norm_key(pred_copy[pred_case_col])
        gt_copy["_norm_key"] = norm_key(gt_copy[gt_case_col])

        # Merge on normalized key if matches exist
        merged = pd.merge(pred_copy, gt_copy, on="_norm_key", suffixes=("_pred", "_gt"))
        if len(merged) > 0:
            aligned_pred = merged[[c for c in pred_copy.columns if c != "_norm_key"]]
            aligned_gt = merged[[c for c in gt_copy.columns if c != "_norm_key"]]
            return aligned_pred.reset_index(drop=True), aligned_gt.reset_index(drop=True)
        return pred_df.reset_index(drop=True), gt_df.reset_index(drop=True)

    positive_pred_df, positive_gt_df = align_pred_and_gt(positive_pred_df, positive_gt_df)
    negative_pred_df, negative_gt_df = align_pred_and_gt(negative_pred_df, negative_gt_df)

    all_pred_df = pd.concat([positive_pred_df, negative_pred_df], ignore_index=True)
    all_gt_df = pd.concat([positive_gt_df, negative_gt_df], ignore_index=True)

    all_pred_right_eye = normalize_to_bool(
        all_pred_df.loc[:, "Right Eye Proptosis Positive"]
    )
    all_gt_right_eye = normalize_to_bool(all_gt_df.loc[:, "R proptosis"])
    all_pred_left_eye = normalize_to_bool(all_pred_df.loc[:, "Left Eye Proptosis Positive"])
    all_gt_left_eye = normalize_to_bool(all_gt_df.loc[:, "L proptosis"])
    all_pred_eye = pd.Series(
        [
            None if (x is None or y is None) else (x or y)
            for x, y in zip(all_pred_left_eye, all_pred_right_eye)
        ]
    )
    all_gt_eye = pd.Series(
        [
            None if (x is None or y is None) else (x or y)
            for x, y in zip(all_gt_left_eye, all_gt_right_eye)
        ]
    )

    # Distance
    all_gt_right_distance = all_gt_df.loc[:, "R mm distance"]
    all_gt_left_distance = all_gt_df.loc[:, "L mm distance"]
    all_gt_distance = pd.concat(
        [all_gt_left_distance, all_gt_right_distance], ignore_index=True
    )
    all_pred_right_distance = all_pred_df.loc[:, "Right Eye mm Distance"]
    all_pred_left_distance = all_pred_df.loc[:, "Left Eye mm Distance"]
    all_pred_distance = pd.concat(
        [all_pred_left_distance, all_pred_right_distance], ignore_index=True
    )

    # Right eye
    print("Right Eye:")
    print("Evaluation (Proptosis Positive and Proptosis Negative):")
    no_values, (fn_idx, fp_idx) = evaluate_eye_classification(
        all_gt_right_eye, all_pred_right_eye
    )
    mae, mse, rmse = evaluate_eye_regression(
        all_gt_right_distance, all_pred_right_distance
    )
    print_reports(no_values, fn_idx, fp_idx, all_pred_df, mae, mse, rmse)

    # Left eye
    print("Left Eye:")
    print("Evaluation (Proptosis Positive and Proptosis Negative):")
    no_values, (fn_idx, fp_idx) = evaluate_eye_classification(
        all_gt_left_eye, all_pred_left_eye
    )
    mae, mse, rmse = evaluate_eye_regression(
        all_gt_left_distance, all_pred_left_distance
    )
    print_reports(no_values, fn_idx, fp_idx, all_pred_df, mae, mse, rmse)

    # Case-level classification
    print("Proptosis Positive or Proptosis Negative by case:")
    print("Evaluation:")
    no_values, (fn_idx, fp_idx) = evaluate_eye_classification(all_gt_eye, all_pred_eye)
    mae, mse, rmse = evaluate_eye_regression(all_gt_distance, all_pred_distance)
    print_reports(no_values, fn_idx, fp_idx, all_pred_df, mae, mse, rmse)

    # Slice evaluation across cohorts
    cases_series = (
        all_pred_df["Case"]
        if "Case" in all_pred_df.columns
        else pd.Series(range(len(all_pred_df)))
    )
    has_rt_gt_slice = "right_selected_slice" in all_gt_df.columns
    has_lt_gt_slice = "left_selected_slice" in all_gt_df.columns
    has_rt_pred_slice = "Right Eye Slice Number" in all_pred_df.columns
    has_lt_pred_slice = "Left Eye Slice Number" in all_pred_df.columns
    has_sel_slices = "Selected Slices" in all_pred_df.columns

    if (has_rt_gt_slice and (has_rt_pred_slice or has_sel_slices)) or (
        has_lt_gt_slice and (has_lt_pred_slice or has_sel_slices)
    ):
        print("\n===============================")
        print("Slice Selection Evaluation (Proptosis Positive and Proptosis Negative):")
        print("===============================")

        if has_rt_gt_slice:
            print("Right Eye Slices:")
            if has_rt_pred_slice:
                evaluate_best_eye_slice(
                    all_gt_df["right_selected_slice"],
                    all_pred_df["Right Eye Slice Number"],
                    cases_series,
                )
            if has_sel_slices:
                evaluate_selected_slice_range(
                    all_gt_df["right_selected_slice"],
                    all_pred_df["Selected Slices"],
                    cases_series,
                )

        if has_lt_gt_slice:
            print("\nLeft Eye Slices:")
            if has_lt_pred_slice:
                evaluate_best_eye_slice(
                    all_gt_df["left_selected_slice"],
                    all_pred_df["Left Eye Slice Number"],
                    cases_series,
                )
            if has_sel_slices:
                evaluate_selected_slice_range(
                    all_gt_df["left_selected_slice"],
                    all_pred_df["Selected Slices"],
                    cases_series,
                )

        # Combined eye slice evaluation
        if has_rt_gt_slice and has_lt_gt_slice:
            print("\nCombined Eyes Slices:")
            combined_gt = pd.concat(
                [all_gt_df["left_selected_slice"], all_gt_df["right_selected_slice"]],
                ignore_index=True,
            )
            combined_cases = pd.concat([cases_series, cases_series], ignore_index=True)

            if has_rt_pred_slice and has_lt_pred_slice:
                combined_pred = pd.concat(
                    [
                        all_pred_df["Left Eye Slice Number"],
                        all_pred_df["Right Eye Slice Number"],
                    ],
                    ignore_index=True,
                )
                evaluate_best_eye_slice(combined_gt, combined_pred, combined_cases)

            if has_sel_slices:
                combined_sel = pd.concat(
                    [all_pred_df["Selected Slices"], all_pred_df["Selected Slices"]],
                    ignore_index=True,
                )
                evaluate_selected_slice_range(combined_gt, combined_sel, combined_cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compare predicted and ground truth files."
    )
    parser.add_argument(
        "predicted_file_path1", type=Path, help="Path to the first predicted file"
    )
    parser.add_argument(
        "ground_truth_file_path1", type=Path, help="Path to the first ground truth file"
    )
    parser.add_argument(
        "predicted_file_path2", type=Path, help="Path to the second predicted file"
    )
    parser.add_argument(
        "ground_truth_file_path2",
        type=Path,
        help="Path to the second ground truth file",
    )

    args = parser.parse_args()

    if len(sys.argv) == 3:
        evaluate(args.predicted_file_path1, args.ground_truth_file_path1)
    elif len(sys.argv) == 5:
        evaluate_all(
            args.predicted_file_path1,
            args.ground_truth_file_path1,
            args.predicted_file_path2,
            args.ground_truth_file_path2,
        )
