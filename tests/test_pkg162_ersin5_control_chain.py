"""PKG162-ERSIN5 persistent-reward -> ipc_movy_control -> Movy hook contract.

All stores and artifacts are isolated under tmp_path. Rewards below are explicit
synthetic TEST FIXTURES passed through the real commit API; production code never
invents them. No project DB/graph, VM, network, service or process is touched.
E2=0, E3=0, full_loop_accepted=false.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from research.quality_atlas.release_learning import (
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from src.sui_audit_workflow.scheduler import (
    ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG,
    ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV,
    GATE_B_CONTROL_BINDING,
    GATE_B_RECEIPT_SCHEMA_VERSION,
    PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
    ContextualLinUcbBandit,
    EconomicConservationObservation,
    EconomicControlKind,
    EventResetUcbBandit,
    UniversalEconomicConservationOracle,
    build_persistent_reward_control_assignment,
    gate_b_receipt_provenance_sha256,
    load_persistent_bandit_state,
    load_linucb_state,
    publish_persistent_reward_control_assignment,
)

ARM = "Movy_Concolic"
PACKAGE = "1" * 64
OTHER_PACKAGE = "2" * 64
# PKG163-R2 (#28): the reward arm's generation digest must be the LIVE target
# package digest, so the fixture arm generation IS the audited package.
ARM_GENERATION = "0x" + PACKAGE
CHECKPOINT = 341_905_794
SNAPSHOT = hashlib.sha256(b"pkg162-ersin5-control-chain-fixture").hexdigest()


def _anchor(tmp_path: Path) -> dict[str, Path]:
    generation = compute_leontief_generation_id(SNAPSHOT, CHECKPOINT)
    row = {
        "target_key": "navi-prime::pool::swap",
        "doc_package_key": "navi-prime",
        "move_package_digest": "0x" + PACKAGE,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.1,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation,
        "imported_at": "2026-12-29T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    canonical_dir = tmp_path / "canonical"
    canonical_arrow = canonical_dir / "leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=canonical_arrow,
        sbf_path=canonical_dir / "leontief_atlas_priors.sbf",
        json_compat_path=canonical_dir / "leontief_atlas_priors.json",
        checkpoint_seq=CHECKPOINT,
        snapshot_sha256=SNAPSHOT,
        generation_id=generation,
        imported_at="2026-12-29T00:00:00+00:00",
    )
    canonical_sha = hashlib.sha256(canonical_arrow.read_bytes()).hexdigest()
    with pa_ipc.open_file(str(canonical_arrow)) as stream:
        table = stream.read_all()
    metadata = dict(table.schema.metadata or {})
    metadata[b"canonical_generation_bound"] = b"true"
    metadata[b"canonical_export_sha256"] = canonical_sha.encode("ascii")
    jetson_dir = tmp_path / "jetson"
    jetson_dir.mkdir()
    jetson_arrow = jetson_dir / "leontief_atlas_priors.arrow"
    with pa_ipc.new_file(str(jetson_arrow), table.schema.with_metadata(metadata)) as writer:
        writer.write_table(table.replace_schema_metadata(metadata))
    receipt = {
        "schema_version": "pkg157-jetson-delivery-receipt-v2",
        "canonical_generation_bound": True,
        "canonical_export_sha256": canonical_sha,
        "snapshot_sha256": SNAPSHOT,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation,
        "arrow_sha256": hashlib.sha256(jetson_arrow.read_bytes()).hexdigest(),
    }
    receipt_path = jetson_dir / "jetson_delivery_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return {
        "canonical_export": canonical_arrow,
        "jetson_arrow": jetson_arrow,
        "delivery_receipt": receipt_path,
    }


def _state(tmp_path: Path, rewards=(0.25,), package_digest: str = ARM_GENERATION) -> Path:
    path = tmp_path / "persistent_bandit_state.json"
    bandit = EventResetUcbBandit(state_path=path)
    bandit.register_arm(ARM, package_digest=package_digest)
    for index, reward in enumerate(rewards):
        bandit.commit_execution_reward(
            ARM,
            reward,
            f"OBS-fixture-{index}",
            outcome_verified=True,
            package_digest=package_digest,
        )
    bandit.save_state(path)
    return path


def _target(updated_at_ms: int = 1_000) -> dict[str, object]:
    return {
        "arm_id": ARM,
        "target_name": "navi_prime",
        "checkpoint": CHECKPOINT,
        "package_digest": "0x" + PACKAGE,
        "privilege_functions": ["pool::swap"],
        "include_modules": ["pool"],
        "include_functions": ["pool::swap"],
        "updated_at_ms": updated_at_ms,
    }


def _publish(state: Path, ipc: Path, target, anchor):
    return publish_persistent_reward_control_assignment(
        state,
        ipc,
        target,
        canonical_export=anchor["canonical_export"],
        jetson_arrow=anchor["jetson_arrow"],
        delivery_receipt=anchor["delivery_receipt"],
    )


def _build(state: Path, target, anchor):
    return build_persistent_reward_control_assignment(
        state,
        target,
        canonical_export=anchor["canonical_export"],
        jetson_arrow=anchor["jetson_arrow"],
        delivery_receipt=anchor["delivery_receipt"],
    )


def _row(ipc: Path):
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    try:
        return con.execute(
            "SELECT checkpoint, package_digest, privilege_fns_csv, "
            "include_modules_csv, include_functions_csv, updated_at_ms "
            "FROM ipc_movy_control WHERE target_name='navi_prime'"
        ).fetchone()
    finally:
        con.close()


def test_persistent_reward_bridge_readback_restart_dedup_and_score_effect(tmp_path: Path) -> None:
    anchor = _anchor(tmp_path)
    state = _state(tmp_path)
    ipc = tmp_path / "ipc"
    target = _target()
    target["magic_numbers"] = ["42424242", "0xdeadbeefcafe"]
    seed_source = tmp_path / "solver_witness_fixture.json"
    seed_source.write_text('{"fixture":"explicit-test-seed"}\n', encoding="utf-8")
    target["seed_source_path"] = str(seed_source)
    target["seed_source_sha256"] = hashlib.sha256(seed_source.read_bytes()).hexdigest()
    state_before = state.read_bytes()

    first = _publish(state, ipc, target, anchor)
    assert first["status"] == "PUBLISHED"
    assert first["bridge"]["control_rows_written"] == 1
    assert first["bridge"]["writer"] == {"ipc_movy_control": "python_bridge"}
    assert first["readback"]["row_verified"] is True
    assert first["persistent_reward_source"]["current_generation_pulls"] == 1
    assert first["persistent_reward_source"]["current_generation_total_reward"] == 0.25
    assert first["assignment"]["reward_assignment"]["uses_e1_prior"] is False
    assert first["assignment"]["reward_assignment"]["uses_retained_prior_generations"] is False
    assert first["assignment"]["strict_checkpoint"] is True
    assert first["assignment"]["magic_numbers"] == target["magic_numbers"]
    assert first["movy_effect_contract"]["expected_derived_score"] == 250
    assert first["movy_effect_contract"]["magic_numbers_passed_through"] == 2
    assert first["movy_effect_contract"]["process_respawn_required"] is False
    assert first["movy_effect_contract"]["native_in_memory_effect_measured_by_this_function"] is False
    assert state.read_bytes() == state_before
    assert _row(ipc) == (CHECKPOINT, PACKAGE, "pool::swap", "pool", "pool::swap", 1_000)

    control_path = ipc / "movy_control_navi_prime.json"
    first_bytes = control_path.read_bytes()
    duplicate = _publish(state, ipc, target, anchor)
    assert duplicate["status"] == "DUPLICATE_READBACK"
    assert duplicate["assignment_id"] == first["assignment_id"]
    assert duplicate["document_changed"] is False
    assert duplicate["bridge"]["control_rows_written"] == 0
    assert control_path.read_bytes() == first_bytes
    assert state.read_bytes() == state_before

    restarted = EventResetUcbBandit(state_path=state)
    stats = restarted.arms[ARM]
    assert stats.raw_pulls == 1
    assert stats.total_reward == 0.25
    assert stats.verified_pulls == 1

    # A second real fixture commit changes the current-generation policy score.
    # Byte-identical replay remains deduplicated by the pre-existing ledger.
    bandit = EventResetUcbBandit(state_path=state)
    bandit.commit_execution_reward(
        ARM, 0.75, "OBS-fixture-1", outcome_verified=True, package_digest=ARM_GENERATION
    )
    replay = bandit.commit_execution_reward(
        ARM, 0.75, "OBS-fixture-1", outcome_verified=True, package_digest=ARM_GENERATION
    )
    assert replay["status"] == "duplicate_no_double_count"
    bandit.save_state(state)
    second = _publish(state, ipc, _target(2_000), anchor)
    assert second["status"] == "PUBLISHED"
    assert second["assignment_id"] != first["assignment_id"]
    assert second["assignment"]["ucb1_score"] > first["assignment"]["ucb1_score"]
    assert second["persistent_reward_source"]["current_generation_pulls"] == 2
    assert second["persistent_reward_source"]["current_generation_total_reward"] == 1.0
    assert _row(ipc)[-1] == 2_000
    persisted = load_persistent_bandit_state(state)
    assert persisted["arms"][ARM]["raw_pulls"] == 2
    assert persisted["arms"][ARM]["total_reward"] == 1.0


def test_missing_live_inputs_and_ungrounded_rewards_fail_before_writes(tmp_path: Path) -> None:
    anchor = _anchor(tmp_path)
    state = _state(tmp_path)
    invalid_values = [
        ("arm_id", ""),
        ("target_name", "../escape"),
        ("checkpoint", 0),
        ("package_digest", "not-a-digest"),
        ("privilege_functions", []),
        ("include_functions", ["pool::not_in_anchor"]),
        ("updated_at_ms", True),
    ]
    for field, value in invalid_values:
        ipc = tmp_path / ("ipc-" + field)
        target = _target()
        target[field] = value
        with pytest.raises(ValueError):
            _publish(state, ipc, target, anchor)
        assert not ipc.exists(), field

    ungrounded_state = tmp_path / "ungrounded.json"
    bandit = EventResetUcbBandit(state_path=ungrounded_state)
    bandit.register_arm(ARM, package_digest=ARM_GENERATION)
    bandit.commit_execution_reward(
        ARM, 0.0, "OBS-timeout", outcome_verified=False, package_digest=ARM_GENERATION
    )
    bandit.save_state(ungrounded_state)
    with pytest.raises(ValueError, match="no positive verified reward"):
        _build(ungrounded_state, _target(), anchor)
    with pytest.raises(ValueError, match="positive reward requires"):
        bandit.commit_execution_reward(
            ARM, 0.5, "OBS-mock", outcome_verified=False, package_digest=ARM_GENERATION
        )


def test_stale_equal_timestamp_and_generation_fencing_preserve_readback(tmp_path: Path) -> None:
    anchor = _anchor(tmp_path)
    state = _state(tmp_path)
    ipc = tmp_path / "ipc"
    _publish(state, ipc, _target(2_000), anchor)
    control_path = ipc / "movy_control_navi_prime.json"
    original_doc = control_path.read_bytes()
    original_row = _row(ipc)

    bandit = EventResetUcbBandit(state_path=state)
    bandit.commit_execution_reward(
        ARM, 0.75, "OBS-new-reward", outcome_verified=True, package_digest=ARM_GENERATION
    )
    bandit.save_state(state)
    with pytest.raises(ValueError, match="stale control assignment"):
        _publish(state, ipc, _target(1_999), anchor)
    assert control_path.read_bytes() == original_doc
    assert _row(ipc) == original_row
    with pytest.raises(ValueError, match="same timestamp"):
        _publish(state, ipc, _target(2_000), anchor)
    assert control_path.read_bytes() == original_doc
    assert _row(ipc) == original_row

    wrong_checkpoint = _target(3_000)
    wrong_checkpoint["checkpoint"] = CHECKPOINT + 1
    with pytest.raises(ValueError, match="checkpoint does not match"):
        _publish(state, ipc, wrong_checkpoint, anchor)
    wrong_package = _target(3_000)
    wrong_package["package_digest"] = OTHER_PACKAGE
    with pytest.raises(ValueError, match="absent from the delivered Jetson generation"):
        _publish(state, ipc, wrong_package, anchor)
    assert control_path.read_bytes() == original_doc
    assert _row(ipc) == original_row

    # Soft-reset retention remains persisted, but cannot steer the next digest.
    bandit = EventResetUcbBandit(state_path=state)
    bandit.register_arm(ARM, package_digest="arm-generation-b")
    bandit.save_state(state)
    assert bandit.arms[ARM].raw_pulls == 2
    assert bandit.arms[ARM].pulls > 0
    with pytest.raises(ValueError, match="current generation"):
        _publish(state, ipc, _target(3_000), anchor)
    assert control_path.read_bytes() == original_doc
    assert _row(ipc) == original_row

    # A newer DB generation is a second, independent fence. This direct UPDATE
    # is fixture setup in the isolated tmp DB, never a production writer path.
    db_fence_state = tmp_path / "persistent_bandit_state_db_fence.json"
    bandit = EventResetUcbBandit(state_path=db_fence_state)
    bandit.register_arm(ARM, package_digest=ARM_GENERATION)
    bandit.commit_execution_reward(
        ARM, 0.2, "OBS-current-for-db-fence", outcome_verified=True,
        package_digest=ARM_GENERATION,
    )
    bandit.save_state(db_fence_state)
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    try:
        con.execute(
            "UPDATE ipc_movy_control SET updated_at_ms=4000 WHERE target_name='navi_prime'"
        )
        con.commit()
    finally:
        con.close()
    newer_database_row = _row(ipc)
    with pytest.raises(ValueError, match="newer database generation"):
        _publish(db_fence_state, ipc, _target(3_000), anchor)
    assert control_path.read_bytes() == original_doc
    assert _row(ipc) == newer_database_row


def test_receipt_seed_and_current_generation_provenance_fail_closed(tmp_path: Path) -> None:
    anchor = _anchor(tmp_path)
    state = _state(tmp_path, rewards=(0.9,), package_digest="arm-generation-old")
    target = _target()
    target["magic_numbers"] = ["0xdeadbeef"]
    with pytest.raises(ValueError, match="seed_source_sha256"):
        _publish(state, tmp_path / "missing-seed-provenance", target, anchor)

    receipt_path = anchor["delivery_receipt"]
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt["generation_id"] = "gen-mismatch"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(ValueError, match="receipt generation_id"):
        _build(state, _target(), anchor)

    # After a generation change only the new verified commit contributes.
    clean_anchor = _anchor(tmp_path / "clean")
    bandit = EventResetUcbBandit(state_path=state)
    bandit.register_arm(ARM, package_digest=ARM_GENERATION)
    bandit.commit_execution_reward(
        ARM, 0.1, "OBS-current-gen", outcome_verified=True, package_digest=ARM_GENERATION
    )
    bandit.save_state(state)
    doc = _build(state, _target(), clean_anchor)
    assert doc["reward_assignment"]["current_generation_pulls"] == 1
    assert doc["reward_assignment"]["current_generation_total_reward"] == 0.1
    assert doc["reward_assignment"]["persistent_raw_pulls"] == 2
    assert doc["reward_assignment"]["persistent_total_reward"] == pytest.approx(0.82)
    assert doc["ucb1_score"] == pytest.approx(0.1)


def test_assignment_fields_match_the_existing_native_movy_hook(tmp_path: Path) -> None:
    anchor = _anchor(tmp_path)
    state = _state(tmp_path)
    doc = _build(state, _target(), anchor)
    repo = Path(__file__).resolve().parents[1]
    fuzz = (repo / "external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs").read_text(
        encoding="utf-8"
    )
    executor = (repo / "external_frameworks/movy/crates/movy-fuzz/src/executor.rs").read_text(
        encoding="utf-8"
    )
    assert "cycle == 1 || cycle % 50 == 0" in fuzz
    assert "apply_cognition_control_json" in fuzz
    for field in ("strict_checkpoint", "privilege_functions", "ucb1_score", "magic_numbers"):
        assert f'"{field}"' in executor
        assert field in doc
    # This is a source/interface assertion only; the native applier test is run
    # separately and no full-loop or live in-memory claim is made here.
    assert doc["checkpoint"] == CHECKPOINT
    assert doc["strict_checkpoint"] is True


def _ctx16() -> list[float]:
    return [1.0] + [0.0] * 15


def test_pkg163_26_first_durable_commit_creates_parent_before_lock(tmp_path: Path) -> None:
    state = tmp_path / "missing" / "nested" / "linucb.json"
    bandit = ContextualLinUcbBandit(state_path=state)
    result = bandit.commit_observation(
        "arm-a", _ctx16(), 0.5, ledger_id="first-commit",
        outcome_verified=True, package_digest="digest-a",
    )
    assert result["durable"] is True
    assert result["fencing_token"] == 1
    assert state.is_file()
    assert load_linucb_state(state)["ledger"]["first-commit"]["reward"] == 0.5


def test_pkg163_28_failed_durable_write_rolls_back_digest_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = tmp_path / "rollback.json"
    bandit = ContextualLinUcbBandit(state_path=state)
    bandit.register_arm("arm-a")
    prior_v = [row[:] for row in bandit.arms["arm-a"].V]

    def fail_save(*args, **kwargs):
        raise OSError("injected durable-write failure")

    monkeypatch.setattr(bandit, "save_state", fail_save)
    with pytest.raises(OSError, match="injected durable-write failure"):
        bandit.commit_observation(
            "arm-a", _ctx16(), 0.5, ledger_id="rollback-commit",
            outcome_verified=True, package_digest="new-digest",
        )
    stats = bandit.arms["arm-a"]
    assert stats.package_digest == ""
    assert stats.V == prior_v
    assert stats.z_updates == 0
    assert stats.reward_total == 0.0
    assert bandit.commit_sequence == 0
    assert "rollback-commit" not in bandit.ledger
    assert not Path(str(state) + ".lock").exists()


def test_pkg163_38_two_writers_preserve_all_commits_and_unique_tokens(tmp_path: Path) -> None:
    state = tmp_path / "shared-linucb.json"
    # Both writers are constructed BEFORE either commit, reproducing the old
    # stale-load race deterministically at the API boundary.
    first = ContextualLinUcbBandit(state_path=state)
    second = ContextualLinUcbBandit(state_path=state)
    first.register_arm("arm-a", package_digest="digest-a")
    second.register_arm("arm-b", package_digest="digest-b")
    barrier = threading.Barrier(2)

    def commit(bandit, arm, ledger_id, digest):
        barrier.wait()
        return bandit.commit_observation(
            arm, _ctx16(), 0.5, ledger_id=ledger_id,
            outcome_verified=True, package_digest=digest,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(commit, first, "arm-a", "ledger-a", "digest-a"),
            pool.submit(commit, second, "arm-b", "ledger-b", "digest-b"),
        ]
        results = [future.result(timeout=20) for future in futures]
    assert sorted(result["fencing_token"] for result in results) == [1, 2]
    payload = load_linucb_state(state)
    assert set(payload["ledger"]) == {"ledger-a", "ledger-b"}
    assert payload["commit_sequence"] == 2
    assert sorted(
        record["fencing_token"] for record in payload["ledger"].values()
    ) == [1, 2]
    assert payload["arms"]["arm-a"]["z_updates"] == 1
    assert payload["arms"]["arm-b"]["z_updates"] == 1

    corrupt = json.loads(json.dumps(payload))
    corrupt["ledger"]["ledger-b"]["fencing_token"] = (
        corrupt["ledger"]["ledger-a"]["fencing_token"]
    )
    corrupt_path = tmp_path / "corrupt-duplicate-token.json"
    corrupt_path.write_text(json.dumps(corrupt), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate fencing_token"):
        load_linucb_state(corrupt_path)


def _gate_b_receipt(package_id: str) -> dict[str, object]:
    receipt: dict[str, object] = {
        "schema_version": GATE_B_RECEIPT_SCHEMA_VERSION,
        "gate": "B",
        "passed": True,
        "issued_at": "2026-12-29T00:00:00+00:00",
        "package_id": package_id,
        "generation": "digest_v9f2",
        "revision": "56d5a0b3",
        "witness": "w" * 32,
        "control": GATE_B_CONTROL_BINDING,
        "issuer": "shadow-gate-b-issuer",
    }
    receipt["provenance_sha256"] = gate_b_receipt_provenance_sha256(receipt)
    return receipt


def _economic_observation(package_id: str) -> EconomicConservationObservation:
    return EconomicConservationObservation(
        observation_id="OBS-SCOPE",
        caller_id="caller-scope",
        reservoir_balances_before={"reservoir": 100.0},
        reservoir_balances_after={"reservoir": 90.0},
        price_vector=[1.0],
        flow_matrix=[[-10.0]],
        extracted_usd=10.0,
        package_id=package_id,
        checkpoint_seq=CHECKPOINT,
        ptb_input_digest="a" * 64,
        patch_control_digest="b" * 64,
        generation="digest_v9f2",
        revision="56d5a0b3",
    )


def test_pkg163_35_gate_b_receipt_must_match_observation_package_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    receipt_path = tmp_path / "gate-b.json"
    monkeypatch.setenv(ECONOMIC_ORACLE_ACTIVATION_ENV_FLAG, "1")
    monkeypatch.setenv(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, str(receipt_path))
    oracle = UniversalEconomicConservationOracle()
    receipt_path.write_text(json.dumps(_gate_b_receipt("pkg-a")), encoding="utf-8")
    verdict = oracle.verify(
        _economic_observation("pkg-a"),
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    assert verdict["conserved"] is True

    # The second receipt is fully valid and correctly provenance-signed, but
    # authorizes another package. It must not activate this observation.
    receipt_path.write_text(json.dumps(_gate_b_receipt("pkg-b")), encoding="utf-8")
    with pytest.raises(ValueError, match="observation scope mismatch"):
        oracle.verify(
            _economic_observation("pkg-a"),
            endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
            control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
        )
