// Strangler-Fig submodule: public API is re-exported by storage_router/mod.rs.
use super::*;

/// Deterministic end-to-end closed-loop receipt emitted once per controller cycle (`PKG-68`)
/// linking mission selection (`target`, `invariant_id`, `leontief_prior`) -> execution
/// (`ucb_arm`, `verifier_family`) -> gate outcome (`verdict`, `patched_control`) -> `next_decision`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ClosedLoopCycleReceipt {
    pub run_id: String,
    pub target: String,
    pub invariant_id: String,
    pub leontief_prior: f64,
    pub ucb_arm: String,
    pub verifier_family: String,
    pub verdict: String,
    pub patched_control: String,
    pub next_decision: String,
    pub payload_sha256: String,
    pub recorded_at_ms: i64,
    #[serde(default)]
    pub generation_id: String,
    #[serde(default)]
    pub snapshot_sha256: String,
    #[serde(default)]
    pub checkpoint_seq: u64,
}

impl ClosedLoopCycleReceipt {
    /// Builds a deterministic receipt with `leontief_prior` clamped to `[0.0, 0.20]` and
    /// computes `payload_sha256` over the canonical 9-field payload.
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        run_id: impl Into<String>,
        target: impl Into<String>,
        invariant_id: impl Into<String>,
        leontief_prior: f64,
        ucb_arm: impl Into<String>,
        verifier_family: impl Into<String>,
        verdict: impl Into<String>,
        patched_control: impl Into<String>,
        next_decision: impl Into<String>,
        recorded_at_ms: i64,
    ) -> Self {
        let clamped_prior = if leontief_prior.is_finite() {
            leontief_prior.clamp(0.0, 0.20)
        } else {
            0.0
        };
        let norm_pc = match patched_control.into().trim().to_ascii_uppercase().as_str() {
            "ZERO_LOSS_PASS" => "ZERO_LOSS_PASS".to_string(),
            "REPRODUCED_FP" => "REPRODUCED_FP".to_string(),
            "ERROR" => "ERROR".to_string(),
            _ => "NOT_RUN".to_string(),
        };
        let mut rec = Self {
            run_id: run_id.into(),
            target: target.into(),
            invariant_id: invariant_id.into(),
            leontief_prior: clamped_prior,
            ucb_arm: ucb_arm.into(),
            verifier_family: verifier_family.into(),
            verdict: verdict.into(),
            patched_control: norm_pc,
            next_decision: next_decision.into(),
            payload_sha256: String::new(),
            recorded_at_ms,
            generation_id: String::new(),
            snapshot_sha256: String::new(),
            checkpoint_seq: 0,
        };
        rec.payload_sha256 = rec.compute_canonical_sha256();
        rec
    }

    /// Adds the exact prior-generation identity without changing the legacy 9-field payload hash.
    pub fn with_generation_identity(
        mut self,
        generation_id: impl Into<String>,
        snapshot_sha256: impl Into<String>,
        checkpoint_seq: u64,
    ) -> Self {
        self.generation_id = generation_id.into();
        self.snapshot_sha256 = snapshot_sha256.into();
        self.checkpoint_seq = checkpoint_seq;
        self
    }

    /// Computes the deterministic SHA-256 hex digest over the 9 canonical receipt fields.
    pub fn compute_canonical_sha256(&self) -> String {
        use sha2::{Digest, Sha256};
        let prior = if self.leontief_prior.is_finite() {
            self.leontief_prior.clamp(0.0, 0.20)
        } else {
            0.0
        };
        let canonical = format!(
            "{}|{}|{}|{:.8}|{}|{}|{}|{}|{}",
            self.run_id.trim(),
            self.target.trim(),
            self.invariant_id.trim(),
            prior,
            self.ucb_arm.trim(),
            self.verifier_family.trim(),
            self.verdict.trim(),
            self.patched_control.trim(),
            self.next_decision.trim(),
        );
        let mut hasher = Sha256::new();
        hasher.update(canonical.as_bytes());
        format!("{:x}", hasher.finalize())
    }

    /// Verifies that `payload_sha256` matches the canonical payload digest.
    pub fn verify_payload_sha256(&self) -> bool {
        !self.run_id.trim().is_empty()
            && self.payload_sha256.len() == 64
            && self.payload_sha256 == self.compute_canonical_sha256()
    }
}

impl StorageRouter {
    fn parse_closed_loop_receipt_row(r: &serde_json::Value) -> ClosedLoopCycleReceipt {
        ClosedLoopCycleReceipt {
            run_id: r
                .get("run_id")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            target: r
                .get("target")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            invariant_id: r
                .get("invariant_id")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            leontief_prior: r
                .get("leontief_prior")
                .and_then(|v| v.as_f64())
                .unwrap_or(0.0),
            ucb_arm: r
                .get("ucb_arm")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            verifier_family: r
                .get("verifier_family")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            verdict: r
                .get("verdict")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            patched_control: r
                .get("patched_control")
                .and_then(|v| v.as_str())
                .unwrap_or("NOT_RUN")
                .to_string(),
            next_decision: r
                .get("next_decision")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            payload_sha256: r
                .get("payload_sha256")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            recorded_at_ms: r
                .get("recorded_at_ms")
                .and_then(|v| v.as_i64())
                .unwrap_or(0),
            generation_id: r
                .get("generation_id")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            snapshot_sha256: r
                .get("snapshot_sha256")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string(),
            checkpoint_seq: r
                .get("checkpoint_seq")
                .and_then(|v| v.as_u64())
                .unwrap_or(0),
        }
    }

