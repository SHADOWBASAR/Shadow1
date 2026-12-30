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
    S7NegativeCache,  // Absorbing fail
    S8AcceptedBounty, // Absorbing success
}

impl CampaignState {
    pub fn is_absorbing(&self) -> bool {
        matches!(
            self,
            CampaignState::S7NegativeCache | CampaignState::S8AcceptedBounty
        )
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

    pub fn insert<K: IntoGridCell4D>(&mut self, key: K, trace: ParetoTrace) -> Option<ParetoTrace> {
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
    pub edge_coverage: usize,      // C_edge
    pub novel_states: usize,       // S_novel
    pub invariant_drift: f64,      // I_drift
    pub reproducibility_rate: f64, // R_repro
    pub gas_cost_inverted: f64,    // -K_cost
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
        let gas_bin =
            ((trace.fitness.gas_cost_inverted + 1_000_000.0) / 100_000.0).clamp(0.0, 9.0) as usize;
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
        self.grid.values().max_by(|a, b| {
            a.scalar_score
                .partial_cmp(&b.scalar_score)
                .unwrap_or(std::cmp::Ordering::Equal)
        })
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
        if frontier
            .iter()
            .any(|existing| existing.fitness.dominates_5d(&trace.fitness))
        {
            return grid_improved;
        }
        frontier.retain(|existing| !trace.fitness.dominates_5d(&existing.fitness));
        frontier.push(trace);
        true
    }

    /// Returns the non-dominated Pareto frontier for a 4D mission bin.
    pub fn pareto_frontier_for_mission(&self, dims: &MissionDimensions) -> &[ParetoTrace] {
        self.missions_4d
            .get(dims)
            .map(|v| v.as_slice())
            .unwrap_or(&[])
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
            state_history: vec![(
                CampaignState::S0Idle,
                chrono::Utc::now().timestamp_millis() as u64,
            )],
        }
    }

    /// Transitions to the next campaign state according to transition probabilities.
    pub fn transition(&mut self, next: CampaignState) -> Result<CampaignState, String> {
        if self.current_state.is_absorbing() {
            return Err(format!(
                "Cannot transition from absorbing state {:?}",
                self.current_state
            ));
        }

        use CampaignState::*;
        let allowed = match (self.current_state, next) {
            (S0Idle, S1Mapped) => true,
            (S0Idle, _) => false, // Reject illegal jumps like S0 -> S7 or S0 -> S8!
            (S1Mapped, S2PropertySynthesized) | (S1Mapped, S7NegativeCache) => true,
            (S2PropertySynthesized, S3MultiToolRunning)
            | (S2PropertySynthesized, S7NegativeCache) => true,
            (S3MultiToolRunning, S4AnomalyFlagged) | (S3MultiToolRunning, S7NegativeCache) => true,
            (S4AnomalyFlagged, S5ForkSimulation) | (S4AnomalyFlagged, S7NegativeCache) => true,
            (S5ForkSimulation, S6IndependentCheck) | (S5ForkSimulation, S7NegativeCache) => true,
            (S6IndependentCheck, S8AcceptedBounty) | (S6IndependentCheck, S7NegativeCache) => true,
            _ => false,
        };
        if !allowed {
            return Err(format!(
                "Illegal campaign transition {:?} -> {:?}",
                self.current_state, next
            ));
        }
        self.step_count += 1;
        if self.step_count > self.max_step_limit && !next.is_absorbing() {
            // Force transition to S7 (Negative Cache) if fundamental matrix step bound exceeded
            self.current_state = CampaignState::S7NegativeCache;
            self.state_history.push((
                self.current_state,
                chrono::Utc::now().timestamp_millis() as u64,
            ));
            return Ok(self.current_state);
        }

        self.current_state = next;
        self.state_history.push((
            self.current_state,
            chrono::Utc::now().timestamp_millis() as u64,
        ));
        Ok(self.current_state)
    }
}

// ===========================================================================
// PKG-148: Sparse-Leontief contagion cascade + Discounted UCB1 audit-queue
// prioritization with Sophia fail-closed filters and mandatory reader
// receipts.
//
// This section implements the header's promised "UCB1 Bandit with 15%
// Exploration Rest Budget" directly on top of the real Leontief Atlas prior
// export (guard-checked rows only):
// - solve_sparse_leontief_contagion computes the Primal
//   (I - alpha*A) x = d and the Adjoint (I - alpha*A)^T y = c systems on real
//   DualGraph edges with Guards 1..5 and relative L1/L-inf residuum bounds
//   (fail-closed).
// - LeontiefSparseUcb1Queue prioritizes the next audit assignments with
//   Discounted UCB1 (gamma = 0.95, single-sourced from
//   scheduler::CANONICAL_UCB_GAMMA) and the mandatory 15% exploration reserve
//   (shadow_scheduler::MANDATORY_EXPLORATION_RESERVE).
// - Sophia dead_end_refuted / WITNESS_REJECTED_FP verdicts and
//   CALIBRATION_ONLY provenance are quarantined fail-closed (never
//   prioritized, never silently re-admitted).
// - Every consumption must be covered by a QueueReaderReceipt carrying the
//   queue's generation identity (snapshot_sha256, checkpoint_seq, gamma);
//   verify_reader_receipts fails closed on missing coverage, stale or
//   mismatched generation, unknown targets, and exploration-reserve
//   undercounting.
// ===========================================================================

/// Canonical 15% mandatory exploration reserve (docs/06 D.3), single-sourced
/// from the original 19b9e17 shadow_scheduler crate.
pub const UCB1_EXPLORATION_RESERVE_RATIO: f64 = shadow_scheduler::MANDATORY_EXPLORATION_RESERVE;

/// Canonical Discounted-UCB1 discount factor gamma = 0.95, single-sourced
/// with scheduler::CANONICAL_UCB_GAMMA (Rust) and
/// research/quality_atlas/release_learning.py (Python, PKG-22A harmony).
pub const UCB1_DISCOUNT_GAMMA: f64 = crate::scheduler::CANONICAL_UCB_GAMMA;

/// Guard 4 relative residuum tolerance for the sparse contagion solve.
pub const SPARSE_LEONTIEF_RESIDUUM_TOLERANCE: f64 = 1e-9;

/// Returns true for Sophia negative-cache verdicts that must quarantine a
/// queue entry: dead_end_refuted and WITNESS_REJECTED_FP (mirrors the
/// storage_router negative-cache semantics).
pub fn is_sophia_dead_end_verdict(verdict: &str) -> bool {
    let normalized = verdict.trim().to_ascii_lowercase();
    normalized == "dead_end_refuted" || normalized == "witness_rejected_fp"
}

/// Returns true for calibration/mock/synthetic provenance that must
/// quarantine a queue entry (never earns a prioritized audit slot).
pub fn is_calibration_only_provenance(provenance: &str) -> bool {
    let normalized = provenance.trim().to_ascii_uppercase();
    normalized == "CALIBRATION_ONLY"
        || normalized == "CALIBRATION_HARNESS"
        || normalized.starts_with("CALIB-")
        || normalized == "MOCK"
        || normalized == "SYNTHETIC"
        || normalized == "UNGROUNDED"
        || normalized == "MODEL_TEMPLATE_UNGROUNDED"
}

/// Lowercase alphanumeric protocol token used for deterministic cross-export
/// protocol joins (graph protocol_name vs prior protocol_slug).
pub fn normalized_protocol_token(raw: &str) -> String {
    raw.chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect::<String>()
        .to_ascii_lowercase()
}

