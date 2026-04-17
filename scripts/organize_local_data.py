#!/usr/bin/env python3
"""Organize locally dropped source datasets into the repository raw layout."""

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
from aaa_synth.data import (
    BtcvOrganizationSpec,
    CtManifestSpec,
    MeshManifestSpec,
    MeshOrganizationSpec,
    OrganizerPaths,
    OusOrganizationSpec,
    OusStatusSpec,
    SourceDirectoryRule,
    organize_local_sources,
)
from aaa_synth.utils.paths import resolve_path

LOGGER = logging.getLogger("aaa_synth.scripts.organize_local_data")
JSON_INDENT = 2


@hydra.main(version_base="1.3", config_path="../configs", config_name="organize_local_data")
def main(cfg: DictConfig) -> None:
    paths = initialize_runtime(cfg)
    output_dir = get_hydra_output_dir(paths.output_root / "organize_local_data")
    write_resolved_config(cfg, output_dir)

    report = organize_local_sources(
        paths=OrganizerPaths(
            repo_root=paths.repo_root,
            data_root=paths.data_root,
            raw_root=paths.raw_root,
            source_root=paths.raw_root / "sources",
        ),
        btcv_spec=_build_btcv_spec(cfg, paths.repo_root),
        ous_spec=_build_ous_spec(cfg, paths.repo_root),
        mesh_spec=_build_mesh_spec(cfg, paths.repo_root),
        ct_manifest_specs=_build_ct_manifest_specs(cfg, paths.repo_root),
        mesh_manifest_specs=_build_mesh_manifest_specs(cfg, paths.repo_root),
        summary_path=_resolve_repo_path(cfg.organization.summary_path, paths.repo_root),
        json_indent=JSON_INDENT,
    )

    LOGGER.info("Active sources: %s", report.source_paths or "none")
    LOGGER.info("OUS inventory rows: %d", report.ous_inventory_count)
    LOGGER.info("Manifest counts: %s", report.manifest_counts)


def _build_btcv_spec(cfg: DictConfig, repo_root: Path) -> BtcvOrganizationSpec:
    source_cfg = cfg.organization.sources.btcv
    btcv_cfg = cfg.organization.btcv
    return BtcvOrganizationSpec(
        source_rule=SourceDirectoryRule(
            drop_name=str(source_cfg.drop_name),
            source_name=str(source_cfg.source_name),
        ),
        training_images_subdir=Path(str(btcv_cfg.training_images_subdir)),
        training_labels_subdir=Path(str(btcv_cfg.training_labels_subdir)),
        testing_images_subdir=Path(str(btcv_cfg.testing_images_subdir)),
        training_images_output_dir=_resolve_repo_path(
            btcv_cfg.training_images_output_dir, repo_root
        ),
        training_labels_output_dir=_resolve_repo_path(
            btcv_cfg.training_labels_output_dir, repo_root
        ),
        testing_images_output_dir=_resolve_repo_path(btcv_cfg.testing_images_output_dir, repo_root),
        managed_output_dirs=tuple(
            _resolve_repo_path(path_value, repo_root) for path_value in btcv_cfg.managed_output_dirs
        ),
    )


def _build_ous_spec(cfg: DictConfig, repo_root: Path) -> OusOrganizationSpec:
    source_cfg = cfg.organization.sources.ous
    ous_cfg = cfg.organization.ous
    status_specs = {
        status: OusStatusSpec(
            image_output_dir=_resolve_repo_path(rule_cfg.image_output_dir, repo_root),
            label_output_dir=_resolve_repo_path(rule_cfg.label_output_dir, repo_root),
            label_suffix=str(rule_cfg.label_suffix),
        )
        for status, rule_cfg in ous_cfg.status_rules.items()
    }
    managed_output_dirs = tuple(
        _resolve_repo_path(path_value, repo_root) for path_value in ous_cfg.managed_output_dirs
    )
    return OusOrganizationSpec(
        source_rule=SourceDirectoryRule(
            drop_name=str(source_cfg.drop_name),
            source_name=str(source_cfg.source_name),
        ),
        policy_path=_resolve_repo_path(ous_cfg.policy_path, repo_root),
        inventory_csv_path=_resolve_repo_path(ous_cfg.inventory_csv_path, repo_root),
        inventory_json_path=_resolve_repo_path(ous_cfg.inventory_json_path, repo_root),
        managed_output_dirs=managed_output_dirs,
        status_specs=status_specs,
    )


