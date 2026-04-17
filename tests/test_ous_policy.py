from pathlib import Path

import pytest

from aaa_synth.data.ous_policy import (
    OusCasePolicyError,
    get_ous_case_policy,
    read_ous_case_policy,
    should_link_ous_policy,
)


def test_read_ous_case_policy_reads_entries(tmp_path: Path) -> None:
    policy_path = tmp_path / "ous_case_policy.csv"
    policy_path.write_text(
        "case_id,status,note\n1,aaa,AAA porto\n7,healthy,Host candidate\n",
        encoding="utf-8",
    )

    policy = read_ous_case_policy(policy_path)

    assert policy[1].status == "aaa"
    assert policy[7].note == "Host candidate"


def test_read_ous_case_policy_rejects_invalid_status(tmp_path: Path) -> None:
    policy_path = tmp_path / "ous_case_policy.csv"
    policy_path.write_text("case_id,status,note\n1,maybe,unknown\n", encoding="utf-8")

    with pytest.raises(OusCasePolicyError):
        read_ous_case_policy(policy_path)


def test_read_ous_case_policy_rejects_blank_header_column(tmp_path: Path) -> None:
    policy_path = tmp_path / "ous_case_policy.csv"
    policy_path.write_text("case_id,,note\n1,aaa,AAA porto\n", encoding="utf-8")

    with pytest.raises(OusCasePolicyError, match="blank header column"):
        read_ous_case_policy(policy_path)


def test_read_ous_case_policy_rejects_duplicate_header_columns(tmp_path: Path) -> None:
    policy_path = tmp_path / "ous_case_policy.csv"
    policy_path.write_text("case_id,status,status\n1,aaa,duplicate\n", encoding="utf-8")

    with pytest.raises(OusCasePolicyError, match="duplicate header columns"):
        read_ous_case_policy(policy_path)


def test_read_ous_case_policy_rejects_rows_wider_than_header(tmp_path: Path) -> None:
    policy_path = tmp_path / "ous_case_policy.csv"
    policy_path.write_text("case_id,status\n1,aaa,extra\n", encoding="utf-8")

    with pytest.raises(OusCasePolicyError, match="more values than headers"):
        read_ous_case_policy(policy_path)


def test_get_ous_case_policy_requires_explicit_case_entry(tmp_path: Path) -> None:
    policy_path = tmp_path / "ous_case_policy.csv"
    policy_path.write_text("case_id,status,note\n1,aaa,AAA porto\n", encoding="utf-8")
    policy = read_ous_case_policy(policy_path)

    with pytest.raises(OusCasePolicyError):
        get_ous_case_policy(policy, case_id=2, policy_path=policy_path)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("healthy", True),
        ("aaa", True),
        ("pending_review", False),
        ("exclude", False),
        ("unsegmented", False),
    ],
)
def test_should_link_ous_policy(status: str, expected: bool) -> None:
    assert should_link_ous_policy(status) is expected