/// Deterministic protocol join: exact token equality or a prefix relation of
/// at least 4 shared characters (cetus -> cetusclmm, haedal -> haedallst).
pub fn protocol_tokens_match(left: &str, right: &str) -> bool {
    let a = normalized_protocol_token(left);
    let b = normalized_protocol_token(right);
    if a.is_empty() || b.is_empty() {
        return false;
    }
    a == b || (a.len() >= 4 && b.len() >= 4 && (a.starts_with(&b) || b.starts_with(&a)))
}

/// Canonical `execution_target_key` (`protocol::module::function`) built from a
/// prior's `doc_package_key` + `module_fn` pair (`PKG-148` CR4).
///
/// Uniform identity rule shared by every queue construction site: an already
/// qualified component is never double-prefixed. Concretely, the same audit
/// target expressed as any of
/// - `("cetus_clmm", "pool::flash_swap")`,
/// - `("cetus_clmm", "cetus_clmm::pool::flash_swap")` (module_fn already
///   carries the full qualified key),
/// - `("cetus_clmm::pool::flash_swap", "flash_swap")` (doc_package_key
///   already ends with the function), or
/// - `("cetus_clmm::pool", "pool::flash_swap")` (trailing/leading segment
///   overlap),
/// resolves to exactly one queue identity `cetus_clmm::pool::flash_swap`.
pub fn execution_target_key(doc_package_key: &str, module_fn: &str) -> String {
    let doc = doc_package_key.trim();
    let func = module_fn.trim();
    if doc.is_empty() {
        return func.to_string();
    }
    if func.is_empty() {
        return doc.to_string();
    }
    let doc_lc = doc.to_ascii_lowercase();
    let func_lc = func.to_ascii_lowercase();
    // module_fn already carries the doc prefix (or is the complete key itself):
    // never prefix it a second time.
    if func_lc == doc_lc || func_lc.starts_with(&format!("{doc_lc}::")) {
        return func.to_string();
    }
    // doc_package_key already ends with the complete module_fn qualifier: the
    // doc key itself is the complete execution target key.
    if doc_lc.ends_with(&format!("::{func_lc}")) {
        return doc.to_string();
    }
    // Segment overlap: the doc key's trailing `::`-segments repeat the func's
    // leading segments (e.g. ("cetus_clmm::pool", "pool::flash_swap")) - merge
    // the overlap instead of duplicating it. Case-insensitive detection keeps
    // the original (non-lowercased) func spelling after the merged prefix.
    let doc_segs: Vec<&str> = doc_lc.split("::").filter(|s| !s.is_empty()).collect();
    let func_segs: Vec<&str> = func_lc.split("::").filter(|s| !s.is_empty()).collect();
    let max_overlap = doc_segs.len().min(func_segs.len());
    let mut overlap = 0usize;
    for k in (1..=max_overlap).rev() {
        if doc_segs[doc_segs.len() - k..] == func_segs[..k] {
            overlap = k;
            break;
        }
    }
    if overlap > 0 {
        let func_parts: Vec<&str> = func
            .split("::")
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .collect();
        if func_parts.len() >= overlap {
            let mut merged = doc.to_string();
            for part in &func_parts[overlap..] {
                merged.push_str("::");
                merged.push_str(part);
            }
            return merged;
        }
    }
    format!("{doc}::{func}")
}

/// Reason a candidate audit target was quarantined from the prioritized queue.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum QueueDropReason {
    SophiaDeadEndRefuted,
    CalibrationOnlyProvenance,
    GuardValidationFailed,
}

impl QueueDropReason {
    pub fn as_str(&self) -> &'static str {
        match self {
            QueueDropReason::SophiaDeadEndRefuted => "sophia_dead_end_refuted",
            QueueDropReason::CalibrationOnlyProvenance => "calibration_only_provenance",
            QueueDropReason::GuardValidationFailed => "guard_validation_failed",
        }
    }
}

/// A candidate audit target that was quarantined (never prioritized).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct QuarantinedQueueEntry {
    pub target_key: String,
    pub reason: QueueDropReason,
    pub detail: String,
}

/// Generation identity of the prior export the queue was built from.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct QueueGeneration {
    pub snapshot_sha256: String,
    pub checkpoint_seq: u64,
}

impl QueueGeneration {
    /// True iff this identity is complete enough to bind non-empty priors
    /// and steer the live reader: a non-empty trimmed `snapshot_sha256`
    /// plus a positive `checkpoint_seq` (`PKG-148` CR5). A binding that
    /// fails this check is *unbound*:
    /// `mission_filter::load_leontief_atlas_priors_and_generation` must
    /// never deliver non-empty priors with it (fail closed instead), and
    /// the daemon-side live steering stays disabled for a non-empty
    /// unbound source even when the Jetson export contributes its own
    /// verified generation.
    pub fn is_complete(&self) -> bool {
        !self.snapshot_sha256.trim().is_empty() && self.checkpoint_seq > 0
    }

    /// Canonical writer/reader generation identity (`gen-<checkpoint>-<snapshot16>`).
    pub fn generation_id(&self) -> String {
        let snapshot = self.snapshot_sha256.trim().to_ascii_lowercase();
        format!(
            "gen-{}-{}",
            self.checkpoint_seq,
            &snapshot[..snapshot.len().min(16)]
        )
    }
}

/// One prioritizable audit target with its real Leontief prior fields and its
/// Discounted-UCB1 arm statistics.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LeontiefQueueEntry {
    pub target_key: String,
    pub doc_package_key: String,
    pub move_package_digest: String,
    /// Real primal cascade effort x_i = ((I - alpha*A)^-1 d)_i from the prior
    /// export.
    pub stage_effort_x: f64,
    /// Real upstream leverage y_j from the prior export.
    pub adjoint_y: f64,
    /// Read-only E1 search prior, strictly in (0, 0.20].
    pub bounded_e1_prior: f64,
    pub spectral_radius_hat: f64,
    pub kappa_cond: f64,
    /// Real-edge Leontief contagion cascade boost in [0, 1] (the protocol of
    /// this target appears in the Top-K cascade of the current export).
    pub leontief_cascade_boost: f64,
    /// Contextual 4D MAP-Elites bonus, reset on every generation event.
    #[serde(default)]
    pub contextual_prior_bonus: f64,
    pub raw_pulls: u64,
    pub discounted_pulls: f64,
    pub discounted_reward: f64,
    pub last_selected_step: u64,
    pub last_reward_step: u64,
}

/// Fail-closed verification error for queue reader receipts.
#[derive(Debug, Clone, PartialEq)]
pub enum ReaderReceiptError {
    EmptyReceiptsForConsumedQueue,
    MissingReceiptCoverage(Vec<String>),
    GenerationShaMismatch { receipt: String, expected: String },
    GenerationCheckpointMismatch { receipt: u64, expected: u64 },
    UnknownConsumedTarget(String),
    ExplorationReserveAccountingMismatch { reported: u64, expected: u64 },
    GammaMismatch { receipt: f64, expected: f64 },
    InvalidReceipt(String),
}

impl std::fmt::Display for ReaderReceiptError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ReaderReceiptError::EmptyReceiptsForConsumedQueue => {
                write!(f, "empty_receipts_for_consumed_queue")
            }
            ReaderReceiptError::MissingReceiptCoverage(missing) => {
                write!(f, "missing_receipt_coverage: {}", missing.join(","))
            }
            ReaderReceiptError::GenerationShaMismatch { receipt, expected } => {
                write!(
                    f,
                    "generation_sha_mismatch: receipt={receipt} expected={expected}"
                )
            }
            ReaderReceiptError::GenerationCheckpointMismatch { receipt, expected } => {
                write!(
                    f,
                    "generation_checkpoint_mismatch: receipt={receipt} expected={expected}"
                )
            }
            ReaderReceiptError::UnknownConsumedTarget(target) => {
                write!(f, "unknown_consumed_target: {target}")
            }
            ReaderReceiptError::ExplorationReserveAccountingMismatch { reported, expected } => {
                write!(
                    f,
                    "exploration_reserve_undercounted: reported={reported} expected={expected}"
                )
            }
            ReaderReceiptError::GammaMismatch { receipt, expected } => {
                write!(f, "gamma_mismatch: receipt={receipt} expected={expected}")
            }
            ReaderReceiptError::InvalidReceipt(detail) => {
                write!(f, "invalid_receipt: {detail}")
            }
        }
    }
}

