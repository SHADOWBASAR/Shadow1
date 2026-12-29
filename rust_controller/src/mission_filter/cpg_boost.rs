// Strangler-Fig submodule: public API is re-exported by mission_filter/mod.rs.
use super::*;

pub const MAX_GRAPH_ACTION_BOOST: f64 = 0.15;

/// Single ranked node from `<ipc_dir>/graph_analytics_summary.json#/top_katz_nodes`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct KatzNodeEntry {
    pub module_key: String,
    pub protocol: String,
    pub katz_score: f64,
    pub rank: usize,
}

/// Shortest multi-hop attack path (`FlashLoan -> Sheaf/Oracle -> Pool/Lending`) from
/// `<ipc_dir>/graph_analytics_summary.json#/shortest_attack_paths`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct ShortestAttackPathEntry {
    pub source: String,
    pub target: String,
    pub path: Vec<String>,
    pub hop_count: usize,
    pub path_risk_score: f64,
}

/// Cosine-kNN defect transfer target from
/// `<ipc_dir>/graph_analytics_summary.json#/knn_transfer_targets`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct KnnTransferTargetEntry {
    pub target_module: String,
    pub protocol: String,
    pub knn_transfer_score: f64,
    pub is_graph_neighbor: bool,
    pub suggested_defect_classes: Vec<String>,
}

/// Cross-protocol bridge / articulation hub from
/// `<ipc_dir>/graph_analytics_summary.json#/bridge_hubs`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct BridgeHubEntry {
    pub module_key: String,
    pub protocol: String,
    pub bridge_articulation_score: f64,
    pub is_articulation_point: bool,
}

/// Fail-closed parsed representation of `<effective_ipc_dir>/graph_analytics_summary.json`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct GraphAnalyticsSummary {
    pub top_katz_nodes: Vec<KatzNodeEntry>,
    pub shortest_attack_paths: Vec<ShortestAttackPathEntry>,
    pub knn_transfer_targets: Vec<KnnTransferTargetEntry>,
    pub bridge_hubs: Vec<BridgeHubEntry>,
}

/// Fail-closed parsed representation of `<effective_ipc_dir>/knowdit_facts.json`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct KnowditFactsSummary {
    pub flagged_modules: HashMap<String, usize>,
    pub flagged_protocols: HashMap<String, usize>,
    pub total_static_flags: usize,
}

/// Combined Graph-Analytik + Knowdit + DomainKnowledge action context for mission selection.
#[derive(Debug, Clone, Default)]
pub struct GraphActionContext {
    pub analytics: GraphAnalyticsSummary,
    pub knowdit_facts: KnowditFactsSummary,
    pub domain_hit_counts: HashMap<String, usize>,
    /// PKG-74: tree-sitter AST facts per module from `kuzu_cpg.db` (`StorageRouter::cpg_ast_fact_counts_cached`).
    pub cpg_ast_fact_counts: HashMap<String, usize>,
}

/// Per-mission component breakdown for `[GraphActionLoop]` logging and bounded scoring.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct GraphActionBoostBreakdown {
    pub katz: f64,
    pub knn: f64,
    pub attack_path: f64,
    pub bridge_hub: f64,
    pub knowdit_flags: usize,
    pub domain_hits: usize,
    pub cpg_ast_facts: usize,
    pub graph_action_boost: f64,
}

fn clean_graph_module_key(raw: &str) -> String {
    raw.trim().to_ascii_lowercase().replace(['-', ' '], "_")
}

fn split_proto_and_module(raw_key: &str) -> (String, String) {
    let cleaned = clean_graph_module_key(raw_key);
    let mut parts = cleaned.split("::").filter(|s| !s.is_empty());
    let first = parts.next().unwrap_or("");
    let second = parts.next().unwrap_or("");
    if !second.is_empty() {
        (canonical_protocol_token(first), second.to_string())
    } else {
        (canonical_protocol_token(first), first.to_string())
    }
}

