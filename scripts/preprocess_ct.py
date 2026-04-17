#!/usr/bin/env python3
"""Preprocess active AAA and healthy CT cohorts into an interim dataset."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import hydra
from omegaconf import DictConfig, OmegaConf

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from aaa_synth.config import get_hydra_output_dir, initialize_runtime, write_resolved_config
from aaa_synth.data import read_ct_manifest
from aaa_synth.preprocess import CTPreprocessSpec, preprocess_ct_cohort, write_preprocess_summary
from aaa_synth.utils.paths import resolve_path

LOGGER = logging.getLogger("aaa_synth.scripts.preprocess_ct")
JSON_INDENT = 2


def _supported_ct_cohorts(cfg: DictConfig) -> set[str]:
    cohort_mapping = OmegaConf.to_container(cfg.data.cohorts, resolve=True)
    assert isinstance(cohort_mapping, dict)
    return {
        str(name)
        for name, cohort_cfg in cohort_mapping.items()
        if isinstance(cohort_cfg, dict) and "images_dir" in cohort_cfg
    }


@hydra.main(version_base="1.3", config_path="../configs", config_name="preprocess_ct")
def main(cfg: DictConfig) -> None:
    paths = initialize_runtime(cfg)
    output_dir = get_hydra_output_dir(paths.output_root / "preprocess_ct")
    write_resolved_config(cfg, output_dir)

    selected_cohorts = [str(name) for name in cfg.preprocess.cohorts]
    supported_cohorts = sorted(_supported_ct_cohorts(cfg))
    unsupported = sorted(set(selected_cohorts).difference(supported_cohorts))
    if unsupported:
        raise ValueError(
            "CT preprocessing only supports cohorts "
            f"{supported_cohorts}. Received unsupported cohorts: {unsupported}."
        )

    preprocess_root = resolve_path(cfg.preprocess.output_root, paths.repo_root)
    spec = CTPreprocessSpec(
        target_orientation=str(cfg.preprocess.target_orientation),
        target_spacing_mm=tuple(float(value) for value in cfg.preprocess.target_spacing_mm),
        resample_to_target_spacing=bool(cfg.preprocess.resample_to_target_spacing),
        intensity_clip_hu=tuple(float(value) for value in cfg.preprocess.intensity_clip_hu),
        apply_intensity_clip=bool(cfg.preprocess.apply_intensity_clip),
        image_interpolator=str(cfg.preprocess.image_interpolator),
        mask_interpolator=str(cfg.preprocess.mask_interpolator),
        output_image_extension=str(cfg.preprocess.output_image_extension),
        overwrite_existing=bool(cfg.preprocess.overwrite_existing),
    )

    manifest_paths: dict[str, str] = {}
    all_results = []

    for cohort_name in selected_cohorts:
        cohort_cfg = cfg.data.cohorts[cohort_name]
        records = read_ct_manifest(
            manifest_path=resolve_path(cohort_cfg.manifest_path, paths.repo_root),
            repo_root=paths.repo_root,
        )
        processed_records, results = preprocess_ct_cohort(
            records=records,
            cohort=cohort_name,
            spec=spec,
            output_root=preprocess_root,
            repo_root=paths.repo_root,
        )
        manifest_path = preprocess_root / "manifests" / f"{cohort_name}.csv"
        manifest_paths[cohort_name] = manifest_path.as_posix()
        all_results.extend(results)

        LOGGER.info(
            "Preprocessed %d %s records into %s",
            len(processed_records),
            cohort_name,
            preprocess_root / cohort_name,
        )

    report_paths = write_preprocess_summary(
        results=all_results,
        output_dir=output_dir,
        json_indent=JSON_INDENT,
    )
    artifact_path = output_dir / "preprocess_artifacts.json"
    artifact_path.write_text(
        json.dumps(
            {
                "preprocess_root": preprocess_root.as_posix(),
                "selected_cohorts": selected_cohorts,
                "manifest_paths": manifest_paths,
                "report_paths": {name: path.as_posix() for name, path in report_paths.items()},
            },
            indent=JSON_INDENT,
        ),
        encoding="utf-8",
    )

    LOGGER.info("Preprocessed %d records total.", len(all_results))
    for cohort_name, manifest_path in manifest_paths.items():
        LOGGER.info("%s manifest: %s", cohort_name, manifest_path)
    for report_name, report_path in report_paths.items():
        LOGGER.info("%s: %s", report_name, report_path)
    LOGGER.info("preprocess_artifacts_json: %s", artifact_path)


if __name__ == "__main__":
    main()