impl std::error::Error for ReaderReceiptError {}

/// Reader receipt proving a consumer actually ingested the prioritized queue
/// it claims to have processed (generation-bound, fail-closed verifiable).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct QueueReaderReceipt {
    pub reader_id: String,
    pub snapshot_sha256: String,
    pub checkpoint_seq: u64,
    pub consumed_target_keys: Vec<String>,
    pub exploration_pulls: u64,
    pub total_steps: u64,
    pub gamma: f64,
}

/// One real DualGraph export edge for the sparse contagion system.
///
/// Orientation is strictly A[target, source]: the review/audit effort at
/// target per unit of direct effort at source for each real edge
/// source -> target. Duplicate edges are summed.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SparseLeontiefEdge {
    pub source: String,
    pub target: String,
    pub weight: f64,
}

/// Fail-closed result of the sparse Primal + Adjoint contagion solve.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SparseLeontiefContagionResult {
    pub nodes: Vec<String>,
    pub edge_count: usize,
    pub alpha: f64,
    pub spectral_radius_bound: f64,
    pub condition_bound: f64,
    pub primal_rel_l1: f64,
    pub primal_rel_linf: f64,
    pub adjoint_rel_l1: f64,
    pub adjoint_rel_linf: f64,
    pub primal_iters: usize,
    pub adjoint_iters: usize,
    pub direct: Vec<f64>,
    pub total_effort: Vec<f64>,
    pub adjoint: Vec<f64>,
}

impl SparseLeontiefContagionResult {
    /// Top-K cascade nodes ordered by total effort x_i descending (stable:
    /// ties keep node order).
    pub fn top_k_cascade(&self, k: usize) -> Vec<(String, f64)> {
        let mut order: Vec<usize> = (0..self.nodes.len()).collect();
        order.sort_by(|&a, &b| {
            self.total_effort[b]
                .total_cmp(&self.total_effort[a])
                .then(a.cmp(&b))
        });
        order
            .into_iter()
            .take(k.max(1))
            .map(|i| (self.nodes[i].clone(), self.total_effort[i]))
            .collect()
    }

    /// Top-K upstream leverage roots ordered by adjoint y_j descending.
    pub fn top_k_adjoint(&self, k: usize) -> Vec<(String, f64)> {
        let mut order: Vec<usize> = (0..self.nodes.len()).collect();
        order.sort_by(|&a, &b| self.adjoint[b].total_cmp(&self.adjoint[a]).then(a.cmp(&b)));
        order
            .into_iter()
            .take(k.max(1))
            .map(|i| (self.nodes[i].clone(), self.adjoint[i]))
            .collect()
    }
}

/// Builds a CSR matrix (row-major, duplicate entries summed) from COO
/// triplets.
fn build_csr_summing(
    n: usize,
    rows: &[usize],
    cols: &[usize],
    vals: &[f64],
) -> shadow_graph_projection::CsrMatrixF64 {
    let mut per_row: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
    for k in 0..rows.len() {
        per_row[rows[k]].push((cols[k], vals[k]));
    }
    let mut indptr = Vec::with_capacity(n + 1);
    let mut indices = Vec::new();
    let mut data = Vec::new();
    indptr.push(0usize);
    for row in per_row.iter_mut() {
        row.sort_by_key(|(c, _)| *c);
        let mut merged: Vec<(usize, f64)> = Vec::with_capacity(row.len());
        for &(col, val) in row.iter() {
            match merged.last_mut() {
                Some(last) if last.0 == col => last.1 += val,
                _ => merged.push((col, val)),
            }
        }
        for (col, val) in merged {
            indices.push(col);
            data.push(val);
        }
        indptr.push(indices.len());
    }
    shadow_graph_projection::CsrMatrixF64 {
        nrows: n,
        ncols: n,
        indptr,
        indices,
        data,
    }
}

/// Sparse Neumann iteration x_(k+1) = d + alpha*A*x_k (converges because
/// rho(alpha*A) < 1). Returns the solution, iterations, and the relative
/// L1/L-inf residuum of the final iterate.
fn neumann_solve(
    a: &shadow_graph_projection::CsrMatrixF64,
    rhs: &[f64],
    alpha: f64,
    max_iters: usize,
    tol: f64,
) -> Result<(Vec<f64>, usize, f64, f64), String> {
    let n = rhs.len();
    let mut x = rhs.to_vec();
    let d_l1: f64 = rhs.iter().map(|v| v.abs()).fold(0.0, |a, b| a + b).max(1.0);
    let d_linf: f64 = rhs
        .iter()
        .map(|v| v.abs())
        .fold(0.0f64, |a, b| a.max(b))
        .max(1.0);
    let mut iterations = 0usize;
    let mut rel_l1 = f64::INFINITY;
    let mut rel_linf = f64::INFINITY;
    for _ in 0..max_iters {
        iterations += 1;
        let ax = a.matvec(&x);
        let mut next = vec![0.0f64; n];
        for i in 0..n {
            next[i] = rhs[i] + alpha * ax[i];
            if !next[i].is_finite() {
                return Err("Guard 3 failed: non-finite Neumann iterate".to_string());
            }
        }
        // Residuum r = (I - alpha*A) x_k - d on the current iterate.
        let mut r_l1 = 0.0f64;
        let mut r_linf = 0.0f64;
        for i in 0..n {
            let r = x[i] - alpha * ax[i] - rhs[i];
            r_l1 += r.abs();
            r_linf = r_linf.max(r.abs());
        }
        rel_l1 = r_l1 / d_l1;
        rel_linf = r_linf / d_linf;
        if rel_l1 <= tol && rel_linf <= tol {
            // Keep the returned vector synchronous with its checked residuum.
            return Ok((x, iterations, rel_l1, rel_linf));
        }
        x = next;
    }
    Err(format!(
        "Guard 4 failed: Neumann iteration did not reach tolerance {tol} (rel_l1={rel_l1:.3e}, rel_linf={rel_linf:.3e})"
    ))
}

