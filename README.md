# AAA Synthetic CT Generation

This repository is for **synthetic abdominal CT generation for abdominal aortic aneurysm (AAA)**.

Scope:

- synthetic data generation only
- healthy-host plus AAA-prior workflows
- paired voxel-level AAA sac masks
- reproducible preprocessing, validation, metadata, and export

Out of scope for this repository:

- downstream segmentation training
- model benchmarking for clinical tasks
- cloud deployment machinery

## Current Milestones

This first pass implements:

1. repository foundation
2. data ingestion and validation
3. baseline CT preprocessing into an interim manifest-backed dataset

Mesh preprocessing, voxelization, compositing, and export are still intentionally lightweight until the CT data layer is stable.

Implemented today:

- local source organization into canonical raw layouts
- generated manifests for active raw cohorts
- validation and QC reporting for CTs, masks, and meshes
- baseline CT preprocessing into `data/interim/ct_preprocessed/`

Not implemented yet:

- mesh preprocessing and repair
- mesh voxelization
- synthetic AAA insertion or compositing
- synthetic dataset export

## Repository Layout

```text
synthetic/
├── configs/              # Hydra configuration groups
├── data/                 # Local data layout and manifests
├── docs/                 # Architecture and workflow notes
├── scripts/              # Runnable entrypoints
├── skills/               # Small reusable Codex procedures
├── src/aaa_synth/        # Python package
└── tests/                # Pytest suite
```

## Data Layout

Expected data roots live inside this repository:

```text
data/
├── curation/
├── manifests/
│   └── generated/
├── raw/
│   ├── aaa_ct/
│   │   ├── images/
│   │   └── labels/
│   ├── healthy_ct/
│   │   ├── images/
│   │   └── labels_optional/
│   └── aaa_meshes/
│       └── stl/
├── interim/
├── processed/
└── synthetic/
```

Example files:

- `data/raw/aaa_ct/images/aaa_0001.nii.gz`
- `data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz`
- `data/raw/healthy_ct/images/healthy_0001.nii.gz`
- `data/raw/aaa_meshes/stl/mesh_0001_outer_sac.stl`

Curated policy lives in:

- `data/curation/ous_case_policy.csv`

Generated manifests are written to:

- `data/manifests/generated/aaa_ct.csv`
- `data/manifests/generated/healthy_ct.csv`
- `data/manifests/generated/aaa_meshes.csv`

## Data Contract

The repository uses two different data-contract layers on purpose.

Durable curated inputs:

- `data/curation/`
- hand-edited policy or review files
- versioned inputs that control what should become active

Generated working manifests:

- `data/manifests/generated/`
- regenerated from canonical raw layouts
- treated as the active dataset index for scripts and reports
- not the place to store long-lived manual curation

In other words:

- edit `data/curation/` when a human decision is needed
- regenerate `data/manifests/generated/` when raw layouts or policy change

Recommended source-aware placement for your three inputs:

- open-source healthy host CT dataset:
  `data/raw/healthy_ct/images/btcv/`
- Norwegian hospital AAA CT dataset with sac labels:
  `data/raw/aaa_ct/images/ous/`
  `data/raw/aaa_ct/labels/ous/`
- AAA outer-sac STL meshes:
  `data/raw/aaa_meshes/stl/`
  or, if you want provenance preserved in the path,
  `data/raw/aaa_meshes/stl/<source_name>/`

Examples:

- `data/raw/healthy_ct/images/btcv/training/img0001.nii.gz`
- `data/raw/aaa_ct/images/ous/aaa_0001.nii.gz`
- `data/raw/aaa_ct/labels/ous/aaa_0001_sac.nii.gz`
- `data/raw/aaa_meshes/stl/ous/mesh_0001_outer_sac.stl`

The split should be by **role**, not just by provenance:

- if a scan is a healthy host candidate, put it under `healthy_ct`
- if a scan is an AAA case with a sac label, put it under `aaa_ct`
- meshes always go under `aaa_meshes`

If you drop raw source datasets directly into `data/`, you can normalize them into the working layout with:

```bash
python3.11 scripts/organize_local_data.py
```

That script:

- moves source drops into `data/raw/sources/`
- creates canonical symlinks into `data/raw/healthy_ct`, `data/raw/aaa_ct`, and `data/raw/aaa_meshes`
- uses `data/curation/ous_case_policy.csv` as the explicit inclusion policy for local OUS cases
- writes `data/manifests/generated/ous_case_inventory.{csv,json}` for reviewed vs unreviewed OUS cases
- regenerates `aaa_ct.csv`, `healthy_ct.csv`, and `aaa_meshes.csv`

For the local OUS dataset, the active dataset is controlled by:

- `data/curation/ous_case_policy.csv`

Allowed `status` values are:

- `healthy`
- `aaa`
- `pending_review`
- `exclude`
- `unsegmented`

## Quickstart

From the repo root:

```bash
uv python install 3.11
uv sync
uv run pre-commit install
make organize
make manifest
make validate
make preprocess-ct
make check
```

Or run the scripts directly:

```bash
uv run python scripts/make_manifest.py
uv run python scripts/validate_data.py
uv run python scripts/preprocess_ct.py
```

Hydra overrides are supported. Example:

```bash
uv run python scripts/validate_data.py logging.level=DEBUG paths.repo_root=$(pwd)
```

## Verification

Use these checks as the baseline verification workflow:

- code-only changes:
  `make check`
- data organization, manifest, or validation changes:
  `make organize && make validate`
- CT preprocessing changes:
  `make preprocess-ct`
  then validate the interim manifests with:
  `uv run python scripts/validate_data.py data.cohorts.healthy_ct.manifest_path=data/interim/ct_preprocessed/manifests/healthy_ct.csv data.cohorts.aaa_ct.manifest_path=data/interim/ct_preprocessed/manifests/aaa_ct.csv`

If a workflow changes the baseline contract, update the relevant docs in `README.md`, `docs/`, and `AGENTS.md` in the same change.

## Outputs

Validation outputs are written under:

```text
outputs/<script_name>/<YYYY-MM-DD>/<HH-MM-SS>/
```

Current reports include:

- `resolved_config.yaml`
- `manifest_summary.json`
- `validation_records.csv`
- `validation_records.json`
- `validation_summary.json`
- `dataset_summary.json`
- `broken_files.json`
- `preprocess_records.json`
- `preprocess_summary.json`
- `preprocess_artifacts.json`

CT preprocessing writes a new interim dataset under:

```text
data/interim/ct_preprocessed/
├── aaa_ct/
│   ├── images/
│   └── labels/
├── healthy_ct/
│   ├── images/
│   └── labels_optional/
└── manifests/
    ├── aaa_ct.csv
    └── healthy_ct.csv
```

## Design Principles

- keep infrastructure stable and experiment modules swappable
- separate data IO, geometry, synthesis, export, and QC
- prefer explicit config and readable code over hidden automation
- keep local runs small and portable so larger cloud workflows can reuse the same artifacts later

## Assumptions

- curated case policy lives under `data/curation/`
- generated manifests and inventories live under `data/manifests/generated/`
- generated manifests are regenerated working indexes, not the long-lived curation layer
- initial AAA labels are whole-sac masks only
- CT and mesh datasets are independent sources and are not assumed to pair one-to-one
- scripts are run from the repository root unless `paths.repo_root` is overridden
