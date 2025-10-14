import logging
import os
import gc
import tracemalloc
import psutil
from pathlib import Path

import pandas as pd
from models.case import Case
from models.rotation_correction import RotationCorrection
from logs.loggging_format import set_logging_format

import matplotlib

matplotlib.use("Agg")


set_logging_format()
tracemalloc.start()
proc = psutil.Process(os.getpid())


def mem_snapshot(note=""):
    current, peak = tracemalloc.get_traced_memory()
    print(
        f"{note} tracemalloc current={current / 1024 / 1024:.2f}MB peak={peak / 1024 / 1024:.2f}MB rss={proc.memory_info().rss / 1024 / 1024:.2f}MB"
    )
    gc.collect()


DISEASED_THRESHOLD = int(os.getenv("DISEASED_THRESHOLD", "5"))
RESULTS_PATH = os.getenv("RESULTS_PATH", "results")
SAVE_RESULTS = bool(int(os.getenv("SAVE_RESULTS", "0")))
CASE_FILTERS = os.getenv("CASE_FILTERS", "")
CASE_FILTERS = [case.strip() for case in CASE_FILTERS.split(",") if case.strip()]
START_CASE = os.getenv("START_CASE", "")
END_CASE = os.getenv("END_CASE", "")
APPLY_ROTATION_CORRECTION = bool(int(os.getenv("APPLY_CORRECTION", "0")))

rotation_correction = RotationCorrection() if APPLY_ROTATION_CORRECTION else None


def main(root_path):
    group_types = [
        d for d in os.listdir(root_path) if os.path.isdir(os.path.join(root_path, d))
    ]
    start = not bool(START_CASE)
    mem_snapshot("start")
    for group_type in group_types:
        df = pd.DataFrame(
            columns=[
                "Case",
                "Left Eye mm Distance",
                "Right Eye mm Distance",
                "Left Eye Pixel Distance",
                "Right Eye Pixel Distance",
                "Left Eye Result Path",
                "Right Eye Result Path",
                "Left Eye Ophthalmopathy",
                "Right Eye Ophthalmopathy",
            ]
        )
        group_path = os.path.join(root_path, group_type)
        for idx, case_name in enumerate(sorted(os.listdir(group_path))):
            if CASE_FILTERS and case_name not in CASE_FILTERS:
                continue
            if case_name == START_CASE:
                start = True
            if case_name == END_CASE:
                start = False
            if not start:
                continue
            case_path = os.path.join(group_path, case_name)
            case = Case(case_path, rotation_correction)
            mem_snapshot("after case construction")
            try:
                left_eyes_sorted, right_eyes_sorted = case.process(show=False)

                if not SAVE_RESULTS:
                    continue

                mem_snapshot("after processing slices")

                # Save results
                metadata_file = (
                    Path(RESULTS_PATH) / group_type / case_name / "metadata.txt"
                )
                metadata_file.parent.mkdir(parents=True, exist_ok=True)

                # Left Eye
                metadata_file.write_text("LEFT EYE\n")

                left_eye_result_path = ""
                best_left_eye_mm_distance = ""
                best_left_eye_pixel_distance = ""
                left_eye_ophthalmopathy = ""
                for idx, e in enumerate(left_eyes_sorted):
                    eye_result_path = os.path.join(
                        RESULTS_PATH,
                        group_type,
                        case_name,
                        f"Left_{idx}.png",
                    )
                    e.save_image(eye_result_path)
                    metadata_file.write_text(
                        metadata_file.read_text() + f"{idx}: {e.circle_score}\n"
                    )

                    if idx == 0:  # Best left eye
                        best_left_eye_mm_distance = e.mm_distance
                        best_left_eye_pixel_distance = e.pixel_distance
                        left_eye_ophthalmopathy = (
                            "True" if e.mm_distance < DISEASED_THRESHOLD else "False"
                        )
                        left_eye_result_path = eye_result_path

                    e.close()
                    del e

                # Right Eye
                metadata_file.write_text(metadata_file.read_text() + "\nRIGHT EYE\n")

                right_eye_result_path = ""
                best_right_eye_mm_distance = ""
                best_right_eye_pixel_distance = ""
                right_eye_ophthalmopathy = ""
                for idx, e in enumerate(right_eyes_sorted):
                    eye_result_path = os.path.join(
                        RESULTS_PATH,
                        group_type,
                        case_name,
                        f"Right_{idx}.png",
                    )
                    e.save_image(eye_result_path)
                    metadata_file.write_text(
                        metadata_file.read_text() + f"{idx}: {e.circle_score}\n"
                    )

                    if idx == 0:  # Best right eye
                        best_right_eye_mm_distance = e.mm_distance
                        best_right_eye_pixel_distance = e.pixel_distance
                        right_eye_ophthalmopathy = (
                            "True" if e.mm_distance < DISEASED_THRESHOLD else "False"
                        )
                        right_eye_result_path = eye_result_path

                    e.close()
                    del e

                mem_snapshot("after cleanup")

                df.loc[idx] = [
                    case_name,
                    best_left_eye_mm_distance,
                    best_right_eye_mm_distance,
                    best_left_eye_pixel_distance,
                    best_right_eye_pixel_distance,
                    left_eye_result_path,
                    right_eye_result_path,
                    left_eye_ophthalmopathy,
                    right_eye_ophthalmopathy,
                ]

            except Exception as e:
                logging.error(
                    f"Error processing case {case_name} in group {group_type}: {e}"
                )
            finally:
                case.close()
                case = None
                gc.collect()

            if SAVE_RESULTS and not df.empty:
                os.makedirs(RESULTS_PATH, exist_ok=True)
                df.to_csv(f"{RESULTS_PATH}/{group_type}.csv", index=False)

    for handler in logging.getLogger().handlers:
        handler.flush()


if __name__ == "__main__":
    main(root_path=os.getenv("ROOT_PATH"))
