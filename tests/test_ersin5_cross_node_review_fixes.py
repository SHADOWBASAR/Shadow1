"""ERSIN5-TRANSPORT-CODERABBIT review fixes: isolated contract tests.

TASK_ID=ERSIN5-TRANSPORT-CODERABBIT. One positive/negative test per review
finding (1-7) for scripts/ops/sync_jetson_leontief_cross_node.py, plus the
owner-approved productive peer-transfer wiring (private VNet peer addresses
and the dedicated service identity path).
Only tmp_path SQLite/Arrow fixtures are used. No VM, project DB/graph,
network, service, transaction, E2 or E3 claim is made.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3

import pytest

from research.quality_atlas.release_learning import (
    LEONTIEF_UCB1_BUS_DDL,
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
    write_leontief_ucb1_generation_bus,
)
from scripts.ops.sync_jetson_leontief_cross_node import (
    ERSIN3_LEGACY_VM1_HOST,
    ERSIN3_LEGACY_VM2_HOST,
    PROD_PEER_HOSTS,
    PROD_PEER_SSH_IDENTITY,
    _lane_digest,
    deliver_to_azure,
    export_evidence_lanes,
    import_evidence_lanes,
    main,
    read_cross_node_bus,
    run_evidence_transport,
    transfer_evidence_files,
)
from scripts.ops import sync_jetson_leontief_cross_node as sync

REPO_ROOT = Path(__file__).resolve().parents[1]
CP = 341_905_794
PACKAGE = "0x" + "1" * 64
SNAPSHOT = hashlib.sha256(b"ersin5-review-fixes").hexdigest()
GENERATION = {
    "generation_id": compute_leontief_generation_id(SNAPSHOT, CP),
    "snapshot_sha256": SNAPSHOT,
    "checkpoint_seq": CP,
}
OLD_SNAPSHOT = "d" * 64
OLD_GENERATION = {
    "generation_id": compute_leontief_generation_id(OLD_SNAPSHOT, CP),
    "snapshot_sha256": OLD_SNAPSHOT,
    "checkpoint_seq": CP,
}
NEXT_SNAPSHOT = hashlib.sha256(b"ersin5-review-fixes-g2").hexdigest()
NEXT_GENERATION = {
    "generation_id": compute_leontief_generation_id(NEXT_SNAPSHOT, CP),
    "snapshot_sha256": NEXT_SNAPSHOT,
    "checkpoint_seq": CP,
}
THIRD_SNAPSHOT = hashlib.sha256(b"ersin5-review-fixes-g3").hexdigest()
THIRD_GENERATION = {
    "generation_id": compute_leontief_generation_id(THIRD_SNAPSHOT, CP),
    "snapshot_sha256": THIRD_SNAPSHOT,
    "checkpoint_seq": CP,
}


def _schema() -> str:
    text = (REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql").read_text(encoding="utf-8")
    return text.split("-- ============================================================================\n", 2)[-1]


def _bus(path: Path, *, package_column: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.executescript(_schema())
        if package_column:
            con.execute("ALTER TABLE ipc_closed_loop_receipts ADD COLUMN package_digest TEXT")
        con.commit()
    finally:
        con.close()
    return path


def _canonical(root: Path, *, generation: dict | None = None, package: str = PACKAGE) -> Path:
    identity = generation if generation is not None else GENERATION
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    for function in ("liquidate", "swap"):
        rows.append({
            "target_key": f"Scallop::pool::{function}",
            "doc_package_key": "Scallop",
            "move_package_digest": package,
            "module_fn": f"pool::{function}",
            "primal_effort": 1.0,
            "adjoint_leverage": 2.0,
            "e1_prior_raw": 0.1,
            "spectral_radius_hat": 0.5,
            "kappa_cond": 2.0,
            "checkpoint_seq": identity["checkpoint_seq"],
            "generation_id": identity["generation_id"],
            "imported_at": "2026-12-31T00:00:00+00:00",
            "imported_at_unix": 1_800_000_000,
        })
    path = root / "canonical_vm_leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        rows, arrow_path=path, sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=identity["checkpoint_seq"], snapshot_sha256=identity["snapshot_sha256"],
        generation_id=identity["generation_id"],
        imported_at="2026-12-31T00:00:00+00:00",
    )
    return path


def _generation_with_assignments(
    bus: Path, *, snapshot: str = SNAPSHOT, checkpoint: int = CP,
    target_keys: list[str] | None = None, receipts_verified: int = 1,
) -> None:
    keys = target_keys or ["Scallop::pool::swap", "Scallop::pool::liquidate"]
    con = sqlite3.connect(str(bus))
    try:
        for ddl in LEONTIEF_UCB1_BUS_DDL:
            con.execute(ddl)
        con.execute(
            """INSERT INTO leontief_ucb1_generation (
                generation_id,write_seq,checkpoint_seq,status,reward_policy,gamma,
                exploration_reserve_ratio,primal_rel_l1,primal_rel_linf,
                adjoint_rel_l1,adjoint_rel_linf,receipts_verified,
                effect_sequences_differ,effect_improved_boosted_targets,
                effect_boosted_target_count,effect_mean_boosted_rank_delta,
                effect_exploitation_selections,effect_distinct_exploitation_targets,
                source_priors_sha256,source_edges_sha256,updated_at,schema_version
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (snapshot, 1, checkpoint, "SUCCESS", "zero", 0.95, 0.15, 0.0, 0.0,
             0.0, 0.0, receipts_verified, 1, 1, len(keys), 1.0, len(keys), len(keys),
             "b" * 64, "c" * 64, datetime.now(timezone.utc).isoformat(), 1),
        )
        for rank, key in enumerate(keys, 1):
            con.execute(
                "INSERT INTO leontief_ucb1_assignment VALUES (?,?,?,?,?,?)",
                (snapshot, rank, rank, key, 0, "exploitation"),
            )
        con.execute(
            "INSERT INTO leontief_ucb1_receipt VALUES (?,?,?,?,?)",
            (snapshot, "vm2-reader", len(keys), 0, 1),
        )
        con.commit()
    finally:
        con.close()


def _observation(bus: Path, run_id: str, *, observed_at_ms: int = 1_000) -> None:
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, "Movy_Concolic", "scallop", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.25, "a" * 64, observed_at_ms),
        )
        con.commit()
    finally:
        con.close()


def _receipt(
    bus: Path, run_id: str, generation: dict, checkpoint: int = CP,
    *, package: str = PACKAGE,
) -> None:
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts (run_id,target,invariant_id,leontief_prior,"
            "ucb_arm,verifier_family,verdict,patched_control,next_decision,payload_sha256,"
            "recorded_at_ms,generation_id,snapshot_sha256,checkpoint_seq,package_digest)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, "Cetus::pool::swap", "PROP-1", 0.1, "movy", "z3", "UNPROVEN",
             "NOT_RUN", "CONTINUE", "b" * 64, 1_000, generation["generation_id"],
             generation["snapshot_sha256"], checkpoint, package),
        )
        con.commit()
    finally:
        con.close()


def _count(bus: Path, table: str) -> int:
    con = sqlite3.connect(str(bus))
    try:
        exists = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,),
        ).fetchone()
        if exists is None:
            return 0
        return int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    finally:
        con.close()


def _export_assignments(source: Path, out: Path, generation: dict) -> dict:
    return export_evidence_lanes(
        source, out, generation, source_generation=generation,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )


# ---------------------------------------------------------------------------
# Review fix 1 (MAJOR): historical observations keep their saved or
# receipt-bound provenance; unbound rows are SKIPPED_UNBOUND and never
# receive the current expected identity as false provenance.
# ---------------------------------------------------------------------------
def test_fix1_unbound_historical_observations_are_skipped_unbound(tmp_path: Path) -> None:
    source = _bus(tmp_path / "vm1.sqlite3", package_column=True)
    # a source that can prove older generations (receipt epoch known):
    # run-new is receipt-bound to the current generation, run-old is
    # receipt-bound to an older generation, run-unbound has no binding.
    _observation(source, "run-new")
    _observation(source, "run-old", observed_at_ms=500)
    _observation(source, "run-unbound", observed_at_ms=900)
    _receipt(source, "run-new", GENERATION)
    _receipt(source, "run-old", OLD_GENERATION)
    lanes = tmp_path / "lanes"
    exported = export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    assert exported["generation_check"]["status"] == "BOUND"
    payload = json.loads(
        (lanes / exported["lanes"]["observations"]["file"]).read_text(encoding="utf-8")
    )
    rows = {row["run_id"]: row for row in payload["rows"]}
    # receipt-bound provenance is kept as saved (never overwritten)
    assert rows["run-new"]["generation_id"] == GENERATION["generation_id"]
    assert rows["run-old"]["generation_id"] == OLD_GENERATION["generation_id"]
    # the unbound historical row gets NO current identity (no false provenance)
    assert rows["run-unbound"].get("generation_id") in (None, "")
    assert rows["run-unbound"].get("package_digest") in (None, "")

    target = _bus(tmp_path / "vm2.sqlite3", package_column=True)
    result = import_evidence_lanes(
        lanes, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert result["status"] == "IMPORTED"
    assert result["imported"] == 1  # only the correctly bound row
    report = result["lanes"]["observations"]
    assert report["skipped_unbound"] == 1
    assert report["skipped_rows"] == 2  # old generation + unbound
    assert _count(target, "ipc_framework_observations") == 1

    # contrast: a source with NO binding epoch at all (fresh VM1 without
    # receipts and without generation state) keeps the documented
    # explicit-identity bootstrap attribution for its unbound rows.
    fresh = _bus(tmp_path / "fresh.sqlite3")
    _observation(fresh, "run-fresh")
    fresh_lanes = tmp_path / "fresh_lanes"
    fresh_export = export_evidence_lanes(
        fresh, fresh_lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    fresh_payload = json.loads(
        (fresh_lanes / fresh_export["lanes"]["observations"]["file"]).read_text(encoding="utf-8")
    )
    assert fresh_payload["rows"][0]["generation_id"] == GENERATION["generation_id"]
    assert fresh_payload["rows"][0]["package_digest"] == PACKAGE


# ---------------------------------------------------------------------------
# Review fix 2 (MINOR): assignment rows are fully validated BEFORE the
# write transaction; no uncaught KeyError, no partial bus state.
# ---------------------------------------------------------------------------
def test_fix2_incomplete_assignment_rows_fail_before_the_write_transaction(
    tmp_path: Path,
) -> None:
    target = _bus(tmp_path / "vm2.sqlite3")
    # a digest-valid assignment lane file whose row lacks the generation
    # binding and the plan version fields entirely
    generation_check = {"status": "BOUND", "source_generation": dict(GENERATION)}
    rows = [{
        "source_generation_id": SNAPSHOT,
        "rank": 1,
        "step": 1,
        "target_key": "Scallop::pool::swap",
        "is_exploration": 0,
        "channel": "exploitation",
    }]
    digest = _lane_digest(GENERATION, generation_check, rows, PACKAGE)
    payload = {
        "lane": "assignments",
        "generation": dict(GENERATION),
        "generation_check": generation_check,
        "row_count": len(rows),
        "digest": digest,
        "rows": rows,
        "package_digest": PACKAGE,
    }
    lane_dir = tmp_path / "incoming"
    lane_dir.mkdir()
    gen_tag = GENERATION["snapshot_sha256"][:8]
    lane_path = lane_dir / f"evidence_assignments_{gen_tag}_{digest[:16]}.json"
    lane_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    result = import_evidence_lanes(
        lane_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    # fail-closed BEFORE any transaction: no KeyError, no tables, no rows
    assert result["status"] == "GENERATION_MISSING"
    assert "assignment generation_id is missing" in result["error"]
    assert result["imported"] == 0
    assert _count(target, "cross_node_leontief_assignments") == 0
    assert _count(target, "cross_node_assignment_plan_state") == 0
    assert _count(target, "cross_node_evidence_provenance") == 0


# ---------------------------------------------------------------------------
# Review fix 3 (MAJOR): old peer files of generation G1 in the inbox must
# not block this cycle's own G2 export/delivery; current errors stay
# fail-closed.
# ---------------------------------------------------------------------------
def test_fix3_old_peer_files_do_not_block_the_current_cycle(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    # an old G1 assignment lane from a stopped peer generation
    old_source = _bus(tmp_path / "old_vm2.sqlite3")
    _generation_with_assignments(old_source, snapshot=OLD_SNAPSHOT)
    old_lanes = tmp_path / "old_lanes"
    _export_assignments(old_source, old_lanes, OLD_GENERATION)

    vm1_ipc = tmp_path / "vm1" / "ipc"
    vm1_bus = _bus(vm1_ipc / "shadow_ipc_bus.sqlite3")
    _observation(vm1_bus, "vm1-run-1")
    wire = tmp_path / "wire"
    incoming = wire / "incoming" / "from_vm2"
    incoming.mkdir(parents=True)
    for path in old_lanes.glob("evidence_*.json"):
        (incoming / path.name).write_bytes(path.read_bytes())

    transport = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=canonical, evidence_root=wire,
        transfer=False, enforce_production=False,
    )
    # the old G1 file is skipped material, not a current import error:
# this cycle's own observation export/delivery still runs.
    assert transport["status"] == "TRANSPORT_OK"
    assert transport["import"]["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert transport["outgoing_files"], "G2 export must not be blocked by old G1 files"

    # NEGATIVE: a genuinely broken current file stays fail-closed
    broken_wire = tmp_path / "broken_wire"
    broken_incoming = broken_wire / "incoming" / "from_vm2"
    broken_incoming.mkdir(parents=True)
    (broken_incoming / "evidence_assignments_deadbeef_0123456789abcdef.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="failed closed"):
        run_evidence_transport(
            "vm1", ipc_dir=vm1_ipc, canonical_export=canonical,
            evidence_root=broken_wire, transfer=False, enforce_production=False,
        )

# ---------------------------------------------------------------------------
# Review fix 4 (MAJOR): rollback-ersin3-* aliases work end-to-end through
# main/deliver_to_azure while raw retired addresses stay rejected.
# ---------------------------------------------------------------------------
def _install_azure_delivery_mock(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capture: dict) -> None:
    from types import SimpleNamespace

    key = tmp_path / "vm2_key.pem"
    key.write_text("test-only-key-material", encoding="utf-8")
    capture["key"] = key

    def run(argv, **kwargs):
        capture["commands"].append([str(arg) for arg in argv])
        return SimpleNamespace(stdout="a" * 64 + "  /srv/shadow/prod/ipc/jetson/test.json\n")

    monkeypatch.setattr(sync.subprocess, "run", run)


def test_fix4_rollback_ersin3_aliases_deliver_but_raw_old_ips_are_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture: dict = {"commands": []}
    _install_azure_delivery_mock(monkeypatch, tmp_path, capture)
    tar_path = tmp_path / "fixture.tgz"
    tar_path.write_bytes(b"bundle")
    hashes = {"test.json": "a" * 64}

    result = deliver_to_azure(
        tar_path, hashes, host="rollback-ersin3-vm1", ssh_key=str(capture["key"]),
    )
    assert result["sha256_verified"] is True
    assert any(ERSIN3_LEGACY_VM1_HOST in arg for argv in capture["commands"] for arg in argv)

    capture["commands"].clear()
    result2 = deliver_to_azure(
        tar_path, hashes, host="rollback-ersin3-vm2", ssh_key=str(capture["key"]),
    )
    assert result2["sha256_verified"] is True
    assert any(ERSIN3_LEGACY_VM2_HOST in arg for argv in capture["commands"] for arg in argv)

    # raw retired addresses are rejected at every resolution point
    for retired in (ERSIN3_LEGACY_VM1_HOST, ERSIN3_LEGACY_VM2_HOST):
        with pytest.raises(ValueError, match="Unsupported Azure host"):
            deliver_to_azure(tar_path, hashes, host=retired, ssh_key=str(capture["key"]))


def _install_main_delivery_mocks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, receipt_out: Path,
) -> dict:
    state: dict = {"hosts": [], "discover_calls": 0}
    canonical_generation = {
        "generation_id": GENERATION["generation_id"],
        "snapshot_sha256": SNAPSHOT,
        "checkpoint_seq": CP,
        "canonical_export_sha256": "e" * 64,
    }
    monkeypatch.setattr(sync, "read_canonical_leontief_generation", lambda path: dict(canonical_generation))
    monkeypatch.setattr(sync, "pull_from_jetson", lambda stage, **kwargs: None)
    monkeypatch.setattr(
        sync, "validate_staged_jetson_artifacts",
        lambda stage, **kwargs: {
            "arrow_sha256": "a" * 64, "sbf_sha256": "b" * 64,
            "priors_json_sha256": "c" * 64, "hypotheses_sha256": "d" * 64,
        },
    )
    monkeypatch.setattr(sync, "build_atomic_bundle_tar", lambda *args, **kwargs: None)
    monkeypatch.setattr(sync.shutil, "copy2", lambda *args, **kwargs: None)
    monkeypatch.setattr(sync, "_resolve_allowed_receipt_out", lambda raw: receipt_out)

    def deliver(tar_path, expected_hashes, host=None, **kwargs):
        state["hosts"].append(host)
        return {"node": "azure", "target": str(host), "sha256_verified": True}

    monkeypatch.setattr(sync, "deliver_to_azure", deliver)
    monkeypatch.delenv("SHADOW_CROSS_NODE_EVIDENCE_BUS", raising=False)
    return state


def test_fix4_and_fix5_main_passes_the_raw_alias_and_skips_evidence_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt_out = tmp_path / "receipt.json"
    state = _install_main_delivery_mocks(monkeypatch, tmp_path, receipt_out)

    def discover(bus):
        state["discover_calls"] += 1
        return {"status": "UNBOUND"}

    monkeypatch.setattr(sync, "discover_evidence_binding", discover)
    rc = main([
        "--canonical-export", "unused-mock.arrow",
        "--azure-host", "rollback-ersin3-vm1",
    ])
    assert rc == 0
    # the RAW alias string is passed through; deliver_to_azure resolves
    # it (see fix 4 unit test above) while raw old IPs stay rejected
    assert state["hosts"] == ["rollback-ersin3-vm1"]
    # fix 5: without --evidence-bus (and without the environment variable)
    # the optional evidence path is skipped entirely - no discovery, no
    # AMBIGUOUS failure, no evidence lanes in the published receipt.
    assert state["discover_calls"] == 0
    report = json.loads(receipt_out.read_text(encoding="utf-8"))
    assert "evidence_lanes" not in report["receipt"]


def test_fix5_explicit_ambiguous_evidence_bus_still_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt_out = tmp_path / "receipt.json"
    _install_main_delivery_mocks(monkeypatch, tmp_path, receipt_out)
    # a bus with TWO receipt generation/package bindings is AMBIGUOUS;
    # an explicitly requested evidence export must fail closed on it.
    ambiguous_bus = _bus(tmp_path / "ambiguous.sqlite3", package_column=True)
    _receipt(ambiguous_bus, "run-a", GENERATION)
    _receipt(ambiguous_bus, "run-b", OLD_GENERATION)
    with pytest.raises(ValueError, match="ambiguous"):
        main([
            "--canonical-export", "unused-mock.arrow",
            "--evidence-bus", str(ambiguous_bus),
        ])


# ---------------------------------------------------------------------------
# Review fix 6 (MAJOR): a same-generation writer re-plan (same
# source_generation_id/rank, changed target_key) replaces the imported
# assignment group atomically under a fresh write_seq; a same-seq row
# change stays REPLAY_CONFLICT and never mixes old+new rows.
# ---------------------------------------------------------------------------
def test_fix6_writer_replan_replaces_assignments_atomically(tmp_path: Path) -> None:
    source = _bus(tmp_path / "vm2.sqlite3")
    _generation_with_assignments(source)
    target = _bus(tmp_path / "vm1.sqlite3")

    first_dir = tmp_path / "first"
    _export_assignments(source, first_dir, GENERATION)
    first = import_evidence_lanes(
        first_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert first["status"] == "IMPORTED"
    assert first["imported"] == 2

    # the REAL PKG-148 CR4 writer re-plans the same generation (same
    # generation_id, fresh monotonic write_seq, changed target_key at rank 1)
    write_leontief_ucb1_generation_bus(
        source,
        status="SUCCESS",
        reward_policy="zero",
        gamma=0.95,
        exploration_reserve_ratio=0.15,
        checkpoint_seq=CP,
        primal_rel_l1=0.0,
        primal_rel_linf=0.0,
        adjoint_rel_l1=0.0,
        adjoint_rel_linf=0.0,
        receipts_verified=1,
        effect_sequences_differ=1,
        effect_improved_boosted_targets=1,
        effect_boosted_target_count=2,
        effect_mean_boosted_rank_delta=1.0,
        effect_exploitation_selections=2,
        effect_distinct_exploitation_targets=2,
        source_priors_sha256="b" * 64,
        source_edges_sha256="c" * 64,
        assignments=[
            {"rank": 1, "step": 1, "target_key": "Scallop::pool::flash_loan",
             "is_exploration": 0, "channel": "exploitation"},
            {"rank": 2, "step": 2, "target_key": "Scallop::pool::swap",
             "is_exploration": 0, "channel": "exploitation"},
        ],
        receipts=[{"reader_id": "vm2-reader", "total_steps": 2, "exploration_pulls": 0, "verified": 1}],
        generation_id=SNAPSHOT,
    )

    replan_dir = tmp_path / "replan"
    replan_export = _export_assignments(source, replan_dir, GENERATION)
    replan_file = replan_dir / replan_export["lanes"]["assignments"]["file"]
    replan_payload = json.loads(replan_file.read_text(encoding="utf-8"))
    assert {row["source_write_seq"] for row in replan_payload["rows"]} == {2}
    replan_bytes = replan_file.read_bytes()  # the import archives the file

    replan = import_evidence_lanes(
        replan_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert replan["status"] == "IMPORTED"
    assert replan["imported"] == 2
    assert replan["replaced_assignments"] == 2
    # no old+new mixture: the control reader sees ONLY the new plan
    reader = read_cross_node_bus(target, generation=GENERATION, package_digest=PACKAGE)
    assert sorted(row["target_key"] for row in reader["assignments"]) == [
        "Scallop::pool::flash_loan", "Scallop::pool::swap",
    ]
    assert _count(target, "cross_node_leontief_assignments") == 2
    # the plan state advanced to the re-plan version
    con = sqlite3.connect(str(target))
    try:
        assert con.execute(
            "SELECT source_write_seq FROM cross_node_assignment_plan_state"
            " WHERE source_generation_id=?", (SNAPSHOT,),
        ).fetchone()[0] == 2
    finally:
        con.close()
    # provenance stays ADDITIVE: both plan versions remain evidenced
    assert _count(target, "cross_node_evidence_provenance") == 4

    # an identical replay of the re-plan delivery is a no-op duplicate
    replay_dir = tmp_path / "replay"
    replay_dir.mkdir()
    (replay_dir / replan_file.name).write_bytes(replan_bytes)
    replay = import_evidence_lanes(
        replay_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert replay["status"] == "REPLAYED"
    assert replay["duplicates"] == 2
    assert _count(target, "cross_node_leontief_assignments") == 2

    # NEGATIVE: a same-seq target_key change is a tamper, never an overwrite
    con = sqlite3.connect(str(source))
    try:
        con.execute(
            "UPDATE leontief_ucb1_assignment SET target_key=? WHERE generation_id=? AND rank=2",
            ("Scallop::pool::liquidate", SNAPSHOT),
        )
        con.commit()
    finally:
        con.close()
    tamper_dir = tmp_path / "tamper"
    _export_assignments(source, tamper_dir, GENERATION)
    conflict = import_evidence_lanes(
        tamper_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert conflict["status"] == "REPLAY_CONFLICT"
    after = read_cross_node_bus(target, generation=GENERATION, package_digest=PACKAGE)
    assert sorted(row["target_key"] for row in after["assignments"]) == [
        "Scallop::pool::flash_loan", "Scallop::pool::swap",
    ]
    assert _count(target, "cross_node_leontief_assignments") == 2


# ---------------------------------------------------------------------------
# Review fix 7 (MINOR): only the newest lane file per lane is imported
# actively; successfully imported files are archived additively under
# processed/; a failing import keeps its file active.
# ---------------------------------------------------------------------------
def _observations_source(tmp_path: Path, *, extra_run: bool) -> Path:
    source = _bus(tmp_path / "vm1.sqlite3", package_column=True)
    _observation(source, "run-1")
    _receipt(source, "run-1", GENERATION)
    if extra_run:
        _observation(source, "run-2", observed_at_ms=2_000)
        _receipt(source, "run-2", GENERATION)
    return source


def _touch(path: Path, mtime: int) -> None:
    os.utime(path, (mtime, mtime))


def test_fix7_only_newest_lane_file_is_imported_and_archived_additively(
    tmp_path: Path,
) -> None:
    # two historical observation lane versions: v1 (1 row) then v2 (2 rows)
    v1_source = _observations_source(tmp_path / "v1", extra_run=False)
    v1_out = tmp_path / "v1" / "lanes"
    v1_export = export_evidence_lanes(
        v1_source, v1_out, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    v2_source = _observations_source(tmp_path / "v2", extra_run=True)
    v2_out = tmp_path / "v2" / "lanes"
    v2_export = export_evidence_lanes(
        v2_source, v2_out, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    v1_file = v1_out / v1_export["lanes"]["observations"]["file"]
    v2_file = v2_out / v2_export["lanes"]["observations"]["file"]
    (incoming / v1_file.name).write_bytes(v1_file.read_bytes())
    (incoming / v2_file.name).write_bytes(v2_file.read_bytes())
    _touch(incoming / v1_file.name, 1_000)
    _touch(incoming / v2_file.name, 2_000)

    target = _bus(tmp_path / "vm2.sqlite3", package_column=True)
    result = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    # only the NEWEST file is imported; the older one is superseded and
    # is never re-imported (no repeated import of historical files)
    assert result["status"] == "IMPORTED"
    assert result["imported"] == 2
    assert {"file": v1_file.name, "status": "SUPERSEDED"} in result["skipped_files"]
    assert result["lanes"]["observations"]["row_count"] == 2
    # the successfully imported file is archived additively under processed/
    processed = incoming / "processed"
    assert (processed / v2_file.name).is_file()
    assert v2_file.name in result["archived_files"]
    # R2-1: the file it SUPERSEDED also leaves the active selection
    # permanently (additive processed/ archive) - otherwise the stale v1
    # would become the "newest" active file in the next cycle and could
    # never be imported without a REPLAY_CONFLICT.
    assert (processed / v1_file.name).is_file()
    assert v1_file.name in result["archived_superseded_files"]
    assert not any(incoming.glob("evidence_*.json"))

    # cycle 2: with nothing active left, the archived newest delivery is
    # confirmed read-only as an honest REPLAYED result
    archived_replay = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert archived_replay["status"] == "REPLAYED"
    assert archived_replay["duplicates"] == 2
    assert archived_replay["archived_replay"] is True
    assert _count(target, "ipc_framework_observations") == 2

    # cycle 3: the replay stays stable - no stale file ever becomes active
    stable = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert stable["status"] == "REPLAYED"
    assert stable["duplicates"] == 2
    assert _count(target, "ipc_framework_observations") == 2

    # NEGATIVE: a conflicting (tampered) newest file fails closed and
    # KEEPS its file active - nothing is archived on failure
    con = sqlite3.connect(str(v2_source))
    try:
        con.execute(
            "UPDATE ipc_framework_observations SET observed_delta=0.9 WHERE run_id='run-1'",
        )
        con.commit()
    finally:
        con.close()
    tamper_out = tmp_path / "tamper" / "lanes"
    tamper_export = export_evidence_lanes(
        v2_source, tamper_out, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    tamper_file = tamper_out / tamper_export["lanes"]["observations"]["file"]
    (incoming / tamper_file.name).write_bytes(tamper_file.read_bytes())
    _touch(incoming / tamper_file.name, 3_000)
    conflict = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert conflict["status"] == "REPLAY_CONFLICT"
    assert (incoming / tamper_file.name).is_file()  # failure keeps the file active
    assert not (processed / tamper_file.name).exists()
    assert _count(target, "ipc_framework_observations") == 2
    # the archived evidence history is still complete and untouched
    assert (processed / v2_file.name).is_file()
    assert (processed / v1_file.name).is_file()


# ---------------------------------------------------------------------------
# Owner-approved productive peer-transfer wiring: private VNet peer
# addresses and the dedicated service identity (no secret material in
# code; public addresses stay reserved for external reads).
# ---------------------------------------------------------------------------
def test_prod_peer_transfer_uses_private_peer_ip_and_service_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    commands: list[list[str]] = []

    def run(argv, **kwargs):
        commands.append([str(arg) for arg in argv])
        return SimpleNamespace(stdout="")

    monkeypatch.setattr(sync.subprocess, "run", run)
    key = tmp_path / "shadow_cross_node_ed25519"
    key.write_text("test-only-key-material", encoding="utf-8")
    lane = tmp_path / "evidence_observations_abcd1234_0123456789abcdef.json"
    lane.write_text("{}", encoding="utf-8")

    result = transfer_evidence_files(
        [lane], source_role="vm1", remote_role="vm2", ssh_key=str(key),
    )
    assert result["remote_host"] == PROD_PEER_HOSTS["vm2"]
    joined = [" ".join(argv) for argv in commands]
    assert joined and all(PROD_PEER_HOSTS["vm2"] in text for text in joined)
    assert all("IdentitiesOnly=yes" in text for text in joined)
    assert all(f"-i {key}" in text for text in joined)
    # the public peer address is never used for the transfer itself
    assert not any("20.84.49.17" in text for text in joined)


def test_prod_transport_defaults_to_the_service_identity_when_enforced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    _bus(ipc / "shadow_ipc_bus.sqlite3")
    _observation(ipc / "shadow_ipc_bus.sqlite3", "vm1-run-1")

    def verify(role, *, metadata=None):
        return {"role": role, "host": sync.PROD_HOST_ROLES[role]["host"], "imds": "TEST_MOCK"}

    monkeypatch.setattr(sync, "verify_production_host_role", verify)
    monkeypatch.setattr(
        sync, "validate_production_evidence_layout",
        lambda ipc_dir, canonical_export, evidence_root: (Path(ipc_dir), Path(canonical_export), Path(evidence_root)),
    )
    result = run_evidence_transport(
        "vm1", ipc_dir=ipc, canonical_export=canonical,
        evidence_root=tmp_path / "wire", transfer=False, enforce_production=True,
    )
    assert result["status"] == "TRANSPORT_OK"
    # the productive run binds to exactly the dedicated service identity
    assert result["peer_ssh_identity"] == str(PROD_PEER_SSH_IDENTITY)
    # ERSIN5-CONTROL-MATH-R2 (4): peer_host carries the actual PEER
    # address (vm2 when running as vm1), never the local role's own address.
    assert result["host"]["peer_host"] == PROD_PEER_HOSTS["vm2"]
    assert result["host"]["peer_host"] != PROD_PEER_HOSTS["vm1"]
    # an isolated run keeps NO identity default
    isolated = run_evidence_transport(
        "vm1", ipc_dir=ipc, canonical_export=canonical,
        evidence_root=tmp_path / "wire2", transfer=False, enforce_production=False,
    )
    assert isolated["peer_ssh_identity"] is None

def test_prod_transport_units_bind_private_peers_and_service_identity() -> None:
    root = REPO_ROOT / "scripts" / "monitoring" / "systemd"
    vm1 = (root / "shadow-vm1-cross-node-evidence-transport.service").read_text(encoding="utf-8")
    vm2 = (root / "shadow-vm2-cross-node-evidence-transport.service").read_text(encoding="utf-8")
    bridge = (root / "shadow-vm1-cross-node-control-bridge.service").read_text(encoding="utf-8")
    # the units bind the PRIVATE VNet peer of the remote role ...
    assert PROD_PEER_HOSTS["vm2"] in vm1  # vm1 transfers to vm2 over 10.40.1.4
    assert PROD_PEER_HOSTS["vm1"] in vm2  # vm2 transfers to vm1 over 10.41.1.4
    # ... and configure exactly the dedicated service identity (the units
    # carry the POSIX VM path, independent of the local platform separator)
    identity_posix = PROD_PEER_SSH_IDENTITY.as_posix()
    for text in (vm1, vm2):
        assert f"SHADOW_AZURE_SSH_KEY={identity_posix}" in text
        assert identity_posix in text
    # no public VM address (and no retired address) in any productive unit
    for text in (vm1, vm2, bridge):
        for public_or_retired in ("20.7.147.218", "20.84.49.17", "57.162.26.130", "135.222.208.253"):
            assert public_or_retired not in text, (public_or_retired, text[:80])
    # the units call the productive transport exactly as before
    assert "sync_jetson_leontief_cross_node.py --production-evidence-transport vm1" in vm1
    assert "sync_jetson_leontief_cross_node.py --production-evidence-transport vm2" in vm2


def test_prod_main_wires_the_service_identity_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_transport(role, **kwargs):
        captured.update(kwargs)
        return {"status": "TRANSPORT_OK", "role": role, "E2": 0, "E3": 0, "full_loop_accepted": False}

    monkeypatch.setattr(sync, "run_evidence_transport", fake_transport)
    monkeypatch.setenv("SHADOW_AZURE_SSH_KEY", str(PROD_PEER_SSH_IDENTITY))
    rc = main(["--production-evidence-transport", "vm1"])
    assert rc == 0
    # the unit's SHADOW_AZURE_SSH_KEY reaches the productive transport
    # unchanged and is what transfer_evidence_files turns into
    # "-i <identity> -o IdentitiesOnly=yes" (proven by the transfer test above).
    assert captured["ssh_key"] == str(PROD_PEER_SSH_IDENTITY)
    assert captured["ipc_dir"] == sync.PROD_IPC_DIR
    assert captured["canonical_export"] == sync.PROD_CANONICAL_EXPORT
    assert captured["evidence_root"] == sync.PROD_EVIDENCE_ROOT

# ---------------------------------------------------------------------------
# CodeRabbit round 2, fix 1 (MAJOR): superseded files leave the active
# selection permanently after a successful import; three cycles stay
# stable and a stale plan file can never mint a REPLAY_CONFLICT.
# ---------------------------------------------------------------------------
def test_round2_superseded_assignment_files_never_conflict_again(tmp_path: Path) -> None:
    source = _bus(tmp_path / "vm2.sqlite3")
    _generation_with_assignments(source)
    target = _bus(tmp_path / "vm1.sqlite3")

    # seq1: the first plan (source write_seq 1)
    seq1_dir = tmp_path / "seq1"
    _export_assignments(source, seq1_dir, GENERATION)
    seq1_file = next(seq1_dir.glob("evidence_assignments_*.json"))
    # seq2: the REAL writer re-plans the same generation (write_seq 2,
    # changed target_key at rank 1)
    write_leontief_ucb1_generation_bus(
        source,
        status="SUCCESS",
        reward_policy="zero",
        gamma=0.95,
        exploration_reserve_ratio=0.15,
        checkpoint_seq=CP,
        primal_rel_l1=0.0,
        primal_rel_linf=0.0,
        adjoint_rel_l1=0.0,
        adjoint_rel_linf=0.0,
        receipts_verified=1,
        effect_sequences_differ=1,
        effect_improved_boosted_targets=1,
        effect_boosted_target_count=2,
        effect_mean_boosted_rank_delta=1.0,
        effect_exploitation_selections=2,
        effect_distinct_exploitation_targets=2,
        source_priors_sha256="b" * 64,
        source_edges_sha256="c" * 64,
        assignments=[
            {"rank": 1, "step": 1, "target_key": "Scallop::pool::flash_loan",
             "is_exploration": 0, "channel": "exploitation"},
            {"rank": 2, "step": 2, "target_key": "Scallop::pool::swap",
             "is_exploration": 0, "channel": "exploitation"},
        ],
        receipts=[{"reader_id": "vm2-reader", "total_steps": 2, "exploration_pulls": 0, "verified": 1}],
        generation_id=SNAPSHOT,
    )
    seq2_dir = tmp_path / "seq2"
    _export_assignments(source, seq2_dir, GENERATION)
    seq2_file = next(seq2_dir.glob("evidence_assignments_*.json"))

    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / seq1_file.name).write_bytes(seq1_file.read_bytes())
    _touch(incoming / seq1_file.name, 1_000)
    (incoming / seq2_file.name).write_bytes(seq2_file.read_bytes())
    _touch(incoming / seq2_file.name, 2_000)

    # cycle 1: the NEWEST plan (seq2) is imported; the superseded seq1
    # leaves the active selection in the SAME additive processed/ archive
    first = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert first["status"] == "IMPORTED"
    assert first["imported"] == 2
    assert first["replaced_assignments"] == 0  # fresh target bus
    assert seq2_file.name in first["archived_files"]
    assert seq1_file.name in first["archived_superseded_files"]
    processed = incoming / "processed"
    assert (processed / seq1_file.name).is_file()
    assert (processed / seq2_file.name).is_file()
    assert not any(incoming.glob("evidence_*.json"))

    # cycles 2 and 3: without the permanent superseded removal the stale
    # seq1 (write_seq 1) would become the newest active file and mint a
    # REPLAY_CONFLICT against the imported write_seq 2 plan state
    for cycle in (2, 3):
        replay = import_evidence_lanes(
            incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
        )
        assert replay["status"] == "REPLAYED", (cycle, replay)
        assert replay["duplicates"] == 2
        assert _count(target, "cross_node_leontief_assignments") == 2
    reader = read_cross_node_bus(target, generation=GENERATION, package_digest=PACKAGE)
    assert sorted(row["target_key"] for row in reader["assignments"]) == [
        "Scallop::pool::flash_loan", "Scallop::pool::swap",
    ]


# ---------------------------------------------------------------------------
# CodeRabbit round 2, fix 2 (MAJOR): the VM1 observation first-binding
# ledger keeps the epoch-less bootstrap attribution stable across a
# canonical generation switch (G1 -> G2); new observations stay
# importable and a divergent later binding fails closed.
# ---------------------------------------------------------------------------
def test_round2_observation_first_binding_ledger_survives_generation_switch(
    tmp_path: Path,
) -> None:
    vm1_ipc = tmp_path / "vm1" / "ipc"
    vm1_bus = _bus(vm1_ipc / "shadow_ipc_bus.sqlite3", package_column=True)
    _observation(vm1_bus, "obs-old", observed_at_ms=500)
    canonical_g1 = _canonical(tmp_path / "canonical_g1")
    wire = tmp_path / "wire"

    # cycle 1 (canonical G1): the epoch-less source (no receipt rows, no
    # generation state) attributes obs-old via the explicit bootstrap
    # identity G1 and persists that FIRST binding additively in the
    # VM1-side ledger under evidence_root (the source bus stays ro).
    first = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=canonical_g1, evidence_root=wire,
        transfer=False, enforce_production=False,
    )
    assert first["status"] == "TRANSPORT_OK"
    ledger_path = wire / "observation_binding_ledger.json"
    ledger_g1 = json.loads(ledger_path.read_text(encoding="utf-8"))
    assert ledger_g1["bindings"]["obs-old"]["generation_id"] == GENERATION["generation_id"]
    assert ledger_g1["bindings"]["obs-old"]["package_digest"] == PACKAGE
    g1_file = Path(first["outgoing_files"][0])
    g1_rows = {row["run_id"]: row for row in json.loads(g1_file.read_text(encoding="utf-8"))["rows"]}
    assert g1_rows["obs-old"]["generation_id"] == GENERATION["generation_id"]

    vm2_bus = _bus(tmp_path / "vm2.sqlite3", package_column=True)
    incoming_g1 = tmp_path / "incoming_g1"
    incoming_g1.mkdir()
    (incoming_g1 / g1_file.name).write_bytes(g1_file.read_bytes())
    imported_g1 = import_evidence_lanes(
        incoming_g1, vm2_bus, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert imported_g1["status"] == "IMPORTED"
    assert imported_g1["imported"] == 1

    # cycle 2 (canonical switch to G2 plus a NEW observation): obs-old
    # keeps its ledgered FIRST binding G1 (never re-attributed to G2,
    # so the importer cannot hit a silent REPLAY_CONFLICT), obs-new
    # receives the current G2 bootstrap attribution.
    _observation(vm1_bus, "obs-new", observed_at_ms=2_000)
    canonical_g2 = _canonical(tmp_path / "canonical_g2", generation=NEXT_GENERATION)
    second = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=canonical_g2, evidence_root=wire,
        transfer=False, enforce_production=False,
    )
    assert second["status"] == "TRANSPORT_OK"
    g2_file = Path(second["outgoing_files"][0])
    g2_rows = {row["run_id"]: row for row in json.loads(g2_file.read_text(encoding="utf-8"))["rows"]}
    assert g2_rows["obs-old"]["generation_id"] == GENERATION["generation_id"]
    assert g2_rows["obs-old"]["snapshot_sha256"] == SNAPSHOT
    assert g2_rows["obs-new"]["generation_id"] == NEXT_GENERATION["generation_id"]
    ledger_g2 = json.loads(ledger_path.read_text(encoding="utf-8"))
    assert ledger_g2["bindings"]["obs-old"] == ledger_g1["bindings"]["obs-old"]
    assert ledger_g2["bindings"]["obs-new"]["generation_id"] == NEXT_GENERATION["generation_id"]

    # the G2 import on the SAME target bus is conflict-free: obs-old
    # stays on its first binding (row mismatch skip), obs-new imports
    incoming_g2 = tmp_path / "incoming_g2"
    incoming_g2.mkdir()
    (incoming_g2 / g2_file.name).write_bytes(g2_file.read_bytes())
    imported_g2 = import_evidence_lanes(
        incoming_g2, vm2_bus, NEXT_GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert imported_g2["status"] == "IMPORTED"
    assert imported_g2["imported"] == 1
    assert _count(vm2_bus, "ipc_framework_observations") == 2

    # cycle 3: the export is byte-stable and the ledger is immutable
    ledger_before = ledger_path.read_bytes()
    third = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=canonical_g2, evidence_root=wire,
        transfer=False, enforce_production=False,
    )
    assert third["export"]["lanes"]["observations"]["status"] == "UNCHANGED"
    assert ledger_path.read_bytes() == ledger_before

    # NEGATIVE: a later receipt binding the already-ledgered obs-old to
    # a DIFFERENT generation is a data break and fails closed
    _receipt(vm1_bus, "obs-old", NEXT_GENERATION)
    with pytest.raises(ValueError, match="binding ledger conflict"):
        export_evidence_lanes(
            vm1_bus, tmp_path / "conflict_out", NEXT_GENERATION,
            source_generation=NEXT_GENERATION, package_digest=PACKAGE,
            lane_allowlist=("observations",), require_bound=True,
            binding_ledger_path=ledger_path,
        )

# ---------------------------------------------------------------------------
# CodeRabbit round 3, fix 1 (MINOR): the archive replay confirms an
# archived delivery only with the COMPLETE binding and row hash against
# the committed provenance AND a matching bus row; a divergent
# observed_delta under the same run_id is a fail-closed REPLAY_CONFLICT.
# ---------------------------------------------------------------------------
def test_round3_archive_replay_requires_full_binding_and_row_match(tmp_path: Path) -> None:
    # build and archive the newest observations delivery (two bound rows)
    source = _bus(tmp_path / "vm1.sqlite3", package_column=True)
    _observation(source, "run-1")
    _receipt(source, "run-1", GENERATION)
    _observation(source, "run-2", observed_at_ms=2_000)
    _receipt(source, "run-2", GENERATION)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    lane_file = next(lanes.glob("evidence_observations_*.json"))
    (incoming / lane_file.name).write_bytes(lane_file.read_bytes())
    target = _bus(tmp_path / "vm2.sqlite3", package_column=True)
    assert import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )["status"] == "IMPORTED"

    # positive: the untouched archive is an honest REPLAYED
    ok = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert ok["status"] == "REPLAYED"
    assert ok["duplicates"] == 2

    # negative: a tampered bus row (observed_delta) under the same run_id
    # must NEVER be reported as REPLAYED
    con = sqlite3.connect(str(target))
    try:
        con.execute("UPDATE ipc_framework_observations SET observed_delta=0.9 WHERE run_id='run-1'")
        con.commit()
    finally:
        con.close()
    tampered = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert tampered["status"] == "REPLAY_CONFLICT"
    assert "diverges" in tampered["error"]

    # restore the bus row and tamper the committed provenance hash instead
    con = sqlite3.connect(str(target))
    try:
        con.execute("UPDATE ipc_framework_observations SET observed_delta=0.25 WHERE run_id='run-1'")
        saved_hash = con.execute(
            "SELECT row_sha256 FROM cross_node_evidence_provenance WHERE lane='observations' AND run_id='run-1'",
        ).fetchone()[0]
        con.execute(
            "UPDATE cross_node_evidence_provenance SET row_sha256=? WHERE lane='observations' AND run_id='run-1'",
            ("0" * 64,),
        )
        con.commit()
    finally:
        con.close()
    provenance_tamper = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert provenance_tamper["status"] == "REPLAY_CONFLICT"
    con = sqlite3.connect(str(target))
    try:
        con.execute(
            "UPDATE cross_node_evidence_provenance SET row_sha256=? WHERE lane='observations' AND run_id='run-1'",
            (saved_hash,),
        )
        con.commit()
    finally:
        con.close()
    restored = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert restored["status"] == "REPLAYED"


def test_round3_archive_replay_assignments_superseded_only_by_newer_plan(tmp_path: Path) -> None:
    source = _bus(tmp_path / "vm2.sqlite3")
    _generation_with_assignments(source)
    target = _bus(tmp_path / "vm1.sqlite3")
    seq1_dir = tmp_path / "seq1"
    _export_assignments(source, seq1_dir, GENERATION)
    seq1_file = next(seq1_dir.glob("evidence_assignments_*.json"))
    write_leontief_ucb1_generation_bus(
        source, status="SUCCESS", reward_policy="zero", gamma=0.95,
        exploration_reserve_ratio=0.15, checkpoint_seq=CP,
        primal_rel_l1=0.0, primal_rel_linf=0.0, adjoint_rel_l1=0.0, adjoint_rel_linf=0.0,
        receipts_verified=1, effect_sequences_differ=1,
        effect_improved_boosted_targets=1, effect_boosted_target_count=2,
        effect_mean_boosted_rank_delta=1.0, effect_exploitation_selections=2,
        effect_distinct_exploitation_targets=2, source_priors_sha256="b" * 64,
        source_edges_sha256="c" * 64,
        assignments=[
            {"rank": 1, "step": 1, "target_key": "Scallop::pool::flash_loan",
             "is_exploration": 0, "channel": "exploitation"},
            {"rank": 2, "step": 2, "target_key": "Scallop::pool::swap",
             "is_exploration": 0, "channel": "exploitation"},
        ],
        receipts=[{"reader_id": "vm2-reader", "total_steps": 2, "exploration_pulls": 0, "verified": 1}],
        generation_id=SNAPSHOT,
    )
    seq2_dir = tmp_path / "seq2"
    _export_assignments(source, seq2_dir, GENERATION)
    seq2_file = next(seq2_dir.glob("evidence_assignments_*.json"))
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / seq1_file.name).write_bytes(seq1_file.read_bytes())
    _touch(incoming / seq1_file.name, 1_000)
    (incoming / seq2_file.name).write_bytes(seq2_file.read_bytes())
    _touch(incoming / seq2_file.name, 2_000)
    assert import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    assert import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "REPLAYED"

    # legitimate supersede: a third plan (write_seq 3) replaces the group;
    # replaying the OLDER archived seq2 delivery (made the newest archived
    # file by timestamp) stays an honest REPLAYED
    write_leontief_ucb1_generation_bus(
        source, status="SUCCESS", reward_policy="zero", gamma=0.95,
        exploration_reserve_ratio=0.15, checkpoint_seq=CP,
        primal_rel_l1=0.0, primal_rel_linf=0.0, adjoint_rel_l1=0.0, adjoint_rel_linf=0.0,
        receipts_verified=1, effect_sequences_differ=1,
        effect_improved_boosted_targets=1, effect_boosted_target_count=2,
        effect_mean_boosted_rank_delta=1.0, effect_exploitation_selections=2,
        effect_distinct_exploitation_targets=2, source_priors_sha256="b" * 64,
        source_edges_sha256="c" * 64,
        assignments=[
            {"rank": 1, "step": 1, "target_key": "Scallop::pool::liquidate",
             "is_exploration": 0, "channel": "exploitation"},
            {"rank": 2, "step": 2, "target_key": "Scallop::pool::swap",
             "is_exploration": 0, "channel": "exploitation"},
        ],
        receipts=[{"reader_id": "vm2-reader", "total_steps": 2, "exploration_pulls": 0, "verified": 1}],
        generation_id=SNAPSHOT,
    )
    seq3_dir = tmp_path / "seq3"
    _export_assignments(source, seq3_dir, GENERATION)
    seq3_file = next(seq3_dir.glob("evidence_assignments_*.json"))
    (incoming / seq3_file.name).write_bytes(seq3_file.read_bytes())
    _touch(incoming / seq3_file.name, 3_000)
    replaced = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert replaced["status"] == "IMPORTED"
    assert replaced["replaced_assignments"] == 2
    processed = incoming / "processed"
    _touch(processed / seq2_file.name, 5_000)  # seq2 becomes the newest ARCHIVE
    older = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert older["status"] == "REPLAYED"  # superseded by a strictly newer plan

    # negative: the CURRENT plan's rows vanish from the bus without a newer
    # plan state -> fail closed, never an honest REPLAYED (the newest archive
    # file is the current seq3 plan again)
    _touch(processed / seq3_file.name, 6_000)
    con = sqlite3.connect(str(target))
    try:
        con.execute("DELETE FROM cross_node_leontief_assignments WHERE source_generation_id=?", (SNAPSHOT,))
        con.commit()
    finally:
        con.close()
    vanished = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert vanished["status"] == "REPLAY_CONFLICT"
    assert "vanished" in vanished["error"]

# ---------------------------------------------------------------------------
# CodeRabbit round 3, fix 2 (MAJOR): the transport derives generation AND
# package from the same canonical export bytes; a mid-cycle export switch
# fails closed and can never mint a mixed G1/G2 binding ledger.
# ---------------------------------------------------------------------------
def test_round3_transport_fails_closed_on_canonical_export_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical_g1 = _canonical(tmp_path / "canonical_g1")
    replacement = _canonical(tmp_path / "replacement", generation=NEXT_GENERATION)
    replacement_arrow = replacement.parent / "canonical_vm_leontief_atlas_priors.arrow"
    vm1_ipc = tmp_path / "vm1" / "ipc"
    vm1_bus = _bus(vm1_ipc / "shadow_ipc_bus.sqlite3")
    _observation(vm1_bus, "obs-x")

    original_binding = sync.canonical_package_binding
    g1_bytes = canonical_g1.read_bytes()

    def replace_after_package_read(path):
        package = original_binding(path)
        Path(path).write_bytes(replacement_arrow.read_bytes())
        return package

    monkeypatch.setattr(sync, "canonical_package_binding", replace_after_package_read)
    with pytest.raises(ValueError, match="canonical export changed while deriving"):
        run_evidence_transport(
            "vm1", ipc_dir=vm1_ipc, canonical_export=canonical_g1,
            evidence_root=tmp_path / "wire_a", transfer=False, enforce_production=False,
        )

    # a switch DURING the cycle (after the derivation, around the lane/
    # ledger writes) fails closed too, and the ledger stays unmixed
    monkeypatch.undo()
    canonical_g1.write_bytes(g1_bytes)  # restore the G1 export for part 2
    original_export = sync.export_evidence_lanes

    def export_and_switch(bus, out_dir, generation, **kwargs):
        result = original_export(bus, out_dir, generation, **kwargs)
        canonical_g1.write_bytes(replacement_arrow.read_bytes())
        return result

    monkeypatch.setattr(sync, "export_evidence_lanes", export_and_switch)
    wire_b = tmp_path / "wire_b"
    with pytest.raises(ValueError, match="canonical export changed during the transport cycle"):
        run_evidence_transport(
            "vm1", ipc_dir=vm1_ipc, canonical_export=canonical_g1,
            evidence_root=wire_b, transfer=False, enforce_production=False,
        )
    ledger_path = wire_b / "observation_binding_ledger.json"
    if ledger_path.is_file():
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        assert ledger["bindings"]
        assert all(
            entry["generation_id"] == GENERATION["generation_id"]
            for entry in ledger["bindings"].values()
        )


# ---------------------------------------------------------------------------
# CodeRabbit round 3, fix 3 (MAJOR): a natively bound observation keeps its
# saved generation (G1 stays G1) even on an epoch-less source; bootstrap
# ledger entries exist only for actually newly bound rows, and a partial
# native binding fails closed.
# ---------------------------------------------------------------------------
def _native_bound_source(
    path: Path, run_id: str, *, snapshot: str = SNAPSHOT, checkpoint: int = CP,
    complete: bool = True,
) -> Path:
    bus = _bus(path, package_column=True)
    con = sqlite3.connect(str(bus))
    try:
        for column, kind in (
            ("generation_id", "TEXT"), ("snapshot_sha256", "TEXT"),
            ("checkpoint_seq", "INTEGER"), ("package_digest", "TEXT"),
        ):
            con.execute(f"ALTER TABLE ipc_framework_observations ADD COLUMN {column} {kind}")
        values = [
            run_id, "Movy_Concolic", "scallop", "pool::swap", "oracle_lag",
            "CLASS2_COVERAGE", 0.25, "a" * 64, 1_000,
        ]
        if complete:
            values = values + [GENERATION["generation_id"], snapshot, checkpoint, PACKAGE]
        else:
            values = values + [GENERATION["generation_id"], None, None, None]
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            values,
        )
        con.commit()
    finally:
        con.close()
    return bus


def test_round3_native_bound_observation_keeps_its_generation_without_ledger(
    tmp_path: Path,
) -> None:
    vm1_ipc = tmp_path / "vm1" / "ipc"
    vm1_bus = _native_bound_source(
        vm1_ipc / "shadow_ipc_bus.sqlite3", "obs-native", complete=True,
    )
    wire = tmp_path / "wire"
    first = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=_canonical(tmp_path / "canonical_g1"),
        evidence_root=wire, transfer=False, enforce_production=False,
    )
    assert first["status"] == "TRANSPORT_OK"
    g1_file = Path(first["outgoing_files"][0])
    row = json.loads(g1_file.read_text(encoding="utf-8"))["rows"][0]
    # the SAVED native G1 binding is exported unchanged (epoch-less source,
    # but the row is bound) - and no bootstrap ledger entry is minted
    assert row["generation_id"] == GENERATION["generation_id"]
    ledger_path = wire / "observation_binding_ledger.json"
    assert not ledger_path.is_file()

    # canonical switch to G2: the row KEEPS G1 (no G2 bootstrap, no ledger,
    # no follow-up conflict on any importer)
    second = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=_canonical(tmp_path / "canonical_g2", generation=NEXT_GENERATION),
        evidence_root=wire, transfer=False, enforce_production=False,
    )
    assert second["status"] == "TRANSPORT_OK"
    g2_file = Path(second["outgoing_files"][0])
    row_g2 = json.loads(g2_file.read_text(encoding="utf-8"))["rows"][0]
    assert row_g2["generation_id"] == GENERATION["generation_id"]
    assert row_g2["snapshot_sha256"] == SNAPSHOT
    assert not ledger_path.is_file()

    # NEGATIVE: a partial native binding is not representable - fail closed
    partial_bus = _native_bound_source(
        tmp_path / "partial.sqlite3", "obs-partial", complete=False,
    )
    with pytest.raises(ValueError, match="partial native observation provenance"):
        export_evidence_lanes(
            partial_bus, tmp_path / "partial_out", GENERATION,
            source_generation=GENERATION, package_digest=PACKAGE,
            lane_allowlist=("observations",), require_bound=True,
        )


# ---------------------------------------------------------------------------
# CodeRabbit round 3, fix 4 (UNVERIFIED drain): the vm2 transport drains
# freshly imported observations right after the successful import and
# BEFORE the assignment export, so an unverified generation (honest export
# failure) never leaves imported rows hanging; a failed import never drains.
# ---------------------------------------------------------------------------
def test_round3_vm2_drains_imported_observations_before_the_assignment_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edge_memory import sync_unified_multi_graph as graph

    canonical = _canonical(tmp_path / "canonical")
    vm2_ipc = tmp_path / "vm2" / "ipc"
    vm2_bus = _bus(vm2_ipc / "shadow_ipc_bus.sqlite3")
    # an UNVERIFIED generation: the assignment export must fail honestly
    _generation_with_assignments(vm2_bus, receipts_verified=0)

    vm1_source = _bus(tmp_path / "vm1.sqlite3", package_column=True)
    _observation(vm1_source, "vm1-run-1")
    _receipt(vm1_source, "vm1-run-1", GENERATION)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        vm1_source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
    )
    wire = tmp_path / "wire"
    incoming = wire / "incoming" / "from_vm1"
    incoming.mkdir(parents=True)
    for path in lanes.glob("evidence_*.json"):
        (incoming / path.name).write_bytes(path.read_bytes())

    drain_calls: list[dict] = []

    def drain(bus, memory, *, ipc_dir, limit):
        drain_calls.append(
            {"bus": Path(bus), "memory": Path(memory), "ipc_dir": Path(ipc_dir), "limit": limit},
        )
        return {"ok": True, "status": "DRAINED", "processed": 1}

    monkeypatch.setattr(
        graph, "process_pending_framework_observation_events", drain,
    )

    # the import succeeds, the bounded drain runs, THEN the assignment
    # export fails honestly on the unverified generation - no hang
    with pytest.raises(ValueError, match="GENERATION_NOT_VERIFIED"):
        run_evidence_transport(
            "vm2", ipc_dir=vm2_ipc, canonical_export=canonical, evidence_root=wire,
            transfer=False, enforce_production=False,
        )
    assert len(drain_calls) == 1
    assert drain_calls[0]["bus"] == vm2_bus
    assert drain_calls[0]["ipc_dir"] == vm2_ipc
    assert drain_calls[0]["memory"] == vm2_ipc.parent / "data" / "memory"
    assert drain_calls[0]["limit"] == 32
    # the imported observation IS committed on the bus (drained, not hanging)
    assert _count(vm2_bus, "ipc_framework_observations") == 1

    # NEGATIVE: a failed import never drains
    broken_wire = tmp_path / "broken_wire"
    broken_incoming = broken_wire / "incoming" / "from_vm1"
    broken_incoming.mkdir(parents=True)
    (broken_incoming / "evidence_observations_deadbeef_0123456789abcdef.json").write_text("{}", encoding="utf-8")
    drain_calls.clear()
    with pytest.raises(ValueError, match="failed closed"):
        run_evidence_transport(
            "vm2", ipc_dir=vm2_ipc, canonical_export=canonical,
            evidence_root=broken_wire, transfer=False, enforce_production=False,
        )
    assert drain_calls == []

# ---------------------------------------------------------------------------
# ERSIN5-CONTROL-MATH-R2: Control/Math review round 2 -- one positive and
# negative test pair per finding, isolated tmp_path fixtures only.
# ---------------------------------------------------------------------------
def _r2_control_document(ipc: Path, *, updated_at_ms: int, freshness: int = 0, feed_ids: list[str] | None = None, privilege: list[str] | None = None) -> dict:
    ipc.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "scallop",
        "package_digest": PACKAGE,
        "checkpoint": CP,
        "privilege_functions": privilege if privilege is not None else ["pool::liquidate", "pool::swap"],
        "include_modules": ["pool"],
        "include_functions": privilege if privilege is not None else ["pool::liquidate", "pool::swap"],
        "pyth_feed_status": "UNAVAILABLE",
        "pyth_freshness_epoch_ms": freshness,
        "pyth_vaa_verified": False,
        "pyth_feed_ids": feed_ids or [],
        "updated_at_ms": updated_at_ms,
    }
    (ipc / "movy_control_scallop.json").write_text(json.dumps(document), encoding="utf-8")
    return document


def test_control_math_r2_vm2_transport_peer_host_is_the_actual_vm1_peer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical = _canonical(tmp_path / "canonical")
    vm2_ipc = tmp_path / "vm2" / "ipc"
    vm2_bus = _bus(vm2_ipc / "shadow_ipc_bus.sqlite3")
    _generation_with_assignments(vm2_bus)

    def verify(role, *, metadata=None):
        return {"role": role, "host": sync.PROD_HOST_ROLES[role]["host"], "imds": "TEST_MOCK"}

    monkeypatch.setattr(sync, "verify_production_host_role", verify)
    monkeypatch.setattr(
        sync, "validate_production_evidence_layout",
        lambda ipc_dir, canonical_export, evidence_root: (Path(ipc_dir), Path(canonical_export), Path(evidence_root)),
    )
    result = run_evidence_transport(
        "vm2", ipc_dir=vm2_ipc, canonical_export=canonical,
        evidence_root=tmp_path / "wire", transfer=False, enforce_production=True,
    )
    assert result["status"] == "TRANSPORT_OK"
    # R2 (4): peer_host carries the actual PEER address (vm1 for a vm2 run),
    # never the local vm2 role's own private address.
    assert result["host"]["peer_host"] == PROD_PEER_HOSTS["vm1"]
    assert result["host"]["peer_host"] != PROD_PEER_HOSTS["vm2"]


def test_control_math_r2_observation_export_is_bounded_and_honest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _bus(tmp_path / "source.sqlite3", package_column=True)
    for index in range(1, 6):
        _observation(source, "run-" + str(index), observed_at_ms=index * 100)
        _receipt(source, "run-" + str(index), GENERATION)
    lanes = tmp_path / "lanes"
    monkeypatch.setattr(sync, "OBSERVATION_EXPORT_ROW_LIMIT", 3)

    def _export() -> dict:
        return export_evidence_lanes(
            source, lanes, GENERATION, source_generation=GENERATION,
            package_digest=PACKAGE, lane_allowlist=("observations",), require_bound=True,
        )

    exported = _export()
    report = exported["lanes"]["observations"]
    assert report["status"] == "EXPORTED"
    assert report["row_count"] == 3
    assert report["total_source_rows"] == 5
    assert report["truncated"] is True
    payload = json.loads((lanes / report["file"]).read_text(encoding="utf-8"))
    assert payload["row_count"] == 3
    assert payload["export_bound"] == {
        "row_limit": 3, "total_source_rows": 5, "truncated": True,
    }
    # the bounded window is the NEWEST three observations, newest first
    assert [row["run_id"] for row in payload["rows"]] == ["run-5", "run-4", "run-3"]

    # an unchanged source stays byte-stable: UNCHANGED, no new lane file
    assert _export()["lanes"]["observations"]["status"] == "UNCHANGED"

    # the honest bound marker is consumable: the importer accepts the
    # digest-covered export_bound exactly like any other lane contract
    target = _bus(tmp_path / "target.sqlite3", package_column=True)
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / report["file"]).write_bytes((lanes / report["file"]).read_bytes())
    imported = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert imported["status"] == "IMPORTED"
    assert imported["imported"] == 3

    # NEGATIVE: a flipped truncated flag is a malformed bound marker
    # (the successful import archived the delivered copy under
    # incoming/processed/; the tamper template comes from the export dir and
    # is re-staged as a fresh ACTIVE delivery)
    tampered = json.loads((lanes / report["file"]).read_text(encoding="utf-8"))
    tampered["export_bound"]["truncated"] = False
    (incoming / report["file"]).write_text(
        json.dumps(tampered, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    malformed = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert malformed["status"] == "INVALID_LANE"
    assert "export_bound is malformed" in malformed["error"]

    # NEGATIVE: a shape-consistent but digest-diverging bound marker is a
    # digest mismatch, never a silently accepted rewrite
    tampered = json.loads((lanes / report["file"]).read_text(encoding="utf-8"))
    tampered["export_bound"]["truncated"] = True
    tampered["export_bound"]["total_source_rows"] = 4
    (incoming / report["file"]).write_text(
        json.dumps(tampered, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    digest_tamper = import_evidence_lanes(
        incoming, target, GENERATION, PACKAGE, lane_allowlist=("observations",),
    )
    assert digest_tamper["status"] == "INVALID_LANE"
    assert "digest mismatch" in digest_tamper["error"]


def test_control_math_r2_newer_source_document_same_plan_is_not_replay_conflict(
    tmp_path: Path,
) -> None:
    from scripts.ops import shadow_control_channel_bridge as control

    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    _export_assignments(source, lanes, GENERATION)
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"

    _r2_control_document(ipc, updated_at_ms=1_000)
    applied = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert applied["status"] == "EFFECT_APPLIED", applied

    # POSITIVE (R2-3): a strictly NEWER source document with the SAME plan
    # (changed non-selector material + newer source timestamp) re-applies
    # legitimately -- never a REPLAY_CONFLICT, never a silent skip.
    _r2_control_document(ipc, updated_at_ms=2_000, freshness=500, feed_ids=["feed-1"])
    renewed = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)
    assert renewed["status"] == "NO_SELECTOR_EFFECT", renewed
    assert renewed["control_rows_updated"] == 1
    assert renewed["selector_changes"] == 0
    readback = control.read_rust_compatible_control(bus, "scallop", PACKAGE, CP)
    assert readback["pyth_freshness_ms"] == 500
    assert readback["pyth_feed_count"] == 1
    assert readback["updated_at_ms"] == 2_000
    assert readback["privilege_functions"] == ["pool::swap", "pool::liquidate"]
    assert _count(bus, "ipc_movy_control_assignment_provenance") == 1
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT updated_at_ms FROM ipc_movy_control_assignment_provenance"
            " WHERE target_name='scallop'"
        ).fetchone()[0] == 6_000
    finally:
        con.close()

    # NEGATIVE: the SAME source timestamp with divergent bus material stays
    # a fail-closed REPLAY_CONFLICT (tamper is never silently healed).
    con = sqlite3.connect(str(bus))
    try:
        con.execute("UPDATE ipc_movy_control SET pyth_feed_count=99 WHERE target_name='scallop'")
        con.commit()
        tampered = con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone()
    finally:
        con.close()
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=7_000)
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone() == tampered
        con.execute("UPDATE ipc_movy_control SET pyth_feed_count=1 WHERE target_name='scallop'")
        con.commit()
    finally:
        con.close()

    # NEGATIVE: a rewritten bus SOURCE timestamp (below the source document
    # timestamp) is NOT a newer source generation. With feedback-reordered
    # selectors the bus state is unexplainable and stays REPLAY_CONFLICT.
    observation = {
        "run_id": "r2-feedback-1", "framework_id": "Movy_Concolic",
        "target_slug": "scallop", "module_fn": "pool::liquidate",
        "defect_class": "oracle_lag", "reward_class": "CLASS2_COVERAGE",
        "observed_delta": 1.0, "source_sha256": "d" * 64, "observed_at_ms": 7_500,
    }
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        feedback = control.apply_observation_feedback(con, [observation])
    finally:
        con.close()
    assert feedback["controls_reordered"] == 1
    con = sqlite3.connect(str(bus))
    try:
        # SQL numeric literals do not accept Python-style underscores.
        con.execute("UPDATE ipc_movy_control SET updated_at_ms=1999 WHERE target_name='scallop'")
        con.commit()
        timestamp_tampered = con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone()
    finally:
        con.close()
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=8_000)
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone() == timestamp_tampered
    finally:
        con.close()


def test_control_math_r2_per_target_plan_selector_overflow_is_bounded_fail_closed(
    tmp_path: Path,
) -> None:
    from scripts.ops import shadow_control_channel_bridge as control

    def _wide_canonical(root: Path, count: int) -> Path:
        root.mkdir(parents=True, exist_ok=True)
        rows = []
        for index in range(count):
            rows.append({
                "target_key": "Scallop::pool::fn" + format(index, "03d"),
                "doc_package_key": "Scallop",
                "move_package_digest": PACKAGE,
                "module_fn": "pool::fn" + format(index, "03d"),
                "primal_effort": 1.0,
                "adjoint_leverage": 2.0,
                "e1_prior_raw": 0.1,
                "spectral_radius_hat": 0.5,
                "kappa_cond": 2.0,
                "checkpoint_seq": CP,
                "generation_id": GENERATION["generation_id"],
                "imported_at": "2026-12-31T00:00:00+00:00",
                "imported_at_unix": 1_800_000_000,
            })
        path = root / "canonical_vm_leontief_atlas_priors.arrow"
        write_canonical_leontief_sbf_and_arrow(
            rows, arrow_path=path, sbf_path=root / "leontief_atlas_priors.sbf",
            json_compat_path=root / "leontief_atlas_priors.json",
            checkpoint_seq=CP, snapshot_sha256=SNAPSHOT,
            generation_id=GENERATION["generation_id"],
            imported_at="2026-12-31T00:00:00+00:00",
        )
        return path

    def _prepared_bus(ipc: Path, count: int) -> Path:
        bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
        source = _bus(ipc.parent / ("source-" + str(count) + ".sqlite3"))
        keys = ["Scallop::pool::fn" + format(index, "03d") for index in range(count)]
        _generation_with_assignments(source, target_keys=keys)
        lanes = ipc.parent / ("lanes-" + str(count))
        _export_assignments(source, lanes, GENERATION)
        assert import_evidence_lanes(
            lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
        )["status"] == "IMPORTED"
        return bus

    # NEGATIVE: a plan whose OWN per-target selector list exceeds the fixed
    # Rust read bound (128) fails closed at the bounded per-target
    # construction -- repeatable, no partial write, source document intact.
    canonical = _wide_canonical(tmp_path / "canonical", 130)
    ipc = tmp_path / "ipc"
    bus = _prepared_bus(ipc, 130)
    _r2_control_document(ipc, updated_at_ms=1_000, privilege=[])
    source_bytes = (ipc / "movy_control_scallop.json").read_bytes()
    for _ in range(2):
        with pytest.raises(ValueError, match="exceeds 128 selectors"):
            control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
        assert _count(bus, "ipc_movy_control") == 0
        assert _count(bus, "ipc_movy_control_assignment_provenance") == 0
        assert (ipc / "movy_control_scallop.json").read_bytes() == source_bytes

    # boundary: EXACTLY 128 plan selectors still apply (the bound never
    # rejects a representable plan)
    boundary_canonical = _wide_canonical(tmp_path / "boundary", 128)
    boundary_ipc = tmp_path / "boundary-ipc"
    boundary_bus = _prepared_bus(boundary_ipc, 128)
    _r2_control_document(boundary_ipc, updated_at_ms=1_000, privilege=[])
    applied = control.run_assignment_control_once(
        boundary_ipc, canonical_export=boundary_canonical, now_ms=5_000,
    )
    assert applied["status"] == "EFFECT_APPLIED", applied
    readback = control.read_rust_compatible_control(boundary_bus, "scallop", PACKAGE, CP)
    assert len(readback["privilege_functions"]) == 128
    assert readback["privilege_functions"][0] == "pool::fn000"
    assert readback["privilege_functions"][-1] == "pool::fn127"


def test_control_math_r2_feedback_cancellation_residue_is_not_a_signal(
    tmp_path: Path,
) -> None:
    from scripts.ops import shadow_control_channel_bridge as control

    ipc = tmp_path / "ipc"
    _r2_control_document(ipc, updated_at_ms=1_000)
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        assert control.publish_control_documents(con, control.load_control_documents(ipc)) == 1
    finally:
        con.close()

    def _obs(run_id: str, module_fn: str, reward: str, delta: float, at_ms: int) -> dict:
        return {
            "run_id": run_id, "framework_id": "Movy_Concolic",
            "target_slug": "scallop", "module_fn": module_fn,
            "defect_class": "oracle_lag", "reward_class": reward,
            "observed_delta": delta, "source_sha256": "e" * 64, "observed_at_ms": at_ms,
        }

    # +0.3 coverage then -0.1/-0.2 refutations for the same selector leave a
    # float cancellation residue (~-2.8e-17): NOT a signal. math.isclose with
    # the explicit tolerances keeps it out; an exact != 0.0 comparison would
    # have minted a spurious reorder + feedback receipt.
    residue = [
        _obs("r2-res-1", "pool::liquidate", "CLASS2_COVERAGE", 0.3, 1_100),
        _obs("r2-res-2", "pool::liquidate", "CLASS3_REFUTED", 0.1, 1_200),
        _obs("r2-res-3", "pool::liquidate", "CLASS3_REFUTED", 0.2, 1_300),
    ]
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        quiet = control.apply_observation_feedback(con, residue)
    finally:
        con.close()
    assert quiet["controls_reordered"] == 0
    assert quiet["feedback_receipts"] == 0
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT privilege_fns_csv FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()[0] == "pool::liquidate,pool::swap"
        assert con.execute("SELECT COUNT(*) FROM ipc_movy_control_feedback_provenance").fetchone()[0] == 0
    finally:
        con.close()

    # a GENUINE measured signal still reorders (the tolerance never swallows it)
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        signal = control.apply_observation_feedback(
            con, [_obs("r2-sig-1", "pool::swap", "CLASS2_COVERAGE", 0.25, 1_400)],
        )
    finally:
        con.close()
    assert signal["controls_reordered"] == 1
    assert signal["feedback_receipts"] == 1
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT privilege_fns_csv FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()[0] == "pool::swap,pool::liquidate"
    finally:
        con.close()



# ---------------------------------------------------------------------------
# PKG174-TRANSPORT-DEFERRED-R3: only a fresh divergent exact-Jetson window
# may turn the VM2 bound-export GENERATION_MISMATCH into a no-transfer
# deferral.  The last successful receipt is never rewritten.
# ---------------------------------------------------------------------------
def _pkg174_mismatched_vm2(
    tmp_path: Path, *, bus_generation: dict = GENERATION,
    canonical_generation: dict = NEXT_GENERATION,
) -> tuple[Path, Path]:
    ipc = tmp_path / "vm2" / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    _generation_with_assignments(
        bus, snapshot=bus_generation["snapshot_sha256"],
        checkpoint=bus_generation["checkpoint_seq"],
    )
    canonical = _canonical(tmp_path / "canonical", generation=canonical_generation)
    return ipc, canonical


def _pkg174_write_status(
    ipc: Path, *, kind: str = "held", age_seconds: float = 0.0,
    divergent: bool = True, base_generation: dict | None = None,
    jetson_generation: dict | None = None,
) -> Path:
    ipc.mkdir(parents=True, exist_ok=True)
    # Native telemetry binds the UCB1 bus to the recomputed BASE.  The
    # immutable canonical handoff instead names the JETSON delivery that is
    # still waiting for its exact blend.
    base = base_generation or GENERATION
    jetson = jetson_generation or NEXT_GENERATION
    if kind == "open":
        recompute_status = "PRIORS_UPDATED"
        # Native OPEN carries only the newly recomputed base identity.  The
        # preceding Jetson identity is available in the same cycle's blend.
        window = {
            "status": "OPEN_FOR_EXACT_JETSON_DELIVERY",
            "hold_base": False,
            "base_generation_id": base["generation_id"],
            "base_snapshot_sha256": base["snapshot_sha256"],
        }
    else:
        recompute_status = "JETSON_GENERATION_WINDOW_HELD"
        window = {
            "status": "WAITING_FOR_EXACT_JETSON_GENERATION",
            "hold_base": True,
            "divergent_base": divergent,
            "base_generation_id": base["generation_id"],
            "base_snapshot_sha256": base["snapshot_sha256"],
            "jetson_generation_id": jetson["generation_id"],
        }
    document = {
        "status": "OK",
        "ts_utc": (
            datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
        ).isoformat(),
        "leontief_recompute": {"status": recompute_status},
        "jetson_generation_window": window,
        "leontief_arrow_blend": {
            "status": "GENERATION_MISMATCH_SKIPPED",
            "divergent_base": divergent,
            "base_generation_id": base["generation_id"],
            "jetson_generation_id": jetson["generation_id"],
        },
    }
    path = ipc / "multi_graph_feedback_status.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _pkg174_forbidden_transfer(*args, **kwargs):
    raise AssertionError("deferred/refused VM2 transport must not reach SSH/SCP")


def _pkg174_last_success_sentinel(
    evidence_root: Path, *, role: str = "vm2",
) -> tuple[Path, bytes]:
    evidence_root.mkdir(parents=True, exist_ok=True)
    path = evidence_root / f"last_{role}_transport.json"
    payload = b'{"status":"TRANSPORT_OK","receipt":"last-success-must-survive"}\n'
    path.write_bytes(payload)
    return path, payload


def test_pkg174_open_window_defers_without_export_or_transfer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ipc, canonical = _pkg174_mismatched_vm2(tmp_path)
    _pkg174_write_status(ipc, kind="open")
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    result = run_evidence_transport(
        "vm2", ipc_dir=ipc, canonical_export=canonical,
        evidence_root=evidence_root, transfer=True, enforce_production=False,
    )

    assert result["status"] == "ASSIGNMENT_EXPORT_DEFERRED_GENERATION_WINDOW"
    assert result["export"]["status"] == "GENERATION_MISMATCH"
    assert result["export"]["file_count"] == 0
    assert result["outgoing_files"] == []
    assert result["delivery"] == {
        "status": "NOT_ATTEMPTED_GENERATION_WINDOW", "count": 0,
    }
    assert result["jetson_window"]["status"] == "OPEN_FOR_EXACT_JETSON_DELIVERY"
    assert result["jetson_window"]["status_age_seconds"] <= 300.0
    assert result["jetson_window"]["generation_binding"] == {
        "canonical_generation_id": NEXT_GENERATION["generation_id"],
        "bus_generation_id": GENERATION["generation_id"],
        "base_generation_id": GENERATION["generation_id"],
        "jetson_generation_id": NEXT_GENERATION["generation_id"],
    }
    assert last_success.read_bytes() == sentinel
    deferred_path = evidence_root / "last_vm2_transport_deferred.json"
    deferred = json.loads(deferred_path.read_text(encoding="utf-8"))
    assert deferred["status"] == "ASSIGNMENT_EXPORT_DEFERRED_GENERATION_WINDOW"
    assert result["deferred_report"] == str(deferred_path)
    assert not list((evidence_root / "outgoing" / "vm2").glob("evidence_*.json"))


@pytest.mark.parametrize("kind", ["open", "held"])
def test_pkg174_vm1_window_defers_without_export_or_transfer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    ipc = tmp_path / "vm1" / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    _generation_with_assignments(bus)  # native base G1 on the UCB1 bus
    _observation(bus, "vm1-observation")
    canonical = _canonical(
        tmp_path / "canonical", generation=NEXT_GENERATION,
    )  # immutable Jetson handoff G2
    _pkg174_write_status(ipc, kind=kind)
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(
        evidence_root, role="vm1",
    )
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    result = run_evidence_transport(
        "vm1", ipc_dir=ipc, canonical_export=canonical,
        evidence_root=evidence_root, transfer=True, enforce_production=False,
    )

    assert result["status"] == "OBSERVATION_EXPORT_DEFERRED_GENERATION_WINDOW"
    assert result["export"]["status"] == "GENERATION_MISMATCH"
    assert result["export"]["file_count"] == 0
    assert result["import"] is None
    assert result["observation_drain"] is None
    assert result["outgoing_files"] == []
    assert result["delivery"] == {
        "status": "NOT_ATTEMPTED_GENERATION_WINDOW", "count": 0,
    }
    assert result["jetson_window"]["generation_binding"] == {
        "canonical_generation_id": NEXT_GENERATION["generation_id"],
        "bus_generation_id": GENERATION["generation_id"],
        "base_generation_id": GENERATION["generation_id"],
        "jetson_generation_id": NEXT_GENERATION["generation_id"],
    }
    assert last_success.read_bytes() == sentinel
    deferred_path = evidence_root / "last_vm1_transport_deferred.json"
    assert json.loads(deferred_path.read_text(encoding="utf-8"))["status"] == result["status"]
    assert not list((evidence_root / "outgoing" / "vm1").glob("evidence_*.json"))


@pytest.mark.parametrize("case", ["stale", "reversed"])
def test_pkg174_vm1_invalid_window_never_defers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str,
) -> None:
    ipc = tmp_path / "vm1" / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    _generation_with_assignments(bus)
    _observation(bus, "vm1-observation")
    canonical = _canonical(tmp_path / "canonical", generation=NEXT_GENERATION)
    if case == "stale":
        _pkg174_write_status(ipc, age_seconds=301.0)
    else:
        _pkg174_write_status(
            ipc, base_generation=NEXT_GENERATION,
            jetson_generation=GENERATION,
        )
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(
        evidence_root, role="vm1",
    )
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    with pytest.raises(ValueError):
        run_evidence_transport(
            "vm1", ipc_dir=ipc, canonical_export=canonical,
            evidence_root=evidence_root, transfer=True, enforce_production=False,
        )
    assert last_success.read_bytes() == sentinel
    assert not (evidence_root / "last_vm1_transport_deferred.json").exists()
    assert not list((evidence_root / "outgoing" / "vm1").glob("evidence_*.json"))