fn module_key_matches_seed(raw_key: &str, seed: &ConcreteExecutionSeed4D) -> (bool, bool) {
    let trimmed = raw_key.trim();
    if trimmed.is_empty() {
        return (false, false);
    }
    let (key_proto, key_mod) = split_proto_and_module(trimmed);
    let seed_proto = canonical_protocol_token(&seed.target_protocol);
    let seed_mod = clean_graph_module_key(&seed.target_module);
    let key_lc = clean_graph_module_key(trimmed);

    let proto_match = !seed_proto.is_empty() && !key_proto.is_empty() && key_proto == seed_proto;
    let mod_match = !seed_mod.is_empty()
        && (key_mod == seed_mod
            || key_lc.ends_with(&format!("::{seed_mod}"))
            || key_lc.contains(&format!("::{seed_mod}::")));

    let exact_module = proto_match && mod_match;
    (exact_module, proto_match)
}

fn finite_nonneg(val: Option<&serde_json::Value>) -> f64 {
    val.and_then(|v| v.as_f64())
        .filter(|x| x.is_finite() && *x > 0.0)
        .unwrap_or(0.0)
}

fn parse_katz_nodes(root: &serde_json::Value) -> Vec<KatzNodeEntry> {
    let Some(arr) = root.get("top_katz_nodes").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        if let Some(s) = item.as_str() {
            let trimmed = s.trim();
            if !trimmed.is_empty() {
                let (proto, _) = split_proto_and_module(trimmed);
                out.push(KatzNodeEntry {
                    module_key: trimmed.to_string(),
                    protocol: proto,
                    katz_score: 1.0 / ((idx + 1) as f64),
                    rank: idx + 1,
                });
            }
            continue;
        }
        let module_key = item
            .get("module_key")
            .or_else(|| item.get("node"))
            .or_else(|| item.get("target_module"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if module_key.is_empty() {
            continue;
        }
        let katz_score = finite_nonneg(item.get("katz_score").or_else(|| item.get("score")));
        let protocol = item
            .get("protocol")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| split_proto_and_module(&module_key).0);
        let rank = item
            .get("rank")
            .and_then(|v| v.as_u64())
            .map(|r| r as usize)
            .unwrap_or(idx + 1);
        out.push(KatzNodeEntry {
            module_key,
            protocol,
            katz_score,
            rank,
        });
    }
    out
}

fn parse_shortest_attack_paths(root: &serde_json::Value) -> Vec<ShortestAttackPathEntry> {
    let Some(arr) = root.get("shortest_attack_paths").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for item in arr {
        if let Some(s) = item.as_str() {
            let nodes: Vec<String> = s
                .split("->")
                .map(|p| p.trim().to_string())
                .filter(|p| !p.is_empty())
                .collect();
            if nodes.len() >= 2 {
                let hops = nodes.len().saturating_sub(1);
                out.push(ShortestAttackPathEntry {
                    source: nodes.first().cloned().unwrap_or_default(),
                    target: nodes.last().cloned().unwrap_or_default(),
                    path: nodes,
                    hop_count: hops,
                    path_risk_score: 0.75,
                });
            }
            continue;
        }
        let mut path_nodes: Vec<String> = Vec::new();
        if let Some(p_arr) = item.get("path").and_then(|v| v.as_array()) {
            for p in p_arr {
                if let Some(s) = p.as_str() {
                    let t = s.trim();
                    if !t.is_empty() {
                        path_nodes.push(t.to_string());
                    }
                }
            }
        } else if let Some(p_str) = item.get("path").and_then(|v| v.as_str()) {
            for seg in p_str.split("->") {
                let t = seg.trim();
                if !t.is_empty() {
                    path_nodes.push(t.to_string());
                }
            }
        }
        let source = item
            .get("source")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .or_else(|| path_nodes.first().cloned())
            .unwrap_or_default();
        let target = item
            .get("target")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .or_else(|| path_nodes.last().cloned())
            .unwrap_or_default();
        if path_nodes.is_empty() && !source.is_empty() && !target.is_empty() {
            path_nodes.push(source.clone());
            path_nodes.push(target.clone());
        }
        if path_nodes.is_empty() {
            continue;
        }
        let hop_count = item
            .get("hop_count")
            .and_then(|v| v.as_u64())
            .map(|h| h as usize)
            .unwrap_or_else(|| path_nodes.len().saturating_sub(1).max(1));
        let path_risk_score = finite_nonneg(
            item.get("path_risk_score")
                .or_else(|| item.get("risk_score")),
        );
        out.push(ShortestAttackPathEntry {
            source,
            target,
            path: path_nodes,
            hop_count,
            path_risk_score,
        });
    }
    out
}

