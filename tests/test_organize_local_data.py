import json
from pathlib import Path

import pytest

from aaa_synth.data import (
    BtcvOrganizationSpec,
    MeshOrganizationSpec,
    OrganizationError,
    OusCasePolicyError,
    OusOrganizationSpec,
    OusStatusSpec,
    SourceDirectoryRule,
    prepare_source_directory,
    sync_btcv_dataset,
    sync_mesh_dataset,
    sync_ous_dataset,
)


def test_sync_ous_dataset_validates_policy_before_clearing_existing_links(
    tmp_path: Path,
) -> None:
    repo_root = tmp_path
    source_root = repo_root / "data/raw/sources/ous_segmentation_new"
    _write_ous_case(source_root / "Case 001")
    _write_ous_case(source_root / "Case 002")

    spec = _make_ous_spec(repo_root)
    spec.policy_path.parent.mkdir(parents=True, exist_ok=True)
    spec.policy_path.write_text("case_id,status,note\n1,healthy,Host candidate\n", encoding="utf-8")

    stale_target = repo_root / "stale_case_999.nrrd"
    stale_target.write_text("stale", encoding="utf-8")
    stale_link = spec.status_specs["healthy"].image_output_dir / "case_999.nrrd"
    stale_link.parent.mkdir(parents=True, exist_ok=True)
    stale_link.symlink_to(stale_target.resolve())

    with pytest.raises(OusCasePolicyError, match="Case 2 is missing"):
        sync_ous_dataset(source_root=source_root, repo_root=repo_root, spec=spec)

    assert stale_link.is_symlink()
    assert stale_link.resolve() == stale_target.resolve()


def test_sync_ous_dataset_relinks_cases_and_writes_inventory(tmp_path: Path) -> None:
    repo_root = tmp_path
    source_root = repo_root / "data/raw/sources/ous_segmentation_new"
    case_1_image, case_1_label = _write_ous_case(source_root / "Case 001")
    case_2_image, case_2_label = _write_ous_case(source_root / "Case 002")
    _write_ous_case(source_root / "Case 003")

    spec = _make_ous_spec(repo_root)
    spec.policy_path.parent.mkdir(parents=True, exist_ok=True)
    spec.policy_path.write_text(
        "case_id,status,note\n"
        "1,healthy,Host candidate\n"
        "2,aaa,AAA candidate\n"
        "3,pending_review,Needs review\n",
        encoding="utf-8",
    )

    stale_target = repo_root / "obsolete_case.nrrd"
    stale_target.write_text("obsolete", encoding="utf-8")
    stale_link = spec.status_specs["healthy"].image_output_dir / "obsolete.nrrd"
    stale_link.parent.mkdir(parents=True, exist_ok=True)
    stale_link.symlink_to(stale_target.resolve())

    rows = sync_ous_dataset(source_root=source_root, repo_root=repo_root, spec=spec)

    healthy_image_link = repo_root / "data/raw/healthy_ct/images/ous/case_001.nrrd"
    healthy_label_link = repo_root / "data/raw/healthy_ct/labels_optional/ous/case_001_label.nrrd"
    aaa_image_link = repo_root / "data/raw/aaa_ct/images/ous/case_002.nrrd"
    aaa_label_link = repo_root / "data/raw/aaa_ct/labels/ous/case_002_sac.nrrd"

    assert stale_link.exists() is False
    assert healthy_image_link.is_symlink()
    assert healthy_label_link.is_symlink()
    assert aaa_image_link.is_symlink()
    assert aaa_label_link.is_symlink()
    assert healthy_image_link.resolve() == case_1_image.resolve()
    assert healthy_label_link.resolve() == case_1_label.resolve()
    assert aaa_image_link.resolve() == case_2_image.resolve()
    assert aaa_label_link.resolve() == case_2_label.resolve()

    assert len(rows) == 3
    pending_review_row = next(row for row in rows if row.case_id == 3)
    assert pending_review_row.policy_status == "pending_review"
    assert pending_review_row.canonical_image_path == ""

    inventory = json.loads(spec.inventory_json_path.read_text(encoding="utf-8"))
    case_1_inventory = next(row for row in inventory if row["case_id"] == 1)
    assert (
        case_1_inventory["canonical_image_path"] == "data/raw/healthy_ct/images/ous/case_001.nrrd"
    )
    assert case_1_inventory["canonical_label_path"] == (
        "data/raw/healthy_ct/labels_optional/ous/case_001_label.nrrd"
    )


