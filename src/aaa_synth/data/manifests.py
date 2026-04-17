"""Manifest schemas and CSV helpers."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from aaa_synth.utils.paths import make_relative_to, resolve_path


class ManifestError(RuntimeError):
    """Raised when a manifest file is malformed."""


@dataclass(frozen=True, slots=True)
class CTManifestRecord:
    """Manifest entry for a CT image and optional label."""

    record_id: str
    cohort: str
    image_path: Path
    mask_path: Path | None = None
    extras: dict[str, str] = field(default_factory=dict)

    def to_row(self, repo_root: Path) -> dict[str, str]:
        row = {
            "record_id": self.record_id,
            "cohort": self.cohort,
            "image_path": make_relative_to(self.image_path, repo_root),
            "mask_path": make_relative_to(self.mask_path, repo_root) if self.mask_path else "",
        }
        row.update(self.extras)
        return row


@dataclass(frozen=True, slots=True)
class MeshManifestRecord:
    """Manifest entry for an AAA mesh prior."""

    record_id: str
    cohort: str
    mesh_path: Path
    extras: dict[str, str] = field(default_factory=dict)

    def to_row(self, repo_root: Path) -> dict[str, str]:
        row = {
            "record_id": self.record_id,
            "cohort": self.cohort,
            "mesh_path": make_relative_to(self.mesh_path, repo_root),
        }
        row.update(self.extras)
        return row


def read_ct_manifest(manifest_path: str | Path, repo_root: str | Path) -> list[CTManifestRecord]:
    """Read a CT manifest CSV."""

    rows = _read_manifest_rows(manifest_path, {"record_id", "cohort", "image_path"})
    records = [
        CTManifestRecord(
            record_id=row["record_id"],
            cohort=row["cohort"],
            image_path=resolve_path(row["image_path"], repo_root),
            mask_path=resolve_path(row["mask_path"], repo_root) if row.get("mask_path") else None,
            extras=_collect_extras(row, {"record_id", "cohort", "image_path", "mask_path"}),
        )
        for row in rows
    ]
    _ensure_unique_record_ids(records, Path(manifest_path))
    return records


def read_mesh_manifest(
    manifest_path: str | Path, repo_root: str | Path
) -> list[MeshManifestRecord]:
    """Read a mesh manifest CSV."""

    rows = _read_manifest_rows(manifest_path, {"record_id", "cohort", "mesh_path"})
    records = [
        MeshManifestRecord(
            record_id=row["record_id"],
            cohort=row["cohort"],
            mesh_path=resolve_path(row["mesh_path"], repo_root),
            extras=_collect_extras(row, {"record_id", "cohort", "mesh_path"}),
        )
        for row in rows
    ]
    _ensure_unique_record_ids(records, Path(manifest_path))
    return records


def write_ct_manifest(
    manifest_path: str | Path,
    records: Iterable[CTManifestRecord],
    repo_root: str | Path,
) -> Path:
    """Write a CT manifest CSV."""

    rows = [record.to_row(Path(repo_root)) for record in records]
    fieldnames = _ordered_fieldnames(rows, ["record_id", "cohort", "image_path", "mask_path"])
    return _write_manifest_rows(manifest_path, rows, fieldnames)


def write_mesh_manifest(
    manifest_path: str | Path,
    records: Iterable[MeshManifestRecord],
    repo_root: str | Path,
) -> Path:
    """Write a mesh manifest CSV."""

    rows = [record.to_row(Path(repo_root)) for record in records]
    fieldnames = _ordered_fieldnames(rows, ["record_id", "cohort", "mesh_path"])
    return _write_manifest_rows(manifest_path, rows, fieldnames)


def _read_manifest_rows(
    manifest_path: str | Path, required_columns: set[str]
) -> list[dict[str, str]]:
    manifest = Path(manifest_path)
    if not manifest.exists():
        raise ManifestError(f"Manifest file does not exist: {manifest}")
    if not manifest.is_file():
        raise ManifestError(f"Manifest path is not a file: {manifest}")

    try:
        with manifest.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ManifestError(f"Manifest file is missing a header row: {manifest}")

            reader.fieldnames = _normalize_fieldnames(reader.fieldnames, manifest)
            missing_columns = required_columns.difference(reader.fieldnames)
            if missing_columns:
                raise ManifestError(
                    f"Manifest {manifest} is missing required columns: {sorted(missing_columns)}"
                )

            rows: list[dict[str, str]] = []
            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    raise ManifestError(
                        f"Manifest {manifest} row {row_number} has more values than header "
                        "columns"
                    )

                cleaned = {key: (value or "").strip() for key, value in row.items()}
                missing_values = sorted(
                    column for column in required_columns if not cleaned.get(column)
                )
                if missing_values:
                    raise ManifestError(
                        f"Manifest {manifest} row {row_number} is missing required values for "
                        f"columns: {missing_values}"
                    )
                rows.append(cleaned)
            return rows
    except csv.Error as exc:
        raise ManifestError(f"Manifest {manifest} could not be parsed: {exc}") from exc


def _write_manifest_rows(
    manifest_path: str | Path,
    rows: list[dict[str, str]],
    fieldnames: list[str],
) -> Path:
    manifest = Path(manifest_path).resolve()
    manifest.parent.mkdir(parents=True, exist_ok=True)

    with manifest.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    return manifest


def _ordered_fieldnames(rows: list[dict[str, str]], base_columns: list[str]) -> list[str]:
    extra_columns = sorted({key for row in rows for key in row if key not in set(base_columns)})
    return [*base_columns, *extra_columns]


def _collect_extras(row: dict[str, str], known_columns: set[str]) -> dict[str, str]:
    return {key: value for key, value in row.items() if key not in known_columns and value}


def _normalize_fieldnames(fieldnames: Sequence[str | None], manifest: Path) -> list[str]:
    normalized_fieldnames = [(fieldname or "").strip() for fieldname in fieldnames]
    blank_positions = [
        index + 1 for index, fieldname in enumerate(normalized_fieldnames) if not fieldname
    ]
    if blank_positions:
        raise ManifestError(
            f"Manifest {manifest} has blank header columns at positions: {blank_positions}"
        )

    duplicate_columns = sorted(_duplicates(normalized_fieldnames))
    if duplicate_columns:
        raise ManifestError(
            f"Manifest {manifest} has duplicate header columns: {duplicate_columns}"
        )

    return normalized_fieldnames


def _duplicates(values: Sequence[str]) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return duplicates


def _ensure_unique_record_ids(records: Iterable[object], manifest_path: Path) -> None:
    seen: set[str] = set()
    duplicates: set[str] = set()

    for record in records:
        record_id = record.record_id
        if record_id in seen:
            duplicates.add(record_id)
        seen.add(record_id)

    if duplicates:
        raise ManifestError(
            f"Manifest {manifest_path} contains duplicate record IDs: {sorted(duplicates)}"
        )
