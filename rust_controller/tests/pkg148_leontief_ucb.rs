//! PKG-148 regression: real Leontief contagion + Sparse UCB1 audit-queue
//! prioritization on the current static export (strictly read-only).
//!
//! Real inputs (fail-closed when missing):
//! - data/memory/leontief_atlas_priors.sbf / .json / .arrow (real prior
//!   generation identity, Guards 1..5),
//! - data/cloud_results_backup/neo4j/rel_DUAL_GRAPH_EDGE.json (real exported
//!   DualGraph edges).
//!
//! No production DB/VM access, no synthetic graph topology, no altered oracle.
//! Sophia verdict and CALIBRATION_ONLY/CALIBRATION_HARNESS provenance maps
//! applied in these tests are filter fixtures over real target keys; no
//! production verdict is claimed.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::{Path, PathBuf};

use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::mission_filter::{
    extract_arrow_ipc_generation_metadata, load_leontief_atlas_priors,
    parse_leontief_atlas_priors_sbf,
};
use shadow_rust_controller::scheduler::CANONICAL_UCB_GAMMA;
use shadow_rust_controller::scheduler_mmode::{
    execution_target_key, is_calibration_only_provenance, is_sophia_dead_end_verdict,
    protocol_tokens_match, solve_sparse_leontief_contagion, LeontiefSparseUcb1Queue,
    QueueDropReason, QueueGeneration, ReaderReceiptError, SparseLeontiefEdge, UCB1_DISCOUNT_GAMMA,
    UCB1_EXPLORATION_RESERVE_RATIO,
};

fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .canonicalize()
        .expect("repo root must resolve")
}

fn data_memory_dir() -> PathBuf {
    repo_root().join("data").join("memory")
}

fn real_priors() -> Vec<LeontiefAtlasPrior> {
    let dir = data_memory_dir();
    let priors = load_leontief_atlas_priors(&dir);
    assert!(
        !priors.is_empty(),
        "real leontief_atlas_priors must load fail-closed from {}",
        dir.display()
    );
    priors
}

fn real_generation() -> QueueGeneration {
    let sbf_path = data_memory_dir().join("leontief_atlas_priors.sbf");
    let bytes = std::fs::read(&sbf_path).expect("real .sbf export must be readable");
    let (header, records) = parse_leontief_atlas_priors_sbf(&bytes).expect("real .sbf must parse");
    let mut sha = String::new();
    for byte in &header.snapshot_sha256 {
        sha.push_str(&format!("{byte:02x}"));
    }
    assert!(!records.is_empty(), "real .sbf must contain prior records");
    QueueGeneration {
        snapshot_sha256: sha,
        checkpoint_seq: header.checkpoint_seq,
    }
}

struct RealEdgeFixture {
    nodes: Vec<String>,
    edges: Vec<SparseLeontiefEdge>,
    direct: Vec<f64>,
    leverage: Vec<f64>,
    protocols: BTreeMap<String, String>,
    cross_protocol_edges: usize,
}

fn real_edge_fixture() -> RealEdgeFixture {
    let path = repo_root()
        .join("data")
        .join("cloud_results_backup")
        .join("neo4j")
        .join("rel_DUAL_GRAPH_EDGE.json");
    let raw = std::fs::read_to_string(&path).expect("real DualGraph rel export must be readable");
    let value: serde_json::Value =
        serde_json::from_str(&raw).expect("rel export must be valid JSON");
    let records = value
        .as_array()
        .expect("rel export must be a JSON array of relationships");
    assert!(!records.is_empty(), "rel export must be non-empty");

    let mut labels: BTreeMap<String, String> = BTreeMap::new();
    let mut protocols: BTreeMap<String, String> = BTreeMap::new();
    let mut edges: Vec<SparseLeontiefEdge> = Vec::new();
    let mut cross_protocol = 0usize;
    for rel in records {
        let source_props = rel.get("source_props").and_then(|v| v.as_object());
        let target_props = rel.get("target_props").and_then(|v| v.as_object());
        let (Some(source_props), Some(target_props)) = (source_props, target_props) else {
            panic!("relationship must carry endpoint props");
        };
        let source = source_props
            .get("node_id")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        let target = target_props
            .get("node_id")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        assert!(
            !source.is_empty() && !target.is_empty(),
            "endpoints must carry non-empty node_id"
        );
        labels.entry(source.clone()).or_insert_with(|| {
            source_props
                .get("node_label")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string()
        });
        labels.entry(target.clone()).or_insert_with(|| {
            target_props
                .get("node_label")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string()
        });
        let source_protocol = source_props
            .get("protocol_name")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let target_protocol = target_props
            .get("protocol_name")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        protocols
            .entry(source.clone())
            .or_insert_with(|| source_protocol.to_string());
        protocols
            .entry(target.clone())
            .or_insert_with(|| target_protocol.to_string());
        if !source_protocol.is_empty()
            && !target_protocol.is_empty()
            && source_protocol != target_protocol
        {
            cross_protocol += 1;
        }
        // Diagnostic scalar edge weight assumption, exactly like the
        // established math_leontief_ucb_real_edges_check.py convention.
        edges.push(SparseLeontiefEdge {
            source,
            target,
            weight: 0.10,
        });
    }
    let nodes: Vec<String> = labels.keys().cloned().collect();
    let direct: Vec<f64> = nodes
        .iter()
        .map(|node| {
            let label = labels.get(node).cloned().unwrap_or_default();
            let text = format!("{label} {node}").to_lowercase();
            if text.contains("function") || text.contains("oracle") || text.contains("pool") {
                1.0
            } else {
                0.1
            }
        })
        .collect();
    let leverage: Vec<f64> = nodes
        .iter()
        .map(|node| {
            let label = labels.get(node).cloned().unwrap_or_default().to_lowercase();
            if label.contains("securityproperty") {
                1.0
            } else {
                0.1
            }
        })
        .collect();
    RealEdgeFixture {
        nodes,
        edges,
        direct,
        leverage,
        protocols,
        cross_protocol_edges: cross_protocol,
    }
}