/// Solves the sparse Leontief contagion system on real export edges.
///
/// - Primal: x = (I - alpha*A)^-1 d (downstream sink risk / total effort)
/// - Adjoint: y = (I - alpha*A)^-T c (upstream leverage root)
///
/// Guards enforced fail-closed:
/// 1. Gershgorin row-sum bound rho(alpha*A) < 1 - 1e-10
/// 2. M-matrix L-inf condition bound <= 1e12
/// 3. x, y finite and >= -1e-9
/// 4. relative residuum |r|_1 <= tol * max(|d|_1, 1) and
///    |r|_inf <= tol * max(|d|_inf, 1)
/// 5. strict A[target, source] orientation (edge source -> target)
pub fn solve_sparse_leontief_contagion(
    nodes: &[String],
    edges: &[SparseLeontiefEdge],
    direct: &[f64],
    leverage: &[f64],
    alpha: f64,
    max_iters: usize,
    tol: f64,
) -> Result<SparseLeontiefContagionResult, String> {
    let n = nodes.len();
    if n == 0 {
        return Err("contagion system must have at least one node".to_string());
    }
    if direct.len() != n || leverage.len() != n {
        return Err("direct/leverage vectors must match the node count".to_string());
    }
    if !(alpha.is_finite() && 0.0 < alpha && alpha <= 1.0) {
        return Err(format!("alpha must be in (0, 1], got {alpha}"));
    }
    if max_iters < 49 {
        return Err(
            "max_iters must be >= 49 to satisfy the Neumann convergence budget".to_string(),
        );
    }
    if !(tol.is_finite() && 0.0 < tol && tol <= 1e-6) {
        return Err(format!("tol must be in (0, 1e-6], got {tol}"));
    }
    for (name, vec) in [("direct", direct), ("leverage", leverage)] {
        if vec.iter().any(|v| !v.is_finite() || *v < 0.0) {
            return Err(format!("{name} vector must be finite and non-negative"));
        }
    }

    let mut index: HashMap<&str, usize> = HashMap::with_capacity(n);
    for (i, node) in nodes.iter().enumerate() {
        if node.trim().is_empty() {
            return Err("node ids must be non-empty".to_string());
        }
        if index.insert(node.as_str(), i).is_some() {
            return Err(format!("duplicate node id: {node}"));
        }
    }

    let mut rows = Vec::with_capacity(edges.len());
    let mut cols = Vec::with_capacity(edges.len());
    let mut vals = Vec::with_capacity(edges.len());
    for edge in edges {
        let row = *index
            .get(edge.target.as_str())
            .ok_or_else(|| format!("dangling edge target {} (not in node set)", edge.target))?;
        let col = *index
            .get(edge.source.as_str())
            .ok_or_else(|| format!("dangling edge source {} (not in node set)", edge.source))?;
        if !edge.weight.is_finite() || edge.weight < 0.0 {
            return Err(format!(
                "edge {} -> {} weight must be finite and non-negative",
                edge.source, edge.target
            ));
        }
        // Guard 5: A[target, source]
        rows.push(row);
        cols.push(col);
        vals.push(edge.weight);
    }

    let a = build_csr_summing(n, &rows, &cols, &vals);
    let a_t = build_csr_summing(n, &cols, &rows, &vals);

    // Guard 1: Gershgorin row-sum bound for non-negative A.
    let mut rho_bound = 0.0f64;
    for row in 0..n {
        let start = a.indptr.get(row).copied().unwrap_or(0);
        let end = a.indptr.get(row + 1).copied().unwrap_or(start);
        let row_sum: f64 = (start..end).map(|k| a.data[k]).sum();
        rho_bound = rho_bound.max(row_sum);
    }
    let rho_scaled = alpha * rho_bound;
    if !rho_scaled.is_finite() || rho_scaled >= 1.0 - 1e-10 {
        return Err(format!(
            "Guard 1 failed: spectral radius bound {rho_scaled} >= 1 - 1e-10"
        ));
    }

    // Guard 2: M-matrix L-inf condition bound.
    let mut sys_linf = 0.0f64;
    for row in 0..n {
        let start = a.indptr.get(row).copied().unwrap_or(0);
        let end = a.indptr.get(row + 1).copied().unwrap_or(start);
        let mut diag = 0.0f64;
        let mut off = 0.0f64;
        for k in start..end {
            if a.indices[k] == row {
                diag += a.data[k];
            } else {
                off += a.data[k];
            }
        }
        sys_linf = sys_linf.max((1.0 - alpha * diag).abs() + alpha * off);
    }
    let inv_row_bound = 1.0 / (1.0 - rho_scaled).max(1e-15);
    let cond_bound = sys_linf * inv_row_bound;
    if !cond_bound.is_finite() || cond_bound > 1e12 {
        return Err(format!(
            "Guard 2 failed: condition bound {cond_bound:.3e} > 1e12"
        ));
    }

    let (x, primal_iters, primal_rel_l1, primal_rel_linf) =
        neumann_solve(&a, direct, alpha, max_iters, tol)?;
    let (y, adjoint_iters, adjoint_rel_l1, adjoint_rel_linf) =
        neumann_solve(&a_t, leverage, alpha, max_iters, tol)?;

    // Guard 3: non-negativity & finiteness.
    if x.iter().any(|v| !v.is_finite()) || y.iter().any(|v| !v.is_finite()) {
        return Err("Guard 3 failed: non-finite contagion solution".to_string());
    }
    if x.iter().any(|v| *v < -1e-9) || y.iter().any(|v| *v < -1e-9) {
        return Err("Guard 3 failed: negative contagion solution".to_string());
    }

    Ok(SparseLeontiefContagionResult {
        nodes: nodes.to_vec(),
        edge_count: edges.len(),
        alpha,
        spectral_radius_bound: rho_scaled,
        condition_bound: cond_bound,
        primal_rel_l1,
        primal_rel_linf,
        adjoint_rel_l1,
        adjoint_rel_linf,
        primal_iters,
        adjoint_iters,
        direct: direct.to_vec(),
        total_effort: x,
        adjoint: y,
    })
}

/// Discounted-UCB1 prioritized audit queue over real Leontief Atlas priors.
///
/// Selection rule (mirrors scheduler::Ucb1Bandit and the original 19b9e17
/// shadow_scheduler::DiscountedUcbArmState):
/// 1. Never-pulled targets are probed first (initial exploration).
/// 2. While reserve_pulls < 0.15 * (steps + 1), the least-pulled active
///    target is selected (mandatory 15% exploration reserve).
/// 3. Otherwise argmax over
///    discounted_mean + c * sqrt(ln(total_discounted) / discounted_pulls)
///    + damped_e1_prior, where damped_e1_prior blends the bounded Leontief
///    prior with the real-edge cascade boost via
///    bandit_policy::damped_subcap_leontief_prior (strictly <= 0.1995).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeontiefSparseUcb1Queue {
    pub generation: QueueGeneration,
    pub gamma: f64,
    pub exploration_reserve_ratio: f64,
    pub exploration_c: f64,
    pub entries: Vec<LeontiefQueueEntry>,
    pub quarantined: Vec<QuarantinedQueueEntry>,
    pub total_steps: u64,
    pub reserve_pulls: u64,
    pub consumed_order: Vec<String>,
    pub exploration_history: Vec<bool>,
    pub deduped_count: usize,
}

impl LeontiefSparseUcb1Queue {
    /// Creates an empty queue with validated bandit hyperparameters.
    pub fn new(
        generation: QueueGeneration,
        gamma: f64,
        exploration_reserve_ratio: f64,
        exploration_c: f64,
    ) -> Result<Self, String> {
        if generation.snapshot_sha256.trim().is_empty() || generation.snapshot_sha256.len() < 32 {
            return Err("queue generation snapshot_sha256 must be a non-empty hash".to_string());
        }
        if generation.checkpoint_seq == 0 {
            return Err("queue generation checkpoint_seq must be > 0".to_string());
        }
        if !(gamma.is_finite() && 0.0 < gamma && gamma <= 1.0) {
            return Err(format!("gamma must be in (0, 1], got {gamma}"));
        }
        if !(exploration_reserve_ratio.is_finite()
            && (0.0..=1.0).contains(&exploration_reserve_ratio))
        {
            return Err(format!(
                "exploration_reserve_ratio must be finite in [0, 1], got {exploration_reserve_ratio}"
            ));
        }
        if !(exploration_c.is_finite() && exploration_c > 0.0) {
            return Err(format!(
                "exploration_c must be positive and finite, got {exploration_c}"
            ));
        }
        Ok(Self {
            generation,
            gamma,
            exploration_reserve_ratio,
            exploration_c,
            entries: Vec::new(),
            quarantined: Vec::new(),
            total_steps: 0,
            reserve_pulls: 0,
            consumed_order: Vec::new(),
            exploration_history: Vec::new(),
            deduped_count: 0,
        })
    }

