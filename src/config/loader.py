"""Configuration loading, path resolution, strict split, and validation."""

from __future__ import annotations

from dataclasses import fields
import logging
import os
from pathlib import Path
import tomllib
from typing import Any, Mapping, get_args, get_origin, get_type_hints

from config.schema import (
    ClassificationConfig,
    CircleDetectionConfig,
    ConfigValidationError,
    EnvironmentPaths,
    PreprocessingConfig,
    RotationCorrectionConfig,
    RunConfig,
    RunSectionConfig,
    SegmentationConfig,
    SliceFilteringConfig,
)

DEFAULT_CONFIG_FILENAME = "config.default.toml"

LEGACY_ENV_VARS: tuple[str, ...] = (
    "APPLY_CORRECTION",
    "SAVE_CORRECTED",
    "SAVE_RESULTS",
    "DISEASED_THRESHOLD",
    "CASE_FILTERS",
    "START_CASE",
    "END_CASE",
    "TOP_K_EYES",
)

FORBIDDEN_TOML_PATH_KEYS: frozenset[str] = frozenset(
    {
        "root_path",
        "model_path",
        "correction_source_path",
        "results_path",
        "config_path",
    }
)

_SECTION_CLASSES: dict[str, type[Any]] = {
    "run": RunSectionConfig,
    "rotation_correction": RotationCorrectionConfig,
    "preprocessing": PreprocessingConfig,
    "slice_filtering": SliceFilteringConfig,
    "circle_detection": CircleDetectionConfig,
    "segmentation": SegmentationConfig,
    "classification": ClassificationConfig,
}


def resolve_config_path(
    cli_config_path: str | Path | None,
    env_config_path: str | Path | None,
    project_root: Path,
) -> Path:
    """Resolve config file path: CLI arg > CONFIG_PATH env > config.default.toml."""
    if cli_config_path is not None and str(cli_config_path).strip():
        return Path(cli_config_path)
    if env_config_path is not None and str(env_config_path).strip():
        return Path(env_config_path)
    return project_root / DEFAULT_CONFIG_FILENAME


def _coerce_strict_value(value: Any, expected_type: Any, dotted_key: str) -> Any:
    """Validate value against expected_type without bool-as-int coercion."""
    origin = get_origin(expected_type)
    if origin is list:
        if not isinstance(value, list):
            raise ConfigValidationError(
                f"{dotted_key} must be a list, got {type(value).__name__}."
            )
        elem_type = get_args(expected_type)[0]
        return [
            _coerce_strict_value(item, elem_type, f"{dotted_key}[{idx}]")
            for idx, item in enumerate(value)
        ]

    if expected_type is bool:
        if not isinstance(value, bool):
            raise ConfigValidationError(
                f"{dotted_key} must be a bool, got {type(value).__name__}."
            )
        return value

    if expected_type is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigValidationError(
                f"{dotted_key} must be an int, got {type(value).__name__}."
            )
        return value

    if expected_type is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigValidationError(
                f"{dotted_key} must be a float, got {type(value).__name__}."
            )
        return float(value)

    if expected_type is str:
        if not isinstance(value, str):
            raise ConfigValidationError(
                f"{dotted_key} must be a str, got {type(value).__name__}."
            )
        return value

    raise ConfigValidationError(
        f"Unsupported type {expected_type!r} for {dotted_key}."
    )


def _build_section(
    section_name: str,
    section_cls: type[Any],
    raw_section: Any,
) -> Any:
    if not isinstance(raw_section, dict):
        raise ConfigValidationError(
            f"Section [{section_name}] must be a TOML table, "
            f"got {type(raw_section).__name__}."
        )

    if section_name == "classification" and "diseased_threshold_mm" in raw_section:
        if "proptosis_threshold_mm" in raw_section:
            raise ConfigValidationError(
                "Set only classification.proptosis_threshold_mm, not both threshold keys."
            )
        raw_section = dict(raw_section)
        raw_section["proptosis_threshold_mm"] = raw_section.pop("diseased_threshold_mm")

    type_hints = get_type_hints(section_cls)
    valid_fields = {f.name for f in fields(section_cls)}

    for key in raw_section:
        if key in FORBIDDEN_TOML_PATH_KEYS:
            raise ConfigValidationError(
                f"{section_name}.{key} is a machine-specific path and must be set "
                "in .env / environment variables, not in the run configuration file."
            )
        if key not in valid_fields:
            raise ConfigValidationError(
                f"Unknown configuration parameter '{section_name}.{key}'."
            )

    kwargs: dict[str, Any] = {}
    for key, raw_value in raw_section.items():
        kwargs[key] = _coerce_strict_value(
            raw_value, type_hints[key], f"{section_name}.{key}"
        )

    return section_cls(**kwargs)