#[test]
fn test_pkg148_real_generation_identity_sbf_json_arrow() {
    let generation = real_generation();
    assert!(generation.checkpoint_seq > 0);
    assert_eq!(generation.snapshot_sha256.len(), 64);

    // JSON envelope parity (same generation identity).
    let json_path = data_memory_dir().join("leontief_atlas_priors.json");
    let raw = std::fs::read_to_string(&json_path).expect("real prior JSON export must be readable");
    let envelope: serde_json::Value = serde_json::from_str(&raw).expect("prior JSON must parse");
    assert_eq!(
        envelope["snapshot_sha256"].as_str().expect("sha"),
        generation.snapshot_sha256,
        "SBF and JSON export generations must match"
    );
    assert_eq!(
        envelope["checkpoint_seq"].as_u64().expect("cp"),
        generation.checkpoint_seq
    );
    let priors_json = envelope["priors"].as_array().expect("priors array");
    assert!(!priors_json.is_empty());

    // Arrow IPC parity (schema metadata generation identity).
    let arrow_path = data_memory_dir().join("leontief_atlas_priors.arrow");
    let arrow_bytes = std::fs::read(&arrow_path).expect("real prior Arrow export must be readable");
    let (arrow_sha, arrow_cp) = extract_arrow_ipc_generation_metadata(&arrow_bytes)
        .expect("Arrow IPC metadata must expose snapshot_sha256 and checkpoint_seq");
    assert_eq!(
        arrow_sha, generation.snapshot_sha256,
        "Arrow generation sha must match"
    );
    assert_eq!(
        arrow_cp, generation.checkpoint_seq,
        "Arrow checkpoint must match"
    );
}

#[test]
fn test_pkg148_arrow_metadata_accepts_short_checkpoint_and_uses_associated_value() {
    fn nibble(byte: u8) -> u8 {
        match byte {
            b'0'..=b'9' => byte - b'0',
            b'a'..=b'f' => byte - b'a' + 10,
            _ => panic!("invalid test hex"),
        }
    }

    // PyArrow schema-only IPC fixture. The schema field is named checkpoint_seq,
    // unrelated_seq=123456789 is a decoy, and the actual custom metadata value is 7.
    const ARROW_HEX: &str = "4152524f57310000ffffffff680100001000000000000a000e000600050008000a000000000104001000000000000a000c000000040008000a000000e000000004000000030000006c0000003000000004000000a8ffffff100000000400000001000000370000000e000000636865636b706f696e745f7365710000d0ffffff1800000004000000090000003132333435363738390000000d000000756e72656c617465645f73657100000008000c00040008000800000050000000040000004000000061616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161000000000f000000736e617073686f745f736861323536000100000014000000100014000800060007000c00000010001000000000000102100000002800000004000000000000000e000000636865636b706f696e745f736571000008000c000800070008000000000000014000000000000000ffffffff00000000100000000c001400060008000c0010000c00000000000400200000000c00000004000000000000000000000000000a000c000000040008000a000000e000000004000000030000006c0000003000000004000000a8ffffff100000000400000001000000370000000e000000636865636b706f696e745f7365710000d0ffffff1800000004000000090000003132333435363738390000000d000000756e72656c617465645f73657100000008000c00040008000800000050000000040000004000000061616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161000000000f000000736e617073686f745f736861323536000100000014000000100014000800060007000c00000010001000000000000102100000002800000004000000000000000e000000636865636b706f696e745f736571000008000c0008000700080000000000000140000000740100004152524f5731";
    assert_eq!(ARROW_HEX.len(), 766 * 2);
    let bytes: Vec<u8> = ARROW_HEX
        .as_bytes()
        .chunks_exact(2)
        .map(|pair| (nibble(pair[0]) << 4) | nibble(pair[1]))
        .collect();
    let (sha, checkpoint) =
        extract_arrow_ipc_generation_metadata(&bytes).expect("schema custom metadata must parse");
    assert_eq!(sha, "a".repeat(64));
    assert_eq!(checkpoint, 7);
}

