"""CSV-backed case policy for the local OUS dataset."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

ALLOWED_OUS_POLICY_STATUSES = {"healthy", "aaa", "pending_review", "exclude", "unsegmented"}


class OusCasePolicyError(RuntimeError):
    """Raised when the OUS case policy file is missing or malformed."""


@dataclass(frozen=True, slots=True)
class OusCasePolicyEntry:
    """One explicit decision about how a local OUS case should be treated."""

    case_id: int
    status: str
    note: str = ""


def should_link_ous_policy(status: str) -> bool:
    """Return whether an OUS policy status should become part of the active dataset."""

    return status in {"healthy", "aaa"}


def read_ous_case_policy(policy_path: str | Path) -> dict[int, OusCasePolicyEntry]:
    """Read and validate the OUS case policy CSV."""

    path = Path(policy_path)
    if not path.exists():
        raise OusCasePolicyError(f"OUS case policy file does not exist: {path}")

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise OusCasePolicyError(f"OUS case policy file is missing a header row: {path}")

        normalized_fieldnames = [field.strip() if field else "" for field in reader.fieldnames]
        if any(not field for field in normalized_fieldnames):
            raise OusCasePolicyError(f"OUS case policy file contains a blank header column: {path}")

        duplicate_columns = sorted(
            {field for field in normalized_fieldnames if normalized_fieldnames.count(field) > 1}
        )
        if duplicate_columns:
            raise OusCasePolicyError(
                f"OUS case policy file contains duplicate header columns: {duplicate_columns}"
            )

        reader.fieldnames = normalized_fieldnames

        required_columns = {"case_id", "status"}
        missing_columns = required_columns.difference(normalized_fieldnames)
        if missing_columns:
            raise OusCasePolicyError(
                f"OUS case policy file is missing required columns: {sorted(missing_columns)}"
            )

        policy: dict[int, OusCasePolicyEntry] = {}
        for row in reader:
            if None in row:
                raise OusCasePolicyError(
                    f"OUS case policy row has more values than headers in {path}: {row[None]}"
                )

            raw_case_id = (row.get("case_id") or "").strip()
            raw_status = (row.get("status") or "").strip()
            note = (row.get("note") or "").strip()

            if not raw_case_id:
                raise OusCasePolicyError(f"Encountered a blank case_id in {path}")

            try:
                case_id = int(raw_case_id)
            except ValueError as error:
                raise OusCasePolicyError(
                    f"Invalid case_id '{raw_case_id}' in OUS case policy {path}"
                ) from error

            if raw_status not in ALLOWED_OUS_POLICY_STATUSES:
                raise OusCasePolicyError(
                    f"Invalid OUS case policy status '{raw_status}' for case {case_id} in {path}. "
                    f"Allowed values: {sorted(ALLOWED_OUS_POLICY_STATUSES)}"
                )

            if case_id in policy:
                raise OusCasePolicyError(f"Duplicate case_id {case_id} in OUS case policy {path}")

            policy[case_id] = OusCasePolicyEntry(case_id=case_id, status=raw_status, note=note)

    return policy


def get_ous_case_policy(
    policy: dict[int, OusCasePolicyEntry],
    case_id: int,
    policy_path: str | Path,
) -> OusCasePolicyEntry:
    """Return the explicit policy for one case or raise a helpful error."""

    try:
        return policy[case_id]
    except KeyError as error:
        raise OusCasePolicyError(
            f"Case {case_id} is missing from OUS case policy {policy_path}. "
            "Add an explicit status before organizing data."
        ) from error
