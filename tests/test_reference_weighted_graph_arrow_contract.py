"""Reference Contract Test: Neutral Weighted Graph -> Arrow IPC -> Python Reader -> Leontief Resolvent.

Verifies end-to-end data integrity for the canonical Arrow IPC weighted graph contract:
- Schema: source_id (str), target_id (str), weight (f64), direction (str), provenance (str), schema_version (str)
- Transport: pyarrow.ipc RecordBatchFileWriter / StreamReader
- Numerical reference: Directed out-degree row sums and Leontief resolvent (I - alpha*W)^(-1) * b
- Negative test suite: Corrupted/missing columns, wrong data types, renamed fields, invalid values.
"""
import io
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

SCHEMA_VERSION = "2026-12-11.v1"

REFERENCE_ARROW_SCHEMA = pa.schema([
    pa.field("source_id", pa.string(), nullable=False),
    pa.field("target_id", pa.string(), nullable=False),
    pa.field("weight", pa.float64(), nullable=False),
    pa.field("direction", pa.string(), nullable=False),
    pa.field("provenance", pa.string(), nullable=False),
    pa.field("schema_version", pa.string(), nullable=False),
])

CANONICAL_EDGES = [
    {"source_id": "v0", "target_id": "v1", "weight": 0.5, "direction": "DIRECTED", "provenance": "synthetic_neutral_ref", "schema_version": SCHEMA_VERSION},
    {"source_id": "v1", "target_id": "v2", "weight": 0.4, "direction": "DIRECTED", "provenance": "synthetic_neutral_ref", "schema_version": SCHEMA_VERSION},
    {"source_id": "v1", "target_id": "v3", "weight": 0.1, "direction": "DIRECTED", "provenance": "synthetic_neutral_ref", "schema_version": SCHEMA_VERSION},
    {"source_id": "v2", "target_id": "v3", "weight": 0.3, "direction": "DIRECTED", "provenance": "synthetic_neutral_ref", "schema_version": SCHEMA_VERSION},
    {"source_id": "v3", "target_id": "v0", "weight": 0.2, "direction": "DIRECTED", "provenance": "synthetic_neutral_ref", "schema_version": SCHEMA_VERSION},
]

EXPECTED_ROW_SUMS = {
    "v0": 0.5,
    "v1": 0.5,
    "v2": 0.3,
    "v3": 0.2,
}

EXPECTED_RESOLVENT_ALPHA_05 = np.array([
    1.3226452905811623,
    1.2905811623246493,
    1.1698396793587175,
    1.1322645290581162,
], dtype=np.float64)


def validate_reference_graph_schema(schema: pa.Schema) -> None:
    """Strictly assert that the schema matches the exact reference contract."""
    expected_fields = {
        "source_id": pa.string(),
        "target_id": pa.string(),
        "weight": pa.float64(),
        "direction": pa.string(),
        "provenance": pa.string(),
        "schema_version": pa.string(),
    }
    field_names = [f.name for f in schema]
    for name, exp_type in expected_fields.items():
        if name not in field_names:
            raise KeyError(f"Contract violation: Missing required field '{name}' in Arrow schema. Found: {field_names}")
        f = schema.field(name)
        if f.type != exp_type:
            raise TypeError(f"Contract violation: Field '{name}' has type {f.type}, expected {exp_type}")
        if f.nullable:
            raise ValueError(f"Contract violation: Field '{name}' must be non-nullable")
    if len(schema) != len(expected_fields):
        raise ValueError(f"Contract violation: Schema has unexpected fields. Expected {list(expected_fields.keys())}, found {field_names}")


