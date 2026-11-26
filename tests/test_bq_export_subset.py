"""Local synthetic checks for the offline BigQuery export subset comparator.

No cloud clients, production exports, or graph/database stores are used. The
manifest is inventory evidence, not an E2/E3 finding (Master §49.12).
"""

import hashlib
import json
from pathlib import Path

import pytest

from scripts.reports.check_bq_export_subset import compare


def _manifest(root: Path, records: dict[str, dict[str, object]]) -> None:
    (root / "MANIFEST.json").write_text(
        json.dumps({"bigquery": records}), encoding="utf-8"
    )


def _record(filename: str, payload: bytes, *, rows: int = 1) -> dict[str, object]:
    return {
        "file": filename,
        "rows_exported": rows,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def test_compare_classifies_and_sorts_filenames(tmp_path: Path) -> None:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    present = {
        "z_match.json": b'[{"id":9}]',
        "a_match.json": b'[{"id":1}]',
        "c_changed.json": b'[{"id":3}]',
    }
    for filename, payload in present.items():
        (folder / filename).write_bytes(payload)
    records = {
        "dataset.z": _record("z_match.json", present["z_match.json"]),
        "dataset.m": _record("m_missing.json", b'[{"id":8}]'),
        "dataset.c": _record("c_changed.json", b'[{"id":0}]'),
        "dataset.a": _record("a_match.json", present["a_match.json"]),
    }
    _manifest(tmp_path, records)
    (folder / "y_extra.json").write_bytes(b"[]")
    (folder / "b_extra.json").write_bytes(b"[]")

    result = compare(tmp_path)
    assert result["matched"] == ["a_match.json", "z_match.json"]
    assert result["changed"] == ["c_changed.json"]
    assert result["missing"] == ["m_missing.json"]
    assert result["extra"] == ["b_extra.json", "y_extra.json"]


def test_compare_detects_wrong_sha_with_matching_byte_count(tmp_path: Path) -> None:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    expected = b'[{"id":1}]'
    actual = b'[{"id":2}]'
    assert len(expected) == len(actual)
    (folder / "same_size.json").write_bytes(actual)
    _manifest(tmp_path, {"dataset.table": _record("same_size.json", expected)})

    result = compare(tmp_path)
    assert result["matched"] == []
    assert result["changed"] == ["same_size.json"]
    assert result["missing"] == []
    assert result["extra"] == []


def test_export_error_is_not_empty_or_missing_file(tmp_path: Path) -> None:
    (tmp_path / 'bigquery').mkdir()
    _manifest(tmp_path, {'d.failed': {'rows_exported': 0, 'error': 'fixture failure'}})
    result = compare(tmp_path)
    assert result['export_errors'] == ['d.failed']
    assert not any(result[k] for k in ('matched', 'changed', 'missing', 'extra'))


@pytest.mark.parametrize("unsafe_name", ["../x", "../../outside.json", "folder/child.json"])
def test_compare_rejects_unsafe_manifest_filename(tmp_path: Path, unsafe_name: str) -> None:
    (tmp_path / "bigquery").mkdir()
    _manifest(tmp_path, {"dataset.table": _record(unsafe_name, b"[]")})
    with pytest.raises(ValueError):
        compare(tmp_path)


def test_compare_rejects_duplicate_filename_for_two_tables(tmp_path: Path) -> None:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    payload = b"[]"
    (folder / "shared.json").write_bytes(payload)
    _manifest(tmp_path, {
        "dataset.first": _record("shared.json", payload),
        "dataset.second": _record("shared.json", payload),
    })
    with pytest.raises(ValueError):
        compare(tmp_path)
