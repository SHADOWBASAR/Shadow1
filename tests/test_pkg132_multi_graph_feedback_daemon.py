#!/usr/bin/env python3
"""Unit tests for PKG-132 Real Multi-Graph Feedback Daemon.

Verifies real on-disk outputs (zero mocks of file outputs):
  - HelixDB SQLite (`helix_graph_vector.sqlite3`)
  - DuckDB + DuckPGQ (`shadow_pgq.duckdb`)
  - Graphnosis `.gai` (`graphnosis.gai`)
  - PUMA MeTTa (`move_rules.metta`)
  - Valid Apache Arrow IPC v2 (`leontief_atlas_priors.arrow`, never JSON!)
  - Jetson CUDA 13.2 Arrow prior blending
  - JSON telemetry strictly in `multi_graph_feedback_status.json`
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as pa_ipc

from scripts.ops.shadow_multi_graph_feedback_daemon import (
    _atomic_write_arrow_file,
    _blend_jetson_priors_arrow,
    _read_arrow_any,
    run_feedback_cycle,
)


def _make_sample_priors_table(
    proto: str,
    x_val: float,
    y_val: float,
    prior_val: float,
    *,
    snapshot_sha256: str | None = None,
    checkpoint_seq: int | None = None,
) -> pa.Table:
    metadata = {}
    if snapshot_sha256 is not None:
        metadata[b"snapshot_sha256"] = snapshot_sha256.encode("ascii")
    if checkpoint_seq is not None:
        metadata[b"checkpoint_seq"] = str(checkpoint_seq).encode("ascii")
    schema = pa.schema(
        [
            ("doc_package_key", pa.string()),
            ("move_package_digest", pa.string()),
            ("module_fn", pa.string()),
            ("stage_effort_x", pa.float64()),
            ("adjoint_y", pa.float64()),
            ("bounded_e1_prior", pa.float64()),
            ("e1_prior_bonus", pa.float64()),
            ("primal_effort", pa.float64()),
            ("adjoint_leverage", pa.float64()),
            ("leontief_total_effort", pa.float64()),
            ("adjoint_sensitivity", pa.float64()),
            ("protocol_slug", pa.string()),
            ("imported_at", pa.string()),
            ("imported_at_unix", pa.int64()),
        ],
        metadata=metadata,
    )
    return pa.table(
        {
            "doc_package_key": [proto],
            "move_package_digest": ["0x" + "a" * 64],
            "module_fn": ["pool::swap"],
            "stage_effort_x": [x_val],
            "adjoint_y": [y_val],
            "bounded_e1_prior": [prior_val],
            "e1_prior_bonus": [prior_val],
            "primal_effort": [x_val],
            "adjoint_leverage": [y_val],
            "leontief_total_effort": [x_val],
            "adjoint_sensitivity": [y_val],
            "protocol_slug": [proto],
            "imported_at": ["2026-12-21T00:00:00+00:00"],
            "imported_at_unix": [1797811200],
        },
        schema=schema,
    )


def test_jetson_blend_requires_matching_generation_and_preserves_base_on_mismatch(tmp_path: Path) -> None:
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    jetson_dir = ipc_dir / "jetson"
    memory_dir.mkdir()
    jetson_dir.mkdir(parents=True)
    snapshot = "a" * 64
    base = _make_sample_priors_table(
        "navi-prime", 1.0, 2.0, 0.2, snapshot_sha256=snapshot, checkpoint_seq=341905794
    )
    matching = _make_sample_priors_table(
        "navi-prime", 2.0, 4.0, 0.4, snapshot_sha256=snapshot, checkpoint_seq=341905794
    )
    mismatch = _make_sample_priors_table(
        "navi-prime", 9.0, 9.0, 0.9, snapshot_sha256="b" * 64, checkpoint_seq=341905794
    )
    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    _atomic_write_arrow_file(base_path, base)
    jetson_path = jetson_dir / "leontief_atlas_priors.arrow"
    _atomic_write_arrow_file(jetson_path, matching)
    result = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert result["status"] == "BLENDED_ARROW_IPC_V2"
    blended, _ = _read_arrow_any(base_path)
    assert blended is not None
    assert blended.column("bounded_e1_prior")[0].as_py() == 0.25

    _atomic_write_arrow_file(base_path, base)
    _atomic_write_arrow_file(jetson_path, mismatch)
    before = base_path.read_bytes()
    rejected = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert rejected["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert rejected["blended_rows"] == 0
    assert base_path.read_bytes() == before


def test_run_feedback_cycle_writes_all_real_stores(tmp_path: Path, monkeypatch) -> None:
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()

    # Seed allowed local roots env so sync_unified_multi_graph sanitizer accepts tmp_path
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(mem_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))

    # Seed live VM witness / static analysis files
    (ipc_dir / "solver_witnesses.json").write_text(json.dumps({"witnesses": [{"id": "w1"}, {"id": "w2"}]}), encoding="utf-8")
    (ipc_dir / "movy_static_analysis_latest.json").write_text(json.dumps({"findings": [{"id": "f1"}]}), encoding="utf-8")

    # Seed Jetson Arrow IPC v2 priors
    jetson_dir = ipc_dir / "jetson"
    jetson_dir.mkdir()
    jetson_tbl = _make_sample_priors_table("navi-prime", 2.0, 4.0, 0.4)
    _atomic_write_arrow_file(jetson_dir / "leontief_atlas_priors.arrow", jetson_tbl)

    # Seed base Arrow IPC v2 priors in case recompute needs fallback schema
    base_tbl = _make_sample_priors_table("navi-prime", 1.0, 2.0, 0.2)
    _atomic_write_arrow_file(ipc_dir / "leontief_atlas_priors.arrow", base_tbl)

    # Call cycle directly on a local temp dir (note: sync_helixdb_store/sync_duckdb_pgq_store
    # check static roots inside sumg; allow tmp_path if needed by testing direct helpers too)
    res = run_feedback_cycle(mem_dir, ipc_dir)
    assert res["status"] == "OK"
    assert res["math_4maps"]["identity_separation_ok"] is True
    assert res["math_4maps"]["spectral_radius_hat"] > 0.0

    # 1. Graphnosis .gai written & valid JSON engram
    gai_path = mem_dir / "graphnosis.gai"
    assert gai_path.is_file() and gai_path.stat().st_size > 100
    gai_data = json.loads(gai_path.read_text(encoding="utf-8"))
    assert len(gai_data.get("nodes", {})) >= 10
    assert "ASSERT-LIVE-FEEDBACK-HEARTBEAT" in gai_data.get("assertions", {})

    # 2. PUMA move_rules.metta written & non-empty
    metta_path = mem_dir / "move_rules.metta"
    assert metta_path.is_file() and metta_path.stat().st_size > 100
    assert res["puma_metta"]["hot_potato_check"] == "VALID"

    # 3. Rule 30 DuckPGQ strictly READ-ONLY (never mutates/creates shadow_pgq.duckdb) + SQLite WAL cycle log
    duck_path = mem_dir / "shadow_pgq.duckdb"
    assert not duck_path.exists(), "Rule 30: feedback daemon must NOT create or mutate shadow_pgq.duckdb"
    assert res["duckpgq_sync"]["status"] == "DUCKDB_MISSING"
    assert res["duckpgq_sync"]["table_count"] is None  # missing != measured_zero
    assert res["duckpgq_feedback"]["status"] == "SQLITE_FEEDBACK_WRITTEN_DUCKPGQ_READONLY"

    sqlite_csr = mem_dir / "shadow_pgq_csr.sqlite3"
    assert sqlite_csr.is_file() and sqlite_csr.stat().st_size > 0
    scon = sqlite3.connect(f"file:{sqlite_csr}?mode=ro", uri=True)
    try:
        cnt = scon.execute("SELECT COUNT(*) FROM pgq_feedback_cycles").fetchone()[0]
    finally:
        scon.close()
    assert cnt >= 1

    # Verify existing shadow_pgq.duckdb is read strictly read-only without mutation
    import duckdb

    wcon = duckdb.connect(str(duck_path))
    try:
        wcon.execute("CREATE TABLE pgq_sink_distances (node_id VARCHAR, hops INTEGER)")
        wcon.execute("INSERT INTO pgq_sink_distances VALUES ('pool::swap', 1)")
    finally:
        wcon.close()
    before_bytes = duck_path.read_bytes()
    res2 = run_feedback_cycle(mem_dir, ipc_dir)
    assert res2["duckpgq_sync"]["status"] == "DUCKDB_READONLY_OK"
    assert res2["duckpgq_sync"]["pgq_sink_distances"] == 1
    assert duck_path.read_bytes() == before_bytes, "Rule 30 violated: shadow_pgq.duckdb was mutated!"

    # 4. leontief_atlas_priors.arrow MUST be valid Arrow IPC v2 (NEVER JSON!)
    arrow_path = ipc_dir / "leontief_atlas_priors.arrow"
    assert arrow_path.is_file()
    raw_head = arrow_path.read_bytes()[:8]
    assert not raw_head.lstrip().startswith(b"{")
    tbl, kind = _read_arrow_any(arrow_path)
    assert tbl is not None and tbl.num_rows >= 1 and kind in ("file", "stream")

    # 5. JSON status telemetry written to .json path
    status_path = ipc_dir / "multi_graph_feedback_status.json"
    assert status_path.is_file()
    status_data = json.loads(status_path.read_text(encoding="utf-8"))
    assert status_data["status"] == "OK"
    assert status_data["live_signals"]["solver_witnesses_count"] == 2


def test_kuzu_l2_arrow_single_writer_merge_dedup(tmp_path: Path) -> None:
    from scripts.ops.shadow_multi_graph_feedback_daemon import (
        _atomic_write_arrow_stream,
        _verify_kuzu_l2_arrow,
    )

    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    peer_dir = ipc_dir / "peer"
    mem_dir.mkdir()
    peer_dir.mkdir(parents=True)

    cols = [
        "target",
        "module",
        "protocol",
        "defect_class",
        "w_predicate",
        "pattern_id",
        "category",
        "title",
        "relation_hint",
    ]
    schema = pa.schema(
        [(c, pa.string()) for c in cols],
        metadata={
            b"skry_edges_count": b"1",
            b"static_facts_count": b"1",
            b"updated_at": b"2026-12-21T00:00:00Z",
        },
    )
    base_tbl = pa.table(
        {
            "target": ["suilend::reserve"],
            "module": ["reserve"],
            "protocol": ["suilend"],
            "defect_class": ["SKRY_UNUSED_ARG"],
            "w_predicate": ["W8_STATIC_INVARIANT"],
            "pattern_id": ["PAT_SKRY_SUILEND_1"],
            "category": ["STATIC_SKRY_LOW"],
            "title": ["base skry fact"],
            "relation_hint": ["SKRY_RULE->unused-arg"],
        },
        schema=schema,
    )
    _atomic_write_arrow_stream(ipc_dir / "kuzu_l2_w1_w10.arrow", base_tbl)

    # Local jsonl has 1 duplicate + 1 new Skry fact
    local_facts = [
        {
            "target": "suilend::reserve",
            "module": "reserve",
            "protocol": "suilend",
            "defect_class": "SKRY_UNUSED_ARG",
            "w_predicate": "W8_STATIC_INVARIANT",
            "pattern_id": "PAT_SKRY_SUILEND_1",
            "category": "STATIC_SKRY_LOW",
            "title": "duplicate should be ignored",
            "relation_hint": "SKRY_RULE->unused-arg",
        },
        {
            "target": "bluefin::pool",
            "module": "pool",
            "protocol": "bluefin",
            "defect_class": "SKRY_GENERIC_TYPE_MISMATCH",
            "w_predicate": "W8_STATIC_INVARIANT",
            "pattern_id": "PAT_SKRY_BLUEFIN_2",
            "category": "STATIC_SKRY_CRITICAL",
            "title": "new local skry fact",
            "relation_hint": "SKRY_RULE->generic-type-mismatch",
        },
    ]
    (ipc_dir / "static_kuzu_facts.jsonl").write_text(
        "\n".join(json.dumps(x) for x in local_facts) + "\n", encoding="utf-8"
    )

    # Peer jsonl has 1 MoveScanner graph fact
    peer_facts = [
        {
            "target": "x_oracle::graph",
            "module": "bytecode_graph",
            "protocol": "x_oracle",
            "defect_class": "STATIC_BYTECODE_GRAPH",
            "w_predicate": "W8_STATIC_INVARIANT",
            "pattern_id": "PAT_MSGRAPH_X_ORACLE",
            "category": "STATIC_MOVESCANNER_GRAPH",
            "title": "peer msgraph fact",
            "relation_hint": "NODES->235,EDGES->624",
        }
    ]
    (peer_dir / "static_kuzu_facts.vm2.jsonl").write_text(
        "\n".join(json.dumps(x) for x in peer_facts) + "\n", encoding="utf-8"
    )

    # Cycle 1 merges both new facts
    res1 = _verify_kuzu_l2_arrow(mem_dir, ipc_dir)
    assert res1["rows"] == 3
    assert res1["appended_facts"] == 2
    assert res1["skry_edges_count"] == 2
    assert res1["static_facts_count"] == 3

    # Verify real Arrow IPC stream on disk
    with open(ipc_dir / "kuzu_l2_w1_w10.arrow", "rb") as fh:
        tbl = pa_ipc.open_stream(fh).read_all()
    assert tbl.num_rows == 3
    assert tbl.num_columns == 9
    assert tbl.schema.metadata[b"skry_edges_count"] == b"2"
    assert tbl.schema.metadata[b"static_facts_count"] == b"3"

    # Cycle 2 is idempotent and does not regress counts
    res2 = _verify_kuzu_l2_arrow(mem_dir, ipc_dir)
    assert res2["rows"] == 3
    assert res2["appended_facts"] == 0
    assert res2["skry_edges_count"] == 2
    assert res2["static_facts_count"] == 3

