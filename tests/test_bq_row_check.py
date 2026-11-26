"""Offline row-count receipt regressions using only synthetic local JSON exports."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reports" / "check_bq_export_subset.py"
BASE_COUNTS = dict(matched=1, missing=0, changed=0, extra=0, export_errors=0)


def _run(tmp_path: Path, contents: bytes, *, expected: bytes | None = None,
         rows_exported: object = 1, include_rows: bool = True,
         options: tuple[str, ...] = ("--receipt", "--check-rows")) -> subprocess.CompletedProcess[str]:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    (folder / "private_fixture.json").write_bytes(contents)
    bound = contents if expected is None else expected
    record = {"file": "private_fixture.json", "bytes": len(bound),
              "sha256": hashlib.sha256(bound).hexdigest()}
    if include_rows:
        record["rows_exported"] = rows_exported
    (tmp_path / "MANIFEST.json").write_text(
        json.dumps({"bigquery": {"fixture.table": record}}), encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(tmp_path), *options],
                          capture_output=True, text=True, timeout=15, check=False)


def _assert_rows(result: subprocess.CompletedProcess[str], *, status: int,
                 matched: int, changed: int, verified: int, mismatched: int,
                 unavailable: int) -> None:
    assert result.returncode == status, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == 1
    assert payload["scope"] == "local_backup_files"
    assert len(payload["manifest_sha256"]) == 64
    assert payload["counts"] == {**BASE_COUNTS, "matched": matched, "changed": changed}
    assert payload["row_counts"] == {"verified": verified, "mismatched": mismatched,
                                      "unavailable": unavailable}
    assert all(type(count) is int for count in payload["row_counts"].values())
    assert "private_fixture" not in result.stdout


def test_hash_matching_array_with_wrong_rows_mismatches(tmp_path: Path) -> None:
    result = _run(tmp_path, b'[{"id":1},{"id":2}]', rows_exported=1)
    _assert_rows(result, status=1, matched=1, changed=0,
                 verified=0, mismatched=1, unavailable=0)


def test_empty_array_with_zero_rows_verifies(tmp_path: Path) -> None:
    result = _run(tmp_path, b"[]", rows_exported=0)
    _assert_rows(result, status=0, matched=1, changed=0,
                 verified=1, mismatched=0, unavailable=0)


def test_missing_rows_exported_is_unavailable(tmp_path: Path) -> None:
    result = _run(tmp_path, b"[]", include_rows=False)
    _assert_rows(result, status=1, matched=1, changed=0,
                 verified=0, mismatched=0, unavailable=1)


def test_changed_file_cannot_prove_rows(tmp_path: Path) -> None:
    result = _run(tmp_path, b'[{"id":2}]', expected=b'[{"id":1}]', rows_exported=1)
    _assert_rows(result, status=1, matched=0, changed=1,
                 verified=0, mismatched=0, unavailable=1)


def test_no_new_output_without_option(tmp_path: Path) -> None:
    result = _run(tmp_path, b"[]", rows_exported=99, options=("--receipt",))
    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout)["counts"] == BASE_COUNTS
    assert "row_counts" not in json.loads(result.stdout)


def test_default_output_remains_flat_counts(tmp_path: Path) -> None:
    result = _run(tmp_path, b"[]", rows_exported=99, options=())
    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == BASE_COUNTS


def test_check_rows_requires_receipt(tmp_path: Path) -> None:
    result = _run(tmp_path, b"[]", rows_exported=0, options=("--check-rows",))
    assert result.returncode != 0
    assert result.stdout == ""


@pytest.mark.parametrize("contents", [b"{}", b"not-json", b"[1,2] trailing"])
def test_non_array_or_invalid_json_cannot_prove_rows(tmp_path: Path, contents: bytes) -> None:
    result = _run(tmp_path, contents, rows_exported=0)
    _assert_rows(result, status=1, matched=1, changed=0,
                 verified=0, mismatched=0, unavailable=1)
