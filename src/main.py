import argparse
import gc
import logging
import os
from pathlib import Path
import sys
import tracemalloc

from dotenv import load_dotenv
import matplotlib
import pandas as pd
import psutil

from common.segmentation import configure_segmentation
from config import (
    ConfigValidationError,
    EnvironmentPaths,
    RunConfig,
    create_run_output_dir,
    load_environment_paths,
    load_run_config,
    resolve_config_path,
    write_effective_config,
)
from logs.loggging_format import set_logging_format
from models.case import Case
from models.rotation_correction import RotationCorrection

matplotlib.use("Agg")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

set_logging_format()
tracemalloc.start()
proc = psutil.Process(os.getpid())


def mem_snapshot(note=""):
    current, peak = tracemalloc.get_traced_memory()
    print(
        f"{note} tracemalloc current={current / 1024 / 1024:.2f}MB "
        f"peak={peak / 1024 / 1024:.2f}MB "
        f"rss={proc.memory_info().rss / 1024 / 1024:.2f}MB"
    )
    gc.collect()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Automated Proptosis Measurement in Thyroid Eye Disease "
            "Using the Segment Anything Model"
        )
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help=(
            "Path to a TOML run configuration file "
            "(overrides CONFIG_PATH env var and config.default.toml)."
        ),
    )
    return parser.parse_args(argv)


def main(
    root_path: str | Path,
    config: RunConfig,
    env_paths: EnvironmentPaths,
    config_source_path: Path,
):
    configure_segmentation(
        model_type=config.segmentation.model_type,
        device=config.segmentation.device,
        model_path=env_paths.model_path,
    )

    rotation_correction = (
        RotationCorrection(
            config=config.rotation_correction,
            correction_source_path=env_paths.correction_source_path,
        )
        if config.run.apply_correction
        else None
    )

    run_results_dir: Path | None = None
    if config.run.save_results:
        run_results_dir = create_run_output_dir(env_paths.results_path)
        snapshot_path = write_effective_config(
            config, run_results_dir, source_path=config_source_path
        )
        logging.info(f"Saved effective configuration snapshot to: {snapshot_path}")

    root_str = str(root_path)
    group_types = [
        d for d in os.listdir(root_str) if os.path.isdir(os.path.join(root_str, d))
    ]
    start_case = config.run.start_case
    end_case = config.run.end_case
    case_filters = config.run.case_filters
    start = not bool(start_case)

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
                "Left Eye Proptosis Positive",
                "Right Eye Proptosis Positive",
                "Left Eye Slice Number",
                "Right Eye Slice Number",
                "Selected Slices",
            ]
        )
        group_path = os.path.join(root_str, group_type)
        for idx, case_name in enumerate(sorted(os.listdir(group_path))):
            if case_filters and case_name not in case_filters:
                continue
            if case_name == start_case:
                start = True
            if case_name == end_case:
                start = False
            if not start:
                continue

            case_path = os.path.join(group_path, case_name)
            case = Case(
                case_path,
                group_type,
                case_name,
                rotation_correction=rotation_correction,
                config=config,
            )
            mem_snapshot("after case construction")
            try:
                left_eyes_sorted, right_eyes_sorted = case.process(show=False)

                if not config.run.save_results or run_results_dir is None:
                    continue

                mem_snapshot("after processing slices")

                best_eyes_info = case.retrieve_best_eyes_info(
                    left_eyes_sorted, right_eyes_sorted
                )

                (
                    left_eye_result_path,
                    right_eye_result_path,
                ) = case.save_results(
                    left_eyes_sorted,
                    right_eyes_sorted,
                    best_left_eye_idx=best_eyes_info["best_left_eye_index"],
                    best_right_eye_idx=best_eyes_info["best_right_eye_index"],
                    results_path=str(run_results_dir),
                )

                mem_snapshot("after cleanup")

                df.loc[idx] = [
                    case_name,
                    best_eyes_info["best_left_eye_mm_distance"],
                    best_eyes_info["best_right_eye_mm_distance"],
                    best_eyes_info["best_left_eye_pixel_distance"],
                    best_eyes_info["best_right_eye_pixel_distance"],
                    left_eye_result_path,
                    right_eye_result_path,
                    best_eyes_info["best_left_eye_is_proptosis_positive"],
                    best_eyes_info["best_right_eye_is_proptosis_positive"],
                    best_eyes_info["best_left_eye_slice_number"],
                    best_eyes_info["best_right_eye_slice_number"],
                    best_eyes_info["selected_slices"],
                ]

            except Exception as e:
                logging.error(
                    f"Error processing case {case_name} in group {group_type}: {e}"
                )
            finally:
                case.close()
                case = None
                gc.collect()

            if (
                config.run.save_results
                and run_results_dir is not None
                and not df.empty
            ):
                df.to_csv(run_results_dir / f"{group_type}.csv", index=False)

    for handler in logging.getLogger().handlers:
        handler.flush()


if __name__ == "__main__":
    load_dotenv(_PROJECT_ROOT / ".env")
    args = parse_args()
    config_path = resolve_config_path(
        args.config, os.getenv("CONFIG_PATH"), _PROJECT_ROOT
    )
    try:
        run_config = load_run_config(config_path)
        env_paths = load_environment_paths(
            require_correction_source=run_config.run.apply_correction,
            validate_paths=True,
        )
    except ConfigValidationError as exc:
        logging.error("Configuration error: %s", exc)
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    main(
        root_path=env_paths.root_path,
        config=run_config,
        env_paths=env_paths,
        config_source_path=config_path,
    )
