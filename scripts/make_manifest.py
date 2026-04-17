#!/usr/bin/env python3
"""Build initial manifests from the expected raw repository layout."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import hydra
from omegaconf import DictConfig

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from aaa_synth.config import get_hydra_output_dir, initialize_runtime, write_resolved_config
from aaa_synth.data import (
    CTManifestRecord,
    MeshManifestRecord,
    discover_ct_records,
    discover_mesh_records,
    write_ct_manifest,
    write_mesh_manifest,
)
from aaa_synth.utils.paths import resolve_path

LOGGER = logging.getLogger("aaa_synth.scripts.make_manifest")
JSON_INDENT = 2


@hydra.main(version_base="1.3", config_path="../configs", config_name="make_manifest")
def main(cfg: DictConfig) -> None:
    paths = initialize_runtime(cfg)
    output_dir = get_hydra_output_dir(paths.output_root / "make_manifest")
    write_resolved_config(cfg, output_dir)

    aaa_ct_records = discover_ct_records(
        images_dir=cfg.data.cohorts.aaa_ct.images_dir,
        labels_dir=cfg.data.cohorts.aaa_ct.labels_dir,
        cohort="aaa_ct",
        image_extensions=list(cfg.data.image_extensions),
        label_suffixes=list(cfg.data.cohorts.aaa_ct.label_suffixes),
        label_required=bool(cfg.data.cohorts.aaa_ct.label_required),
    )
    healthy_ct_records = discover_ct_records(
        images_dir=cfg.data.cohorts.healthy_ct.images_dir,
        labels_dir=cfg.data.cohorts.healthy_ct.labels_dir,
        cohort="healthy_ct",
        image_extensions=list(cfg.data.image_extensions),
        label_suffixes=list(cfg.data.cohorts.healthy_ct.label_suffixes),
        label_required=bool(cfg.data.cohorts.healthy_ct.label_required),
    )
    mesh_records = discover_mesh_records(
        meshes_dir=cfg.data.cohorts.aaa_meshes.meshes_dir,
        cohort="aaa_meshes",
        mesh_extensions=list(cfg.data.mesh_extensions),
        mesh_suffixes=list(cfg.data.cohorts.aaa_meshes.mesh_suffixes),
    )

    aaa_manifest = write_ct_manifest(
        manifest_path=resolve_path(cfg.data.cohorts.aaa_ct.manifest_path, paths.repo_root),
        records=aaa_ct_records,
        repo_root=paths.repo_root,
    )
    healthy_manifest = write_ct_manifest(
        manifest_path=resolve_path(cfg.data.cohorts.healthy_ct.manifest_path, paths.repo_root),
        records=healthy_ct_records,
        repo_root=paths.repo_root,
    )
    mesh_manifest = write_mesh_manifest(
        manifest_path=resolve_path(cfg.data.cohorts.aaa_meshes.manifest_path, paths.repo_root),
        records=mesh_records,
        repo_root=paths.repo_root,
    )

    summary = {
        "aaa_ct": _ct_summary(aaa_ct_records),
        "healthy_ct": _ct_summary(healthy_ct_records),
        "aaa_meshes": _mesh_summary(mesh_records),
        "manifest_paths": {
            "aaa_ct": aaa_manifest.as_posix(),
            "healthy_ct": healthy_manifest.as_posix(),
            "aaa_meshes": mesh_manifest.as_posix(),
        },
    }

    summary_path = output_dir / "manifest_summary.json"
    summary_path.write_text(json.dumps(summary, indent=JSON_INDENT), encoding="utf-8")

    LOGGER.info("Wrote AAA CT manifest: %s", aaa_manifest)
    LOGGER.info("Wrote healthy CT manifest: %s", healthy_manifest)
    LOGGER.info("Wrote mesh manifest: %s", mesh_manifest)
    LOGGER.info("Wrote manifest summary: %s", summary_path)


def _ct_summary(records: list[CTManifestRecord]) -> dict[str, Any]:
    missing_masks = [record.record_id for record in records if record.mask_path is None]
    return {
        "record_count": len(records),
        "mask_count": len(records) - len(missing_masks),
        "missing_mask_record_ids": missing_masks,
    }


def _mesh_summary(records: list[MeshManifestRecord]) -> dict[str, Any]:
    return {"record_count": len(records)}


if __name__ == "__main__":
    main()
