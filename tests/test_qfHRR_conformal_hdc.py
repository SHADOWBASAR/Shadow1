"""PKG-149 W4: qFHRR phase hypervectors + ConformalHDC abstention (deterministic, offline).

Covers the 8-bit phase-quantized FHRR contract from the 2026-12-21 spec (HDC
frontier, D=2048): deterministic encoding, exact modulo-256 binding/unbinding,
circular-mean bundling with member prominence and non-member orthogonality,
query-aware SIC component recovery with strict termination, and the conformal
OOD abstention guarantee (coverage >= 1 - alpha, OOD -> ABSTAIN_OOD).
No production DB/VM access, 0 Mainnet TX.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.sui_audit_workflow.nonlinear_graph_engine import (
    bind_qfHRR,
    bundle_qfHRR,
    calibrate_conformal_threshold,
    classify_with_conformal_abstention,
    encode_qfHRR_phase,
    qfHRR_cosine_similarity,
    sic_decompose_qfHRR,
    unbind_qfHRR,
)

DIM = 2048
PHASE_TO_RAD = 2.0 * math.pi / 256.0


def _features(rng: np.random.Generator, n: int) -> np.ndarray:
    return rng.uniform(0.0, 1.0, size=n)


def test_encode_is_deterministic_with_exact_memory_footprint():
    feats = np.full(8, 0.37)
    a1 = encode_qfHRR_phase(feats)
    a2 = encode_qfHRR_phase(feats)
    np.testing.assert_array_equal(a1, a2)
    assert a1.dtype == np.uint8
    assert a1.shape == (DIM,)
    assert a1.nbytes == 2048  # 8-bit phase quantization: exactly D bytes per vector
    b = encode_qfHRR_phase(feats, dim=4096)
    assert b.shape == (4096,) and b.nbytes == 4096  # configurable dimension
    # Different seeds must decorrelate; same seed stays identical.
    c = encode_qfHRR_phase(feats, seed=1)
    assert abs(qfHRR_cosine_similarity(a1, c)) < 0.15
    # Invalid inputs fail closed.
    with pytest.raises(ValueError, match="finite"):
        encode_qfHRR_phase([1.0, float("nan")])
    with pytest.raises(ValueError, match="dim"):
        encode_qfHRR_phase(feats, dim=8)


def test_phase_binding_unbinding_and_binding_decorrelation():
    rng = np.random.default_rng(20261225)
    fa, fb = _features(rng, 16), _features(rng, 16)
    a, b = encode_qfHRR_phase(fa), encode_qfHRR_phase(fb)
    bound = bind_qfHRR(a, b)
    assert bound.dtype == np.uint8 and bound.shape == (DIM,)
    assert bound.nbytes == 2048
    # Integer modulo arithmetic: unbinding a directly bound pair is EXACT.
    np.testing.assert_array_equal(unbind_qfHRR(bound, b), a)
    # The bound vector is decorrelated from both parents (circular product).
    assert abs(qfHRR_cosine_similarity(bound, a)) < 0.15
    assert abs(qfHRR_cosine_similarity(bound, b)) < 0.15
    # Circular-mean bundles do not phase-unbind to their members (the unbound
    # phases are relative mid-phases, not member phases); the exact inverse property
    # is the integer round-trip, and approximate member recovery from phasor
    # superpositions is provided by SIC (see the SIC test below).
    bundle = bundle_qfHRR([a, b])
    recovered = unbind_qfHRR(bundle, b)
    np.testing.assert_array_equal(bind_qfHRR(recovered, b), bundle)
    assert abs(qfHRR_cosine_similarity(recovered, a)) < 0.15
    # Identical vectors: similarity exactly 1; independent features near 0.
    assert qfHRR_cosine_similarity(a, a) == pytest.approx(1.0, abs=1e-12)
    assert abs(qfHRR_cosine_similarity(a, b)) < 0.15
    # Dimension mismatch fails closed.
    with pytest.raises(ValueError, match="equal dimensions"):
        bind_qfHRR(a, encode_qfHRR_phase(fa, dim=4096))


def test_bundling_orthogonality_and_member_prominence():
    rng = np.random.default_rng(7)
    members = [encode_qfHRR_phase(_features(rng, 12)) for _ in range(3)]
    nonmember = encode_qfHRR_phase(_features(rng, 12))
    for i in range(3):
        for j in range(i + 1, 3):
            assert abs(qfHRR_cosine_similarity(members[i], members[j])) < 0.15
    bundle = bundle_qfHRR(members)
    assert bundle.dtype == np.uint8 and bundle.nbytes == 2048
    for m in members:
        assert qfHRR_cosine_similarity(bundle, m) > 0.25
    assert abs(qfHRR_cosine_similarity(bundle, nonmember)) < 0.15
    # Single-member bundling is the identity (circular mean of one phasor).
    np.testing.assert_array_equal(bundle_qfHRR([members[0]]), members[0])
    # Empty bundles fail closed.
    with pytest.raises(ValueError):
        bundle_qfHRR([])


def test_sic_recovers_bundle_components_with_strict_termination():
    rng = np.random.default_rng(42)
    # 16 features keep inter-vector phase mixing strong (the wrapped-phase cosine
    # bias decays exponentially with the feature count), so member coefficients stay
    # close to 1 and distractors stay far below the strict min_coefficient cutoff.
    members = [encode_qfHRR_phase(_features(rng, 16)) for _ in range(3)]
    distractors = [encode_qfHRR_phase(_features(rng, 16)) for _ in range(2)]
    prototypes = np.stack(members + distractors)
    superposition = np.exp(1j * PHASE_TO_RAD * members[0].astype(np.float64))
    for m in members[1:]:
        superposition = superposition + np.exp(1j * PHASE_TO_RAD * m.astype(np.float64))

    res = sic_decompose_qfHRR(superposition, prototypes, top_k=5)
    assert sorted(c["index"] for c in res["components"]) == [0, 1, 2]
    for c in res["components"]:
        assert 0.8 <= c["coefficient"] <= 1.2  # each member present exactly once (bias + quantization noise)
    # Strict termination: distractors stay below min_coefficient -> only 3 recovered.
    assert len(res["components"]) == 3
    assert res["terminated_early"] is True
    assert res["residual_l2"] <= 0.5 * math.sqrt(DIM)

    # top_k below the true component count returns exactly top_k components.
    res2 = sic_decompose_qfHRR(superposition, prototypes, top_k=2)
    assert len(res2["components"]) == 2
    assert res2["terminated_early"] is False

    # A 2-D uint8 superposition collection is summed internally (same recovery).
    res3 = sic_decompose_qfHRR(np.stack(members), prototypes, top_k=3)
    assert sorted(c["index"] for c in res3["components"]) == [0, 1, 2]

    # Invalid inputs fail closed.
    with pytest.raises(ValueError, match="top_k"):
        sic_decompose_qfHRR(superposition, prototypes, top_k=0)
    with pytest.raises(ValueError, match="non-empty 2-D prototype"):
        sic_decompose_qfHRR(superposition, np.empty((0, DIM), dtype=np.uint8), top_k=1)


def test_conformal_calibration_coverage_and_ood_abstention():
    rng = np.random.default_rng(2026)
    n_feat = 8
    f_alpha = rng.uniform(0.0, 1.0, n_feat)
    f_beta = rng.uniform(0.0, 1.0, n_feat)
    proto_alpha = encode_qfHRR_phase(f_alpha)
    proto_beta = encode_qfHRR_phase(f_beta)
    prototypes = np.stack([proto_alpha, proto_beta])
    labels = ["alpha", "beta"]

    def in_domain_query(base: np.ndarray) -> np.ndarray:
        return encode_qfHRR_phase(np.asarray(base, dtype=np.float64) + 0.01 * rng.standard_normal(n_feat))

    calibration = [qfHRR_cosine_similarity(in_domain_query(f_alpha), proto_alpha) for _ in range(60)]
    threshold = calibrate_conformal_threshold(calibration, alpha=0.05)
    assert math.isfinite(threshold) and 0.9 < threshold < 1.0

    # Held-out in-domain queries respect the 1 - alpha coverage guarantee.
    in_domain_ok = 0
    for _ in range(100):
        out = classify_with_conformal_abstention(in_domain_query(f_alpha), prototypes, labels, threshold)
        assert out["decision"] in ("IN_DOMAIN", "ABSTAIN_OOD")
        if out["decision"] == "IN_DOMAIN":
            assert out["label"] == "alpha"
            in_domain_ok += 1
    assert in_domain_ok >= 95  # empirical coverage >= 1 - alpha

    # A second in-domain class stays IN_DOMAIN with the correct label.
    out_beta = classify_with_conformal_abstention(in_domain_query(f_beta), prototypes, labels, threshold)
    assert out_beta["decision"] == "IN_DOMAIN" and out_beta["label"] == "beta"

    # OOD queries (fresh unrelated encodings) trigger fail-closed ABSTAIN_OOD.
    ood_abstained = 0
    for _ in range(20):
        ood = encode_qfHRR_phase(_features(rng, n_feat))
        out = classify_with_conformal_abstention(ood, prototypes, labels, threshold)
        if out["decision"] == "ABSTAIN_OOD":
            assert out["label"] is None
            ood_abstained += 1
        else:
            # A tolerated miss must still carry a concrete label, never silence.
            assert out["label"] in ("alpha", "beta")
    assert ood_abstained >= 19


def test_conformal_fail_closed_edges():
    rng = np.random.default_rng(11)
    q = encode_qfHRR_phase(_features(rng, 8))
    p = np.stack([encode_qfHRR_phase(_features(rng, 8))])

    with pytest.raises(ValueError, match="non-empty"):
        calibrate_conformal_threshold([], alpha=0.05)
    with pytest.raises(ValueError, match="finite"):
        calibrate_conformal_threshold([0.1, float("nan")], alpha=0.05)
    with pytest.raises(ValueError, match="alpha"):
        calibrate_conformal_threshold([0.1, 0.2, 0.3], alpha=0.0)
    with pytest.raises(ValueError, match="alpha"):
        calibrate_conformal_threshold([0.1, 0.2, 0.3], alpha=1.0)

    # Very small calibration sets return the conservative -inf (never abstain).
    t_small = calibrate_conformal_threshold([0.5, 0.6, 0.7, 0.8, 0.9], alpha=0.05)
    assert t_small == float("-inf")
    out = classify_with_conformal_abstention(q, p, ["only"], t_small)
    assert out["decision"] == "IN_DOMAIN" and out["label"] == "only"

    # Missing threshold and empty prototypes fail closed instead of guessing.
    with pytest.raises(ValueError, match="threshold"):
        classify_with_conformal_abstention(q, p, ["only"], None)
    with pytest.raises(ValueError, match="prototype"):
        classify_with_conformal_abstention(q, np.empty((0, DIM), dtype=np.uint8), [], 0.0)
    with pytest.raises(ValueError, match="labels"):
        classify_with_conformal_abstention(q, p, ["a", "b"], 0.0)
