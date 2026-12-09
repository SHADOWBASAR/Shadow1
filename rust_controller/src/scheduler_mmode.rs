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

impl MissionDimensions {
    pub fn new(
        protocol_sector: impl Into<String>,
        defect_triplet: [String; 3],
        shared_object_topology: impl Into<String>,
        type_arg_seed: impl Into<String>,
    ) -> Self {
        Self {
            protocol_version: protocol_sector.into(),
            defect_triplet,
            object_mapping_digest: shared_object_topology.into(),
            type_seed_digest: type_arg_seed.into(),
        }
    }

    /// Deterministically maps the 4 semantic mission dimensions onto a bounded
    /// 4th-axis behavioral grid bin (`0..16`) using FNV-1a 64-bit hashing.
    pub fn dimension_bin(&self) -> usize {
        const FNV_OFFSET: u64 = 0xcbf29ce484222325;
        const FNV_PRIME: u64 = 0x100000001b3;
        let mut h = FNV_OFFSET;
        for part in [
            self.protocol_version.as_str(),
            self.defect_triplet[0].as_str(),
            self.defect_triplet[1].as_str(),
            self.defect_triplet[2].as_str(),
            self.object_mapping_digest.as_str(),
            self.type_seed_digest.as_str(),
        ] {
            for b in part.as_bytes() {
                h ^= u64::from(*b);
                h = h.wrapping_mul(FNV_PRIME);
            }
            h ^= 0xff;
            h = h.wrapping_mul(FNV_PRIME);
        }
        (h % 16) as usize
    }
}

/// 4D MAP-Elites grid coordinate `(d0, d1, d2, d3)`.
pub type GridCell4D = (usize, usize, usize, usize);

/// Polymorphic lookup key for `MapElitesGrid4D`:
/// - `(usize, usize, usize, usize)` performs an exact 4D cell lookup.
/// - `(usize, usize, usize)` performs a backwards-compatible 3D slice projection
///   matching any 4D occupant with identical `(d0, d1, d2)`.
pub trait GridCellKey {
    fn contains_in(&self, cells: &HashMap<GridCell4D, ParetoTrace>) -> bool;
    fn get_in<'a>(&self, cells: &'a HashMap<GridCell4D, ParetoTrace>) -> Option<&'a ParetoTrace>;
}

impl GridCellKey for GridCell4D {
    fn contains_in(&self, cells: &HashMap<GridCell4D, ParetoTrace>) -> bool {
        cells.contains_key(self)
    }

    fn get_in<'a>(&self, cells: &'a HashMap<GridCell4D, ParetoTrace>) -> Option<&'a ParetoTrace> {
        cells.get(self)
    }
}

impl GridCellKey for (usize, usize, usize) {
    fn contains_in(&self, cells: &HashMap<GridCell4D, ParetoTrace>) -> bool {
        cells
            .keys()
            .any(|&(c0, c1, c2, _)| c0 == self.0 && c1 == self.1 && c2 == self.2)
    }

    fn get_in<'a>(&self, cells: &'a HashMap<GridCell4D, ParetoTrace>) -> Option<&'a ParetoTrace> {
        cells
            .iter()
            .filter(|(&(c0, c1, c2, _), _)| c0 == self.0 && c1 == self.1 && c2 == self.2)
            .map(|(_, tr)| tr)
            .max_by(|a, b| {
                a.scalar_score
                    .partial_cmp(&b.scalar_score)
                    .unwrap_or(std::cmp::Ordering::Equal)
            })
    }
}

/// Conversion trait allowing both native 4D tuples and legacy 3D tuples
/// to be inserted into `MapElitesGrid4D`.
pub trait IntoGridCell4D {
    fn into_grid_cell_4d(self) -> GridCell4D;
}

impl IntoGridCell4D for GridCell4D {
    fn into_grid_cell_4d(self) -> GridCell4D {
        self
    }
}

impl IntoGridCell4D for (usize, usize, usize) {
    fn into_grid_cell_4d(self) -> GridCell4D {
        (self.0, self.1, self.2, 0)
    }
}

/// True 4D-indexed MAP-Elites grid backed by `HashMap<(usize, usize, usize, usize), ParetoTrace>`
/// with backwards-compatible 3D lookup/insertion support (`GAP-M6`).
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(transparent)]
pub struct MapElitesGrid4D(pub HashMap<GridCell4D, ParetoTrace>);