def load_run_config(config_path: Path | str) -> RunConfig:
    """Load, merge with defaults, and validate a TOML run configuration file."""
    path = Path(config_path)
    if not path.exists():
        raise ConfigValidationError(f"Configuration file not found: {path}")
    if not path.is_file():
        raise ConfigValidationError(f"Configuration path is not a file: {path}")

    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise ConfigValidationError(
            f"Unable to read configuration file {path}: {exc}"
        ) from exc

    if not raw_bytes.strip():
        raise ConfigValidationError(f"Configuration file is empty: {path}")

    try:
        raw_data = tomllib.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigValidationError(
            f"Malformed TOML in configuration file {path}: {exc}"
        ) from exc

    for key in raw_data:
        if key in FORBIDDEN_TOML_PATH_KEYS:
            raise ConfigValidationError(
                f"'{key}' is a machine-specific path and must be set in .env / "
                "environment variables, not in the run configuration file."
            )
        if key not in _SECTION_CLASSES:
            raise ConfigValidationError(f"Unknown configuration section '[{key}]'.")

    section_kwargs: dict[str, Any] = {}
    for section_name, section_cls in _SECTION_CLASSES.items():
        if section_name in raw_data:
            section_kwargs[section_name] = _build_section(
                section_name, section_cls, raw_data[section_name]
            )
        else:
            section_kwargs[section_name] = section_cls()

    config = RunConfig(**section_kwargs)
    config.validate()
    return config


def load_environment_paths(
    require_correction_source: bool = False,
    validate_paths: bool = True,
    environ: Mapping[str, str] | None = None,
) -> EnvironmentPaths:
    """Load machine-specific paths from env and warn on legacy run env vars."""
    env = os.environ if environ is None else environ

    for legacy_var in LEGACY_ENV_VARS:
        val = env.get(legacy_var, "")
        if val is not None and str(val).strip():
            logging.warning(
                "Legacy environment variable '%s' is ignored; configure run "
                "toggles and algorithmic parameters in the TOML run config file.",
                legacy_var,
            )

    root_raw = (env.get("ROOT_PATH") or "").strip()
    model_raw = (env.get("MODEL_PATH") or "").strip()
    correction_raw = (env.get("CORRECTION_SOURCE_PATH") or "").strip()
    results_raw = (env.get("RESULTS_PATH") or "results").strip() or "results"
    config_raw = (env.get("CONFIG_PATH") or "").strip()

    if validate_paths:
        if not root_raw:
            raise ConfigValidationError("Environment variable ROOT_PATH is not set.")
        root_path = Path(root_raw)
        if not root_path.is_dir():
            raise ConfigValidationError(
                f"ROOT_PATH directory does not exist: {root_path}"
            )

        if not model_raw:
            raise ConfigValidationError("Environment variable MODEL_PATH is not set.")
        model_path = Path(model_raw)
        if not model_path.is_file():
            raise ConfigValidationError(f"MODEL_PATH file does not exist: {model_path}")

        correction_path: Path | None = Path(correction_raw) if correction_raw else None
        if require_correction_source:
            if correction_path is None:
                raise ConfigValidationError(
                    "Environment variable CORRECTION_SOURCE_PATH is required when "
                    "run.apply_correction = true."
                )
            if not correction_path.is_dir():
                raise ConfigValidationError(
                    f"CORRECTION_SOURCE_PATH directory does not exist: "
                    f"{correction_path}"
                )
    else:
        root_path = Path(root_raw) if root_raw else Path("")
        model_path = Path(model_raw) if model_raw else Path("")
        correction_path = Path(correction_raw) if correction_raw else None

    return EnvironmentPaths(
        root_path=root_path,
        model_path=model_path,
        correction_source_path=correction_path,
        results_path=Path(results_raw),
        config_path=Path(config_raw) if config_raw else None,
    )
