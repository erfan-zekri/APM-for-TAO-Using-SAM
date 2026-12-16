"""Unit and contract tests for pipeline run configuration."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from config import (  # noqa: E402
    ConfigValidationError,
    DEFAULT_CONFIG_FILENAME,
    LEGACY_ENV_VARS,
    RunConfig,
    create_run_output_dir,
    load_environment_paths,
    load_run_config,
    resolve_config_path,
    serialize_run_config,
    write_effective_config,
)


class TestRunConfiguration(unittest.TestCase):
    def test_default_toml_matches_schema_baseline(self):
        default_path = PROJECT_ROOT / DEFAULT_CONFIG_FILENAME
        self.assertTrue(default_path.is_file())
        loaded = load_run_config(default_path)
        self.assertEqual(loaded, RunConfig())

    def test_partial_override_inherits_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "partial.toml"
            cfg_path.write_text(
                "[run]\nsave_results = true\ntop_k_eyes = 3\n\n"
                "[circle_detection]\nhough_min_radius = 15\nhough_max_radius = 45\n",
                encoding="utf-8",
            )
            cfg = load_run_config(cfg_path)
            self.assertTrue(cfg.run.save_results)
            self.assertEqual(cfg.run.top_k_eyes, 3)
            self.assertEqual(cfg.circle_detection.hough_min_radius, 15)
            self.assertEqual(cfg.circle_detection.hough_max_radius, 45)
            # Omitted fields inherit baseline defaults
            self.assertTrue(cfg.run.apply_correction)
            self.assertEqual(cfg.slice_filtering.acceptable_bad_slices_in_streak, 1)
            self.assertEqual(cfg.preprocessing.window_width, 400.0)
            self.assertEqual(cfg.classification.proptosis_threshold_mm, 5.0)

    def test_legacy_proptosis_threshold_is_loaded_under_new_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "legacy.toml"
            cfg_path.write_text("[classification]\ndiseased_threshold_mm = 6.5\n")
            cfg = load_run_config(cfg_path)
            self.assertEqual(cfg.classification.proptosis_threshold_mm, 6.5)
            self.assertIn("proptosis_threshold_mm = 6.5", serialize_run_config(cfg))

            cfg_path.write_text(
                "[classification]\ndiseased_threshold_mm = 6.5\nproptosis_threshold_mm = 5.0\n"
            )
            with self.assertRaisesRegex(ConfigValidationError, "both threshold keys"):
                load_run_config(cfg_path)

    def test_resolve_config_path_priority(self):
        cli = resolve_config_path("cli.toml", "env.toml", PROJECT_ROOT)
        self.assertEqual(cli, Path("cli.toml"))

        env = resolve_config_path(None, "env.toml", PROJECT_ROOT)
        self.assertEqual(env, Path("env.toml"))

        default = resolve_config_path(None, None, PROJECT_ROOT)
        self.assertEqual(default, PROJECT_ROOT / DEFAULT_CONFIG_FILENAME)

    def test_strict_env_split_warns_on_legacy_vars_and_validates_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root_dir = tmp_path / "data"
            root_dir.mkdir()
            model_file = tmp_path / "sam.pth"
            model_file.write_bytes(b"weights")

            fake_env = {
                "ROOT_PATH": str(root_dir),
                "MODEL_PATH": str(model_file),
                "RESULTS_PATH": str(tmp_path / "out"),
                "APPLY_CORRECTION": "0",
                "DISEASED_THRESHOLD": "9",
            }
            with self.assertLogs(level="WARNING") as logs:
                env_paths = load_environment_paths(
                    require_correction_source=False,
                    validate_paths=True,
                    environ=fake_env,
                )

            self.assertEqual(env_paths.root_path, root_dir)
            self.assertEqual(env_paths.model_path, model_file)
            self.assertTrue(any("APPLY_CORRECTION" in msg for msg in logs.output))
            self.assertTrue(any("DISEASED_THRESHOLD" in msg for msg in logs.output))

        # Verify legacy vars in env do not affect RunConfig
        cfg = load_run_config(PROJECT_ROOT / DEFAULT_CONFIG_FILENAME)
        self.assertTrue(cfg.run.apply_correction)
        self.assertEqual(cfg.classification.proptosis_threshold_mm, 5.0)
        self.assertEqual(len(LEGACY_ENV_VARS), 8)

    def test_fail_fast_validation_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # Missing file
            with self.assertRaises(ConfigValidationError):
                load_run_config(tmp_path / "missing.toml")

            # Empty file
            empty = tmp_path / "empty.toml"
            empty.write_text("   \n", encoding="utf-8")
            with self.assertRaises(ConfigValidationError):
                load_run_config(empty)

            # Malformed TOML
            bad_toml = tmp_path / "bad.toml"
            bad_toml.write_text("[run\nsave_results = true", encoding="utf-8")
            with self.assertRaises(ConfigValidationError):
                load_run_config(bad_toml)

            invalid_cases = [
                ("[unknown_section]\nfoo = 1\n", "unknown_section"),
                ("[run]\nunknown_key = 1\n", "run.unknown_key"),
                ("[run]\nroot_path = '/tmp'\n", "run.root_path"),
                ("model_path = '/tmp/m.pth'\n", "model_path"),
                ("[run]\ntop_k_eyes = true\n", "run.top_k_eyes"),
                ("[run]\ntop_k_eyes = 0\n", "run.top_k_eyes"),
                (
                    "[circle_detection]\nhough_min_radius = 50\n"
                    "hough_max_radius = 50\n",
                    "circle_detection.hough_min_radius",
                ),
                (
                    "[circle_detection]\nblur_kernel_size = 4\n",
                    "circle_detection.blur_kernel_size",
                ),
                (
                    "[slice_filtering]\nsymmetry_ratio_min = 1.3\n"
                    "symmetry_ratio_max = 1.2\n",
                    "slice_filtering.symmetry_ratio_min",
                ),
                (
                    "[rotation_correction]\nshrink_factors_per_level = [4, 2]\n"
                    "smoothing_sigmas_per_level = [2.0, 1.0, 0.0]\n",
                    "rotation_correction.shrink_factors_per_level",
                ),
                (
                    "[preprocessing]\ncanny_threshold_low = 255\n"
                    "canny_threshold_high = 255\n",
                    "preprocessing.canny_threshold_low",
                ),
                ("[segmentation]\nmodel_type = 'vit_huge'\n", "segmentation.model_type"),
                ("[segmentation]\ndevice = 'tpu'\n", "segmentation.device"),
                (
                    "[segmentation]\ncircle_score_threshold = 1.5\n",
                    "segmentation.circle_score_threshold",
                ),
            ]
            for idx, (content, expected_fragment) in enumerate(invalid_cases):
                case_file = tmp_path / f"invalid_{idx}.toml"
                case_file.write_text(content, encoding="utf-8")
                with self.subTest(case=expected_fragment):
                    with self.assertRaises(ConfigValidationError) as ctx:
                        load_run_config(case_file)
                    self.assertIn(expected_fragment, str(ctx.exception))

    def test_effective_config_round_trip_and_timestamped_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "results"
            ts = datetime(2026, 12, 2, 1, 2, 3)

            dir1 = create_run_output_dir(base, timestamp=ts)
            dir2 = create_run_output_dir(base, timestamp=ts)
            self.assertEqual(dir1.name, "run_20261202_010203")
            self.assertEqual(dir2.name, "run_20261202_010203_1")

            cfg = RunConfig()
            snapshot = write_effective_config(
                cfg, dir1, source_path=PROJECT_ROOT / DEFAULT_CONFIG_FILENAME, timestamp=ts
            )
            self.assertTrue(snapshot.is_file())
            reloaded = load_run_config(snapshot)
            self.assertEqual(reloaded, cfg)
            serialized = serialize_run_config(cfg, timestamp=ts)
            self.assertIn("[circle_detection]", serialized)

    def test_documentation_and_default_toml_parity(self):
        docs_text = (PROJECT_ROOT / "docs" / "parameters.md").read_text(
            encoding="utf-8"
        )
        default_toml_data = tomllib.loads(
            (PROJECT_ROOT / DEFAULT_CONFIG_FILENAME).read_text(encoding="utf-8")
        )
        readme_text = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")

        self.assertIn("docs/parameters.md", readme_text)

        schema_dict = asdict(RunConfig())
        self.assertEqual(set(default_toml_data.keys()), set(schema_dict.keys()))
        for section, params in schema_dict.items():
            self.assertEqual(
                set(default_toml_data[section].keys()),
                set(params.keys()),
                f"Mismatch in config.default.toml [{section}]",
            )
            for key in params:
                dotted = f"{section}.{key}"
                self.assertIn(
                    f"`{dotted}`",
                    docs_text,
                    f"Missing parameter documentation for {dotted} in docs/parameters.md",
                )


if __name__ == "__main__":
    unittest.main()