def test_sync_ous_dataset_validates_managed_dirs_before_clearing(tmp_path: Path) -> None:
    repo_root = tmp_path
    source_root = repo_root / "data/raw/sources/ous_segmentation_new"
    _write_ous_case(source_root / "Case 001")

    spec = _make_ous_spec(repo_root)
    spec.policy_path.parent.mkdir(parents=True, exist_ok=True)
    spec.policy_path.write_text("case_id,status,note\n1,healthy,Host candidate\n", encoding="utf-8")

    regular_file = spec.status_specs["healthy"].image_output_dir / "keep_me.nrrd"
    regular_file.parent.mkdir(parents=True, exist_ok=True)
    regular_file.write_text("not a symlink", encoding="utf-8")

    stale_target = repo_root / "stale_case_888.nrrd"
    stale_target.write_text("stale", encoding="utf-8")
    stale_link = spec.status_specs["aaa"].image_output_dir / "case_888.nrrd"
    stale_link.parent.mkdir(parents=True, exist_ok=True)
    stale_link.symlink_to(stale_target.resolve())

    with pytest.raises(OrganizationError, match="found regular file"):
        sync_ous_dataset(source_root=source_root, repo_root=repo_root, spec=spec)

    assert regular_file.exists()
    assert stale_link.is_symlink()
    assert stale_link.resolve() == stale_target.resolve()


def test_prepare_source_directory_rejects_new_drop_when_preserved_source_exists(
    tmp_path: Path,
) -> None:
    data_root = tmp_path / "data"
    source_root = data_root / "raw/sources"
    original_path = data_root / "segmentation_new"
    target_path = source_root / "ous_segmentation_new"
    original_path.mkdir(parents=True, exist_ok=True)
    target_path.mkdir(parents=True, exist_ok=True)

    with pytest.raises(OrganizationError, match="Found both preserved source directory"):
        prepare_source_directory(
            data_root=data_root,
            source_root=source_root,
            rule=SourceDirectoryRule(
                drop_name="segmentation_new",
                source_name="ous_segmentation_new",
            ),
        )


def test_sync_btcv_dataset_clears_stale_symlinks_before_relinking(tmp_path: Path) -> None:
    repo_root = tmp_path
    source_root = repo_root / "data/raw/sources/beyond_the_cranial_vault"
    image_path = source_root / "RawData/Training/img/img0001.nii.gz"
    label_path = source_root / "RawData/Training/label/label0001.nii.gz"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    label_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.write_text("image", encoding="utf-8")
    label_path.write_text("label", encoding="utf-8")

    stale_target = repo_root / "stale_btcv.nii.gz"
    stale_target.write_text("stale", encoding="utf-8")
    stale_link = repo_root / "data/raw/healthy_ct/images/btcv/training/obsolete.nii.gz"
    stale_link.parent.mkdir(parents=True, exist_ok=True)
    stale_link.symlink_to(stale_target.resolve())

    spec = _make_btcv_spec(repo_root)
    sync_btcv_dataset(source_root, spec)

    synced_image = repo_root / "data/raw/healthy_ct/images/btcv/training/img0001.nii.gz"
    synced_label = (
        repo_root / "data/raw/healthy_ct/labels_optional/btcv/training/img0001_label.nii.gz"
    )

    assert stale_link.exists() is False
    assert synced_image.is_symlink()
    assert synced_label.is_symlink()
    assert synced_image.resolve() == image_path.resolve()
    assert synced_label.resolve() == label_path.resolve()


def test_sync_mesh_dataset_clears_stale_symlinks_before_relinking(tmp_path: Path) -> None:
    repo_root = tmp_path
    source_root = repo_root / "data/raw/sources/beyond_the_cranial_vault_3d_models"
    mesh_path = source_root / "meshes/mesh_case_001.stl"
    centerline_path = source_root / "centerlines/case_001/line.vtp"
    mesh_path.parent.mkdir(parents=True, exist_ok=True)
    centerline_path.parent.mkdir(parents=True, exist_ok=True)
    mesh_path.write_text("mesh", encoding="utf-8")
    centerline_path.write_text("centerline", encoding="utf-8")

    stale_target = repo_root / "stale_mesh.stl"
    stale_target.write_text("stale", encoding="utf-8")
    stale_link = repo_root / "data/raw/aaa_meshes/stl/beyond_the_cranial_vault/obsolete.stl"
    stale_link.parent.mkdir(parents=True, exist_ok=True)
    stale_link.symlink_to(stale_target.resolve())

    spec = _make_mesh_spec(repo_root)
    sync_mesh_dataset(source_root, spec)

    synced_mesh = (
        repo_root / "data/raw/aaa_meshes/stl/beyond_the_cranial_vault/mesh_case_001_outer_sac.stl"
    )
    synced_centerline = (
        repo_root / "data/raw/aaa_meshes/centerlines/beyond_the_cranial_vault/case_001/line.vtp"
    )

    assert stale_link.exists() is False
    assert synced_mesh.is_symlink()
    assert synced_centerline.is_symlink()
    assert synced_mesh.resolve() == mesh_path.resolve()
    assert synced_centerline.resolve() == centerline_path.resolve()