fn parse_knn_transfer_targets(root: &serde_json::Value) -> Vec<KnnTransferTargetEntry> {
    let Some(arr) = root.get("knn_transfer_targets").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        if let Some(s) = item.as_str() {
            let trimmed = s.trim();
            if !trimmed.is_empty() {
                let (proto, _) = split_proto_and_module(trimmed);
                out.push(KnnTransferTargetEntry {
                    target_module: trimmed.to_string(),
                    protocol: proto,
                    knn_transfer_score: (0.90 - idx as f64 * 0.04).clamp(0.20, 1.0),
                    is_graph_neighbor: false,
                    suggested_defect_classes: Vec::new(),
                });
            }
            continue;
        }
        let target_module = item
            .get("target_module")
            .or_else(|| item.get("module_key"))
            .or_else(|| item.get("target"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if target_module.is_empty() {
            continue;
        }
        let protocol = item
            .get("protocol")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| split_proto_and_module(&target_module).0);
        let score = finite_nonneg(
            item.get("knn_transfer_score")
                .or_else(|| item.get("score"))
                .or_else(|| item.get("mean_cosine_similarity")),
        )
        .clamp(0.0, 1.0);
        let is_graph_neighbor = item
            .get("is_graph_neighbor")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let suggested_defect_classes = item
            .get("suggested_defect_classes")
            .and_then(|v| v.as_array())
            .map(|a| {
                a.iter()
                    .filter_map(|x| x.as_str().map(|s| s.trim().to_string()))
                    .filter(|s| !s.is_empty())
                    .collect()
            })
            .unwrap_or_default();
        out.push(KnnTransferTargetEntry {
            target_module,
            protocol,
            knn_transfer_score: score,
            is_graph_neighbor,
            suggested_defect_classes,
        });
    }
    out
}

fn parse_bridge_hubs(root: &serde_json::Value) -> Vec<BridgeHubEntry> {
    let Some(arr) = root.get("bridge_hubs").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for item in arr {
        let module_key = item
            .get("module_key")
            .or_else(|| item.get("node"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if module_key.is_empty() {
            continue;
        }
        let protocol = item
            .get("protocol")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| split_proto_and_module(&module_key).0);
        let score = finite_nonneg(
            item.get("bridge_articulation_score")
                .or_else(|| item.get("score")),
        );
        let is_articulation_point = item
            .get("is_articulation_point")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        out.push(BridgeHubEntry {
            module_key,
            protocol,
            bridge_articulation_score: score,
            is_articulation_point,
        });
    }
    out
}

/// Fail-closed loader for `<effective_ipc_dir>/graph_analytics_summary.json`.
/// Returns an empty summary on missing, unreadable, or malformed JSON.
pub fn load_graph_analytics_summary(ipc_dir: &Path) -> GraphAnalyticsSummary {
    let path = ipc_dir.join("graph_analytics_summary.json");
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return GraphAnalyticsSummary::default();
    };
    let Ok(root) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return GraphAnalyticsSummary::default();
    };
    if !root.is_object() {
        return GraphAnalyticsSummary::default();
    }
    GraphAnalyticsSummary {
        top_katz_nodes: parse_katz_nodes(&root),
        shortest_attack_paths: parse_shortest_attack_paths(&root),
        knn_transfer_targets: parse_knn_transfer_targets(&root),
        bridge_hubs: parse_bridge_hubs(&root),
    }
}

fn record_knowdit_flag(
    summary: &mut KnowditFactsSummary,
    raw_module_key: &str,
    raw_proto: &str,
    count: usize,
) {
    if count == 0 {
        return;
    }
    let cleaned_key = clean_graph_module_key(raw_module_key);
    let (inferred_proto, inferred_mod) = split_proto_and_module(raw_module_key);
    let proto = if !raw_proto.trim().is_empty() {
        canonical_protocol_token(raw_proto)
    } else {
        inferred_proto
    };
    if !proto.is_empty() && !inferred_mod.is_empty() && inferred_mod != proto {
        let canonical_key = format!("{proto}::{inferred_mod}");
        *summary.flagged_modules.entry(canonical_key).or_insert(0) += count;
    } else if !cleaned_key.is_empty() {
        *summary.flagged_modules.entry(cleaned_key).or_insert(0) += count;
    }
    if !proto.is_empty() {
        *summary.flagged_protocols.entry(proto).or_insert(0) += count;
    }
    summary.total_static_flags = summary.total_static_flags.saturating_add(count);
}

