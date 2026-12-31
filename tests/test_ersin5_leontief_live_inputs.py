"""ERSIN5-LEONTIEF-LIVE-INPUTS: one-shot live-input wiring contract tests.

Traced chain under test (scripts/leontief_ucb_loop.py, one-shot canary
'SHADOW_CROSS_NODE_EFFECT_ONCE=1'):
  caller -> canonical Jetson Arrow export + generation-bound priors lane +
  dual_graph_state.json + measured input JSON (unified_math_prob_inputs.json)
  -> pkg148 Leontief-UCB1 writer
  (research.quality_atlas.release_learning.plan_next_audit_assignments,
  STRICT SQLite WAL bus leontief_ucb1_generation/assignment/receipt) ->
  fail-closed reader
  (load_verified_leontief_ucb1_next_assignments_from_bus) -> assignments.

Contract properties asserted here:
- missing != measured_zero: a missing live input is reported with its EXACT
  identity and never written as a zero/fabricated value;
- generation/checkpoint/package guards: a divergent canonical export or a
  wrong package digest fails closed without touching the staged base Arrow;
- zero-overwrite dual-graph rehydration from the canonical 174/99 anchors;
- repo-checkout canary paths are rejected BEFORE any provisioning write.

All stores are isolated tmp_path canaries with synthetic fixture rows:
E1 contract checks only -- E2=0, E3=0, no production claim, and NO
assignments>0 production claim can be derived from these fixtures. The real
one-shot acceptance runs natively on the Ersin5 VM2 isolated staging copy
with REAL canonical artifacts (see the task report).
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

import scripts.leontief_ucb_loop as leontief_ucb_loop  # noqa: E402
from research.quality_atlas.release_learning import (  # noqa: E402
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from research.quality_atlas.unified_math_measured_inputs import (  # noqa: E402
    INPUTS_FILENAME,
    compile_unified_math_measured_inputs,
)
from scripts.ops.run_jetson_cuda_leontief_worker import (  # noqa: E402
    read_canonical_leontief_generation,
)
from scripts.ops.sync_jetson_leontief_cross_node import sha256_file  # noqa: E402

CP = 341_905_794
PACKAGE = "0x" + "1" * 64
SNAPSHOT = hashlib.sha256(b"ersin5-leontief-live-inputs").hexdigest()
OTHER_SNAPSHOT = hashlib.sha256(b"ersin5-other-base").hexdigest()


def _prior_row(snapshot: str = SNAPSHOT) -> dict:
    return {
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
        "generation_id": compute_leontief_generation_id(snapshot, CP),
        "imported_at": "2026-12-31T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }


def _canonical(root: Path, *, snapshot: str = SNAPSHOT) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    generation_id = compute_leontief_generation_id(snapshot, CP)
    write_canonical_leontief_sbf_and_arrow(
        [_prior_row(snapshot)],
        arrow_path=root / "leontief_atlas_priors.arrow",
        sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=CP,
        snapshot_sha256=snapshot,
        generation_id=generation_id,
        imported_at="2026-12-31T00:00:00+00:00",
    )
    return read_canonical_leontief_generation(root / "leontief_atlas_priors.arrow")


def _jetson_lane(ipc: Path, canonical_root: Path, canonical: dict) -> None:
    """Stage the receipt-bound canonical Jetson lane exactly like a delivery."""
    jetson = ipc / "jetson"
    jetson.mkdir(parents=True, exist_ok=True)
    for name in ("leontief_atlas_priors.arrow", "leontief_atlas_priors.json"):
        (jetson / name).write_bytes((canonical_root / name).read_bytes())
    (jetson / "jetson_delivery_receipt.json").write_text(
        json.dumps(
            {
                "canonical_generation_bound": True,
                "generation_id": canonical["generation_id"],
                "snapshot_sha256": canonical["snapshot_sha256"],
                "checkpoint_seq": CP,
                "canonical_export_sha256": canonical["canonical_export_sha256"],
                "arrow_sha256": sha256_file(jetson / "leontief_atlas_priors.arrow"),
                "priors_json_sha256": sha256_file(jetson / "leontief_atlas_priors.json"),
            }
        ),
        encoding="utf-8",
    )


def _ledger(path: Path) -> None:
    """Real-shaped verified-findings ledger (2 bound E2/E3 outcomes)."""
    entries = [
        {
            "evidence_tier": "E3",
            "run_id": "run-ersin5-live-1",
            "frameworks": ["Revela", "Skry"],
            "detector": "revela_decompiler",
            "timestamp": 1_800_000_000.0,
        },
        {
            "evidence_tier": "E2",
            "job_id": "job-ersin5-live-2",
            "frameworks": ["MoveScanner"],
            "detector": "move_scanner",
            "timestamp": 1_800_010_000.0,
        },
    ]
    path.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n", encoding="utf-8"
    )


def _one_shot_env(
    monkeypatch,
    *,
    ipc: Path,
    memory: Path,
    canonical_export: Path,
    target_bus: Path,
    package_digest=None,
    auto: str = "1",
) -> None:
    for name in ("SHADOW_IPC_DIR", "SHADOW_MEMORY_DIR", "SHADOW_CROSS_NODE_PACKAGE_DIGEST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SHADOW_CROSS_NODE_EFFECT_ONCE", "1")
    monkeypatch.setenv("SHADOW_CROSS_NODE_IPC_DIR", str(ipc))
    monkeypatch.setenv("SHADOW_CROSS_NODE_MEMORY_DIR", str(memory))
    monkeypatch.setenv("SHADOW_CROSS_NODE_CANONICAL_EXPORT", str(canonical_export))
    monkeypatch.setenv("SHADOW_CROSS_NODE_TARGET_BUS", str(target_bus))
    monkeypatch.setenv("SHADOW_CROSS_NODE_STEPS", "12")
    monkeypatch.setenv("SHADOW_CROSS_NODE_READER_ID", "ersin5-live-inputs-test")
    monkeypatch.setenv("SHADOW_CROSS_NODE_AUTO_LIVE_INPUTS", auto)
    if package_digest is not None:
        monkeypatch.setenv("SHADOW_CROSS_NODE_PACKAGE_DIGEST", package_digest)


def _run_one_shot(capsys):
    code = leontief_ucb_loop.main()
    captured = capsys.readouterr().out
    lines = [line for line in captured.splitlines() if line.strip().startswith("{")]
    assert lines, captured
    return json.loads(lines[-1]), code


def _read_bus_row(bus: Path, sql: str):
    con = sqlite3.connect(f"file:{bus.as_posix()}?mode=ro", uri=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_one_shot_provisions_live_inputs_and_reader_verifies_effect(
    tmp_path, monkeypatch, capsys
):
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    _ledger(memory / "verified_findings_ledger.jsonl")
    target_bus = ipc / "canary_bus.sqlite3"
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=canonical_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
    )

    result, code = _run_one_shot(capsys)

    assert code == 0, result
    assert result["status"] == "READER_EFFECT_OK", result
    assert result["writer"]["status"] == "SUCCESS"
    assert result["effect"]["assignments_read"] > 0
    assert result["effect"]["reader_receipts_read"] > 0
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False
    live = result["live_inputs"]
    assert live["status"] == "COMPLETE"
    assert live["missing_inputs"] == []
    # The dual graph was MISSING and is now canonically rehydrated
    # (zero-overwrite; provenance records the canonical origin, never a
    # measurement).
    assert live["dual_graph"]["status"] == "REHYDRATED"
    dual_doc = json.loads((memory / "dual_graph_state.json").read_text(encoding="utf-8"))
    assert dual_doc["provenance"]["origin"] == "canonical_174_99_anchor_rehydration"
    assert dual_doc["protocol_nodes"] and dual_doc["execution_nodes"]
    # Measured inputs published from the staged REAL sources only (the
    # receipt-bound jetson lane is the only staged priors copy here).
    assert live["measured_inputs"]["status"] == "PUBLISHED"
    assert (ipc / INPUTS_FILENAME).is_file()
    measured = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert (
        measured["provenance"]["sources"]["leontief_atlas_priors"]["source"]
        == "jetson_lane"
    )
    # Canonical export identity is inventoried (generation/checkpoint guards).
    assert live["canonical_export"]["status"] == "PRESENT"
    assert live["canonical_export"]["snapshot_sha256"] == canonical["snapshot_sha256"]
    assert live["canonical_export"]["checkpoint_seq"] == CP
    # Independent SQLite reader on the isolated bus confirms the effect.
    rows = _read_bus_row(
        target_bus,
        "SELECT status, receipts_verified, primal_rel_l1, adjoint_rel_l1"
        " FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1",
    )
    assert rows[0][0] == "SUCCESS"
    assert rows[0][1] == 1
    assert _read_bus_row(target_bus, "SELECT COUNT(*) FROM leontief_ucb1_assignment")[0][0] > 0
    assert _read_bus_row(target_bus, "SELECT COUNT(*) FROM leontief_ucb1_receipt")[0][0] > 0


def test_one_shot_reports_exact_missing_input_identity(tmp_path, monkeypatch, capsys):
    canonical_root = tmp_path / "canonical"
    _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    # NO priors lane and NO ledger: every writer input except the canonical
    # export is genuinely missing.
    target_bus = ipc / "canary_bus.sqlite3"
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=canonical_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
    )

    result, code = _run_one_shot(capsys)

    assert code == 2, result
    assert result["status"] == "GENERATION_MISMATCH_SKIPPED", result
    live = result["live_inputs"]
    # EXACT missing identities -- never measured zeros:
    assert "priors_candidates:none_of(base_memory,base_ipc,jetson)" in live["missing_inputs"]
    assert "unified_math_prob_inputs.json" in live["missing_inputs"]
    assert live["measured_inputs"]["status"] == "MISSING_MEASURED_INPUTS"
    assert "missing_measured_source:leontief_atlas_priors" in live["measured_inputs"]["error"]
    # Nothing fabricated: no measured artifact, no bus, no assignments.
    assert not (ipc / INPUTS_FILENAME).exists()
    assert not target_bus.exists()
    # The canonical dual-graph wiring still materialized its own input.
    assert live["dual_graph"]["status"] == "REHYDRATED"
    assert (memory / "dual_graph_state.json").is_file()


def test_one_shot_generation_and_package_guards_hold(tmp_path, monkeypatch, capsys):
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    other_root = tmp_path / "other"
    _canonical(other_root, snapshot=OTHER_SNAPSHOT)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    _ledger(memory / "verified_findings_ledger.jsonl")
    target_bus = ipc / "canary_bus.sqlite3"
    lane_arrow_before = (ipc / "jetson" / "leontief_atlas_priors.arrow").read_bytes()

    # Canonical export generation B != lane generation A: the generation
    # guard fails closed, no write, staged base Arrow byte-identical
    # afterwards.
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=other_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
    )
    result, code = _run_one_shot(capsys)
    assert code == 2, result
    assert result["status"] == "GENERATION_MISMATCH_SKIPPED", result
    assert result["base_arrow_unchanged"] is True
    assert (ipc / "jetson" / "leontief_atlas_priors.arrow").read_bytes() == lane_arrow_before
    assert not target_bus.exists()
    live = result["live_inputs"]
    # All inputs are PRESENT; the GENERATION binding is the exact blocker,
    # reported with both identities.
    assert live["status"] == "COMPLETE"
    assert live["canonical_export"]["snapshot_sha256"] == OTHER_SNAPSHOT
    divergent = [c for c in live["priors_candidates"] if c["source"] == "jetson"][0]
    assert divergent["snapshot_sha256"] == canonical["snapshot_sha256"]

    # Wrong package digest: the package guard fails closed the same way.
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=canonical_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
        package_digest="0x" + "9" * 64,
    )
    result, code = _run_one_shot(capsys)
    assert code == 2, result
    assert result["status"] == "PACKAGE_MISMATCH_SKIPPED", result
    assert not target_bus.exists()


def test_one_shot_auto_provisioning_disable_and_repo_checkout_rejection(
    tmp_path, monkeypatch, capsys
):
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    _ledger(memory / "verified_findings_ledger.jsonl")
    target_bus = ipc / "canary_bus.sqlite3"

    # Pure manual staging ('0'): no provisioning, so the dual graph is the
    # EXACT remaining missing input (the pre-fix behavior, now explicit).
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=canonical_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
        auto="0",
    )
    result, code = _run_one_shot(capsys)
    assert code == 2, result
    assert result["status"] == "SKIPPED_LIVE_INPUTS_MISSING", result
    assert result["reason"] == "dual_graph_state.json is missing"
    assert "live_inputs" not in result
    assert not (memory / "dual_graph_state.json").exists()

    # A canary dir inside the repo checkout is rejected BEFORE any write.
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=canonical_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
    )
    monkeypatch.setenv("SHADOW_CROSS_NODE_IPC_DIR", str(REPO_ROOT / "scripts"))
    result, code = _run_one_shot(capsys)
    assert code == 2, result
    assert result["status"] == "CANARY_PATH_REJECTED", result
    assert not (REPO_ROOT / "scripts" / "dual_graph_state.json").exists()
    assert not (REPO_ROOT / "scripts" / "unified_math_prob_inputs.json").exists()


def test_measured_inputs_producer_reports_exact_missing_source(tmp_path):
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    (ipc / "jetson").mkdir(parents=True)
    memory.mkdir()
    # No priors copy anywhere: the producer fails closed with the EXACT
    # missing-source identity (all three candidate locations), never with a
    # measured zero.
    with pytest.raises(ValueError) as excinfo:
        compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    message = str(excinfo.value)
    assert "missing_measured_source:leontief_atlas_priors" in message
    assert str(ipc) in message and str(memory) in message
    assert str(ipc / "jetson") in message


def test_measured_inputs_producer_prefers_base_and_accepts_jetson_lane(tmp_path):
    canonical_root = tmp_path / "canonical"
    _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    (ipc / "jetson").mkdir(parents=True)
    memory.mkdir()
    _ledger(memory / "verified_findings_ledger.jsonl")
    for target in (memory, ipc / "jetson"):
        for name in ("leontief_atlas_priors.json", "leontief_atlas_priors.arrow"):
            (target / name).write_bytes((canonical_root / name).read_bytes())
    config = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert config["provenance"]["sources"]["leontief_atlas_priors"]["source"] == "base_memory"
