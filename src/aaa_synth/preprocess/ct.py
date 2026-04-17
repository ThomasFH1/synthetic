"""Baseline CT preprocessing for active healthy and AAA cohorts."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from aaa_synth.data.manifests import CTManifestRecord, write_ct_manifest
from aaa_synth.io.images import load_volume_info, read_image, read_mask
from aaa_synth.utils.paths import ensure_directory


@dataclass(frozen=True, slots=True)
class CTPreprocessSpec:
    """Configurable preprocessing settings for CT volumes and optional masks."""

    target_orientation: str
    target_spacing_mm: tuple[float, float, float]
    resample_to_target_spacing: bool
    intensity_clip_hu: tuple[float, float]
    apply_intensity_clip: bool
    image_interpolator: str
    mask_interpolator: str
    output_image_extension: str
    overwrite_existing: bool


@dataclass(frozen=True, slots=True)
class CTPreprocessResult:
    """Per-record preprocessing result used for reporting and downstream manifests."""

    record_id: str
    cohort: str
    image_input_path: str
    image_requested_output_path: str
    image_output_path: str
    mask_input_path: str | None
    mask_requested_output_path: str | None
    mask_output_path: str | None
    image_original_orientation: str
    image_output_orientation: str
    image_original_spacing_xyz: tuple[float, ...]
    image_output_spacing_xyz: tuple[float, ...]
    image_original_size_xyz: tuple[int, ...]
    image_output_size_xyz: tuple[int, ...]
    image_written: bool
    image_reused: bool
    mask_written: bool
    mask_reused: bool


@dataclass(frozen=True, slots=True)
class _PreparedOutput:
    requested_path: Path
    output_path: Path
    written: bool
    reused: bool


@dataclass(frozen=True, slots=True)
class _CohortLayout:
    image_subdir: str
    label_subdir: str
    label_suffix: str


COHORT_LAYOUTS = {
    "aaa_ct": _CohortLayout(
        image_subdir="images",
        label_subdir="labels",
        label_suffix="_sac",
    ),
    "healthy_ct": _CohortLayout(
        image_subdir="images",
        label_subdir="labels_optional",
        label_suffix="_label",
    ),
}


def preprocess_ct_cohort(
    records: Iterable[CTManifestRecord],
    cohort: str,
    spec: CTPreprocessSpec,
    output_root: str | Path,
    repo_root: str | Path,
) -> tuple[list[CTManifestRecord], list[CTPreprocessResult]]:
    """Preprocess all CT records for one cohort and return a new manifest plus metadata."""

    root = ensure_directory(output_root)
    cohort_layout = _cohort_layout(cohort)
    cohort_root = ensure_directory(root / cohort)
    images_root = ensure_directory(cohort_root / cohort_layout.image_subdir)
    labels_root = ensure_directory(cohort_root / cohort_layout.label_subdir)

    processed_records: list[CTManifestRecord] = []
    results: list[CTPreprocessResult] = []

    for record in records:
        processed_record, result = preprocess_ct_record(
            record=record,
            cohort=cohort,
            spec=spec,
            images_root=images_root,
            labels_root=labels_root,
        )
        processed_records.append(processed_record)
        results.append(result)

    manifest_root = ensure_directory(root / "manifests")
    write_ct_manifest(manifest_root / f"{cohort}.csv", processed_records, repo_root)

    return processed_records, results


def preprocess_ct_record(
    record: CTManifestRecord,
    cohort: str,
    spec: CTPreprocessSpec,
    images_root: Path,
    labels_root: Path,
) -> tuple[CTManifestRecord, CTPreprocessResult]:
    """Preprocess one CT record and its optional mask."""

    sitk = _require_simpleitk()
    cohort_layout = _cohort_layout(cohort)
    image = read_image(record.image_path)
    image = reorient_image(image, spec.target_orientation)

    if spec.resample_to_target_spacing:
        image = resample_image(
            image=image,
            target_spacing_mm=spec.target_spacing_mm,
            interpolator=spec.image_interpolator,
        )

    if spec.apply_intensity_clip:
        clamp_filter = sitk.ClampImageFilter()
        clamp_filter.SetLowerBound(float(spec.intensity_clip_hu[0]))
        clamp_filter.SetUpperBound(float(spec.intensity_clip_hu[1]))
        image = clamp_filter.Execute(image)

    image_requested_output_path = (
        images_root / f"{record.record_id}{_normalize_extension(spec.output_image_extension)}"
    )
    image_output = _prepare_output(
        image=image,
        requested_path=image_requested_output_path,
        overwrite_existing=spec.overwrite_existing,
    )

    mask_requested_output_path: Path | None = None
    mask_output: _PreparedOutput | None = None
    if record.mask_path is not None:
        mask = read_mask(record.mask_path)
        mask = reorient_image(mask, spec.target_orientation)
        if spec.resample_to_target_spacing:
            mask = resample_image(
                image=mask,
                target_spacing_mm=spec.target_spacing_mm,
                interpolator=spec.mask_interpolator,
                default_value=0,
            )
        mask_requested_output_path = labels_root / (
            f"{record.record_id}{cohort_layout.label_suffix}"
            f"{_normalize_extension(spec.output_image_extension)}"
        )
        mask_output = _prepare_output(
            image=mask,
            requested_path=mask_requested_output_path,
            overwrite_existing=spec.overwrite_existing,
        )

    image_output_info = load_volume_info(image_output.output_path)
    image_input_info = load_volume_info(record.image_path)

    processed_record = CTManifestRecord(
        record_id=record.record_id,
        cohort=record.cohort,
        image_path=image_output.output_path.absolute(),
        mask_path=mask_output.output_path.absolute() if mask_output else None,
        extras=record.extras,
    )
    result = CTPreprocessResult(
        record_id=record.record_id,
        cohort=record.cohort,
        image_input_path=record.image_path.as_posix(),
        image_requested_output_path=image_output.requested_path.as_posix(),
        image_output_path=image_output.output_path.as_posix(),
        mask_input_path=record.mask_path.as_posix() if record.mask_path else None,
        mask_requested_output_path=(
            mask_requested_output_path.as_posix() if mask_requested_output_path else None
        ),
        mask_output_path=mask_output.output_path.as_posix() if mask_output else None,
        image_original_orientation=image_input_info.orientation,
        image_output_orientation=image_output_info.orientation,
        image_original_spacing_xyz=image_input_info.spacing_xyz,
        image_output_spacing_xyz=image_output_info.spacing_xyz,
        image_original_size_xyz=image_input_info.size_xyz,
        image_output_size_xyz=image_output_info.size_xyz,
        image_written=image_output.written,
        image_reused=image_output.reused,
        mask_written=mask_output.written if mask_output else False,
        mask_reused=mask_output.reused if mask_output else False,
    )
    return processed_record, result


def write_preprocess_summary(
    results: list[CTPreprocessResult],
    output_dir: str | Path,
    json_indent: int = 2,
) -> dict[str, Path]:
    """Write per-record preprocessing metadata and a compact summary."""

    output_root = ensure_directory(output_dir)
    json_path = output_root / "preprocess_records.json"
    summary_path = output_root / "preprocess_summary.json"

    payload = [asdict(result) for result in results]
    json_path.write_text(json.dumps(payload, indent=json_indent), encoding="utf-8")

    summary = build_preprocess_summary(results)
    summary_path.write_text(json.dumps(summary, indent=json_indent), encoding="utf-8")

    return {
        "preprocess_records_json": json_path,
        "preprocess_summary_json": summary_path,
    }


def build_preprocess_summary(results: list[CTPreprocessResult]) -> dict[str, object]:
    """Aggregate compact preprocessing metadata for one run."""

    return {
        "record_count": len(results),
        "cohort_counts": _count_by_attr(results, "cohort"),
        "image_written_count": sum(1 for result in results if result.image_written),
        "image_reused_count": sum(1 for result in results if result.image_reused),
        "mask_written_count": sum(1 for result in results if result.mask_written),
        "mask_reused_count": sum(1 for result in results if result.mask_reused),
        "image_alternate_output_count": sum(
            1
            for result in results
            if result.image_requested_output_path != result.image_output_path
        ),
        "mask_alternate_output_count": sum(
            1
            for result in results
            if result.mask_requested_output_path is not None
            and result.mask_requested_output_path != result.mask_output_path
        ),
        "output_orientation_counts": _count_by_attr(results, "image_output_orientation"),
        "output_spacing_counts": _count_by_attr(
            results,
            "image_output_spacing_xyz",
            formatter=_format_triplet,
        ),
    }


def reorient_image(image: Any, target_orientation: str) -> Any:
    """Reorient a SimpleITK image to the requested anatomical orientation."""

    sitk = _require_simpleitk()
    orienter = sitk.DICOMOrientImageFilter()
    orienter.SetDesiredCoordinateOrientation(target_orientation)
    return orienter.Execute(image)


def resample_image(
    image: Any,
    target_spacing_mm: tuple[float, float, float],
    interpolator: str,
    default_value: float | int | None = None,
) -> Any:
    """Resample a 3D image to a target spacing while preserving physical extent."""

    sitk = _require_simpleitk()
    current_spacing = tuple(float(value) for value in image.GetSpacing())
    current_size = tuple(int(value) for value in image.GetSize())

    if len(current_spacing) != 3 or len(current_size) != 3:
        raise ValueError(
            "CT preprocessing only supports 3D images. "
            f"Received size={current_size}, spacing={current_spacing}."
        )

    if current_spacing == tuple(float(value) for value in target_spacing_mm):
        return image

    target_size = tuple(
        max(1, int(round(size * spacing / target)))
        for size, spacing, target in zip(
            current_size, current_spacing, target_spacing_mm, strict=True
        )
    )
    if default_value is None:
        default_value = float(sitk.GetArrayViewFromImage(image).min())
    pixel_id = image.GetPixelIDValue()

    return sitk.Resample(
        image,
        target_size,
        sitk.Transform(),
        _resolve_interpolator(interpolator),
        image.GetOrigin(),
        target_spacing_mm,
        image.GetDirection(),
        default_value,
        pixel_id,
    )


def _prepare_output(image: Any, requested_path: Path, overwrite_existing: bool) -> _PreparedOutput:
    """Write or reuse a preprocessed artifact and record what happened."""

    if overwrite_existing or not requested_path.exists():
        _write_image(image, requested_path)
        return _PreparedOutput(
            requested_path=requested_path,
            output_path=requested_path,
            written=True,
            reused=False,
        )

    if _existing_output_matches(image, requested_path):
        return _PreparedOutput(
            requested_path=requested_path,
            output_path=requested_path,
            written=False,
            reused=True,
        )

    raise RuntimeError(
        "Preprocessing output already exists but does not match the newly computed artifact: "
        f"{requested_path}. Re-run with overwrite_existing=true to replace the stale output."
    )


def _write_image(image: Any, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sitk = _require_simpleitk()
    sitk.WriteImage(image, str(output_path), useCompression=True)


def _existing_output_matches(expected_image: Any, output_path: Path) -> bool:
    try:
        existing_image = read_image(output_path)
    except Exception:
        return False

    if expected_image.GetDimension() != existing_image.GetDimension():
        return False
    if tuple(int(value) for value in expected_image.GetSize()) != tuple(
        int(value) for value in existing_image.GetSize()
    ):
        return False
    if not _tuples_close(expected_image.GetSpacing(), existing_image.GetSpacing()):
        return False
    if not _tuples_close(expected_image.GetOrigin(), existing_image.GetOrigin()):
        return False
    if not _tuples_close(expected_image.GetDirection(), existing_image.GetDirection()):
        return False
    if int(expected_image.GetPixelIDValue()) != int(existing_image.GetPixelIDValue()):
        return False

    sitk = _require_simpleitk()
    expected_array = sitk.GetArrayViewFromImage(expected_image)
    existing_array = sitk.GetArrayViewFromImage(existing_image)
    if expected_array.shape != existing_array.shape:
        return False

    if np.issubdtype(expected_array.dtype, np.floating) or np.issubdtype(
        existing_array.dtype, np.floating
    ):
        return bool(np.allclose(expected_array, existing_array, atol=1e-6))

    return bool(np.array_equal(expected_array, existing_array))


def _tuples_close(left: Iterable[float], right: Iterable[float], atol: float = 1e-6) -> bool:
    left_values = tuple(float(value) for value in left)
    right_values = tuple(float(value) for value in right)
    if len(left_values) != len(right_values):
        return False
    return all(
        math.isclose(left_value, right_value, abs_tol=atol)
        for left_value, right_value in zip(left_values, right_values, strict=True)
    )


def _resolve_interpolator(interpolator: str) -> int:
    sitk = _require_simpleitk()
    mapping = {
        "nearest": sitk.sitkNearestNeighbor,
        "linear": sitk.sitkLinear,
        "bspline": sitk.sitkBSpline,
    }
    try:
        return int(mapping[interpolator])
    except KeyError as error:
        raise ValueError(
            f"Unsupported interpolator '{interpolator}'. Allowed: {sorted(mapping)}"
        ) from error


def _normalize_extension(extension: str) -> str:
    if extension.startswith("."):
        return extension
    return f".{extension}"


def _cohort_layout(cohort: str) -> _CohortLayout:
    try:
        return COHORT_LAYOUTS[cohort]
    except KeyError as error:
        raise ValueError(
            f"Unsupported CT cohort '{cohort}'. Expected one of {sorted(COHORT_LAYOUTS)}."
        ) from error


def _count_by_attr(
    results: list[CTPreprocessResult],
    key: str,
    formatter: Callable[[object], str] = str,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for result in results:
        value = getattr(result, key)
        key_value = formatter(value)
        counts[key_value] = counts.get(key_value, 0) + 1
    return counts


def _format_triplet(values: object) -> str:
    if not isinstance(values, tuple):
        return str(values)
    return "x".join(str(value) for value in values)


def _require_simpleitk() -> Any:
    try:
        import SimpleITK as sitk
    except ImportError as error:  # pragma: no cover - depends on environment
        raise ImportError(
            "SimpleITK is required for CT preprocessing. Install project dependencies first."
        ) from error
    return sitk