def _make_ous_spec(repo_root: Path) -> OusOrganizationSpec:
    healthy_image_dir = repo_root / "data/raw/healthy_ct/images/ous"
    healthy_label_dir = repo_root / "data/raw/healthy_ct/labels_optional/ous"
    aaa_image_dir = repo_root / "data/raw/aaa_ct/images/ous"
    aaa_label_dir = repo_root / "data/raw/aaa_ct/labels/ous"
    return OusOrganizationSpec(
        source_rule=SourceDirectoryRule(
            drop_name="segmentation_new",
            source_name="ous_segmentation_new",
        ),
        policy_path=repo_root / "data/curation/ous_case_policy.csv",
        inventory_csv_path=repo_root / "data/manifests/generated/ous_case_inventory.csv",
        inventory_json_path=repo_root / "data/manifests/generated/ous_case_inventory.json",
        managed_output_dirs=(
            healthy_image_dir,
            healthy_label_dir,
            aaa_image_dir,
            aaa_label_dir,
        ),
        status_specs={
            "healthy": OusStatusSpec(
                image_output_dir=healthy_image_dir,
                label_output_dir=healthy_label_dir,
                label_suffix="_label.nrrd",
            ),
            "aaa": OusStatusSpec(
                image_output_dir=aaa_image_dir,
                label_output_dir=aaa_label_dir,
                label_suffix="_sac.nrrd",
            ),
        },
    )


def _make_btcv_spec(repo_root: Path) -> BtcvOrganizationSpec:
    return BtcvOrganizationSpec(
        source_rule=SourceDirectoryRule(
            drop_name="Beyond the cranial vault",
            source_name="beyond_the_cranial_vault",
        ),
        training_images_subdir=Path("RawData/Training/img"),
        training_labels_subdir=Path("RawData/Training/label"),
        testing_images_subdir=Path("RawData/Testing/img"),
        training_images_output_dir=repo_root / "data/raw/healthy_ct/images/btcv/training",
        training_labels_output_dir=repo_root / "data/raw/healthy_ct/labels_optional/btcv/training",
        testing_images_output_dir=repo_root / "data/raw/healthy_ct/images/btcv/testing",
        managed_output_dirs=(
            repo_root / "data/raw/healthy_ct/images/btcv",
            repo_root / "data/raw/healthy_ct/labels_optional/btcv",
        ),
    )


def _make_mesh_spec(repo_root: Path) -> MeshOrganizationSpec:
    return MeshOrganizationSpec(
        source_rule=SourceDirectoryRule(
            drop_name="3d_models",
            source_name="beyond_the_cranial_vault_3d_models",
        ),
        meshes_subdir=Path("meshes"),
        centerlines_subdir=Path("centerlines"),
        mesh_output_dir=repo_root / "data/raw/aaa_meshes/stl/beyond_the_cranial_vault",
        centerline_output_dir=repo_root
        / "data/raw/aaa_meshes/centerlines/beyond_the_cranial_vault",
        managed_output_dirs=(
            repo_root / "data/raw/aaa_meshes/stl/beyond_the_cranial_vault",
            repo_root / "data/raw/aaa_meshes/centerlines/beyond_the_cranial_vault",
        ),
    )


def _write_ous_case(case_dir: Path) -> tuple[Path, Path]:
    case_dir.mkdir(parents=True, exist_ok=True)
    image_path = case_dir / "scan.nrrd"
    label_path = case_dir / "scan_seg.nrrd"
    image_path.write_text("image", encoding="utf-8")
    label_path.write_text("label", encoding="utf-8")
    return image_path, label_path
