# Automated Proptosis Measurement in Thyroid Eye Disease Using the Segment Anything Model

## Visual Abstract

![System Architecture](images/visual_abstract.jpg)

---

## Overview

This repository presents an automated framework for quantitative proptosis measurement in patients with thyroid eye disease (TED) using a segmentation pipeline based on the Segment Anything Model (SAM).

The system processes orbital DICOM images, performs anatomical segmentation, and computes objective proptosis measurements in a fully automated manner.

To ensure accessibility for clinical collaborators with varying technical backgrounds, the project can be executed in three different environments:

1. [**Kaggle (Recommended for non-technical users)**](#1-execution-via-kaggle-recommended)
2. [**Google Colab**](#2-execution-via-google-colab)
3. [**Local Installation on a Personal Computer**](#3-execution-on-a-local-computer)

Detailed instructions for each method are provided below.

---

# 1. Execution via Kaggle (Recommended)

This method requires no local installation and is strongly recommended for physicians and clinical researchers without programming experience.

[![Run on Kaggle](https://kaggle.com/static/images/open-in-kaggle.svg)](https://www.kaggle.com/code/eze1376/apm-for-tao-using-sam)

### Procedure

**(If the repository is public, skip steps 4, 5, and 6)**

1. Sign in to your Kaggle account.
2. Click **“Copy & Edit”** to create an editable version of the notebook.
3. In the right-hand settings panel:
   - Enable **Internet**
   - Enable **GPU T4 acceleration**
4. Generate a personal access token like [Generate PAT](#generate-a-personal-access-token).
5. Go to the **Settings** tab of your Kaggle notebook.
6. Under **Secrets**, add a new secret with a name (e.g., `GITHUB_TOKEN`) and paste your token as the value.
7. Add your data like this [Data Structure](#data-structure).
8. Click **Run All** to execute the notebook sequentially.

The notebook will automatically:

- Load the trained segmentation model
- Process the DICOM dataset
- Perform automated proptosis measurement
- Display and save the results

You can config your run with some Environment Variable in the provided notebook. If you want default run no additional configuration is required.

---

# 2. Execution via Google Colab

Google Colab provides a cloud-based Jupyter Notebook environment with optional GPU acceleration.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/drive/1WBP8fmAN_dGTSqndJLjvzzwmuVd7lyUf?usp=sharing)

### Procedure

**(If the repository is public, skip steps 5, 6, and 7)**

1. Sign in with your Google account.
2. Navigate to **Runtime → Change runtime type**.
3. Select:
   - Hardware accelerator → **GPU T4**
4. Click **Save**.
5. Generate a personal access token like [Generate PAT](#generate-a-personal-access-token).
6. Go to the right tab of your notebook.
7. Under Secrets, add a new secret with a name (e.g.,`GITHUB_TOKEN`) and paste your token as the value.
8. Add your data like this [Data Structure](#data-structure).
9. Select **Run All** from the Runtime menu.

The notebook will execute automatically and produce measurement outputs.

You can config your run with some Environment Variable in the provided notebook. If you want default run no additional configuration is required.

---

# 3. Execution on a Local Computer

This method is recommended for researchers, engineers, or institutional IT departments who require full local control.

---

## 3.1 System Requirements

- Python>=3.8
- Git
- Internet connection (for dependency installation)
- NVIDIA GPU with CUDA support (>=6GB GPU Memory)

---

## 3.2 Step 1 — Install Python

Download Python from:

<https://www.python.org/downloads/>

During installation:

- Ensure **“Add Python to PATH”** is selected.

---

## 3.3 Step 2 — Install Git

Download Git from:

<https://git-scm.com/downloads>

Install using default settings.

---

## 3.4 Step 3 — Clone the Repository

Open:

- **Command Prompt** (Windows), or
- **Terminal** (macOS/Linux)

Execute:

```bash
git clone https://github.com/erfan-zekri/APM-for-TAO-Using-SAM.git
cd APM-for-TAO-Using-SAM
```

## 3.5 Step 4 — Create a Virtual Environment (Recommended)

```bash
python -m venv .venv
```

Activate the environment:

**Windows**

```bash
.venv\Scripts\activate
```

**macOS / Linux**

```bash
source .venv/bin/activate
```

## 3.6 Step 5 — Install Dependencies

If a requirements.txt file is provided:

```bash
pip install -r requirements.txt
```

or

```bash
pip install -r requirements-freeze.txt
```

## 3.7 Step 6 — Model Checkpoint

Download model checkpoint from this [link](https://dl.fbaipublicfiles.com/segment_anything/sam_vit_h_4b8939.pth) and place it inside `SAM3_MODEL/`

## 3.8 Step 7 — Add Data

Add your data like this [Data Structure](#data-structure).

## 3.9 Step 8 — Set Environment Variables & Run Configuration

1. **Machine-specific paths (`.env`)**: Copy `.env.example` to `.env` and set your local paths (`ROOT_PATH`, `MODEL_PATH`, `RESULTS_PATH`, and `CORRECTION_SOURCE_PATH` if rotation correction is enabled).
2. **Run & algorithmic parameters (`config.default.toml`)**: All pipeline toggles, thresholds, and algorithmic parameters live in [`config.default.toml`](config.default.toml). To customize a run without modifying defaults, copy `config.default.toml` to a new file (e.g., `my_run.toml`), override only the fields you need, and pass it via `--config` or `CONFIG_PATH`.
3. **Parameter reference**: See the full [**Pipeline Parameter Reference Guide**](docs/parameters.md) for what every parameter does, its default value, valid range, and tuning effect.

## 3.10 Step 9 — Run

Run with default settings:

```bash
python3 src/main.py
```

Or run with a custom configuration file:

```bash
python3 src/main.py --config my_run.toml
```

Or select the configuration via environment variable:

```bash
CONFIG_PATH=my_run.toml python3 src/main.py
```

When `run.save_results = true`, outputs and `effective_config.toml` are saved together inside a timestamped subfolder under `RESULTS_PATH` (e.g., `results/run_20261202_003000/`).

Prediction CSVs report `Left Eye Proptosis Positive` and `Right Eye Proptosis Positive` as `True` or `False`. The evaluation script also reads older CSVs with the `Eye Ophthalmopathy` columns. The threshold is configured with `classification.proptosis_threshold_mm`. Existing TOML files may still use `classification.diseased_threshold_mm`.

# Data Structure

The input data is organized in the following tree structure:

```
Data/
├── Proptosis Negative/
│   ├── Patient1/
│   │   ├── file1.dcm
│   │   ├── file2.dcm
│   │   └── ...
│   ├── Patient2/
│   │   ├── file1.dcm
│   │   ├── file2.dcm
│   │   └── ...
│   └── ...
└── Proptosis Positive/
    ├── Patient1/
    │   ├── file1.dcm
    │   ├── file2.dcm
    │   └── ...
    ├── Patient2/
    │   ├── file1.dcm
    │   ├── file2.dcm
    │   └── ...
    └── ...
```

In this structure:

- `Data` is the main directory.
- Inside `Data`, there are two subdirectories named `Proptosis Negative` and `Proptosis Positive`.
- Each of these subdirectories contains directories named after patients (e.g., `Patient1`, `Patient2`, etc.).
- Inside each patient directory, there are `.dcm` files related to that patient.

For an existing dataset, rename `Healthy` to `Proptosis Negative` and `Diseased` to `Proptosis Positive` to use the new names in pipeline output paths. The date-range script recognizes the old directory names when the new ones are absent and reports the new labels by default.

# Generate a Personal Access Token

1. Go to your GitHub account settings.
2. Navigate to **Developer settings** > **Personal access tokens**.
3. Click on **Generate new token**.
4. Select the scopes you need (for cloning, you typically need `repo`).
5. Generate the token and copy it. Keep it secure as it will not be shown again.



# License
This project is licensed under the GNU Affero General Public License v3 (AGPL-3.0).

Commercial use of this software requires compliance with the AGPL-3.0 license terms. 
For alternative commercial licensing options, please contact the author.
