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
- ERSIN5-LEONTIEF-REVIEW-HARDENING (a): a priors JSON root of []/null is a
  structured inventory error (never an AttributeError) and the live-input
  report plus the canary keep running;
- ERSIN5-LEONTIEF-REVIEW-HARDENING (b): the ipc/jetson fallback is accepted
  ONLY with its delivery receipt bound in the same directory
  (canonical_generation_bound + generation identity + SHA-256 of priors
  JSON / lane Arrow / canonical VM export, each checked exactly against the
  staged files; reference: select_generation_bound_priors);
- ERSIN5-LEONTIEF-TOCTOU (CodeRabbit): the receipt binding captures the
  priors bytes ONCE and the producer parses + provenance-hashes EXACTLY
  those verified bytes (no second unverified read of the lane file): a
  generation swap landing between verification and parse either keeps the
  OLD verified bytes consistently bound or fails closed -- new file values
  are never mixed with the old bound receipt, and the lane Arrow /
  canonical export hashes stay bound to the same verified pass;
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
# ADO build 45 evidence: when 'scripts.leontief_ucb_loop' resolves to a
# stale deployed copy (an older generation whose main() delegates straight
# to the daemon argparse and has no live-input provisioning), every
# one-shot contract below fails misleadingly: SystemExit from argparse
# parsing the entire pytest argv plus AttributeError on
# _inventory_priors_document.  The contract under test is THIS checkout's
# module, so the checkout root is forced to the FRONT of sys.path (dropping
# any later duplicate entry), cached foreign 'scripts.*' imports are
# dropped, and the resolved module file is pinned: a shadowed import now
# fails loudly right here instead of producing those misleading failures.
for _stale_path_entry in [p for p in sys.path if p and Path(p).resolve() == REPO_ROOT]:
    sys.path.remove(_stale_path_entry)
sys.path.insert(0, str(REPO_ROOT))
for _module_name, _module in list(sys.modules.items()):
    if _module_name == "scripts" or _module_name.startswith("scripts."):
        _module_file = getattr(_module, "__file__", None)
        if (
            _module_file is None
            or not Path(_module_file).resolve().is_relative_to(REPO_ROOT)
        ):
            del sys.modules[_module_name]

import scripts.leontief_ucb_loop as leontief_ucb_loop  # noqa: E402

