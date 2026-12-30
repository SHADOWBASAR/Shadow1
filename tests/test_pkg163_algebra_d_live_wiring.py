"""PKG163 Track 4 Algebra D coupled-live and bandit caller contracts.

No fork, daemon, database, network or mainnet endpoint is touched. Rust source
contract checks are complemented by real calls to the existing durable Python
bandit APIs that the Coordinator must wire as the separate single writer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.sui_audit_workflow.scheduler import (
    ContextualLinUcbBandit,
    EventResetUcbBandit,
    LINUCB_CONTEXT_DIM,
    LINUCB_STATE_SCHEMA_VERSION,
)


ROOT = Path(__file__).resolve().parents[1]
PARALLAX = ROOT / "rust_controller/src/parallax_fork.rs"
ORCHESTRATOR = ROOT / "scripts/movy_dual_solver_sync_orchestrator.py"


def _rust_live_section() -> str:
    text = PARALLAX.read_text(encoding="utf-8")
    marker = "PKG-163 ALGEBRA-D: source/bytecode/checkpoint-bound coupled live activation"
    assert marker in text
    return text.split(marker, 1)[1]


def test_coupled_live_rust_path_binds_real_artifacts_and_exact_fork_pair():
    section = _rust_live_section()
    for symbol in (
        "prepare_economic_live_binding",
        "economic_live_binding_sha256",
        "load_economic_live_gate_b_receipt",
        "economic_oracle_coupled_live_activation",
        "verify_coupled_economic_conservation_live",
        "source_sha256",
        "bytecode_sha256",
        "unpatched_checkpoint_sha256",
        "patched_checkpoint_sha256",
        "unpatched_replay_sha256",
        "patched_replay_sha256",
        "ptb_input_digest",
        "patch_control_digest",
    ):
        assert symbol in section
    assert 'ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION: &str = "gate_b_economic_live_v3"' in section
    assert "bytecode_bytes[..4] != [0xa1, 0x1c, 0xeb, 0x0b]" in section
    assert 'report.temporal_window != "live_grpc_window"' in section
    assert 'report.status.contains("has_concrete_candidate_ptb=true")' in section
    assert "PARALLAX_VM2_GRPC_ENDPOINT" in section
    assert "PARALLAX_SERVICE_INFO_FALLBACK_9006" in section
    assert "GATE_B_CONTROL_BINDING" in section


def test_coupled_live_outcome_emits_no_synthetic_reward_and_legacy_receipt_is_insufficient():
    section = _rust_live_section()
    outcome = section.split("pub struct CoupledEconomicConservationOutcome", 1)[1].split("}", 1)[0]
    assert "reward" not in outcome
    assert "observed_delta" not in outcome
    activation = section.split("pub fn economic_oracle_coupled_live_activation", 1)[1]
    activation = activation.split("pub fn verify_coupled_economic_conservation_live", 1)[0]
    assert "ECONOMIC_ORACLE_ACTIVATION_ENV" in activation
    assert "load_economic_live_gate_b_receipt(&receipt_path, binding)" in activation
    # The v2 loader is intentionally not accepted by the coupled-live gate.
    assert "load_gate_b_receipt(&receipt_path)" not in activation
    verifier = section.split("pub fn verify_coupled_economic_conservation_live", 1)[1]
    verifier = verifier.split("#[cfg(test)]", 1)[0]
    assert verifier.index("economic_oracle_coupled_live_activation(binding)?") < verifier.index(
        "compare_economic_control(&unpatched, &patched)?"
    )


def test_contextual_linucb_coordinator_sequence_is_durable_and_honest(tmp_path):
    state_path = tmp_path / "pkg163_linucb_state.json"
    bandit = ContextualLinUcbBandit(state_path=state_path)
    digest = "ab" * 32
    bandit.register_arm("parallax_replay", package_digest=digest)
    bandit.register_arm("triple_smt", package_digest=digest)
    # A normalized 16-D observation context; no prior reward is fabricated.
    context = [0.0] * LINUCB_CONTEXT_DIM
    context[0] = 1.0
    context[7] = 0.5
    assert bandit.select_arm(context) == "parallax_replay"
    committed = bandit.commit_observation(
        "parallax_replay",
        context,
        0.25,
        ledger_id="real-run-0001:parallax_replay",
        outcome_verified=True,
        package_digest=digest,
        require_durable=True,
    )
    assert committed["status"] == "committed"
    assert committed["durable"] is True
    assert committed["fencing_token"] == 1
    duplicate = bandit.commit_observation(
        "parallax_replay",
        context,
        0.25,
        ledger_id="real-run-0001:parallax_replay",
        outcome_verified=True,
        package_digest=digest,
        require_durable=True,
    )
    assert duplicate["status"] == "duplicate_no_double_count"
    restarted = ContextualLinUcbBandit(state_path=state_path)
    assert restarted.arms["parallax_replay"].z_updates == 1
    assert restarted.arms["parallax_replay"].reward_total == pytest.approx(0.25)
    with pytest.raises(ValueError, match="positive reward requires"):
        restarted.commit_observation(
            "parallax_replay",
            context,
            0.5,
            ledger_id="ungrounded-run-0002",
            outcome_verified=False,
            package_digest=digest,
            require_durable=True,
        )
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == LINUCB_STATE_SCHEMA_VERSION
    assert "thompson_alpha" not in json.dumps(payload)


def test_thompson_coordinator_sequence_uses_verified_execution_commits(tmp_path):
    state_path = tmp_path / "pkg163_thompson_state.json"
    bandit = EventResetUcbBandit(state_path=state_path)
    digest = "cd" * 32
    bandit.register_arm("navi_prime", package_digest=digest)
    committed = bandit.commit_execution_reward(
        "navi_prime",
        0.5,
        "worker-exit-0001:navi_prime",
        outcome_verified=True,
        package_digest=digest,
    )
    assert committed["status"] == "committed"
    assert bandit.arms["navi_prime"].verified_pulls == 1
    assert bandit.arms["navi_prime"].thompson_alpha == pytest.approx(0.5)
    assert bandit.arms["navi_prime"].thompson_beta == pytest.approx(0.5)
    duplicate = bandit.commit_execution_reward(
        "navi_prime",
        0.5,
        "worker-exit-0001:navi_prime",
        outcome_verified=True,
        package_digest=digest,
    )
    assert duplicate["status"] == "duplicate_no_double_count"
    assert bandit.arms["navi_prime"].verified_pulls == 1
    ungrounded = bandit.commit_execution_reward(
        "navi_prime",
        0.0,
        "worker-exit-0002:navi_prime",
        outcome_verified=False,
        package_digest=digest,
    )
    assert ungrounded["status"] == "ungrounded_no_reward"
    assert bandit.arms["navi_prime"].verified_pulls == 1
    bandit.save_state()
    restarted = EventResetUcbBandit(state_path=state_path)
    assert restarted.arms["navi_prime"].verified_pulls == 1
    assert restarted.arms["navi_prime"].thompson_alpha == pytest.approx(0.5)


def test_orchestrator_already_has_persistent_thompson_selection_not_synthetic_priors():
    text = ORCHESTRATOR.read_text(encoding="utf-8")
    assert "resolve_thompson_worker_mode" in text
    assert "select_persistent_worker_arms" in text
    assert "EventResetUcbBandit(state_path=persistent_state_path)" in text
    assert "SHADOW_THOMPSON_BANDIT_STATE" in text
    # The Coordinator only needs to add the outcome commit at the real worker
    # exit boundary; the selection caller already exists and must be reused.
    assert "commit_execution_reward" not in text
    assert not re.search(r"thompson_alphas*=s*1s*+", text)