#[test]
fn test_pkg148_primal_adjoint_contagion_on_real_edges() {
    let fixture = real_edge_fixture();
    let result = solve_sparse_leontief_contagion(
        &fixture.nodes,
        &fixture.edges,
        &fixture.direct,
        &fixture.leverage,
        0.85,
        200,
        1e-12,
    )
    .expect("real-edge contagion solve must pass Guards 1..5");

    assert!(
        result.edge_count >= 80,
        "expected the real DualGraph edge set, got {}",
        result.edge_count
    );
    assert!(
        fixture.cross_protocol_edges >= 3,
        "real export must contain cross-protocol edges"
    );
    assert!(result.spectral_radius_bound < 1.0 - 1e-10, "Guard 1");
    assert!(result.condition_bound <= 1e12, "Guard 2");
    assert!(
        result.primal_rel_l1 <= 1e-9 && result.primal_rel_linf <= 1e-9,
        "Guard 4 primal residuum"
    );
    assert!(
        result.adjoint_rel_l1 <= 1e-9 && result.adjoint_rel_linf <= 1e-9,
        "Guard 4 adjoint residuum"
    );
    assert!(
        result.total_effort.iter().all(|v| *v >= -1e-9),
        "Guard 3 primal non-negative"
    );
    assert!(
        result.adjoint.iter().all(|v| *v >= -1e-9),
        "Guard 3 adjoint non-negative"
    );

    // Real topology effect: the cascade strictly amplifies at least one target.
    let index: HashMap<&str, usize> = fixture
        .nodes
        .iter()
        .enumerate()
        .map(|(i, n)| (n.as_str(), i))
        .collect();
    let mut max_gain = f64::NEG_INFINITY;
    for edge in &fixture.edges {
        let t = index[edge.target.as_str()];
        let gain = result.total_effort[t] - result.direct[t];
        max_gain = max_gain.max(gain);
    }
    assert!(
        max_gain > 1e-9,
        "real-edge cascade must amplify downstream exposure, max gain {max_gain}"
    );

    // Top-K cascade ordering is strictly descending in total effort.
    let top = result.top_k_cascade(8);
    assert_eq!(top.len(), 8);
    for pair in top.windows(2) {
        assert!(
            pair[0].1 >= pair[1].1,
            "top-K cascade must be ordered descending"
        );
    }
    println!(
        "[PKG-148 real contagion] nodes={} edges={} cross_protocol={} rho={:.6} cond={:.4} primal_l1={:.3e} adjoint_l1={:.3e} top1={} ({:.4})",
        result.nodes.len(),
        result.edge_count,
        fixture.cross_protocol_edges,
        result.spectral_radius_bound,
        result.condition_bound,
        result.primal_rel_l1,
        result.adjoint_rel_l1,
        top[0].0,
        top[0].1
    );
}

#[test]
fn test_pkg148_neumann_residual_describes_returned_primal_and_adjoint() {
    let nodes = ["source", "middle", "sink_a", "sink_b", "sink_c"]
        .into_iter()
        .map(str::to_string)
        .collect::<Vec<_>>();
    let edges = vec![
        SparseLeontiefEdge {
            source: "source".to_string(),
            target: "middle".to_string(),
            weight: 0.9,
        },
        SparseLeontiefEdge {
            source: "middle".to_string(),
            target: "sink_a".to_string(),
            weight: 0.9,
        },
        SparseLeontiefEdge {
            source: "middle".to_string(),
            target: "sink_b".to_string(),
            weight: 0.9,
        },
        SparseLeontiefEdge {
            source: "middle".to_string(),
            target: "sink_c".to_string(),
            weight: 0.9,
        },
    ];
    let direct = vec![1e-6, 0.0, 0.0, 0.0, 0.0];
    let leverage = vec![0.0; nodes.len()];
    let tol = 1e-6;
    let result = solve_sparse_leontief_contagion(&nodes, &edges, &direct, &leverage, 1.0, 49, tol)
        .expect("review fixture must converge within the 49-iteration budget");

    let index: HashMap<&str, usize> = nodes
        .iter()
        .enumerate()
        .map(|(i, node)| (node.as_str(), i))
        .collect();
    let mut primal_ax = vec![0.0; nodes.len()];
    let mut adjoint_aty = vec![0.0; nodes.len()];
    for edge in &edges {
        let source = index[edge.source.as_str()];
        let target = index[edge.target.as_str()];
        primal_ax[target] += edge.weight * result.total_effort[source];
        adjoint_aty[source] += edge.weight * result.adjoint[target];
    }
    let primal_residual = (0..nodes.len())
        .map(|i| result.total_effort[i] - primal_ax[i] - direct[i])
        .collect::<Vec<_>>();
    let adjoint_residual = (0..nodes.len())
        .map(|i| result.adjoint[i] - adjoint_aty[i] - leverage[i])
        .collect::<Vec<_>>();
    let primal_rel_l1 = primal_residual.iter().map(|v| v.abs()).sum::<f64>();
    let primal_rel_linf = primal_residual
        .iter()
        .fold(0.0f64, |acc, v| acc.max(v.abs()));
    let adjoint_rel_l1 = adjoint_residual.iter().map(|v| v.abs()).sum::<f64>();
    let adjoint_rel_linf = adjoint_residual
        .iter()
        .fold(0.0f64, |acc, v| acc.max(v.abs()));

    assert!(primal_rel_l1 <= tol && primal_rel_linf <= tol);
    assert!(adjoint_rel_l1 <= tol && adjoint_rel_linf <= tol);
    assert!((primal_rel_l1 - result.primal_rel_l1).abs() <= 1e-12);
    assert!((primal_rel_linf - result.primal_rel_linf).abs() <= 1e-12);
    assert!((adjoint_rel_l1 - result.adjoint_rel_l1).abs() <= 1e-12);
    assert!((adjoint_rel_linf - result.adjoint_rel_linf).abs() <= 1e-12);
}

