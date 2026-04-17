"""Helpers for project path resolution."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def resolve_path(path_like: str | Path, base_dir: str | Path) -> Path:
    """Resolve a path relative to `base_dir` when it is not already absolute."""

    candidate = Path(path_like)
    if candidate.is_absolute():
        return candidate.resolve()
    return (Path(base_dir) / candidate).resolve()


def make_relative_to(path: str | Path, base_dir: str | Path) -> str:
    """Return a POSIX relative path when possible, otherwise the original absolute path."""

    absolute_path = Path(path)
    if not absolute_path.is_absolute():
        absolute_path = (Path(base_dir) / absolute_path).absolute()
    else:
        absolute_path = absolute_path.absolute()

    base_path = Path(base_dir).absolute()
    try:
        return absolute_path.relative_to(base_path).as_posix()
    except ValueError:
        return absolute_path.as_posix()


def ensure_directory(path: str | Path) -> Path:
    """Create a directory if needed and return it as a resolved `Path`."""

    directory = Path(path).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


@dataclass(frozen=True, slots=True)
class ProjectPaths:
    """Resolved repository paths used across scripts."""

    repo_root: Path
    data_root: Path
    curation_root: Path
    manifests_root: Path
    raw_root: Path
    interim_root: Path
    processed_root: Path
    synthetic_root: Path
    output_root: Path

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> ProjectPaths:
        """Build a `ProjectPaths` object from a resolved config mapping."""

        repo_root = resolve_path(str(mapping["repo_root"]), Path.cwd())
        return cls(
            repo_root=repo_root,
            data_root=resolve_path(str(mapping["data_root"]), repo_root),
            curation_root=resolve_path(str(mapping["curation_root"]), repo_root),
            manifests_root=resolve_path(str(mapping["manifests_root"]), repo_root),
            raw_root=resolve_path(str(mapping["raw_root"]), repo_root),
            interim_root=resolve_path(str(mapping["interim_root"]), repo_root),
            processed_root=resolve_path(str(mapping["processed_root"]), repo_root),
            synthetic_root=resolve_path(str(mapping["synthetic_root"]), repo_root),
            output_root=resolve_path(str(mapping["output_root"]), repo_root),
        )