    fn ensure_closed_loop_generation_columns(&self) -> Result<(), String> {
        let rows = self.ipc_bus_query(
            "PRAGMA table_info(ipc_closed_loop_receipts)",
            serde_json::json!([]),
        )?;
        let existing: std::collections::HashSet<String> = rows
            .iter()
            .filter_map(|row| row.get("name").and_then(|v| v.as_str()).map(str::to_string))
            .collect();
        for (name, ddl) in [
            ("generation_id", "ALTER TABLE ipc_closed_loop_receipts ADD COLUMN generation_id TEXT NOT NULL DEFAULT ''"),
            ("snapshot_sha256", "ALTER TABLE ipc_closed_loop_receipts ADD COLUMN snapshot_sha256 TEXT NOT NULL DEFAULT ''"),
            ("checkpoint_seq", "ALTER TABLE ipc_closed_loop_receipts ADD COLUMN checkpoint_seq INTEGER NOT NULL DEFAULT 0"),
        ] {
            if !existing.contains(name) {
                self.ipc_bus_exec_immediate(ddl, serde_json::json!([]))?;
            }
        }
        Ok(())
    }

    /// Persists a deterministic `ClosedLoopCycleReceipt` into `ipc_closed_loop_receipts`
    /// (`shadow_ipc_bus.sqlite3` STRICT WAL) after validating `payload_sha256` (`PKG-68`).
    pub fn record_closed_loop_receipt(&self, rec: &ClosedLoopCycleReceipt) -> Result<(), String> {
        if !rec.verify_payload_sha256() {
            return Err(format!(
                "ClosedLoopCycleReceipt payload_sha256 mismatch for run_id '{}'",
                rec.run_id
            ));
        }
        let prior = if rec.leontief_prior.is_finite() {
            rec.leontief_prior.clamp(0.0, 0.20)
        } else {
            0.0
        };
        let now_ms = if rec.recorded_at_ms > 0 {
            rec.recorded_at_ms
        } else {
            chrono::Utc::now().timestamp_millis()
        };
        self.ensure_closed_loop_generation_columns()?;
        self.ipc_bus_exec_immediate(
            "INSERT OR REPLACE INTO ipc_closed_loop_receipts (
                run_id, target, invariant_id, leontief_prior, ucb_arm, verifier_family,
                verdict, patched_control, next_decision, payload_sha256, recorded_at_ms,
                generation_id, snapshot_sha256, checkpoint_seq
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            serde_json::json!([
                rec.run_id,
                rec.target,
                rec.invariant_id,
                prior,
                rec.ucb_arm,
                rec.verifier_family,
                rec.verdict,
                rec.patched_control,
                rec.next_decision,
                rec.payload_sha256,
                now_ms,
                rec.generation_id,
                rec.snapshot_sha256,
                rec.checkpoint_seq
            ]),
        )?;
        Ok(())
    }

    /// Fetches a persisted `ClosedLoopCycleReceipt` by deterministic `run_id`.
    pub fn get_closed_loop_receipt(
        &self,
        run_id: &str,
    ) -> Result<Option<ClosedLoopCycleReceipt>, String> {
        if run_id.trim().is_empty() || !self.effective_ipc_bus_db_path().exists() {
            return Ok(None);
        }
        let rows = self.ipc_bus_query(
            "SELECT run_id, target, invariant_id, leontief_prior, ucb_arm, verifier_family,
                    verdict, patched_control, next_decision, payload_sha256, recorded_at_ms,
                    generation_id, snapshot_sha256, checkpoint_seq
             FROM ipc_closed_loop_receipts
             WHERE run_id = ? LIMIT 1",
            serde_json::json!([run_id]),
        )?;
        Ok(rows.first().map(Self::parse_closed_loop_receipt_row))
    }

    /// Reads the most recent `limit` `ClosedLoopCycleReceipt` records for closed-loop steering.
    pub fn list_recent_closed_loop_receipts(
        &self,
        limit: usize,
    ) -> Result<Vec<ClosedLoopCycleReceipt>, String> {
        if !self.effective_ipc_bus_db_path().exists() {
            return Ok(Vec::new());
        }
        let rows = self.ipc_bus_query(
            "SELECT run_id, target, invariant_id, leontief_prior, ucb_arm, verifier_family,
                    verdict, patched_control, next_decision, payload_sha256, recorded_at_ms,
                    generation_id, snapshot_sha256, checkpoint_seq
             FROM ipc_closed_loop_receipts
             ORDER BY recorded_at_ms DESC LIMIT ?",
            serde_json::json!([limit.clamp(1, 64) as i64]),
        )?;
        Ok(rows
            .iter()
            .map(Self::parse_closed_loop_receipt_row)
            .collect())
    }
}
