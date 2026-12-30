"""PKG163-PARALLAX-REVIEW-FIX Python mirror: non-finite aggregate guards in
src/sui_audit_workflow/scheduler.py (UniversalEconomicConservationOracle.verify).

The Rust side (rust_controller/src/parallax_fork.rs) already rejects
non-finite y^T C column aggregates and reservoir totals/drawdown BEFORE the
invariant max / accounting comparisons; this suite pins the identical
fail-closed contract on the Python single-writer side:

- Every entry is individually finite, but products/sums can still overflow to
  +/-inf or cancel to NaN. max() can silently skip a NaN column and every NaN
  comparison is false, which previously let a non-conserved column and
  unauthorized reservoir value creation pass as conserved.
- Negative tests: NaN column (inf - inf), +inf column (MAX*MAX), symmetric and
  asymmetric overflowing reservoir totals.
- Positive controls: finite conserved observations still verify on both the
  unpatched (:9002) and patched-control (:9006) forks with finite
  invariant_yt_c_max and reservoir_drawdown.

No fork, network, daemon, database or mainnet endpoint is touched;
test_fixture_mode keeps the oracle strictly offline.
"""

from __future__ import annotations

import math
import sys

import pytest

from src.sui_audit_workflow.scheduler import (
    ECONOMIC_ORACLE_CONSERVATION_TOLERANCE,
    PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
    PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
    EconomicConservationObservation,
    EconomicControlKind,
    UniversalEconomicConservationOracle,
)

PKG_ID = "0x2::pkg163_review::pool"
CKPT = 341905794
PTB_DIGEST = "a" * 64
PATCH_DIGEST = "b" * 64


def base_observation(**overrides) -> EconomicConservationObservation:
    params = dict(
        observation_id="PKG163-NONFINITE",
        caller_id="0xreview-caller",
        reservoir_balances_before={"reservoir": 100.0},
        reservoir_balances_after={"reservoir": 90.0},
        price_vector=[1.0],
        flow_matrix=[[-10.0]],
        extracted_usd=10.0,
        package_id=PKG_ID,
        checkpoint_seq=CKPT,
        ptb_input_digest=PTB_DIGEST,
        patch_control_digest=PATCH_DIGEST,
    )
    params.update(overrides)
    return EconomicConservationObservation(**params)


def verify_unpatched(observation: EconomicConservationObservation):
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    return oracle.verify(
        observation,
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )


def test_nan_yt_c_column_aggregate_fails_closed_before_the_max():
    # Entries are individually finite, but 1e308*1e308 + 1e308*(-1e308)
    # cancels to NaN (inf - inf); max() can silently skip a NaN column, which
    # previously let the invariant wrongly hold.
    obs = base_observation(
        price_vector=[1e308, 1e308],
        flow_matrix=[[1e308], [-1e308]],
    )
    assert all(math.isfinite(v) for v in obs.price_vector)
    assert all(math.isfinite(v) for row in obs.flow_matrix for v in row)
    with pytest.raises(ValueError, match="P-invariant column 0"):
        verify_unpatched(obs)


def test_inf_yt_c_column_aggregate_fails_closed_before_the_max():
    # MAX*MAX overflows to +inf even though every entry is finite.
    obs = base_observation(
        price_vector=[sys.float_info.max],
        flow_matrix=[[sys.float_info.max]],
    )
    assert all(math.isfinite(v) for v in obs.price_vector)
    assert all(math.isfinite(v) for row in obs.flow_matrix for v in row)
    with pytest.raises(ValueError, match="P-invariant column 0"):
        verify_unpatched(obs)


def test_overflowing_reservoir_totals_fail_closed_before_the_drawdown():
    # Two individually finite balances whose sums overflow to +inf make the
    # drawdown inf - inf = NaN; every NaN comparison is false, which would
    # silently accept unauthorized value creation. The P-invariant column is
    # kept clean (0.0) so the reservoir guard is what fires.
    obs = base_observation(
        reservoir_balances_before={
            "r1": sys.float_info.max,
            "r2": sys.float_info.max,
        },
        reservoir_balances_after={
            "r1": sys.float_info.max,
            "r2": sys.float_info.max,
        },
        price_vector=[1.0],
        flow_matrix=[[0.0]],
    )
    assert all(math.isfinite(v) for v in obs.reservoir_balances_before.values())
    assert all(math.isfinite(v) for v in obs.reservoir_balances_after.values())
    with pytest.raises(ValueError, match="reservoir totals must be finite"):
        verify_unpatched(obs)


def test_asymmetric_overflowing_after_total_fails_closed():
    # Finite 'before' total, overflowing 'after' total: same fail-closed path.
    obs = base_observation(
        reservoir_balances_before={"r1": 1.0, "r2": 1.0},
        reservoir_balances_after={
            "r1": sys.float_info.max,
            "r2": sys.float_info.max,
        },
        price_vector=[1.0],
        flow_matrix=[[0.0]],
    )
    with pytest.raises(ValueError, match="reservoir totals must be finite"):
        verify_unpatched(obs)


def test_finite_conserved_observation_still_verifies():
    obs = base_observation()
    verdict = verify_unpatched(obs)
    assert verdict["conserved"] is True
    assert verdict["invariant_holds"] is True
    assert math.isfinite(verdict["invariant_yt_c_max"])
    assert math.isfinite(verdict["reservoir_drawdown"])
    assert verdict["invariant_yt_c_max"] <= ECONOMIC_ORACLE_CONSERVATION_TOLERANCE
    assert verdict["reservoir_accounting_holds"] is True
    assert verdict["mainnet_touched"] is False


def test_finite_aggregates_still_verify_on_both_controls():
    # Positive control for the metamorphic pair: finite aggregates keep both
    # fork controls comparable (unpatched NOT conserved, patched conserved).
    oracle = UniversalEconomicConservationOracle(test_fixture_mode=True)
    unpatched = oracle.verify(
        base_observation(
            observation_id="PKG163-NONFINITE-PAIR",
            reservoir_balances_after={"reservoir": 96.0},
            flow_matrix=[[-4.0]],
        ),
        endpoint=PARALLAX_UNPATCHED_FORK_ENDPOINT_9002,
        control_kind=EconomicControlKind.UNPATCHED_9002,
    )
    patched = oracle.verify(
        base_observation(
            observation_id="PKG163-NONFINITE-PAIR",
            reservoir_balances_after={"reservoir": 90.0},
            flow_matrix=[[-10.0]],
        ),
        endpoint=PARALLAX_PATCHED_CONTROL_ENDPOINT_9006,
        control_kind=EconomicControlKind.PATCHED_CONTROL_9006,
    )
    assert unpatched["conserved"] is False
    assert unpatched["reservoir_accounting_holds"] is False
    assert patched["conserved"] is True
    assert math.isfinite(unpatched["invariant_yt_c_max"])
    assert math.isfinite(patched["reservoir_drawdown"])
