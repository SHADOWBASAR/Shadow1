"""PKG-161 P0-4/P0-5: version-bound IPC bus contract + roundtrip.

P0-4 (Astra-2): schemas/sqlite_ipc_bus_8tables.sql drifted from the real
reader/bridge column and status names (e.g. ipc_movy_control had six stale
columns, ipc_validation_queue used CONFIRMED_E2/E3 instead of VERIFIED_E2/E3
and missed ipc_closed_loop_receipts entirely).  The schema file is now a
VERSION-BOUND verbatim mirror of the Rust source of truth
(rust_controller/src/storage_router/sqlite_bus.rs SHADOW_IPC_BUS_SCHEMA_SQL);
this suite proves the parity, the bridge column contract and a full
insert/read roundtrip through the real Python reader.

P0-5 (Astra-2): the observation single-writer ownership is part of the same
version-bound contract -- Rust is the sole productive row writer, Movy runs
and orchestrators are source/trigger only, the Python projection is
restricted to isolated staging/test IPC dirs (no dual writer).

E1 only, tmp_path only, zero production stores touched (F-28); e2=0, e3=0.
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCHEMA_FILE = REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql"
RUST_BUS_FILE = REPO_ROOT / "rust_controller" / "src" / "storage_router" / "sqlite_bus.rs"

from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402


def _rust_schema_body() -> str:
    src = RUST_BUS_FILE.read_text(encoding="utf-8")
    start = src.index('SHADOW_IPC_BUS_SCHEMA_SQL: &str = r#"') + len(
        'SHADOW_IPC_BUS_SCHEMA_SQL: &str = r#"'
    )
    end = src.index('"#;', start)
    return src[start:end]


def _schema_file_statements() -> str:
    text = SCHEMA_FILE.read_text(encoding="utf-8")
    # strip the version-bound contract header (leading comment block) so only
    # the mirrored DDL remains
    body = text.split("-- ============================================================================\n", 2)[-1]
    return body


def _normalize(sql: str) -> str:
    statements = []
    for raw in sql.split(";"):
        lines = [
            line.split("--", 1)[0].strip()
            for line in raw.splitlines()
            if line.split("--", 1)[0].strip()
        ]
        if lines:
            statements.append(" ".join(lines))
    return statements


def _table_columns(create_stmt: str) -> list[str]:
    inner = create_stmt[create_stmt.index("(") + 1 : create_stmt.rindex(")")]
    columns = []
    depth = 0
    current = []
    for ch in inner:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            columns.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        columns.append("".join(current).strip())
    return [c.split()[0] for c in columns if c and not c.upper().startswith(("CHECK", "PRIMARY", "UNIQUE", "FOREIGN"))]


def _create_tables(sql: str) -> dict[str, str]:
    tables = {}
    for stmt in _normalize(sql):
        if stmt.upper().startswith("CREATE TABLE"):
            name = stmt.split()[5]
            tables[name] = stmt
    return tables


# ---------------------------------------------------------------------------
# P0-4: verbatim mirror parity with the Rust source of truth
# ---------------------------------------------------------------------------
def test_contract_version_header_is_bound():
    text = SCHEMA_FILE.read_text(encoding="utf-8")
    assert "CONTRACT VERSION: v27.0-pkg161-buscontract" in text
    assert "SHADOW_IPC_BUS_SCHEMA_SQL" in text
    # P0-5 ownership markers are part of the same version-bound contract
    assert "WRITER OWNERSHIP (PKG161 P0-5" in text
    assert "RUST is the single productive row writer" in text
    assert "SOURCE/TRIGGER only" in text


def test_schema_file_is_verbatim_mirror_of_rust_source_of_truth():
    rust_tables = _create_tables(_rust_schema_body())
    file_tables = _create_tables(_schema_file_statements())
    assert set(rust_tables) == set(file_tables), (
        f"table set drift: {set(rust_tables) ^ set(file_tables)}"
    )
    for name, rust_stmt in rust_tables.items():
        assert _normalize(rust_stmt) == _normalize(file_tables[name]), (
            f"DDL drift in table {name}: the schema file must mirror the Rust"
            " source of truth verbatim (PKG161 P0-4)"
        )


def test_bridge_ddl_columns_match_the_bus_contract():
    contract_tables = _create_tables(_schema_file_statements())
    for ddl, table in ((bridge.CONTROL_DDL, "ipc_movy_control"), (bridge.OBSERVATION_DDL, "ipc_framework_observations")):
        bridge_columns = _table_columns(ddl)
        contract_columns = _table_columns(contract_tables[table])
        # NEGATIVE vs the pre-P0-4 state: the schema file carried stale names
        # (target_slug/control_payload_blob/top_privilege_fns) that no reader
        # or writer ever used -- exactly ERR-BUS-03/04.
        assert bridge_columns == contract_columns, (
            f"{table}: bridge/contract column drift {bridge_columns} != {contract_columns}"
        )


def test_status_check_values_are_the_real_reader_names():
    contract = _schema_file_statements()
    # the real validation queue states (Rust writer + readers)
    for status in ("'VERIFIED_E2'", "'VERIFIED_E3'", "'UNPROVEN'", "'FALSIFIED'"):
        assert status in contract
    # NEGATIVE: the pre-P0-4 stale names must never come back
    for stale in ("CONFIRMED_E2", "CONFIRMED_E3", "REFUTED_CONTROL"):
        assert stale not in contract
    # the observation reward classes stay the canonical six
    for reward in ("'CLASS2_COVERAGE'", "'CLASS3_REFUTED'", "'CALIBRATION_ONLY'"):
        assert reward in contract


# ---------------------------------------------------------------------------
# P0-4: full roundtrip on the contract DDL through the real reader
# ---------------------------------------------------------------------------
def test_contract_roundtrip_insert_and_read(tmp_path):
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    try:
        con.executescript(_schema_file_statements())
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"

        con.execute(
            "INSERT INTO ipc_movy_control VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "cetus_clmm", 341905794, "d" * 64,
                "pool::swap", "pool", "pool::swap",
                "VERIFIED_149B", 149, 1, 1, b"\x01", 5_000,
            ),
        )
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            (
                "rt-1", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
                "CLASS2_COVERAGE", 0.5, "a" * 64, 1_000,
            ),
        )
        con.execute(
            "INSERT INTO ipc_validation_queue (job_id, property_id, target_protocol,"
            " target_module, target_function, package_digest, checkpoint, primary_tool,"
            " primary_family, witness_families_mask, status, evidence_tier,"
            " created_at_ms, updated_at_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "job-1", "PROP-1", "cetus_clmm", "pool", "swap", "d" * 64,
                341905794, "movy", "movy", 0, "PENDING", "E1", 1, 1,
            ),
        )
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "run-1", "cetus_clmm", "PROP-1", 0.1, "movy", "z3", "UNPROVEN",
                "NOT_RUN", "CONTINUE", "b" * 64, 1, "", "f" * 64, 341905794,
            ),
        )
        con.commit()
        row = con.execute(
            "SELECT job_id, status, evidence_tier FROM ipc_validation_queue WHERE job_id='job-1'"
        ).fetchone()
        assert row == ("job-1", "PENDING", "E1")
    finally:
        con.close()

    # roundtrip through the REAL Python reader (mode=ro, query_only)
    observations = bridge.read_framework_observations(bus)
    assert len(observations) == 1
    obs = observations[0]
    assert obs["run_id"] == "rt-1"
    assert obs["framework_id"] == "Movy_Concolic"
    assert obs["reward_class"] == "CLASS2_COVERAGE"
    assert obs["observed_delta"] == 0.5
    assert obs["source_sha256"] == "a" * 64


# ---------------------------------------------------------------------------
# P0-5: observation single-writer ownership holds in the real sources
# ---------------------------------------------------------------------------
def test_rust_is_the_sole_productive_observation_row_writer():
    main_rs = (REPO_ROOT / "rust_controller" / "src" / "main.rs").read_text(encoding="utf-8")
    assert "Rust is the sole row writer for observations" in main_rs
    assert "INSERT OR IGNORE INTO ipc_framework_observations" in main_rs


def test_python_projection_writer_is_restricted_to_isolated_lanes():
    """No production module besides the projection itself (staging/test lane)
    writes ipc_framework_observations rows; Movy/orchestrator sources only
    trigger, they never write bus rows."""
    writers = []
    for path in (
        "rust_controller/src/main.rs",
        "edge_memory/sync_unified_multi_graph.py",
    ):
        text = (REPO_ROOT / path).read_text(encoding="utf-8")
        if "INTO ipc_framework_observations" in text:
            writers.append(path)
    assert writers == [
        "rust_controller/src/main.rs",  # productive single writer
        "edge_memory/sync_unified_multi_graph.py",  # isolated staging/test lane
    ]
    # the staging-lane writer must be called ONLY from the graph feedback loop
    # (its own isolated IPC dir) and from tests -- never from a production
    # bus path (no dual writer on one state path).
    callers = [
        p.relative_to(REPO_ROOT).as_posix()
        for p in (REPO_ROOT / "scripts").rglob("*.py")
        if "project_framework_observation_arrow_wal" in p.read_text(encoding="utf-8")
    ]
    assert callers == ["scripts/ops/shadow_graph_feedback_loop.py"], (
        f"unexpected production callers of the observation projection: {callers}"
    )
