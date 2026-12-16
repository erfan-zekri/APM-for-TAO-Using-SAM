# Interface Contracts: CLI, Configuration File, Environment & Documentation

**Feature**: `003-pipeline-run-config` | **Date**: 2026-12-02

## 1. CLI Contract (`src/main.py`)

```text
python src/main.py [--config PATH]
```

- `--config PATH`: Optional path to a TOML run configuration file.
- **Resolution Order**:
  1. `--config` CLI argument (if provided)
  2. `CONFIG_PATH` environment variable (if set and non-empty)
  3. `<repo_root>/config.default.toml`
- **Startup Validation Gate**:
  - Configuration file loading, schema validation, and `EnvironmentPaths` validation execute **before** SAM checkpoint loading or any patient case processing.
  - Any missing/unreadable file, TOML syntax error, unknown section/key, machine-path key in TOML, wrong type, or constraint violation exits with a non-zero status code and prints a clear message naming the offending dotted key (e.g., `circle_detection.hough_min_radius`).

---

## 2. Environment Variable Contract (`.env` / `.env.example`)

Environment variables hold **only** machine-specific paths and the optional config path:

| Variable | Required | Purpose |
|---|---|---|
| `ROOT_PATH` | Yes | Root dataset directory (`Healthy/`, `Diseased/`) |
| `MODEL_PATH` | Yes | Path to SAM checkpoint file |
| `CORRECTION_SOURCE_PATH` | When `run.apply_correction = true` | Reference DICOM directory for 3D rotation registration |
| `RESULTS_PATH` | No (default `results`) | Base output directory for per-run timestamped folders |
| `CONFIG_PATH` | No | Optional path to a TOML run configuration file |

**Legacy Run/Algorithmic Variables**:
`APPLY_CORRECTION`, `SAVE_CORRECTED`, `SAVE_RESULTS`, `DISEASED_THRESHOLD`, `CASE_FILTERS`, `START_CASE`, `END_CASE`, `TOP_K_EYES` are **not** read for execution. If present in the environment, startup logs a warning instructing the user to configure them in the TOML run configuration file.

---

## 3. TOML Configuration File Contract

- **Top-Level Tables**: `[run]`, `[rotation_correction]`, `[preprocessing]`, `[slice_filtering]`, `[circle_detection]`, `[segmentation]`, `[classification]`.
- **Partial Overrides**: Any omitted section or parameter inherits its baseline default from `RunConfig`.
- **Strictness**: Unknown tables/keys and machine-path keys (`root_path`, `model_path`, `correction_source_path`, `results_path`, `config_path`) are rejected at startup.

---

## 4. Per-Run Results Output Contract

When `run.save_results = true`, each invocation creates a unique timestamped subfolder:

```text
<RESULTS_PATH>/
└── run_YYYYMMDD_HHMMSS/
    ├── effective_config.toml
    ├── {group_type}.csv
    └── {group_type}/
        └── {case_name}/
            ├── metadata.txt
            ├── Left_0.png
            └── Right_0.png
```

---

## 5. Documentation Contract

- **`config.default.toml`** (repository root): Contains all 7 sections with baseline defaults, concise `#` inline comments for every parameter, and a header link to `docs/parameters.md`.
- **`docs/parameters.md`**: Organized by the 7 pipeline stages; documents every parameter's dotted name, default value, type & valid range, plain-language purpose, and practical effect of increasing/decreasing it.
- **`README.md`**: Contains a prominent link to `docs/parameters.md` and brief usage instructions for `--config` / `CONFIG_PATH`.
