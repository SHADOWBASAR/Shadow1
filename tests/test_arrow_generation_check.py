"""Temporary in-memory fixtures only; no production graph or SQLite access."""
import json

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from scripts.monitoring.arrow_generation_check import (
    EDGE_SCHEMA, check_snapshot, validate_source_rows,
)

GEN = "fixture-generation-2"
ROWS = [
    {"src": "a", "dst": "b", "weight": 0.0, "generation": GEN},
    {"src": "b", "dst": "c", "weight": None, "generation": GEN},
]


def _fixture(tmp_path, *, json_rows=None, arrow_rows=None, json_gen=GEN,
             arrow_gen=GEN, metadata=True):
    source = tmp_path / "edges.json"
    source.write_text(json.dumps({"generation": json_gen,
                                  "rows": ROWS if json_rows is None else json_rows}), encoding="utf-8")
    target = tmp_path / "edges.arrow"
    schema = EDGE_SCHEMA.with_metadata({b"generation": arrow_gen.encode()}) if metadata else EDGE_SCHEMA
    table = pa.Table.from_pylist(ROWS if arrow_rows is None else arrow_rows, schema=schema)
    with pa.OSFile(str(target), "wb") as output:
        with ipc.new_file(output, table.schema) as writer:
            writer.write_table(table)
    return source, target


def test_matching_reordered_rows_and_nullable_weight(tmp_path):
    source, target = _fixture(tmp_path, arrow_rows=list(reversed(ROWS)))
    assert check_snapshot(source, target, GEN) == 2
    assert ROWS[0]["weight"] == 0.0 and ROWS[1]["weight"] is None


@pytest.mark.parametrize("change", ["json", "arrow", "both", "missing"])
def test_required_generation_headers_fail_closed(tmp_path, change):
    source, target = _fixture(tmp_path, json_gen="old" if change in ("json", "both") else GEN,
                              arrow_gen="old" if change in ("arrow", "both") else GEN,
                              metadata=change != "missing")
    with pytest.raises(ValueError, match="generation"):
        check_snapshot(source, target, GEN)


def test_missing_expected_generation_rejected(tmp_path):
    source, target = _fixture(tmp_path)
    with pytest.raises(ValueError, match="generation"):
        check_snapshot(source, target, "")


def test_row_generation_mismatch(tmp_path):
    source, target = _fixture(tmp_path, arrow_rows=[ROWS[0], {**ROWS[1], "generation": "old"}])
    with pytest.raises(ValueError, match="row.*generation"):
        check_snapshot(source, target, GEN)


@pytest.mark.parametrize("side", ["json", "arrow-source"])
def test_missing_pre_conversion_key_not_mistaken_for_null(tmp_path, side):
    missing = [{**ROWS[0]}, {k: v for k, v in ROWS[1].items() if k != "weight"}]
    if side == "arrow-source":
        with pytest.raises(ValueError, match="missing"):
            validate_source_rows(missing, GEN)
        # Explicitly demonstrate why validation after Arrow conversion is too late.
        assert pa.Table.from_pylist(missing, schema=EDGE_SCHEMA).to_pylist()[1]["weight"] is None
    else:
        source, target = _fixture(tmp_path, json_rows=missing)
        with pytest.raises(ValueError, match="missing"):
            check_snapshot(source, target, GEN)


@pytest.mark.parametrize("side", ["json", "arrow"])
def test_duplicate_edges_not_hidden_by_mapping(tmp_path, side):
    duplicated = ROWS + [ROWS[0]]
    source, target = _fixture(tmp_path, json_rows=duplicated if side == "json" else None,
                              arrow_rows=duplicated if side == "arrow" else None)
    with pytest.raises(ValueError, match="duplicate"):
        check_snapshot(source, target, GEN)


def test_null_and_zero_are_distinct(tmp_path):
    source, target = _fixture(tmp_path, arrow_rows=[ROWS[0], {**ROWS[1], "weight": 0.0}])
    with pytest.raises(ValueError, match="edges mismatch"):
        check_snapshot(source, target, GEN)


def test_malformed_schema_rejected(tmp_path):
    source, target = _fixture(tmp_path)
    schema = pa.schema([("src", pa.string()), ("dst", pa.string()),
                        ("weight", pa.int64()), ("generation", pa.string())],
                       metadata={b"generation": GEN.encode()})
    table = pa.Table.from_pylist([{**ROWS[0], "weight": 0}], schema=schema)
    with pa.OSFile(str(target), "wb") as output:
        with ipc.new_file(output, schema) as writer:
            writer.write_table(table)
    with pytest.raises(ValueError, match="schema"):
        check_snapshot(source, target, GEN)


def test_reject_repeated_json_keys(tmp_path):
    source, target = _fixture(tmp_path)
    source.write_text('{"generation":"%s","generation":"%s","rows":[]}' % (GEN, GEN), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON key"):
        check_snapshot(source, target, GEN)