fn ingest_knowdit_flag_array(summary: &mut KnowditFactsSummary, arr: &[serde_json::Value]) {
    for item in arr {
        if let Some(s) = item.as_str() {
            record_knowdit_flag(summary, s, "", 1);
            continue;
        }
        let Some(obj) = item.as_object() else {
            continue;
        };
        let mod_key = obj
            .get("module_key")
            .or_else(|| obj.get("module"))
            .or_else(|| obj.get("target_module"))
            .or_else(|| obj.get("target"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let proto = obj.get("protocol").and_then(|v| v.as_str()).unwrap_or("");
        let cnt = obj
            .get("count")
            .or_else(|| obj.get("flags_count"))
            .or_else(|| obj.get("violations_count"))
            .and_then(|v| v.as_u64())
            .map(|c| c as usize)
            .unwrap_or(1);
        let combined = if !proto.is_empty() && !mod_key.is_empty() && !mod_key.contains("::") {
            format!("{proto}::{mod_key}")
        } else {
            mod_key.to_string()
        };
        record_knowdit_flag(summary, &combined, proto, cnt);
    }
}

/// Fail-closed loader for `<effective_ipc_dir>/knowdit_facts.json`
/// (`static_flags`, `flagged_modules`, `facts`, `knowdit_facts`, `findings`, `violations`, `targets`).
pub fn load_knowdit_facts_summary(ipc_dir: &Path) -> KnowditFactsSummary {
    let path = ipc_dir.join("knowdit_facts.json");
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return KnowditFactsSummary::default();
    };
    let Ok(root) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return KnowditFactsSummary::default();
    };
    let mut summary = KnowditFactsSummary::default();
    if let Some(arr) = root.as_array() {
        ingest_knowdit_flag_array(&mut summary, arr);
        return summary;
    }
    let Some(obj) = root.as_object() else {
        return summary;
    };

    if let Some(fm) = obj.get("flagged_modules") {
        if let Some(arr) = fm.as_array() {
            ingest_knowdit_flag_array(&mut summary, arr);
        } else if let Some(map) = fm.as_object() {
            for (k, v) in map {
                let cnt = v
                    .as_u64()
                    .map(|c| c as usize)
                    .or_else(|| v.as_array().map(|a| a.len()))
                    .or_else(|| v.as_bool().map(|b| usize::from(b)))
                    .unwrap_or(0);
                record_knowdit_flag(&mut summary, k, "", cnt);
            }
        }
    }

    for key in [
        "static_flags",
        "facts",
        "knowdit_facts",
        "findings",
        "violations",
    ] {
        if let Some(val) = obj.get(key) {
            if let Some(arr) = val.as_array() {
                ingest_knowdit_flag_array(&mut summary, arr);
            } else if let Some(map) = val.as_object() {
                for (k, v) in map {
                    let cnt = v
                        .as_u64()
                        .map(|c| c as usize)
                        .or_else(|| v.as_array().map(|a| a.len()))
                        .unwrap_or(0);
                    record_knowdit_flag(&mut summary, k, "", cnt);
                }
            }
        }
    }

    if let Some(targets) = obj.get("targets").and_then(|v| v.as_object()) {
        for (target_name, tval) in targets {
            let Some(tobj) = tval.as_object() else {
                continue;
            };
            let mod_key = tobj
                .get("module_key")
                .and_then(|v| v.as_str())
                .unwrap_or(target_name);
            let cnt = tobj
                .get("knowdit_facts")
                .and_then(|v| v.as_u64())
                .unwrap_or(0)
                .saturating_add(
                    tobj.get("skry_violations")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                )
                .saturating_add(
                    tobj.get("move_scanner_findings")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                ) as usize;
            record_knowdit_flag(&mut summary, mod_key, target_name, cnt);
        }
    }

    summary
}

