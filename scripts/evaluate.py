import argparse
from pathlib import Path
import sys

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


def normalize_to_bool(df: pd.Series) -> pd.Series:
    """Convert 'positive/negative' strings to boolean True/False."""

    def convert_value(val):
        val = str(val).strip().lower()
        if val in ["positive", "true", "1", "yes"]:
            return True
        elif val in ["negative", "false", "0", "no"]:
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
    mask = [(not np.isnan(a)) and (not np.isnan(b)) for a, b in zip(y_true, y_pred)]
    y_true_clean = y_true[mask]
    y_pred_clean = y_pred[mask]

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


def evaluate(predicted_path: Path, ground_truth_path: Path):
    # Load files
    try:
        pred_df = pd.read_csv(predicted_path)
        gt_df = pd.read_excel(ground_truth_path)
    except Exception as e:
        print(f"❌ Error reading files: {e}")
        sys.exit(1)

    pred_right_eye = normalize_to_bool(pred_df.loc[:, "Right Eye Ophthalmopathy"])
    gt_right_eye = normalize_to_bool(gt_df.loc[:, "R proptosis"])

    pred_left_eye = normalize_to_bool(pred_df.loc[:, "Left Eye Ophthalmopathy"])
    gt_left_eye = normalize_to_bool(gt_df.loc[:, "L proptosis"])

    # Right eye
    print("Right Eye Evaluation:")
    evaluate_eye_classification(gt_right_eye, pred_right_eye)

    # Left eye
    print("\nLeft Eye Evaluation:")
    evaluate_eye_classification(gt_left_eye, pred_left_eye)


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
    diseased_predicted_path: Path,
    diseased_ground_truth_path: Path,
    healthy_predicted_path: Path,
    healthy_ground_truth_path: Path,
):
    # Load files
    try:
        diseased_pred_df = pd.read_csv(diseased_predicted_path)
        diseased_gt_df = pd.read_excel(diseased_ground_truth_path)
        healthy_pred_df = pd.read_csv(healthy_predicted_path)
        healthy_gt_df = pd.read_excel(healthy_ground_truth_path)
    except Exception as e:
        print(f"❌ Error reading files: {e}")
        sys.exit(1)

    all_pred_df = pd.concat([diseased_pred_df, healthy_pred_df], ignore_index=True)
    all_gt_df = pd.concat([diseased_gt_df, healthy_gt_df], ignore_index=True)

    all_pred_right_eye = normalize_to_bool(
        all_pred_df.loc[:, "Right Eye Ophthalmopathy"]
    )
    all_gt_right_eye = normalize_to_bool(all_gt_df.loc[:, "R proptosis"])
    all_pred_left_eye = normalize_to_bool(all_pred_df.loc[:, "Left Eye Ophthalmopathy"])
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
    print("Evaluation (Diseased and Healthy):")
    no_values, (fn_idx, fp_idx) = evaluate_eye_classification(
        all_gt_right_eye, all_pred_right_eye
    )
    mae, mse, rmse = evaluate_eye_regression(
        all_gt_right_distance, all_pred_right_distance
    )
    print_reports(no_values, fn_idx, fp_idx, all_pred_df, mae, mse, rmse)

    # Left eye
    print("Left Eye:")
    print("Evaluation (Diseased & Healthy):")
    no_values, (fn_idx, fp_idx) = evaluate_eye_classification(
        all_gt_left_eye, all_pred_left_eye
    )
    mae, mse, rmse = evaluate_eye_regression(
        all_gt_left_distance, all_pred_left_distance
    )
    print_reports(no_values, fn_idx, fp_idx, all_pred_df, mae, mse, rmse)

    # As Healthy or Diseased
    print("As Healthy or Diseased:")
    print("Evaluation:")
    no_values, (fn_idx, fp_idx) = evaluate_eye_classification(all_gt_eye, all_pred_eye)
    mae, mse, rmse = evaluate_eye_regression(all_gt_distance, all_pred_distance)
    print_reports(no_values, fn_idx, fp_idx, all_pred_df, mae, mse, rmse)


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
