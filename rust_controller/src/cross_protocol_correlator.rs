//! Rolling Cross-Protocol Correlator (bounded 16-iteration window).
//!
//! Stores real `ParallaxReplayReport`s, real `ProverVerificationReport`s, typed
//! `AutoComboCandidate`s, and static/taint warnings keyed by `(checkpoint, protocol)`.
//!
//! Enforces `AGENTS.md §4.3`:
//! - Single-protocol missions remain first-class (no forced triplet requirement).
//! - Partner protocols are resolved strictly via shared `StateObjectNode` overlap or
//!   `SearchPlanner::is_cross_protocol_link`.
//! - Explicitly separates `knowledge_correlation` from `executed_cross_protocol_ptb`
//!   (true ONLY when an actual cross-protocol PTB with `Result` object handoff executed).

use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::collections::{HashSet, VecDeque};

use crate::dual_graph::AutoComboCandidate;
use crate::multi_protocol_aggregator::{
    MultiProtocolAggregator, MultiProtocolSynthesisReport, RawFrameworkInputs,
};
use crate::parallax_fork::ParallaxReplayReport;
use crate::prover_smt::ProverVerificationReport;
use crate::search_planner::SearchPlanner;

/// Maximum bounded window size across recent daemon iterations.
pub const MAX_ROLLING_WINDOW_SIZE: usize = 16;

/// One observed execution slice recorded in the rolling window.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CorrelationSlice {
    pub checkpoint: u64,
    pub protocol: String,
    pub module_id: String,
    pub parallax_report: Option<ParallaxReplayReport>,
    pub prover_report: Option<ProverVerificationReport>,
    pub static_taint_warnings: Vec<String>,
    pub shared_objects: Vec<String>,
    pub executed_cross_protocol_ptb: bool,
    pub recorded_at_utc: String,
}

/// Output of rolling cross-protocol correlation for an anchor mission.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CrossProtocolCorrelationSummary {
    pub anchor_protocol: String,
    pub partner_protocols: Vec<String>,
    /// True when multiple distinct protocols were correlated via shared objects or topology links.
    pub knowledge_correlation: bool,
    /// True ONLY when an actual cross-protocol PTB sequence executed with object handoff.
    pub executed_cross_protocol_ptb: bool,
    pub synthesis_report: MultiProtocolSynthesisReport,
    pub matched_auto_combos: Vec<AutoComboCandidate>,
    pub window_slices_used: usize,
    pub prover_report_passed: bool,
}

/// Bounded rolling window correlating recent `ParallaxReplayReport`s, `ProverVerificationReport`s,
/// `AutoComboCandidate`s, and static/taint warnings across protocols and checkpoints.
#[derive(Debug, Clone)]
pub struct RollingCrossProtocolWindow {
    capacity: usize,
    slices: VecDeque<CorrelationSlice>,
    auto_combos: Vec<AutoComboCandidate>,
}

impl Default for RollingCrossProtocolWindow {
    fn default() -> Self {
        Self::new(MAX_ROLLING_WINDOW_SIZE)
    }
}

impl RollingCrossProtocolWindow {
    pub fn new(capacity: usize) -> Self {
        Self {
            capacity: capacity.clamp(1, 64),
            slices: VecDeque::new(),
            auto_combos: Vec::new(),
        }
    }

    pub fn len(&self) -> usize {
        self.slices.len()
    }

    pub fn is_empty(&self) -> bool {
        self.slices.is_empty()
    }

    pub fn slices(&self) -> &VecDeque<CorrelationSlice> {
        &self.slices
    }

    pub fn auto_combos(&self) -> &[AutoComboCandidate] {
        &self.auto_combos
    }

    pub fn set_auto_combos(&mut self, combos: Vec<AutoComboCandidate>) {
        self.auto_combos = combos;
    }