def export_reference_weighted_graph_to_ipc(edges: list[dict], sink) -> None:
    """Serialize graph edge records into Arrow IPC format conforming to REFERENCE_ARROW_SCHEMA."""
    cols: dict[str, list] = {name: [] for name in REFERENCE_ARROW_SCHEMA.names}
    for i, edge in enumerate(edges):
        for name in REFERENCE_ARROW_SCHEMA.names:
            if name not in edge:
                raise KeyError(f"Row {i} is missing required column '{name}'")
            cols[name].append(edge[name])

    # Validate weight domain
    for w in cols["weight"]:
        if not isinstance(w, (int, float)) or np.isnan(w) or w < 0.0:
            raise ValueError(f"Contract violation: Invalid edge weight {w}. Must be non-negative real.")

    arrays = [
        pa.array(cols["source_id"], type=pa.string()),
        pa.array(cols["target_id"], type=pa.string()),
        pa.array(cols["weight"], type=pa.float64()),
        pa.array(cols["direction"], type=pa.string()),
        pa.array(cols["provenance"], type=pa.string()),
        pa.array(cols["schema_version"], type=pa.string()),
    ]
    table = pa.Table.from_arrays(arrays, schema=REFERENCE_ARROW_SCHEMA)
    with ipc.new_file(sink, REFERENCE_ARROW_SCHEMA) as writer:
        writer.write_table(table)


def read_reference_weighted_graph_from_ipc(source) -> pa.Table:
    """Read and validate Arrow IPC stream/file into a PyArrow Table."""
    with ipc.open_file(source) as reader:
        validate_reference_graph_schema(reader.schema)
        table = reader.read_all()
        validate_reference_graph_schema(table.schema)
        # Check domain constraints
        weights = table["weight"].to_pylist()
        for w in weights:
            if w is None or np.isnan(w) or w < 0.0:
                raise ValueError(f"Read invalid weight: {w}")
        return table


def compute_leontief_resolvent(table: pa.Table, alpha: float = 0.5, b: np.ndarray | None = None) -> tuple[np.ndarray, dict[str, float]]:
    """Compute (I - alpha*W)^(-1) * b and directed out-degree row sums."""
    rows = table.to_pylist()
    nodes = sorted(list({r["source_id"] for r in rows} | {r["target_id"] for r in rows}))
    node_to_idx = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    W = np.zeros((n, n), dtype=np.float64)
    row_sums: dict[str, float] = {node: 0.0 for node in nodes}

    for r in rows:
        u = node_to_idx[r["source_id"]]
        v = node_to_idx[r["target_id"]]
        w = float(r["weight"])
        W[u, v] += w
        row_sums[r["source_id"]] += w

    if b is None:
        b = np.ones(n, dtype=np.float64)

    I = np.eye(n, dtype=np.float64)
    M = I - alpha * W
    x = np.linalg.solve(M, b)
    return x, row_sums


# ==============================================================================
# Positive Acceptance Tests
# ==============================================================================

def test_reference_arrow_ipc_export_and_read_roundtrip(tmp_path: Path):
    """Test standard roundtrip through Arrow IPC file on disk."""
    ipc_file = tmp_path / "reference_graph.arrow"
    with ipc_file.open("wb") as f:
        export_reference_weighted_graph_to_ipc(CANONICAL_EDGES, f)

    assert ipc_file.exists() and ipc_file.stat().st_size > 0

    with ipc_file.open("rb") as f:
        table = read_reference_weighted_graph_from_ipc(f)

    assert table.num_rows == len(CANONICAL_EDGES)
    assert table.schema.equals(REFERENCE_ARROW_SCHEMA)


def test_reference_numerical_resolvent_and_row_sums():
    """Verify directed out-degree row sums and Leontief resolvent against analytical tolerances."""
    buf = io.BytesIO()
    export_reference_weighted_graph_to_ipc(CANONICAL_EDGES, buf)
    buf.seek(0)
    table = read_reference_weighted_graph_from_ipc(buf)

    x, row_sums = compute_leontief_resolvent(table, alpha=0.5)

    # 1. Check row sums
    for node, expected_sum in EXPECTED_ROW_SUMS.items():
        assert np.isclose(row_sums[node], expected_sum, atol=1e-12), f"Mismatch in row sum for {node}"

    # 2. Check Leontief resolvent x = (I - 0.5*W)^(-1) * [1, 1, 1, 1]
    assert np.allclose(x, EXPECTED_RESOLVENT_ALPHA_05, atol=1e-10), f"Resolvent mismatch: {x} vs {EXPECTED_RESOLVENT_ALPHA_05}"