def test_pkg174_main_held_window_exit_zero_then_stale_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    ipc, canonical = _pkg174_mismatched_vm2(tmp_path)
    _pkg174_write_status(ipc, kind="held")
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)

    def verify(role, *, metadata=None):
        return {"role": role, "host": sync.PROD_HOST_ROLES[role]["host"], "imds": "TEST_MOCK"}

    monkeypatch.setattr(sync, "PROD_IPC_DIR", ipc)
    monkeypatch.setattr(sync, "PROD_CANONICAL_EXPORT", canonical)
    monkeypatch.setattr(sync, "PROD_EVIDENCE_ROOT", evidence_root)
    monkeypatch.setattr(sync, "verify_production_host_role", verify)
    monkeypatch.setattr(
        sync, "validate_production_evidence_layout",
        lambda ipc_dir, canonical_export, root: (Path(ipc_dir), Path(canonical_export), Path(root)),
    )
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)
    monkeypatch.delenv("SHADOW_AZURE_SSH_KEY", raising=False)
    argv = ["--production-evidence-transport", "vm2", "--ssh-connect-timeout", "15"]

    assert main(argv) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "ASSIGNMENT_EXPORT_DEFERRED_GENERATION_WINDOW"
    assert printed["jetson_window"]["status"] == "JETSON_GENERATION_WINDOW_HELD"
    assert last_success.read_bytes() == sentinel
    deferred_path = evidence_root / "last_vm2_transport_deferred.json"
    deferred_before_stale = deferred_path.read_bytes()

    # The hard freshness budget is 300 s.  Once exceeded, the same mismatch
    # returns to the normal nonzero production refusal and writes nothing.
    _pkg174_write_status(ipc, kind="held", age_seconds=301.0)
    assert main(argv) == 1
    refused = json.loads(capsys.readouterr().out)
    assert refused["status"] == "PRODUCTION_TRANSPORT_REFUSED"
    assert "stale or future-dated" in refused["error"]
    assert last_success.read_bytes() == sentinel
    assert deferred_path.read_bytes() == deferred_before_stale


