"""Helpers for organizing local source datasets into the canonical raw layout."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass
from os.path import relpath
from pathlib import Path

from aaa_synth.data.discovery import discover_ct_records, discover_mesh_records
from aaa_synth.data.manifests import write_ct_manifest, write_mesh_manifest
from aaa_synth.data.ous_policy import (
    OusCasePolicyEntry,
    get_ous_case_policy,
    read_ous_case_policy,
    should_link_ous_policy,
)
from aaa_synth.utils.paths import ensure_directory, make_relative_to


class OrganizationError(RuntimeError):
    """Raised when local source organization cannot proceed safely."""


@dataclass(frozen=True, slots=True)
class OrganizerPaths:
    """Repository paths used by the local organizer."""

    repo_root: Path
    data_root: Path
    raw_root: Path
    source_root: Path


@dataclass(frozen=True, slots=True)
class SourceDirectoryRule:
    """How a user-dropped top-level folder maps into `data/raw/sources/`."""

    drop_name: str
    source_name: str


@dataclass(frozen=True, slots=True)
class BtcvOrganizationSpec:
    """Source and destination layout for the BTCV source dataset."""

    source_rule: SourceDirectoryRule
    training_images_subdir: Path
    training_labels_subdir: Path
    testing_images_subdir: Path
    training_images_output_dir: Path
    training_labels_output_dir: Path
    testing_images_output_dir: Path
    managed_output_dirs: tuple[Path, ...]


@dataclass(frozen=True, slots=True)
class OusStatusSpec:
    """Canonical destination rules for one OUS policy status."""

    image_output_dir: Path
    label_output_dir: Path
    label_suffix: str


@dataclass(frozen=True, slots=True)
class OusOrganizationSpec:
    """Paths and status rules for the local OUS source dataset."""

    source_rule: SourceDirectoryRule
    policy_path: Path
    inventory_csv_path: Path
    inventory_json_path: Path
    managed_output_dirs: tuple[Path, ...]
    status_specs: Mapping[str, OusStatusSpec]


@dataclass(frozen=True, slots=True)
class MeshOrganizationSpec:
    """Source and destination layout for AAA mesh priors."""

    source_rule: SourceDirectoryRule
    meshes_subdir: Path
    centerlines_subdir: Path
    mesh_output_dir: Path
    centerline_output_dir: Path
    managed_output_dirs: tuple[Path, ...]


@dataclass(frozen=True, slots=True)
class CtManifestSpec:
    """Manifest discovery inputs for one CT cohort."""

    summary_key: str
    cohort: str
    images_dir: Path
    labels_dir: Path
    manifest_path: Path
    image_extensions: tuple[str, ...]
    label_suffixes: tuple[str, ...]
    label_required: bool


@dataclass(frozen=True, slots=True)
class MeshManifestSpec:
    """Manifest discovery inputs for the mesh cohort."""

    summary_key: str
    cohort: str
    meshes_dir: Path
    manifest_path: Path
    mesh_extensions: tuple[str, ...]
    mesh_suffixes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CaseInventoryRow:
    """Inventory row describing one local OUS case."""

    case_id: int
    case_name: str
    policy_status: str
    nrrd_pair_status: str
    note: str
    image_source_path: str
    label_source_path: str
    canonical_image_path: str
    canonical_label_path: str


@dataclass(frozen=True, slots=True)
class OusLinkOperation:
    """One symlink pair to create for an approved OUS case."""

    image_source_path: Path
    label_source_path: Path
    image_destination_path: Path
    label_destination_path: Path


@dataclass(frozen=True, slots=True)
class OusRelinkPlan:
    """Planned inventory rows and symlink operations for OUS relinking."""

    inventory_rows: list[CaseInventoryRow]
    link_operations: list[OusLinkOperation]


@dataclass(frozen=True, slots=True)
class OrganizationReport:
    """High-level summary of a local organization run."""

    source_paths: dict[str, str]
    manifest_counts: dict[str, int]
    ous_inventory_count: int


def organize_local_sources(
    paths: OrganizerPaths,
    *,
    btcv_spec: BtcvOrganizationSpec,
    ous_spec: OusOrganizationSpec,
    mesh_spec: MeshOrganizationSpec,
    ct_manifest_specs: Sequence[CtManifestSpec],
    mesh_manifest_specs: Sequence[MeshManifestSpec],
    summary_path: Path,
    json_indent: int = 2,
) -> OrganizationReport:
    """Organize local source datasets and regenerate canonical manifests."""

    ensure_directory(paths.source_root)
    source_paths: dict[str, str] = {}
    ous_inventory_rows: list[CaseInventoryRow] = []

    btcv_source = prepare_source_directory(
        paths.data_root, paths.source_root, btcv_spec.source_rule
    )
    if btcv_source is not None:
        sync_btcv_dataset(btcv_source, btcv_spec)
        source_paths["btcv"] = make_relative_to(btcv_source, paths.repo_root)

    ous_source = prepare_source_directory(
        paths.data_root,
        paths.source_root,
        ous_spec.source_rule,
    )
    if ous_source is not None:
        ous_inventory_rows = sync_ous_dataset(
            source_root=ous_source,
            repo_root=paths.repo_root,
            spec=ous_spec,
            json_indent=json_indent,
        )
        source_paths["ous"] = make_relative_to(ous_source, paths.repo_root)

    mesh_source = prepare_source_directory(
        paths.data_root, paths.source_root, mesh_spec.source_rule
    )
    if mesh_source is not None:
        sync_mesh_dataset(mesh_source, mesh_spec)
        source_paths["mesh"] = make_relative_to(mesh_source, paths.repo_root)

    manifest_counts = write_organization_manifests(
        repo_root=paths.repo_root,
        ct_specs=ct_manifest_specs,
        mesh_specs=mesh_manifest_specs,
        summary_path=summary_path,
        json_indent=json_indent,
    )

    return OrganizationReport(
        source_paths=source_paths,
        manifest_counts=manifest_counts,
        ous_inventory_count=len(ous_inventory_rows),
    )


def prepare_source_directory(
    data_root: Path,
    source_root: Path,
    rule: SourceDirectoryRule,
) -> Path | None:
    """Move a user-dropped source directory into `data/raw/sources/` once."""

    ensure_directory(source_root)

    original_path = data_root / rule.drop_name
    target_path = source_root / rule.source_name

    if target_path.exists() and original_path.exists():
        raise OrganizationError(
            f"Found both preserved source directory {target_path} and a new dropped directory "
            f"{original_path}. Remove or merge the new drop before organizing again."
        )

    if target_path.exists():
        if not target_path.is_dir():
            raise OrganizationError(f"Expected a source directory at {target_path}")
        return target_path

    if not original_path.exists():
        return None

    if not original_path.is_dir():
        raise OrganizationError(f"Expected a dropped source directory at {original_path}")

    original_path.rename(target_path)
    return target_path


def link_btcv_dataset(source_root: Path, spec: BtcvOrganizationSpec) -> None:
    """Link BTCV images and optional labels into the healthy cohort layout."""

    training_img_dir = source_root / spec.training_images_subdir
    training_label_dir = source_root / spec.training_labels_subdir
    testing_img_dir = source_root / spec.testing_images_subdir

    for image_path in sorted(training_img_dir.glob("*.nii.gz")):
        ensure_symlink(image_path, spec.training_images_output_dir / image_path.name)

    for label_path in sorted(training_label_dir.glob("*.nii.gz")):
        case_suffix = extract_digits(label_path.name)
        destination = spec.training_labels_output_dir / f"img{case_suffix}_label.nii.gz"
        ensure_symlink(label_path, destination)

    for image_path in sorted(testing_img_dir.glob("*.nii.gz")):
        ensure_symlink(image_path, spec.testing_images_output_dir / image_path.name)


def sync_btcv_dataset(source_root: Path, spec: BtcvOrganizationSpec) -> None:
    """Replace managed BTCV symlink trees with links from the current preserved source."""

    validate_managed_symlink_dirs(spec.managed_output_dirs)
    clear_managed_symlink_dirs(spec.managed_output_dirs)
    link_btcv_dataset(source_root, spec)


def sync_ous_dataset(
    source_root: Path,
    repo_root: Path,
    spec: OusOrganizationSpec,
    json_indent: int = 2,
) -> list[CaseInventoryRow]:
    """Plan and apply OUS relinking without clearing managed dirs up front."""

    policy = read_ous_case_policy(spec.policy_path)
    plan = plan_ous_relink(
        source_root=source_root,
        repo_root=repo_root,
        policy=policy,
        policy_path=spec.policy_path,
        spec=spec,
    )
    validate_managed_symlink_dirs(spec.managed_output_dirs)
    clear_managed_symlink_dirs(spec.managed_output_dirs)

    for operation in plan.link_operations:
        ensure_symlink(operation.image_source_path, operation.image_destination_path)
        ensure_symlink(operation.label_source_path, operation.label_destination_path)

    write_ous_inventory(
        rows=plan.inventory_rows,
        csv_path=spec.inventory_csv_path,
        json_path=spec.inventory_json_path,
        json_indent=json_indent,
    )
    return plan.inventory_rows


def plan_ous_relink(
    source_root: Path,
    repo_root: Path,
    policy: Mapping[int, OusCasePolicyEntry],
    policy_path: Path,
    spec: OusOrganizationSpec,
) -> OusRelinkPlan:
    """Validate the OUS source tree and build the relink plan up front."""

    inventory_rows: list[CaseInventoryRow] = []
    link_operations: list[OusLinkOperation] = []
    seen_case_dirs: dict[int, Path] = {}
    planned_destinations: dict[Path, Path] = {}

    for case_dir in sorted(path for path in source_root.iterdir() if path.is_dir()):
        case_id = extract_case_id(case_dir.name)
        if case_id is None:
            continue

        previous_case_dir = seen_case_dirs.get(case_id)
        if previous_case_dir is not None:
            raise OrganizationError(
                f"Duplicate OUS case_id {case_id} derived from {previous_case_dir} and {case_dir}"
            )
        seen_case_dirs[case_id] = case_dir

        image_path, label_path = find_nrrd_pair(case_dir)
        policy_entry = get_ous_case_policy(dict(policy), case_id, policy_path)
        nrrd_pair_status = (
            "present" if image_path is not None and label_path is not None else "missing"
        )
        canonical_image_path = ""
        canonical_label_path = ""

        if (
            image_path is not None
            and label_path is not None
            and should_link_ous_policy(policy_entry.status)
        ):
            status_spec = spec.status_specs.get(policy_entry.status)
            if status_spec is None:
                raise OrganizationError(
                    f"Missing OUS destination rule for policy status '{policy_entry.status}'"
                )

            basename = f"case_{case_id:03d}.nrrd"
            image_destination_path = status_spec.image_output_dir / basename
            label_destination_path = status_spec.label_output_dir / basename.replace(
                ".nrrd", status_spec.label_suffix
            )

            _register_planned_destination(
                planned_destinations,
                destination_path=image_destination_path,
                source_path=image_path,
            )
            _register_planned_destination(
                planned_destinations,
                destination_path=label_destination_path,
                source_path=label_path,
            )

            link_operations.append(
                OusLinkOperation(
                    image_source_path=image_path,
                    label_source_path=label_path,
                    image_destination_path=image_destination_path,
                    label_destination_path=label_destination_path,
                )
            )
            canonical_image_path = make_relative_to(image_destination_path, repo_root)
            canonical_label_path = make_relative_to(label_destination_path, repo_root)

        inventory_rows.append(
            CaseInventoryRow(
                case_id=case_id,
                case_name=case_dir.name,
                policy_status=policy_entry.status,
                nrrd_pair_status=nrrd_pair_status,
                note=policy_entry.note,
                image_source_path=make_relative_to(image_path, repo_root) if image_path else "",
                label_source_path=make_relative_to(label_path, repo_root) if label_path else "",
                canonical_image_path=canonical_image_path,
                canonical_label_path=canonical_label_path,
            )
        )

    return OusRelinkPlan(inventory_rows=inventory_rows, link_operations=link_operations)


def link_mesh_dataset(source_root: Path, spec: MeshOrganizationSpec) -> None:
    """Link STL meshes and optional centerlines into AAA mesh directories."""

    mesh_dir = source_root / spec.meshes_subdir
    for mesh_path in sorted(mesh_dir.glob("*.stl")):
        destination = spec.mesh_output_dir / f"{mesh_path.stem}_outer_sac.stl"
        ensure_symlink(mesh_path, destination)

    centerline_root = source_root / spec.centerlines_subdir
    if not centerline_root.exists():
        return

    for case_dir in sorted(path for path in centerline_root.iterdir() if path.is_dir()):
        for centerline_path in sorted(case_dir.glob("*.vtp")):
            destination = spec.centerline_output_dir / case_dir.name / centerline_path.name
            ensure_symlink(centerline_path, destination)


def sync_mesh_dataset(source_root: Path, spec: MeshOrganizationSpec) -> None:
    """Replace managed mesh symlink trees with links from the current preserved source."""

    validate_managed_symlink_dirs(spec.managed_output_dirs)
    clear_managed_symlink_dirs(spec.managed_output_dirs)
    link_mesh_dataset(source_root, spec)


def write_ous_inventory(
    rows: Sequence[CaseInventoryRow],
    csv_path: Path,
    json_path: Path,
    json_indent: int = 2,
) -> None:
    """Persist a case inventory describing reviewed and unreviewed OUS cases."""

    ensure_directory(csv_path.parent)
    ensure_directory(json_path.parent)

    fieldnames = list(CaseInventoryRow.__dataclass_fields__.keys())
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))

    json_path.write_text(
        json.dumps([asdict(row) for row in rows], indent=json_indent),
        encoding="utf-8",
    )


def write_organization_manifests(
    repo_root: Path,
    ct_specs: Sequence[CtManifestSpec],
    mesh_specs: Sequence[MeshManifestSpec],
    summary_path: Path,
    json_indent: int = 2,
) -> dict[str, int]:
    """Generate canonical manifests after local sources have been organized."""

    summary: dict[str, int] = {}

    for spec in ct_specs:
        records = discover_ct_records(
            images_dir=spec.images_dir,
            labels_dir=spec.labels_dir,
            cohort=spec.cohort,
            image_extensions=spec.image_extensions,
            label_suffixes=spec.label_suffixes,
            label_required=spec.label_required,
        )
        write_ct_manifest(spec.manifest_path, records, repo_root)
        summary[spec.summary_key] = len(records)

    for spec in mesh_specs:
        records = discover_mesh_records(
            meshes_dir=spec.meshes_dir,
            cohort=spec.cohort,
            mesh_extensions=spec.mesh_extensions,
            mesh_suffixes=spec.mesh_suffixes,
        )
        write_mesh_manifest(spec.manifest_path, records, repo_root)
        summary[spec.summary_key] = len(records)

    ensure_directory(summary_path.parent)
    summary_path.write_text(json.dumps(summary, indent=json_indent), encoding="utf-8")
    return summary


def ensure_symlink(source_path: Path, destination_path: Path) -> None:
    """Create or verify a symlink without duplicating large files."""

    ensure_directory(destination_path.parent)
    if destination_path.is_symlink():
        if destination_path.resolve() == source_path.resolve():
            return
        destination_path.unlink()
    elif destination_path.exists():
        raise FileExistsError(
            f"Destination already exists and is not a symlink: {destination_path}"
        )

    relative_target = Path(relpath(source_path.resolve(), start=destination_path.parent.resolve()))
    destination_path.symlink_to(relative_target)


def validate_managed_symlink_dirs(directories: Sequence[Path]) -> None:
    """Ensure managed canonical dirs only contain symlinks before clearing them."""

    for directory in directories:
        if not directory.exists():
            continue
        if not directory.is_dir():
            raise OrganizationError(f"Expected a managed directory at {directory}")

        for path in sorted(directory.rglob("*"), reverse=True):
            if path.is_symlink() or path.is_dir():
                continue
            raise OrganizationError(
                f"Expected only symlinks inside {directory}, found regular file {path}"
            )


def clear_managed_symlink_dirs(directories: Sequence[Path]) -> None:
    """Remove managed symlink trees without touching source files."""

    for directory in directories:
        clear_symlink_tree(directory)


def clear_symlink_tree(directory: Path) -> None:
    """Remove symlinks from a canonical directory tree."""

    if not directory.exists():
        return

    if not directory.is_dir():
        raise OrganizationError(f"Expected a directory at {directory}")

    for path in sorted(directory.rglob("*"), reverse=True):
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            with suppress(OSError):
                path.rmdir()
        else:
            raise OrganizationError(
                f"Expected only symlinks inside {directory}, found regular file {path}"
            )

    with suppress(OSError):
        directory.rmdir()


def find_nrrd_pair(case_dir: Path) -> tuple[Path | None, Path | None]:
    """Return the primary image NRRD and segmentation NRRD when exactly one pair exists."""

    nrrd_files = sorted(case_dir.glob("*.nrrd"))
    if not nrrd_files:
        return None, None

    label_candidates = [path for path in nrrd_files if "seg" in path.name.lower()]
    image_candidates = [path for path in nrrd_files if path not in label_candidates]

    if len(image_candidates) != 1 or len(label_candidates) != 1:
        return None, None

    return image_candidates[0], label_candidates[0]


def extract_case_id(case_name: str) -> int | None:
    """Extract the numeric case ID from a case directory name."""

    match = re.search(r"Case\s+(\d+)", case_name)
    return int(match.group(1)) if match else None


def extract_digits(name: str) -> str:
    """Extract the numeric suffix used in BTCV filenames."""

    match = re.search(r"(\d+)", name)
    if match is None:
        raise ValueError(f"Could not extract digits from {name}")
    return match.group(1)


def _register_planned_destination(
    planned_destinations: dict[Path, Path],
    destination_path: Path,
    source_path: Path,
) -> None:
    existing_source_path = planned_destinations.get(destination_path)
    if existing_source_path is not None and existing_source_path != source_path:
        raise OrganizationError(
            f"Multiple sources would link to the same destination {destination_path}: "
            f"{existing_source_path} and {source_path}"
        )
    planned_destinations[destination_path] = source_path


__all__ = [
    "BtcvOrganizationSpec",
    "CaseInventoryRow",
    "CtManifestSpec",
    "MeshManifestSpec",
    "MeshOrganizationSpec",
    "OrganizationError",
    "OrganizationReport",
    "OrganizerPaths",
    "OusLinkOperation",
    "OusOrganizationSpec",
    "OusRelinkPlan",
    "OusStatusSpec",
    "SourceDirectoryRule",
    "clear_managed_symlink_dirs",
    "ensure_symlink",
    "extract_case_id",
    "extract_digits",
    "find_nrrd_pair",
    "link_btcv_dataset",
    "link_mesh_dataset",
    "organize_local_sources",
    "plan_ous_relink",
    "prepare_source_directory",
    "sync_ous_dataset",
    "sync_btcv_dataset",
    "sync_mesh_dataset",
    "validate_managed_symlink_dirs",
    "write_organization_manifests",
    "write_ous_inventory",
]
