---
name: dataset-validation
description: Use when working on manifest creation, CT or mask loading, STL loading, dataset validation, broken-file detection, or QC report generation for this AAA synthetic data repository.
---

# Dataset Validation

Keep validation focused on explicit data contracts.

## Workflow

1. Treat generated manifests as the active dataset index for validation runs, but keep durable curation in `data/curation/`.
2. Validate readability before deeper geometric checks.
3. For CT-label pairs, always compare size, spacing, origin, and direction.
4. Report issues in structured outputs, not only console text.
5. Prefer informative warnings over silent coercion.

## Repository Conventions

- CT and healthy host data stay separate from mesh priors.
- Relative manifest paths should resolve from the repository root.
- Validation outputs belong under `outputs/validate_data/...`.

## Guardrails

- Do not repair data implicitly during validation.
- Do not add training-specific assumptions.
- If filename heuristics fail, update manifests instead of adding fragile path logic.