/// Loads `graph_analytics_summary.json` and `knowdit_facts.json` fail-closed from `ipc_dir`.
pub fn load_graph_action_context(
    ipc_dir: &Path,
    domain_hit_counts: Option<HashMap<String, usize>>,
) -> GraphActionContext {
    GraphActionContext {
        analytics: load_graph_analytics_summary(ipc_dir),
        knowdit_facts: load_knowdit_facts_summary(ipc_dir),
        domain_hit_counts: domain_hit_counts.unwrap_or_default(),
        cpg_ast_fact_counts: HashMap::new(),
    }
}

/// Precomputes `DomainKnowledgeIndex` hit counts per seed target key (`proto::mod::fn`)
/// so mission selection incorporates domain knowledge in O(1) per iteration.
pub fn build_domain_hit_counts_for_seeds(
    seeds: &[ConcreteExecutionSeed4D],
    knowledge_index: &DomainKnowledgeIndex,
) -> HashMap<String, usize> {
    let mut map = HashMap::new();
    if !knowledge_index.is_loaded() {
        return map;
    }
    for seed in seeds {
        let key = format!(
            "{}::{}::{}",
            seed.target_protocol, seed.target_module, seed.target_function
        );
        if map.contains_key(&key) {
            continue;
        }
        let m = knowledge_index.match_for_target(
            &seed.target_protocol,
            &seed.target_module,
            &seed.target_function,
            &[],
        );
        let hits =
            m.matched_pattern_ids.len() + m.matched_group1_count + m.matched_coupling_ids.len();
        if hits > 0 {
            map.insert(key, hits);
        }
    }
    map
}