def test_pkg174_exact_generation_parity_keeps_existing_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ipc = tmp_path / "vm2" / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    _generation_with_assignments(bus)
    canonical = _canonical(tmp_path / "canonical")
    evidence_root = tmp_path / "wire"
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    # No telemetry file is needed on the unchanged exact-parity path.
    result = run_evidence_transport(
        "vm2", ipc_dir=ipc, canonical_export=canonical,
        evidence_root=evidence_root, transfer=False, enforce_production=False,
    )
    assert result["status"] == "TRANSPORT_OK"
    assert result["export"]["generation_check"]["status"] == "BOUND"
    assert result["export"]["lanes"]["assignments"]["status"] == "EXPORTED"
    assert len(result["outgoing_files"]) == 1
    assert Path(result["outgoing_files"][0]).is_file()
    assert json.loads(
        (evidence_root / "last_vm2_transport.json").read_text(encoding="utf-8")
    )["status"] == "TRANSPORT_OK"
    assert not (evidence_root / "last_vm2_transport_deferred.json").exists()


@pytest.mark.parametrize("case", ["missing", "malformed", "stale", "future", "not_divergent"])
def test_pkg174_mismatch_status_deviations_remain_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str,
) -> None:
    ipc, canonical = _pkg174_mismatched_vm2(tmp_path)
    status_path = ipc / "multi_graph_feedback_status.json"
    if case == "malformed":
        status_path.write_text("{not-json", encoding="utf-8")
    elif case == "stale":
        _pkg174_write_status(ipc, age_seconds=301.0)
    elif case == "future":
        _pkg174_write_status(ipc, age_seconds=-1.0)
    elif case == "not_divergent":
        _pkg174_write_status(ipc, kind="open", divergent=False)
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    with pytest.raises(ValueError):
        run_evidence_transport(
            "vm2", ipc_dir=ipc, canonical_export=canonical,
            evidence_root=evidence_root, transfer=True, enforce_production=False,
        )
    assert last_success.read_bytes() == sentinel
    assert not (evidence_root / "last_vm2_transport_deferred.json").exists()
    assert not list((evidence_root / "outgoing" / "vm2").glob("evidence_*.json"))


