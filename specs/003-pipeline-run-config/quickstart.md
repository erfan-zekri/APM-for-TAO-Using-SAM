# Quickstart Validation Guide: Pipeline Run Configuration

**Feature**: `003-pipeline-run-config` | **Date**: 2026-12-02

This guide describes how to validate the configuration system, startup checks, per-run snapshot output, and parameter documentation end-to-end.

## Prerequisites

1. Python 3.12 virtual environment (`.venv`) active.
2. `.env` configured with machine-specific paths only (`ROOT_PATH`, `MODEL_PATH`, `RESULTS_PATH`, and `CORRECTION_SOURCE_PATH` if testing rotation correction).

## 1. Automated Unit & Contract Tests

Run the configuration test suite without requiring GPU hardware or DICOM files:

```bash
.venv/bin/python -m unittest discover -s tests -p "test_config*.py" -v
```

**Expected outcome**: All tests pass, verifying:
- Default `RunConfig` matches baseline values.
- Partial TOML overrides merge cleanly with defaults.
- Invalid types, unknown keys, machine-path keys in TOML, missing/malformed files, and cross-field contradictions fail fast with dotted key names.
- Strict `.env` split logs warnings for legacy env vars and ignores them.
- `effective_config.toml` round-trips cleanly.
- 100% field parity across `RunConfig`, `config.default.toml`, and `docs/parameters.md`.

## 2. Default Configuration Parity Run

```bash
.venv/bin/python src/main.py
```

**Expected outcome**: Resolves `config.default.toml` automatically and produces identical measurements and classifications to the pre-change baseline.

## 3. Custom Partial Override Run

Create a partial TOML file (e.g., `custom_run.toml`) overriding only `[run]` and `[circle_detection]` (such as `save_results = true`, `hough_min_radius = 18`, `hough_max_radius = 48`):

```bash
.venv/bin/python src/main.py --config custom_run.toml
```

Or via environment variable:

```bash
CONFIG_PATH=custom_run.toml .venv/bin/python src/main.py
```

**Expected outcome**: Omitted sections inherit defaults; overridden parameters take effect; a new `<RESULTS_PATH>/run_YYYYMMDD_HHMMSS/` directory is created containing `effective_config.toml`, `{group_type}.csv`, and per-case artifacts.

## 4. Startup Fail-Fast Validation Checks

Verify the pipeline exits immediately (before loading SAM or processing cases) with a clear error naming the offending parameter when given:
- A non-existent `--config missing.toml` path
- A malformed TOML file
- An unknown key (e.g., `[circle_detection]\nunknown_key = 1`)
- A contradictory range (e.g., `hough_min_radius = 60`, `hough_max_radius = 50`)

## 5. Documentation Accessibility Check

Open [docs/parameters.md](../../../docs/parameters.md), [config.default.toml](../../../config.default.toml), and [README.md](../../../README.md) to confirm every parameter is documented by pipeline stage and linked from the README.