/// Computes the strictly bounded additive `graph_action_boost` (`0.0 ..= 0.15`) from:
/// - Katz-Leontief centrality (`top_katz_nodes`)
/// - Cosine-kNN defect transfer targets (`knn_transfer_targets`)
/// - Shortest multi-hop attack paths (`shortest_attack_paths`, e.g. `scallop -> cetus -> navi_prime`)
/// - Cross-protocol bridge hubs (`bridge_hubs`)
/// - Knowdit / Skry static flags (`knowdit_facts.json`)
/// - DomainKnowledge hit count
pub fn compute_graph_action_boost(
    ctx: &GraphActionContext,
    seed: &ConcreteExecutionSeed4D,
    visits: u64,
    domain_hits_override: Option<usize>,
) -> GraphActionBoostBreakdown {
    let max_katz = ctx
        .analytics
        .top_katz_nodes
        .iter()
        .map(|k| k.katz_score)
        .filter(|x| x.is_finite() && *x > 0.0)
        .fold(1.0f64, f64::max);

    let mut katz_signal = 0.0f64;
    for entry in &ctx.analytics.top_katz_nodes {
        let (exact_mod, proto_match) = module_key_matches_seed(&entry.module_key, seed);
        if !exact_mod && !proto_match {
            continue;
        }
        let norm = (entry.katz_score / max_katz).clamp(0.0, 1.0);
        let weight = if exact_mod { 1.0 } else { 0.55 };
        katz_signal = katz_signal.max(norm * weight);
    }

    let mut knn_signal = 0.0f64;
    for entry in &ctx.analytics.knn_transfer_targets {
        let (exact_mod, proto_match) = module_key_matches_seed(&entry.target_module, seed);
        if !exact_mod && !proto_match {
            continue;
        }
        let base = entry.knn_transfer_score.clamp(0.0, 1.0);
        let nb_bonus = if entry.is_graph_neighbor { 0.05 } else { 0.0 };
        let weight = if exact_mod { 1.0 } else { 0.50 };
        knn_signal = knn_signal.max(((base + nb_bonus).min(1.0)) * weight);
    }

    let mut attack_path_signal = 0.0f64;
    for entry in &ctx.analytics.shortest_attack_paths {
        let mut best_match_w = 0.0f64;
        for node in std::iter::once(&entry.source)
            .chain(std::iter::once(&entry.target))
            .chain(entry.path.iter())
        {
            let (exact_mod, proto_match) = module_key_matches_seed(node, seed);
            if exact_mod {
                best_match_w = 1.0;
                break;
            } else if proto_match {
                best_match_w = best_match_w.max(0.75);
            }
        }
        if best_match_w > 0.0 {
            let risk = if entry.path_risk_score > 0.0 {
                entry.path_risk_score.clamp(0.1, 1.0)
            } else {
                (1.0 / (entry.hop_count.max(1) as f64)).clamp(0.2, 1.0)
            };
            attack_path_signal = attack_path_signal.max(risk * best_match_w);
        }
    }

    let mut bridge_signal = 0.0f64;
    for entry in &ctx.analytics.bridge_hubs {
        let (exact_mod, proto_match) = module_key_matches_seed(&entry.module_key, seed);
        if !exact_mod && !proto_match {
            continue;
        }
        let norm = (entry.bridge_articulation_score / 4.0).clamp(0.0, 1.0);
        let art = if entry.is_articulation_point {
            0.15
        } else {
            0.0
        };
        let weight = if exact_mod { 1.0 } else { 0.50 };
        bridge_signal = bridge_signal.max(((norm + art).min(1.0)) * weight);
    }

    let seed_proto = canonical_protocol_token(&seed.target_protocol);
    let seed_mod = clean_graph_module_key(&seed.target_module);
    let canonical_mod_key = format!("{seed_proto}::{seed_mod}");
    let knowdit_flags = ctx
        .knowdit_facts
        .flagged_modules
        .get(&canonical_mod_key)
        .copied()
        .or_else(|| ctx.knowdit_facts.flagged_modules.get(&seed_mod).copied())
        .or_else(|| {
            ctx.knowdit_facts
                .flagged_protocols
                .get(&seed_proto)
                .copied()
        })
        .unwrap_or(0);

    let target_key = format!(
        "{}::{}::{}",
        seed.target_protocol, seed.target_module, seed.target_function
    );
    let domain_hits = domain_hits_override
        .or_else(|| ctx.domain_hit_counts.get(&target_key).copied())
        .or_else(|| ctx.domain_hit_counts.get(&canonical_mod_key).copied())
        .or_else(|| ctx.domain_hit_counts.get(&seed_proto).copied())
        .unwrap_or(0);

    let katz_contrib = katz_signal * 0.035;
    let knn_contrib = knn_signal * 0.055;
    let attack_path_contrib = attack_path_signal * 0.035;
    let bridge_contrib = bridge_signal * 0.015;
    let knowdit_contrib = if knowdit_flags > 0 {
        (0.015 + 0.005 * (knowdit_flags.min(4) as f64)).min(0.035)
    } else {
        0.0
    };
    let domain_contrib = if domain_hits > 0 {
        (0.005 * (domain_hits.min(4) as f64)).min(0.020)
    } else {
        0.0
    };
    // AST facts prove source grounding, not risk: a fixed, small tie-breaker only.
    let cpg_ast_facts = ctx
        .cpg_ast_fact_counts
        .get(&canonical_mod_key)
        .copied()
        .unwrap_or(0);
    let cpg_contrib = if cpg_ast_facts > 0 { 0.005 } else { 0.0 };

    let visit_decay = 1.0 / (1.0 + 0.35 * (visits as f64));
    let raw_total = (katz_contrib
        + knn_contrib
        + attack_path_contrib
        + bridge_contrib
        + knowdit_contrib
        + domain_contrib
        + cpg_contrib)
        * visit_decay;
    let bounded_boost = if raw_total.is_finite() {
        raw_total.clamp(0.0, MAX_GRAPH_ACTION_BOOST)
    } else {
        0.0
    };

    GraphActionBoostBreakdown {
        katz: katz_signal,
        knn: knn_signal,
        attack_path: attack_path_signal,
        bridge_hub: bridge_signal,
        knowdit_flags,
        domain_hits,
        cpg_ast_facts,
        graph_action_boost: bounded_boost,
    }
}

/// Formats the structured `[GraphActionLoop]` daemon log line.
pub fn format_graph_action_loop_log(
    seed: &ConcreteExecutionSeed4D,
    sbf_prior: f64,
    breakdown: &GraphActionBoostBreakdown,
) -> String {
    format!(
        "[GraphActionLoop] target={}::{}::{} sbf_prior={:.4} katz={:.4} knn={:.4} attack_path={:.4} knowdit_flags={} domain_hits={} cpg_ast_facts={} -> graph_action_boost={:.4}",
        seed.target_protocol,
        seed.target_module,
        seed.target_function,
        sbf_prior,
        breakdown.katz,
        breakdown.knn,
        breakdown.attack_path,
        breakdown.knowdit_flags,
        breakdown.domain_hits,
        breakdown.cpg_ast_facts,
        breakdown.graph_action_boost,
    )
}
