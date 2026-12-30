"""PKG163 Track5 CodeRabbit outbox/authority/ranker follow-up negatives.

All stores are isolated tmp_path fixtures.  No production service, deployment,
Mainnet transaction, E2/E3 claim or database reset is performed.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402
from src.sui_audit_workflow.scheduler import EventResetUcbBandit  # noqa: E402


@pytest.fixture(autouse=True)
def _bounded_test_disk_reserve(monkeypatch):
    monkeypatch.setenv("SHADOW_OUTBOX_DISK_RESERVE_BYTES", "1048576")
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_ROWS", raising=False)
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_BYTES", raising=False)
    monkeypatch.delenv("SHADOW_DRAIN_MAX_RETRY_ATTEMPTS", raising=False)


@pytest.fixture(scope="module")
def orch():
    path = REPO_ROOT / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("pkg163_outbox_followup_orch", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _append(outbox: Path, assignment_id: str, **overrides):
    kwargs = {
        "assignment_id": assignment_id,
        "run_id": "run-" + assignment_id,
        "reward_kind": "REWARD_WITHHELD",
        "reward_value": 0.0,
        "package_digest": "d" * 64,
        "payload": {"phase": "intent", "commit_reward": False, "replay_event": None},
        "fencing_token": "fence-" + assignment_id,
        "event_class": "OBSERVATION",
    }
    kwargs.update(overrides)
    return sumg._pkg161_durable_outbox_append(outbox, **kwargs)


def _finding(tier: str = "E2_TECHNICAL", **identity):
    row = {
        "protocol": "cetus_clmm",
        "module": "pool",
        "function": "swap",
        "detector": "invariant_check",
        "evidence_tier": tier,
        "frameworks": ["Movy_Concolic"],
        "net_extraction_usd": 0.0,
        "summary": "pkg163 isolated fixture",
        "canonical_finding_key": "pkg163-promotion-key",
    }
    row.update(identity)
    return row


def _gate_bus(ipc: Path, *, job_id: str, status: str = "VERIFIED_E2"):
    ipc.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    try:
        con.execute(
            "CREATE TABLE ipc_validation_queue ("
            " job_id TEXT PRIMARY KEY, package_digest TEXT, checkpoint INTEGER,"
            " status TEXT, updated_at_ms INTEGER, non_vacuous_verified INTEGER,"
            " patched_control_executed INTEGER, patched_control TEXT,"
            " witness_families_mask INTEGER, bayes_confidence REAL,"
            " secondary_tool TEXT, verifier_signoff INTEGER, net_delta_usd REAL) STRICT"
        )
        con.execute(
            "INSERT INTO ipc_validation_queue VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                job_id, "f" * 64, 341905794, status, 1, 1, 1, "ZERO_LOSS_PASS",
                3, 0.95, "cvc5", 1 if status == "VERIFIED_E3" else 0,
                250.0 if status == "VERIFIED_E3" else 0.0,
            ),
        )
        con.commit()
    finally:
        con.close()


def _isolate_ingest(monkeypatch):
    monkeypatch.setattr(sumg, "_parity_stores_enabled", lambda: False)
    monkeypatch.setattr(
        sumg, "load_and_merge_persisted_dual_graph",
        lambda _memory: ([], [], {"graph_load_state": "isolated-test"}),
    )
    monkeypatch.setattr(
        sumg, "recompute_leontief_priors_from_graph",
        lambda *_args: {"status": "ISOLATED_TEST"},
    )


def _observation_bus(ipc: Path, count: int, prefix: str = "row"):
    ipc.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    try:
        con.execute(
            "CREATE TABLE ipc_framework_observations ("
            " run_id TEXT PRIMARY KEY, framework_id TEXT, target_slug TEXT,"
            " module_fn TEXT, defect_class TEXT, reward_class TEXT,"
            " observed_delta REAL, source_sha256 TEXT, observed_at_ms INTEGER) STRICT"
        )
        con.executemany(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (f"{prefix}-{i}", "F", "t", "m::f", "d", "UNPROVEN", 0.0,
                 f"{i:064x}", 1000 + i)
                for i in range(count)
            ],
        )
        con.commit()
    finally:
        con.close()


def _mark_processed(bus: Path, run_id: str):
    artifact = f"{int(run_id.rsplit('-', 1)[1]):064x}"
    event_id = sumg._pkg161_event_id("OBSERVATION_INGESTED", run_id, artifact)
    con = sqlite3.connect(str(bus))
    try:
        con.execute(sumg.PKG161_OBSERVATION_STATE_DDL)
        con.execute(
            "INSERT INTO ipc_observation_event_state VALUES (?,?,?,?)"
            " ON CONFLICT(event_id) DO UPDATE SET status='PROCESSED'",
            (event_id, "PROCESSED", "{}", 1),
        )
        con.commit()
    finally:
        con.close()


def test_duplicate_returns_stored_fencing_version_and_payload(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    payload = {
        "phase": "intent", "commit_reward": True,
        "decision": {"reward_kind": "REWARD_COMMITTED", "reward_value": 0.25},
        "replay_event": {"assignment_id": "OBS-dup"},
    }
    first = _append(outbox, "OBS-dup", payload=payload, fencing_token="stored-fence")
    duplicate = _append(outbox, "OBS-dup", payload=payload, fencing_token="new-writer")
    assert first["status"] == "APPENDED"
    assert duplicate["status"] == "DUPLICATE"
    assert duplicate["offset_id"] == first["offset_id"]
    assert duplicate["version"] == 1
    assert duplicate["fencing_token"] == "stored-fence"
    assert duplicate["payload"]["decision"]["reward_value"] == 0.25


def test_coalesce_uses_projected_total_unacked_volume(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "1024")
    outbox = tmp_path / "outbox.sqlite3"
    assert _append(outbox, "A", payload={"blob": "x" * 700}, event_class="CONTROL")["status"] == "APPENDED"
    assert _append(outbox, "B", payload={"blob": "y" * 200}, event_class="CONTROL")["status"] == "APPENDED"
    refused = _append(
        outbox, "B", payload={"blob": "z" * 500}, event_class="CONTROL",
    )
    # The new payload alone fits; SUM(unacked)-current+new does not.
    assert refused["status"] == "BACKPRESSURE"
    assert "coalesce payload would exceed" in refused["reason"]


def test_coalesce_shrink_is_allowed_after_cap_is_lowered(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.sqlite3"
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "4096")
    assert _append(outbox, "A", payload={"blob": "x" * 2000}, event_class="CONTROL")["status"] == "APPENDED"
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "1024")
    shrunk = _append(outbox, "A", payload={"small": True}, event_class="CONTROL")
    assert shrunk["status"] == "COALESCED"
    assert shrunk["version"] == 2


def test_ack_archives_bandit_snapshot_caps_only_unacked_and_replays_archive(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_ROWS", "1")
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    first = _append(outbox, "OBS-archived")
    snapshot_path = tmp_path / "bandit.json"
    snapshot_bytes = b'{"arms":{"arm":{"pulls":1}}}'
    snapshot_path.write_bytes(snapshot_bytes)
    ack = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=first["offset_id"], fencing_token=first["fencing_token"],
        version=1, bandit_state_path=snapshot_path,
    )
    assert ack["status"] == "ACKED"
    assert ack["archive"]["status"] == "SNAPSHOT_BOUND"
    # The ACKed row no longer consumes the unacked row cap.
    second = _append(outbox, "OBS-live")
    assert second["status"] == "APPENDED"
    con = sqlite3.connect(str(outbox))
    try:
        archived = con.execute(
            "SELECT bandit_snapshot_json, bandit_snapshot_sha256"
            " FROM pkg161_observation_outbox_archive WHERE assignment_id='OBS-archived'"
        ).fetchone()
        assert json.loads(archived[0])["arms"]["arm"]["pulls"] == 1
        assert archived[1] == hashlib.sha256(snapshot_bytes).hexdigest()
        # Model a future valid compaction: the archive must remain replayable.
        con.execute("DELETE FROM pkg161_observation_outbox WHERE assignment_id='OBS-archived'")
        con.commit()
    finally:
        con.close()
    replay = sumg._pkg161_durable_outbox_replay_rewards(
        outbox, tmp_path / "persistent_bandit_state.json"
    )
    assert replay["status"] == "NOTHING_TO_REPLAY"
    assert replay["records"] == 2
    assert replay["archive_records_scanned"] == 1


def test_missing_outbox_replay_has_own_status(tmp_path):
    result = sumg._pkg161_durable_outbox_replay_rewards(
        tmp_path / "absent.sqlite3", tmp_path / "state.json"
    )
    assert result["status"] == "MISSING_OUTBOX"
    assert result["records"] == 0


def test_existing_intent_resumes_stored_decision_replay_and_fencing(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    bus = ipc / "shadow_ipc_bus.sqlite3"
    sqlite3.connect(str(bus)).close()
    outbox = ipc / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    replay_event = {
        "event": "RewardCommitted", "arm_id": "F", "assignment_id": "OBS-run-resume",
        "reward": 0.25, "outcome_verified": True, "package_digest": "d" * 64,
        "run_id": "run-resume", "source_generation": "gen", "evidence_tier": "E1",
    }
    stored = _append(
        outbox, "OBS-run-resume", run_id="run-resume", fencing_token="stored-fence",
        reward_kind="REWARD_COMMITTED", reward_value=0.25,
        payload={
            "phase": "intent", "commit_reward": True, "replay_event": replay_event,
            "decision": {
                "reward_kind": "REWARD_COMMITTED", "reward_value": 0.25,
                "stale_observation": False,
            },
        },
    )
    assert stored["status"] == "APPENDED"
    monkeypatch.setattr(
        sumg, "_pkg161_register_observation_arm_once",
        lambda *_args: {"status": "already_registered"},
    )
    finding = {
        "observed_delta": 0.9, "verdict": "E1_CANDIDATE",
        "reward_class": "CLASS2_COVERAGE", "framework_id": "F",
        "observed_at_ms": 1000, "target_slug": "t", "source_generation": "gen-new",
        "source_revision": "a" * 64, "scope": "t", "provenance": "test",
        "evidence_tier": "E1",
    }
    phase = sumg._pkg161_observation_reward_phase(
        bus_path=bus, ucb_state_path=ipc / "persistent_bandit_state.json",
        ingress_id="ingress", run_id="run-resume", parent_event_id="",
        artifact="a" * 64, finding=finding, graph_commit_payload={},
        graph_commit_ok=True, inserted=False, state_seen=None,
        reward_lock_mode="replica_fallback",
    )
    assert phase["outbox_resume"] is True
    assert phase["reward_value"] == 0.25
    assert phase["replay_event"] == replay_event
    assert phase["outbox_fencing"] == "stored-fence"
    assert phase["outbox_version"] == 1


def test_processed_duplicate_reconciles_missing_ack(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    _observation_bus(ipc, 1, "processed")
    bus = ipc / "shadow_ipc_bus.sqlite3"
    _mark_processed(bus, "processed-0")
    outbox = ipc / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    stored = _append(
        outbox, "OBS-processed-0", run_id="processed-0", fencing_token="retry-fence",
        payload={
            "phase": "intent", "commit_reward": False, "replay_event": None,
            "decision": {"reward_kind": "REWARD_WITHHELD", "reward_value": 0.0},
        },
    )
    (ipc / "persistent_bandit_state.json").write_text('{"arms":{}}', encoding="utf-8")
    result = sumg.process_framework_observation_event(
        bus, tmp_path / "mem", ipc_dir=ipc, run_id="processed-0"
    )
    assert result["status"] == "DUPLICATE"
    assert result["outbox_ack"]["status"] == "ACKED"
    row = sumg._pkg161_durable_outbox_read(outbox)[0]
    assert row["offset_id"] == stored["offset_id"] and row["acked"] is True


def test_authority_never_falls_back_to_foreign_bus(tmp_path, monkeypatch):
    memory = tmp_path / "memory"
    _gate_bus(memory / "shadow_ipc", job_id="run-1")
    selected = tmp_path / "selected-but-missing"
    monkeypatch.setenv("SHADOW_IPC_DIR", str(selected))
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    result = sumg._authoritative_evidence_tier_readback(
        memory, _finding(run_id="run-1", package_digest="f" * 64, checkpoint=341905794)
    )
    assert result["authority"] == "NO_AUTHORITATIVE_READER"
    assert result["bus_path"] == str(selected / "shadow_ipc_bus.sqlite3")


def test_gate_requires_run_job_even_with_package_and_checkpoint(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    _gate_bus(ipc, job_id="gate-job")
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    result = sumg._authoritative_evidence_tier_readback(
        tmp_path, _finding(package_digest="f" * 64, checkpoint=341905794)
    )
    assert result["authority"] == "NO_AUTHORITATIVE_READER"
    assert "run_id/job_id" in result["reason"]


def test_e3_authority_may_authorize_e2_claim(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    _gate_bus(ipc, job_id="run-e3-for-e2", status="VERIFIED_E3")
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    _isolate_ingest(monkeypatch)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding("E2_TECHNICAL", run_id="run-e3-for-e2",
                 package_digest="f" * 64, checkpoint=341905794),
    )
    record = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert record["evidence_tier"] == "E2_TECHNICAL"
    assert record["tier_authority"]["authorized_tier"] == "E3_VERIFIED"


def test_promotion_appends_and_latest_reader_wins(tmp_path, monkeypatch):
    selected = tmp_path / "selected"
    monkeypatch.setenv("SHADOW_IPC_DIR", str(selected))
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    _isolate_ingest(monkeypatch)
    finding = _finding(
        "E2_TECHNICAL", run_id="run-promote",
        package_digest="f" * 64, checkpoint=341905794,
    )
    first = sumg.ingest_verified_finding_and_recompute_priors(tmp_path, finding)
    assert first["effective_tier"] == "E1_UNVERIFIED_CLAIM"
    _gate_bus(selected, job_id="run-promote")
    promoted = sumg.ingest_verified_finding_and_recompute_priors(tmp_path, finding)
    assert promoted["effective_tier"] == "E2_TECHNICAL"
    assert promoted["promoted_from_evidence_tier"] == "E1_UNVERIFIED_CLAIM"
    repeated = sumg.ingest_verified_finding_and_recompute_priors(tmp_path, finding)
    assert repeated["appended_to_ledger"] is False
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 2
    latest = sumg._read_latest_verified_finding_records(ledger)
    assert latest["pkg163-promotion-key"]["evidence_tier"] == "E2_TECHNICAL"


def test_drain_cursor_resets_when_bus_uuid_changes(tmp_path):
    bus = tmp_path / "ipc" / "shadow_ipc_bus.sqlite3"
    bus.parent.mkdir()
    sqlite3.connect(str(bus)).close()
    sumg._pkg161_drain_cursor_save(bus, 7)
    assert sumg._pkg161_drain_cursor_load(bus) == 7
    con = sqlite3.connect(str(bus))
    try:
        con.execute("UPDATE pkg161_bus_identity SET bus_uuid='new-bus-generation'")
        con.commit()
    finally:
        con.close()
    assert sumg._pkg161_drain_cursor_load(bus) == 0


def test_drain_continues_after_error_but_cursor_stays_at_gap(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    _observation_bus(ipc, 3, "gap")
    bus = ipc / "shadow_ipc_bus.sqlite3"
    failed = {"gap-0"}
    calls = []

    def fake_process(bus_path, memory_dir, *, ipc_dir=None, run_id="", parent_event_id=""):
        calls.append(run_id)
        if run_id in failed:
            return {"ok": False, "status": "GRAPH_COMMIT_FAILED", "run_id": run_id}
        _mark_processed(bus_path, run_id)
        return {"ok": True, "status": "PROCESSED", "run_id": run_id}

    monkeypatch.setattr(sumg, "process_framework_observation_event", fake_process)
    first = sumg.process_pending_framework_observation_events(
        bus, tmp_path, ipc_dir=ipc, limit=3, page_size=2
    )
    assert [r["status"] for r in first["results"]] == [
        "GRAPH_COMMIT_FAILED", "PROCESSED", "PROCESSED",
    ]
    assert first["processed"] == 2
    assert first["drain_cursor_rowid"] == 0
    failed.clear()
    second = sumg.process_pending_framework_observation_events(
        bus, tmp_path, ipc_dir=ipc, limit=3, page_size=2
    )
    assert second["processed"] == 1
    assert second["drain_cursor_rowid"] == 3
    assert calls == ["gap-0", "gap-1", "gap-2", "gap-0"]


def test_drain_retry_cap_is_explicit_and_never_acks_row(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    _observation_bus(ipc, 1, "poison")
    bus = ipc / "shadow_ipc_bus.sqlite3"
    monkeypatch.setenv("SHADOW_DRAIN_MAX_RETRY_ATTEMPTS", "2")
    calls = []

    def always_fail(*_args, run_id="", **_kwargs):
        calls.append(run_id)
        return {"ok": False, "status": "GRAPH_COMMIT_FAILED", "run_id": run_id}

    monkeypatch.setattr(sumg, "process_framework_observation_event", always_fail)
    first = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc)
    second = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc)
    third = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc)
    assert first["results"][0]["status"] == "GRAPH_COMMIT_FAILED"
    assert second["results"][0]["status"] == "RETRY_CAP_REACHED"
    assert third["results"][0]["status"] == "RETRY_CAP_REACHED"
    assert calls == ["poison-0", "poison-0"]
    assert third["drain_cursor_rowid"] == 0


def _ranker_bus(ipc: Path, *, with_package_column=True):
    ipc.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    try:
        con.execute(
            "CREATE TABLE ipc_movy_control (target_name TEXT PRIMARY KEY,"
            " checkpoint INTEGER, package_digest TEXT) STRICT"
        )
        con.execute("INSERT INTO ipc_movy_control VALUES ('t',42,?)", ("0x" + "D" * 64,))
        if with_package_column:
            con.execute(
                "CREATE TABLE ipc_closed_loop_receipts (run_id TEXT PRIMARY KEY,"
                " checkpoint_seq INTEGER, package_digest TEXT, snapshot_sha256 TEXT) STRICT"
            )
            con.execute(
                "INSERT INTO ipc_closed_loop_receipts VALUES ('run-rank',42,?,?)",
                ("0x" + "d" * 64, "f" * 64),
            )
        else:
            con.execute(
                "CREATE TABLE ipc_closed_loop_receipts (run_id TEXT PRIMARY KEY,"
                " checkpoint_seq INTEGER, snapshot_sha256 TEXT) STRICT"
            )
            con.execute(
                "INSERT INTO ipc_closed_loop_receipts VALUES ('run-rank',42,?)",
                ("d" * 64,),
            )
        con.commit()
    finally:
        con.close()


def _ranker_call(ipc: Path):
    state_path = ipc / "persistent_bandit_state.json"
    bandit = EventResetUcbBandit(state_path=str(state_path))
    bandit.register_arm("Skry_TreeSitter_CPG", package_digest="")
    bandit.save_state(str(state_path))
    finding = {
        "framework_id": "Skry_TreeSitter_CPG", "target_slug": "t",
        "reward_class": "CLASS2_COVERAGE", "observed_delta": 16.0,
    }
    return sumg._pkg162_apply_observation_ranker_reward(
        bus_path=ipc / "shadow_ipc_bus.sqlite3", ucb_state_path=state_path,
        finding=finding, run_id="run-rank",
    )


def test_ranker_uses_run_package_digest_not_snapshot_and_accepts_0x(tmp_path):
    ipc = tmp_path / "ipc"
    _ranker_bus(ipc)
    result = _ranker_call(ipc)
    assert result["status"] == "APPLIED"
    provenance = result["target_provenance"]
    assert provenance["obs_package_digest_from_receipt"] == "d" * 64
    assert provenance["obs_package_digest_from_receipt"] != "f" * 64  # snapshot
    assert provenance["current_package_digest"] == "d" * 64


def test_ranker_legacy_snapshot_only_receipt_fails_closed(tmp_path):
    ipc = tmp_path / "ipc"
    _ranker_bus(ipc, with_package_column=False)
    result = _ranker_call(ipc)
    assert result["status"] == "IDENTITY_MISSING_NO_POSITIVE_REWARD"
    assert result["reward"] == 0.0


def test_quarantine_scans_beyond_50_files_and_64k_prefix(orch, tmp_path):
    root = tmp_path / "package"
    root.mkdir()
    for index in range(55):
        text = "module t::m { fun f() {} }\n"
        if index == 54:
            text = ("x" * 70000) + "\nSHADOW_MODEL_SPEC\n"
        (root / f"file{index:02d}.move").write_text(text, encoding="utf-8")
    assert orch._is_quarantined_model_spec_dir(str(root), []) is True


def test_prover_never_runs_when_move_toml_has_quarantine_marker(orch, tmp_path, monkeypatch):
    root = tmp_path / "package"
    (root / "sources").mkdir(parents=True)
    (root / "Move.toml").write_text("[package]\n# CALIBRATION_ONLY\n", encoding="utf-8")
    (root / "sources" / "real.move").write_text(
        "module t::m { public fun f() {} }\n", encoding="utf-8"
    )
    monkeypatch.setattr(
        orch, "_find_tool_bin",
        lambda name, _win_rel=None: "fake-sui-prover" if name == "sui-prover" else None,
    )

    def forbidden_run(*_args, **_kwargs):
        raise AssertionError("sui-prover must not run for quarantined input")

    monkeypatch.setattr(orch.subprocess, "run", forbidden_run)
    result = orch.forward_movy_candidates_to_orthogonal_frameworks(
        str(root), candidate_modules=[], run_cli=True, skip_kuzu_ingest=True
    )
    assert result["sui_prover"]["status"] == "QUARANTINE_EXCLUDED"
    assert result["sui_prover"]["executed"] is False


def test_productive_feed_allows_later_authoritative_promotion(orch, tmp_path, monkeypatch):
    selected = tmp_path / "ipc"
    monkeypatch.setattr(orch, "_resolve_leontief_memory_dir", lambda _value=None: tmp_path)
    _isolate_ingest(monkeypatch)
    finding = _finding(
        "E2_TECHNICAL", run_id="run-feed-promote",
        package_digest="f" * 64, checkpoint=341905794,
    )
    first = orch.feed_new_findings_to_leontief_priors(
        [finding], memory_dir=tmp_path, ipc_dir=selected
    )
    assert first["ingested_count"] == 1
    _gate_bus(selected, job_id="run-feed-promote")
    promoted = orch.feed_new_findings_to_leontief_priors(
        [finding], memory_dir=tmp_path, ipc_dir=selected
    )
    assert promoted["ingested_count"] == 1
    duplicate = orch.feed_new_findings_to_leontief_priors(
        [finding], memory_dir=tmp_path, ipc_dir=selected
    )
    assert duplicate["ingested_count"] == 0
    assert duplicate["skipped_count"] == 1
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 2
    assert sumg._read_latest_verified_finding_records(ledger)[
        "pkg163-promotion-key"
    ]["evidence_tier"] == "E2_TECHNICAL"


def test_drain_prefix_reconciles_processed_but_unacked_intent(tmp_path):
    ipc = tmp_path / "ipc"
    _observation_bus(ipc, 2, "acked-prefix")
    bus = ipc / "shadow_ipc_bus.sqlite3"
    _mark_processed(bus, "acked-prefix-0")
    _mark_processed(bus, "acked-prefix-1")
    outbox = ipc / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    stored = _append(
        outbox, "OBS-acked-prefix-0", run_id="acked-prefix-0", fencing_token="prefix-fence"
    )
    (ipc / "persistent_bandit_state.json").write_text('{"arms":{}}', encoding="utf-8")
    result = sumg.process_pending_framework_observation_events(
        bus, tmp_path, ipc_dir=ipc, limit=2
    )
    assert result["drain_cursor_rowid"] == 2
    rows = sumg._pkg161_durable_outbox_read(outbox)
    assert rows[0]["offset_id"] == stored["offset_id"] and rows[0]["acked"] is True


def test_compacted_assignment_identity_cannot_be_reused(tmp_path):
    outbox = tmp_path / "durable_outbox" / "pkg161_observation_outbox.sqlite3"
    original_payload = {
        "phase": "intent", "commit_reward": False, "replay_event": None,
        "decision": {"reward_kind": "REWARD_WITHHELD", "reward_value": 0.0},
    }
    first = _append(outbox, "OBS-compact", payload=original_payload)
    assert sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=first["offset_id"], fencing_token=first["fencing_token"], version=1
    )["status"] == "ACKED"
    con = sqlite3.connect(str(outbox))
    try:
        con.execute("DELETE FROM pkg161_observation_outbox WHERE assignment_id='OBS-compact'")
        con.commit()
    finally:
        con.close()
    conflict = _append(outbox, "OBS-compact", payload={"phase": "intent", "different": True})
    assert conflict["status"] == "CONFLICT" and conflict["archived"] is True
    duplicate = _append(outbox, "OBS-compact", payload=original_payload)
    assert duplicate["status"] == "DUPLICATE" and duplicate["archived"] is True
    archived_intent = sumg._pkg161_durable_outbox_intent(outbox, "OBS-compact")
    assert archived_intent["status"] == "INTENT_FOUND"
    assert archived_intent["payload"] == original_payload
    assert sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=first["offset_id"], fencing_token=first["fencing_token"], version=1
    )["status"] == "ALREADY_ACKED"


def test_repeated_ack_preserves_first_snapshot_and_checks_fencing(tmp_path):
    outbox = tmp_path / "outbox.sqlite3"
    first = _append(outbox, "OBS-immutable")
    s1 = tmp_path / "s1.json"
    s2 = tmp_path / "s2.json"
    s1.write_text('{"arms":{"v":1}}', encoding="utf-8")
    s2.write_text('{"arms":{"v":2}}', encoding="utf-8")
    ack = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=first["offset_id"], fencing_token=first["fencing_token"],
        version=1, bandit_state_path=s1,
    )
    assert ack["status"] == "ACKED"
    stale = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=first["offset_id"], fencing_token="stale",
        version=1, bandit_state_path=s2,
    )
    assert stale["status"] == "FENCING_REJECTED"
    repeated = sumg._pkg161_durable_outbox_ack(
        outbox, offset_id=first["offset_id"], fencing_token=first["fencing_token"],
        version=1, bandit_state_path=s2,
    )
    assert repeated["status"] == "ALREADY_ACKED"
    assert repeated["archive"]["status"] == "SNAPSHOT_ALREADY_BOUND"
    assert repeated["archive"]["bandit_snapshot_sha256"] == hashlib.sha256(s1.read_bytes()).hexdigest()
    con = sqlite3.connect(str(outbox))
    try:
        stored = con.execute(
            "SELECT bandit_snapshot_json FROM pkg161_observation_outbox_archive"
        ).fetchone()[0]
    finally:
        con.close()
    assert json.loads(stored)["arms"]["v"] == 1


def test_e3_ledger_uses_authoritative_gate_amount(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    _gate_bus(ipc, job_id="run-e3-economics", status="VERIFIED_E3")
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    _isolate_ingest(monkeypatch)
    sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path,
        _finding(
            "E3_VERIFIED", run_id="run-e3-economics", package_digest="f" * 64,
            checkpoint=341905794, net_extraction_usd=999999.0,
        ),
    )
    record = json.loads(
        (tmp_path / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert record["evidence_tier"] == "E3_VERIFIED"
    assert record["net_extraction_usd"] == 250.0
    assert record["claimed_net_extraction_usd_unverified"] == 999999.0


def test_coalesce_growth_checks_disk_reserve_but_shrink_is_allowed(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox.sqlite3"
    monkeypatch.setenv("SHADOW_OUTBOX_MAX_BYTES", "4096")
    first = _append(outbox, "CTL-disk", payload={"blob": "x" * 100}, event_class="CONTROL")
    assert first["status"] == "APPENDED"
    monkeypatch.setattr(
        shutil, "disk_usage", lambda _path: SimpleNamespace(free=1048576)
    )
    growth = _append(outbox, "CTL-disk", payload={"blob": "x" * 500}, event_class="CONTROL")
    assert growth["status"] == "BACKPRESSURE"
    assert "coalesce growth" in growth["reason"]
    shrink = _append(outbox, "CTL-disk", payload={"small": True}, event_class="CONTROL")
    assert shrink["status"] == "COALESCED"


def test_legacy_record_without_tier_is_repaired_by_new_ingest(tmp_path, monkeypatch):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text(
        json.dumps({"canonical_finding_key": "pkg163-promotion-key", "protocol": "legacy"}) + "\n",
        encoding="utf-8",
    )
    selected = tmp_path / "missing-ipc"
    monkeypatch.setenv("SHADOW_IPC_DIR", str(selected))
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    _isolate_ingest(monkeypatch)
    result = sumg.ingest_verified_finding_and_recompute_priors(
        tmp_path, _finding("E1", run_id="legacy-repair")
    )
    assert result["appended_to_ledger"] is True
    assert result["effective_tier"] == "E1_UNVERIFIED_CLAIM"
    assert result["promoted_from_evidence_tier"] == "MISSING_TIER"
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 2
