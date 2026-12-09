"""PKG-40 / PKG-30 Python 5-Prüfer-Selbsttest (§24.2), Receipt-Härtung & RFC-8785 Golden Vectors."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.sui_audit_workflow.anti_fp_gate import AntiFpGate
from src.sui_audit_workflow.cartography_and_4maps import (
    AccumulationSequenceMetrics,
    verify_parallax_replay_receipt,
)
from src.sui_audit_workflow.defensive_math_and_antifp_guard import (
    AntiFalsePositiveAndDuplicateGate,
    FindingInputCandidate,
    GuardRejectionReason,
    MathematicalModelsEngine,
    NonVacuityStatus,
    compute_artifact_digest_sha256,
    compute_canonical_finding_key_sha256,
)

GOLDEN_VECTORS_PATH = REPO_ROOT / "data" / "knowledge" / "canonical_finding_key_golden_vectors.json"
RUST_MAIN_PATH = REPO_ROOT / "rust_controller" / "src" / "main.rs"

U256_SEVEN_POINT_BOUNDARY_VECTOR = [
    0,
    1,
    (1 << 64) - 1,
    1 << 64,
    1 << 192,
    (1 << 256) - 1,
    1 << 256,
]


def scan_rust_source_for_silent_defects(source_text: str) -> list[str]:
    """Prüfer 1 predicate scanner: catch silent Result drops, tautologies, and blind grounded flags."""
    defects: list[str] = []
    if re.search(r"\blet\s+_\s*=\s*storage_router\.record_smt_witness\b", source_text):
        defects.append("discarded_result:let _ = storage_router.record_smt_witness")
    if re.search(
        r"([A-Za-z_][A-Za-z0-9_.]*)\s*\|\|\s*!\s*\1\b|!\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\|\|\s*\2\b",
        source_text,
    ):
        defects.append("boolean_tautology:x || !x")
    if re.search(r"\bbytecode_grounded\s*:\s*true\b", source_text):
        defects.append("hardcoded_bytecode_grounded_true")
    return defects


def u256_to_le_limbs(value: int) -> tuple[int, int, int, int]:
    """Convert non-negative integer < 2**256 into 4 little-endian u64 limbs (matches ruint::Uint<256, 4>)."""
    if value < 0 or value >= (1 << 256):
        raise OverflowError(f"value out of U256 range: {value}")
    mask = (1 << 64) - 1
    return (
        value & mask,
        (value >> 64) & mask,
        (value >> 128) & mask,
        (value >> 192) & mask,
    )


def verify_parallax_receipt_batch(
    receipts: list[dict[str, Any] | None],
) -> tuple[bool, list[tuple[int, bool, str]]]:
    """Prüfer 4 lossless batch verifier: preserves all entries in order and fails closed on any invalid item."""
    per_item: list[tuple[int, bool, str]] = []
    for idx, receipt in enumerate(receipts):
        ok, reason = verify_parallax_replay_receipt(receipt)
        per_item.append((idx, ok, reason))
    all_ok = bool(per_item) and all(ok for _, ok, _ in per_item)
    return all_ok, per_item


def test_checker1_inventory_and_rust_silent_defect_scanner() -> None:
    """Prüfer 1: Inventar-, Caller- & Result-Wächter (positive + negative predicate fixtures)."""
    buggy_fixture = """
    let _ = storage_router.record_smt_witness(&rec);
    let rec = Witness {
        bytecode_grounded: true,
        non_vacuous_state: if res.verification_passed || !res.verification_passed { "CONFIRMED_NON_VACUOUS" } else { "UNCHECKED" },
    };
    """
    clean_fixture = """
    if let Err(e) = storage_router.record_smt_witness(&rec) {
        eprintln!("[ERROR] record_smt_witness failed: {}", e);
    }
    let rec = Witness {
        bytecode_grounded: has_marker && !source_sha.is_empty(),
        non_vacuous_state: if non_vacuous_ok { "CONFIRMED_NON_VACUOUS" } else { "UNCHECKED" },
    };
    """
    detected = scan_rust_source_for_silent_defects(buggy_fixture)
    assert "discarded_result:let _ = storage_router.record_smt_witness" in detected
    assert "boolean_tautology:x || !x" in detected
    assert "hardcoded_bytecode_grounded_true" in detected
    assert scan_rust_source_for_silent_defects(clean_fixture) == []

    # Live rust_controller/src/main.rs static guard (@pkg-ops-v2 PKG-30/40 fix)
    main_src = RUST_MAIN_PATH.read_text(encoding="utf-8")
    assert "res.verification_passed || !res.verification_passed" not in main_src
    assert "let _ = storage_router.record_smt_witness" not in main_src
    assert scan_rust_source_for_silent_defects(main_src) == []

    # Python module contract inventory
    assert callable(verify_parallax_replay_receipt)
    assert callable(compute_canonical_finding_key_sha256)
    assert callable(compute_artifact_digest_sha256)
    assert callable(AntiFpGate.compute_canonical_finding_key_sha256)
    assert callable(AntiFalsePositiveAndDuplicateGate.compute_canonical_finding_key_sha256)


def test_checker2_mutation_non_vacuity_and_receipt_negative_controls() -> None:
    """Prüfer 2 (Eiger-Prinzip): gepaarte Positiv-/Negativ-Kontrollen für UNCHECKED und Receipts."""
    gate = AntiFalsePositiveAndDuplicateGate()
    valid_smt = "(declare-const x Int)\n(assert (> x 10))"
    valid_sha = hashlib.sha256(valid_smt.encode("utf-8")).hexdigest()

    def _make_cand(finding_id: str, **overrides: Any) -> FindingInputCandidate:
        base = dict(
            finding_id=finding_id,
            target_protocol="Cetus",
            target_module="cetus_clmm::clmm_math",
            target_function="checked_shlw",
            defect_class="A1",
            root_cause_ast_sink=f"sink_{finding_id}",
            package_norm="cetus_clmm",
            function_cfg_fingerprint=f"cfg_{finding_id}",
            primary_tool="z3",
            primary_solver_family="Z3",
            secondary_tool="cvc5",
            secondary_solver_family="cvc5",
            requires_spec_smt=valid_smt,
            primary_formula_sha256=valid_sha,
            secondary_formula_sha256=valid_sha,
            fork_reproducibility=1.0,
            delta_accum_net=500.0,
            concrete_witness={"x": 11},
            package_digest="0x" + "1" * 64,
            property_id="PROP-CETUS-A1",
            non_vacuous_state="CONFIRMED_NON_VACUOUS",
        )
        base.update(overrides)
        return FindingInputCandidate(**base)

    pos = gate.evaluate_candidate(_make_cand("POS-1"))
    assert pos.passed_all_guards is True
    assert pos.e2_technical_verified is True
    assert pos.e3_bounty_eligible is True
    assert pos.non_vacuity_status == NonVacuityStatus.CONFIRMED_NON_VACUOUS.value

    # UNCHECKED must NEVER reach e2_technical_verified = True (even with valid SMT/solvers)
    neg_unchecked = gate.evaluate_candidate(
        _make_cand("NEG-UNCHECKED", non_vacuous_state="UNCHECKED")
    )
    assert neg_unchecked.passed_all_guards is False
    assert neg_unchecked.e2_technical_verified is False
    assert neg_unchecked.non_vacuity_status == NonVacuityStatus.UNCHECKED.value
    assert neg_unchecked.rejection_reason == GuardRejectionReason.VACUOUS_SPECIFICATION

    # VACUOUS must NEVER reach e2_technical_verified = True
    neg_vacuous = gate.evaluate_candidate(
        _make_cand("NEG-VACUOUS", non_vacuous_state="VACUOUS")
    )
    assert neg_vacuous.passed_all_guards is False
    assert neg_vacuous.e2_technical_verified is False
    assert neg_vacuous.non_vacuity_status == NonVacuityStatus.VACUOUS.value

    # AntiFpGate must also reject non_vacuous_state == "UNCHECKED"
    afp = AntiFpGate()
    afp_pos = afp.evaluate_candidate(
        {
            "finding_id": "AFP-POS",
            "target_function": "cetus_clmm::clmm_math::checked_shlw",
            "target_module": "cetus_clmm::clmm_math",
            "root_cause_ast_sink": "checked_shlw_pos",
            "primary_solver_family": "Z3",
            "secondary_solver_family": "cvc5",
            "requires_spec_smt": valid_smt,
            "primary_formula_sha256": valid_sha,
            "secondary_formula_sha256": valid_sha,
            "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
            "delta_accum_net": 500.0,
            "fork_reproducibility": 1.0,
            "concrete_witness": True,
        }
    )
    assert afp_pos.passed is True and afp_pos.is_true_positive is True

    afp_unchecked = afp.evaluate_candidate(
        {
            "finding_id": "AFP-UNCHECKED",
            "target_function": "cetus_clmm::clmm_math::checked_shlw",
            "target_module": "cetus_clmm::clmm_math",
            "root_cause_ast_sink": "checked_shlw_unchecked",
            "primary_solver_family": "Z3",
            "secondary_solver_family": "cvc5",
            "requires_spec_smt": valid_smt,
            "primary_formula_sha256": valid_sha,
            "secondary_formula_sha256": valid_sha,
            "non_vacuous_state": "UNCHECKED",
            "delta_accum_net": 500.0,
            "fork_reproducibility": 1.0,
            "concrete_witness": True,
        }
    )
    assert afp_unchecked.passed is False
    assert afp_unchecked.is_true_positive is False
    assert afp_unchecked.gate_stage_failed == "Gate_C"
    assert afp_unchecked.bounty_score == 0.0

    # Receipt positive vs. mutated negative controls
    good_receipt = {
        "receipt_sha256": "a1b2c3d4" * 8,
        "checkpoint": 341905794,
        "patched_control_passed": True,
        "verified": True,
    }
    assert verify_parallax_replay_receipt(good_receipt)[0] is True

    bad_receipts: list[tuple[dict[str, Any], str]] = [
        ({**good_receipt, "receipt_sha256": "forged_string_12345"}, "forged short non-hex"),
        ({**good_receipt, "receipt_sha256": "forged_string_12345_padded_nonhex_xyz"}, "non-hex >= 32 chars"),
        ({**good_receipt, "receipt_sha256": "deadbeef" * 3}, "short hex < 32 chars"),
        ({**good_receipt, "checkpoint": 0}, "zero checkpoint"),
        ({**good_receipt, "checkpoint": True}, "bool checkpoint"),
        ({k: v for k, v in good_receipt.items() if k != "patched_control_passed"}, "missing patched_control_passed"),
        ({**good_receipt, "patched_control_passed": None}, "None patched_control_passed"),
        ({**good_receipt, "patched_control_passed": False}, "False patched_control_passed"),
    ]
    for mutated, label in bad_receipts:
        ok, _ = verify_parallax_replay_receipt(mutated)
        assert ok is False, f"expected fail-closed for {label}"


def test_checker3_bitwidth_u256_seven_point_boundary_vector() -> None:
    """Prüfer 3: 7-Punkte-U256-Grenzvektor [0, 1, 2^64-1, 2^64, 1<<192, 2^256-1, 2^256]."""
    assert U256_SEVEN_POINT_BOUNDARY_VECTOR == [
        0,
        1,
        0xFFFFFFFFFFFFFFFF,
        1 << 64,
        1 << 192,
        (1 << 256) - 1,
        1 << 256,
    ]

    # Exact [u64; 4] LE limb encoding for indices 0..5 and overflow for index 6 (2^256)
    assert u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[0]) == (0, 0, 0, 0)
    assert u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[1]) == (1, 0, 0, 0)
    assert u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[2]) == (0xFFFFFFFFFFFFFFFF, 0, 0, 0)
    assert u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[3]) == (0, 1, 0, 0)
    assert u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[4]) == (0, 0, 0, 1)
    assert u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[5]) == (0xFFFFFFFFFFFFFFFF,) * 4
    with pytest.raises(OverflowError):
        u256_to_le_limbs(U256_SEVEN_POINT_BOUNDARY_VECTOR[6])

    # Verify M8 Q64.64 / U256 shl(64) boundary semantics across all U256 points
    mask_256 = (1 << 256) - 1
    for val in U256_SEVEN_POINT_BOUNDARY_VECTOR[:6]:
        verdict = MathematicalModelsEngine.verify_m8_q64_bitshift_overflow(val, shift_amount=64, bit_width=256)
        expected_overflow = val >= (1 << 192)
        expected_wrapped = hex((val << 64) & mask_256)
        assert verdict.defect_detected is expected_overflow
        assert verdict.is_valid_invariant is (not expected_overflow)
        assert verdict.evidence["wrapped_u256_result"] == expected_wrapped

    # Precision-loss demonstration: f64 loses low bits on (1 << 192) + 1 whereas Python/BV256 preserves them
    assert int(float((1 << 192) + 1)) != (1 << 192) + 1


def test_checker4_lossless_boundary_and_fail_closed_receipt_list() -> None:
    """Prüfer 4: Verlustfreie Grenz- & Quittungs-Prüfung (defektes Element in Listenmitte bricht fail-closed)."""
    valid_1 = {
        "receipt_sha256": "ab" * 32,
        "checkpoint": 341905794,
        "patched_control_passed": True,
        "verified": True,
    }
    valid_2 = {
        "receipt_sha256": "cd" * 32,
        "checkpoint": 341905795,
        "patched_control_passed": True,
        "status": "VERIFIED",
    }
    invalid_middle_forged = {
        "receipt_sha256": "forged_string_12345",
        "checkpoint": 341905796,
        "patched_control_passed": True,
        "verified": True,
    }
    invalid_middle_missing_patch = {
        "receipt_sha256": "ef" * 32,
        "checkpoint": 341905797,
        "verified": True,
    }

    ok_all, res_all = verify_parallax_receipt_batch([valid_1, valid_2])
    assert ok_all is True
    assert len(res_all) == 2

    ok_forged, res_forged = verify_parallax_receipt_batch([valid_1, invalid_middle_forged, valid_2])
    assert ok_forged is False
    assert len(res_forged) == 3
    assert [idx for idx, ok, _ in res_forged if not ok] == [1]

    ok_missing_patch, res_missing_patch = verify_parallax_receipt_batch(
        [valid_1, invalid_middle_missing_patch, valid_2]
    )
    assert ok_missing_patch is False
    assert len(res_missing_patch) == 3
    assert [idx for idx, ok, _ in res_missing_patch if not ok] == [1]

    # Artifact bytes hex & expected_artifact_digest enforcement
    raw_bytes = b"PARALLAX_PTB_ARTIFACT_V1"
    expected_art_digest = compute_artifact_digest_sha256(raw_bytes)
    art_receipt = {
        **valid_1,
        "artifact_bytes_hex": raw_bytes.hex(),
        "expected_artifact_digest": expected_art_digest,
    }
    assert verify_parallax_replay_receipt(art_receipt)[0] is True

    tampered_art = {**art_receipt, "artifact_bytes_hex": (raw_bytes + b"!").hex()}
    assert verify_parallax_replay_receipt(tampered_art) == (False, "artifact_digest_mismatch")

    malformed_hex = {**art_receipt, "artifact_bytes_hex": "not_valid_hex!"}
    assert verify_parallax_replay_receipt(malformed_hex) == (False, "invalid_artifact_bytes_hex")


def test_checker5_producer_close_cold_reader_golden_vectors_and_effect() -> None:
    """Prüfer 5: Cold-Readback der RFC-8785 Golden Vectors + Domain-Separation + End-to-End-Wirkung."""
    payload = json.loads(GOLDEN_VECTORS_PATH.read_text(encoding="utf-8"))
    assert payload["domain_prefix_finding_key"] == "SHADOW_FINDING_KEY_RFC8785_V1:"
    assert payload["domain_prefix_artifact_bytes"] == "SHADOW_ARTIFACT_BYTES_V1:"
    vectors = payload["vectors"]
    assert len(vectors) == 3

    names = {v["name"] for v in vectors}
    assert "cetus_a1_checked_shlw" in names
    assert "unicode_and_empty_boundary" in names

    for vec in vectors:
        inputs = vec["inputs"]
        recomputed_key = compute_canonical_finding_key_sha256(**inputs)
        assert recomputed_key == vec["expected_finding_key_sha256"]
        assert AntiFpGate.compute_canonical_finding_key_sha256(**inputs) == vec["expected_finding_key_sha256"]

        # Domain separation: raw JSON without prefix must differ
        raw_json_hash = hashlib.sha256(vec["canonical_payload_json"].encode("utf-8")).hexdigest()
        assert recomputed_key != raw_json_hash

        raw_bytes = vec["artifact_raw_utf8"].encode("utf-8")
        recomputed_art = compute_artifact_digest_sha256(raw_bytes)
        assert recomputed_art == vec["expected_artifact_digest_sha256"]
        assert recomputed_art != hashlib.sha256(raw_bytes).hexdigest()

    # Consumer decision effect: Cetus A1 finding key propagates through both gates and replay receipt
    cetus = vectors[0]
    afp = AntiFpGate()
    res = afp.evaluate_candidate(
        {
            "finding_id": cetus["inputs"]["property_id"],
            "defect_class": cetus["inputs"]["defect_class"],
            "package_digest": cetus["inputs"]["package_digest"],
            "property_id": cetus["inputs"]["property_id"],
            "target_function": cetus["inputs"]["target_function"],
            "target_module": cetus["inputs"]["target_module"],
            "root_cause_ast_sink": "checked_shlw",
            "primary_solver_family": "Z3",
            "secondary_solver_family": "cvc5",
            "delta_accum_net": 223_000.0,
            "fork_reproducibility": 1.0,
            "concrete_witness": True,
            "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        }
    )
    assert res.passed is True
    assert res.canonical_finding_key == cetus["expected_finding_key_sha256"]
    assert res.details["canonical_finding_key"] == cetus["expected_finding_key_sha256"]

    # Mutating target_function changes the canonical finding key (no silent collision)
    mutated_key = compute_canonical_finding_key_sha256(
        cetus["inputs"]["defect_class"],
        cetus["inputs"]["package_digest"],
        cetus["inputs"]["property_id"],
        "checked_shrw",
        cetus["inputs"]["target_module"],
    )
    assert mutated_key != cetus["expected_finding_key_sha256"]

    # Cold receipt readback into AccumulationSequenceMetrics.to_argon_evidence_packet
    metrics = AccumulationSequenceMetrics(
        sequence_family="cetus_a1",
        temporal_window="intra_ptb",
        runs=1,
        state_versions=("v1",),
        cumulative_value_delta=223_000.0,
        cumulative_reserve_delta=-223_000.0,
        cumulative_share_drift=0.0,
        cumulative_debt_drift=0.0,
        oracle_age_and_deviation=0.0,
        rounding_remainder_sum=0,
        unique_state_transitions=1,
        version_mix=("v1",),
        cross_protocol_path_count=1,
        reproducibility_score=1.0,
    )
    pkt_ok = metrics.to_argon_evidence_packet(
        "A1_SHLW",
        reproduced_on_fork=True,
        replay_receipt={
            "receipt_sha256": cetus["expected_artifact_digest_sha256"],
            "checkpoint": 341905794,
            "patched_control_passed": True,
            "verified": True,
            "artifact_bytes_hex": cetus["artifact_raw_utf8"].encode("utf-8").hex(),
            "expected_artifact_digest": cetus["expected_artifact_digest_sha256"],
        },
    )
    assert pkt_ok["reproduced_on_fork"] is True
    assert pkt_ok["replay_receipt_verified"] is True

    pkt_bad = metrics.to_argon_evidence_packet(
        "A1_SHLW",
        reproduced_on_fork=True,
        replay_receipt={
            "receipt_sha256": cetus["expected_artifact_digest_sha256"],
            "checkpoint": 341905794,
            "patched_control_passed": True,
            "verified": True,
            "artifact_bytes_hex": b"tampered".hex(),
            "expected_artifact_digest": cetus["expected_artifact_digest_sha256"],
        },
    )
    assert pkt_bad["reproduced_on_fork"] is False
    assert pkt_bad["replay_receipt_verified"] is False