impl MapElitesGrid4D {
    pub fn new() -> Self {
        Self(HashMap::new())
    }

    pub fn len(&self) -> usize {
        self.0.len()
    }

    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    pub fn contains_key<K: GridCellKey>(&self, key: &K) -> bool {
        key.contains_in(&self.0)
    }

    pub fn get<K: GridCellKey>(&self, key: &K) -> Option<&ParetoTrace> {
        key.get_in(&self.0)
    }

    pub fn insert<K: IntoGridCell4D>(
        &mut self,
        key: K,
        trace: ParetoTrace,
    ) -> Option<ParetoTrace> {
        self.0.insert(key.into_grid_cell_4d(), trace)
    }

    pub fn values(&self) -> std::collections::hash_map::Values<'_, GridCell4D, ParetoTrace> {
        self.0.values()
    }

    pub fn keys(&self) -> std::collections::hash_map::Keys<'_, GridCell4D, ParetoTrace> {
        self.0.keys()
    }

    pub fn iter(&self) -> std::collections::hash_map::Iter<'_, GridCell4D, ParetoTrace> {
        self.0.iter()
    }

    pub fn clear(&mut self) {
        self.0.clear();
    }

    pub fn as_map(&self) -> &HashMap<GridCell4D, ParetoTrace> {
        &self.0
    }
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

impl MapElitesFitness {
    pub fn dominates_5d(&self, other: &Self) -> bool {
        let ge = self.edge_coverage >= other.edge_coverage
            && self.novel_states >= other.novel_states
            && self.invariant_drift >= other.invariant_drift
            && self.reproducibility_rate >= other.reproducibility_rate
            && self.gas_cost_inverted >= other.gas_cost_inverted;
        let gt = self.edge_coverage > other.edge_coverage
            || self.novel_states > other.novel_states
            || self.invariant_drift > other.invariant_drift
            || self.reproducibility_rate > other.reproducibility_rate
            || self.gas_cost_inverted > other.gas_cost_inverted;
        ge && gt
    }
}

/// A Pareto-optimal candidate execution trace stored in the MAP-Elites grid.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParetoTrace {
    pub trace_id: String,
    pub ptb_commands: Vec<String>,
    pub fitness: MapElitesFitness,
    pub scalar_score: f64,
}

/// 5D MAP-Elites Archive storing the fittest PTB sequences across 4D behavioral cells
/// (`(usize, usize, usize, usize)`), plus the non-dominated **10D M-Mode Pareto Front**
/// (`pareto_front_10d`) and the 4D mission index `missions_4d`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MapElitesArchive {
    pub grid: MapElitesGrid4D,
    #[serde(default)]
    pub pareto_front_10d: Vec<ParetoTrace10D>,
    pub total_evaluations: u64,
    #[serde(default)]
    pub missions_4d: HashMap<MissionDimensions, Vec<ParetoTrace>>,
}