#[test]
fn test_pkg148_queue_prioritization_gamma_reserve_and_decay_on_real_priors() {
    let priors = real_priors();
    let generation = real_generation();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation,
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("queue must build from real priors");

    assert_eq!(queue.gamma, UCB1_DISCOUNT_GAMMA);
    assert_eq!(queue.gamma, CANONICAL_UCB_GAMMA);
    assert!(
        (queue.gamma - 0.95).abs() < 1e-12,
        "gamma must be the canonical 0.95"
    );
    assert_eq!(
        queue.exploration_reserve_ratio,
        UCB1_EXPLORATION_RESERVE_RATIO
    );
    assert!((queue.exploration_reserve_ratio - 0.15).abs() < 1e-12);
    assert!(
        queue.quarantined.is_empty(),
        "the real export must pass all guards"
    );
    assert!(!queue.entries.is_empty());
    for entry in &queue.entries {
        assert!(entry.bounded_e1_prior > 0.0 && entry.bounded_e1_prior <= 0.20);
        assert!(entry.spectral_radius_hat < 1.0 - 1e-10);
        assert!(entry.kappa_cond <= 1e12);
    }

    let entry_count = queue.entries.len();
    let steps = 2 * entry_count + 40;
    for _ in 0..steps {
        assert!(queue.select_next_with_reason().is_some());
    }
    assert_eq!(queue.total_steps, steps as u64);
    assert_eq!(queue.consumed_order.len(), steps);
    let unique: HashSet<&str> = queue.consumed_order.iter().map(|s| s.as_str()).collect();
    assert_eq!(
        unique.len(),
        entry_count,
        "every real target must be probed at least once"
    );

    let ratio = queue.exploration_ratio();
    assert!(
        ratio >= 0.15 - 1.0 / steps as f64,
        "mandatory 15% exploration reserve must hold, got {ratio}"
    );

    // Gamma=0.95 discounting is active: discounted mass strictly below the raw
    // pull mass, and a once-pulled early probe decays below 0.5.
    let sum_raw: u64 = queue.entries.iter().map(|e| e.raw_pulls).sum();
    let sum_discounted: f64 = queue.entries.iter().map(|e| e.discounted_pulls).sum();
    assert!(
        sum_discounted < sum_raw as f64,
        "gamma decay must be active"
    );
    assert!(
        queue
            .entries
            .iter()
            .any(|e| e.raw_pulls == 1 && e.discounted_pulls < 0.5),
        "an early single probe must decay under gamma=0.95"
    );

    // Top-K cascade ordering by real primal effort stage_effort_x.
    let top = queue.top_k_cascade(5);
    for pair in top.windows(2) {
        assert!(pair[0].stage_effort_x >= pair[1].stage_effort_x);
    }

    // Fail-closed reward contract.
    let first_key = queue.consumed_order[0].clone();
    assert!(
        queue.record_reward(&first_key, 1.5, steps as u64).is_err(),
        "reward outside [0,1] must fail"
    );
    assert!(queue
        .record_reward("no-such-target", 1.0, steps as u64)
        .is_err());
    assert!(
        queue.record_reward(&first_key, 0.5, 0).is_err(),
        "anti-lookahead reward must fail"
    );
    assert!(
        queue
            .record_reward(&first_key, 1.0, steps as u64 + 1)
            .is_err(),
        "future reward must fail"
    );
    let last_key = queue
        .consumed_order
        .last()
        .cloned()
        .expect("last selection");
    assert!(queue.record_reward(&last_key, 1.0, steps as u64).is_ok());
    assert!(
        queue.record_reward(&last_key, 1.0, steps as u64).is_err(),
        "one selection cannot be rewarded twice"
    );

    println!(
        "[PKG-148 real queue] entries={} steps={} exploration_ratio={:.4} reserve_pulls={} sum_raw={} sum_discounted={:.3}",
        entry_count,
        steps,
        ratio,
        queue.reserve_pulls,
        sum_raw,
        sum_discounted
    );
}

#[test]
fn test_pkg148_reward_requires_latest_open_selection_and_no_future_step() {
    let priors = real_priors();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors[..1],
        real_generation(),
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("single-entry queue");
    let target_key = queue.entries[0].target_key.clone();
    assert!(queue.record_reward(&target_key, 1.0, 0).is_err());

    assert_eq!(
        queue.select_next_with_reason().expect("step 1").0,
        target_key
    );
    let future = queue.record_reward(&target_key, 1.0, 2);
    assert!(future.is_err() && future.unwrap_err().contains("future reward"));

    // Reselecting the arm closes the earlier, still-unrewarded selection.
    assert_eq!(
        queue.select_next_with_reason().expect("step 2").0,
        target_key
    );
    assert!(queue.record_reward(&target_key, 1.0, 1).is_err());
    queue
        .record_reward(&target_key, 0.75, 2)
        .expect("open reward");
    let duplicate = queue.record_reward(&target_key, 0.75, 2);
    assert!(duplicate.is_err() && duplicate.unwrap_err().contains("stale reward"));
}

#[test]
fn test_pkg148_delayed_reward_is_discounted_to_open_selection_step() {
    let priors = real_priors();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors[..3],
        real_generation(),
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("three-entry queue");
    let target_keys: Vec<String> = queue
        .entries
        .iter()
        .map(|entry| entry.target_key.clone())
        .collect();
    for expected_key in &target_keys {
        assert_eq!(
            queue.select_next_with_reason().expect("initial probe").0,
            *expected_key
        );
    }

    let reward = 0.8;
    queue
        .record_reward(&target_keys[0], reward, 1)
        .expect("delayed open reward");
    queue
        .record_reward(&target_keys[2], reward, 3)
        .expect("immediate open reward");

    let delay = queue.total_steps - 1;
    assert_eq!(delay, 2);
    let delayed = &queue.entries[0];
    let immediate = &queue.entries[2];
    let expected_discount = queue.gamma.powf(delay as f64);
    assert!((delayed.discounted_reward - reward * expected_discount).abs() < 1e-12);
    assert!((delayed.discounted_pulls - expected_discount).abs() < 1e-12);
    assert!((delayed.discounted_reward / delayed.discounted_pulls - reward).abs() < 1e-12);
    assert!((immediate.discounted_reward - reward).abs() < 1e-12);
}

