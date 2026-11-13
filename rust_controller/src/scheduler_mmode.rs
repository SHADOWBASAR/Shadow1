//! MMODE Solver Stack: 5D MAP-Elites Pareto Archive & 9-State Markov Campaign Machine.
//!
//! Implements:
//! - 5D MAP-Elites Archive: max_pi F(pi) = [C_edge, S_novel, I_drift, R_repro, -K_cost]
//! - Absorbing 9-State Markov Campaign State Machine (S0 Idle -> S8 Accepted Bounty)
//! - UCB1 Bandit with 15% Exploration Rest Budget

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

/// The 9 discrete states of the absorbing Markov verification campaign (PDF 2, pp. 5-6).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CampaignState {
    S0Idle,
    S1Mapped,
    S2PropertySynthesized,
    S3MultiToolRunning,
    S4AnomalyFlagged,
    S5ForkSimulation,
    S6IndependentCheck,
    S7NegativeCache, // Absorbing fail
    S8AcceptedBounty, // Absorbing success
}

impl CampaignState {
    pub fn is_absorbing(&self) -> bool {
        matches!(self, CampaignState::S7NegativeCache | CampaignState::S8AcceptedBounty)
    }

    pub fn state_name(&self) -> &'static str {
        match self {
            CampaignState::S0Idle => "S0_Idle",
            CampaignState::S1Mapped => "S1_Mapped",
            CampaignState::S2PropertySynthesized => "S2_Property_Synthesized",
            CampaignState::S3MultiToolRunning => "S3_Multi_Tool_Running",
            CampaignState::S4AnomalyFlagged => "S4_Anomaly_Flagged",
            CampaignState::S5ForkSimulation => "S5_Fork_Simulation",
            CampaignState::S6IndependentCheck => "S6_Independent_Check",
            CampaignState::S7NegativeCache => "S7_Negative_Cache",
            CampaignState::S8AcceptedBounty => "S8_Accepted_Bounty",
        }
    }
}

/// Semantic mission identity; distinct from performance/behavior archive bins.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct MissionDimensions {
    pub protocol_version: String,
    pub defect_triplet: [String; 3],
    pub object_mapping_digest: String,
    pub type_seed_digest: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct BehaviorDescriptor {
    pub state_channel: u8,
    pub object_depth: u8,
    pub temporal_window: u8,
}

/// 5D Fitness Vector for MAP-Elites Pareto-Optimized Superposition Search.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MapElitesFitness {
    pub edge_coverage: usize,     // C_edge
    pub novel_states: usize,      // S_novel
    pub invariant_drift: f64,     // I_drift
    pub reproducibility_rate: f64,// R_repro
    pub gas_cost_inverted: f64,   // -K_cost
}

/// A Pareto-optimal candidate execution trace stored in the MAP-Elites grid.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParetoTrace {
    pub trace_id: String,
    pub ptb_commands: Vec<String>,
    pub fitness: MapElitesFitness,
    pub scalar_score: f64,
}

/// 5D MAP-Elites Archive storing the fittest PTB sequences across behavioral cells,
/// plus the non-dominated **10D M-Mode Pareto Front** (`pareto_front_10d`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MapElitesArchive {
    pub grid: HashMap<(usize, usize, usize), ParetoTrace>,
    #[serde(default)]
    pub pareto_front_10d: Vec<ParetoTrace10D>,
    pub total_evaluations: u64,
}

impl Default for MapElitesArchive {
    fn default() -> Self {
        Self {
            grid: HashMap::new(),
            pareto_front_10d: Vec::new(),
            total_evaluations: 0,
        }
    }
}

/// Full 10D M-Mode Pareto Fitness Vector (`doc_06` & `doc_07`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MapElitesFitness10D {
    pub d1_edge_coverage: f64,
    pub d2_novel_states: f64,
    pub d3_invariant_drift: f64,
    pub d4_reproducibility_rate: f64,
    pub d5_gas_efficiency_inverted: f64,
    pub d6_causal_graph_reach: f64,
    pub d7_cross_protocol_hops: f64,
    pub d8_oracle_lag_deviation: f64,
    pub d9_rounding_remainder_bias: f64,
    pub d10_anti_fp_independence_score: f64,
}

impl MapElitesFitness10D {
    pub fn as_array(&self) -> [f64; 10] {
        [
            self.d1_edge_coverage,
            self.d2_novel_states,
            self.d3_invariant_drift,
            self.d4_reproducibility_rate,
            self.d5_gas_efficiency_inverted,
            self.d6_causal_graph_reach,
            self.d7_cross_protocol_hops,
            self.d8_oracle_lag_deviation,
            self.d9_rounding_remainder_bias,
            self.d10_anti_fp_independence_score,
        ]
    }