def test_pkg174_other_bound_export_refusal_is_never_deferred(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ipc = tmp_path / "vm2" / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    _generation_with_assignments(bus, receipts_verified=0)
    canonical = _canonical(tmp_path / "canonical")
    _pkg174_write_status(ipc, kind="open")
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    with pytest.raises(ValueError, match="GENERATION_NOT_VERIFIED"):
        run_evidence_transport(
            "vm2", ipc_dir=ipc, canonical_export=canonical,
            evidence_root=evidence_root, transfer=True, enforce_production=False,
        )
    assert last_success.read_bytes() == sentinel
    assert not (evidence_root / "last_vm2_transport_deferred.json").exists()


@pytest.mark.parametrize("kind", ["open", "held"])
def test_pkg174_fresh_window_for_another_generation_pair_never_defers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    # The rejected transfer is canonical G3 with a G2 UCB1 bus.  A fresh,
    # divergent G1->G2 window is unrelated and must not mint a no-transfer
    # success even though its Jetson id happens to equal the bus generation.
    ipc, canonical = _pkg174_mismatched_vm2(
        tmp_path, bus_generation=NEXT_GENERATION,
        canonical_generation=THIRD_GENERATION,
    )
    _pkg174_write_status(ipc, kind=kind)
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    with pytest.raises(ValueError, match="does not match the rejected"):
        run_evidence_transport(
            "vm2", ipc_dir=ipc, canonical_export=canonical,
            evidence_root=evidence_root, transfer=True, enforce_production=False,
        )
    assert last_success.read_bytes() == sentinel
    assert not (evidence_root / "last_vm2_transport_deferred.json").exists()
    assert not list((evidence_root / "outgoing" / "vm2").glob("evidence_*.json"))


@pytest.mark.parametrize("kind", ["open", "held"])
def test_pkg174_reversed_native_pair_never_defers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    # The rejected transfer is canonical G2 with a G1 UCB1 bus.  Telemetry
    # that instead claims base=G2 and Jetson=G1 is the historical reversed
    # binding, not evidence for this transfer, and must remain a refusal.
    ipc, canonical = _pkg174_mismatched_vm2(tmp_path)
    _pkg174_write_status(
        ipc, kind=kind, base_generation=NEXT_GENERATION,
        jetson_generation=GENERATION,
    )
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    with pytest.raises(ValueError, match="does not match the rejected"):
        run_evidence_transport(
            "vm2", ipc_dir=ipc, canonical_export=canonical,
            evidence_root=evidence_root, transfer=True, enforce_production=False,
        )
    assert last_success.read_bytes() == sentinel
    assert not (evidence_root / "last_vm2_transport_deferred.json").exists()
    assert not list((evidence_root / "outgoing" / "vm2").glob("evidence_*.json"))


@pytest.mark.parametrize("kind", ["open", "held"])
@pytest.mark.parametrize("missing_field", ["base_generation_id", "jetson_generation_id"])
def test_pkg174_missing_native_generation_identity_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    kind: str, missing_field: str,
) -> None:
    ipc, canonical = _pkg174_mismatched_vm2(tmp_path)
    status_path = _pkg174_write_status(ipc, kind=kind)
    document = json.loads(status_path.read_text(encoding="utf-8"))
    if kind == "open" and missing_field == "jetson_generation_id":
        identity_holder = document["leontief_arrow_blend"]
    else:
        identity_holder = document["jetson_generation_window"]
    identity_holder.pop(missing_field)
    status_path.write_text(json.dumps(document), encoding="utf-8")
    evidence_root = tmp_path / "wire"
    last_success, sentinel = _pkg174_last_success_sentinel(evidence_root)
    monkeypatch.setattr(sync, "transfer_evidence_files", _pkg174_forbidden_transfer)

    with pytest.raises(ValueError, match="lacks the rejected transfer"):
        run_evidence_transport(
            "vm2", ipc_dir=ipc, canonical_export=canonical,
            evidence_root=evidence_root, transfer=True, enforce_production=False,
        )
    assert last_success.read_bytes() == sentinel
    assert not (evidence_root / "last_vm2_transport_deferred.json").exists()
    assert not list((evidence_root / "outgoing" / "vm2").glob("evidence_*.json"))
