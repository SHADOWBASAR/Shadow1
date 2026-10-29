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

