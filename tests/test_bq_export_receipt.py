"""Offline CLI receipt contract; synthetic local backup fixtures only."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reports" / "check_bq_export_subset.py"
KEYS = {"matched", "missing", "changed", "extra", "export_errors"}


def _backup(root: Path, records: dict, *, raw: bytes | None = None) -> bytes:
    (root / "bigquery").mkdir()
    manifest = raw if raw is not None else json.dumps({"bigquery": records}, indent=2).encode()
    (root / "MANIFEST.json").write_bytes(manifest)
    return manifest


def _record(name: str, contents: bytes) -> dict:
    return {"file": name, "rows_exported": 1, "bytes": len(contents),
            "sha256": hashlib.sha256(contents).hexdigest()}


def _run(root: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), str(root), *options],
                          capture_output=True, text=True, check=False, timeout=15)


def _receipt(completed: subprocess.CompletedProcess[str], raw: bytes, counts: dict) -> None:
    assert completed.returncode == (1 if any(counts[k] for k in ("missing", "changed", "export_errors")) else 0)
    assert completed.stderr == ""
    payload = json.loads(completed.stdout)
    assert payload == {"schema_version": 1, "scope": "local_backup_files",
                       "manifest_sha256": hashlib.sha256(raw).hexdigest(), "counts": counts}
    assert set(payload["counts"]) == KEYS
    assert all(type(value) is int for value in payload["counts"].values())
    assert completed.stdout.count("\n") == 1


def test_receipt_success_counts_extra_without_failing(tmp_path: Path) -> None:
    contents = b'[ {"private_fixture": 1} ]'
    raw = _backup(tmp_path, {"private_table_marker": _record("private_name_marker.json", contents)},
                  raw=(b'{ "bigquery" : {"private_table_marker": ' +
                       json.dumps(_record("private_name_marker.json", contents)).encode() + b'} }\n'))
    (tmp_path / "bigquery" / "private_name_marker.json").write_bytes(contents)
    (tmp_path / "bigquery" / "private_extra_marker.json").write_bytes(b"[]")
    result = _run(tmp_path, "--receipt")
    _receipt(result, raw, dict(matched=1, missing=0, changed=0, extra=1, export_errors=0))
    assert "private_name_marker" not in result.stdout
    assert "private_extra_marker" not in result.stdout
    assert str(tmp_path) not in result.stdout + result.stderr


def test_receipt_manifested_error_exit_one(tmp_path: Path) -> None:
    expected = b'{"x":0}'
    changed = b'{"x":1}'
    raw = _backup(tmp_path, {"d.changed": _record("private_changed_marker.json", expected),
                             "d.missing": _record("private_missing_marker.json", b"[]"),
                             "d.failed": {"rows_exported": 0, "error": "private_failure_marker"}})
    (tmp_path / "bigquery" / "private_changed_marker.json").write_bytes(changed)
    result = _run(tmp_path, "--receipt")
    _receipt(result, raw, dict(matched=0, missing=1, changed=1, extra=0, export_errors=1))
    for marker in ("private_changed_marker", "private_missing_marker", "private_failure_marker", str(tmp_path)):
        assert marker not in result.stdout + result.stderr


@pytest.mark.parametrize("raw", [b"{not-json", b'{"bigquery":{}}',
                                     b'{"bigquery":{"d":{},"d":{}}}'])
def test_invalid_manifest_exit_two_without_receipt(tmp_path: Path, raw: bytes) -> None:
    _backup(tmp_path, {}, raw=raw)
    result = _run(tmp_path, "--receipt")
    assert result.returncode == 2
    assert result.stdout == ""
    assert str(tmp_path) not in result.stderr
    assert raw.decode(errors="replace") not in result.stderr


def test_default_cli_remains_flat_counts_no_receipt(tmp_path: Path) -> None:
    contents = b"[]"
    _backup(tmp_path, {"d.t": _record("private_name_marker.json", contents)})
    (tmp_path / "bigquery" / "private_name_marker.json").write_bytes(contents)
    result = _run(tmp_path)
    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == dict(matched=1, missing=0, changed=0,
                                             extra=0, export_errors=0)
    assert "schema_version" not in result.stdout
    assert "manifest_sha256" not in result.stdout
    assert "private_name_marker" not in result.stdout
    assert str(tmp_path) not in result.stdout
