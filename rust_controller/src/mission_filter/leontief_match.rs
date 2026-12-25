// Strangler-Fig submodule: public API is re-exported by mission_filter/mod.rs.
use super::*;

pub fn normalize_leontief_doc_key(raw: &str) -> String {
    raw.trim()
        .to_ascii_lowercase()
        .replace('_', "-")
        .replace(' ', "-")
}

fn strip_0x_prefix(s: &str) -> &str {
    let trimmed = s.trim();
    trimmed
        .strip_prefix("0x")
        .or_else(|| trimmed.strip_prefix("0X"))
        .unwrap_or(trimmed)
}

fn normalize_mod_fn_ident(raw: &str) -> String {
    raw.trim()
        .to_ascii_lowercase()
        .replace(['-', ' '], "_")
}

fn module_fn_matches_seed(p_mf: &str, seed_module: &str, seed_function: &str) -> bool {
    let p_mf_trimmed = p_mf.trim();
    if p_mf_trimmed.is_empty() {
        return false;
    }
    let seed_mod = seed_module.trim();
    let seed_fn = seed_function.trim();
    if seed_fn.is_empty() {
        return false;
    }
    let p_norm = normalize_mod_fn_ident(p_mf_trimmed);
    let seed_mod_norm = normalize_mod_fn_ident(seed_mod);
    let seed_mod_leaf = normalize_mod_fn_ident(
        seed_mod.rsplit("::").next().unwrap_or(seed_mod),
    );
    let seed_fn_norm = normalize_mod_fn_ident(seed_fn);

    let full_mod_fn = format!("{seed_mod_norm}::{seed_fn_norm}");
    let leaf_mod_fn = format!("{seed_mod_leaf}::{seed_fn_norm}");

    if p_norm == full_mod_fn || p_norm == leaf_mod_fn {
        return true;
    }
    if !p_norm.contains("::") && p_norm == seed_fn_norm {
        return true;
    }
    let full_suffix = format!("::{full_mod_fn}");
    let leaf_suffix = format!("::{leaf_mod_fn}");
    p_norm.ends_with(&full_suffix) || p_norm.ends_with(&leaf_suffix)
}

fn pick_best_leontief_prior<'a, F>(
    priors: &'a [LeontiefAtlasPrior],
    mut pred: F,
) -> Option<&'a LeontiefAtlasPrior>
where
    F: FnMut(&LeontiefAtlasPrior) -> bool,
{
    let mut best: Option<&'a LeontiefAtlasPrior> = None;
    for p in priors {
        if !pred(p) {
            continue;
        }
        if validate_and_cap_leontief_e1_prior(p, 0).is_none()
            || !to_leontief_prior_snapshot(p).passes_five_guards()
        {
            continue;
        }
        best = match best {
            None => Some(p),
            Some(cur) => {
                let p_score = if p.bounded_e1_prior.is_finite() {
                    p.bounded_e1_prior
                } else {
                    f64::NEG_INFINITY
                };
                let c_score = if cur.bounded_e1_prior.is_finite() {
                    cur.bounded_e1_prior
                } else {
                    f64::NEG_INFINITY
                };
                if p_score > c_score {
                    Some(p)
                } else {
                    Some(cur)
                }
            }
        };
    }
    best
}

/// Picks the protocol-representative baseline prior for non-exact function fallback.
///
/// `recompute_leontief_priors_from_graph` always emits the 17 canonical protocol baseline rows
/// first, followed by function-granular rows. Returning the first valid matching row prevents an
/// unmatched view/helper function from stealing the highest function-specific spike (`0.2000`)
/// of another sink function in the same protocol.
fn pick_protocol_baseline_leontief_prior<'a, F>(
    priors: &'a [LeontiefAtlasPrior],
    mut pred: F,
) -> Option<&'a LeontiefAtlasPrior>
where
    F: FnMut(&LeontiefAtlasPrior) -> bool,
{
    for p in priors {
        if !pred(p) {
            continue;
        }
        if validate_and_cap_leontief_e1_prior(p, 0).is_none()
            || !to_leontief_prior_snapshot(p).passes_five_guards()
        {
            continue;
        }
        return Some(p);
    }
    None
}

