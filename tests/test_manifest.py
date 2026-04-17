from pathlib import Path

import pytest

from aaa_synth.data.discovery import discover_ct_records, discover_mesh_records
from aaa_synth.data.manifests import (
    ManifestError,
    read_ct_manifest,
    read_mesh_manifest,
    write_ct_manifest,
    write_mesh_manifest,
)


def test_ct_manifest_round_trip(tmp_path: Path) -> None:
    repo_root = tmp_path
    image_path = repo_root / "data/raw/aaa_ct/images/aaa_0001.nii.gz"
    mask_path = repo_root / "data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    mask_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.touch()
    mask_path.touch()

    manifest_path = repo_root / "data/manifests/generated/aaa_ct.csv"
    records = discover_ct_records(
        images_dir=image_path.parent,
        labels_dir=mask_path.parent,
        cohort="aaa_ct",
        image_extensions=[".nii.gz"],
        label_suffixes=["_sac"],
    )

    write_ct_manifest(manifest_path=manifest_path, records=records, repo_root=repo_root)
    loaded = read_ct_manifest(manifest_path=manifest_path, repo_root=repo_root)

    assert len(loaded) == 1
    assert loaded[0].record_id == "aaa_0001"
    assert loaded[0].image_path == image_path.resolve()
    assert loaded[0].mask_path == mask_path.resolve()


def test_mesh_manifest_round_trip(tmp_path: Path) -> None:
    repo_root = tmp_path
    mesh_path = repo_root / "data/raw/aaa_meshes/stl/mesh_0001_outer_sac.stl"
    mesh_path.parent.mkdir(parents=True, exist_ok=True)
    mesh_path.touch()

    manifest_path = repo_root / "data/manifests/generated/aaa_meshes.csv"
    records = discover_mesh_records(
        meshes_dir=mesh_path.parent,
        cohort="aaa_meshes",
        mesh_extensions=[".stl"],
        mesh_suffixes=["_outer_sac"],
    )

    write_mesh_manifest(manifest_path=manifest_path, records=records, repo_root=repo_root)
    loaded = read_mesh_manifest(manifest_path=manifest_path, repo_root=repo_root)

    assert len(loaded) == 1
    assert loaded[0].record_id == "mesh_0001"
    assert loaded[0].mesh_path == mesh_path.resolve()


def test_ct_manifest_uses_source_subdirectories_in_record_id(tmp_path: Path) -> None:
    repo_root = tmp_path
    image_path = repo_root / "data/raw/aaa_ct/images/ous/aaa_0001.nii.gz"
    mask_path = repo_root / "data/raw/aaa_ct/labels/ous/aaa_0001_sac.nii.gz"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    mask_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.touch()
    mask_path.touch()

    records = discover_ct_records(
        images_dir=repo_root / "data/raw/aaa_ct/images",
        labels_dir=repo_root / "data/raw/aaa_ct/labels",
        cohort="aaa_ct",
        image_extensions=[".nii.gz"],
        label_suffixes=["_sac"],
    )

    assert len(records) == 1
    assert records[0].record_id == "ous_aaa_0001"


def test_discover_ct_records_rejects_missing_image_directory(tmp_path: Path) -> None:
    labels_dir = tmp_path / "data/raw/aaa_ct/labels"
    labels_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(FileNotFoundError, match="Missing required CT image directory"):
        discover_ct_records(
            images_dir=tmp_path / "data/raw/aaa_ct/images",
            labels_dir=labels_dir,
            cohort="aaa_ct",
            image_extensions=[".nii.gz"],
            label_suffixes=["_sac"],
        )


def test_discover_ct_records_rejects_missing_required_label_directory(tmp_path: Path) -> None:
    image_path = tmp_path / "data/raw/aaa_ct/images/aaa_0001.nii.gz"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.touch()

    with pytest.raises(FileNotFoundError, match="Missing required CT label directory"):
        discover_ct_records(
            images_dir=image_path.parent,
            labels_dir=tmp_path / "data/raw/aaa_ct/labels",
            cohort="aaa_ct",
            image_extensions=[".nii.gz"],
            label_suffixes=["_sac"],
            label_required=True,
        )


def test_discover_ct_records_allows_missing_optional_label_directory(tmp_path: Path) -> None:
    image_path = tmp_path / "data/raw/healthy_ct/images/healthy_0001.nii.gz"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.touch()

    records = discover_ct_records(
        images_dir=image_path.parent,
        labels_dir=tmp_path / "data/raw/healthy_ct/labels_optional",
        cohort="healthy_ct",
        image_extensions=[".nii.gz"],
        label_suffixes=["_label"],
        label_required=False,
    )

    assert len(records) == 1
    assert records[0].record_id == "healthy_0001"
    assert records[0].mask_path is None


def test_discover_mesh_records_rejects_missing_mesh_directory(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Missing required mesh directory"):
        discover_mesh_records(
            meshes_dir=tmp_path / "data/raw/aaa_meshes/stl",
            cohort="aaa_meshes",
            mesh_extensions=[".stl"],
            mesh_suffixes=["_outer_sac"],
        )


def test_read_ct_manifest_rejects_blank_required_value(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data/manifests/generated/aaa_ct.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "record_id,cohort,image_path,mask_path\n"
        "aaa_0001,aaa_ct,,data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestError, match="missing required values"):
        read_ct_manifest(manifest_path=manifest_path, repo_root=tmp_path)


def test_read_ct_manifest_requires_cohort_column(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data/manifests/generated/aaa_ct.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "record_id,image_path,mask_path\n"
        "aaa_0001,data/raw/aaa_ct/images/aaa_0001.nii.gz,"
        "data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestError, match="missing required columns"):
        read_ct_manifest(manifest_path=manifest_path, repo_root=tmp_path)


def test_read_ct_manifest_rejects_blank_cohort_value(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data/manifests/generated/aaa_ct.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "record_id,cohort,image_path,mask_path\n"
        "aaa_0001,,data/raw/aaa_ct/images/aaa_0001.nii.gz,"
        "data/raw/aaa_ct/labels/aaa_0001_sac.nii.gz\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestError, match="missing required values"):
        read_ct_manifest(manifest_path=manifest_path, repo_root=tmp_path)


def test_read_ct_manifest_rejects_duplicate_header_columns(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data/manifests/generated/aaa_ct.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "record_id,image_path,image_path\n"
        "aaa_0001,data/raw/aaa_ct/images/aaa_0001.nii.gz,data/raw/aaa_ct/images/dup.nii.gz\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestError, match="duplicate header columns"):
        read_ct_manifest(manifest_path=manifest_path, repo_root=tmp_path)


def test_read_ct_manifest_rejects_rows_wider_than_header(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data/manifests/generated/aaa_ct.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "record_id,cohort,image_path\n"
        "aaa_0001,aaa_ct,data/raw/aaa_ct/images/aaa_0001.nii.gz,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestError, match="more values than header columns"):
        read_ct_manifest(manifest_path=manifest_path, repo_root=tmp_path)


def test_read_mesh_manifest_requires_cohort_column(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data/manifests/generated/aaa_meshes.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "record_id,mesh_path\nmesh_0001,data/raw/aaa_meshes/stl/mesh_0001_outer_sac.stl\n",
        encoding="utf-8",
    )

    with pytest.raises(ManifestError, match="missing required columns"):
        read_mesh_manifest(manifest_path=manifest_path, repo_root=tmp_path)