assert Path(leontief_ucb_loop.__file__).resolve() == (
    REPO_ROOT / "scripts" / "leontief_ucb_loop.py"
), (
    "scripts.leontief_ucb_loop must resolve to this checkout's copy; got "
    f"{leontief_ucb_loop.__file__!r} (stale/deployed module shadowing)"
)
from research.quality_atlas.release_learning import (  # noqa: E402
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
import research.quality_atlas.unified_math_measured_inputs as unified_math_inputs  # noqa: E402
from research.quality_atlas.unified_math_measured_inputs import (  # noqa: E402
    INPUTS_FILENAME,
    JETSON_CANONICAL_EXPORT_FILENAME,
    JETSON_DELIVERY_RECEIPT_FILENAME,
    JETSON_LANE_ARROW_FILENAME,
    bind_jetson_lane_delivery_receipt,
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
    """Stage the receipt-bound canonical Jetson lane exactly like a delivery.

    The lane carries the SAME artifact set as a real pkg157 delivery in ONE
    directory: priors JSON + lane Arrow + canonical VM export + the delivery
    receipt (real pkg157-v2 receipt envelope fields; every hash is computed
    from the actually staged files -- no synthetic values).
    """
    jetson = ipc / "jetson"
    jetson.mkdir(parents=True, exist_ok=True)
    for name in ("leontief_atlas_priors.arrow", "leontief_atlas_priors.json"):
        (jetson / name).write_bytes((canonical_root / name).read_bytes())
    # The immutable canonical VM generation anchor travels in the same lane
    # directory (CANONICAL_ARTIFACT_FILE); the receipt binds its SHA-256.
    (jetson / JETSON_CANONICAL_EXPORT_FILENAME).write_bytes(
        (canonical_root / "leontief_atlas_priors.arrow").read_bytes()
    )
    (jetson / JETSON_DELIVERY_RECEIPT_FILENAME).write_text(
        json.dumps(
            {
                "schema_version": "pkg157-jetson-delivery-receipt-v2",
                "canonical_generation_bound": True,
                "generation_id": canonical["generation_id"],
                "snapshot_sha256": canonical["snapshot_sha256"],
                "checkpoint": CP,
                "checkpoint_seq": CP,
                "source_host": "or@192.168.178.36",
                "arrow_rows": 1,
                "valid_guard_rows": 1,
                "delivered_at_utc": "2026-12-31T00:00:00+00:00",
                "canonical_export_sha256": canonical["canonical_export_sha256"],
                "arrow_sha256": sha256_file(jetson / "leontief_atlas_priors.arrow"),
                "priors_json_sha256": sha256_file(jetson / "leontief_atlas_priors.json"),
            }
        ),
        encoding="utf-8",
    )


def _patch_lane_receipt(jetson: Path, **changes) -> None:
    """Fault injection: rewrite fields of the staged lane receipt."""
    receipt_path = jetson / JETSON_DELIVERY_RECEIPT_FILENAME
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt.update(changes)
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")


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
    # The lane candidate inventory carries its read-only receipt binding.
    jetson_candidate = [c for c in live["priors_candidates"] if c["source"] == "jetson"][0]
    assert jetson_candidate["delivery_receipt"]["bound"] is True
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
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _ledger(memory / "verified_findings_ledger.jsonl")
    _jetson_lane(ipc, canonical_root, canonical)
    for name in ("leontief_atlas_priors.json", "leontief_atlas_priors.arrow"):
        (memory / name).write_bytes((canonical_root / name).read_bytes())
    # Base copies win over the receipt-bound jetson lane (unchanged order).
    config = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert config["provenance"]["sources"]["leontief_atlas_priors"]["source"] == "base_memory"
    # Without the base copies the RECEIPT-BOUND jetson lane is the accepted
    # last fallback (previously it was accepted without any receipt).
    for name in ("leontief_atlas_priors.json", "leontief_atlas_priors.arrow"):
        (memory / name).unlink()
    config = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert config["provenance"]["sources"]["leontief_atlas_priors"]["source"] == "jetson_lane"
    assert (
        config["provenance"]["sources"]["leontief_atlas_priors"]["delivery_receipt"]["bound"]
        is True
    )


def test_inventory_priors_document_non_object_root_is_structured(tmp_path):
    """CodeRabbit (a): JSON roots []/null are structured, never AttributeError."""
    jetson = tmp_path / "ipc" / "jetson"
    jetson.mkdir(parents=True)
    document = jetson / "leontief_atlas_priors.json"
    for root_payload, root_type in (("[]", "list"), ("null", "NoneType")):
        document.write_text(root_payload, encoding="utf-8")
        entry = leontief_ucb_loop._inventory_priors_document(document, "jetson")
        assert entry["present"] is True
        assert entry["readable"] is True
        assert entry["valid_root"] is False
        assert entry["inventory_error"] == "priors_document_root_not_object"
        assert entry["root_type"] == root_type
        assert entry["snapshot_sha256"] is None
        assert entry["priors_rows"] is None
        # No receipt staged: the lane binding reports the exact reason too.
        assert entry["delivery_receipt"]["bound"] is False
        assert entry["delivery_receipt"]["error"].startswith("missing_receipt")


def test_one_shot_non_object_priors_root_preserves_report_and_canary(
    tmp_path, monkeypatch, capsys
):
    """CodeRabbit (a): the AttributeError must not kill report + canary."""
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    _ledger(memory / "verified_findings_ledger.jsonl")
    # Fault injection: the staged lane priors JSON root becomes [].
    (ipc / "jetson" / "leontief_atlas_priors.json").write_text("[]", encoding="utf-8")
    target_bus = ipc / "canary_bus.sqlite3"
    _one_shot_env(
        monkeypatch,
        ipc=ipc,
        memory=memory,
        canonical_export=canonical_root / "leontief_atlas_priors.arrow",
        target_bus=target_bus,
    )

    result, code = _run_one_shot(capsys)

    # The canary still runs and fails closed in the WRITER's generation
    # guard; the live-input report survives with the structured inventory
    # error -- never an AttributeError crash.
    assert code == 2, result
    assert "AttributeError" not in json.dumps(result)
    assert result["status"] == "GENERATION_MISMATCH_SKIPPED", result
    live = result["live_inputs"]
    assert live["status"] == "PARTIAL_MISSING_INPUTS"
    assert "priors_candidates:none_of(base_memory,base_ipc,jetson)" in live["missing_inputs"]
    assert "unified_math_prob_inputs.json" in live["missing_inputs"]
    assert live["measured_inputs"]["status"] == "MISSING_MEASURED_INPUTS"
    assert "missing_measured_source:leontief_atlas_priors" in live["measured_inputs"]["error"]
    jetson_entry = [c for c in live["priors_candidates"] if c["source"] == "jetson"][0]
    assert jetson_entry["valid_root"] is False
    assert jetson_entry["inventory_error"] == "priors_document_root_not_object"
    assert jetson_entry["root_type"] == "list"
    assert jetson_entry["delivery_receipt"]["bound"] is False
    assert jetson_entry["delivery_receipt"]["error"] == "priors_document_root_not_object"
    # Nothing fabricated: no measured artifact, no bus.
    assert not (ipc / INPUTS_FILENAME).exists()
    assert not target_bus.exists()


@pytest.mark.parametrize(
    "mutate_lane,expected_error",
    [
        (
            lambda j: (j / JETSON_DELIVERY_RECEIPT_FILENAME).unlink(),
            "missing_receipt:jetson_delivery_receipt.json",
        ),
        (
            lambda j: (j / JETSON_DELIVERY_RECEIPT_FILENAME).write_text(
                "[]", encoding="utf-8"
            ),
            "receipt_root_not_object",
        ),
        (
            lambda j: _patch_lane_receipt(j, canonical_generation_bound=False),
            "receipt_not_canonical_generation_bound",
        ),
        (
            lambda j: _patch_lane_receipt(j, generation_id="gen-1-" + "0" * 13),
            "receipt_generation_id_mismatch",
        ),
        (
            lambda j: _patch_lane_receipt(j, snapshot_sha256="0" * 64),
            "receipt_snapshot_sha256_mismatch",
        ),
        (
            lambda j: _patch_lane_receipt(j, checkpoint_seq=CP + 1),
            "receipt_checkpoint_seq_mismatch",
        ),
        (
            lambda j: _patch_lane_receipt(j, priors_json_sha256="0" * 64),
            "receipt_priors_json_sha256_mismatch",
        ),
        (
            lambda j: _patch_lane_receipt(j, arrow_sha256="0" * 64),
            "receipt_arrow_sha256_mismatch",
        ),
        (
            lambda j: _patch_lane_receipt(j, canonical_export_sha256="0" * 64),
            "receipt_canonical_export_sha256_mismatch",
        ),
        (
            lambda j: (j / JETSON_LANE_ARROW_FILENAME).unlink(),
            "missing_lane_arrow:leontief_atlas_priors.arrow",
        ),
        (
            lambda j: (j / JETSON_CANONICAL_EXPORT_FILENAME).unlink(),
            "missing_canonical_export:canonical_vm_leontief_atlas_priors.arrow",
        ),
        (
            lambda j: (j / "leontief_atlas_priors.json").write_text(
                "null", encoding="utf-8"
            ),
            "priors_document_root_not_object",
        ),
    ],
)
def test_jetson_lane_without_bound_receipt_is_skipped(
    tmp_path, mutate_lane, expected_error
):
    """CodeRabbit (b): every receipt fault skips the jetson fallback exactly."""
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    jetson = ipc / "jetson"
    mutate_lane(jetson)

    binding = bind_jetson_lane_delivery_receipt(jetson / "leontief_atlas_priors.json")
    assert binding["bound"] is False
    assert binding["error"] == expected_error

    # Fail-closed producer contract: the unbound lane is SKIPPED, so with no
    # other source the EXACT missing_measured_source identity is raised
    # (unchanged error, never a measured zero, never fabricated priors).
    with pytest.raises(ValueError) as excinfo:
        compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    message = str(excinfo.value)
    assert "missing_measured_source:leontief_atlas_priors" in message
    assert str(ipc) in message and str(memory) in message
    assert str(ipc / "jetson") in message
    assert not (ipc / INPUTS_FILENAME).exists()


def test_jetson_lane_with_bound_receipt_is_bound_and_constants_mirror_delivery(tmp_path):
    """CodeRabbit (b) positive: a fully bound lane is the accepted fallback."""
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    _ledger(memory / "verified_findings_ledger.jsonl")
    jetson = ipc / "jetson"

    binding = bind_jetson_lane_delivery_receipt(jetson / "leontief_atlas_priors.json")
    assert binding["bound"] is True
    assert binding["receipt_schema_version"] == "pkg157-jetson-delivery-receipt-v2"
    assert binding["generation_id"] == canonical["generation_id"]
    assert binding["snapshot_sha256"] == canonical["snapshot_sha256"]
    assert binding["checkpoint_seq"] == CP
    assert binding["priors_json_sha256"] == sha256_file(
        jetson / "leontief_atlas_priors.json"
    )
    assert binding["arrow_sha256"] == sha256_file(jetson / JETSON_LANE_ARROW_FILENAME)
    assert binding["canonical_export_sha256"] == sha256_file(
        jetson / JETSON_CANONICAL_EXPORT_FILENAME
    )

    config = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    priors_source = config["provenance"]["sources"]["leontief_atlas_priors"]
    assert priors_source["source"] == "jetson_lane"
    assert priors_source["delivery_receipt"]["bound"] is True
    assert priors_source["delivery_receipt"]["schema_version"] == (
        "pkg157-jetson-delivery-receipt-v2"
    )

    # Drift guard: the producer's lane file-name contract must mirror the
    # canonical Jetson delivery contract exactly.
    from scripts.ops.sync_jetson_leontief_cross_node import (
        ARTIFACT_FILES,
        CANONICAL_ARTIFACT_FILE,
    )

    assert JETSON_DELIVERY_RECEIPT_FILENAME == "jetson_delivery_receipt.json"
    assert JETSON_LANE_ARROW_FILENAME in ARTIFACT_FILES
    assert JETSON_CANONICAL_EXPORT_FILENAME == CANONICAL_ARTIFACT_FILE


def test_jetson_lane_generation_swap_after_verification_never_mixes(
    tmp_path, monkeypatch
):
    """CodeRabbit TOCTOU: a generation swap between verification and parse
    must never mix new lane values with the old bound receipt.

    Fault injection: the REAL receipt binding of generation A runs first;
    the complete lane artifact set is then swapped to a REAL next-generation
    delivery (generation B, different snapshot/generation id and different
    measured row values) BEFORE the producer parses the priors.  The
    producer must use EXACTLY the old verified bytes consistently (or fail
    closed) -- it must never combine generation B file values with the
    generation A receipt under bound=true.
    """
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _ledger(memory / "verified_findings_ledger.jsonl")
    _jetson_lane(ipc, canonical_root, canonical)
    jetson = ipc / "jetson"
    priors_path = jetson / "leontief_atlas_priors.json"

    # Pre-swap sanity: the public report form of the binding is compact and
    # JSON-serializable (the live-input report embeds it verbatim) and
    # carries no captured payload.
    public_binding = bind_jetson_lane_delivery_receipt(priors_path)
    assert public_binding["bound"] is True
    assert json.dumps(public_binding)
    assert "priors_document" not in public_binding

    # A REAL next-generation delivery (generation B): different snapshot,
    # different generation id and different measured row values, so any
    # mixed artifact is detectable in the values, not just the hashes.
    other_root = tmp_path / "other"
    row_b = _prior_row(OTHER_SNAPSHOT)
    row_b.update(
        {"module_fn": "pool::swap_gen_b", "primal_effort": 9.0, "adjoint_leverage": 9.0}
    )
    write_canonical_leontief_sbf_and_arrow(
        [row_b],
        arrow_path=other_root / "leontief_atlas_priors.arrow",
        sbf_path=other_root / "leontief_atlas_priors.sbf",
        json_compat_path=other_root / "leontief_atlas_priors.json",
        checkpoint_seq=CP,
        snapshot_sha256=OTHER_SNAPSHOT,
        generation_id=compute_leontief_generation_id(OTHER_SNAPSHOT, CP),
        imported_at="2026-12-31T00:00:00+00:00",
    )

    verified_a_bytes = priors_path.read_bytes()
    generation_a = compute_leontief_generation_id(SNAPSHOT, CP)
    arrow_a_sha256 = sha256_file(jetson / JETSON_LANE_ARROW_FILENAME)
    export_a_sha256 = sha256_file(jetson / JETSON_CANONICAL_EXPORT_FILENAME)

    original_verified_bind = (
        unified_math_inputs._bind_jetson_lane_delivery_receipt_verified
    )

    def swap_generation_after_verification(path):
        binding, verified_document = original_verified_bind(path)
        if binding.get("bound"):
            # The swap lands AFTER the receipt verification of generation A
            # and BEFORE the producer parses the priors: the complete lane
            # artifact set is replaced by the generation B delivery (the
            # receipt rewrite has not landed yet -- the exact TOCTOU window
            # the CodeRabbit review flagged).
            (jetson / "leontief_atlas_priors.json").write_bytes(
                (other_root / "leontief_atlas_priors.json").read_bytes()
            )
            (jetson / JETSON_LANE_ARROW_FILENAME).write_bytes(
                (other_root / "leontief_atlas_priors.arrow").read_bytes()
            )
            (jetson / JETSON_CANONICAL_EXPORT_FILENAME).write_bytes(
                (other_root / "leontief_atlas_priors.arrow").read_bytes()
            )
        return binding, verified_document

    monkeypatch.setattr(
        unified_math_inputs,
        "_bind_jetson_lane_delivery_receipt_verified",
        swap_generation_after_verification,
    )

    config = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)

    # The swap really happened: the on-disk lane is generation B now, so a
    # mixed artifact (new values + old receipt) would be observable.
    assert priors_path.read_bytes() == (
        other_root / "leontief_atlas_priors.json"
    ).read_bytes()

    priors_source = config["provenance"]["sources"]["leontief_atlas_priors"]
    receipt_block = priors_source["delivery_receipt"]
    # bound=true goes with the OLD verified generation A ONLY: every
    # recorded identity and hash belongs to the verified byte capture,
    # never to the swapped on-disk generation B.
    assert priors_source["source"] == "jetson_lane"
    assert receipt_block["bound"] is True
    assert priors_source["sha256"] == hashlib.sha256(verified_a_bytes).hexdigest()
    assert priors_source["snapshot_sha256"] == SNAPSHOT
    assert priors_source["generation_id"] == generation_a
    assert priors_source["checkpoint_seq"] == CP
    assert receipt_block["priors_json_sha256"] == hashlib.sha256(
        verified_a_bytes
    ).hexdigest()
    assert receipt_block["arrow_sha256"] == arrow_a_sha256
    assert receipt_block["canonical_export_sha256"] == export_a_sha256
    # ...and NONE of the recorded hashes matches the swapped on-disk files
    # (the Arrow / canonical export checks stay bound to the verified pass).
    assert priors_source["sha256"] != sha256_file(priors_path)
    assert receipt_block["arrow_sha256"] != sha256_file(
        jetson / JETSON_LANE_ARROW_FILENAME
    )
    assert receipt_block["canonical_export_sha256"] != sha256_file(
        jetson / JETSON_CANONICAL_EXPORT_FILENAME
    )
    # The measured model VALUES come from the same verified generation A
    # bytes; generation B's row never enters the measured model.
    measured = config["provenance"]["measured"]
    assert measured["measured_prior_rows"] == 1
    assert measured["top_measured_targets"][0]["module_fn"] == "pool::swap"
    assert measured["top_measured_targets"][0]["stage_effort_x"] == 1.0
    assert measured["top_measured_targets"][0]["adjoint_y"] == 2.0
    # Any LATER independent re-verification of the swapped lane fails
    # closed (generation B is never re-bound against the generation A
    # receipt).
    rebound = original_verified_bind(priors_path)[0]
    assert rebound["bound"] is False
    assert rebound["error"] == "receipt_generation_id_mismatch"


# ---------------------------------------------------------------------------
# ERSIN5-CONTROL-MATH-R2: Control/Math review round 2 -- honest unavailable
# (never crash, never PASS) for unreadable lane Arrow artifacts, and the
# explicit isclose tolerances of the measured correlation.
# ---------------------------------------------------------------------------
def test_control_math_r2_unreadable_lane_arrow_is_honest_unavailable(
    tmp_path, monkeypatch
):
    """R2 (6): an OSError while hashing/reading the lane Arrow artifacts is
    an honest structured UNAVAILABLE binding -- the candidate is skipped and
    the producer fails closed with its exact missing-source identity --
    never an unhandled crash and never a bound=True PASS."""
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    _ledger(memory / "verified_findings_ledger.jsonl")
    jetson = ipc / "jetson"
    priors_path = jetson / "leontief_atlas_priors.json"

    original_sha = unified_math_inputs._sha256_file

    def unreadable_arrow(path, *args, **kwargs):
        if Path(path) == jetson / JETSON_LANE_ARROW_FILENAME:
            raise PermissionError(13, "Permission denied (test-injected)")
        return original_sha(path, *args, **kwargs)

    monkeypatch.setattr(unified_math_inputs, "_sha256_file", unreadable_arrow)
    binding = bind_jetson_lane_delivery_receipt(priors_path)
    assert binding["bound"] is False
    assert binding["error"].startswith("unreadable_lane_arrow:PermissionError")

    # honest fail-closed producer contract: no crash, no PASS, nothing
    # written -- the EXACT missing-source identity is raised
    with pytest.raises(ValueError) as excinfo:
        compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    message = str(excinfo.value)
    assert "missing_measured_source:leontief_atlas_priors" in message
    assert str(ipc) in message and str(memory) in message
    assert not (ipc / INPUTS_FILENAME).exists()

    def unreadable_export(path, *args, **kwargs):
        if Path(path) == jetson / JETSON_CANONICAL_EXPORT_FILENAME:
            raise PermissionError(13, "Permission denied (test-injected)")
        return original_sha(path, *args, **kwargs)

    monkeypatch.setattr(unified_math_inputs, "_sha256_file", unreadable_export)
    export_binding = bind_jetson_lane_delivery_receipt(priors_path)
    assert export_binding["bound"] is False
    assert export_binding["error"].startswith(
        "unreadable_canonical_export:PermissionError"
    )
    # NEGATIVE control: without the fault injection the same lane binds
    monkeypatch.setattr(unified_math_inputs, "_sha256_file", original_sha)
    healthy = bind_jetson_lane_delivery_receipt(priors_path)
    assert healthy["bound"] is True


def test_control_math_r2_constant_indicator_correlation_stays_co_monotone(tmp_path):
    """R2 (1): the constant-indicator correlation keeps using math.isclose
    with the explicit module tolerances: two always co-present measured
    witness families stay perfectly co-monotone (rho == 1.0)."""
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    _jetson_lane(ipc, canonical_root, canonical)
    entries = [
        {
            "evidence_tier": "E3",
            "run_id": "run-r2-corr-" + str(index),
            "frameworks": ["Revela", "Skry"],
            "detector": "revela_decompiler",
            "timestamp": 1_800_000_000.0 + index * 1_000.0,
        }
        for index in range(3)
    ]
    (memory / "verified_findings_ledger.jsonl").write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n", encoding="utf-8"
    )
    config = compile_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert config["eckhardt_lee"]["rho"] == 1.0
    assert config["provenance"]["measured"]["measured_rho"] == 1.0
