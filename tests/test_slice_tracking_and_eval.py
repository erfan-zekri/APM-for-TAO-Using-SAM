import tempfile
from pathlib import Path
from unittest.mock import MagicMock
import sys
import unittest
import numpy as np
import pandas as pd

# Mock optional visual/DICOM libraries so unit tests can run anywhere
sys.modules.setdefault("matplotlib", MagicMock())
sys.modules.setdefault("matplotlib.pyplot", MagicMock())
sys.modules.setdefault("cv2", MagicMock())
sys.modules.setdefault("pydicom", MagicMock())
sys.modules.setdefault("SimpleITK", MagicMock())
sys.modules.setdefault("segment_anything", MagicMock())
sys.modules.setdefault("tqdm", MagicMock())


# Provide a real dummy class for torch.Tensor if torch is mocked, so scipy won't crash
class DummyTensor:
    pass


mock_torch = MagicMock()
mock_torch.Tensor = DummyTensor
sys.modules.setdefault("torch", mock_torch)

# Mock common.segmentation to prevent loading SAM model during tests
mock_seg = MagicMock()
sys.modules["common.segmentation"] = mock_seg

from models.circle import Circle  # noqa: E402
from models.eye import Eye, EyeSide  # noqa: E402
from models.case import Case  # noqa: E402
from scripts.evaluate import (  # noqa: E402
    load_predictions,
    normalize_to_bool,
    parse_selected_slices_string,
    evaluate_selected_slice_range,
    evaluate_best_eye_slice,
)


