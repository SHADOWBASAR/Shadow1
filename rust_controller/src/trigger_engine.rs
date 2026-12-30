//! Trigger Engine: The 10 Deterministic Campaign Triggers.
//!
//! Implements Section 22 / PDF 1 (pp. 7-8) trigger specifications:
//! 1. DeploymentTrigger
//! 2. PackageDiffTrigger
//! 3. ProtocolIntegrationTrigger
//! 4. InvariantNearViolationTrigger (I_drift >= 0.90)
//! 5. NoveltyTrigger (Delta C_edge > 0 or Delta S_novel > 0)
//! 6. ContradictionTrigger (Backend contradiction resolution)
//! 7. FrameworkHealthTrigger (Container watchdog: >120s Movy, >60s / >8GB Prover)
//! 8. StagnationTrigger (Anti-Loop Circuit Breaker >= 3 stagnant iterations)
//! 9. SearchGapTrigger (RequiresAssumptions -> Query Domain Knowledge)
//! 10. ReasoningEscalationTrigger (6-Field Argon Context Packet)

use crate::dual_graph::DualGraphState;
use serde::{Deserialize, Serialize};
use std::collections::HashSet;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum TriggerType {
    Deployment,
    PackageDiff,
    ProtocolIntegration,
    InvariantNearViolation,
    Novelty,
    Contradiction,
    FrameworkHealth,
    Stagnation,
    SearchGap,
    ReasoningEscalation,
    BigQueryAnomaly,
    CausalGraphExpansion,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TriggerEvent {
    pub trigger_type: TriggerType,
    pub target_package: String,
    pub target_module: Option<String>,
    pub payload_metric: f64,
    pub message: String,
    pub timestamp_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArgonEscalationContext {
    pub target_protocol: String,
    pub active_invariant: String,
    pub current_i_drift: f64,
    pub conflicting_tools: Vec<String>,
    pub assumptions_used: Vec<String>,
    pub minimal_ptb_summary: String,
}

pub struct TriggerEngine {
    pub observed_packages: HashSet<String>,
    pub package_digests: std::collections::HashMap<String, String>,
    pub shared_object_users: std::collections::HashMap<String, HashSet<String>>,
    pub max_fuzzing_duration_secs: u64,
    pub max_prover_duration_secs: u64,
}

impl Default for TriggerEngine {
    fn default() -> Self {
        Self {
            observed_packages: HashSet::new(),
            package_digests: std::collections::HashMap::new(),
            shared_object_users: std::collections::HashMap::new(),
            max_fuzzing_duration_secs: 120,
            max_prover_duration_secs: 60,
        }
    }
}

impl TriggerEngine {
    /// 1. DeploymentTrigger: New package with known target dependencies
    pub fn check_deployment(
        &mut self,
        package_id: &str,
        dependencies: &[String],
    ) -> Option<TriggerEvent> {
        let is_target_dep = dependencies.iter().any(|d| {
            d.contains("cetus")
                || d.contains("navi")
                || d.contains("pyth")
                || d.contains("deepbook")
        });
        if !self.observed_packages.contains(package_id) && is_target_dep {
            self.observed_packages.insert(package_id.to_string());
            Some(TriggerEvent {
                trigger_type: TriggerType::Deployment,
                target_package: package_id.to_string(),
                target_module: None,
                payload_metric: 1.0,
                message: format!(
                    "New deployment detected referencing target DeFi protocols: {}",
                    package_id
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 2. PackageDiffTrigger: Bytecode upgrade (v_old != v_new)
    pub fn check_package_diff(
        &mut self,
        package_id: &str,
        new_digest: &str,
        dual_graph: &mut DualGraphState,
    ) -> Option<TriggerEvent> {
        if let Some(old_digest) = self.package_digests.get(package_id) {
            if old_digest != new_digest {
                let stale_edges = dual_graph.apply_package_upgrade(package_id, new_digest);
                self.package_digests
                    .insert(package_id.to_string(), new_digest.to_string());
                return Some(TriggerEvent {
                    trigger_type: TriggerType::PackageDiff,
                    target_package: package_id.to_string(),
                    target_module: None,
                    payload_metric: stale_edges as f64,
                    message: format!(
                        "Package upgrade diff: {} stale edges invalidated for {}",
                        stale_edges, package_id
                    ),
                    timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
                });
            }
        } else {
            self.package_digests
                .insert(package_id.to_string(), new_digest.to_string());
        }
        None
    }

    /// 3. ProtocolIntegrationTrigger: SharedObject accessed by multiple protocols in a single PTB
    pub fn check_protocol_integration(
        &mut self,
        shared_obj_id: &str,
        protocol: &str,
    ) -> Option<TriggerEvent> {
        let protocols = self
            .shared_object_users
            .entry(shared_obj_id.to_string())
            .or_default();
        let was_empty = protocols.is_empty();
        protocols.insert(protocol.to_string());
        if !was_empty && protocols.len() > 1 {
            Some(TriggerEvent {
                trigger_type: TriggerType::ProtocolIntegration,
                target_package: protocol.to_string(),
                target_module: None,
                payload_metric: protocols.len() as f64,
                message: format!(
                    "Cross-protocol SharedObject contention on {}: {} protocols integrated",
                    shared_obj_id,
                    protocols.len()
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 4. InvariantNearViolationTrigger: I_drift >= 0.90 -> Handover immediately to Z3/cvc5
    pub fn check_near_violation(&self, package_id: &str, i_drift: f64) -> Option<TriggerEvent> {
        if i_drift >= 0.90 {
            Some(TriggerEvent {
                trigger_type: TriggerType::InvariantNearViolation,
                target_package: package_id.to_string(),
                target_module: None,
                payload_metric: i_drift,
                message: format!("Near-violation detected (I_drift = {:.4} >= 0.90); forwarding to Z3/cvc5 SMT solver", i_drift),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 5. NoveltyTrigger: Delta C_edge > 0 or Delta S_novel > 0
    pub fn check_novelty(
        &self,
        package_id: &str,
        delta_c_edge: usize,
        delta_s_novel: usize,
    ) -> Option<TriggerEvent> {
        if delta_c_edge > 0 || delta_s_novel > 0 {
            Some(TriggerEvent {
                trigger_type: TriggerType::Novelty,
                target_package: package_id.to_string(),
                target_module: None,
                payload_metric: (delta_c_edge + delta_s_novel) as f64,
                message: format!(
                    "Graph novelty detected: +{} edges, +{} novel states",
                    delta_c_edge, delta_s_novel
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 6. ContradictionTrigger: Two backends disagree
    pub fn check_contradiction(
        &self,
        package_id: &str,
        tool1: &str,
        verdict1: &str,
        tool2: &str,
        verdict2: &str,
    ) -> Option<TriggerEvent> {
        if verdict1 != verdict2 && !verdict1.is_empty() && !verdict2.is_empty() {
            Some(TriggerEvent {
                trigger_type: TriggerType::Contradiction,
                target_package: package_id.to_string(),
                target_module: None,
                payload_metric: 1.0,
                message: format!(
                    "Backend contradiction: {} ({}) vs {} ({})",
                    tool1, verdict1, tool2, verdict2
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 7. FrameworkHealthTrigger: bounded-run watchdog only.
    ///
    /// PKG-162 (Coordinator-Triage 2026-12-29): long-lived warm fuzz workers are
    /// EXEMPT — neither duration nor a high RSS value may flag or end them (a
    /// warm-RAM fuzz worker is the design, not an anomaly; only real
    /// AntiLoop/Sophia events recycle warm workers). The watchdog reports bounded
    /// runs only and its message is diagnostic: it never orders a kill.
    pub fn check_framework_health(
        &self,
        tool: &str,
        duration_secs: u64,
        memory_mb: u64,
        is_long_lived_warm: bool,
    ) -> Option<TriggerEvent> {
        if is_long_lived_warm {
            // Warm worker: age or RSS alone must never trigger anything.
            return None;
        }
        let is_movy_timeout =
            tool.to_lowercase().contains("movy") && duration_secs > self.max_fuzzing_duration_secs;
        let is_prover_timeout = tool.to_lowercase().contains("prover")
            && (duration_secs > self.max_prover_duration_secs || memory_mb > 8192);

        if is_movy_timeout || is_prover_timeout {
            Some(TriggerEvent {
                trigger_type: TriggerType::FrameworkHealth,
                target_package: tool.to_string(),
                target_module: None,
                payload_metric: duration_secs as f64,
                message: format!(
                    "Health watchdog (bounded run only): {} exceeded limit ({}s, {}MB) -> diagnostic only, no kill/isolation; long-lived warm workers are exempt",
                    tool, duration_secs, memory_mb
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 8. StagnationTrigger: Anti-Loop Circuit Breaker detects >= threshold unimproved iterations
    pub fn check_stagnation(
        &self,
        package_id: &str,
        unimproved_iters: usize,
        threshold: usize,
    ) -> Option<TriggerEvent> {
        if unimproved_iters >= threshold && threshold > 0 {
            Some(TriggerEvent {
                trigger_type: TriggerType::Stagnation,
                target_package: package_id.to_string(),
                target_module: None,
                payload_metric: unimproved_iters as f64,
                message: format!(
                    "Stagnation trigger: {} consecutive stagnant iterations (>= {}) -> UCB1 Bandit strategy switch",
                    unimproved_iters, threshold
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 8b. StagnationTrigger direct overload: evaluates unimproved iterations against threshold.
    pub fn check_stagnation_iters(
        &self,
        unimproved_iters: usize,
        threshold: usize,
    ) -> Option<TriggerEvent> {
        self.check_stagnation("active_campaign", unimproved_iters, threshold)
    }

    /// 9. SearchGapTrigger: Missing spec or doc references requiring external domain lookup
    pub fn check_search_gap(
        &self,
        package_id: &str,
        missing_spec_or_doc_refs: &[String],
    ) -> Option<TriggerEvent> {
        if !missing_spec_or_doc_refs.is_empty() {
            Some(TriggerEvent {
                trigger_type: TriggerType::SearchGap,
                target_package: package_id.to_string(),
                target_module: None,
                payload_metric: missing_spec_or_doc_refs.len() as f64,
                message: format!(
                    "SearchGap trigger: {} unresolved spec/doc references ({}) -> Gated Domain Knowledge lookup",
                    missing_spec_or_doc_refs.len(),
                    missing_spec_or_doc_refs.join(", ")
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 9b. SearchGapTrigger direct overload: evaluates missing spec/doc refs.
    pub fn check_search_gap_refs(
        &self,
        missing_spec_or_doc_refs: &[String],
    ) -> Option<TriggerEvent> {
        self.check_search_gap("active_campaign", missing_spec_or_doc_refs)
    }

    /// 10. ReasoningEscalationTrigger: Assembles the legacy escalation context for Argon
    pub fn build_argon_escalation(
        &self,
        protocol: &str,
        invariant: &str,
        i_drift: f64,
        tools: Vec<String>,
        assumptions: Vec<String>,
        ptb_summary: &str,
    ) -> ArgonEscalationContext {
        ArgonEscalationContext {
            target_protocol: protocol.to_string(),
            active_invariant: invariant.to_string(),
            current_i_drift: i_drift,
            conflicting_tools: tools,
            assumptions_used: assumptions,
            minimal_ptb_summary: ptb_summary.to_string(),
        }
    }

    /// Builder for the canonical 6-Field MinimalAiContextPacket (< 1,500 tokens)
    /// Fields:
    /// 1. task_type
    /// 2. target_slice_ast
    /// 3. relevant_graph_neighborhood
    /// 4. candidate_property_spec
    /// 5. sophia_trajectory_and_negative_cache
    /// 6. strict_output_schema
    pub fn build_minimal_ai_context_packet(
        &self,
        task_type: impl Into<String>,
        target_slice_ast: impl Into<String>,
        relevant_graph_neighborhood: Vec<String>,
        candidate_property_spec: Option<crate::property_spec::PropertySpec>,
        sophia_trajectory_and_negative_cache: Vec<String>,
        strict_output_schema: impl Into<String>,
    ) -> crate::search_planner::MinimalAiContextPacket {
        crate::search_planner::MinimalAiContextPacket {
            task_type: task_type.into(),
            target_slice_ast: target_slice_ast.into(),
            relevant_graph_neighborhood,
            candidate_property_spec,
            sophia_trajectory_and_negative_cache,
            strict_output_schema: strict_output_schema.into(),
        }
    }

    /// 11. BigQueryAnomalyTrigger (T11): AI.DETECT_ANOMALIES (TimesFM 2.5) + Continuous Query detects drift >= 0.95
    pub fn check_bigquery_anomaly(
        &self,
        protocol_name: &str,
        pool_id: &str,
        anomaly_prob: f64,
    ) -> Option<TriggerEvent> {
        if anomaly_prob >= 0.95 {
            Some(TriggerEvent {
                trigger_type: TriggerType::BigQueryAnomaly,
                target_package: protocol_name.to_string(),
                target_module: Some(pool_id.to_string()),
                payload_metric: anomaly_prob,
                message: format!(
                    "BigQuery AI.DETECT_ANOMALIES (TimesFM 2.5) probability {:.4} >= 0.95 on {}::{} -> Triggering 1,024-PTB PARALLAX Micro-Drain test",
                    anomaly_prob, protocol_name, pool_id
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// 12. CausalGraphExpansionTrigger (T12): Producer defect reaches VIOLATION_CANDIDATE -> Auto-expand Propagator -> Monetizer via StateObjectNode
    pub fn check_causal_graph_expansion(
        &self,
        producer_fn: &str,
        propagator_fn: &str,
        monetizer_fn: &str,
        auto_priority_score: f64,
    ) -> Option<TriggerEvent> {
        if !producer_fn.is_empty()
            && !propagator_fn.is_empty()
            && !monetizer_fn.is_empty()
            && auto_priority_score > 0.0
        {
            Some(TriggerEvent {
                trigger_type: TriggerType::CausalGraphExpansion,
                target_package: format!("{}->{}->{}", producer_fn, propagator_fn, monetizer_fn),
                target_module: Some(producer_fn.to_string()),
                payload_metric: auto_priority_score,
                message: format!(
                    "CausalGraphExpansionTrigger (T12): Auto-combo {} -> {} -> {} queued (score {:.4})",
                    producer_fn, propagator_fn, monetizer_fn, auto_priority_score
                ),
                timestamp_ms: chrono::Utc::now().timestamp_millis() as u64,
            })
        } else {
            None
        }
    }

    /// Deterministically builds an automatic `E1 -> E2` disjoint second-family corroboration and
    /// coupled `:9005` Patched-Negative-Control dispatch plan for any genuine `E1` hit (`#91`).
    #[allow(clippy::too_many_arguments)]
    pub fn build_e1_to_e2_disjoint_dispatch_plan(
        &self,
        primary_arm: crate::scheduler::ToolArm,
        target_protocol: &str,
        target_module: &str,
        target_function: &str,
        package_digest: &str,
        has_grounded_smt: bool,
        has_companion_spec: bool,
        has_live_fork: bool,
        partner_protocols: Vec<String>,
    ) -> DisjointE2DispatchPlan {
        use crate::framework_adapters::UnifiedFrameworkController;
        use crate::scheduler::ToolArm;

        let candidates: Vec<ToolArm> = match primary_arm {
            ToolArm::MovyFuzzer | ToolArm::MovyConcolic | ToolArm::ParallaxForkReplay => {
                let mut v = Vec::new();
                if has_grounded_smt {
                    v.push(ToolArm::Z3Cvc5Smt);
                }
                if has_companion_spec {
                    v.push(ToolArm::SuiMoveProver);
                }
                v.push(ToolArm::SkryDatalog);
                v.push(ToolArm::Knowdit);
                v
            }
            ToolArm::Z3Cvc5Smt | ToolArm::SuiMoveProver | ToolArm::CertoraCvlm => {
                let mut v = Vec::new();
                if has_live_fork {
                    v.push(ToolArm::ParallaxForkReplay);
                }
                v.push(ToolArm::MovyFuzzer);
                v.push(ToolArm::MovyConcolic);
                v
            }
            _ => {
                let mut v = Vec::new();
                if has_grounded_smt {
                    v.push(ToolArm::Z3Cvc5Smt);
                }
                if has_companion_spec {
                    v.push(ToolArm::SuiMoveProver);
                }
                if has_live_fork {
                    v.push(ToolArm::ParallaxForkReplay);
                }
                v.push(ToolArm::MovyFuzzer);
                v
            }
        };

        let secondary_arm = candidates
            .into_iter()
            .find(|cand| {
                UnifiedFrameworkController::are_disjoint_solver_families(primary_arm, *cand)
            })
            .unwrap_or(ToolArm::MovyFuzzer);
        let families_strictly_disjoint =
            UnifiedFrameworkController::are_disjoint_solver_families(primary_arm, secondary_arm);

        DisjointE2DispatchPlan {
            target_protocol: target_protocol.to_string(),
            target_module: target_module.to_string(),
            target_function: target_function.to_string(),
            package_digest: package_digest.to_string(),
            primary_arm,
            secondary_arm,
            primary_family: primary_arm.capability_profile().solver_family.to_string(),
            secondary_family: secondary_arm.capability_profile().solver_family.to_string(),
            families_strictly_disjoint,
            require_patched_negative_control: true,
            patched_control_rpc: std::env::var("SHADOW_PATCHED_FORK_URL")
                .unwrap_or_else(|_| "http://127.0.0.1:9006".to_string()),
            partner_protocols,
        }
    }
}

/// Automatic `E1 -> E2` disjoint second-family verifier + coupled `:9005` Patched-Negative-Control plan.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct DisjointE2DispatchPlan {
    pub target_protocol: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub primary_arm: crate::scheduler::ToolArm,
    pub secondary_arm: crate::scheduler::ToolArm,
    pub primary_family: String,
    pub secondary_family: String,
    pub families_strictly_disjoint: bool,
    pub require_patched_negative_control: bool,
    pub patched_control_rpc: String,
    pub partner_protocols: Vec<String>,
}

impl DisjointE2DispatchPlan {
    /// Builds the initial `PENDING` `E1` validation queue job for this dispatch plan.
    /// Gate-B honesty invariant: `witness_families_mask` MUST contain ONLY the already-executed
    /// `primary_family_bit` (`count_ones() == 1`); the disjoint secondary family bit may only be
    /// OR'd AFTER `secondary_arm` actually executes and confirms a witness.
    #[allow(clippy::too_many_arguments)]
    pub fn to_initial_e1_validation_job(
        &self,
        job_id: String,
        property_id: String,
        checkpoint: u64,
        primary_tool_canon: &str,
        primary_family_canon: &str,
        primary_family_bit: u64,
    ) -> crate::storage_router::IpcValidationJobInput {
        crate::storage_router::IpcValidationJobInput {
            job_id,
            property_id,
            target_protocol: self.target_protocol.clone(),
            target_module: self.target_module.clone(),
            target_function: self.target_function.clone(),
            package_digest: self.package_digest.clone(),
            checkpoint,
            primary_tool: primary_tool_canon.to_string(),
            primary_family: primary_family_canon.to_string(),
            witness_families_mask: primary_family_bit,
            non_vacuous_verified: false,
            net_delta_usd: 0.0,
            bayes_confidence: 0.0,
        }
    }
}

#[cfg(test)]
mod pkg162_pret8_tests {
    use super::*;

    #[test]
    fn pkg162_trigger_warm_worker_never_flagged_by_age_or_rss() {
        let engine = TriggerEngine::default();
        // A 24h warm fuzz worker with 45 GiB RSS is the DESIGN, not an anomaly:
        // age/RSS alone must never produce a health event for it.
        assert!(engine
            .check_framework_health("movy sui fuzz", 86_400, 45_000, true)
            .is_none());
        assert!(engine
            .check_framework_health("movy sui fuzz", 600, 35_000, true)
            .is_none());
    }

    #[test]
    fn pkg162_trigger_bounded_run_still_reports_diagnostic_only() {
        let engine = TriggerEngine::default();
        let event = engine
            .check_framework_health("movy sui fuzz", 130, 512, false)
            .expect("bounded over-limit movy run must report");
        assert_eq!(event.trigger_type, TriggerType::FrameworkHealth);
        assert!(event.message.contains("diagnostic only"));
        assert!(!event.message.contains("Cgroup kill"));
        assert!(engine
            .check_framework_health("movy sui fuzz", 60, 512, false)
            .is_none());
        let prover_event = engine
            .check_framework_health("sui-prover", 61, 128, false)
            .expect("bounded over-limit prover run must report");
        assert!(prover_event.message.contains("diagnostic only"));
    }
}
