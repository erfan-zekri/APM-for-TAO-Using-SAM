"""Deterministic TOML serializer and per-run results directory helper."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from config.schema import RunConfig


def _format_toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        inner = ", ".join(_format_toml_value(item) for item in value)
        return f"[{inner}]"
    raise TypeError(f"Unsupported TOML value type: {type(value).__name__}")


def serialize_run_config(
    config: RunConfig,
    source_path: Path | None = None,
    timestamp: datetime | None = None,
) -> str:
    """Serialize a RunConfig into deterministic TOML with metadata header."""
    ts = timestamp or datetime.now()
    lines = [
        "# Effective Run Configuration Snapshot",
        f"# Generated: {ts.isoformat(timespec='seconds')}",
    ]
    if source_path is not None:
        lines.append(f"# Source: {source_path}")
    lines.append("")

    config_dict = asdict(config)
    for section_name, section_values in config_dict.items():
        lines.append(f"[{section_name}]")
        for key, value in section_values.items():
            lines.append(f"{key} = {_format_toml_value(value)}")
        lines.append("")

    return "\n".join(lines)


def create_run_output_dir(
    base_results_path: Path,
    timestamp: datetime | None = None,
) -> Path:
    """Create a unique per-run timestamped subfolder under base_results_path."""
    ts = timestamp or datetime.now()
    base_name = f"run_{ts.strftime('%Y%m%d_%H%M%S')}"
    base_results_path.mkdir(parents=True, exist_ok=True)

    candidate = base_results_path / base_name
    suffix = 1
    while candidate.exists():
        candidate = base_results_path / f"{base_name}_{suffix}"
        suffix += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def write_effective_config(
    config: RunConfig,
    output_dir: Path,
    source_path: Path | None = None,
    timestamp: datetime | None = None,
) -> Path:
    """Write effective_config.toml inside the run output directory."""
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = output_dir / "effective_config.toml"
    snapshot_path.write_text(
        serialize_run_config(config, source_path=source_path, timestamp=timestamp),
        encoding="utf-8",
    )
    return snapshot_path
