"""Dataset validation for CT volumes, labels, and meshes."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from aaa_synth.data.manifests import CTManifestRecord, MeshManifestRecord
from aaa_synth.io.images import VolumeInfo, image_to_array, load_volume_info, read_mask
from aaa_synth.io.meshes import MeshInfo, load_mesh_info


@dataclass(slots=True)
class ValidationRecord:
    """Structured validation result for one manifest record."""

    record_id: str
    cohort: str
    source_type: str
    primary_path: Path
    secondary_path: Path | None = None
    status: str = "ok"
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    image_exists: bool | None = None
    image_readable: bool | None = None
    image_size_xyz: tuple[int, ...] | None = None
    image_spacing_xyz: tuple[float, ...] | None = None
    image_orientation: str | None = None
    image_pixel_type: str | None = None
    mask_exists: bool | None = None
    mask_readable: bool | None = None
    mask_size_xyz: tuple[int, ...] | None = None
    mask_spacing_xyz: tuple[float, ...] | None = None
    mask_orientation: str | None = None
    mesh_exists: bool | None = None
    mesh_readable: bool | None = None
    mesh_vertex_count: int | None = None
    mesh_face_count: int | None = None
    mesh_watertight: bool | None = None
    mesh_volume: float | None = None

    def add_error(self, message: str) -> None:
        self.errors.append(message)
        self.status = "error"

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)
        if self.status != "error":
            self.status = "warning"


def validate_ct_records(
    records: Iterable[CTManifestRecord],
    label_required: bool,
) -> list[ValidationRecord]:
    """Validate CT records and optional paired labels."""

    return [validate_ct_record(record, label_required=label_required) for record in records]


def validate_mesh_records(records: Iterable[MeshManifestRecord]) -> list[ValidationRecord]:
    """Validate STL mesh records."""

    return [validate_mesh_record(record) for record in records]


def validate_ct_record(record: CTManifestRecord, label_required: bool) -> ValidationRecord:
    """Validate one CT manifest record."""

    result = ValidationRecord(
        record_id=record.record_id,
        cohort=record.cohort,
        source_type="ct",
        primary_path=record.image_path,
        secondary_path=record.mask_path,
    )

    result.image_exists = record.image_path.exists()
    if not result.image_exists:
        result.add_error(f"Image file does not exist: {record.image_path}")
        return result

    image_info = _load_volume(record.image_path, result, prefix="image")
    if image_info is None:
        return result

    if record.mask_path is None:
        if label_required:
            result.add_error("Mask path is required for this cohort but missing from the manifest.")
        return result

    result.mask_exists = record.mask_path.exists()
    if not result.mask_exists:
        result.add_error(f"Mask file does not exist: {record.mask_path}")
        return result

    mask_info = _load_volume(record.mask_path, result, prefix="mask")
    if mask_info is None:
        return result

    for issue in _compare_volume_geometries(image_info, mask_info):
        result.add_error(issue)

    _validate_mask_content(record, result)

    return result


def validate_mesh_record(record: MeshManifestRecord) -> ValidationRecord:
    """Validate one mesh manifest record."""

    result = ValidationRecord(
        record_id=record.record_id,
        cohort=record.cohort,
        source_type="mesh",
        primary_path=record.mesh_path,
    )

    result.mesh_exists = record.mesh_path.exists()
    if not result.mesh_exists:
        result.add_error(f"Mesh file does not exist: {record.mesh_path}")
        return result

    mesh_info = _load_mesh(record.mesh_path, result)
    if mesh_info is None:
        return result

    if mesh_info.vertex_count <= 0 or mesh_info.face_count <= 0:
        result.add_error("Mesh contains no vertices or faces.")

    if any(extent <= 0.0 for extent in mesh_info.extents_xyz):
        result.add_error("Mesh extents are degenerate.")

    if not mesh_info.is_watertight:
        result.add_warning("Mesh is not watertight.")

    return result


def _load_volume(path: Path, result: ValidationRecord, prefix: str) -> VolumeInfo | None:
    try:
        info = load_volume_info(path)
    except Exception as error:
        result.add_error(f"Failed to read {prefix}: {error}")
        _set_volume_readable(result, prefix, readable=False)
        return None

    _set_volume_info(result, prefix, info)

    if info.dimension != 3:
        result.add_error(f"{prefix.capitalize()} is not 3D: dimension={info.dimension}")
        return None

    if any(spacing <= 0.0 for spacing in info.spacing_xyz):
        result.add_error(f"{prefix.capitalize()} has non-positive spacing: {info.spacing_xyz}")

    return info


def _load_mesh(path: Path, result: ValidationRecord) -> MeshInfo | None:
    try:
        info = load_mesh_info(path)
    except Exception as error:
        result.add_error(f"Failed to read mesh: {error}")
        result.mesh_readable = False
        return None

    result.mesh_readable = True
    result.mesh_vertex_count = info.vertex_count
    result.mesh_face_count = info.face_count
    result.mesh_watertight = info.is_watertight
    result.mesh_volume = info.volume
    return info


def _set_volume_readable(result: ValidationRecord, prefix: str, readable: bool) -> None:
    if prefix == "image":
        result.image_readable = readable
        return
    if prefix == "mask":
        result.mask_readable = readable
        return
    raise ValueError(f"Unsupported volume prefix '{prefix}'.")


def _set_volume_info(result: ValidationRecord, prefix: str, info: VolumeInfo) -> None:
    if prefix == "image":
        result.image_readable = True
        result.image_size_xyz = info.size_xyz
        result.image_spacing_xyz = info.spacing_xyz
        result.image_orientation = info.orientation
        result.image_pixel_type = info.pixel_type
        return
    if prefix == "mask":
        result.mask_readable = True
        result.mask_size_xyz = info.size_xyz
        result.mask_spacing_xyz = info.spacing_xyz
        result.mask_orientation = info.orientation
        return
    raise ValueError(f"Unsupported volume prefix '{prefix}'.")


def _validate_mask_content(record: CTManifestRecord, result: ValidationRecord) -> None:
    if record.cohort != "aaa_ct":
        return

    try:
        mask = read_mask(record.mask_path)
    except Exception as error:
        result.add_error(f"Failed to read mask values: {error}")
        result.mask_readable = False
        return

    mask_array = image_to_array(mask)
    foreground_voxels = int(np.count_nonzero(mask_array))
    if foreground_voxels == 0:
        result.add_error("Mask is empty: contains no non-zero voxels.")
        return

    unique_values = np.unique(mask_array)
    if np.any(unique_values < 0):
        result.add_error("Mask contains negative label values; expected a binary-style sac mask.")
        return

    if not _is_binary_style_mask(unique_values):
        result.add_warning(
            "Mask contains values outside {0, 1}; expected a binary-style sac mask. "
            f"Observed values: {_format_unique_values(unique_values)}"
        )


def _compare_volume_geometries(image: VolumeInfo, mask: VolumeInfo) -> list[str]:
    issues: list[str] = []

    if image.size_xyz != mask.size_xyz:
        issues.append(f"Image and mask size mismatch: image={image.size_xyz}, mask={mask.size_xyz}")

    if not _triplets_close(image.spacing_xyz, mask.spacing_xyz):
        issues.append(
            f"Image and mask spacing mismatch: image={image.spacing_xyz}, mask={mask.spacing_xyz}"
        )

    if not _triplets_close(image.origin_xyz, mask.origin_xyz):
        issues.append(
            f"Image and mask origin mismatch: image={image.origin_xyz}, mask={mask.origin_xyz}"
        )

    if not _vectors_close(image.direction, mask.direction):
        issues.append("Image and mask direction matrices do not match.")

    return issues


def _triplets_close(left: tuple[float, ...], right: tuple[float, ...], atol: float = 1e-5) -> bool:
    return all(math.isclose(a, b, abs_tol=atol) for a, b in zip(left, right, strict=True))


def _vectors_close(left: tuple[float, ...], right: tuple[float, ...], atol: float = 1e-5) -> bool:
    return all(math.isclose(a, b, abs_tol=atol) for a, b in zip(left, right, strict=True))


def _is_binary_style_mask(values: np.ndarray) -> bool:
    return bool(np.all(np.isclose(values, 0.0, atol=1e-6) | np.isclose(values, 1.0, atol=1e-6)))


def _format_unique_values(values: np.ndarray, limit: int = 8) -> str:
    formatted = [str(values[index].item()) for index in range(min(len(values), limit))]
    if len(values) > limit:
        formatted.append("...")
    return ", ".join(formatted)
