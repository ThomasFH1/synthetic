"""Helpers for initializing script runtime state."""

from __future__ import annotations

from pathlib import Path

from hydra.core.hydra_config import HydraConfig
from omegaconf import DictConfig, OmegaConf

from aaa_synth.utils.logging import configure_logging
from aaa_synth.utils.paths import ProjectPaths, ensure_directory
from aaa_synth.utils.seed import seed_everything


def initialize_runtime(cfg: DictConfig) -> ProjectPaths:
    """Configure logging and seeding, then resolve project paths."""

    configure_logging(str(cfg.logging.level))
    seed_everything(int(cfg.seed))
    paths = ProjectPaths.from_mapping(OmegaConf.to_container(cfg.paths, resolve=True))
    ensure_directory(paths.output_root)
    return paths


def get_hydra_output_dir(fallback: Path | None = None) -> Path:
    """Return the current Hydra output directory or a caller-provided fallback."""

    if HydraConfig.initialized():
        return Path(HydraConfig.get().runtime.output_dir).resolve()

    if fallback is None:
        raise RuntimeError("Hydra output directory is unavailable and no fallback was provided.")

    return fallback.resolve()


def write_resolved_config(
    cfg: DictConfig,
    output_dir: Path,
    filename: str = "resolved_config.yaml",
) -> Path:
    """Persist the resolved runtime config for reproducibility."""

    ensure_directory(output_dir)
    output_path = output_dir / filename
    output_path.write_text(OmegaConf.to_yaml(cfg, resolve=True), encoding="utf-8")
    return output_path