#[test]
fn test_pkg148_leontief_cascade_boost_changes_next_assignments() {
    let priors = real_priors();
    let generation = real_generation();
    let fixture = real_edge_fixture();
    let contagion = solve_sparse_leontief_contagion(
        &fixture.nodes,
        &fixture.edges,
        &fixture.direct,
        &fixture.leverage,
        0.85,
        200,
        1e-12,
    )
    .expect("contagion solve");

    // Real Top-K cascade protocol join (same rule as the Python planner).
    let top_protocols: Vec<String> = contagion
        .top_k_cascade(8)
        .iter()
        .filter_map(|(node, _)| fixture.protocols.get(node).cloned())
        .collect();
    assert!(!top_protocols.is_empty());
    let mut boosts: HashMap<String, f64> = HashMap::new();
    let mut boosted_rows = 0usize;
    for prior in &priors {
        let matches = top_protocols
            .iter()
            .any(|protocol| protocol_tokens_match(protocol, &prior.doc_package_key));
        if matches {
            boosted_rows += 1;
            boosts.insert(
                execution_target_key(&prior.doc_package_key, &prior.module_fn),
                1.0,
            );
            boosts.insert(prior.doc_package_key.clone(), 1.0);
        }
    }
    assert!(
        boosted_rows > 0,
        "the real cascade top-K must join real prior protocols"
    );

    let mut with_boost = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation.clone(),
        &HashMap::new(),
        &HashMap::new(),
        &boosts,
    )
    .expect("boosted queue");
    let mut baseline = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation,
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("baseline queue");

    let steps = with_boost.entries.len() + 12;
    let mut with_keys: Vec<String> = Vec::with_capacity(steps);
    for _ in 0..steps {
        with_keys.push(with_boost.select_next_with_reason().expect("selection").0);
    }
    let mut base_keys: Vec<String> = Vec::with_capacity(steps);
    for _ in 0..steps {
        base_keys.push(baseline.select_next_with_reason().expect("selection").0);
    }
    assert_ne!(
        with_keys, base_keys,
        "the real cascade boost must change the next audit assignments"
    );

    // First-occurrence rank comparison (the position of the NEXT assignment).
    let mut rank_with: HashMap<&str, usize> = HashMap::new();
    for (i, key) in with_keys.iter().enumerate() {
        rank_with.entry(key.as_str()).or_insert(i);
    }
    let mut rank_base: HashMap<&str, usize> = HashMap::new();
    for (i, key) in base_keys.iter().enumerate() {
        rank_base.entry(key.as_str()).or_insert(i);
    }
    let boosted_targets: Vec<String> = with_boost
        .entries
        .iter()
        .filter(|e| e.leontief_cascade_boost > 0.0)
        .map(|e| e.target_key.clone())
        .collect();
    let improved = boosted_targets
        .iter()
        .filter(|key| {
            rank_with
                .get(key.as_str())
                .zip(rank_base.get(key.as_str()))
                .is_some_and(|(w, b)| w < b)
        })
        .count();
    let seen = boosted_targets
        .iter()
        .filter(|key| rank_with.contains_key(key.as_str()))
        .count();
    assert!(
        seen > 0,
        "boosted real targets must appear in the assignment order"
    );
    assert!(
        improved == seen,
        "every visible boosted real target must move up in priority (improved {improved} of {seen})"
    );
    println!(
        "[PKG-148 leontief effect] boosted_rows={} boosted_targets={} improved={} head_with={:?} head_base={:?}",
        boosted_rows,
        boosted_targets.len(),
        improved,
        &with_keys[..4.min(with_keys.len())],
        &base_keys[..4.min(base_keys.len())]
    );
}

#[test]
fn test_pkg148_ucb1_exploitation_favors_rewarded_top_priority_target() {
    let priors = real_priors();
    let generation = real_generation();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation,
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("queue");
    // Top of the prioritized queue = first next audit assignment.
    let top_key = queue.entries[0].target_key.clone();
    let steps = queue.entries.len() + 120;
    let mut exploitation_counts: HashMap<String, u64> = HashMap::new();
    for _ in 0..steps {
        let (key, is_exploration) = queue.select_next_with_reason().expect("selection");
        if !is_exploration {
            *exploitation_counts.entry(key.clone()).or_default() += 1;
        }
        if key == top_key {
            queue
                .record_reward(&top_key, 1.0, queue.total_steps)
                .expect("reward");
        }
    }
    let top_count = exploitation_counts.get(&top_key).copied().unwrap_or(0);
    let best_other = exploitation_counts
        .iter()
        .filter(|(key, _)| *key != &top_key)
        .map(|(_, count)| *count)
        .max()
        .unwrap_or(0);
    assert!(
        top_count > 0,
        "the rewarded top-priority target must be exploited"
    );
    assert!(
        top_count > best_other,
        "the rewarded top-priority target must be the modal exploitation choice ({top_count} vs {best_other})"
    );
    println!(
        "[PKG-148 ucb1 exploitation] top_count={} best_other={} distinct={}",
        top_count,
        best_other,
        exploitation_counts.len()
    );
}