    /// Builds the prioritized queue from real Leontief Atlas priors.
    ///
    /// Fail-closed per entry (quarantined, never prioritized):
    /// - Sophia dead_end_refuted / WITNESS_REJECTED_FP verdict
    /// - CALIBRATION_ONLY / mock / synthetic provenance
    /// - Guard violations (rho, kappa, prior cap, identity, truncation)
    /// - anti-lookahead: describes_code_at_cp > generation.checkpoint_seq
    ///
    /// Duplicate target_key rows keep the strictly higher bounded_e1_prior
    /// (deterministic dedupe, counter recorded).
    pub fn from_leontief_priors(
        priors: &[crate::bandit_policy::LeontiefAtlasPrior],
        generation: QueueGeneration,
        sophia_verdicts: &HashMap<String, String>,
        provenance: &HashMap<String, String>,
        cascade_boosts: &HashMap<String, f64>,
    ) -> Result<Self, String> {
        let mut queue = Self::new(
            generation,
            UCB1_DISCOUNT_GAMMA,
            UCB1_EXPLORATION_RESERVE_RATIO,
            std::f64::consts::SQRT_2,
        )?;
        let mut best_by_target: HashMap<String, LeontiefQueueEntry> = HashMap::new();
        for prior in priors {
            // PKG-148 CR4: uniform execution_target_key - an already qualified
            // target_key is never double-prefixed, so every qualification of
            // the same audit target maps to exactly one queue identity.
            let target_key = execution_target_key(&prior.doc_package_key, &prior.module_fn);
            let verdict = sophia_verdicts
                .get(&target_key)
                .or_else(|| sophia_verdicts.get(&prior.module_fn));
            if let Some(verdict) = verdict {
                if is_sophia_dead_end_verdict(verdict) {
                    queue.quarantined.push(QuarantinedQueueEntry {
                        target_key,
                        reason: QueueDropReason::SophiaDeadEndRefuted,
                        detail: verdict.clone(),
                    });
                    continue;
                }
            }
            let prov = provenance
                .get(&target_key)
                .or_else(|| provenance.get(&prior.module_fn));
            if let Some(prov) = prov {
                if is_calibration_only_provenance(prov) {
                    queue.quarantined.push(QuarantinedQueueEntry {
                        target_key,
                        reason: QueueDropReason::CalibrationOnlyProvenance,
                        detail: prov.clone(),
                    });
                    continue;
                }
            }
            let snapshot = shadow_graph_projection::LeontiefPriorSnapshot {
                doc_package_key: prior.doc_package_key.clone(),
                move_package_digest: prior.move_package_digest.clone(),
                module_fn: prior.module_fn.clone(),
                stage_effort_x: prior.stage_effort_x,
                adjoint_y: prior.adjoint_y,
                bounded_e1_prior: prior.bounded_e1_prior,
                spectral_radius_hat: prior.spectral_radius_hat,
                kappa_cond: prior.kappa_cond,
                truncated: prior.truncated,
            };
            if !snapshot.passes_five_guards() || !(prior.bounded_e1_prior > 0.0) {
                queue.quarantined.push(QuarantinedQueueEntry {
                    target_key,
                    reason: QueueDropReason::GuardValidationFailed,
                    detail: format!(
                        "guards failed (rho={}, kappa={}, prior={}, truncated={})",
                        prior.spectral_radius_hat,
                        prior.kappa_cond,
                        prior.bounded_e1_prior,
                        prior.truncated
                    ),
                });
                continue;
            }
            if prior.describes_code_at_cp > 0
                && queue.generation.checkpoint_seq > 0
                && prior.describes_code_at_cp > queue.generation.checkpoint_seq
            {
                queue.quarantined.push(QuarantinedQueueEntry {
                    target_key,
                    reason: QueueDropReason::GuardValidationFailed,
                    detail: format!(
                        "anti_lookahead: describes_code_at_cp {} > active checkpoint {}",
                        prior.describes_code_at_cp, queue.generation.checkpoint_seq
                    ),
                });
                continue;
            }
            let raw_boost = cascade_boosts
                .get(&target_key)
                .or_else(|| cascade_boosts.get(&prior.doc_package_key))
                .copied()
                .unwrap_or(0.0);
            let cascade_boost = if raw_boost.is_finite() {
                raw_boost.clamp(0.0, 1.0)
            } else {
                0.0
            };
            let entry = LeontiefQueueEntry {
                target_key,
                doc_package_key: prior.doc_package_key.clone(),
                move_package_digest: prior.move_package_digest.clone(),
                stage_effort_x: prior.stage_effort_x,
                adjoint_y: prior.adjoint_y,
                bounded_e1_prior: prior.bounded_e1_prior,
                spectral_radius_hat: prior.spectral_radius_hat,
                kappa_cond: prior.kappa_cond,
                leontief_cascade_boost: cascade_boost,
                contextual_prior_bonus: 0.0,
                raw_pulls: 0,
                discounted_pulls: 0.0,
                discounted_reward: 0.0,
                last_selected_step: 0,
                last_reward_step: 0,
            };
            match best_by_target.get(&entry.target_key) {
                Some(existing) if existing.bounded_e1_prior >= entry.bounded_e1_prior => {
                    queue.deduped_count += 1;
                }
                Some(_) => {
                    queue.deduped_count += 1;
                    best_by_target.insert(entry.target_key.clone(), entry);
                }
                None => {
                    best_by_target.insert(entry.target_key.clone(), entry);
                }
            }
        }
        let mut entries: Vec<LeontiefQueueEntry> = best_by_target.into_values().collect();
        // Deterministic priority order: the entry with the highest damped
        // Leontief prior (cascade-boosted) is probed first, so the queue's
        // initial probe order IS its prioritized order for the next audit
        // assignments. Ties are broken by target_key so HashMap iteration
        // order never leaks.
        entries.sort_by(|a, b| {
            let pa = crate::bandit_policy::damped_subcap_leontief_prior(
                a.bounded_e1_prior,
                a.leontief_cascade_boost,
            );
            let pb = crate::bandit_policy::damped_subcap_leontief_prior(
                b.bounded_e1_prior,
                b.leontief_cascade_boost,
            );
            pb.partial_cmp(&pa)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then(a.target_key.cmp(&b.target_key))
        });
        queue.entries = entries;
        Ok(queue)
    }

    /// Stable discounted pulls and mean, exactly mirroring
    /// scheduler::Ucb1Bandit::stable_discounted_pulls_and_mean: the
    /// denominator is floored at 1.0, the mean is clamped to [0, 1], and fully
    /// decayed arms fall back to their raw pull count.
    fn stable_pulls_and_mean(entry: &LeontiefQueueEntry) -> (f64, f64) {
        if entry.discounted_pulls.is_finite() && entry.discounted_pulls >= 1e-6 {
            let mean = if entry.discounted_reward.is_finite() {
                (entry.discounted_reward / entry.discounted_pulls).clamp(0.0, 1.0)
            } else {
                0.0
            };
            (entry.discounted_pulls.max(1.0), mean)
        } else {
            let n = entry.raw_pulls.max(1) as f64;
            let mean = if entry.raw_pulls > 0 && entry.discounted_reward.is_finite() {
                (entry.discounted_reward / n).clamp(0.0, 1.0)
            } else {
                0.0
            };
            (n, mean)
        }
    }

    /// Total stable pull mass across all entries (computed once per
    /// exploitation pass so the argmax scan stays O(N) per step).
    fn total_stable_pulls(&self) -> f64 {
        self.entries
            .iter()
            .map(Self::stable_pulls_and_mean)
            .map(|(n, _)| n)
            .sum()
    }

