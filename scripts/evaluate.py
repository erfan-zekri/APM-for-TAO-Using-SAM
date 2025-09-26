import argparse
from pathlib import Path
import sys

import pandas as pd
from sklearn.metrics import (
    accuracy_score,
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


def evaluate_eye(y_true, y_pred):
    """Evaluate one eye and print detailed metrics."""
    mask = (y_true is not None) & (y_pred is not None)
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
    evaluate_eye(gt_right_eye, pred_right_eye)

    # Left eye
    print("\nLeft Eye Evaluation:")
    evaluate_eye(gt_left_eye, pred_left_eye)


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

    diseased_pred_right_eye = normalize_to_bool(
        diseased_pred_df.loc[:, "Right Eye Ophthalmopathy"]
    )
    diseased_gt_right_eye = normalize_to_bool(diseased_gt_df.loc[:, "R proptosis"])
    healthy_pred_right_eye = normalize_to_bool(
        healthy_pred_df.loc[:, "Right Eye Ophthalmopathy"]
    )
    healthy_gt_right_eye = normalize_to_bool(healthy_gt_df.loc[:, "R proptosis"])

    diseased_pred_left_eye = normalize_to_bool(
        diseased_pred_df.loc[:, "Left Eye Ophthalmopathy"]
    )
    diseased_gt_left_eye = normalize_to_bool(diseased_gt_df.loc[:, "L proptosis"])
    healthy_pred_left_eye = normalize_to_bool(
        healthy_pred_df.loc[:, "Left Eye Ophthalmopathy"]
    )
    healthy_gt_left_eye = normalize_to_bool(healthy_gt_df.loc[:, "L proptosis"])

    # Combine Healthy and Diseased
    pred_left_eye = pd.concat(
        [diseased_pred_left_eye, healthy_pred_left_eye], ignore_index=True
    )
    gt_left_eye = pd.concat(
        [diseased_gt_left_eye, healthy_gt_left_eye], ignore_index=True
    )

    pred_right_eye = pd.concat(
        [diseased_pred_right_eye, healthy_pred_right_eye], ignore_index=True
    )
    gt_right_eye = pd.concat(
        [diseased_gt_right_eye, healthy_gt_right_eye], ignore_index=True
    )

    # Right eye
    print("Right Eye Evaluation (Diseased and Healthy):")
    evaluate_eye(gt_right_eye, pred_left_eye)

    # Left eye
    print("Left Eye Evaluation (Diseased & Healthy)")
    evaluate_eye(gt_left_eye, pred_left_eye)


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
