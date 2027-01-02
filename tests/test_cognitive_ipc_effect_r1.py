"""COGNITIVE-IPC-EFFECT-R1 isolated real Arrow/SQLite writer-reader tests."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research.quality_atlas.release_learning import (  # noqa: E402
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops import cognitive_ipc_control_exporter as exporter  # noqa: E402
from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402

CHECKPOINT = 341_905_794
PACKAGE = "0x" + "1" * 64
TARGET = "navi_prime"
SOURCE_GENERATION = "cognitive-bridge-04d34eda57a4c49e8b9a88fc"
SOURCE_REVISION = "04d34eda57a4c49e8b9a88fc4f35c9c756e88d909eaf1039dd78475dd2b99b45"
RECEIPT_ID = "COGNITIVE-173414bd593968de79c2932e"
RECEIPT_DIGEST = "e8695f0df9503ed66b24f91b141f126b79192be14a247df23186961fd35eef65"
SCOPE = "sync_all_stores"
GENERATION_COUNTS = {
    "calibration_pairs": 16,
    "cognee_feedback": 8,
    "domain_patterns": 111,
    "dual_graph_nodes": 216,
    "graphnosis_assertions": 17,
    "multi_defect_combos": 489,
    "pattern_matches_cpg": 0,
    "propertyspec_templates": 20,
    "sophia_episodes": 2,
    "verified_bounties": 0,
}


@pytest.fixture(autouse=True)
def _isolate_leontief_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOW_LEONTIEF_WRITER_LOCK_ROOT", str(tmp_path / ".locks"))


def _cognitive_state() -> dict:
    """Verbatim VM1 identity/count/effect fields from the W11 production readback."""
    return {
        "counts": dict(GENERATION_COUNTS),
        "generation_counts": dict(GENERATION_COUNTS),
        "revision_mismatches": {key: 0 for key in GENERATION_COUNTS},
        "receipts": [{
            "receipt_id": RECEIPT_ID,
            "receipt_table": "StoreProvenanceNode",
            "source_generation": SOURCE_GENERATION,
            "source_revision": SOURCE_REVISION,
            "scope": SCOPE,
            "facts_written": 879,
            "facts_rejected": 0,
            "digest": RECEIPT_DIGEST,
        }],
        "effect": {
            "status": "DECIDED",
            "decision": "REVIEW_DOMAIN_PATTERN",
            "target_id": "DOM-AFTERMATH-AF-LP-012",
            "source_digest": SOURCE_GENERATION,
            "reason": "First deterministic non-stale domain pattern: Helix HDC DOM-AFTERMATH-AF-LP-012",
            "reader": "LadybugGraphEngine",
            "evidence_grade": "E1",
            "e3": 0,
            "full_loop_accepted": False,
        },
    }


def _native_control(updated_at_ms: int = 1_000) -> dict:
    return {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": TARGET,
        "package_digest": PACKAGE,
        "checkpoint": CHECKPOINT,
        "privilege_functions": ["pool::liquidate", "pool::swap"],
        "include_modules": ["pool"],
        "include_functions": ["pool::liquidate", "pool::swap"],
        "pyth_feed_status": "VERIFIED_149B",
        "pyth_feed_ids": ["real-feed-id"],
        "pyth_freshness_epoch_ms": 149,
        "pyth_feed_telemetry": {
            "status": "VERIFIED_149B",
            "freshness_epoch_ms": 149,
            "vaa_verified": True,
        },
        "mutation_policy_bcs_hex": "0102ff",
        "updated_at_ms": updated_at_ms,
        "arm_id": "Movy_Fuzzer",
        "assignment_id": "pkg162-control-cognitive-r1",
        "ucb1_score": 0.0,
        "cognee_penalty": 0.0,
        "elite_bonus": 0.0,
        "magic_numbers": [],
        "reward_assignment": {
            "current_generation_total_reward": 0.0,
            "current_generation_pulls": 0,
        },
    }


def _write_real_canonical_arrow(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    snapshot = hashlib.sha256(b"cognitive-ipc-r1-isolated-canonical-input").hexdigest()
    generation_id = compute_leontief_generation_id(snapshot, CHECKPOINT)
    row = {
        "target_key": "navi-prime::pool::swap",
        "doc_package_key": "navi-prime",
        "move_package_digest": PACKAGE,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.2,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation_id,
        "imported_at": "2027-01-01T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    arrow = root / "canonical_vm_leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=arrow,
        sbf_path=root / "canonical_vm_leontief_atlas_priors.sbf",
        json_compat_path=root / "canonical_vm_leontief_atlas_priors.json",
        checkpoint_seq=CHECKPOINT,
        snapshot_sha256=snapshot,
        generation_id=generation_id,
        imported_at="2027-01-01T00:00:00+00:00",
    )
    return arrow


def _chain(tmp_path: Path) -> dict:
    ipc = tmp_path / "ipc"
    ipc.mkdir(parents=True)
    control = ipc / f"movy_control_{TARGET}.json"
    control.write_text(json.dumps(_native_control()), encoding="utf-8")
    state = tmp_path / "cognitive_state.json"
    state.write_text(json.dumps(_cognitive_state()), encoding="utf-8")
    arrow = _write_real_canonical_arrow(tmp_path / "canonical")
    return {
        "ipc": ipc,
        "control": control,
        "state": state,
        "arrow": arrow,
        "bus": ipc / bridge.BUS_FILENAME,
        "effect": ipc / f"cognitive_reader_effect_{TARGET}.json",
    }


def _args(chain: dict, *, read_only: bool = False, content_sha256: str = "") -> list[str]:
    args = [
        "--read-only" if read_only else "--once",
        "--ipc-dir", str(chain["ipc"]),
        "--target-name", TARGET,
        "--canonical-export", str(chain["arrow"]),
        "--cognitive-state", str(chain["state"]),
        "--source-generation", SOURCE_GENERATION,
        "--source-revision", SOURCE_REVISION,
        "--scope", SCOPE,
        "--receipt-id", RECEIPT_ID,
    ]
    if content_sha256:
        args.extend(("--expected-content-sha256", content_sha256))
    return args


def _cognitive_bus_row(path: Path) -> tuple:
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        return con.execute(
            """SELECT receipt_id, source_generation, source_revision, receipt_digest,
                      source_content_sha256, control_content_sha256,
                      canonical_export_sha256, package_digest, checkpoint
               FROM ipc_cognitive_control_receipts WHERE target_name=?""",
            (TARGET,),
        ).fetchone()
    finally:
        con.close()


def _bus_row(path: Path) -> tuple:
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        return con.execute(
            """SELECT checkpoint, package_digest, privilege_fns_csv,
                      include_modules_csv, include_functions_csv, updated_at_ms
               FROM ipc_movy_control WHERE target_name=?""",
            (TARGET,),
        ).fetchone()
    finally:
        con.close()


def test_real_arrow_sqlite_writer_reader_effect_and_idempotent_replay(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chain = _chain(tmp_path)
    native_before = _native_control()

    assert exporter.main(_args(chain)) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "READER_EFFECT_OK"
    assert first["control_rows_written"] == 1
    assert first["cognitive_receipt_rows_written"] == 1
    assert first["receipt_id"] == RECEIPT_ID
    assert first["source_generation"] == SOURCE_GENERATION
    assert first["package_digest"] == PACKAGE
    assert first["checkpoint"] == CHECKPOINT
    assert first["source_control_native_fields_changed"] is False
    assert first["synthetic_rewards"] == first["synthetic_priors"] == 0
    assert first["E2"] == first["E3"] == 0
    assert first["full_loop_accepted"] is False

    artifact = json.loads(chain["control"].read_text(encoding="utf-8"))
    for key, value in native_before.items():
        assert artifact[key] == value
    assert artifact["cognitive_receipt_id"] == RECEIPT_ID
    assert artifact["cognitive_source_generation"] == SOURCE_GENERATION
    assert artifact["cognitive_bridge"]["receipt"]["digest"] == RECEIPT_DIGEST
    assert artifact["cognitive_bridge"]["canonical_export"]["canonical_export_sha256"] == (
        hashlib.sha256(chain["arrow"].read_bytes()).hexdigest()
    )
    assert len(artifact["content_sha256"]) == 64
    assert _bus_row(chain["bus"]) == (
        CHECKPOINT, PACKAGE, "pool::liquidate,pool::swap", "pool",
        "pool::liquidate,pool::swap", 1_000,
    )
    cognitive_row = _cognitive_bus_row(chain["bus"])
    assert cognitive_row[:4] == (RECEIPT_ID, SOURCE_GENERATION, SOURCE_REVISION, RECEIPT_DIGEST)
    assert cognitive_row[4] == first["source_content_sha256"]
    assert cognitive_row[5] == first["artifact_content_sha256"]
    assert cognitive_row[6] == hashlib.sha256(chain["arrow"].read_bytes()).hexdigest()
    assert cognitive_row[7:] == (PACKAGE, CHECKPOINT)

    effect = json.loads(chain["effect"].read_text(encoding="utf-8"))
    assert effect["status"] == "READER_EFFECT_OK"
    assert effect["decision"] == "REVIEW_DOMAIN_PATTERN"
    assert effect["target_id"] == "DOM-AFTERMATH-AF-LP-012"
    assert effect["rust_execution"] == "NOT_EXECUTED"
    assert effect["sqlite_receipt_table"] == "ipc_cognitive_control_receipts"
    assert effect["sqlite_receipt_binding"]["receipt_id"] == RECEIPT_ID
    assert effect["rust_reader_interface"].endswith("read_ipc_movy_control")
    assert effect["rust_adapter_document"]["control_channel"] == "ipc_movy_control"
    assert effect["rust_adapter_document"]["cognitive_bridge"]["receipt"]["receipt_id"] == RECEIPT_ID
    assert effect["rust_adapter_document"]["include_functions"] == native_before["include_functions"]
    assert effect["reward_or_prior_mutation"] is False
    assert bridge.verify_rust_control_contract()["ok"] is True

    artifact_bytes_before_replay = chain["control"].read_bytes()
    assert exporter.main(_args(chain)) == 0
    replay = json.loads(capsys.readouterr().out)
    assert replay["control_rows_written"] == 0
    assert replay["cognitive_receipt_rows_written"] == 0
    assert replay["artifact_content_sha256"] == first["artifact_content_sha256"]
    assert chain["control"].read_bytes() == artifact_bytes_before_replay


def test_generation_tamper_and_stale_native_source_fail_closed_without_mutation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chain = _chain(tmp_path)
    assert exporter.main(_args(chain)) == 0
    capsys.readouterr()
    artifact_before = chain["control"].read_bytes()
    bus_before = _bus_row(chain["bus"])
    effect_before = chain["effect"].read_bytes()

    mismatched = _args(chain)
    mismatched[mismatched.index("--source-generation") + 1] = "cognitive-bridge-" + "f" * 24
    assert exporter.main(mismatched) == 2
    rejected = json.loads(capsys.readouterr().out)
    assert rejected["status"] == "COGNITIVE_BINDING_REJECTED"
    assert rejected["exit_code"] == 2
    assert chain["control"].read_bytes() == artifact_before
    assert _bus_row(chain["bus"]) == bus_before

    artifact = json.loads(artifact_before)
    artifact["cognitive_bridge"]["receipt"]["receipt_id"] = "COGNITIVE-" + "0" * 24
    chain["control"].write_text(json.dumps(artifact), encoding="utf-8")
    content_sha = json.loads(artifact_before)["content_sha256"]
    assert exporter.main(_args(chain, read_only=True, content_sha256=content_sha)) == 2
    tampered = json.loads(capsys.readouterr().out)
    assert tampered["status"] == "COGNITIVE_BINDING_REJECTED"
    assert chain["effect"].read_bytes() == effect_before

    chain["control"].write_bytes(artifact_before)
    con = sqlite3.connect(chain["bus"])
    try:
        con.execute(
            "UPDATE ipc_cognitive_control_receipts SET source_generation=? WHERE target_name=?",
            ("cognitive-bridge-" + "d" * 24, TARGET),
        )
        con.commit()
    finally:
        con.close()
    assert exporter.main(_args(chain, read_only=True, content_sha256=content_sha)) == 2
    sqlite_tampered = json.loads(capsys.readouterr().out)
    assert "SQLite COGNITIVE" in sqlite_tampered["error"]
    assert chain["effect"].read_bytes() == effect_before

    stale_chain = _chain(tmp_path / "stale")
    assert exporter.main(_args(stale_chain)) == 0
    capsys.readouterr()
    stale_bus = _bus_row(stale_chain["bus"])
    stale_chain["control"].write_text(json.dumps(_native_control(updated_at_ms=500)), encoding="utf-8")
    stale_bytes = stale_chain["control"].read_bytes()
    assert exporter.main(_args(stale_chain)) == 2
    stale = json.loads(capsys.readouterr().out)
    assert "stale native control generation" in stale["error"]
    assert stale_chain["control"].read_bytes() == stale_bytes
    assert _bus_row(stale_chain["bus"]) == stale_bus


def test_package_mismatch_and_writer_lock_have_exact_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chain = _chain(tmp_path)
    payload = _native_control()
    payload["package_digest"] = "0x" + "2" * 64
    chain["control"].write_text(json.dumps(payload), encoding="utf-8")
    original = chain["control"].read_bytes()
    assert exporter.main(_args(chain)) == 2
    mismatch = json.loads(capsys.readouterr().out)
    assert "Arrow/package_digest mismatch" in mismatch["error"]
    assert chain["control"].read_bytes() == original
    assert not chain["bus"].exists()

    checkpoint_chain = _chain(tmp_path / "checkpoint")
    checkpoint_payload = _native_control()
    checkpoint_payload["checkpoint"] = CHECKPOINT - 1
    checkpoint_chain["control"].write_text(json.dumps(checkpoint_payload), encoding="utf-8")
    assert exporter.main(_args(checkpoint_chain)) == 2
    checkpoint_mismatch = json.loads(capsys.readouterr().out)
    assert "Arrow/checkpoint mismatch" in checkpoint_mismatch["error"]
    assert not checkpoint_chain["bus"].exists()

    locked_chain = _chain(tmp_path / "locked")
    locked_before = locked_chain["control"].read_bytes()
    with bridge._writer_lock(locked_chain["ipc"] / bridge.LOCK_FILENAME):
        assert exporter.main(_args(locked_chain)) == 75
        locked = json.loads(capsys.readouterr().out)
        assert locked["status"] == "WRITER_LOCK_BUSY"
        assert locked["exit_code"] == 75
    assert locked_chain["control"].read_bytes() == locked_before
    assert not locked_chain["bus"].exists()


def _changed_generation_args(chain: dict) -> list[str]:
    state = _cognitive_state()
    revision = "a" * 64
    generation = "cognitive-bridge-" + "a" * 24
    receipt = "COGNITIVE-" + "b" * 24
    state["receipts"][0].update({
        "receipt_id": receipt,
        "source_generation": generation,
        "source_revision": revision,
        "digest": "c" * 64,
    })
    state["effect"]["source_digest"] = generation
    chain["state"].write_text(json.dumps(state), encoding="utf-8")
    args = _args(chain)
    for flag, value in (
        ("--source-generation", generation),
        ("--source-revision", revision),
        ("--receipt-id", receipt),
    ):
        args[args.index(flag) + 1] = value
    return args


@pytest.mark.parametrize("fault", ["native_readback", "receipt_write", "final_effect"])
def test_post_publish_failure_restores_json_native_and_receipt_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    chain = _chain(tmp_path)
    assert exporter.main(_args(chain)) == 0
    capsys.readouterr()
    original_document = chain["control"].read_bytes()
    original_native = _bus_row(chain["bus"])
    original_receipt = _cognitive_bus_row(chain["bus"])
    original_effect = chain["effect"].read_bytes()
    changed_args = _changed_generation_args(chain)

    if fault == "native_readback":
        real_reader = bridge.read_rust_compatible_control
        calls = {"count": 0}

        def fail_post_publish(*args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 2:
                raise exporter.CognitiveBindingError("fault injection: native readback")
            return real_reader(*args, **kwargs)

        monkeypatch.setattr(bridge, "read_rust_compatible_control", fail_post_publish)
    elif fault == "receipt_write":
        def fail_receipt(*args, **kwargs):
            raise exporter.CognitiveBindingError("fault injection: receipt write")

        monkeypatch.setattr(exporter, "_write_cognitive_receipt_binding", fail_receipt)
    else:
        def fail_effect(*args, **kwargs):
            raise OSError("fault injection: final effect")

        monkeypatch.setattr(exporter, "read_cognitive_ipc_effect", fail_effect)

    expected_exit = 1 if fault == "final_effect" else 2
    assert exporter.main(changed_args) == expected_exit
    failure = json.loads(capsys.readouterr().out)
    assert failure["exit_code"] == expected_exit
    assert chain["control"].read_bytes() == original_document
    assert _bus_row(chain["bus"]) == original_native
    assert _cognitive_bus_row(chain["bus"]) == original_receipt
    assert chain["effect"].read_bytes() == original_effect
    restored = json.loads(chain["control"].read_text(encoding="utf-8"))
    assert restored["cognitive_source_generation"] == SOURCE_GENERATION


def test_native_scheduler_same_timestamp_retry_preserves_cognitive_overlay(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chain = _chain(tmp_path)
    assert exporter.main(_args(chain)) == 0
    capsys.readouterr()
    original_document = chain["control"].read_bytes()
    original_native = _bus_row(chain["bus"])
    original_receipt = _cognitive_bus_row(chain["bus"])

    from src.sui_audit_workflow import scheduler

    # Only the already-tested native document builder is replaced; the real
    # per-target lock, JSON comparison, bridge writer and SQLite readback run.
    monkeypatch.setattr(
        scheduler,
        "build_persistent_reward_control_assignment",
        lambda *args, **kwargs: json.loads(json.dumps(_native_control())),
    )
    result = scheduler.publish_persistent_reward_control_assignment(
        tmp_path / "native-state.json",
        chain["ipc"],
        {},
        canonical_export=chain["arrow"],
        jetson_arrow=chain["arrow"],
        delivery_receipt=chain["arrow"],
    )
    assert result["status"] == "DUPLICATE_READBACK"
    assert result["document_changed"] is False
    assert result["bridge"]["control_rows_written"] == 0
    assert result["assignment"]["cognitive_receipt_id"] == RECEIPT_ID
    assert chain["control"].read_bytes() == original_document
    assert _bus_row(chain["bus"]) == original_native
    assert _cognitive_bus_row(chain["bus"]) == original_receipt


def test_native_target_lock_domain_is_shared_and_fails_closed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chain = _chain(tmp_path)
    from src.sui_audit_workflow import scheduler

    native_path = chain["ipc"] / ("." + TARGET + ".publish.lock")
    held = scheduler._acquire_file_lock(native_path, timeout_s=1.0)
    real_acquire = scheduler._acquire_file_lock

    def immediate_acquire(path, *, timeout_s=10.0):
        return real_acquire(path, timeout_s=0.0)

    monkeypatch.setattr(scheduler, "_acquire_file_lock", immediate_acquire)
    original = chain["control"].read_bytes()
    try:
        assert exporter.main(_args(chain)) == 2
        rejected = json.loads(capsys.readouterr().out)
        assert rejected["status"] == "COGNITIVE_BINDING_REJECTED"
        assert chain["control"].read_bytes() == original
        assert not chain["bus"].exists()
    finally:
        scheduler._release_file_lock(held, native_path)


def test_leontief_process_entrypoint_exit_zero_and_contract_exit_two(tmp_path: Path) -> None:
    chain = _chain(tmp_path)
    env = dict(os.environ)
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1",
        "SHADOW_COGNITIVE_IPC_EFFECT_ONCE": "1",
        "SHADOW_COGNITIVE_IPC_DIR": str(chain["ipc"]),
        "SHADOW_COGNITIVE_TARGET": TARGET,
        "SHADOW_COGNITIVE_CANONICAL_EXPORT": str(chain["arrow"]),
        "SHADOW_COGNITIVE_STATE_JSON": str(chain["state"]),
        "SHADOW_COGNITIVE_SOURCE_GENERATION": SOURCE_GENERATION,
        "SHADOW_COGNITIVE_SOURCE_REVISION": SOURCE_REVISION,
        "SHADOW_COGNITIVE_SCOPE": SCOPE,
        "SHADOW_COGNITIVE_RECEIPT_ID": RECEIPT_ID,
    })
    command = [sys.executable, str(REPO_ROOT / "scripts" / "leontief_ucb_loop.py")]
    success = subprocess.run(command, cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=90, check=False)
    assert success.returncode == 0, success.stderr[-3000:]
    receipt = json.loads(success.stdout.strip().splitlines()[-1])
    assert receipt["status"] == "READER_EFFECT_OK"
    assert receipt["reader_effect"]["leontief_entrypoint"].endswith("SHADOW_COGNITIVE_IPC_EFFECT_ONCE")

    env["SHADOW_COGNITIVE_SOURCE_GENERATION"] = "cognitive-bridge-" + "e" * 24
    mismatch = subprocess.run(command, cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=90, check=False)
    assert mismatch.returncode == 2, mismatch.stderr[-3000:]
    rejected = json.loads(mismatch.stdout.strip().splitlines()[-1])
    assert rejected["status"] == "COGNITIVE_BINDING_REJECTED"
    assert rejected["E2"] == rejected["E3"] == 0
    assert rejected["full_loop_accepted"] is False


def test_final_effect_rollback_runs_while_both_writer_locks_are_held(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chain = _chain(tmp_path)
    assert exporter.main(_args(chain)) == 0
    capsys.readouterr()
    original_document = chain["control"].read_bytes()
    original_native = _bus_row(chain["bus"])
    original_receipt = _cognitive_bus_row(chain["bus"])
    original_effect = chain["effect"].read_bytes()
    changed_args = _changed_generation_args(chain)
    native_lock = chain["ipc"] / ("." + TARGET + ".publish.lock")
    bridge_lock = chain["ipc"] / bridge.LOCK_FILENAME
    events = []

    def assert_locks_held(label):
        assert native_lock.is_file(), label
        with pytest.raises(bridge.WriterLockBusy):
            with bridge._writer_lock(bridge_lock):
                pass
        events.append(label)

    def fail_effect(**kwargs):
        assert_locks_held("effect_failure")
        raise OSError("fault injection: final effect with held locks")

    real_restore_publication = exporter._restore_publication
    real_restore_effect = exporter._restore_effect_file

    def checked_publication_restore(snapshot):
        assert_locks_held("publication_restore")
        return real_restore_publication(snapshot)

    def checked_effect_restore(path, original_bytes):
        assert_locks_held("effect_restore")
        return real_restore_effect(path, original_bytes)

    monkeypatch.setattr(exporter, "read_cognitive_ipc_effect", fail_effect)
    monkeypatch.setattr(exporter, "_restore_publication", checked_publication_restore)
    monkeypatch.setattr(exporter, "_restore_effect_file", checked_effect_restore)
    assert exporter.main(changed_args) == 1
    capsys.readouterr()
    assert events == ["effect_failure", "publication_restore", "effect_restore"]
    assert chain["control"].read_bytes() == original_document
    assert _bus_row(chain["bus"]) == original_native
    assert _cognitive_bus_row(chain["bus"]) == original_receipt
    assert chain["effect"].read_bytes() == original_effect
    assert not native_lock.exists()
    with bridge._writer_lock(bridge_lock):
        pass


def test_lock_abort_before_mutation_preserves_foreign_effect(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chain = _chain(tmp_path)
    foreign_effect = b'{"owner":"foreign-writer","status":"READER_EFFECT_OK"}\n'
    chain["effect"].write_bytes(foreign_effect)
    original_control = chain["control"].read_bytes()
    from src.sui_audit_workflow import scheduler

    native_path = chain["ipc"] / ("." + TARGET + ".publish.lock")
    held = scheduler._acquire_file_lock(native_path, timeout_s=1.0)
    real_acquire = scheduler._acquire_file_lock

    def immediate_acquire(path, *, timeout_s=10.0):
        return real_acquire(path, timeout_s=0.0)

    monkeypatch.setattr(scheduler, "_acquire_file_lock", immediate_acquire)
    try:
        assert exporter.main(_args(chain)) == 2
        capsys.readouterr()
        assert chain["effect"].read_bytes() == foreign_effect
        assert chain["control"].read_bytes() == original_control
        assert not chain["bus"].exists()
    finally:
        scheduler._release_file_lock(held, native_path)


def test_two_writer_interleaving_stale_base_preserves_writer_a_effect(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chain = _chain(tmp_path)
    real_locks = exporter._target_writer_locks
    interleaving = {"run_a": False, "a_done": False, "effect": None, "document": None}

    @contextlib.contextmanager
    def a_succeeds_before_b_lock(ipc_dir, target_name, lock_path):
        # B has already read its native base before entering this wrapper.
        # A then completes a real locked publication before B can re-check it.
        if not interleaving["run_a"] and not interleaving["a_done"]:
            interleaving["run_a"] = True
            assert exporter.main(_args(chain)) == 0
            interleaving["a_done"] = True
            interleaving["effect"] = chain["effect"].read_bytes()
            interleaving["document"] = chain["control"].read_bytes()
        with real_locks(ipc_dir, target_name, lock_path):
            yield

    monkeypatch.setattr(exporter, "_target_writer_locks", a_succeeds_before_b_lock)
    assert exporter.main(_args(chain)) == 2
    output = capsys.readouterr().out.strip().splitlines()
    assert len(output) == 2
    rejected = json.loads(output[-1])
    assert rejected["status"] == "COGNITIVE_BINDING_REJECTED"
    assert "base control changed" in rejected["error"]
    assert interleaving["a_done"] is True
    assert chain["effect"].read_bytes() == interleaving["effect"]
    assert chain["control"].read_bytes() == interleaving["document"]
    assert json.loads(chain["effect"].read_text(encoding="utf-8"))["source_generation"] == SOURCE_GENERATION
