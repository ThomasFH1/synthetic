"""STL mesh loading helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _require_trimesh() -> Any:
    try:
        import trimesh
    except ImportError as error:  # pragma: no cover - depends on environment
        raise ImportError(
            "trimesh is required for STL loading. Install project dependencies first."
        ) from error
    return trimesh


@dataclass(frozen=True, slots=True)
class MeshInfo:
    """Mesh metadata used for validation and reporting."""

    path: Path
    vertex_count: int
    face_count: int
    bounds_min_xyz: tuple[float, float, float]
    bounds_max_xyz: tuple[float, float, float]
    extents_xyz: tuple[float, float, float]
    is_watertight: bool
    volume: float | None


def read_mesh(path: str | Path) -> Any:
    """Read an STL mesh from disk without aggressive processing."""

    trimesh = _require_trimesh()
    loaded = trimesh.load(str(Path(path)), file_type="stl", force="mesh", process=False)

    if isinstance(loaded, trimesh.Scene):
        if not loaded.geometry:
            raise ValueError(f"Mesh scene is empty: {path}")
        loaded = trimesh.util.concatenate(tuple(loaded.geometry.values()))

    if not isinstance(loaded, trimesh.Trimesh):
        raise TypeError(f"Expected a mesh object for {path}, got {type(loaded).__name__}.")

    return loaded


def load_mesh_info(path: str | Path) -> MeshInfo:
    """Read only the metadata needed for validation."""

    mesh = read_mesh(path)
    bounds = mesh.bounds
    volume = float(mesh.volume) if mesh.is_volume else None

    return MeshInfo(
        path=Path(path).resolve(),
        vertex_count=int(len(mesh.vertices)),
        face_count=int(len(mesh.faces)),
        bounds_min_xyz=tuple(float(value) for value in bounds[0]),
        bounds_max_xyz=tuple(float(value) for value in bounds[1]),
        extents_xyz=tuple(float(value) for value in mesh.extents),
        is_watertight=bool(mesh.is_watertight),
        volume=volume,
    )
