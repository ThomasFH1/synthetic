# Architecture

The repository is organized around stable infrastructure plus swappable experiment components.

## Stable Layers

- `src/aaa_synth/io/`: low-level image and mesh loading
- `src/aaa_synth/data/`: manifest parsing, discovery, and local source organization
- `src/aaa_synth/qc/`: validation and reporting
- `src/aaa_synth/utils/`: logging, seeding, and path handling

## Experiment Layers

- `src/aaa_synth/preprocess/`
- `src/aaa_synth/geometry/`
- `src/aaa_synth/synthesis/`
- `src/aaa_synth/export/`

These are scaffolded now so later work can add competing strategies without disturbing the data layer.

## Current Baseline

Implemented now:

- repository scaffold
- script-specific Hydra configs for organization, manifesting, validation, and preprocessing
- curated policy under `data/curation/`
- generated manifests and inventories under `data/manifests/generated/`
- manifest creation from the expected raw layout
- local source organization into canonical raw layouts
- CT, mask, and STL loading
- validation for readability, geometry consistency, and basic mask-content issues
- CSV and JSON reporting

Deferred intentionally:

- mesh voxelization
- AAA insertion/compositing
- synthetic CT export workflows
- advanced QC visualizations
