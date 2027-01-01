"""Live Arrow -> canonical JSON -> Leontief/UCB activation regressions.

Every store is an isolated tmp_path fixture.  These tests prove wiring and
readback only: E2=0, E3=0 and no production/full-loop acceptance claim.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import scripts.leontief_ucb_loop as leontief_loop  # noqa: E402
from research.quality_atlas.release_learning import (  # noqa: E402
    InputError,
    compute_leontief_generation_id,
    load_real_leontief_atlas_priors,
    materialize_canonical_leontief_json_from_arrow,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops import shadow_multi_graph_feedback_daemon as daemon  # noqa: E402
from scripts.ops.sync_jetson_leontief_cross_node import (  # noqa: E402
    _json_arrow_content_binding,
)

CP = 341_905_794
PACKAGE = "0x" + "1" * 64
SNAPSHOT = hashlib.sha256(b"live-leontief-activation-base").hexdigest()
OTHER_SNAPSHOT = hashlib.sha256(b"live-leontief-activation-jetson").hexdigest()


@pytest.fixture(autouse=True)
def _isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_LEONTIEF_WRITER_LOCK_ROOT", str(tmp_path / "locks"))
    monkeypatch.delenv("SHADOW_PETRI_CLOSURE_SIGNATURES", raising=False)
    monkeypatch.delenv("SHADOW_CROSS_NODE_PACKAGE_DIGEST", raising=False)


def _arrow_snapshot(root: Path, snapshot: str, *, with_json: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    generation = compute_leontief_generation_id(snapshot, CP)
    row = {
        "target_key": "Scallop::pool::swap",
        "doc_package_key": "Scallop",
        "move_package_digest": PACKAGE,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.2,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CP,
        "generation_id": generation,
        "imported_at": "2026-12-31T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=root / "leontief_atlas_priors.arrow",
        sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=(root / "leontief_atlas_priors.json") if with_json else None,
        checkpoint_seq=CP,
        snapshot_sha256=snapshot,
        generation_id=generation,
        imported_at="2026-12-31T00:00:00+00:00",
        metadata={"fixture_origin": "isolated_contract_test"},
    )
    return root / "leontief_atlas_priors.arrow"


def _dual_graph(path: Path) -> None:
    state = {
        "protocol_nodes": {
            "Scallop::pool::swap": {
                "id": "Scallop::pool::swap",
                "label": "FunctionNode",
                "graph_plane": "PROTOCOL_GRAPH",
                "assertion_status": "Extracted",
                "source_ref": "isolated-contract-test",
                "properties": {
                    "module": "pool",
                    "function": "swap",
                    "protocol": "Scallop",
                },
            },
        },
        "execution_nodes": {
            "EXEC::Revela_Decompiler::Scallop::pool::swap": {
                "id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
                "label": "FrameworkExecutionNode",
                "graph_plane": "EXECUTION_GRAPH",
                "assertion_status": "Tested",
                "source_ref": "isolated-contract-test",
                "properties": {
                    "arm": "Revela_Decompiler",
                    "module": "pool",
                    "function": "swap",
                    "protocol": "Scallop",
                },
            },
        },
        "protocol_edges": [{
            "id": "entry",
            "source_id": "Scallop::pool",
            "target_id": "Scallop::pool::swap",
            "relation": "HAS_ENTRYPOINT",
            "assertion_status": "Extracted",
            "created_at": 0,
        }],
        "execution_edges": [{
            "id": "coverage",
            "source_id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
            "target_id": "Scallop::pool::swap",
            "relation": "COVERAGE_FRONTIER_EXTENDED_ON",
            "assertion_status": "Tested",
            "created_at": 1,
        }],
    }
    path.write_text(json.dumps(state), encoding="utf-8")


def _ledger(path: Path) -> None:
    entries = [
        {
            "evidence_tier": "E3",
            "run_id": "isolated-live-activation-1",
            "frameworks": ["Revela", "Skry"],
            "detector": "revela_decompiler",
            "timestamp": 1_800_000_000.0,
        },
        {
            "evidence_tier": "E2",
            "job_id": "isolated-live-activation-2",
            "frameworks": ["MoveScanner"],
            "detector": "move_scanner",
            "timestamp": 1_800_010_000.0,
        },
    ]
    path.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n",
        encoding="utf-8",
    )


def test_materializer_repairs_stale_json_and_independent_readback_binds(tmp_path):
    arrow = _arrow_snapshot(tmp_path / "snapshot", SNAPSHOT)
    target = arrow.with_suffix(".json")
    target.write_text('{"stale":true}', encoding="utf-8")
    arrow_before = arrow.read_bytes()

    result = materialize_canonical_leontief_json_from_arrow(arrow)

    assert result["status"] == "MATERIALIZED"
    assert result["previous_json_status"] == "STALE"
    assert result["readback_verified"] is True
    assert result["source_arrow_unchanged"] is True
    assert arrow.read_bytes() == arrow_before
    assert result["arrow_sha256"] == hashlib.sha256(arrow_before).hexdigest()
    document = json.loads(target.read_text(encoding="utf-8"))
    assert document["source_arrow_sha256"] == result["arrow_sha256"]
    assert document["generation_id"] == compute_leontief_generation_id(SNAPSHOT, CP)
    assert _json_arrow_content_binding(document, target, arrow)["verified"] is True
    loaded = load_real_leontief_atlas_priors(priors_path=target)
    assert loaded["source_priors_sha256"] == result["json_sha256"]

    # A correct Jetson/VM pair is verified, never needlessly rewritten.
    second = materialize_canonical_leontief_json_from_arrow(arrow)
    assert second["status"] == "ALREADY_BOUND"
    assert second["json_written"] is False
    assert second["json_sha256"] == result["json_sha256"]

    # An expected-generation mismatch fails before replacing the bound JSON.
    with pytest.raises(InputError, match="snapshot_sha256 mismatch"):
        materialize_canonical_leontief_json_from_arrow(
            arrow,
            expected_generation={"snapshot_sha256": OTHER_SNAPSHOT},
        )
    assert hashlib.sha256(target.read_bytes()).hexdigest() == result["json_sha256"]


def test_arrow_only_one_shot_reaches_generation_bound_ucb_reader(
    tmp_path, monkeypatch, capsys
):
    canonical_root = tmp_path / "canonical"
    canonical_arrow = _arrow_snapshot(canonical_root, SNAPSHOT)
    canonical_sha = hashlib.sha256(canonical_arrow.read_bytes()).hexdigest()
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    base_arrow = ipc / "leontief_atlas_priors.arrow"
    base_arrow.write_bytes(canonical_arrow.read_bytes())
    _ledger(memory / "verified_findings_ledger.jsonl")
    target_bus = ipc / "canary_bus.sqlite3"

    monkeypatch.setenv("SHADOW_CROSS_NODE_EFFECT_ONCE", "1")
    monkeypatch.setenv("SHADOW_CROSS_NODE_IPC_DIR", str(ipc))
    monkeypatch.setenv("SHADOW_CROSS_NODE_MEMORY_DIR", str(memory))
    monkeypatch.setenv("SHADOW_CROSS_NODE_CANONICAL_EXPORT", str(canonical_arrow))
    monkeypatch.setenv("SHADOW_CROSS_NODE_TARGET_BUS", str(target_bus))
    monkeypatch.setenv("SHADOW_CROSS_NODE_STEPS", "12")
    monkeypatch.setenv("SHADOW_CROSS_NODE_READER_ID", "live-activation-test")
    monkeypatch.setenv("SHADOW_CROSS_NODE_AUTO_LIVE_INPUTS", "1")

    code = leontief_loop.main()
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    result = json.loads(lines[-1])

    assert code == 0, result
    assert result["status"] == "READER_EFFECT_OK", result
    assert result["writer"]["status"] == "SUCCESS"
    assert result["effect"]["assignments_read"] > 0
    assert result["effect"]["reader_receipts_read"] > 0
    activation = result["live_inputs"]["json_materialization"]
    base = next(d for d in activation["documents"] if d["source"] == "base_ipc")
    assert base["status"] == "MATERIALIZED"
    assert base["arrow_sha256"] == canonical_sha
    assert base["readback_verified"] is True
    assert hashlib.sha256(base_arrow.read_bytes()).hexdigest() == canonical_sha
    assert result["selection"]["source"] == "base_ipc"
    selected = next(
        candidate
        for candidate in result["selection"]["candidates"]
        if candidate["source"] == "base_ipc"
    )
    assert selected["exact"] is True
    assert selected["content_binding"]["verified"] is True
    assert selected["content_binding"]["canonical_arrow_bound"] is True
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False

    con = sqlite3.connect(f"file:{target_bus.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT status, receipts_verified, source_priors_sha256 "
            "FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
        ).fetchone()
    finally:
        con.close()
    assert row[0] == "SUCCESS" and row[1] == 1
    assert row[2] == base["json_sha256"]


def test_held_base_arrow_feeds_memory_json_and_productive_writer(
    tmp_path, monkeypatch
):
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    base_arrow = _arrow_snapshot(ipc, SNAPSHOT)
    memory_arrow = _arrow_snapshot(memory, OTHER_SNAPSHOT, with_json=True)
    memory_arrow_before = memory_arrow.read_bytes()
    _dual_graph(memory / "dual_graph_state.json")
    held_window = {
        "status": "WAITING_FOR_EXACT_JETSON_GENERATION",
        "hold_base": True,
        "base_snapshot_sha256": SNAPSHOT,
        "base_checkpoint_seq": CP,
        "base_generation_id": compute_leontief_generation_id(SNAPSHOT, CP),
        "jetson_generation_id": compute_leontief_generation_id(OTHER_SNAPSHOT, CP),
    }
    monkeypatch.setattr(
        daemon, "_jetson_generation_window_state", lambda *args, **kwargs: dict(held_window)
    )

    activation = leontief_loop._materialize_live_leontief_json_inputs(
        ipc_dir=ipc, memory_dir=memory, mirror_held_base=True
    )

    held = next(d for d in activation["documents"] if d["source"] == "held_base_memory")
    assert held["status"] == "MATERIALIZED"
    assert held["arrow_path"] == str(base_arrow)
    assert held["arrow_sha256"] == hashlib.sha256(base_arrow.read_bytes()).hexdigest()
    assert memory_arrow.read_bytes() == memory_arrow_before
    memory_document = json.loads((memory / "leontief_atlas_priors.json").read_text())
    assert memory_document["snapshot_sha256"] == SNAPSHOT
    assert memory_document["source_arrow_sha256"] == held["arrow_sha256"]

    writer = daemon._run_pkg148_live_writer_step(
        memory,
        ipc,
        expected_generation={
            "status": "JETSON_GENERATION_WINDOW_HELD",
            "jetson_generation_window": held_window,
        },
    )
    assert writer["status"] == "SUCCESS", writer
    assert writer["generation"]["snapshot_sha256"] == SNAPSHOT
    bus = ipc / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(f"file:{bus.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT status, source_priors_sha256 FROM leontief_ucb1_generation "
            "ORDER BY write_seq DESC LIMIT 1"
        ).fetchone()
        assignments = con.execute("SELECT COUNT(*) FROM leontief_ucb1_assignment").fetchone()[0]
    finally:
        con.close()
    assert row[0] == "SUCCESS"
    assert row[1] == held["json_sha256"]
    assert assignments > 0

    # No real hash-bound signature document exists in this fixture: Petri stays
    # honestly open and the activation path creates no mock signatures.
    petri = daemon._run_petri_closure_queue_step(ipc)
    assert petri["status"] == "MISSING_INPUT"
    assert petri["productive_activation"] is False
    assert activation["petri_signatures_synthesized"] == 0
    assert not (ipc / "petri_closure_signatures.json").exists()
