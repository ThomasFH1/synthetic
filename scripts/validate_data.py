#!/usr/bin/env python3
"""Validate manifests, medical image geometry, and mesh readability."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import hydra
from omegaconf import DictConfig

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from aaa_synth.config import get_hydra_output_dir, initialize_runtime, write_resolved_config
from aaa_synth.data import read_ct_manifest, read_mesh_manifest
from aaa_synth.qc import validate_ct_records, validate_mesh_records, write_validation_reports
from aaa_synth.utils.paths import resolve_path

LOGGER = logging.getLogger("aaa_synth.scripts.validate_data")
JSON_INDENT = 2


@hydra.main(version_base="1.3", config_path="../configs", config_name="validate_data")
def main(cfg: DictConfig) -> None:
    paths = initialize_runtime(cfg)
    output_dir = get_hydra_output_dir(paths.output_root / "validate_data")
    write_resolved_config(cfg, output_dir)

    aaa_records = read_ct_manifest(
        manifest_path=resolve_path(cfg.data.cohorts.aaa_ct.manifest_path, paths.repo_root),
        repo_root=paths.repo_root,
    )
    healthy_records = read_ct_manifest(
        manifest_path=resolve_path(cfg.data.cohorts.healthy_ct.manifest_path, paths.repo_root),
        repo_root=paths.repo_root,
    )
    mesh_records = read_mesh_manifest(
        manifest_path=resolve_path(cfg.data.cohorts.aaa_meshes.manifest_path, paths.repo_root),
        repo_root=paths.repo_root,
    )

    validation_records = [
        *validate_ct_records(
            aaa_records,
            label_required=bool(cfg.data.cohorts.aaa_ct.label_required),
        ),
        *validate_ct_records(
            healthy_records,
            label_required=bool(cfg.data.cohorts.healthy_ct.label_required),
        ),
        *validate_mesh_records(mesh_records),
    ]

    report_paths = write_validation_reports(
        records=validation_records,
        output_dir=output_dir,
        json_indent=JSON_INDENT,
    )

    status_counts: dict[str, int] = {}
    for record in validation_records:
        status_counts[record.status] = status_counts.get(record.status, 0) + 1

    LOGGER.info("Validated %d records.", len(validation_records))
    LOGGER.info("Status counts: %s", status_counts)
    for report_name, report_path in report_paths.items():
        LOGGER.info("%s: %s", report_name, report_path)

    if bool(cfg.data.validation.fail_on_error) and status_counts.get("error", 0) > 0:
        raise SystemExit("Validation completed with errors.")


if __name__ == "__main__":
    main()
