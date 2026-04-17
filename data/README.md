# Data Layout

This repository expects local research data to live under `data/`.

## Raw Inputs

```text
data/raw/
├── aaa_ct/
│   ├── images/
│   │   └── ous/
│   └── labels/
│       └── ous/
├── healthy_ct/
│   ├── images/
│   │   └── btcv/
│   └── labels_optional/
├── aaa_meshes/
│   ├── stl/
│   │   └── <source_name>/
│   └── centerlines/
│       └── <source_name>/
└── sources/
    ├── beyond_the_cranial_vault/
    ├── beyond_the_cranial_vault_3d_models/
    └── ous_segmentation_new/
```

Recommended placement for your current data sources:

- Norwegian hospital AAA CT data:
  `data/raw/aaa_ct/images/ous/`
  `data/raw/aaa_ct/labels/ous/`
- open-source healthy host CT data:
  `data/raw/healthy_ct/images/btcv/`
- STL meshes:
  `data/raw/aaa_meshes/stl/`
  or `data/raw/aaa_meshes/stl/<source_name>/`
- optional centerlines:
  `data/raw/aaa_meshes/centerlines/<source_name>/`

If the open-source dataset contains AAA cases too, place those cases under `aaa_ct`, not `healthy_ct`.

If you place large source datasets directly into `data/`, run `scripts/organize_local_data.py`. It preserves the original source layouts under `data/raw/sources/` and creates canonical symlinks for the pipeline.

## Curation And Generated Manifests

Human-edited curation files live under:

- `data/curation/ous_case_policy.csv`

Generated manifests and inventories live under:

- `data/manifests/generated/aaa_ct.csv`
- `data/manifests/generated/healthy_ct.csv`
- `data/manifests/generated/aaa_meshes.csv`
- `data/manifests/generated/ous_case_inventory.csv`

`ous_case_policy.csv` is the explicit decision table for local OUS cases. Only OUS cases marked as `healthy` or `aaa` are linked into the active canonical raw layout.

Paths inside manifests are stored relative to the repository root to keep them portable.

## Derived Data

- `data/interim/` for temporary preprocessing artifacts
- `data/processed/` for cleaned and standardized assets
- `data/synthetic/` for exported synthetic datasets

Large binary data should stay untracked unless intentionally versioned.
