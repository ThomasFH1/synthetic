---
name: synthetic-generation
description: Use when implementing or modifying host-based AAA synthesis, compositing baselines, provenance tracking, or synthetic dataset export in this repository.
---

# Synthetic Generation

The repository is for synthetic data generation only.

## Workflow

1. Read inputs through manifests and validated loaders.
2. Keep host anatomy, aneurysm prior, and export metadata as separate concerns.
3. Start with simple baselines before adding learned components.
4. Record enough provenance to reproduce a synthetic sample later.

## Guardrails

- Do not add downstream training loops here.
- Do not lock the repository into one synthesis backend too early.
- Keep experiment components swappable behind explicit interfaces.
