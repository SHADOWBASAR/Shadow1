//! PARALLAX State-Fork Replay & Temporal Accumulation Engine (6 Hidden Patterns, 4 Zoom Levels).
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum HiddenAttackPattern {
    MicroDrain,
    StatePriming,
    SplitExecution,
    CrossProtocolFeedback,
    UpgradeRegression,
    InsiderLikePattern,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum TemporalZoomWindow {
    IntraPtb,
    ShortTermCheckpoints,
    MediumTermEpochs,
    CrossVersionUpgrade,
}

pub fn compute_net_accumulation(delta_value: f64, gas_cost: f64, legitimate_fee: f64) -> f64 {
    delta_value - gas_cost - legitimate_fee
}