    /// Records or updates a slice keyed by `(checkpoint, protocol)`, keeping total entries bounded.
    pub fn record_slice(&mut self, mut slice: CorrelationSlice) {
        if slice.recorded_at_utc.is_empty() {
            slice.recorded_at_utc = Utc::now().to_rfc3339();
        }
        // Replace existing entry for exact same `(checkpoint, protocol, module_id)` if present
        if let Some(pos) = self.slices.iter().position(|existing| {
            existing.checkpoint == slice.checkpoint
                && existing.protocol.eq_ignore_ascii_case(&slice.protocol)
                && existing.module_id == slice.module_id
        }) {
            self.slices.remove(pos);
        }
        self.slices.push_back(slice);
        while self.slices.len() > self.capacity {
            self.slices.pop_front();
        }
    }

    /// Resolves linked partner protocols in the rolling window strictly via shared
    /// `StateObjectNode` overlap or `SearchPlanner::is_cross_protocol_link`.
    pub fn resolve_partner_protocols(
        &self,
        anchor_protocol: &str,
        anchor_shared_objects: &[String],
    ) -> Vec<String> {
        let anchor_objs: HashSet<String> = anchor_shared_objects
            .iter()
            .map(|o| o.trim().to_ascii_lowercase())
            .filter(|o| !o.is_empty())
            .collect();
        let mut partners = Vec::new();
        for slice in &self.slices {
            if slice.protocol.eq_ignore_ascii_case(anchor_protocol) {
                continue;
            }
            let shares_state_object = !anchor_objs.is_empty()
                && slice
                    .shared_objects
                    .iter()
                    .any(|o| anchor_objs.contains(&o.trim().to_ascii_lowercase()));
            let linked_topology =
                SearchPlanner::is_cross_protocol_link(anchor_protocol, &slice.protocol);
            if (shares_state_object || linked_topology)
                && !partners
                    .iter()
                    .any(|p: &String| p.eq_ignore_ascii_case(&slice.protocol))
            {
                partners.push(slice.protocol.clone());
            }
        }
        partners
    }

