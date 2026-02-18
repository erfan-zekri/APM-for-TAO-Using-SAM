# Automated Proptosis Measurement for Thyroid-Associated Ophthalmopathy Using Segment Anything Model

[![Run on Kaggle](https://kaggle.com/static/images/open-in-kaggle.svg)](https://www.kaggle.com/code/eze1376/apm-for-tao-using-sam)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/drive/1WBP8fmAN_dGTSqndJLjvzzwmuVd7lyUf?usp=sharing)

![System Architecture](images/visual_abstract.jpg)


# Data Structure

The input data is organized in the following tree structure:

```
Data/
├── Healthy/
│   ├── Patient1/
│   │   ├── file1.dcm
│   │   ├── file2.dcm
│   │   └── ...
│   ├── Patient2/
│   │   ├── file1.dcm
│   │   ├── file2.dcm
│   │   └── ...
│   └── ...
└── Diseased/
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
- Inside `Data`, there are two subdirectories: `Healthy` and `Diseased`.
- Each of these subdirectories contains directories named after patients (e.g., `Patient1`, `Patient2`, etc.).
- Inside each patient directory, there are `.dcm` files related to that patient.

# Cloning Private GitHub Repository in Kaggle

## Generate a Personal Access Token

1. Go to your GitHub account settings.
2. Navigate to **Developer settings** > **Personal access tokens**.
3. Click on **Generate new token**.
4. Select the scopes you need (for cloning, you typically need `repo`).
5. Generate the token and copy it. Keep it secure as it will not be shown again.

## Open a Kaggle Notebook

### Use Kaggle Secrets

Kaggle provides a way to store secrets securely:

#### Add a Secret

1. Go to the **Settings** tab of your Kaggle notebook.
2. Under **Secrets**, add a new secret with a name (e.g., `GITHUB_TOKEN`) and paste your token as the value.