    /// Priority score of one entry: production-stabilized Discounted-UCB1
    /// index (exploration term capped at 5.0) plus the damped, sub-cap
    /// Leontief E1 prior (cascade-boosted). Never-pulled arms return infinity
    /// so they are probed before exploitation.
    pub fn priority_score(&self, entry: &LeontiefQueueEntry) -> f64 {
        if entry.raw_pulls == 0 {
            return f64::INFINITY;
        }
        let (n_a, mean) = Self::stable_pulls_and_mean(entry);
        let total_n = self.total_stable_pulls();
        let ln_t = total_n.max(1.0).ln();
        let exploration_term = (self.exploration_c * (ln_t.max(0.0) / n_a).sqrt()).min(5.0);
        let prior_bonus = crate::bandit_policy::damped_subcap_leontief_prior(
            entry.bounded_e1_prior,
            entry.leontief_cascade_boost,
        );
        mean + exploration_term + prior_bonus + entry.contextual_prior_bonus
    }

    /// Applies the current 4D MAP-Elites frontier as a bounded contextual UCB bonus.
    pub fn apply_map_elites_context(
        &mut self,
        archive: &MapElitesArchive,
        dimensions_by_target: &HashMap<String, MissionDimensions>,
    ) {
        for entry in &mut self.entries {
            entry.contextual_prior_bonus = dimensions_by_target
                .get(&entry.target_key)
                .map(|dims| archive.pareto_frontier_for_mission(dims))
                .and_then(|frontier| {
                    frontier
                        .iter()
                        .map(|trace| trace.scalar_score)
                        .filter(|score| score.is_finite())
                        .fold(None, |best: Option<f64>, score| {
                            Some(best.map_or(score, |current| current.max(score)))
                        })
                })
                .map(|best| (best * 0.15).clamp(0.0, 0.15))
                .unwrap_or(0.0);
        }
    }

    /// Event-Reset UCB: a new snapshot/checkpoint generation starts a fresh learning regime.
    /// Target identities and the 10D archive remain intact, while all pulls/rewards and the
    /// contextual 4D bonus are reset before `apply_map_elites_context` is reapplied.
    pub fn reset_for_generation_event(
        &mut self,
        generation: QueueGeneration,
    ) -> Result<bool, String> {
        Self::new(
            generation.clone(),
            self.gamma,
            self.exploration_reserve_ratio,
            self.exploration_c,
        )?;
        if self.generation == generation {
            return Ok(false);
        }
        self.generation = generation;
        for entry in &mut self.entries {
            entry.raw_pulls = 0;
            entry.discounted_pulls = 0.0;
            entry.discounted_reward = 0.0;
            entry.last_selected_step = 0;
            entry.last_reward_step = 0;
            entry.contextual_prior_bonus = 0.0;
        }
        self.total_steps = 0;
        self.reserve_pulls = 0;
        self.consumed_order.clear();
        self.exploration_history.clear();
        Ok(true)
    }

    /// Selects the next audit assignment, applying the Discounted-UCB1 rule
    /// (gamma decay on every arm at every step, record_step semantics).
    /// Returns (target_key, is_exploration).
    pub fn select_next_with_reason(&mut self) -> Option<(String, bool)> {
        if self.entries.is_empty() {
            return None;
        }
        let next_step = self.total_steps + 1;

        // 1. Never-pulled targets are probed first (initial exploration).
        let unpulled = self
            .entries
            .iter()
            .enumerate()
            .find(|(_, e)| e.raw_pulls == 0)
            .map(|(idx, _)| idx);
        let (chosen_idx, is_exploration) = match unpulled {
            Some(idx) => (idx, true),
            None => {
                // 2. Mandatory 15% exploration reserve.
                let reserved = self.reserve_pulls as f64;
                let forced = reserved < self.exploration_reserve_ratio * next_step as f64;
                if forced {
                    let idx = self
                        .entries
                        .iter()
                        .enumerate()
                        .min_by(|(_, a), (_, b)| {
                            a.discounted_pulls
                                .total_cmp(&b.discounted_pulls)
                                .then(a.raw_pulls.cmp(&b.raw_pulls))
                        })
                        .map(|(idx, _)| idx)
                        .expect("entries is non-empty");
                    (idx, true)
                } else {
                    // 3. Discounted UCB1 exploitation over the real priors.
                    let ln_t = self.total_stable_pulls().max(1.0).ln();
                    let mut best_idx = 0usize;
                    let mut best_score = f64::NEG_INFINITY;
                    for (idx, entry) in self.entries.iter().enumerate() {
                        let (n_a, mean) = Self::stable_pulls_and_mean(entry);
                        let exploration_term =
                            (self.exploration_c * (ln_t.max(0.0) / n_a).sqrt()).min(5.0);
                        let prior_bonus = crate::bandit_policy::damped_subcap_leontief_prior(
                            entry.bounded_e1_prior,
                            entry.leontief_cascade_boost,
                        );
                        let score =
                            mean + exploration_term + prior_bonus + entry.contextual_prior_bonus;
                        if score > best_score {
                            best_score = score;
                            best_idx = idx;
                        }
                    }
                    (best_idx, false)
                }
            }
        };

        // Discounted-UCB1 record_step semantics: every arm decays by gamma,
        // the selected arm additionally gains one discounted pull.
        for entry in self.entries.iter_mut() {
            entry.discounted_pulls *= self.gamma;
            entry.discounted_reward *= self.gamma;
        }
        let entry = &mut self.entries[chosen_idx];
        entry.raw_pulls += 1;
        entry.discounted_pulls += 1.0;
        entry.last_selected_step = next_step;
        if is_exploration {
            self.reserve_pulls += 1;
        }
        self.total_steps = next_step;
        let key = entry.target_key.clone();
        self.consumed_order.push(key.clone());
        self.exploration_history.push(is_exploration);
        Some((key, is_exploration))
    }

    /// Records a grounded execution reward for the target's latest open selection.
    /// Fail-closed on unknown targets, non-[0, 1] rewards, future steps,
    /// selections that never occurred or were superseded, and duplicate rewards.
    pub fn record_reward(
        &mut self,
        target_key: &str,
        reward: f64,
        step: u64,
    ) -> Result<(), String> {
        if !reward.is_finite() || !(0.0..=1.0).contains(&reward) {
            return Err(format!("reward must be finite in [0, 1], got {reward}"));
        }
        let total_steps = self.total_steps;
        let entry = self
            .entries
            .iter_mut()
            .find(|e| e.target_key == target_key)
            .ok_or_else(|| format!("unknown queue target: {target_key}"))?;
        if step > total_steps {
            return Err(format!(
                "future reward: step {step} > completed queue step {total_steps}"
            ));
        }
        if step < entry.last_selected_step {
            return Err(format!(
                "anti-lookahead violation: reward step {step} < selection step {}",
                entry.last_selected_step
            ));
        }
        if step == 0 || entry.last_selected_step == 0 || step != entry.last_selected_step {
            return Err(format!(
                "reward step {step} does not identify the latest open selection {} for {target_key}",
                entry.last_selected_step
            ));
        }
        if step <= entry.last_reward_step {
            return Err(format!(
                "stale reward: step {step} <= last reward step {}",
                entry.last_reward_step
            ));
        }
        entry.last_reward_step = step;
        let discount = self.gamma.powf((total_steps - step) as f64);
        entry.discounted_reward += reward * discount;
        Ok(())
    }

    /// Realized exploration ratio reserve_pulls / total_steps.
    pub fn exploration_ratio(&self) -> f64 {
        if self.total_steps == 0 {
            return 0.0;
        }
        self.reserve_pulls as f64 / self.total_steps as f64
    }

