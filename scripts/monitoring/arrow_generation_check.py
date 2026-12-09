"""Read-only, generation-bound comparison of a JSON edge snapshot and Arrow IPC file.

This checks a supplied snapshot, not the broader SHADOW five-stream schema or
production state. In particular, missing source keys must be rejected *before*
Arrow's mapping-to-table conversion, which otherwise fills them with nulls.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.ipc as ipc

EDGE_SCHEMA = pa.schema(
    [("src", pa.string()), ("dst", pa.string()),
     ("weight", pa.float64()), ("generation", pa.string())]
)
_FIELDS = frozenset(EDGE_SCHEMA.names)


def _generation(value: Any, expected: str, where: str) -> None:
    if type(value) is not str or not value or value != expected:
        raise ValueError(f"{where} generation mismatch")


def _index(rows: Any, expected: str, where: str) -> dict[tuple[str, str], float | None]:
    if not isinstance(rows, list):
        raise ValueError(f"{where} rows must be a list")
    result: dict[tuple[str, str], float | None] = {}
    for number, row in enumerate(rows):
        if not isinstance(row, dict) or row.keys() != _FIELDS:
            raise ValueError(f"{where} row {number}: missing or unexpected field")
        _generation(row["generation"], expected, f"{where} row {number}")
        key = (row["src"], row["dst"])
        if any(type(component) is not str or not component for component in key):
            raise ValueError(f"{where} row {number}: invalid edge key")
        if key in result:
            raise ValueError(f"{where} row {number}: duplicate edge")
        weight = row["weight"]
        if weight is not None and type(weight) is not float:
            raise ValueError(f"{where} row {number}: weight must be float or null")
        result[key] = weight
    return result


def validate_source_rows(rows: Sequence[Mapping[str, Any]], expected_generation: str) -> None:
    """Call on original Python mappings *before* pa.Table.from_pylist().

    Rechecking a decoded Arrow file cannot recover a key omitted at encoding.
    """
    _generation(expected_generation, expected_generation, "expected")
    _index(list(rows), expected_generation, "Arrow source")


def check_snapshot(json_path: str | Path, arrow_path: str | Path, expected_generation: str) -> int:
    """Compare existing local files without writing or opening any DB; return edge count.

    Only Arrow IPC *file* format and exact four-column schema are accepted.
    The caller must supply an independently trusted, nonempty generation.
    """
    _generation(expected_generation, expected_generation, "expected")
    json_path, arrow_path = Path(json_path), Path(arrow_path)
    with json_path.open("r", encoding="utf-8") as source:
        def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"duplicate JSON key: {key}")
                result[key] = value
            return result

        document = json.load(source, object_pairs_hook=unique_pairs)
    if not isinstance(document, dict) or set(document) != {"generation", "rows"}:
        raise ValueError("JSON snapshot requires generation and rows")
    _generation(document["generation"], expected_generation, "JSON header")
    json_edges = _index(document["rows"], expected_generation, "JSON")
    with pa.memory_map(str(arrow_path), "r") as mapped:
        reader = ipc.open_file(mapped)
        schema = reader.schema
        metadata = schema.metadata or {}
        if set(metadata) != {b"generation"}:
            raise ValueError("Arrow header requires generation metadata")
        _generation(metadata[b"generation"].decode("utf-8"), expected_generation, "Arrow header")
        if not schema.equals(EDGE_SCHEMA, check_metadata=False):
            raise ValueError("Arrow edge schema mismatch")
        arrow_edges = _index(reader.read_all().to_pylist(), expected_generation, "Arrow")
    if json_edges != arrow_edges:
        raise ValueError("snapshot edges mismatch")
    return len(json_edges)
