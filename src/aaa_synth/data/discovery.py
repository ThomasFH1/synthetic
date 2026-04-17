"""Dataset discovery for initial manifest creation."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from aaa_synth.data.manifests import CTManifestRecord, MeshManifestRecord


def discover_ct_records(
    images_dir: str | Path,
    labels_dir: str | Path,
    cohort: str,
    image_extensions: Sequence[str],
    label_suffixes: Sequence[str],
    label_required: bool = False,
) -> list[CTManifestRecord]:
    """Discover CT images and match labels by normalized file stem."""

    image_root = Path(images_dir)
    label_root = Path(labels_dir)
    image_paths = _discover_files(
        image_root,
        image_extensions,
        description=f"CT image directory for cohort '{cohort}'",
    )
    label_paths = _discover_files(
        label_root,
        image_extensions,
        description=f"CT label directory for cohort '{cohort}'",
        required=label_required,
    )
    label_lookup = _make_normalized_lookup(
        label_paths, relative_root=label_root, suffixes=label_suffixes
    )

    records: list[CTManifestRecord] = []
    seen_ids: set[str] = set()

    for image_path in image_paths:
        record_id = _relative_record_id(image_path, image_root)
        if record_id in seen_ids:
            raise ValueError(f"Duplicate CT record ID derived from filenames: {record_id}")
        seen_ids.add(record_id)

        records.append(
            CTManifestRecord(
                record_id=record_id,
                cohort=cohort,
                image_path=image_path.absolute(),
                mask_path=label_lookup.get(record_id),
            )
        )

    return records


def discover_mesh_records(
    meshes_dir: str | Path,
    cohort: str,
    mesh_extensions: Sequence[str],
    mesh_suffixes: Sequence[str],
) -> list[MeshManifestRecord]:
    """Discover mesh priors independently from CT scans."""

    mesh_root = Path(meshes_dir)
    mesh_paths = _discover_files(
        mesh_root,
        mesh_extensions,
        description=f"mesh directory for cohort '{cohort}'",
    )
    records: list[MeshManifestRecord] = []
    seen_ids: set[str] = set()

    for mesh_path in mesh_paths:
        record_id = _relative_record_id(mesh_path, mesh_root, suffixes=mesh_suffixes)
        if record_id in seen_ids:
            raise ValueError(f"Duplicate mesh record ID derived from filenames: {record_id}")
        seen_ids.add(record_id)
        records.append(
            MeshManifestRecord(
                record_id=record_id,
                cohort=cohort,
                mesh_path=mesh_path.absolute(),
            )
        )

    return records


def _discover_files(
    root: str | Path,
    extensions: Sequence[str],
    description: str,
    required: bool = True,
) -> list[Path]:
    directory = Path(root)
    if not _validate_directory(directory, description=description, required=required):
        return []

    normalized_extensions = tuple(extension.lower() for extension in extensions)
    files = [
        path
        for path in directory.rglob("*")
        if path.is_file() and path.name.lower().endswith(normalized_extensions)
    ]
    return sorted(files)


def _validate_directory(directory: Path, description: str, required: bool) -> bool:
    if directory.exists():
        if not directory.is_dir():
            raise NotADirectoryError(
                f"Expected {description}, found non-directory path: {directory}"
            )
        return True

    if required:
        raise FileNotFoundError(f"Missing required {description}: {directory}")

    return False


def _make_normalized_lookup(
    paths: Sequence[Path],
    relative_root: Path,
    suffixes: Sequence[str],
) -> dict[str, Path]:
    lookup: dict[str, Path] = {}
    for path in paths:
        record_id = _relative_record_id(path, relative_root, suffixes=suffixes)
        if record_id in lookup:
            raise ValueError(f"Duplicate normalized label ID derived from filenames: {record_id}")
        lookup[record_id] = path.absolute()
    return lookup


def _strip_double_extension(path: Path) -> str:
    name = path.name
    if name.endswith(".nii.gz"):
        return name[: -len(".nii.gz")]
    return path.stem


def _normalize_stem(stem: str) -> str:
    return stem.strip().replace(" ", "_")


def _strip_suffixes(stem: str, suffixes: Sequence[str]) -> str:
    for suffix in suffixes:
        if stem.endswith(suffix):
            return stem[: -len(suffix)]
    return stem


def _relative_record_id(
    path: Path,
    relative_root: Path,
    suffixes: Sequence[str] | None = None,
) -> str:
    relative_path = path.relative_to(relative_root)
    stem = "_".join(_record_id_parts(relative_path))
    normalized = _normalize_stem(stem)
    return _strip_suffixes(normalized, suffixes or ())


def _record_id_parts(relative_path: Path) -> list[str]:
    filename_stem = _strip_double_extension(Path(relative_path.name))
    raw_parts = [*relative_path.parts[:-1], filename_stem]
    return [part for part in (_normalize_stem(value) for value in raw_parts) if part]