    /// Top-K queue entries by real primal cascade effort stage_effort_x (the
    /// Leontief Top-K cascade ordering of the next audit assignments).
    pub fn top_k_cascade(&self, k: usize) -> Vec<&LeontiefQueueEntry> {
        let mut order: Vec<usize> = (0..self.entries.len()).collect();
        order.sort_by(|&a, &b| {
            self.entries[b]
                .stage_effort_x
                .total_cmp(&self.entries[a].stage_effort_x)
                .then(a.cmp(&b))
        });
        order
            .into_iter()
            .take(k.max(1))
            .map(|i| &self.entries[i])
            .collect()
    }

    /// Top-K queue entries by real upstream leverage adjoint_y.
    pub fn top_k_adjoint(&self, k: usize) -> Vec<&LeontiefQueueEntry> {
        let mut order: Vec<usize> = (0..self.entries.len()).collect();
        order.sort_by(|&a, &b| {
            self.entries[b]
                .adjoint_y
                .total_cmp(&self.entries[a].adjoint_y)
                .then(a.cmp(&b))
        });
        order
            .into_iter()
            .take(k.max(1))
            .map(|i| &self.entries[i])
            .collect()
    }

    /// Issues a generation-bound reader receipt for a batch of consumed
    /// targets. Fail-closed on empty reader ids, unknown targets, and
    /// impossible exploration accounting.
    ///
    /// `consumed_end_step` (PKG-148 CR4) optionally pins the inclusive
    /// selection step at which this receipt's consumed batch ENDED. A
    /// receipt issued AFTER later selections (a delayed receipt, e.g. batch
    /// A's receipt arriving once batch B has already been selected) must
    /// pass the end step captured when its own batch completed; the
    /// verifier then maps the batch onto exactly those steps. Without it
    /// (`None`, backward compatible) the receipt carries the queue's
    /// CURRENT `total_steps`, so a delayed receipt would be mis-mapped onto
    /// the latest selections. Fail-closed when the captured end step cannot
    /// cover the consumed batch (`consumed_end_step < len`) or lies beyond
    /// the queue's completed steps (`consumed_end_step > total_steps`).
    pub fn issue_reader_receipt(
        &self,
        reader_id: &str,
        consumed_target_keys: &[String],
        exploration_pulls: u64,
        consumed_end_step: Option<u64>,
    ) -> Result<QueueReaderReceipt, String> {
        let rid = reader_id.trim();
        if rid.is_empty() {
            return Err("reader_id must be non-empty".to_string());
        }
        for key in consumed_target_keys {
            if !self.entries.iter().any(|e| e.target_key == *key) {
                return Err(format!("receipt references unknown queue target: {key}"));
            }
        }
        if exploration_pulls > consumed_target_keys.len() as u64 {
            return Err(format!(
                "exploration_pulls {exploration_pulls} exceeds consumed selections {}",
                consumed_target_keys.len()
            ));
        }
        let total_steps = match consumed_end_step {
            // CR4: a delayed receipt pins the inclusive end step of its own
            // consumed batch so the verifier maps it onto exactly those
            // steps instead of onto the latest selections.
            Some(end_step) => {
                let consumed_len = consumed_target_keys.len() as u64;
                if end_step < consumed_len {
                    return Err(format!(
                        "consumed_end_step {end_step} cannot cover {consumed_len} consumed selections"
                    ));
                }
                if end_step > self.total_steps {
                    return Err(format!(
                        "consumed_end_step {end_step} exceeds completed queue steps {}",
                        self.total_steps
                    ));
                }
                end_step
            }
            // Backward compatibility: no captured end step pins the receipt
            // to the queue's current total_steps (pre-CR4 semantics for
            // receipts issued strictly at the batch boundary).
            None => self.total_steps,
        };
        Ok(QueueReaderReceipt {
            reader_id: rid.to_string(),
            snapshot_sha256: self.generation.snapshot_sha256.clone(),
            checkpoint_seq: self.generation.checkpoint_seq,
            consumed_target_keys: consumed_target_keys.to_vec(),
            exploration_pulls,
            total_steps,
            gamma: self.gamma,
        })
    }

    /// Verifies reader receipts fail-closed against this queue:
    /// 1. non-empty queue consumption requires at least one receipt;
    /// 2. every receipt must carry this queue's exact generation identity
    ///    (snapshot_sha256, checkpoint_seq, and gamma);
    /// 3. receipts may only reference known queue targets;
    /// 4. each receipt covers the inclusive selection-step range ending at
    ///    its `total_steps` (the captured end step for delayed receipts,
    ///    `issue_reader_receipt(.., Some(end_step))`, CR4), with no overlap,
    ///    gap, or target/order substitution;
    /// 5. reported exploration pulls must match each range and reserve_pulls.
    pub fn verify_reader_receipts(
        &self,
        receipts: &[QueueReaderReceipt],
    ) -> Result<(), ReaderReceiptError> {
        if !self.consumed_order.is_empty() && receipts.is_empty() {
            return Err(ReaderReceiptError::EmptyReceiptsForConsumedQueue);
        }
        let mut claimed_steps: std::collections::HashSet<u64> = std::collections::HashSet::new();
        let mut covered_steps: std::collections::HashSet<u64> = std::collections::HashSet::new();
        let mut receipt_ranges: Vec<(u64, usize, u64)> = Vec::new();
        let mut reported_exploration = 0u64;
        for receipt in receipts {
            if receipt.reader_id.trim().is_empty() {
                return Err(ReaderReceiptError::InvalidReceipt(
                    "empty reader_id".to_string(),
                ));
            }
            if !receipt
                .snapshot_sha256
                .eq_ignore_ascii_case(&self.generation.snapshot_sha256)
            {
                return Err(ReaderReceiptError::GenerationShaMismatch {
                    receipt: receipt.snapshot_sha256.clone(),
                    expected: self.generation.snapshot_sha256.clone(),
                });
            }
            if receipt.checkpoint_seq != self.generation.checkpoint_seq {
                return Err(ReaderReceiptError::GenerationCheckpointMismatch {
                    receipt: receipt.checkpoint_seq,
                    expected: self.generation.checkpoint_seq,
                });
            }
            if !receipt.gamma.is_finite() || (receipt.gamma - self.gamma).abs() > 1e-12 {
                return Err(ReaderReceiptError::GammaMismatch {
                    receipt: receipt.gamma,
                    expected: self.gamma,
                });
            }
            for key in &receipt.consumed_target_keys {
                if !self.entries.iter().any(|e| e.target_key == *key) {
                    return Err(ReaderReceiptError::UnknownConsumedTarget(key.clone()));
                }
            }
            let selection_count = receipt.consumed_target_keys.len();
            let consumed_len = selection_count as u64;
            if receipt.total_steps > self.total_steps || consumed_len > receipt.total_steps {
                return Err(ReaderReceiptError::InvalidReceipt(format!(
                    "total_steps_mismatch: receipt={} queue={} selections={selection_count}",
                    receipt.total_steps, self.total_steps
                )));
            }
            let start_step = receipt
                .total_steps
                .checked_sub(consumed_len)
                .and_then(|value| value.checked_add(1))
                .ok_or_else(|| {
                    ReaderReceiptError::InvalidReceipt(
                        "total_steps_mismatch: invalid range".to_string(),
                    )
                })?;
            for (offset, key) in receipt.consumed_target_keys.iter().enumerate() {
                let step = start_step + offset as u64;
                if !claimed_steps.insert(step) {
                    return Err(ReaderReceiptError::InvalidReceipt(format!(
                        "receipt_coverage_overlap: step {step}"
                    )));
                }
                let step_index = (step - 1) as usize;
                if self.consumed_order.get(step_index) == Some(key) {
                    covered_steps.insert(step);
                }
            }
            receipt_ranges.push((start_step, selection_count, receipt.exploration_pulls));
            reported_exploration = reported_exploration
                .checked_add(receipt.exploration_pulls)
                .ok_or_else(|| {
                    ReaderReceiptError::InvalidReceipt(
                        "exploration_reserve_undercounted: reported total overflow".to_string(),
                    )
                })?;
        }
        let missing: Vec<String> = self
            .consumed_order
            .iter()
            .enumerate()
            .filter(|(index, _)| !covered_steps.contains(&(*index as u64 + 1)))
            .map(|(index, key)| format!("{}:{key}", index + 1))
            .collect();
        if !missing.is_empty() {
            return Err(ReaderReceiptError::MissingReceiptCoverage(missing));
        }
        for (start_step, selection_count, exploration_pulls) in receipt_ranges {
            let start_index = (start_step - 1) as usize;
            let expected_exploration = self.exploration_history
                [start_index..start_index + selection_count]
                .iter()
                .filter(|is_exploration| **is_exploration)
                .count() as u64;
            if exploration_pulls != expected_exploration {
                return Err(ReaderReceiptError::ExplorationReserveAccountingMismatch {
                    reported: exploration_pulls,
                    expected: expected_exploration,
                });
            }
        }
        if reported_exploration != self.reserve_pulls {
            return Err(ReaderReceiptError::ExplorationReserveAccountingMismatch {
                reported: reported_exploration,
                expected: self.reserve_pulls,
            });
        }
        Ok(())
    }

