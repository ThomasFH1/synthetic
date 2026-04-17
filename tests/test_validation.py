import json
from pathlib import Path

import numpy as np
import pytest

from aaa_synth.data.manifests import CTManifestRecord, MeshManifestRecord
from aaa_synth.qc.reporting import write_validation_reports
from aaa_synth.qc.validation import ValidationRecord, validate_ct_records, validate_mesh_records


def test_validate_ct_records_accepts_matching_geometry(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    image_path = tmp_path / "aaa_0001.nii.gz"
    mask_path = tmp_path / "aaa_0001_sac.nii.gz"
    _write_volume(sitk, image_path, fill_value=10)
    _write_volume(sitk, mask_path, fill_value=1)

    records = [
        CTManifestRecord(
            record_id="aaa_0001",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]

    results = validate_ct_records(records, label_required=True)

    assert len(results) == 1
    assert results[0].status == "ok"
    assert results[0].errors == []


def test_validate_ct_records_flags_missing_required_mask(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    image_path = tmp_path / "aaa_0002.nii.gz"
    _write_volume(sitk, image_path, fill_value=3)

    records = [CTManifestRecord(record_id="aaa_0002", cohort="aaa_ct", image_path=image_path)]
    results = validate_ct_records(records, label_required=True)

    assert results[0].status == "error"
    assert "Mask path is required" in results[0].errors[0]


def test_validate_mesh_records_reads_stl(tmp_path: Path) -> None:
    trimesh = pytest.importorskip("trimesh")

    mesh_path = tmp_path / "mesh_0001_outer_sac.stl"
    trimesh.creation.box(extents=(5.0, 6.0, 7.0)).export(mesh_path)

    records = [MeshManifestRecord(record_id="mesh_0001", cohort="aaa_meshes", mesh_path=mesh_path)]
    results = validate_mesh_records(records)

    assert results[0].status in {"ok", "warning"}
    assert results[0].errors == []
    assert results[0].mesh_vertex_count is not None


def test_validate_ct_records_handles_non_3d_image_without_crashing(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    image_path = tmp_path / "aaa_0003.nii.gz"
    mask_path = tmp_path / "aaa_0003_sac.nii.gz"
    _write_2d_volume(sitk, image_path, fill_value=7)
    _write_2d_volume(sitk, mask_path, fill_value=1)

    records = [
        CTManifestRecord(
            record_id="aaa_0003",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]
    results = validate_ct_records(records, label_required=True)

    assert len(results) == 1
    assert results[0].status == "error"
    assert "Image is not 3D" in results[0].errors[0]


def test_validate_ct_records_flags_empty_mask(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    image_path = tmp_path / "aaa_0004.nii.gz"
    mask_path = tmp_path / "aaa_0004_sac.nii.gz"
    _write_volume(sitk, image_path, fill_value=8)
    _write_volume(sitk, mask_path, fill_value=0)

    records = [
        CTManifestRecord(
            record_id="aaa_0004",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]

    results = validate_ct_records(records, label_required=True)

    assert results[0].status == "error"
    assert "Mask is empty" in results[0].errors[-1]


def test_validate_ct_records_warns_on_non_binary_mask_values(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    image_path = tmp_path / "aaa_0005.nii.gz"
    mask_path = tmp_path / "aaa_0005_sac.nii.gz"
    _write_volume(sitk, image_path, fill_value=5)

    mask_array = np.zeros((6, 7, 8), dtype=np.uint8)
    mask_array[1:4, 2:5, 2:6] = 2
    _write_array_volume(sitk, mask_path, mask_array)

    records = [
        CTManifestRecord(
            record_id="aaa_0005",
            cohort="aaa_ct",
            image_path=image_path,
            mask_path=mask_path,
        )
    ]

    results = validate_ct_records(records, label_required=True)

    assert results[0].status == "warning"
    assert results[0].errors == []
    assert "values outside {0, 1}" in results[0].warnings[0]


def test_validate_ct_records_allows_multiclass_optional_healthy_labels(tmp_path: Path) -> None:
    sitk = pytest.importorskip("SimpleITK")

    image_path = tmp_path / "healthy_0001.nii.gz"
    label_path = tmp_path / "healthy_0001_label.nii.gz"
    _write_volume(sitk, image_path, fill_value=5)

    label_array = np.zeros((6, 7, 8), dtype=np.uint8)
    label_array[1:4, 2:5, 2:6] = 7
    _write_array_volume(sitk, label_path, label_array)

    records = [
        CTManifestRecord(
            record_id="healthy_0001",
            cohort="healthy_ct",
            image_path=image_path,
            mask_path=label_path,
        )
    ]

    results = validate_ct_records(records, label_required=False)

    assert results[0].status == "ok"
    assert results[0].errors == []
    assert results[0].warnings == []


def test_write_validation_reports_only_lists_missing_or_unreadable_files(
    tmp_path: Path,
) -> None:
    readable_error = ValidationRecord(
        record_id="aaa_0006",
        cohort="aaa_ct",
        source_type="ct",
        primary_path=tmp_path / "readable_image.nii.gz",
        secondary_path=tmp_path / "readable_mask.nii.gz",
        status="error",
        errors=["Image and mask size mismatch: image=(8, 7, 6), mask=(4, 4, 4)"],
        image_exists=True,
        image_readable=True,
        mask_exists=True,
        mask_readable=True,
    )
    missing_mask = ValidationRecord(
        record_id="aaa_0007",
        cohort="aaa_ct",
        source_type="ct",
        primary_path=tmp_path / "present_image.nii.gz",
        secondary_path=tmp_path / "missing_mask.nii.gz",
        status="error",
        errors=["Mask file does not exist"],
        image_exists=True,
        image_readable=True,
        mask_exists=False,
    )
    unreadable_mesh = ValidationRecord(
        record_id="mesh_0002",
        cohort="aaa_meshes",
        source_type="mesh",
        primary_path=tmp_path / "broken_mesh.stl",
        status="error",
        errors=["Failed to read mesh"],
        mesh_exists=True,
        mesh_readable=False,
    )

    report_paths = write_validation_reports(
        [readable_error, missing_mask, unreadable_mesh],
        tmp_path / "reports",
    )
    broken_files = json.loads(report_paths["broken_files_json"].read_text(encoding="utf-8"))

    assert broken_files == sorted(
        [
            missing_mask.secondary_path.as_posix(),
            unreadable_mesh.primary_path.as_posix(),
        ]
    )


def _write_volume(sitk: object, path: Path, fill_value: int) -> None:
    array = np.full((6, 7, 8), fill_value, dtype=np.int16)
    _write_array_volume(sitk, path, array)


def _write_array_volume(sitk: object, path: Path, array: np.ndarray) -> None:
    image = sitk.GetImageFromArray(array)
    image.SetSpacing((1.0, 1.0, 2.0))
    image.SetOrigin((0.0, 0.0, 0.0))
    image.SetDirection((1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0))
    sitk.WriteImage(image, str(path))


def _write_2d_volume(sitk: object, path: Path, fill_value: int) -> None:
    array = np.full((6, 7), fill_value, dtype=np.int16)
    image = sitk.GetImageFromArray(array)
    image.SetSpacing((1.0, 2.0))
    image.SetOrigin((0.0, 0.0))
    image.SetDirection((1.0, 0.0, 0.0, 1.0))
    sitk.WriteImage(image, str(path))
