"""Offline, read-only parity check for two already-exported JSONL, Arrow IPC, or Parquet time series.

Each record has ``id``, ``revision``, ``timestamp`` and ``value``.
Identity fields must be nonempty strings. Values must be a finite number or an
explicit null. Missing/invalid values are never equal (including to null).
Only aggregate counts are returned or printed.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
from typing import Any


@dataclass(frozen=True)
class Summary:
    left_records: int
    right_records: int
    matched: int
    unequal: int
    left_only: int
    right_only: int
    left_duplicates: int
    right_duplicates: int
    left_invalid: int
    right_invalid: int

    @property
    def equal(self) -> bool:
        return not any((self.unequal, self.left_only, self.right_only,
                        self.left_duplicates, self.right_duplicates,
                        self.left_invalid, self.right_invalid))


_INVALID = object()
_MISSING = object()


def _value(record: dict[str, Any]) -> object:
    value = record.get("value", _MISSING)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return _INVALID
    try:
        return value if math.isfinite(value) else _INVALID
    except (OverflowError, ValueError):
        return _INVALID


def _read_arrow_export(path: Path, *, fmt: str) -> tuple[dict[tuple[str, str, str], object], int, int, int]:
    """Read-only Arrow IPC v2 or Parquet reader enforcing identical identity/value rules."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc
    import pyarrow.parquet as pq

    try:
        if fmt == "parquet":
            table = pq.read_table(str(path))
        else:
            with pa.memory_map(str(path), "r") as source:
                table = pa_ipc.open_file(source).read_all()
    except Exception as exc:
        raise OSError("cannot_read_arrow_export") from exc

    records: dict[tuple[str, str, str], object] = {}
    duplicates: set[tuple[str, str, str]] = set()
    count = invalid = 0
    required = ("id", "revision", "timestamp", "value")
    has_all_cols = all(col in table.column_names for col in required)

    if not has_all_cols:
        # Every row is invalid when required columns are missing, matching JSONL semantics.
        row_count = int(table.num_rows)
        return records, row_count, 0, row_count

    ids = table.column("id").to_pylist()
    revisions = table.column("revision").to_pylist()
    timestamps = table.column("timestamp").to_pylist()
    values = table.column("value").to_pylist()

    for rec_id, rev, ts, raw_val in zip(ids, revisions, timestamps, values):
        count += 1
        identity = (rec_id, rev, ts)
        if not all(isinstance(item, str) and item for item in identity):
            invalid += 1
            continue
        value = _value({"value": raw_val})
        if value is _INVALID:
            invalid += 1
        if identity in records:
            duplicates.add(identity)
        else:
            records[identity] = value

    for identity in duplicates:
        records[identity] = _INVALID
    return records, count, len(duplicates), invalid


def _read_export(path: Path) -> tuple[dict[tuple[str, str, str], object], int, int, int]:
    import os
    import tempfile
    if ".." in Path(path).parts:
        raise OSError("parent directory traversal rejected")
    real_path = os.path.realpath(os.fspath(path))
    cwd_root = os.path.realpath(os.getcwd())
    repo_root = os.path.realpath(str(Path(__file__).resolve().parents[1]))
    tmp_root = os.path.realpath(tempfile.gettempdir())
    if not (
        real_path.startswith(cwd_root + os.sep)
        or real_path.startswith(repo_root + os.sep)
        or real_path.startswith(tmp_root + os.sep)
    ):
        raise OSError("export path outside allowed local roots")
    safe_path = Path(real_path)
    suffix = safe_path.suffix.lower()
    if suffix in (".parquet", ".pq"):
        return _read_arrow_export(safe_path, fmt="parquet")
    if suffix in (".arrow", ".ipc", ".feather"):
        return _read_arrow_export(safe_path, fmt="arrow")
    records: dict[tuple[str, str, str], object] = {}
    duplicates: set[tuple[str, str, str]] = set()
    count = invalid = 0
    # Intentionally no project imports, state writes or path discovery.
    with open(real_path, "r", encoding="utf-8") as source:
        for line in source:
            count += 1
            try:
                record = json.loads(line, parse_constant=lambda _: _INVALID)
            except (ValueError, UnicodeError):
                invalid += 1
                continue
            if not isinstance(record, dict):
                invalid += 1
                continue
            identity = tuple(record.get(field) for field in ("id", "revision", "timestamp"))
            if not all(isinstance(item, str) and item for item in identity):
                invalid += 1
                continue
            value = _value(record)
            if value is _INVALID:
                invalid += 1
            if identity in records:
                duplicates.add(identity)
            else:
                records[identity] = value
    # Duplicate identities cannot be considered matched, even with equal values.
    for identity in duplicates:
        records[identity] = _INVALID
    return records, count, len(duplicates), invalid


def compare_exports(left: Path, right: Path) -> Summary:
    """Compare local exports without modifying either; never return record data."""
    left_rows, left_count, left_dup, left_bad = _read_export(Path(left))
    right_rows, right_count, right_dup, right_bad = _read_export(Path(right))
    common = left_rows.keys() & right_rows.keys()
    matched = sum(left_rows[key] is not _INVALID and right_rows[key] is not _INVALID
                  and left_rows[key] == right_rows[key] for key in common)
    return Summary(left_count, right_count, matched, len(common) - matched,
                   len(left_rows.keys() - right_rows.keys()),
                   len(right_rows.keys() - left_rows.keys()),
                   left_dup, right_dup, left_bad, right_bad)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare two local JSONL time-series exports (aggregate output only).")
    parser.add_argument("left", type=Path, help="first existing local JSONL file")
    parser.add_argument("right", type=Path, help="second existing local JSONL file")
    args = parser.parse_args(argv)
    try:
        summary = compare_exports(args.left, args.right)
    except (OSError, UnicodeError) as error:
        # File errors can include sensitive paths/content: deliberately do not echo them.
        print(json.dumps({"error": "cannot_read_export"}))
        return 2
    print(json.dumps({field: getattr(summary, field) for field in Summary.__dataclass_fields__}
                     | {"equal": summary.equal}, sort_keys=True))
    return 0 if summary.equal else 1


if __name__ == "__main__":
    sys.exit(main())