# ==============================================================================
# Mandatory Negative & Schema Corruption Tests
# ==============================================================================

def test_negative_missing_column_fails_export():
    """Omitting a required column must fail fail-closed at export."""
    corrupted_edges = [
        {"source_id": "v0", "weight": 0.5, "direction": "DIRECTED", "provenance": "p", "schema_version": SCHEMA_VERSION}
        # missing 'target_id'
    ]
    buf = io.BytesIO()
    with pytest.raises(KeyError, match="missing required column 'target_id'"):
        export_reference_weighted_graph_to_ipc(corrupted_edges, buf)


def test_negative_wrong_column_type_fails_validation():
    """A corrupted Arrow schema with string weight instead of float64 must be rejected."""
    bad_schema = pa.schema([
        pa.field("source_id", pa.string(), nullable=False),
        pa.field("target_id", pa.string(), nullable=False),
        pa.field("weight", pa.string(), nullable=False),  # Corrupted type!
        pa.field("direction", pa.string(), nullable=False),
        pa.field("provenance", pa.string(), nullable=False),
        pa.field("schema_version", pa.string(), nullable=False),
    ])
    with pytest.raises(TypeError, match="Field 'weight' has type string, expected double"):
        validate_reference_graph_schema(bad_schema)


def test_negative_renamed_column_fails_validation():
    """A schema with renamed column (e.g. 'src_id' instead of 'source_id') must be rejected."""
    bad_schema = pa.schema([
        pa.field("src_id", pa.string(), nullable=False),  # Renamed!
        pa.field("target_id", pa.string(), nullable=False),
        pa.field("weight", pa.float64(), nullable=False),
        pa.field("direction", pa.string(), nullable=False),
        pa.field("provenance", pa.string(), nullable=False),
        pa.field("schema_version", pa.string(), nullable=False),
    ])
    with pytest.raises(KeyError, match="Missing required field 'source_id'"):
        validate_reference_graph_schema(bad_schema)


def test_negative_nullable_column_fails_validation():
    """A schema declaring a required field as nullable must be rejected."""
    bad_schema = pa.schema([
        pa.field("source_id", pa.string(), nullable=True),  # Illegal nullable!
        pa.field("target_id", pa.string(), nullable=False),
        pa.field("weight", pa.float64(), nullable=False),
        pa.field("direction", pa.string(), nullable=False),
        pa.field("provenance", pa.string(), nullable=False),
        pa.field("schema_version", pa.string(), nullable=False),
    ])
    with pytest.raises(ValueError, match="Field 'source_id' must be non-nullable"):
        validate_reference_graph_schema(bad_schema)


def test_negative_negative_weight_rejected():
    """A negative weight in edge records must be caught and rejected."""
    bad_edges = [
        {"source_id": "v0", "target_id": "v1", "weight": -0.5, "direction": "DIRECTED", "provenance": "p", "schema_version": SCHEMA_VERSION}
    ]
    buf = io.BytesIO()
    with pytest.raises(ValueError, match="Invalid edge weight -0.5"):
        export_reference_weighted_graph_to_ipc(bad_edges, buf)


def test_negative_corrupted_ipc_stream_fails_reader():
    """Feeding arbitrary corrupted bytes into read_reference_weighted_graph_from_ipc must fail."""
    corrupted_bytes = io.BytesIO(b"CORRUPTED_NON_ARROW_HEADER_DATA_12345678")
    with pytest.raises((pa.ArrowInvalid, Exception)):
        read_reference_weighted_graph_from_ipc(corrupted_bytes)