#[test]
fn test_pkg148_sophia_dead_end_and_calibration_only_fail_closed() {
    let priors = real_priors();
    let generation = real_generation();
    assert!(is_sophia_dead_end_verdict("dead_end_refuted"));
    assert!(is_sophia_dead_end_verdict("WITNESS_REJECTED_FP"));
    assert!(!is_sophia_dead_end_verdict("ACCEPTED_VERIFIED"));
    assert!(is_calibration_only_provenance("CALIBRATION_ONLY"));
    assert!(is_calibration_only_provenance("CALIBRATION_HARNESS"));
    assert!(is_calibration_only_provenance("CALIB-07"));
    assert!(!is_calibration_only_provenance("BYTECODE_GROUNDED_SMT2"));

    // Quarantine the three highest real primal-effort targets via Sophia
    // dead-end verdicts and two further real targets via calibration provenance.
    let reference = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation.clone(),
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("reference queue");
    let mut verdicts: HashMap<String, String> = HashMap::new();
    for entry in reference.top_k_cascade(3) {
        verdicts.insert(entry.target_key.clone(), "dead_end_refuted".to_string());
    }
    let mut provenance: HashMap<String, String> = HashMap::new();
    for entry in &reference.entries {
        if !verdicts.contains_key(&entry.target_key) && provenance.len() < 2 {
            let value = if provenance.is_empty() {
                "CALIBRATION_ONLY"
            } else {
                "CALIBRATION_HARNESS"
            };
            provenance.insert(entry.target_key.clone(), value.to_string());
        }
    }
    assert!(provenance.values().any(|value| value == "CALIBRATION_ONLY"));
    assert!(provenance
        .values()
        .any(|value| value == "CALIBRATION_HARNESS"));
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation,
        &verdicts,
        &provenance,
        &HashMap::new(),
    )
    .expect("filtered queue");
    assert_eq!(
        queue.quarantined.len(),
        5,
        "3 Sophia + 2 calibration-provenance quarantines expected"
    );
    assert_eq!(
        queue
            .quarantined
            .iter()
            .filter(|q| q.reason == QueueDropReason::SophiaDeadEndRefuted)
            .count(),
        3
    );
    assert_eq!(
        queue
            .quarantined
            .iter()
            .filter(|q| q.reason == QueueDropReason::CalibrationOnlyProvenance)
            .count(),
        2
    );
    assert_eq!(queue.entries.len(), reference.entries.len() - 5);

    let steps = 2 * queue.entries.len() + 40;
    for _ in 0..steps {
        let (key, _) = queue.select_next_with_reason().expect("selection");
        assert!(
            !verdicts.contains_key(&key),
            "Sophia dead-end targets must never be prioritized (got {key})"
        );
        assert!(
            !provenance.contains_key(&key),
            "calibration targets must never be prioritized (got {key})"
        );
    }
}

#[test]
fn test_pkg148_fully_quarantined_queue_is_defined_empty() {
    let priors = real_priors();
    let verdicts: HashMap<String, String> = priors
        .iter()
        .map(|prior| (prior.module_fn.clone(), "dead_end_refuted".to_string()))
        .collect();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        real_generation(),
        &verdicts,
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("fully quarantined queue");
    assert!(queue.entries.is_empty());
    assert_eq!(queue.quarantined.len(), priors.len());
    assert!(queue.select_next_with_reason().is_none());
    assert!(queue.top_k_cascade(1).is_empty());
}

#[test]
fn test_pkg148_reader_receipts_fail_closed() {
    let priors = real_priors();
    let generation = real_generation();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        generation,
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("queue");
    for _ in 0..24 {
        queue.select_next_with_reason().expect("selection");
    }
    let consumed = queue.consumed_order.clone();
    let exploration = queue.reserve_pulls;

    // Positive: full coverage with exact exploration accounting verifies OK.
    let receipt = queue
        .issue_reader_receipt("pkg148-rust-reader", &consumed, exploration, None)
        .expect("receipt issuance");
    assert_eq!(queue.verify_reader_receipts(&[receipt.clone()]), Ok(()));

    // Negative: no receipts for a consumed queue.
    assert_eq!(
        queue.verify_reader_receipts(&[]),
        Err(ReaderReceiptError::EmptyReceiptsForConsumedQueue)
    );

    // Negative: stale generation (checkpoint_seq - 1).
    let mut stale = receipt.clone();
    stale.checkpoint_seq -= 1;
    assert!(matches!(
        queue.verify_reader_receipts(&[stale]),
        Err(ReaderReceiptError::GenerationCheckpointMismatch { .. })
    ));

    // Negative: mismatched snapshot sha.
    let mut wrong_sha = receipt.clone();
    let flip = if wrong_sha.snapshot_sha256.starts_with('0') {
        '1'
    } else {
        '0'
    };
    wrong_sha.snapshot_sha256 = format!("{flip}{}", &wrong_sha.snapshot_sha256[1..]);
    assert!(matches!(
        queue.verify_reader_receipts(&[wrong_sha]),
        Err(ReaderReceiptError::GenerationShaMismatch { .. })
    ));

    // Negative: gamma mismatch.
    let mut wrong_gamma = receipt.clone();
    wrong_gamma.gamma = 0.90;
    assert!(matches!(
        queue.verify_reader_receipts(&[wrong_gamma]),
        Err(ReaderReceiptError::GammaMismatch { .. })
    ));

    for non_finite in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
        let mut invalid_gamma = receipt.clone();
        invalid_gamma.gamma = non_finite;
        assert!(matches!(
            queue.verify_reader_receipts(&[invalid_gamma]),
            Err(ReaderReceiptError::GammaMismatch { .. })
        ));
    }

    // Negative: unknown consumed target.
    let mut unknown = receipt.clone();
    unknown
        .consumed_target_keys
        .push("not-a-real-target".to_string());
    assert!(matches!(
        queue.verify_reader_receipts(&[unknown]),
        Err(ReaderReceiptError::UnknownConsumedTarget(_))
    ));

    // Negative: missing coverage of the last consumed target.
    let mut partial = receipt.clone();
    partial.consumed_target_keys.pop();
    assert!(matches!(
        queue.verify_reader_receipts(&[partial]),
        Err(ReaderReceiptError::MissingReceiptCoverage(_))
    ));

    // Negative: exploration reserve accounting mismatch.
    let mut under = receipt.clone();
    if under.exploration_pulls > 0 {
        under.exploration_pulls -= 1;
    } else {
        under.exploration_pulls += 1;
    }
    assert!(matches!(
        queue.verify_reader_receipts(&[under]),
        Err(ReaderReceiptError::ExplorationReserveAccountingMismatch { .. })
    ));

    let mut wrong_total = receipt.clone();
    wrong_total.total_steps += 1;
    assert!(matches!(
        queue.verify_reader_receipts(&[wrong_total]),
        Err(ReaderReceiptError::InvalidReceipt(detail)) if detail.contains("total_steps_mismatch")
    ));

    assert!(matches!(
        queue.verify_reader_receipts(&[receipt.clone(), receipt.clone()]),
        Err(ReaderReceiptError::InvalidReceipt(detail)) if detail.contains("receipt_coverage_overlap")
    ));

    // Negative: issuance itself fails closed.
    assert!(queue
        .issue_reader_receipt("reader", &["not-a-real-target".to_string()], 0, None)
        .is_err());
    assert!(queue
        .issue_reader_receipt("  ", &consumed, exploration, None)
        .is_err());
}

