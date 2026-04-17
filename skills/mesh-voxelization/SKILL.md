---
name: mesh-voxelization
description: Use when implementing or revising STL mesh preprocessing, mesh cleanup, sac voxelization, or CT-space geometry alignment for AAA outer-sac meshes in this repository.
---

# Mesh Voxelization

This skill is for future geometry work. Keep it practical and narrow.

## Preferred Approach

1. Load meshes with minimal implicit processing.
2. Validate watertightness and bounds before voxelization.
3. Align mesh and CT geometry explicitly.
4. Emit provenance describing voxelization settings and failure cases.

## Guardrails

- Keep geometry code separate from synthesis logic.
- Avoid burying coordinate transforms inside ad hoc helpers.
- Make backend swaps possible without touching data ingestion code.
