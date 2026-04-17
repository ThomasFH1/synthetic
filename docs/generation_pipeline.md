# Generation Pipeline Roadmap

This repository is being built from the bottom up.

## Implemented First

1. ingest source CTs, masks, and meshes
2. validate file health and image-label geometry consistency
3. establish portable manifests and reports
4. preprocess active CT cohorts into an interim manifest-backed dataset

The current contract is split intentionally:

- curated decisions in `data/curation/`
- generated manifests and inventories in `data/manifests/generated/`

## Planned Next

1. preprocess and clean AAA outer-sac meshes
2. voxelize meshes into sac masks
3. add baseline AAA host-insertion and local compositing strategies
4. export synthetic CT, sac mask, and provenance metadata

## Design Constraint

The synthesis stage should stay modular enough to compare:

- direct compositing
- mesh-conditioned local generation
- host-specific insertion heuristics
- future learned backends

Current placeholder scripts and package modules exist to reserve clean extension points for that work.
