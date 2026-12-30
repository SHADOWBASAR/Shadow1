// Strangler-Fig submodule: public API is re-exported by mission_filter/mod.rs.
use super::*;

/// Real measured hotspot record extracted from a live Movy worker.
#[derive(Debug, Clone, PartialEq)]
pub struct LiveMovyHotspot {
    pub worker_target: String,
    pub code_fb_edges_hit: u64,
    pub code_fb_edges_total: u64,
    pub crashes_count: u64,
    pub priority_score: f64,
}

pub(crate) fn canonical_protocol_token(raw: &str) -> String {
    let alnum: String = raw
        .trim()
        .to_ascii_lowercase()
        .chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect();
    if alnum.contains("cetus") || alnum.contains("w9clmm") {
        "cetus".to_string()
    } else if alnum.contains("navi") {
        "navi".to_string()
    } else if alnum.contains("deepbook") || alnum.contains("w10orderbook") {
        "deepbook".to_string()
    } else if alnum.contains("suilend") {
        "suilend".to_string()
    } else if alnum.contains("scallop") {
        "scallop".to_string()
    } else if alnum.contains("bucket") {
        "bucket".to_string()
    } else if alnum.contains("aftermath") {
        "aftermath".to_string()
    } else if alnum.contains("turbos") {
        "turbos".to_string()
    } else if alnum.contains("typus") {
        "typus".to_string()
    } else if alnum.contains("kriya") || alnum.contains("krya") {
        "kriya".to_string()
    } else if alnum.contains("volo") {
        "volo".to_string()
    } else if alnum.contains("haedal") {
        "haedal".to_string()
    } else if alnum.contains("bluefin") {
        "bluefin".to_string()
    } else if alnum.contains("flowx") {
        "flowx".to_string()
    } else if alnum.contains("nemo") {
        "nemo".to_string()
    } else if alnum.contains("pyth") {
        "pyth".to_string()
    } else if alnum.contains("supra") {
        "supra".to_string()
    } else if alnum.contains("switchboard") {
        "switchboard".to_string()
    } else if alnum.contains("xoracle") {
        "x_oracle".to_string()
    } else if alnum.contains("wormhole") {
        "wormhole".to_string()
    } else {
        alnum
    }
}

/// Normalizes a raw `doc_package_key` (e.g. `"DeepBook_v3"`, `"deepbook-v3"`, `"DEEPBOOK V3"`)
/// to a canonical lowercase-hyphen form for SBF prior lookup matching.

pub fn collect_live_movy_hotspots(movy_runs_dir: &Path) -> Vec<LiveMovyHotspot> {
    if !movy_runs_dir.is_dir() {
        return Vec::new();
    }
    let Ok(entries) = std::fs::read_dir(movy_runs_dir) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for entry in entries.flatten() {
        let dir = entry.path();
        if !dir.is_dir() {
            continue;
        }
        let Some(name) = dir.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        let name_lc = name.to_ascii_lowercase();
        if name_lc.starts_with("install_")
            || name_lc.starts_with("concolic_install")
            || name_lc.starts_with("movy_test_install")
            || name_lc.starts_with("backups")
            || name_lc.contains("belobog")
            || matches!(name_lc.as_str(), "movy_runs" | "smt_queue" | "tmp")
        {
            continue;
        }
        let latest = dir.join("output_latest");
        if !latest.is_dir() {
            continue;
        }

        let mut best_hit = 0u64;
        let mut best_total = 0u64;
        for fname in ["eval.json", "eval.jsonl"] {
            let p = latest.join(fname);
            if p.is_file() {
                if let Some(m) = parse_movy_eval_metrics_file(&p) {
                    if m.code_fb_valid {
                        let hit = m.validated_unique_edges;
                        let total = m.code_fb_edges_total.unwrap_or(0);
                        if hit > best_hit || (hit == best_hit && total > best_total) {
                            best_hit = hit;
                            best_total = total;
                        }
                    }
                }
            }
        }

        let mut crashes_count = 0u64;
        let eval_json_path = latest.join("eval.json");
        if let Ok(raw) = std::fs::read_to_string(&eval_json_path) {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(&raw) {
                if let Some(c) = v.get("crashes_count").and_then(|x| x.as_u64()) {
                    crashes_count = c;
                }
            }
        }

        if best_hit == 0 && crashes_count == 0 {
            continue;
        }
        let crash_bonus = if crashes_count > 0 { 0.60 } else { 0.0 };
        let cov_ratio = if best_total > 0 {
            (best_hit as f64 / best_total as f64).clamp(0.0, 1.0)
        } else {
            0.0
        };
        let cov_abs = (best_hit as f64 / 300.0).clamp(0.0, 0.40);
        let priority_score = (crash_bonus + cov_ratio * 0.40 + cov_abs).clamp(0.05, 1.0);
        out.push(LiveMovyHotspot {
            worker_target: name.to_string(),
            code_fb_edges_hit: best_hit,
            code_fb_edges_total: best_total,
            crashes_count,
            priority_score,
        });
    }

    out.sort_by(|a, b| {
        b.crashes_count
            .cmp(&a.crashes_count)
            .then_with(|| b.code_fb_edges_hit.cmp(&a.code_fb_edges_hit))
            .then_with(|| a.worker_target.cmp(&b.worker_target))
    });
    out
}