def _build_mesh_spec(cfg: DictConfig, repo_root: Path) -> MeshOrganizationSpec:
    source_cfg = cfg.organization.sources.mesh
    mesh_cfg = cfg.organization.mesh
    return MeshOrganizationSpec(
        source_rule=SourceDirectoryRule(
            drop_name=str(source_cfg.drop_name),
            source_name=str(source_cfg.source_name),
        ),
        meshes_subdir=Path(str(mesh_cfg.meshes_subdir)),
        centerlines_subdir=Path(str(mesh_cfg.centerlines_subdir)),
        mesh_output_dir=_resolve_repo_path(mesh_cfg.mesh_output_dir, repo_root),
        centerline_output_dir=_resolve_repo_path(mesh_cfg.centerline_output_dir, repo_root),
        managed_output_dirs=tuple(
            _resolve_repo_path(path_value, repo_root) for path_value in mesh_cfg.managed_output_dirs
        ),
    )


def _build_ct_manifest_specs(cfg: DictConfig, repo_root: Path) -> list[CtManifestSpec]:
    image_extensions = tuple(str(extension) for extension in cfg.data.image_extensions)
    return [
        CtManifestSpec(
            summary_key="healthy_ct_records",
            cohort="healthy_ct",
            images_dir=_resolve_repo_path(cfg.data.cohorts.healthy_ct.images_dir, repo_root),
            labels_dir=_resolve_repo_path(cfg.data.cohorts.healthy_ct.labels_dir, repo_root),
            manifest_path=_resolve_repo_path(cfg.data.cohorts.healthy_ct.manifest_path, repo_root),
            image_extensions=image_extensions,
            label_suffixes=tuple(
                str(suffix) for suffix in cfg.data.cohorts.healthy_ct.label_suffixes
            ),
            label_required=bool(cfg.data.cohorts.healthy_ct.label_required),
        ),
        CtManifestSpec(
            summary_key="aaa_ct_records",
            cohort="aaa_ct",
            images_dir=_resolve_repo_path(cfg.data.cohorts.aaa_ct.images_dir, repo_root),
            labels_dir=_resolve_repo_path(cfg.data.cohorts.aaa_ct.labels_dir, repo_root),
            manifest_path=_resolve_repo_path(cfg.data.cohorts.aaa_ct.manifest_path, repo_root),
            image_extensions=image_extensions,
            label_suffixes=tuple(str(suffix) for suffix in cfg.data.cohorts.aaa_ct.label_suffixes),
            label_required=bool(cfg.data.cohorts.aaa_ct.label_required),
        ),
    ]


def _build_mesh_manifest_specs(cfg: DictConfig, repo_root: Path) -> list[MeshManifestSpec]:
    return [
        MeshManifestSpec(
            summary_key="aaa_mesh_records",
            cohort="aaa_meshes",
            meshes_dir=_resolve_repo_path(cfg.data.cohorts.aaa_meshes.meshes_dir, repo_root),
            manifest_path=_resolve_repo_path(cfg.data.cohorts.aaa_meshes.manifest_path, repo_root),
            mesh_extensions=tuple(str(extension) for extension in cfg.data.mesh_extensions),
            mesh_suffixes=tuple(
                str(suffix) for suffix in cfg.data.cohorts.aaa_meshes.mesh_suffixes
            ),
        )
    ]


def _resolve_repo_path(path_like: str | Path, repo_root: Path) -> Path:
    return resolve_path(str(path_like), repo_root)


if __name__ == "__main__":
    main()
