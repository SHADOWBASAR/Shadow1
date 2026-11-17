"""Project SHADOW — Comprehensive Mathematical Models Engine (M1 - M25).

Implements deterministic algebraic, stochastic, and game-theoretic models for Sui Move DeFi:
- M1-M8: Canonical Invariant Verifiers (Oracle Staleness, Rounding, Share Inflation, Upgrade Desync,
         Invariant Conjunction, Flash-Loan Conservation, Liquidation Dust, Q64.64 Shift Overflow).
- M9-M25: Extended DeFi Arithmetic, Dynamic Field, Capability, and Cross-Contract Models.
- Composite Risk, Multi-Horizon Accumulation, and Economic Anomaly Scoring.
- Continuous Stochastic Models: Absorbing Markov Chains, Ornstein-Uhlenbeck Drift, Kelly Criterion,
  Hawkes Self-Exciting Processes, and Bellman Value Iteration.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

# Re-export base classes and verifiers from defensive_math_and_antifp_guard
from .defensive_math_and_antifp_guard import (
    HAVE_Z3,
    MathematicalModelsEngine as BaseMathEngine,
    MathModelVerdict,
)


# ==============================================================================
# STOCHASTIC & DYNAMIC PROGRAMMING ENGINE CLASSES
# ==============================================================================

class MarkovChainModel:
    """7-State Absorbing Markov Chain Model for 4D Audit Campaign Convergence (docs/06 & docs/65)."""

    STATES = ["S0_Idle", "S1_CPG", "S2_Spec", "S3_Exec", "S4_Flag", "S5_Fork", "S6_Gate"]
    ABSORBING_STATES = ["S7_Cleaned", "S8_Bounty"]

    def __init__(self) -> None:
        self.n_transient = len(self.STATES)
        # Feedforward transition matrix Q (7x7) from Section G.4 explicit specification
        self.Q = np.zeros((self.n_transient, self.n_transient))
        self.Q[0, 1] = 1.00  # S0 -> S1
        self.Q[1, 2] = 0.65  # S1 -> S2 (0.35 to S7 Cleaned)
        self.Q[2, 3] = 0.88  # S2 -> S3 (0.12 to S7 Cleaned)
        self.Q[3, 4] = 0.20  # S3 -> S4 (0.80 to S7 Cleaned)
        self.Q[4, 5] = 0.91  # S4 -> S5 (0.09 to S7 Cleaned)
        self.Q[5, 6] = 0.85  # S5 -> S6 (0.15 to S7 Cleaned)

        # Absorbing transition matrix R (7x2: col 0 = S7 Cleaned, col 1 = S8 Bounty)
        self.R = np.zeros((self.n_transient, 2))
        self.R[1, 0] = 0.35
        self.R[2, 0] = 0.12
        self.R[3, 0] = 0.80
        self.R[4, 0] = 0.09
        self.R[5, 0] = 0.15
        self.R[6, 0] = 0.16
        self.R[6, 1] = 0.84

    def compute_fundamental_matrix(self) -> np.ndarray:
        """N = (I - Q)^(-1)."""
        I = np.eye(self.n_transient)
        return np.linalg.inv(I - self.Q)

    def compute_expected_steps(self) -> np.ndarray:
        """t = N * 1."""
        N = self.compute_fundamental_matrix()
        return N @ np.ones(self.n_transient)

    def compute_absorption_probabilities(self) -> np.ndarray:
        """B = N * R."""
        N = self.compute_fundamental_matrix()
        return N @ self.R

    def analyze_convergence(self) -> Dict[str, Any]:
        N = self.compute_fundamental_matrix()
        t = N @ np.ones(self.n_transient)
        B = N @ self.R
        durations = np.array([0.5, 2.0, 5.0, 15.0, 1.0, 4.0, 3.0])  # Minutes per state
        expected_time_mins = float(np.dot(N[0], durations))
        return {
            "expected_steps_from_s0": float(t[0]),
            "expected_time_mins": expected_time_mins,
            "prob_absorption_cleaned": float(B[0, 0]),
            "prob_absorption_bounty": float(B[0, 1]),
            "fundamental_matrix": N.tolist(),
        }


class OrnsteinUhlenbeckDrift:
    """Mean-reverting price drift and oracle deviation model: dx_t = theta * (mu - x_t) * dt + sigma * dW_t."""

    def __init__(self, theta: float = 0.15, mu: float = 1.0, sigma: float = 0.05):
        self.theta = theta
        self.mu = mu
        self.sigma = sigma

    def simulate_path(self, x0: float, steps: int = 100, dt: float = 0.1, seed: Optional[int] = 42) -> np.ndarray:
        if seed is not None:
            np.random.seed(seed)
        x = np.zeros(steps)
        x[0] = x0
        for t in range(1, steps):
            dw = np.random.normal(0, np.sqrt(dt))
            dx = self.theta * (self.mu - x[t - 1]) * dt + self.sigma * dw
            x[t] = x[t - 1] + dx
        return x

    def max_stale_deviation(self, x0: float, time_lag_sec: float) -> float:
        """Maximum expected boundary deviation under lag tau."""
        var = (self.sigma ** 2 / (2 * self.theta)) * (1 - np.exp(-2 * self.theta * time_lag_sec))
        return float(3 * np.sqrt(var))  # 3-sigma confidence bound


class KellyCriterionAllocation:
    """Kelly optimal capital sizing for fuzzing campaigns and formal verification budget: f* = (p*b - q) / b."""

    @staticmethod
    def compute_optimal_fraction(p: float, b: float, fractional_cap: float = 0.5) -> float:
        q = 1.0 - p
        if b <= 0:
            return 0.0
        f_star = (p * b - q) / b
        # Apply fractional Kelly for variance damping
        return float(max(0.0, min(f_star * fractional_cap, 1.0)))


class HawkesSelfExcitingProcess:
    """Self-exciting intensity for defect clustering: lambda(t) = mu + sum_{t_i < t} alpha * exp(-beta * (t - t_i))."""

    def __init__(self, mu: float = 0.1, alpha: float = 0.8, beta: float = 1.2):
        self.mu = mu
        self.alpha = alpha
        self.beta = beta

    def intensity(self, t: float, event_times: List[float]) -> float:
        past = [ti for ti in event_times if ti < t]
        if not past:
            return self.mu
        decay = sum(self.alpha * np.exp(-self.beta * (t - ti)) for ti in past)
        return float(self.mu + decay)


class BellmanDynamicSolver:
    """Dynamic programming value iteration for optimal multi-stage exploit exploration."""

    @staticmethod
    def value_iteration(
        states: List[str],
        actions: List[str],
        transition_probs: Dict[Tuple[str, str, str], float],
        rewards: Dict[Tuple[str, str], float],
        gamma: float = 0.95,
        theta_conv: float = 1e-4,
    ) -> Dict[str, float]:
        V = {s: 0.0 for s in states}
        while True:
            delta = 0.0
            for s in states:
                v = V[s]
                action_values = []
                for a in actions:
                    r = rewards.get((s, a), 0.0)
                    exp_v = sum(transition_probs.get((s, a, s_prime), 0.0) * V[s_prime] for s_prime in states)
                    action_values.append(r + gamma * exp_v)
                V[s] = max(action_values) if action_values else 0.0
                delta = max(delta, abs(v - V[s]))
            if delta < theta_conv:
                break
        return V


# ==============================================================================
# EXTENDED MATHEMATICAL MODELS ENGINE (M1 - M25)
# ==============================================================================

class MathematicalModelsEngine(BaseMathEngine):
    """Unified engine spanning canonical M1-M8 and extended M9-M25 mathematical verifiers."""

    # Re-export stochastic models as components
    Markov = MarkovChainModel
    OrnsteinUhlenbeck = OrnsteinUhlenbeckDrift
    Kelly = KellyCriterionAllocation
    Hawkes = HawkesSelfExcitingProcess
    Bellman = BellmanDynamicSolver

    # --------------------------------------------------------------------------
    # COMPOSITE SCORING AND EXTRACTION FUNCTIONS
    # --------------------------------------------------------------------------

    @staticmethod
    def compute_CompositeRisk(
        metric_e_anom: float,
        metric_r_bad_debt: float,
        metric_i_desync: float,
        metric_d_rounding: float = 0.0,
        window_weight: float = 1.0,
    ) -> float:
        """Composite multi-epoch temporal accumulation risk score (docs/65 & Spark analyzer)."""
        raw_score = (
            metric_e_anom * 10.0
            + metric_r_bad_debt * 5.0
            + metric_i_desync * 20.0
            + metric_d_rounding * 0.01
        )
        return float(round(raw_score * window_weight, 4))

    @staticmethod
    def compute_accumulated_extraction(
        delta_value_mist: int,
        gas_cost_mist: int,
        legitimate_fee_mist: int,
    ) -> int:
        """Net economic extraction in MIST: delta_value - gas_cost - legitimate_fee."""
        return delta_value_mist - gas_cost_mist - legitimate_fee_mist

    @staticmethod
    def compute_economic_anomaly_score(
        extracted_usd: float,
        gas_usd: float,
        baseline_usd: float,
        tau_explainable: float = 100.0,
    ) -> Dict[str, Any]:
        """Compute E_anom and determine if economic anomaly exceeds threshold tau."""
        net_profit = extracted_usd - gas_usd - baseline_usd
        is_exploit = net_profit > tau_explainable
        return {
            "extracted_usd": extracted_usd,
            "gas_usd": gas_usd,
            "baseline_usd": baseline_usd,
            "net_profit_usd": round(net_profit, 2),
            "tau_explainable": tau_explainable,
            "is_exploit": is_exploit,
        }

    # --------------------------------------------------------------------------
    # EXTENDED INVARIANT MODELS M9 - M25
    # --------------------------------------------------------------------------

    @staticmethod
    def verify_m9_reentrancy_state_mutation(
        mutates_before_external_call: bool,
        external_call_present: bool,
    ) -> MathModelVerdict:
        """Modell M9: Reentrancy State Check."""
        defect = external_call_present and not mutates_before_external_call
        return MathModelVerdict(
            model_id="M9",
            model_name="Reentrancy Checks-Effects-Interactions Guard",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"mutates_before_call": mutates_before_external_call, "external_call": external_call_present},
            formula="effects(s) precedes external_call(s')",
            defensive_remediation="Apply Checks-Effects-Interactions pattern.",
        )

    @staticmethod
    def verify_m10_dynamic_field_key_collision(
        has_domain_prefix: bool,
        user_controlled_key: bool,
    ) -> MathModelVerdict:
        """Modell M10: Dynamic Field Key Domain Isolation (W9)."""
        defect = user_controlled_key and not has_domain_prefix
        return MathModelVerdict(
            model_id="M10",
            model_name="Dynamic Field Namespace Collision Guard",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"has_domain_prefix": has_domain_prefix, "user_controlled": user_controlled_key},
            formula="key = struct Key { domain: TypeTag, id: u64 }",
            defensive_remediation="Prefix dynamic field key with internal struct type.",
        )

    @staticmethod
    def verify_m11_type_confusion_unbound_tag(
        bound_to_pool_type: bool,
        uses_type_name_get: bool,
    ) -> MathModelVerdict:
        """Modell M11: Unbound TypeTag Reflection (W8)."""
        defect = uses_type_name_get and not bound_to_pool_type
        return MathModelVerdict(
            model_id="M11",
            model_name="Type Confusion & Unbound Type Tag Reflection",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"bound_to_pool": bound_to_pool_type, "uses_reflection": uses_type_name_get},
            formula="type_name::get<T>() == pool.canonical_type_tag",
            defensive_remediation="Verify TypeName against immutable pool type registration.",
        )

    @staticmethod
    def verify_m12_capability_leak_in_shared_wrapper(
        stored_in_shared: bool,
        checks_owner_field: bool,
    ) -> MathModelVerdict:
        """Modell M12: Capability Leak in Shared Object Wrapper (W6)."""
        defect = stored_in_shared and not checks_owner_field
        return MathModelVerdict(
            model_id="M12",
            model_name="Capability Leak in Shared Wrapper",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"stored_in_shared": stored_in_shared, "checks_owner": checks_owner_field},
            formula="NOT (cap.store == true AND shared.wrapper == true)",
            defensive_remediation="Remove store ability from Capability or assert tx_context::sender(ctx) == cap_owner.",
        )

    @staticmethod
    def verify_m13_twap_window_staleness(
        current_time_ms: int,
        window_start_ms: int,
        min_window_duration_ms: int = 1800000,
    ) -> MathModelVerdict:
        """Modell M13: TWAP Window Accumulation Duration."""
        elapsed = current_time_ms - window_start_ms
        defect = elapsed < min_window_duration_ms
        return MathModelVerdict(
            model_id="M13",
            model_name="TWAP Minimum Window Sampling Bound",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"elapsed_ms": elapsed, "min_window_ms": min_window_duration_ms},
            formula="elapsed >= min_window_duration",
            defensive_remediation="assert!(clock.timestamp_ms() - twap.window_start >= MIN_TWAP_WINDOW);",
        )

    @staticmethod
    def verify_m14_sandwich_slippage_tolerance(
        amount_out_received: int,
        min_amount_out_expected: int,
    ) -> MathModelVerdict:
        """Modell M14: Sandwich Slippage Bound."""
        defect = amount_out_received < min_amount_out_expected
        return MathModelVerdict(
            model_id="M14",
            model_name="DEX Exact Slippage Tolerance Enforcement",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"received": amount_out_received, "expected": min_amount_out_expected},
            formula="amount_out >= min_amount_out",
            defensive_remediation="assert!(amount_out >= min_out, E_SLIPPAGE_EXCEEDED);",
        )

    @staticmethod
    def verify_m15_health_factor_monotonicity(
        pre_health_factor: float,
        post_health_factor: float,
        action_type: str = "BORROW",
    ) -> MathModelVerdict:
        """Modell M15: Lending Health Factor Monotonicity."""
        defect = False
        if action_type == "BORROW" and post_health_factor < 1.0:
            defect = True
        elif action_type == "REPAY" and post_health_factor < pre_health_factor:
            defect = True
        return MathModelVerdict(
            model_id="M15",
            model_name="Health Factor Transition Invariant",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"pre_hf": pre_health_factor, "post_hf": post_health_factor, "action": action_type},
            formula="post_hf >= 1.0 on borrow && post_hf >= pre_hf on repay",
            defensive_remediation="assert!(health_factor(user) >= 1.0, E_UNDERCOLLATERALIZED);",
        )

    @staticmethod
    def verify_m16_close_factor_limit(
        repay_amount: int,
        total_debt: int,
        max_close_factor_bps: int = 5000,  # 50%
    ) -> MathModelVerdict:
        """Modell M16: Liquidation Close Factor Cap."""
        max_allowed = (total_debt * max_close_factor_bps) // 10000
        defect = repay_amount > max_allowed
        return MathModelVerdict(
            model_id="M16",
            model_name="Liquidation Max Close Factor Limit",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"repay": repay_amount, "max_allowed": max_allowed, "total_debt": total_debt},
            formula="repay <= total_debt * max_close_factor",
            defensive_remediation="assert!(repay <= max_liquidatable_close_factor, E_CLOSE_FACTOR_EXCEEDED);",
        )

    @staticmethod
    def verify_m17_staking_share_rate_drift(
        pre_rate: float,
        post_rate: float,
        max_allowed_jump: float = 0.05,
    ) -> MathModelVerdict:
        """Modell M17: Staking Share Exchange Rate Jump Bound."""
        drift = abs(post_rate - pre_rate) / pre_rate if pre_rate > 0 else 0.0
        defect = drift > max_allowed_jump
        return MathModelVerdict(
            model_id="M17",
            model_name="Liquid Staking Share Exchange Rate Drift Bound",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"pre_rate": pre_rate, "post_rate": post_rate, "drift": drift},
            formula="|rate_t1 - rate_t0| / rate_t0 <= max_jump",
            defensive_remediation="assert!(delta_rate <= MAX_STAKING_RATE_CHANGE, E_RATE_JUMP);",
        )

    @staticmethod
    def verify_m18_zero_coin_split_bypass(
        split_amount: int,
    ) -> MathModelVerdict:
        """Modell M18: Zero Coin Split Truncation Guard."""
        defect = split_amount == 0
        return MathModelVerdict(
            model_id="M18",
            model_name="Zero-Value Coin Split Bypass Guard",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"split_amount": split_amount},
            formula="split_amount > 0",
            defensive_remediation="assert!(split_amount > 0, E_ZERO_SPLIT_VALUE);",
        )

    @staticmethod
    def verify_m19_hot_potato_drop_escape(
        has_drop_ability: bool,
    ) -> MathModelVerdict:
        """Modell M19: Hot Potato Ability Strictness."""
        defect = has_drop_ability
        return MathModelVerdict(
            model_id="M19",
            model_name="Hot Potato Drop Ability Exclusion Invariant",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"has_drop": has_drop_ability},
            formula="NOT has_ability(Receipt, 'drop')",
            defensive_remediation="public struct FlashReceipt<phantom T> has no abilities.",
        )

    @staticmethod
    def verify_m20_epoch_reward_conservation(
        distributed_rewards: int,
        minted_inflation: int,
    ) -> MathModelVerdict:
        """Modell M20: Staking Reward Mint Conservation."""
        defect = distributed_rewards > minted_inflation
        return MathModelVerdict(
            model_id="M20",
            model_name="Staking Epoch Reward Conservation Bound",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"distributed": distributed_rewards, "minted": minted_inflation},
            formula="distributed_rewards <= minted_inflation",
            defensive_remediation="assert!(distributed <= minted_inflation, E_UNBACKED_REWARD_DISTRIBUTION);",
        )

    @staticmethod
    def verify_m21_deepbook_margin_collateral_ratio(
        account_equity: int,
        maintenance_margin_required: int,
    ) -> MathModelVerdict:
        """Modell M21: DeepBook v3 Margin Account Solvency."""
        defect = account_equity < maintenance_margin_required
        return MathModelVerdict(
            model_id="M21",
            model_name="DeepBook Margin Collateral Solvency",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"equity": account_equity, "maintenance_margin": maintenance_margin_required},
            formula="equity >= maintenance_margin",
            defensive_remediation="assert!(account.equity >= account.maintenance_margin, E_MARGIN_DEFICIT);",
        )

    @staticmethod
    def verify_m22_unverified_object_unwrap(
        verifies_inner_id: bool,
        verifies_inner_package: bool,
    ) -> MathModelVerdict:
        """Modell M22: Unverified Wrapped Object ID Check (W10)."""
        defect = not (verifies_inner_id and verifies_inner_package)
        return MathModelVerdict(
            model_id="M22",
            model_name="Unverified Object Wrapper Extraction Guard",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"verifies_id": verifies_inner_id, "verifies_pkg": verifies_inner_package},
            formula="assert!(object::id(inner) == expected_id)",
            defensive_remediation="assert!(object::id(&unwrapped) == receipt.expected_id);",
        )

    @staticmethod
    def verify_m23_loop_gas_exhaustion_bound(
        vector_length: int,
        max_bounded_length: int = 500,
    ) -> MathModelVerdict:
        """Modell M23: Unbounded Loop Gas Exhaustion Prevention."""
        defect = vector_length > max_bounded_length
        return MathModelVerdict(
            model_id="M23",
            model_name="Unbounded Vector Iteration Gas Exhaustion Guard",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"vector_length": vector_length, "max_bound": max_bounded_length},
            formula="vector::length(v) <= MAX_ITERATIONS",
            defensive_remediation="assert!(vector::length(&v) <= MAX_LOOP_LIMIT, E_EXCESSIVE_LENGTH);",
        )

    @staticmethod
    def verify_m24_oracle_confidence_spread_cap(
        confidence_interval: float,
        price_value: float,
        max_spread_pct: float = 0.02,
    ) -> MathModelVerdict:
        """Modell M24: Pyth Oracle Confidence Spread Bound."""
        spread_pct = confidence_interval / price_value if price_value > 0 else 1.0
        defect = spread_pct > max_spread_pct
        return MathModelVerdict(
            model_id="M24",
            model_name="Oracle Confidence Interval Spread Ratio Cap",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"spread_pct": spread_pct, "max_allowed": max_spread_pct},
            formula="confidence / price <= MAX_SPREAD_RATIO",
            defensive_remediation="assert!(oracle.confidence * 100 <= oracle.price * 2, E_CONFIDENCE_TOO_WIDE);",
        )

    @staticmethod
    def verify_m25_cross_protocol_bad_debt_propagation(
        protocol_a_bad_debt: int,
        protocol_b_reserve_exposure: int,
    ) -> MathModelVerdict:
        """Modell M25: Cross-Protocol Bad Debt Cascade Limit."""
        defect = protocol_a_bad_debt > protocol_b_reserve_exposure
        return MathModelVerdict(
            model_id="M25",
            model_name="Cross-Protocol Systemic Insolvency Propagation Bound",
            is_valid_invariant=not defect,
            defect_detected=defect,
            evidence={"bad_debt_a": protocol_a_bad_debt, "reserve_b": protocol_b_reserve_exposure},
            formula="bad_debt_A <= reserve_buffer_B",
            defensive_remediation="assert!(bad_debt <= secondary_reserve_buffer, E_SYSTEMIC_CASCADE);",
        )
