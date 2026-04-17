# Data Layout And Manifests

## Why Manifests

File names are useful for bootstrapping, but manifests are still valuable because they make the active dataset explicit.

This keeps:

- pairing explicit
- local path changes manageable
- metadata extensible
- cloud reuse easier later

Important distinction:

- `data/curation/` is the durable human-edited curation layer
- `data/manifests/generated/` is the regenerated working manifest layer

Generated manifests are the active dataset index consumed by scripts, but they are not the long-lived place for manual curation policy.

## Manifest Schemas

### `data/manifests/generated/aaa_ct.csv`

Required columns:

- `record_id`
- `cohort`
- `image_path`

Optional columns:

- `mask_path`
- any additional metadata columns

### `data/manifests/generated/healthy_ct.csv`

Same schema as `aaa_ct.csv`, but `mask_path` is optional.

### `data/manifests/generated/aaa_meshes.csv`

Required columns:

- `record_id`
- `cohort`
- `mesh_path`

Optional columns:

- any additional metadata columns

## Path Convention

Manifest paths should be stored relative to the repository root, for example:

- `data/raw/aaa_ct/images/aaa_0001.nii.gz`
- `data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz`
- `data/raw/aaa_meshes/stl/mesh_0001_outer_sac.stl`

Source-specific subdirectories are supported and recommended when you have multiple provenance groups:

- `data/raw/healthy_ct/images/btcv/training/img0001.nii.gz`
- `data/raw/aaa_ct/images/ous/aaa_0001.nii.gz`
- `data/raw/aaa_ct/labels/ous/aaa_0001_sac.nii.gz`
- `data/raw/aaa_meshes/stl/ous/mesh_0001_outer_sac.stl`

The manifest discovery code derives record IDs from relative subpaths, so source subfolders help avoid filename collisions.

## Source Preservation

When large datasets are dropped directly into `data/`, preserve them under:

- `data/raw/sources/beyond_the_cranial_vault/`
- `data/raw/sources/ous_segmentation_new/`
- `data/raw/sources/beyond_the_cranial_vault_3d_models/`

Then expose only the canonical working files as symlinks in:

- `data/raw/healthy_ct/...`
- `data/raw/aaa_ct/...`
- `data/raw/aaa_meshes/stl/...`
- `data/raw/aaa_meshes/centerlines/...`

This keeps provenance intact without duplicating tens of gigabytes of source data.

## Interim CT Preprocessing Outputs

The baseline CT preprocessing stage writes a separate interim dataset under:

- `data/interim/ct_preprocessed/aaa_ct/images/`
- `data/interim/ct_preprocessed/aaa_ct/labels/`
- `data/interim/ct_preprocessed/healthy_ct/images/`
- `data/interim/ct_preprocessed/healthy_ct/labels_optional/`
- `data/interim/ct_preprocessed/manifests/aaa_ct.csv`
- `data/interim/ct_preprocessed/manifests/healthy_ct.csv`

Those manifests are the contract for later geometry and synthesis stages. The raw manifests remain the working index for unprocessed inputs.

## Pairing Assumptions In `make_manifest.py`

The manifest builder uses conservative filename heuristics only to create initial manifests:

- CT record IDs are derived from image stems
- AAA labels are matched by image stem plus configurable suffixes such as `_sac`
- healthy optional labels are matched with similar suffix stripping
- meshes are discovered independently and are not paired to CT scans

If filename heuristics are not sufficient, prefer one of these options:

- update the curated policy layer when the decision is truly curation
- update the discovery or organization code when the rule should be repeatable

Do not rely on ad hoc manual edits to generated manifests as the long-term workflow.

## OUS Policy And Generated Organization Artifacts

The local OUS dataset is controlled by:

- `data/curation/ous_case_policy.csv`

This file replaces hardcoded case lists. It is the explicit curation layer that decides whether a case is:

- `healthy`
- `aaa`
- `pending_review`
- `exclude`
- `unsegmented`

Only `healthy` and `aaa` cases are linked into the active canonical raw layout by `scripts/organize_local_data.py`.

Generated outputs from local organization live under:

- `data/manifests/generated/ous_case_inventory.csv`
- `data/manifests/generated/ous_case_inventory.json`
- `data/manifests/generated/local_organization_summary.json`