/// Expands live Movy hotspots (`crashes_count > 0` / high `code_fb_edges_hit`) into canonical
/// priority tokens plus coupled partner protocols/functions from `DomainKnowledgeIndex`.
pub fn expand_hotspot_and_coupling_priorities(
    hotspots: &[LiveMovyHotspot],
    knowledge_index: &DomainKnowledgeIndex,
) -> Vec<String> {
    let mut out = Vec::new();
    let mut push_unique = |tok: String| {
        let t = tok.trim().to_string();
        if !t.is_empty() && !out.iter().any(|x: &String| x.eq_ignore_ascii_case(&t)) {
            out.push(t);
        }
    };

    for h in hotspots.iter().take(6) {
        let wt_lc = h.worker_target.to_ascii_lowercase();
        let mut proto_tokens = Vec::new();
        if wt_lc.contains("turbos") || wt_lc.contains("bucket") || wt_lc.contains("aftermath") {
            proto_tokens.push("turbos".to_string());
            proto_tokens.push("bucket".to_string());
            proto_tokens.push("aftermath".to_string());
        } else {
            let p = canonical_protocol_token(&h.worker_target);
            if !p.is_empty() {
                proto_tokens.push(p);
            }
        }
        for p in proto_tokens {
            push_unique(p.clone());
            for partner in knowledge_index
                .coupled_partner_tokens_for_protocol(&p)
                .into_iter()
                .take(4)
            {
                push_unique(partner);
            }
        }
    }
    out.truncate(24);
    out
}

/// Evaluates whether a mission seed's target function (including `public(package)` / `private`
/// math helpers such as `integer_mate::math_u256::checked_shlw`) is externally callable through an
/// outer `public`/`entry` transaction entrypoint via `shadow_search_planner::CallGraphReachability::resolve`.
pub fn verify_mission_entrypoint_reachability(
    seed: &ConcreteExecutionSeed4D,
) -> shadow_search_planner::CallGraphReachability {
    use shadow_search_planner::{CallGraphReachability, MoveFunctionVisibility};

    let qualified = format!(
        "{}::{}::{}",
        seed.target_protocol.trim(),
        seed.target_module.trim(),
        seed.target_function.trim()
    );
    let mod_lc = seed.target_module.to_ascii_lowercase();
    let fn_lc = seed.target_function.to_ascii_lowercase();
    let is_internal_math_helper = fn_lc.contains("checked_shlw")
        || fn_lc.contains("mul_div")
        || fn_lc.contains("bit_shift")
        || fn_lc.starts_with("internal_")
        || mod_lc.contains("math_u256")
        || mod_lc.contains("full_math")
        || mod_lc.contains("sqrt_price");

    let target_visibility = if fn_lc.starts_with("private_") {
        MoveFunctionVisibility::Private
    } else if is_internal_math_helper {
        MoveFunctionVisibility::PublicPackage
    } else if fn_lc.contains("swap")
        || fn_lc.contains("liquidat")
        || fn_lc.contains("borrow")
        || fn_lc.contains("flash")
        || fn_lc.contains("deposit")
        || fn_lc.contains("withdraw")
    {
        MoveFunctionVisibility::Entry
    } else {
        MoveFunctionVisibility::Public
    };

    let mut call_path: Vec<String> = seed
        .ptb_commands
        .iter()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .collect();
    if is_internal_math_helper && call_path.is_empty() {
        let proto_lc = seed.target_protocol.to_ascii_lowercase();
        if proto_lc.contains("cetus") {
            call_path.push("cetus_clmm::pool::swap".to_string());
            call_path.push(qualified.clone());
        } else if proto_lc.contains("navi") {
            call_path.push("navi_prime::lending::liquidate".to_string());
            call_path.push(qualified.clone());
        } else if proto_lc.contains("suilend") {
            call_path.push("suilend::lending_market::borrow".to_string());
            call_path.push(qualified.clone());
        } else if proto_lc.contains("scallop") {
            call_path.push("scallop::borrow::borrow".to_string());
            call_path.push(qualified.clone());
        }
    } else if !call_path.is_empty() && !call_path.iter().any(|p| p == &qualified) {
        call_path.push(qualified.clone());
    }

    CallGraphReachability::resolve(&qualified, target_visibility, &call_path)
}
