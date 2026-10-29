//! Self-Healing Maintenance Agent Module: Isolated Adapter Repair & Upgrade STALE Cascade Handler.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MaintenanceRepairAction {
    pub target_adapter: String,
    pub issue_detected: String,
    pub patch_applied: String,
    pub regression_test_passed: bool,
}
