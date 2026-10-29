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
}