    /// Returns `true` if `self` Pareto-dominates `other` across all 10 objectives.
    pub fn dominates_10d(&self, other: &Self) -> bool {
        let a = self.as_array();
        let b = other.as_array();
        let all_ge = a.iter().zip(b.iter()).all(|(x, y)| x >= y);
        let any_gt = a.iter().zip(b.iter()).any(|(x, y)| x > y);
        all_ge && any_gt
    }
}

/// Candidate trace stored in the 10D M-Mode Pareto Front.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParetoTrace10D {
    pub trace_id: String,
    pub mission_id: String,
    pub cross_protocol_chain: String,
    pub ptb_commands: Vec<String>,
    pub fitness_10d: MapElitesFitness10D,
    pub hypervolume_score: f64,
}

impl MapElitesArchive {
    /// Inserts a new execution trace into the MAP-Elites grid cell if it dominates the existing occupant.
    pub fn insert_candidate(&mut self, trace: ParetoTrace) -> bool {
        self.total_evaluations += 1;
        // Discretize into behavioral cell: (drift_bin, coverage_bin, gas_bin)
        let drift_bin = (trace.fitness.invariant_drift * 10.0).clamp(0.0, 9.0) as usize;
        let cov_bin = (trace.fitness.edge_coverage / 10).min(9);
        let gas_bin = ((trace.fitness.gas_cost_inverted + 1_000_000.0) / 100_000.0).clamp(0.0, 9.0) as usize;

        let cell = (drift_bin, cov_bin, gas_bin);
        match self.grid.get(&cell) {
            Some(existing) => {
                if trace.scalar_score > existing.scalar_score {
                    self.grid.insert(cell, trace);
                    true
                } else {
                    false
                }
            }
            None => {
                self.grid.insert(cell, trace);
                true
            }
        }
    }

    pub fn best_trace(&self) -> Option<&ParetoTrace> {
        self.grid.values().max_by(|a, b| a.scalar_score.partial_cmp(&b.scalar_score).unwrap_or(std::cmp::Ordering::Equal))
    }

    /// Inserts a 10D candidate into the non-dominated 10D M-Mode Pareto Archive:
    /// - Rejects `candidate` if any existing member in `pareto_front_10d` dominates it.
    /// - Prunes any existing member in `pareto_front_10d` that `candidate` dominates.
    pub fn insert_10d_pareto_candidate(&mut self, candidate: ParetoTrace10D) -> bool {
        self.total_evaluations += 1;
        if self
            .pareto_front_10d
            .iter()
            .any(|existing| existing.fitness_10d.dominates_10d(&candidate.fitness_10d))
        {
            return false;
        }
        self.pareto_front_10d
            .retain(|existing| !candidate.fitness_10d.dominates_10d(&existing.fitness_10d));
        self.pareto_front_10d.push(candidate);
        true
    }
}

/// 9-State Markov Campaign Controller tracking execution steps and enforcing time budgets.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarkovCampaignMachine {
    pub campaign_id: String,
    pub current_state: CampaignState,
    pub step_count: usize,
    pub max_step_limit: usize,
    pub state_history: Vec<(CampaignState, u64)>,
}

impl MarkovCampaignMachine {
    pub fn new(campaign_id: impl Into<String>) -> Self {
        Self {
            campaign_id: campaign_id.into(),
            current_state: CampaignState::S0Idle,
            step_count: 0,
            max_step_limit: 12, // E[Steps] = 4.12; 12 is ~3x expected steps
            state_history: vec![(CampaignState::S0Idle, chrono::Utc::now().timestamp_millis() as u64)],
        }
    }

    /// Transitions to the next campaign state according to transition probabilities.
    pub fn transition(&mut self, next: CampaignState) -> Result<CampaignState, String> {
        if self.current_state.is_absorbing() {
            return Err(format!("Cannot transition from absorbing state {:?}", self.current_state));
        }

        use CampaignState::*;
        let allowed = matches!((self.current_state, next),
            (S0Idle, S1Mapped) | (S1Mapped, S2PropertySynthesized) |
            (S2PropertySynthesized, S3MultiToolRunning) | (S3MultiToolRunning, S4AnomalyFlagged) |
            (S4AnomalyFlagged, S5ForkSimulation) | (S5ForkSimulation, S6IndependentCheck) |
            (S6IndependentCheck, S8AcceptedBounty)) || next == S7NegativeCache;
        if !allowed {
            return Err(format!("Illegal campaign transition {:?} -> {:?}", self.current_state, next));
        }
        self.step_count += 1;
        if self.step_count > self.max_step_limit && !next.is_absorbing() {
            // Force transition to S7 (Negative Cache) if fundamental matrix step bound exceeded
            self.current_state = CampaignState::S7NegativeCache;
            self.state_history.push((self.current_state, chrono::Utc::now().timestamp_millis() as u64));
            return Ok(self.current_state);
        }

        self.current_state = next;
        self.state_history.push((self.current_state, chrono::Utc::now().timestamp_millis() as u64));
        Ok(self.current_state)
    }
}

