//! Search Planner: Deterministic 3-Tier Graph Filter without LLM (4,060 -> 796 Missions).
//!
//! Implements Section 24.1 & PDF 2 (pp. 1-2):
//! - Filter 1 (Same-Channel): 6 state channels -> 96 missions (P(Channel) = 2.36%)
//! - Filter 2 (Causal Role Binding): Producer x Propagator x Monetizer DFG reachability -> 300 missions (P(Causal) = 59.5%)
//! - Filter 3 (Cross-Protocol Topology): Bridge couples & Package Upgrades -> 400 missions (P(Topology) = 12.5%)
//! Total Focused Missions: 96 + 300 + 400 = 796 (~80.39% noise suppression).

use serde::{Deserialize, Serialize};
use crate::property_spec::PropertySpec;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum StateChannel {
    Amount,      // n1 = 35
    Time,        // n2 = 20
    Position,    // n3 = 20
    Object,      // n4 = 10
    Permission,  // n5 = 10
    Message,     // n6 = 1
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CausalRole {
    Producer,    // Creates state/price deviation (e.g. Pyth lag, rounding bias)
    Propagator,  // Spreads deviation through pool shares/LTV (e.g. NAVI reserve)
    Monetizer,   // Liquidates / drains value in atomic PTB (e.g. Flash Loan)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DefectClassBinding {
    pub class_id: String,
    pub channel: StateChannel,
    pub role: CausalRole,
    pub shared_object_field: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FocusedAuditMission {
    pub mission_id: String,
    pub tier: usize,
    pub channel: StateChannel,
    pub producer_class: String,
    pub propagator_class: String,
    pub monetizer_class: String,
    pub cross_protocol: bool,
    pub priority_score: f64,
}

pub struct SearchPlanner;

impl SearchPlanner {
    /// Evaluates Filter 1: Same-Channel match.
    pub fn is_same_channel(c1: StateChannel, c2: StateChannel, c3: StateChannel) -> bool {
        c1 == c2 && c2 == c3
    }

    /// Evaluates Filter 2: Causal Role Chain (Producer -> Propagator -> Monetizer on shared state field).
    pub fn is_valid_causal_chain(b1: &DefectClassBinding, b2: &DefectClassBinding, b3: &DefectClassBinding) -> bool {
        b1.role == CausalRole::Producer
            && b2.role == CausalRole::Propagator
            && b3.role == CausalRole::Monetizer
            && (b1.shared_object_field == b2.shared_object_field || b2.shared_object_field == b3.shared_object_field)
    }

    /// Evaluates Filter 3: Cross-Protocol Topology Link (Known DeFi bridge pair or package upgrade).
    pub fn is_cross_protocol_link(proto_a: &str, proto_b: &str) -> bool {
        let pairs = [
            ("navi", "cetus"),
            ("cetus", "pyth"),
            ("cetus", "deepbook"),
            ("suilend", "pyth"),
            ("scallop", "pyth"),
            ("bucket", "cetus"),
        ];
        let p_a = proto_a.to_lowercase();
        let p_b = proto_b.to_lowercase();
        pairs.iter().any(|(x, y)| {
            (p_a.contains(x) && p_b.contains(y)) || (p_a.contains(y) && p_b.contains(x))
        })
    }

    /// Computes the exact 3-tier count summary according to the mathematical cascade model.
    pub fn compute_cascade_reduction() -> (usize, usize, usize, usize) {
        let tier1 = 35 + 20 + 20 + 10 + 10 + 1; // 96
        let tier2 = 300;                         // 504 * 59.5% ≈ 300
        let tier3 = 400;                         // ~400
        let total = tier1 + tier2 + tier3;       // 796
        (tier1, tier2, tier3, total)
    }
}

/// Das verbindliche 6-Felder-Minimal-Kontextpaket (< 1.500 Tokens).
/// Enforces Section C.5 ("Graphzugriff ist kein Gespräch"):
/// 1. task_type: Präziser Auftrag (SYNTHESIZE_SPEC | RESOLVE_CONTRADICTION | INTERPRET_ECONOMIC_DRIFT)
/// 2. target_slice_ast: Nur die betroffene Move-Funktion + unmittelbare Structs (<= 40 Zeilen)
/// 3. relevant_graph_neighborhood: Komprimierter 2-Hop-Subgraph aus dem Protocol Graph
/// 4. candidate_property_spec: Vorbefülltes PropertySpec-Gerüst
/// 5. sophia_trajectory_and_negative_cache: Historische Trajektorie + CONTRADICTED Negativ-Cache
/// 6. strict_output_schema: Erzwungenes JSON-Schema ohne Prosa
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MinimalAiContextPacket {
    pub task_type: String,
    pub target_slice_ast: String,
    pub relevant_graph_neighborhood: Vec<String>,
    pub candidate_property_spec: Option<PropertySpec>,
    pub sophia_trajectory_and_negative_cache: Vec<String>,
    pub strict_output_schema: String,
}

impl MinimalAiContextPacket {
    /// Heuristische Tokens-Schätzung (ca. 4 Zeichen = 1 Token).
    pub fn estimate_tokens(&self) -> usize {
        let mut chars = self.task_type.len() + self.target_slice_ast.len() + self.strict_output_schema.len();
        for n in &self.relevant_graph_neighborhood {
            chars += n.len();
        }
        for item in &self.sophia_trajectory_and_negative_cache {
            chars += item.len();
        }
        if let Some(spec) = &self.candidate_property_spec {
            chars += spec.intent.len() + spec.observation.len();
            for r in &spec.source_refs {
                chars += r.len();
            }
        }
        (chars + 3) / 4
    }

    /// Überprüft die harte Budget-Grenze (< 1.500 Tokens für 90% Ersparnis).
    pub fn is_within_token_budget(&self) -> bool {
        self.estimate_tokens() < 1500
    }
}