#[test]
fn test_pkg148_receipts_cover_every_selection_index_not_only_target_set() {
    let priors = real_priors();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors[..1],
        real_generation(),
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("single-entry queue");
    let (target_key, _) = queue.select_next_with_reason().expect("step 1");
    let first = queue
        .issue_reader_receipt("reader-a", &[target_key.clone()], 1, None)
        .expect("first receipt");
    assert_eq!(
        queue.select_next_with_reason().expect("step 2").0,
        target_key
    );
    let second_exploration = u64::from(*queue.exploration_history.last().expect("history"));
    let second = queue
        .issue_reader_receipt("reader-b", &[target_key], second_exploration, None)
        .expect("second receipt");
    assert_eq!(
        queue.verify_reader_receipts(&[first.clone(), second.clone()]),
        Ok(())
    );

    // The target set is fully covered by this forged receipt, but step 1 is not.
    let mut forged = second;
    forged.exploration_pulls = queue.reserve_pulls;
    assert!(matches!(
        queue.verify_reader_receipts(&[forged]),
        Err(ReaderReceiptError::MissingReceiptCoverage(missing))
            if missing.first().is_some_and(|entry| entry.starts_with("1:"))
    ));
    assert!(matches!(
        queue.verify_reader_receipts(&[first.clone(), first]),
        Err(ReaderReceiptError::InvalidReceipt(detail)) if detail.contains("receipt_coverage_overlap: step 1")
    ));
}

#[test]
fn test_pkg148_delayed_receipt_pins_its_own_end_step_not_the_latest_selection() {
    let priors = real_priors();
    let mut queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors[..3],
        real_generation(),
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("three-entry queue");

    // Batch A: the initial probes (steps 1..=3).
    let mut batch_a: Vec<String> = Vec::new();
    let mut exploration_a = 0u64;
    for _ in 0..3 {
        let (key, is_exploration) = queue.select_next_with_reason().expect("batch A selection");
        batch_a.push(key);
        exploration_a += u64::from(is_exploration);
    }
    let end_step_a = queue.total_steps;

    // Batch B: two further selections (steps 4..=5) BEFORE receipt A is
    // issued - receipt A is therefore DELAYED past selection B.
    let mut batch_b: Vec<String> = Vec::new();
    let mut exploration_b = 0u64;
    for _ in 0..2 {
        let (key, is_exploration) = queue.select_next_with_reason().expect("batch B selection");
        batch_b.push(key);
        exploration_b += u64::from(is_exploration);
    }
    let end_step_b = queue.total_steps;
    assert!(end_step_b > end_step_a);

    // CR4: the DELAYED receipt A pins its own captured end step, so the
    // verifier maps batch A onto exactly the steps of batch A - not onto
    // the steps of selection B.
    let delayed_a = queue
        .issue_reader_receipt("reader-a", &batch_a, exploration_a, Some(end_step_a))
        .expect("delayed receipt A with its captured end step");
    assert_eq!(delayed_a.total_steps, end_step_a);
    let receipt_b = queue
        .issue_reader_receipt("reader-b", &batch_b, exploration_b, Some(end_step_b))
        .expect("receipt B issued at its own boundary");
    assert_eq!(
        queue.verify_reader_receipts(&[delayed_a.clone(), receipt_b.clone()]),
        Ok(())
    );
    // Backward compatibility: a boundary receipt without an explicit end
    // step keeps the pre-CR4 semantics (current total_steps) and the pair
    // still verifies.
    let boundary_b = queue
        .issue_reader_receipt("reader-b2", &batch_b, exploration_b, None)
        .expect("boundary receipt without an explicit end step");
    assert_eq!(boundary_b.total_steps, end_step_b);
    assert_eq!(
        queue.verify_reader_receipts(&[delayed_a, boundary_b]),
        Ok(())
    );

    // WITHOUT the captured end step the delayed receipt A carries the
    // queue's CURRENT total_steps, so the verifier maps batch A onto the
    // steps of selection B (the pre-CR4 mis-mapping): verification must
    // fail instead of silently attributing batch A's consumption to B.
    let misaged_a = queue
        .issue_reader_receipt("reader-a3", &batch_a, exploration_a, None)
        .expect("old-style delayed receipt without an end step");
    assert_eq!(misaged_a.total_steps, end_step_b);
    assert!(matches!(
        queue.verify_reader_receipts(&[misaged_a, receipt_b]),
        Err(ReaderReceiptError::InvalidReceipt(detail))
            if detail.contains("receipt_coverage_overlap")
    ));

    // Issuance itself fails closed on impossible captured end steps: an end
    // step that cannot cover the batch, and an end step beyond the queue's
    // completed steps.
    assert!(queue
        .issue_reader_receipt("reader-x", &batch_a, exploration_a, Some(2))
        .is_err());
    assert!(queue
        .issue_reader_receipt("reader-x", &batch_a, exploration_a, Some(end_step_b + 1))
        .is_err());
}

