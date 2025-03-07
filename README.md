# interactive-hough-circle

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