class TestSliceTrackingAndEval(unittest.TestCase):
    def test_eye_slice_number_and_close(self):
        circle = Circle(100, 100, 25)
        # Dummy 2D mask array
        mask = np.zeros((200, 200), dtype=bool)
        mask[90:110, 90:110] = True
        masks = [mask]
        confidences = [0.95]

        # Return a dummy binary mask for cv2.threshold mock
        import cv2
        cv2.threshold.return_value = (127, (mask.astype(np.uint8) * 255))
        cv2.findContours.return_value = ([], None)

        eye = Eye(
            circle=circle,
            masks=masks,
            confidences=confidences,
            eye_side=EyeSide.LEFT,
            slice_number=115,
        )

        self.assertEqual(eye.slice_number, 115)
        self.assertEqual(eye.eye_side, EyeSide.LEFT)
        self.assertEqual(eye.title, "Left")

        eye.close()
        self.assertIsNone(eye.slice_number)
        self.assertIsNone(eye.circle)
        self.assertIsNone(eye.mask)

    def test_case_retrieve_best_eyes_info_and_selected_slices(self):
        # Create mock Eye instances
        eye_l = MagicMock(spec=Eye)
        eye_l.slice_number = 115
        eye_l.pixel_distance = 15.0
        eye_l.mm_distance = 6.5
        eye_l.is_proptosis_positive = False

        eye_r = MagicMock(spec=Eye)
        eye_r.slice_number = 113
        eye_r.pixel_distance = 12.0
        eye_r.mm_distance = 4.2
        eye_r.is_proptosis_positive = True

        case = Case.__new__(Case)
        case.selected_slice_numbers = [112, 113, 114, 115]

        info = case.retrieve_best_eyes_info([eye_l], [eye_r])
        self.assertEqual(info["best_left_eye_slice_number"], 115)
        self.assertEqual(info["best_right_eye_slice_number"], 113)
        self.assertEqual(info["selected_slices"], "112, 113, 114, 115")
        self.assertEqual(info["best_left_eye_is_proptosis_positive"], "False")
        self.assertEqual(info["best_right_eye_is_proptosis_positive"], "True")

        # Test with empty eyes
        empty_info = case.retrieve_best_eyes_info([], [])
        self.assertEqual(empty_info["best_left_eye_slice_number"], "")
        self.assertEqual(empty_info["best_right_eye_slice_number"], "")
        self.assertEqual(empty_info["selected_slices"], "112, 113, 114, 115")

    def test_case_save_results_metadata_content(self):
        eye_l = MagicMock(spec=Eye)
        eye_l.slice_number = 115
        eye_l.circle_score = 0.8876
        eye_l.save_image = MagicMock()
        eye_l.close = MagicMock()

        eye_r = MagicMock(spec=Eye)
        eye_r.slice_number = 113
        eye_r.circle_score = 0.8379
        eye_r.save_image = MagicMock()
        eye_r.close = MagicMock()

        case = Case.__new__(Case)
        case.group_name = "Proptosis Negative"
        case.name = "TEST_PATIENT"
        case.selected_slice_numbers = [112, 113, 114, 115]

        with tempfile.TemporaryDirectory() as tmp_dir:
            l_path, r_path = case.save_results(
                [eye_l],
                [eye_r],
                best_left_eye_idx=0,
                best_right_eye_idx=0,
                results_path=tmp_dir,
            )

            metadata_path = Path(tmp_dir) / case.group_name / "TEST_PATIENT" / "metadata.txt"
            self.assertTrue(metadata_path.exists())
            content = metadata_path.read_text()

            self.assertIn("SELECTED SLICES: 112, 113, 114, 115", content)
            self.assertIn("LEFT EYE", content)
            self.assertIn("Best Slice: 115", content)
            self.assertIn("0 (Slice 115): 0.8876", content)
            self.assertIn("RIGHT EYE", content)
            self.assertIn("Best Slice: 113", content)
            self.assertIn("0 (Slice 113): 0.8379", content)

    def test_prediction_loader_accepts_new_and_legacy_columns(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "predictions.csv"
            for header in ("Eye Ophthalmopathy", "Eye Proptosis Positive"):
                with self.subTest(header=header):
                    pd.DataFrame(
                        {f"Left {header}": ["Proptosis Positive"], f"Right {header}": ["False"]}
                    ).to_csv(path, index=False)
                    predictions = load_predictions(path)
                    left = predictions["Left Eye Proptosis Positive"]
                    right = predictions["Right Eye Proptosis Positive"]
                    assert isinstance(left, pd.Series) and isinstance(right, pd.Series)
                    self.assertTrue(normalize_to_bool(left).iloc[0])
                    self.assertFalse(normalize_to_bool(right).iloc[0])

    def test_parse_selected_slices_string(self):
        self.assertEqual(parse_selected_slices_string("110, 111, 112"), {110, 111, 112})
        self.assertEqual(parse_selected_slices_string("110-113"), {110, 111, 112, 113})
        self.assertEqual(parse_selected_slices_string("110 - 112, 115"), {110, 111, 112, 115})
        self.assertEqual(parse_selected_slices_string(""), set())
        self.assertEqual(parse_selected_slices_string(None), set())

    def test_evaluate_selected_slice_range(self):
        gt = [112, 115, 120]
        selected = ["110, 111, 112", "114-116", "110-115"]
        cases = ["C1", "C2", "C3"]

        res = evaluate_selected_slice_range(gt, selected, cases)
        self.assertIsNotNone(res)
        self.assertEqual(res["total_valid"], 3)
        self.assertEqual(res["tp"], 2)
        self.assertEqual(res["fn"], 1)
        self.assertEqual(res["uncovered_cases"], ["C3"])
        self.assertAlmostEqual(res["recall"], 2 / 3, places=4)

    def test_evaluate_best_eye_slice(self):
        gt = [112, 115, 120]
        pred = [112, 114, 120]
        cases = ["C1", "C2", "C3"]

        res = evaluate_best_eye_slice(gt, pred, cases)
        self.assertIsNotNone(res)
        self.assertAlmostEqual(res["exact_accuracy"], 2 / 3, places=4)
        self.assertAlmostEqual(res["mae"], 1 / 3, places=4)


if __name__ == "__main__":
    unittest.main()
