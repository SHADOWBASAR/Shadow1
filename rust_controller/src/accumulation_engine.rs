//! Temporal Accumulation Engine for Multi-Step & Hidden DeFi Exploit Detection.
//!
//! Tracks:
//! - 6 Hidden Attack Patterns: Micro-Drain, State Priming, Split Execution, Cross-Protocol Feedback, Upgrade Regression, Insider-Like
//! - 4 Temporal Zoom Levels: Intra-PTB (1024 commands), Short-Term (1-10 checkpoints), Medium-Term (Epochs), Cross-Version Upgrade
//! - Net Extraction Formula: Δaccum = Σ(ΔValue_k - GasCost_k - LegitimateFee_k)

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash)]
pub enum HiddenAttackPattern {
    MicroDrain,
    StatePriming,
    SplitExecution,
    CrossProtocolFeedback,
    UpgradeRegression,
    InsiderLike,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum TemporalZoomLevel {
    IntraPtb,
    ShortTermCheckpoints,
    MediumTermEpochs,
    CrossVersionUpgrade,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AccumulationTracker {
    pub zoom_level: TemporalZoomLevel,
    pub window_id: String,
    pub delta_value_mist: i64,
    pub gas_cost_mist: i64,
    pub legitimate_fee_mist: i64,
    pub rounding_remainder_sum: i64,
    pub cumulative_share_drift: f64,
    pub detected_patterns: Vec<HiddenAttackPattern>,
}

impl AccumulationTracker {
    pub fn new(zoom_level: TemporalZoomLevel, window_id: impl Into<String>) -> Self {
        Self {
            zoom_level,
            window_id: window_id.into(),
            delta_value_mist: 0,
            gas_cost_mist: 0,
            legitimate_fee_mist: 0,
            rounding_remainder_sum: 0,
            cumulative_share_drift: 0.0,
            detected_patterns: Vec::new(),
        }
    }

    /// Net anomalous value extraction: Δaccum = Σ(ΔValue_k - GasCost_k - LegitimateFee_k).
    pub fn net_accumulated_extraction_mist(&self) -> i64 {
        self.delta_value_mist - self.gas_cost_mist - self.legitimate_fee_mist
    }

    pub fn record_step(&mut self, delta_v: i64, gas: i64, fee: i64, rounding_dust: i64) {
        self.delta_value_mist += delta_v;
        self.gas_cost_mist += gas;
        self.legitimate_fee_mist += fee;
        self.rounding_remainder_sum += rounding_dust;

        if self.rounding_remainder_sum > 100_000 && self.net_accumulated_extraction_mist() > 0 {
            if !self.detected_patterns.contains(&HiddenAttackPattern::MicroDrain) {
                self.detected_patterns.push(HiddenAttackPattern::MicroDrain);
            }
        }
    }

    /// Muster 2: StatePriming - Biases pool reserve before real exploit within 1-10 checkpoints.
    pub fn record_state_priming(&mut self, checkpoint_delta: u64, ratio_shift: f64, subsequent_leverage: f64) {
        if checkpoint_delta >= 1 && checkpoint_delta <= 10 && ratio_shift.abs() < 0.05 && subsequent_leverage > 2.0 {
            if !self.detected_patterns.contains(&HiddenAttackPattern::StatePriming) {
                self.detected_patterns.push(HiddenAttackPattern::StatePriming);
            }
        }
    }

    /// Muster 3: SplitExecution - Multiple wallets depositing/withdrawing on same SharedObject within same epoch.
    pub fn record_split_execution(&mut self, distinct_wallets_count: usize, _shared_object_id: &str) {
        if distinct_wallets_count >= 2 && self.net_accumulated_extraction_mist() > 0 {
            if !self.detected_patterns.contains(&HiddenAttackPattern::SplitExecution) {
                self.detected_patterns.push(HiddenAttackPattern::SplitExecution);
            }
        }
    }

    /// Muster 4: CrossProtocolFeedback - Price shift in DEX triggers delayed liquidation in Lending pool.
    pub fn record_cross_protocol_feedback(&mut self, dex_price_shift_bps: u64, oracle_lag_ms: u64, liquidation_triggered: bool) {
        if dex_price_shift_bps > 50 && oracle_lag_ms >= 5000 && liquidation_triggered {
            if !self.detected_patterns.contains(&HiddenAttackPattern::CrossProtocolFeedback) {
                self.detected_patterns.push(HiddenAttackPattern::CrossProtocolFeedback);
            }
        }
    }

    /// Muster 5: UpgradeRegression - Object with v_old struct layout passed into v_new function.
    pub fn record_upgrade_regression(&mut self, struct_version: &str, function_version: &str) {
        if struct_version != function_version && !struct_version.is_empty() && !function_version.is_empty() {
            if !self.detected_patterns.contains(&HiddenAttackPattern::UpgradeRegression) {
                self.detected_patterns.push(HiddenAttackPattern::UpgradeRegression);
            }
        }
    }

    /// Muster 6: InsiderLike - Statistical extraction anomaly vs normal arbitrage null-hypothesis.
    pub fn record_insider_like(&mut self, expected_arb_yield_mist: i64, actual_extracted_mist: i64) {
        if actual_extracted_mist > expected_arb_yield_mist * 3 && actual_extracted_mist > 500_000_000 {
            if !self.detected_patterns.contains(&HiddenAttackPattern::InsiderLike) {
                self.detected_patterns.push(HiddenAttackPattern::InsiderLike);
            }
        }
    }
}

/// All 10 Canonical Accumulation Metrics (`doc_07` Section 5.4).
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct TenAccumulationMetrics {
    pub cumulative_value_delta: i64,
    pub cumulative_reserve_delta: i64,
    pub cumulative_share_drift: f64,
    pub cumulative_debt_drift: f64,
    pub oracle_age_and_deviation: f64,
    pub rounding_remainder_sum: i64,
    pub unique_state_transitions: u32,
    pub version_mix: u32,
    pub cross_protocol_path_count: u32,
    pub reproducibility_score: f64,
}

/// The 6 Dedicated Temporal Accumulation Stores (`doc_06` & `doc_07`):
/// 1. `intra_ptb_store` (Atomic PTB command sequences up to 1,024 commands)
/// 2. `short_checkpoint_store` (1–10 checkpoints: Oracle lag & TWAP priming)
/// 3. `medium_drift_store` (Multi-checkpoint micro-drain rounding & dust accumulation)
/// 4. `cross_version_store` (Package upgrade `v_old` vs `v_new` object migration drift)
/// 5. `cross_integration_store` (Multi-protocol feedback loop Cetus <-> NAVI <-> DeepBook)
/// 6. `epoch_boundary_store` (Epoch transition staking/rebate/liquidation cascades)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TemporalAccumulationStoreCluster {
    pub intra_ptb_store: AccumulationTracker,
    pub short_checkpoint_store: AccumulationTracker,
    pub medium_drift_store: AccumulationTracker,
    pub cross_version_store: AccumulationTracker,
    pub cross_integration_store: AccumulationTracker,
    pub epoch_boundary_store: AccumulationTracker,
    pub metrics_10d: TenAccumulationMetrics,
}

impl Default for TemporalAccumulationStoreCluster {
    fn default() -> Self {
        Self::new()
    }
}

impl TemporalAccumulationStoreCluster {
    pub fn new() -> Self {
        Self {
            intra_ptb_store: AccumulationTracker::new(
                TemporalZoomLevel::IntraPtb,
                "STORE_1_INTRA_PTB",
            ),
            short_checkpoint_store: AccumulationTracker::new(
                TemporalZoomLevel::ShortTermCheckpoints,
                "STORE_2_SHORT_CHECKPOINT",
            ),
            medium_drift_store: AccumulationTracker::new(
                TemporalZoomLevel::MediumTermEpochs,
                "STORE_3_MEDIUM_DRIFT",
            ),
            cross_version_store: AccumulationTracker::new(
                TemporalZoomLevel::CrossVersionUpgrade,
                "STORE_4_CROSS_VERSION",
            ),
            cross_integration_store: AccumulationTracker::new(
                TemporalZoomLevel::IntraPtb,
                "STORE_5_CROSS_INTEGRATION",
            ),
            epoch_boundary_store: AccumulationTracker::new(
                TemporalZoomLevel::MediumTermEpochs,
                "STORE_6_EPOCH_BOUNDARY",
            ),
            metrics_10d: TenAccumulationMetrics {
                reproducibility_score: 1.0,
                ..Default::default()
            },
        }
    }

    pub fn active_store_count(&self) -> usize {
        6
    }
}