/// Matches a [`LeontiefAtlasPrior`] for a seed/target:
/// 1. Exact `move_package_digest` match (ignoring optional `0x`/`0X` prefix and ASCII case).
/// 2. Fallback to normalized `doc_package_key` (`normalize_leontief_doc_key`).
/// 3. Fallback to `canonical_protocol_token` if non-empty.
/// 4. For Sui oracle suite peers (`x_oracle`, `switchboard`, `supra`) without a dedicated row,
///    falls back to the canonical `pyth` oracle cluster baseline row rather than `None` (`0.2000` clamp).
pub fn match_leontief_prior_for_seed<'a>(
    priors: &'a [LeontiefAtlasPrior],
    package_digest: &str,
    target_protocol: &str,
) -> Option<&'a LeontiefAtlasPrior> {
    let seed_dig = strip_0x_prefix(package_digest);
    if !seed_dig.is_empty() {
        if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
            let p_dig = strip_0x_prefix(&p.move_package_digest);
            !p_dig.is_empty() && p_dig.eq_ignore_ascii_case(seed_dig)
        }) {
            return Some(hit);
        }
    }

    let norm_target = normalize_leontief_doc_key(target_protocol);
    if !norm_target.is_empty() {
        if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
            normalize_leontief_doc_key(&p.doc_package_key) == norm_target
        }) {
            return Some(hit);
        }
    }

    let target_tok = canonical_protocol_token(target_protocol);
    if !target_tok.is_empty() {
        if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
            canonical_protocol_token(&p.doc_package_key) == target_tok
        }) {
            return Some(hit);
        }
        if matches!(target_tok.as_str(), "x_oracle" | "switchboard" | "supra") {
            if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
                canonical_protocol_token(&p.doc_package_key) == "pyth"
            }) {
                return Some(hit);
            }
        }
    }

    None
}

/// Matches a [`LeontiefAtlasPrior`] for a full [`ConcreteExecutionSeed4D`]:
/// 1. Function-specific match on `(move_package_digest | normalize_leontief_doc_key | canonical_protocol_token)`
///    AND `module_fn`.
/// 2. Protocol-level fallback via [`match_leontief_prior_for_seed`] when `.sbf` stores only the
///    protocol's representative entry (e.g. `cetus-clmm::pool::swap` applied to
///    `Cetus::clmm_math::get_next_sqrt_price_a_up`, or `deepbook-v3::pool::borrow_flashloan_base`
///    applied to `DeepBook_v3::balance_manager::mint_deposit_cap`).
pub fn match_leontief_prior_for_seed_with_fn<'a>(
    priors: &'a [LeontiefAtlasPrior],
    seed: &ConcreteExecutionSeed4D,
) -> Option<&'a LeontiefAtlasPrior> {
    let seed_dig = strip_0x_prefix(&seed.package_digest);
    let seed_mod = seed.target_module.trim();
    let seed_fn = seed.target_function.trim();

    if !seed_dig.is_empty() {
        if let Some(hit) = pick_best_leontief_prior(priors, |p| {
            let p_dig = strip_0x_prefix(&p.move_package_digest);
            !p_dig.is_empty()
                && p_dig.eq_ignore_ascii_case(seed_dig)
                && module_fn_matches_seed(&p.module_fn, seed_mod, seed_fn)
        }) {
            return Some(hit);
        }
    }

    let norm_target = normalize_leontief_doc_key(&seed.target_protocol);
    if !norm_target.is_empty() {
        if let Some(hit) = pick_best_leontief_prior(priors, |p| {
            normalize_leontief_doc_key(&p.doc_package_key) == norm_target
                && module_fn_matches_seed(&p.module_fn, seed_mod, seed_fn)
        }) {
            return Some(hit);
        }
    }

    let target_tok = canonical_protocol_token(&seed.target_protocol);
    if !target_tok.is_empty() {
        if let Some(hit) = pick_best_leontief_prior(priors, |p| {
            canonical_protocol_token(&p.doc_package_key) == target_tok
                && module_fn_matches_seed(&p.module_fn, seed_mod, seed_fn)
        }) {
            return Some(hit);
        }
    }

    match_leontief_prior_for_seed(priors, &seed.package_digest, &seed.target_protocol)
}
