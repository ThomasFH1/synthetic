import json
from pathlib import Path

import numpy as np
import pytest

from aaa_synth.data.manifests import CTManifestRecord, read_ct_manifest
from aaa_synth.io.images import image_to_array, load_volume_info, read_image, read_mask
from aaa_synth.preprocess import (
    CTPreprocessResult,
    CTPreprocessSpec,
    preprocess_ct_cohort,
    write_preprocess_summary,
)


def test_preprocess_ct_cohort_writes_interim_dataset_and_manifest(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    repo_root = tmp_path
    image_path = repo_root / "data/raw/aaa_ct/images/aaa_0001.nii.gz"
    mask_path = repo_root / "data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz"

    _write_image(
        sitk,
        image_path,
        array=np.linspace(-500, 500, num=6 * 7 * 8, dtype=np.float32).reshape(6, 7, 8),
        spacing=(2.0, 1.0, 1.0),
    )
    _write_image(
        sitk,
        mask_path,
        array=_binary_mask_array(shape=(6, 7, 8)),
        spacing=(2.0, 1.0, 1.0),
        pixel_id=sitk.sitkUInt8,
    )

    records = [
        CTManifestRecord(
            record_id="aaa_0001",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]
    spec = CTPreprocessSpec(
        target_orientation="RAS",
        target_spacing_mm=(1.0, 1.0, 1.0),
        resample_to_target_spacing=True,
        intensity_clip_hu=(-100.0, 100.0),
        apply_intensity_clip=True,
        image_interpolator="linear",
        mask_interpolator="nearest",
        output_image_extension=".nii.gz",
        overwrite_existing=True,
    )

    processed_records, results = preprocess_ct_cohort(
        records=records,
        cohort="aaa_ct",
        spec=spec,
        output_root=repo_root / "data/interim/ct_preprocessed",
        repo_root=repo_root,
    )

    assert len(processed_records) == 1
    assert len(results) == 1

    processed_image_path = repo_root / "data/interim/ct_preprocessed/aaa_ct/images/aaa_0001.nii.gz"
    processed_mask_path = (
        repo_root / "data/interim/ct_preprocessed/aaa_ct/labels/aaa_0001_sac.nii.gz"
    )
    manifest_path = repo_root / "data/interim/ct_preprocessed/manifests/aaa_ct.csv"

    assert processed_image_path.exists()
    assert processed_mask_path.exists()
    assert manifest_path.exists()

    image_info = load_volume_info(processed_image_path)
    assert image_info.orientation == "RAS"
    assert image_info.spacing_xyz == (1.0, 1.0, 1.0)

    image_array = image_to_array(read_image(processed_image_path))
    assert float(image_array.min()) >= -100.0
    assert float(image_array.max()) <= 100.0

    mask_array = image_to_array(read_mask(processed_mask_path))
    assert set(np.unique(mask_array).tolist()).issubset({0, 1})

    loaded_records = read_ct_manifest(manifest_path, repo_root=repo_root)
    assert loaded_records[0].image_path == processed_image_path.resolve()
    assert loaded_records[0].mask_path == processed_mask_path.resolve()
    assert results[0].image_requested_output_path == processed_image_path.as_posix()
    assert results[0].image_output_orientation == "RAS"
    assert results[0].image_written is True
    assert results[0].image_reused is False
    assert results[0].mask_written is True
    assert results[0].mask_reused is False


def test_preprocess_ct_cohort_reuses_matching_existing_outputs_without_rewriting(
    tmp_path: Path,
) -> None:
    sitk = pytest.importorskip("SimpleITK")

    repo_root = tmp_path
    image_path = repo_root / "data/raw/aaa_ct/images/aaa_0002.nii.gz"
    mask_path = repo_root / "data/raw/aaa_ct/labels/aaa_0002_sac.nii.gz"

    _write_image(
        sitk,
        image_path,
        array=np.linspace(-250, 250, num=6 * 7 * 8, dtype=np.float32).reshape(6, 7, 8),
        spacing=(2.0, 1.0, 1.0),
    )
    _write_image(
        sitk,
        mask_path,
        array=_binary_mask_array(shape=(6, 7, 8)),
        spacing=(2.0, 1.0, 1.0),
        pixel_id=sitk.sitkUInt8,
    )

    records = [
        CTManifestRecord(
            record_id="aaa_0002",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]
    output_root = repo_root / "data/interim/ct_preprocessed"

    preprocess_ct_cohort(
        records=records,
        cohort="aaa_ct",
        spec=_build_spec(overwrite_existing=True),
        output_root=output_root,
        repo_root=repo_root,
    )

    processed_records, results = preprocess_ct_cohort(
        records=records,
        cohort="aaa_ct",
        spec=_build_spec(overwrite_existing=False),
        output_root=output_root,
        repo_root=repo_root,
    )

    processed_image_path = output_root / "aaa_ct/images/aaa_0002.nii.gz"
    processed_mask_path = output_root / "aaa_ct/labels/aaa_0002_sac.nii.gz"

    assert processed_records[0].image_path == processed_image_path.resolve()
    assert processed_records[0].mask_path == processed_mask_path.resolve()
    assert results[0].image_requested_output_path == processed_image_path.as_posix()
    assert results[0].image_output_path == processed_image_path.as_posix()
    assert results[0].image_written is False
    assert results[0].image_reused is True
    assert results[0].mask_requested_output_path == processed_mask_path.as_posix()
    assert results[0].mask_output_path == processed_mask_path.as_posix()
    assert results[0].mask_written is False
    assert results[0].mask_reused is True


def test_preprocess_ct_cohort_rejects_stale_existing_artifacts_when_not_overwriting(
    tmp_path: Path,
) -> None:
    sitk = pytest.importorskip("SimpleITK")

    repo_root = tmp_path
    image_path = repo_root / "data/raw/aaa_ct/images/aaa_0003.nii.gz"
    mask_path = repo_root / "data/raw/aaa_ct/labels/aaa_0003_sac.nii.gz"

    _write_image(
        sitk,
        image_path,
        array=np.linspace(-500, 500, num=6 * 7 * 8, dtype=np.float32).reshape(6, 7, 8),
        spacing=(2.0, 1.0, 1.0),
    )
    _write_image(
        sitk,
        mask_path,
        array=_binary_mask_array(shape=(6, 7, 8)),
        spacing=(2.0, 1.0, 1.0),
        pixel_id=sitk.sitkUInt8,
    )

    requested_image_path = repo_root / "data/interim/ct_preprocessed/aaa_ct/images/aaa_0003.nii.gz"
    requested_mask_path = (
        repo_root / "data/interim/ct_preprocessed/aaa_ct/labels/aaa_0003_sac.nii.gz"
    )
    _write_image(
        sitk,
        requested_image_path,
        array=np.full((6, 7, 8), 999, dtype=np.int16),
        spacing=(1.0, 1.0, 1.0),
    )
    _write_image(
        sitk,
        requested_mask_path,
        array=np.ones((6, 7, 8), dtype=np.uint8),
        spacing=(1.0, 1.0, 1.0),
        pixel_id=sitk.sitkUInt8,
    )

    records = [
        CTManifestRecord(
            record_id="aaa_0003",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]

    with pytest.raises(RuntimeError, match="does not match the newly computed artifact"):
        preprocess_ct_cohort(
            records=records,
            cohort="aaa_ct",
            spec=_build_spec(overwrite_existing=False),
            output_root=repo_root / "data/interim/ct_preprocessed",
            repo_root=repo_root,
        )

    manifest_path = repo_root / "data/interim/ct_preprocessed/manifests/aaa_ct.csv"

    assert requested_image_path.exists()
    assert requested_mask_path.exists()
    assert manifest_path.exists() is False


def test_write_preprocess_summary_writes_counts(tmp_path: Path) -> None:
    results = [
        CTPreprocessResult(
            record_id="aaa_0001",
            cohort="aaa_ct",
            image_input_path="/tmp/in_1.nii.gz",
            image_requested_output_path="/tmp/out_1.nii.gz",
            image_output_path="/tmp/out_1.nii.gz",
            mask_input_path="/tmp/in_1_sac.nii.gz",
            mask_requested_output_path="/tmp/out_1_sac.nii.gz",
            mask_output_path="/tmp/out_1_sac.nii.gz",
            image_original_orientation="LPS",
            image_output_orientation="RAS",
            image_original_spacing_xyz=(2.0, 1.0, 1.0),
            image_output_spacing_xyz=(1.0, 1.0, 1.0),
            image_original_size_xyz=(8, 7, 6),
            image_output_size_xyz=(16, 7, 6),
            image_written=True,
            image_reused=False,
            mask_written=True,
            mask_reused=False,
        ),
        CTPreprocessResult(
            record_id="healthy_0001",
            cohort="healthy_ct",
            image_input_path="/tmp/in_2.nii.gz",
            image_requested_output_path="/tmp/out_2.nii.gz",
            image_output_path="/tmp/out_2.nii.gz",
            mask_input_path=None,
            mask_requested_output_path=None,
            mask_output_path=None,
            image_original_orientation="LPS",
            image_output_orientation="RAS",
            image_original_spacing_xyz=(1.5, 1.5, 2.0),
            image_output_spacing_xyz=(1.0, 1.0, 1.0),
            image_original_size_xyz=(10, 10, 5),
            image_output_size_xyz=(15, 15, 10),
            image_written=False,
            image_reused=True,
            mask_written=False,
            mask_reused=False,
        ),
    ]

    report_paths = write_preprocess_summary(results, tmp_path, json_indent=2)
    summary = json.loads(report_paths["preprocess_summary_json"].read_text(encoding="utf-8"))

    assert summary["record_count"] == 2
    assert summary["cohort_counts"] == {"aaa_ct": 1, "healthy_ct": 1}
    assert summary["image_written_count"] == 1
    assert summary["image_reused_count"] == 1
    assert summary["mask_written_count"] == 1
    assert summary["mask_reused_count"] == 0
    assert summary["image_alternate_output_count"] == 0
    assert summary["mask_alternate_output_count"] == 0
    assert summary["output_orientation_counts"] == {"RAS": 2}
    assert summary["output_spacing_counts"] == {"1.0x1.0x1.0": 2}


def _build_spec(overwrite_existing: bool) -> CTPreprocessSpec:
    return CTPreprocessSpec(
        target_orientation="RAS",
        target_spacing_mm=(1.0, 1.0, 1.0),
        resample_to_target_spacing=True,
        intensity_clip_hu=(-100.0, 100.0),
        apply_intensity_clip=True,
        image_interpolator="linear",
        mask_interpolator="nearest",
        output_image_extension=".nii.gz",
        overwrite_existing=overwrite_existing,
    )


def _binary_mask_array(shape: tuple[int, int, int]) -> np.ndarray:
    mask = np.zeros(shape, dtype=np.uint8)
    mask[1:5, 2:6, 2:6] = 1
    return mask


def _write_image(
    sitk: object,
    path: Path,
    array: np.ndarray,
    spacing: tuple[float, float, float],
    pixel_id: int | None = None,
) -> None:
    image = sitk.GetImageFromArray(array)
    if pixel_id is not None:
        image = sitk.Cast(image, pixel_id)
    image.SetSpacing(spacing)
    image.SetOrigin((0.0, 0.0, 0.0))
    image.SetDirection((1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0))
    path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(image, str(path))