    /// Correlates all relevant slices for `(checkpoint, anchor_protocol)` (single-protocol first-class,
    /// plus linked partner slices at the same checkpoint when present), feeding non-`None`
    /// `ProverVerificationReport` and merged `ParallaxReplayReport` into `MultiProtocolAggregator::synthesize`.
    pub fn correlate_for_anchor(
        &self,
        checkpoint: u64,
        anchor_protocol: &str,
        anchor_shared_objects: &[String],
    ) -> CrossProtocolCorrelationSummary {
        let partner_protocols =
            self.resolve_partner_protocols(anchor_protocol, anchor_shared_objects);
        let mut relevant_slices: Vec<&CorrelationSlice> = Vec::new();
        for slice in &self.slices {
            let same_anchor = slice.protocol.eq_ignore_ascii_case(anchor_protocol);
            let is_partner = partner_protocols
                .iter()
                .any(|p| p.eq_ignore_ascii_case(&slice.protocol));
            let checkpoint_compatible =
                slice.checkpoint == checkpoint || checkpoint == 0 || slice.checkpoint == 0;
            if (same_anchor || is_partner) && checkpoint_compatible {
                relevant_slices.push(slice);
            }
        }

        // Merge real ParallaxReplayReport observations without fabricating missing extraction
        let mut merged_parallax: Option<ParallaxReplayReport> = None;
        for slice in &relevant_slices {
            if let Some(ref rep) = slice.parallax_report {
                match &mut merged_parallax {
                    None => {
                        merged_parallax = Some(rep.clone());
                    }
                    Some(acc) => {
                        for p in &rep.protocols_evaluated {
                            if !acc
                                .protocols_evaluated
                                .iter()
                                .any(|x| x.eq_ignore_ascii_case(p))
                            {
                                acc.protocols_evaluated.push(p.clone());
                            }
                        }
                        for o in &rep.oracles_evaluated {
                            if !acc
                                .oracles_evaluated
                                .iter()
                                .any(|x| x.eq_ignore_ascii_case(o))
                            {
                                acc.oracles_evaluated.push(o.clone());
                            }
                        }
                        acc.observations.extend(rep.observations.clone());
                        acc.reproduced_on_fork = acc.reproduced_on_fork || rep.reproduced_on_fork;
                        acc.total_anomalous_extraction_usd = acc
                            .total_anomalous_extraction_usd
                            .max(rep.total_anomalous_extraction_usd);
                    }
                }
            }
        }

        // Pick the most recent concrete ProverVerificationReport (preferring one with counterexample)
        let selected_prover: Option<ProverVerificationReport> = relevant_slices
            .iter()
            .rev()
            .filter_map(|s| s.prover_report.as_ref())
            .find(|p| p.counterexample_trace.is_some() || !p.verification_passed)
            .cloned()
            .or_else(|| {
                relevant_slices
                    .iter()
                    .rev()
                    .filter_map(|s| s.prover_report.as_ref())
                    .next()
                    .cloned()
            });

        let mut merged_warnings = Vec::new();
        let mut seen_warnings = HashSet::new();
        for slice in &relevant_slices {
            for w in &slice.static_taint_warnings {
                if seen_warnings.insert(w.clone()) {
                    merged_warnings.push(w.clone());
                }
            }
        }

        let executed_cross_protocol_ptb = relevant_slices
            .iter()
            .any(|s| s.executed_cross_protocol_ptb);

        let anchor_lc = anchor_protocol.to_ascii_lowercase();
        let matched_auto_combos: Vec<AutoComboCandidate> = self
            .auto_combos
            .iter()
            .filter(|c| {
                c.producer_id.to_ascii_lowercase().contains(&anchor_lc)
                    || c.propagator_id.to_ascii_lowercase().contains(&anchor_lc)
                    || c.monetizer_id.to_ascii_lowercase().contains(&anchor_lc)
                    || partner_protocols.iter().any(|p| {
                        let pl = p.to_ascii_lowercase();
                        c.producer_id.to_ascii_lowercase().contains(&pl)
                            || c.propagator_id.to_ascii_lowercase().contains(&pl)
                            || c.monetizer_id.to_ascii_lowercase().contains(&pl)
                    })
            })
            .cloned()
            .collect();

        let prover_report_passed = selected_prover.is_some();
        let synthesis_report = MultiProtocolAggregator::synthesize(&RawFrameworkInputs {
            parallax_report: merged_parallax,
            prover_report: selected_prover,
            static_taint_warnings: merged_warnings,
        });

        CrossProtocolCorrelationSummary {
            anchor_protocol: anchor_protocol.to_string(),
            knowledge_correlation: !partner_protocols.is_empty(),
            partner_protocols,
            executed_cross_protocol_ptb,
            synthesis_report,
            matched_auto_combos,
            window_slices_used: relevant_slices.len(),
            prover_report_passed,
        }
    }

    /// Combines rolling cross-protocol partner resolution with `TriggerEngine` to build an
    /// automatic `E1 -> E2` disjoint second-family verifier + coupled `:9005` Patched-Negative-Control
    /// dispatch plan for any genuine `E1` candidate (`#91`).
    #[allow(clippy::too_many_arguments)]
    pub fn plan_e1_corroboration_for_anchor(
        &self,
        trigger_engine: &crate::trigger_engine::TriggerEngine,
        primary_arm: crate::scheduler::ToolArm,
        anchor_protocol: &str,
        target_module: &str,
        target_function: &str,
        package_digest: &str,
        anchor_shared_objects: &[String],
        has_grounded_smt: bool,
        has_companion_spec: bool,
        has_live_fork: bool,
    ) -> crate::trigger_engine::DisjointE2DispatchPlan {
        let partners = self.resolve_partner_protocols(anchor_protocol, anchor_shared_objects);
        trigger_engine.build_e1_to_e2_disjoint_dispatch_plan(
            primary_arm,
            anchor_protocol,
            target_module,
            target_function,
            package_digest,
            has_grounded_smt,
            has_companion_spec,
            has_live_fork,
            partners,
        )
    }
}