impl Default for MapElitesArchive {
    fn default() -> Self {
        Self {
            grid: MapElitesGrid4D::new(),
            pareto_front_10d: Vec::new(),
            total_evaluations: 0,
            missions_4d: HashMap::new(),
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
    /// Computes the canonical 4D grid cell `(state_channel, object_depth, temporal_window, mission_bin)`
    /// for a `(MissionDimensions, BehaviorDescriptor)` pair.
    pub fn cell_for_4d_mission(
        dims: &MissionDimensions,
        descriptor: BehaviorDescriptor,
    ) -> GridCell4D {
        (
            descriptor.state_channel as usize,
            descriptor.object_depth as usize,
            descriptor.temporal_window as usize,
            dims.dimension_bin(),
        )
    }

    /// Returns the occupant of an exact 4D behavioral cell `(d0, d1, d2, d3)`.
    pub fn get_4d_cell(&self, cell: GridCell4D) -> Option<&ParetoTrace> {
        self.grid.get(&cell)
    }

    /// Inserts a trace directly into an explicit 4D grid cell `(d0, d1, d2, d3)` if it
    /// dominates or outscores the current cell occupant.
    pub fn insert_candidate_4d(&mut self, cell: GridCell4D, trace: ParetoTrace) -> bool {
        self.total_evaluations += 1;
        match self.grid.get(&cell) {
            Some(existing) => {
                if trace.scalar_score > existing.scalar_score
                    || trace.fitness.dominates_5d(&existing.fitness)
                {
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

    /// Inserts a new execution trace into the 4D MAP-Elites grid cell
    /// `(drift_bin, coverage_bin, gas_bin, novelty_bin)` if it dominates or outscores
    /// the existing occupant.
    pub fn insert_candidate(&mut self, trace: ParetoTrace) -> bool {
        self.total_evaluations += 1;
        // Discretize into 4D behavioral cell: (drift_bin, coverage_bin, gas_bin, novelty_bin)
        let drift_bin = (trace.fitness.invariant_drift * 10.0).clamp(0.0, 9.0) as usize;
        let cov_bin = (trace.fitness.edge_coverage / 10).min(9);
        let gas_bin = ((trace.fitness.gas_cost_inverted + 1_000_000.0) / 100_000.0).clamp(0.0, 9.0) as usize;
        let novelty_bin = (trace.fitness.novel_states / 10).min(9);

        let cell: GridCell4D = (drift_bin, cov_bin, gas_bin, novelty_bin);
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

    /// Inserts a candidate trace into BOTH the 4D behavioral MAP-Elites grid
    /// `(state_channel, object_depth, temporal_window, dims.dimension_bin())`
    /// and the 4D mission index maintaining the 5D non-dominated Pareto frontier.
    pub fn insert_4d_mission(
        &mut self,
        dims: MissionDimensions,
        descriptor: BehaviorDescriptor,
        trace: ParetoTrace,
    ) -> bool {
        self.total_evaluations += 1;
        let cell = Self::cell_for_4d_mission(&dims, descriptor);
        let grid_improved = match self.grid.get(&cell) {
            Some(existing) => {
                if trace.scalar_score > existing.scalar_score
                    || trace.fitness.dominates_5d(&existing.fitness)
                {
                    self.grid.insert(cell, trace.clone());
                    true
                } else {
                    false
                }
            }
            None => {
                self.grid.insert(cell, trace.clone());
                true
            }
        };

        let frontier = self.missions_4d.entry(dims).or_default();
        if frontier.iter().any(|existing| existing.fitness.dominates_5d(&trace.fitness)) {
            return grid_improved;
        }
        frontier.retain(|existing| !trace.fitness.dominates_5d(&existing.fitness));
        frontier.push(trace);
        true
    }

    /// Returns the non-dominated Pareto frontier for a 4D mission bin.
    pub fn pareto_frontier_for_mission(&self, dims: &MissionDimensions) -> &[ParetoTrace] {
        self.missions_4d.get(dims).map(|v| v.as_slice()).unwrap_or(&[])
    }

    /// Serializes top-K 4D elites and summary counters for SQLite persistence.
    pub fn to_top_k_json(&self, k: usize) -> serde_json::Value {
        let mut grid_entries: Vec<(GridCell4D, &ParetoTrace)> =
            self.grid.iter().map(|(&cell, tr)| (cell, tr)).collect();
        grid_entries.sort_by(|a, b| {
            b.1.scalar_score
                .partial_cmp(&a.1.scalar_score)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        let top_grid: Vec<serde_json::Value> = grid_entries
            .into_iter()
            .take(k.max(1))
            .map(|(cell, tr)| {
                serde_json::json!({
                    "cell": [cell.0, cell.1, cell.2, cell.3],
                    "trace": tr,
                })
            })
            .collect();

        let mut front_10d = self.pareto_front_10d.clone();
        front_10d.sort_by(|a, b| {
            b.hypervolume_score
                .partial_cmp(&a.hypervolume_score)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        front_10d.truncate(k.max(1));

        let missions_4d_json: Vec<serde_json::Value> = self
            .missions_4d
            .iter()
            .take(k.max(1))
            .map(|(dims, traces)| {
                serde_json::json!({
                    "dims": dims,
                    "traces": traces,
                })
            })
            .collect();

        serde_json::json!({
            "schema_version": 2,
            "grid_dimensions": 4,
            "total_evaluations": self.total_evaluations,
            "top_grid_elites": top_grid,
            "pareto_front_10d": front_10d,
            "missions_4d": missions_4d_json,
        })
    }

    /// Restores a `MapElitesArchive` from a serialized top-K JSON snapshot.
    /// Supports both 4D (`schema_version >= 2`, `[c0, c1, c2, c3]`) and legacy 3D
    /// (`schema_version == 1`, `[c0, c1, c2]` -> `(c0, c1, c2, 0)`) snapshots.
    pub fn from_json(val: &serde_json::Value) -> Option<Self> {
        let obj = val.as_object()?;
        let mut archive = Self::default();
        archive.total_evaluations = obj
            .get("total_evaluations")
            .and_then(|v| v.as_u64())
            .unwrap_or(0);
        if let Some(arr) = obj.get("top_grid_elites").and_then(|v| v.as_array()) {
            for item in arr {
                let cell_arr = item.get("cell").and_then(|v| v.as_array());
                let trace_val = item.get("trace");
                if let (Some(ca), Some(tv)) = (cell_arr, trace_val) {
                    if ca.len() == 4 {
                        if let (Some(c0), Some(c1), Some(c2), Some(c3), Ok(tr)) = (
                            ca[0].as_u64(),
                            ca[1].as_u64(),
                            ca[2].as_u64(),
                            ca[3].as_u64(),
                            serde_json::from_value::<ParetoTrace>(tv.clone()),
                        ) {
                            archive
                                .grid
                                .insert((c0 as usize, c1 as usize, c2 as usize, c3 as usize), tr);
                        }
                    } else if ca.len() == 3 {
                        if let (Some(c0), Some(c1), Some(c2), Ok(tr)) = (
                            ca[0].as_u64(),
                            ca[1].as_u64(),
                            ca[2].as_u64(),
                            serde_json::from_value::<ParetoTrace>(tv.clone()),
                        ) {
                            archive
                                .grid
                                .insert((c0 as usize, c1 as usize, c2 as usize, 0usize), tr);
                        }
                    }
                }
            }
        }
        if let Some(m4d_arr) = obj.get("missions_4d").and_then(|v| v.as_array()) {
            for item in m4d_arr {
                if let (Some(dims_v), Some(traces_v)) = (item.get("dims"), item.get("traces")) {
                    if let (Ok(dims), Ok(traces)) = (
                        serde_json::from_value::<MissionDimensions>(dims_v.clone()),
                        serde_json::from_value::<Vec<ParetoTrace>>(traces_v.clone()),
                    ) {
                        archive.missions_4d.insert(dims, traces);
                    }
                }
            }
        }
        if let Some(front_val) = obj.get("pareto_front_10d") {
            if let Ok(front) = serde_json::from_value::<Vec<ParetoTrace10D>>(front_val.clone()) {
                archive.pareto_front_10d = front;
            }
        }
        Some(archive)
    }
}

/// Dirichlet-Prior Markov Policy over 9 states (7 transient S0..S6, 2 absorbing: 7=S7NegativeCache, 8=S8AcceptedBounty).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DirichletMarkovPolicy {
    pub counts: [[u64; 9]; 9],
    pub alpha: f64,
}

impl Default for DirichletMarkovPolicy {
    fn default() -> Self {
        Self::new(1.0)
    }
}

impl DirichletMarkovPolicy {
    pub fn new(alpha: f64) -> Self {
        Self {
            counts: [[0; 9]; 9],
            alpha,
        }
    }

    pub fn to_json(&self) -> serde_json::Value {
        serde_json::json!({
            "schema_version": 1,
            "alpha": self.alpha,
            "counts": self.counts,
        })
    }

    pub fn from_json(val: &serde_json::Value) -> Option<Self> {
        let obj = val.as_object()?;
        let alpha = obj
            .get("alpha")
            .and_then(|v| v.as_f64())
            .filter(|v| v.is_finite() && *v > 0.0)
            .unwrap_or(1.0);
        let counts: [[u64; 9]; 9] = serde_json::from_value(obj.get("counts")?.clone()).ok()?;
        Some(Self { counts, alpha })
    }

    /// Canonical legal transition prior weights from `docs/12` 9×9 absorbing Markov matrix `T`
    /// (zero probability on illegal jumps such as `S0 -> S8` or backward transitions).
    pub fn canonical_prior_weight(from_state: usize, to_state: usize) -> f64 {
        match (from_state, to_state) {
            (0, 1) => 1.00,
            (1, 2) => 0.65,
            (1, 7) => 0.35,
            (2, 3) => 0.88,
            (2, 7) => 0.12,
            (3, 4) => 0.20,
            (3, 7) => 0.80,
            (4, 5) => 0.91,
            (4, 7) => 0.09,
            (5, 6) => 0.85,
            (5, 7) => 0.15,
            (6, 8) => 0.84,
            (6, 7) => 0.16,
            (7, 7) => 1.00,
            (8, 8) => 1.00,
            _ => 0.0,
        }
    }

    pub fn is_legal_transition(from_state: usize, to_state: usize) -> bool {
        Self::canonical_prior_weight(from_state, to_state) > 0.0
    }

    pub fn record_transition(&mut self, from_state: usize, to_state: usize) {
        if from_state < 9 && to_state < 9 && Self::is_legal_transition(from_state, to_state) {
            self.counts[from_state][to_state] += 1;
        }
    }

    pub fn transition_matrix(&self) -> [[f64; 9]; 9] {
        let mut p = [[0.0f64; 9]; 9];
        let alpha_eff = if self.alpha.is_finite() && self.alpha > 0.0 {
            self.alpha
        } else {
            1.0
        };
        // Transient states 0..6: Dirichlet posterior strictly restricted to legal Q/R transitions
        for i in 0..7 {
            let mut row_sum = 0.0;
            for j in 0..9 {
                let prior = Self::canonical_prior_weight(i, j);
                if prior > 0.0 {
                    row_sum += self.counts[i][j] as f64 + alpha_eff * prior;
                }
            }
            if row_sum > 0.0 {
                for j in 0..9 {
                    let prior = Self::canonical_prior_weight(i, j);
                    if prior > 0.0 {
                        p[i][j] = (self.counts[i][j] as f64 + alpha_eff * prior) / row_sum;
                    }
                }
            }
        }
        // Absorbing state 7 (S7NegativeCache)
        p[7][7] = 1.0;
        // Absorbing state 8 (S8AcceptedBounty)
        p[8][8] = 1.0;
        p
    }

    /// Solves fundamental matrix N = (I - Q)^(-1) for the 7 transient states via 7x7 Gauss-Jordan elimination with partial pivoting.
    pub fn fundamental_matrix_n(&self) -> Option<[[f64; 7]; 7]> {
        let p = self.transition_matrix();
        let mut a = [[0.0f64; 14]; 7];
        for i in 0..7 {
            for j in 0..7 {
                let q_ij = p[i][j];
                a[i][j] = if i == j { 1.0 - q_ij } else { -q_ij };
            }
            a[i][7 + i] = 1.0;
        }

        for col in 0..7 {
            let mut max_val = a[col][col].abs();
            let mut max_row = col;
            for row in (col + 1)..7 {
                let val = a[row][col].abs();
                if val > max_val {
                    max_val = val;
                    max_row = row;
                }
            }

            if max_val < 1e-12 {
                return None; // Singular matrix
            }

            if max_row != col {
                a.swap(col, max_row);
            }

            let pivot = a[col][col];
            for j in 0..14 {
                a[col][j] /= pivot;
            }

            for row in 0..7 {
                if row != col {
                    let factor = a[row][col];
                    if factor.abs() > 1e-15 {
                        for j in 0..14 {
                            a[row][j] -= factor * a[col][j];
                        }
                    }
                }
            }
        }

        let mut n = [[0.0f64; 7]; 7];
        for i in 0..7 {
            for j in 0..7 {
                n[i][j] = a[i][7 + j];
            }
        }
        Some(n)
    }

    pub fn expected_steps_to_absorption(&self) -> Option<[f64; 7]> {
        let n = self.fundamental_matrix_n()?;
        let mut steps = [0.0f64; 7];
        for i in 0..7 {
            steps[i] = n[i].iter().sum();
        }
        Some(steps)
    }

    pub fn absorption_probabilities_b(&self) -> Option<[[f64; 2]; 7]> {
        let n = self.fundamental_matrix_n()?;
        let p = self.transition_matrix();
        let mut b = [[0.0f64; 2]; 7];
        for i in 0..7 {
            for k in 0..2 {
                let mut sum = 0.0;
                for j in 0..7 {
                    let r_jk = p[j][7 + k];
                    sum += n[i][j] * r_jk;
                }
                b[i][k] = sum;
            }
        }
        Some(b)
    }
}

pub type MarkovStateMachine = MarkovCampaignMachine;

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
        let allowed = match (self.current_state, next) {
            (S0Idle, S1Mapped) => true,
            (S0Idle, _) => false, // Reject illegal jumps like S0 -> S7 or S0 -> S8!
            (S1Mapped, S2PropertySynthesized) | (S1Mapped, S7NegativeCache) => true,
            (S2PropertySynthesized, S3MultiToolRunning) | (S2PropertySynthesized, S7NegativeCache) => true,
            (S3MultiToolRunning, S4AnomalyFlagged) | (S3MultiToolRunning, S7NegativeCache) => true,
            (S4AnomalyFlagged, S5ForkSimulation) | (S4AnomalyFlagged, S7NegativeCache) => true,
            (S5ForkSimulation, S6IndependentCheck) | (S5ForkSimulation, S7NegativeCache) => true,
            (S6IndependentCheck, S8AcceptedBounty) | (S6IndependentCheck, S7NegativeCache) => true,
            _ => false,
        };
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

#[cfg(test)]
mod tests {
    use super::*;

    fn trace(id: &str, score: f64, coverage: usize) -> ParetoTrace {
        ParetoTrace {
            trace_id: id.into(),
            ptb_commands: vec![],
            fitness: MapElitesFitness {
                edge_coverage: coverage,
                novel_states: 2,
                invariant_drift: 0.5,
                reproducibility_rate: 1.0,
                gas_cost_inverted: -10.0,
            },
            scalar_score: score,
        }
    }

    #[test]
    fn grid_cell_4d_keeps_fourth_axis_isolated() {
        let mut archive = MapElitesArchive::default();
        assert!(archive.insert_candidate_4d((1, 2, 3, 4), trace("first", 1.0, 3)));
        assert!(archive.insert_candidate_4d((1, 2, 3, 5), trace("second", 2.0, 4)));
        assert_eq!(archive.grid.len(), 2);
        assert_eq!(archive.get_4d_cell((1, 2, 3, 4)).unwrap().trace_id, "first");
        assert_eq!(archive.get_4d_cell((1, 2, 3, 5)).unwrap().trace_id, "second");
        assert!(archive.get_4d_cell((1, 2, 3, 6)).is_none());
        let restored = MapElitesArchive::from_json(&archive.to_top_k_json(2)).unwrap();
        assert_eq!(restored.grid.len(), 2);
        assert!(restored.get_4d_cell((1, 2, 3, 5)).is_some());
    }

    #[test]
    fn legacy_3d_key_projects_and_restores_to_fourth_axis_zero() {
        let mut archive = MapElitesArchive::default();
        archive.grid.insert((1, 2, 3), trace("legacy", 1.0, 3));
        archive.grid.insert((1, 2, 3, 7), trace("modern", 2.0, 4));
        assert!(archive.grid.contains_key(&(1, 2, 3)));
        assert_eq!(archive.grid.get(&(1, 2, 3)).unwrap().trace_id, "modern");
        assert_eq!(archive.get_4d_cell((1, 2, 3, 0)).unwrap().trace_id, "legacy");

        let snapshot = serde_json::json!({
            "schema_version": 1,
            "top_grid_elites": [{"cell": [1, 2, 3], "trace": trace("legacy", 1.0, 3)}]
        });
        let restored = MapElitesArchive::from_json(&snapshot).unwrap();
        assert_eq!(restored.get_4d_cell((1, 2, 3, 0)).unwrap().trace_id, "legacy");
    }

    #[test]
    fn pareto_dominance_rejects_weaker_and_retains_tradeoffs() {
        let mut archive = MapElitesArchive::default();
        let dims = MissionDimensions::new("v1", ["a".into(), "b".into(), "c".into()], "objects", "types");
        let descriptor = BehaviorDescriptor { state_channel: 1, object_depth: 2, temporal_window: 3 };
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, trace("baseline", 1.0, 3)));
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, trace("dominant", 2.0, 4)));
        assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 1);
        assert_eq!(archive.pareto_frontier_for_mission(&dims)[0].trace_id, "dominant");
        archive.insert_4d_mission(dims.clone(), descriptor, trace("weaker", 0.5, 2));
        assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 1);

        let mut tradeoff = trace("tradeoff", 0.5, 2);
        tradeoff.fitness.novel_states = 3;
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, tradeoff));
        assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 2);
    }
}

