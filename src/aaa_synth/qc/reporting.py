"""Structured report generation for validation runs."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import asdict, fields
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from aaa_synth.qc.validation import ValidationRecord
from aaa_synth.utils.paths import ensure_directory


def write_validation_reports(
    records: list[ValidationRecord],
    output_dir: str | Path,
    json_indent: int = 2,
) -> dict[str, Path]:
    """Write detailed and summary validation reports."""

    output_root = ensure_directory(output_dir)
    csv_path = output_root / "validation_records.csv"
    json_path = output_root / "validation_records.json"
    validation_summary_path = output_root / "validation_summary.json"
    dataset_summary_path = output_root / "dataset_summary.json"
    broken_files_path = output_root / "broken_files.json"

    _write_records_csv(csv_path, records)
    json_path.write_text(
        json.dumps([_record_to_json_dict(record) for record in records], indent=json_indent),
        encoding="utf-8",
    )

    validation_summary = build_validation_summary(records)
    dataset_summary = build_dataset_summary(records)
    broken_files = sorted({path for record in records for path in _broken_paths(record)})

    validation_summary_path.write_text(
        json.dumps(validation_summary, indent=json_indent), encoding="utf-8"
    )
    dataset_summary_path.write_text(
        json.dumps(dataset_summary, indent=json_indent), encoding="utf-8"
    )
    broken_files_path.write_text(json.dumps(broken_files, indent=json_indent), encoding="utf-8")

    return {
        "validation_records_csv": csv_path,
        "validation_records_json": json_path,
        "validation_summary_json": validation_summary_path,
        "dataset_summary_json": dataset_summary_path,
        "broken_files_json": broken_files_path,
    }


def build_validation_summary(records: list[ValidationRecord]) -> dict[str, object]:
    """Aggregate validation status and issue counts."""

    status_counts = Counter(record.status for record in records)
    source_type_counts = Counter(record.source_type for record in records)
    cohort_counts = Counter(record.cohort for record in records)
    cohort_status_counts: dict[str, Counter[str]] = defaultdict(Counter)

    for record in records:
        cohort_status_counts[record.cohort][record.status] += 1

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "record_count": len(records),
        "status_counts": dict(status_counts),
        "source_type_counts": dict(source_type_counts),
        "cohort_counts": dict(cohort_counts),
        "cohort_status_counts": {
            cohort: dict(counter) for cohort, counter in sorted(cohort_status_counts.items())
        },
        "error_count": sum(len(record.errors) for record in records),
        "warning_count": sum(len(record.warnings) for record in records),
    }


def build_dataset_summary(records: list[ValidationRecord]) -> dict[str, object]:
    """Aggregate descriptive dataset metadata."""

    orientation_counts: dict[str, Counter[str]] = defaultdict(Counter)
    spacing_counts: dict[str, Counter[str]] = defaultdict(Counter)
    size_counts: dict[str, Counter[str]] = defaultdict(Counter)
    mesh_watertight_counts = Counter()
    mesh_vertex_counts: list[int] = []
    mesh_face_counts: list[int] = []

    for record in records:
        if record.source_type == "ct" and record.image_readable:
            if record.image_orientation:
                orientation_counts[record.cohort][record.image_orientation] += 1
            if record.image_spacing_xyz:
                spacing_counts[record.cohort][_format_triplet(record.image_spacing_xyz)] += 1
            if record.image_size_xyz:
                size_counts[record.cohort][_format_triplet(record.image_size_xyz)] += 1

        if record.source_type == "mesh" and record.mesh_readable:
            mesh_watertight_counts[str(record.mesh_watertight).lower()] += 1
            if record.mesh_vertex_count is not None:
                mesh_vertex_counts.append(record.mesh_vertex_count)
            if record.mesh_face_count is not None:
                mesh_face_counts.append(record.mesh_face_count)

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "ct_orientations": {key: dict(value) for key, value in sorted(orientation_counts.items())},
        "ct_spacings": {key: dict(value) for key, value in sorted(spacing_counts.items())},
        "ct_sizes": {key: dict(value) for key, value in sorted(size_counts.items())},
        "mesh_watertight_counts": dict(mesh_watertight_counts),
        "mesh_vertex_count_summary": _numeric_summary(mesh_vertex_counts),
        "mesh_face_count_summary": _numeric_summary(mesh_face_counts),
    }


def _write_records_csv(path: Path, records: list[ValidationRecord]) -> None:
    fieldnames = [item.name for item in fields(ValidationRecord)]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(_record_to_csv_row(record))


def _record_to_json_dict(record: ValidationRecord) -> dict[str, object]:
    payload = asdict(record)
    payload["primary_path"] = record.primary_path.as_posix()
    payload["secondary_path"] = record.secondary_path.as_posix() if record.secondary_path else None
    return payload


def _record_to_csv_row(record: ValidationRecord) -> dict[str, str]:
    json_payload = _record_to_json_dict(record)
    return {key: _csv_format(value) for key, value in json_payload.items()}


def _csv_format(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(str(item) for item in value)
    if isinstance(value, tuple):
        return _format_triplet(value)
    return str(value)


def _format_triplet(values: tuple[object, ...]) -> str:
    return "x".join(str(value) for value in values)


def _numeric_summary(values: list[int]) -> dict[str, float | int] | None:
    if not values:
        return None
    return {
        "count": len(values),
        "min": float(min(values)),
        "max": float(max(values)),
        "mean": float(mean(values)),
    }


def _broken_paths(record: ValidationRecord) -> list[str]:
    broken_paths: list[str] = []

    if record.source_type == "ct":
        if record.image_exists is False or record.image_readable is False:
            broken_paths.append(record.primary_path.as_posix())
        if record.secondary_path is not None and (
            record.mask_exists is False or record.mask_readable is False
        ):
            broken_paths.append(record.secondary_path.as_posix())
        return broken_paths

    if record.source_type == "mesh":
        if record.mesh_exists is False or record.mesh_readable is False:
            broken_paths.append(record.primary_path.as_posix())
        return broken_paths

    return broken_paths