    /// Serializable summary of the queue state for logging/persistence.
    pub fn snapshot_stats(&self, top_k: usize) -> serde_json::Value {
        serde_json::json!({
            "schema_version": 1,
            "generation": {
                "snapshot_sha256": self.generation.snapshot_sha256,
                "checkpoint_seq": self.generation.checkpoint_seq,
            },
            "gamma": self.gamma,
            "exploration_reserve_ratio": self.exploration_reserve_ratio,
            "exploration_c": self.exploration_c,
            "total_steps": self.total_steps,
            "reserve_pulls": self.reserve_pulls,
            "exploration_ratio": self.exploration_ratio(),
            "entry_count": self.entries.len(),
            "quarantined_count": self.quarantined.len(),
            "deduped_count": self.deduped_count,
            "top_k_cascade": self.top_k_cascade(top_k).iter().map(|e| serde_json::json!({
                "target_key": e.target_key,
                "stage_effort_x": e.stage_effort_x,
                "adjoint_y": e.adjoint_y,
                "bounded_e1_prior": e.bounded_e1_prior,
                "leontief_cascade_boost": e.leontief_cascade_boost,
            })).collect::<Vec<_>>(),
            "quarantined": self.quarantined.iter().map(|q| serde_json::json!({
                "target_key": q.target_key,
                "reason": q.reason.as_str(),
                "detail": q.detail,
            })).collect::<Vec<_>>(),
        })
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
        assert_eq!(
            archive.get_4d_cell((1, 2, 3, 5)).unwrap().trace_id,
            "second"
        );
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
        assert_eq!(
            archive.get_4d_cell((1, 2, 3, 0)).unwrap().trace_id,
            "legacy"
        );

        let snapshot = serde_json::json!({
            "schema_version": 1,
            "top_grid_elites": [{"cell": [1, 2, 3], "trace": trace("legacy", 1.0, 3)}]
        });
        let restored = MapElitesArchive::from_json(&snapshot).unwrap();
        assert_eq!(
            restored.get_4d_cell((1, 2, 3, 0)).unwrap().trace_id,
            "legacy"
        );
    }

    #[test]
    fn map_elites_4d_context_event_reset_and_10d_pareto_stay_coupled() {
        let generation = QueueGeneration {
            snapshot_sha256: "a".repeat(64),
            checkpoint_seq: 100,
        };
        let prior = crate::bandit_policy::LeontiefAtlasPrior {
            doc_package_key: "cetus".into(),
            move_package_digest: "0xabc".into(),
            module_fn: "pool::swap".into(),
            stage_effort_x: 1.0,
            adjoint_y: 1.0,
            bounded_e1_prior: 0.10,
            spectral_radius_hat: 0.2,
            kappa_cond: 2.0,
            ..Default::default()
        };
        let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
            &[prior],
            generation,
            &HashMap::new(),
            &HashMap::new(),
            &HashMap::new(),
        )
        .unwrap();
        let dims = MissionDimensions::new(
            "v1",
            ["a".into(), "b".into(), "c".into()],
            "objects",
            "types",
        );
        let descriptor = BehaviorDescriptor {
            state_channel: 1,
            object_depth: 2,
            temporal_window: 3,
        };
        let mut archive = MapElitesArchive::default();
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, trace("elite", 1.0, 8)));
        let dimensions = HashMap::from([("cetus::pool::swap".to_string(), dims)]);
        queue.apply_map_elites_context(&archive, &dimensions);
        assert!((queue.entries[0].contextual_prior_bonus - 0.15).abs() < 1e-12);
        assert!(queue.select_next_with_reason().is_some());
        assert_eq!(queue.entries[0].raw_pulls, 1);

        let candidate_10d = ParetoTrace10D {
            trace_id: "elite-10d".into(),
            mission_id: "mission-4d".into(),
            cross_protocol_chain: "cetus".into(),
            ptb_commands: vec![],
            fitness_10d: MapElitesFitness10D {
                d1_edge_coverage: 1.0,
                d2_novel_states: 1.0,
                d3_invariant_drift: 1.0,
                d4_reproducibility_rate: 1.0,
                d5_gas_efficiency_inverted: 1.0,
                d6_causal_graph_reach: 1.0,
                d7_cross_protocol_hops: 1.0,
                d8_oracle_lag_deviation: 1.0,
                d9_rounding_remainder_bias: 1.0,
                d10_anti_fp_independence_score: 1.0,
            },
            hypervolume_score: 1.0,
        };
        assert!(archive.insert_10d_pareto_candidate(candidate_10d));
        assert_eq!(archive.pareto_front_10d.len(), 1);

        let next_generation = QueueGeneration {
            snapshot_sha256: "b".repeat(64),
            checkpoint_seq: 101,
        };
        assert!(queue
            .reset_for_generation_event(next_generation.clone())
            .unwrap());
        assert_eq!(queue.generation, next_generation);
        assert_eq!(queue.total_steps, 0);
        assert_eq!(queue.entries[0].raw_pulls, 0);
        assert_eq!(queue.entries[0].contextual_prior_bonus, 0.0);
        assert!(!queue.reset_for_generation_event(next_generation).unwrap());
    }

    #[test]
    fn pareto_dominance_rejects_weaker_and_retains_tradeoffs() {
        let mut archive = MapElitesArchive::default();
        let dims = MissionDimensions::new(
            "v1",
            ["a".into(), "b".into(), "c".into()],
            "objects",
            "types",
        );
        let descriptor = BehaviorDescriptor {
            state_channel: 1,
            object_depth: 2,
            temporal_window: 3,
        };
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, trace("baseline", 1.0, 3)));
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, trace("dominant", 2.0, 4)));
        assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 1);
        assert_eq!(
            archive.pareto_frontier_for_mission(&dims)[0].trace_id,
            "dominant"
        );
        archive.insert_4d_mission(dims.clone(), descriptor, trace("weaker", 0.5, 2));
        assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 1);

        let mut tradeoff = trace("tradeoff", 0.5, 2);
        tradeoff.fitness.novel_states = 3;
        assert!(archive.insert_4d_mission(dims.clone(), descriptor, tradeoff));
        assert_eq!(archive.pareto_frontier_for_mission(&dims).len(), 2);
    }
}