// ===========================================================================
// PKG-148 CR4: uniform execution_target_key - never double-prefix an already
// qualified target key; every qualification of the same audit target maps to
// exactly one queue identity.
// ===========================================================================

#[test]
fn test_pkg148_execution_target_key_is_uniform_and_never_double_prefixes() {
    // Plain qualification (protocol, module::function).
    assert_eq!(
        execution_target_key("cetus_clmm", "pool::flash_swap"),
        "cetus_clmm::pool::flash_swap"
    );
    // module_fn already carries the full qualified key: never double-prefix.
    assert_eq!(
        execution_target_key("cetus_clmm", "cetus_clmm::pool::flash_swap"),
        "cetus_clmm::pool::flash_swap"
    );
    // doc_package_key already ends with the function: it IS the complete key.
    assert_eq!(
        execution_target_key("cetus_clmm::pool::flash_swap", "flash_swap"),
        "cetus_clmm::pool::flash_swap"
    );
    // Trailing/leading segment overlap: merge instead of duplicating.
    assert_eq!(
        execution_target_key("cetus_clmm::pool", "pool::flash_swap"),
        "cetus_clmm::pool::flash_swap"
    );
    // Case-insensitive qualification detection keeps the func spelling.
    assert_eq!(
        execution_target_key("Cetus_CLMM", "CETUS_CLMM::pool::flash_swap"),
        "CETUS_CLMM::pool::flash_swap"
    );
    assert_eq!(
        execution_target_key("cetus_clmm", "CETUS_CLMM::POOL::FLASH_SWAP"),
        "CETUS_CLMM::POOL::FLASH_SWAP"
    );
    // Empty sides fall through unchanged.
    assert_eq!(
        execution_target_key("", "pool::flash_swap"),
        "pool::flash_swap"
    );
    assert_eq!(execution_target_key("cetus_clmm", ""), "cetus_clmm");
    // Unrelated components still concatenate canonically.
    assert_eq!(
        execution_target_key("navi_prime", "lending::borrow"),
        "navi_prime::lending::borrow"
    );
}

#[test]
fn test_pkg148_queue_dedupes_double_identity_qualifications() {
    let mk = |doc: &str, func: &str, prior: f64| LeontiefAtlasPrior {
        doc_package_key: doc.to_string(),
        move_package_digest: format!("0xdigest_{doc}_{func}"),
        module_fn: func.to_string(),
        stage_effort_x: 0.4,
        adjoint_y: 0.3,
        bounded_e1_prior: prior,
        spectral_radius_hat: 0.5,
        kappa_cond: 2.0,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    };
    // The SAME audit target expressed through four different qualifications
    // plus one unrelated target.
    let priors = vec![
        mk("cetus_clmm", "pool::flash_swap", 0.12),
        mk("cetus_clmm", "cetus_clmm::pool::flash_swap", 0.10),
        mk("cetus_clmm::pool::flash_swap", "flash_swap", 0.08),
        mk("cetus_clmm::pool", "pool::flash_swap", 0.11),
        mk("navi_prime", "lending::borrow", 0.09),
    ];
    let queue = LeontiefSparseUcb1Queue::from_leontief_priors(
        &priors,
        real_generation(),
        &HashMap::new(),
        &HashMap::new(),
        &HashMap::new(),
    )
    .expect("queue must build from the qualification variants");

    // Exactly one queue identity per audit target (no double identity).
    assert_eq!(queue.entries.len(), 2);
    let cetus = queue
        .entries
        .iter()
        .find(|e| e.target_key == "cetus_clmm::pool::flash_swap")
        .expect("the uniform execution_target_key must exist exactly once");
    assert_eq!(cetus.doc_package_key, "cetus_clmm");
    assert_eq!(
        cetus.move_package_digest,
        "0xdigest_cetus_clmm_pool::flash_swap"
    );
    // Duplicate rows keep the strictly higher bounded_e1_prior (0.12).
    assert!((cetus.bounded_e1_prior - 0.12).abs() < 1e-12);
    assert_eq!(
        queue.deduped_count, 3,
        "three duplicate qualifications deduped"
    );
    assert!(queue
        .entries
        .iter()
        .any(|e| e.target_key == "navi_prime::lending::borrow"));
    assert!(queue.quarantined.is_empty());
}
