# Repository Guide For Codex

## Purpose

This repository exists to build and evaluate **synthetic AAA abdominal CT generation pipelines**.

Keep the scope limited to:

- data ingestion
- preprocessing
- geometry handling
- synthetic generation
- export
- QC and provenance

Do not introduce downstream training code unless explicitly requested.

## Current State

Implemented now:

- repository foundation and dev tooling
- local source organization into canonical raw layouts
- generated manifests for active raw cohorts
- validation and QC reporting for CTs, masks, and meshes
- baseline CT preprocessing into an interim dataset

Not implemented yet:

- mesh preprocessing or repair
- mesh voxelization
- synthetic AAA insertion or compositing
- synthetic dataset export

Treat the current repo as an ingestion, QC, and preprocessing foundation for later geometry and synthesis work.

## Data Contract

Keep the contract explicit:

- `data/curation/` is the durable human-edited curation layer
- `data/manifests/generated/` contains regenerated working manifests and inventories
- `data/interim/.../manifests/` contains generated downstream manifests for later stages

Do not treat generated manifests as the place for long-lived manual edits unless the task explicitly changes that contract.

## Engineering Rules

- prefer small explicit modules over framework-heavy abstractions
- keep scripts config-driven and runnable from the repo root
- keep core logic in `src/aaa_synth`, not in notebooks
- avoid hard-coded machine-specific paths
- preserve clear boundaries between data, geometry, synthesis, export, and QC
- add tests for behavior, not for implementation trivia
- keep dataset-specific policy in config or curation files, not scattered through scripts
- prefer informative failures over silent data loss or silent coercion

## Research Workflow Expectations

- optimize for iterative experimentation
- keep interfaces easy to swap later
- avoid coupling the codebase to a single synthesis strategy
- document assumptions when file naming or dataset conventions are inferred

## When Editing This Repo

- update docs when a new workflow becomes part of the baseline
- keep placeholder modules lightweight until they are actually implemented
- prefer backwards-compatible manifest schema changes
- surface data validation failures with informative errors and structured reports

## Verification Rules

Minimum verification by change type:

- code-only refactors or helper changes:
  `make check`
- organization, manifest, validation, or policy changes:
  `make organize && make validate`
- CT preprocessing changes:
  `make preprocess-ct`
  and then validate the interim manifests

Do not claim a workflow change is complete if the relevant repo script has not been run.

## Definition Of Done

A change is not complete unless it:

- keeps the repo scope limited to synthetic-data infrastructure
- preserves readable module boundaries
- updates docs if the workflow or contract changed
- adds or updates tests when behavior changes
- runs the appropriate verification commands for the touched workflow

## Known Near-Term Priorities

Current priorities after the CT baseline:

- harden organizer safety and failure modes
- keep canonical path handling and manifest behavior explicit
- build mesh preprocessing
- build mesh voxelization
- only then add a first synthesis baseline

## Skills

Use repo-local skills only for repeated procedures:

- `skills/dataset-validation`
- `skills/mesh-voxelization`
- `skills/synthetic-generation`

Keep `AGENTS.md` as the primary repo-wide instruction source.
