"""PKG-148 regression: real Leontief contagion + Sparse UCB1 audit-queue prioritization.

Strictly read-only against the versioned static JSON exports:
- data/memory/leontief_atlas_priors.json/.sbf/.arrow (real prior generation)
- data/cloud_results_backup/neo4j/rel_DUAL_GRAPH_EDGE.json (real DualGraph edges)

The ignored Arrow sibling is materialized below pytest's temporary directory
with the canonical encoder and the unchanged JSON generation.  This keeps clean
CI checkouts independent of a developer's local generated Arrow file without
writing into the repository or changing the real prior oracle.

No production DB/VM access, no synthetic graph topology, no altered oracle: the
Primal/Adjoint contagion systems are solved with the unmodified
nonlinear_graph_engine oracle (Guards 1..5 fail-closed). Sophia verdict and
CALIBRATION_ONLY/CALIBRATION_HARNESS provenance maps applied to the queue are
filter fixtures over real target keys; no production verdict is claimed.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import struct
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from research.quality_atlas.release_learning import (
    PKG148_EXPLORATION_RESERVE_RATIO,
    PKG148_UCB_GAMMA,
    REAL_DUAL_GRAPH_RELS_REL_PATH,
    REAL_LEONTIEF_PRIORS_REL_PATH,
    DiscountedUcb1AuditQueue,
    InputError,
    build_cascade_protocol_boosts,
    is_calibration_only_provenance,
    is_sophia_dead_end_verdict,
    load_real_dual_graph_edges,
    load_real_leontief_atlas_priors,
    normalized_protocol_token,
    plan_next_audit_assignments,
    protocol_tokens_match,
    solve_real_edge_leontief_contagion,
    write_canonical_leontief_sbf_and_arrow,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def export_root(tmp_path_factory):
    """Create an isolated complete export from the versioned real JSON inputs."""
    root = tmp_path_factory.mktemp("pkg148_real_export")
    priors_json = root / REAL_LEONTIEF_PRIORS_REL_PATH
    priors_sbf = priors_json.with_suffix(".sbf")
    edges_json = root / REAL_DUAL_GRAPH_RELS_REL_PATH
    priors_json.parent.mkdir(parents=True, exist_ok=True)
    edges_json.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / REAL_LEONTIEF_PRIORS_REL_PATH, priors_json)
    shutil.copyfile((ROOT / REAL_LEONTIEF_PRIORS_REL_PATH).with_suffix(".sbf"), priors_sbf)
    shutil.copyfile(ROOT / REAL_DUAL_GRAPH_RELS_REL_PATH, edges_json)

    source = load_real_leontief_atlas_priors(ROOT)
    # Keep the source JSON/SBF byte-identical.  Only the missing, git-ignored
    # Arrow sibling is rebuilt; the writer derives the same deterministic
    # generation from the source snapshot/checkpoint and preserves all guards.
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("SHADOW_LEONTIEF_WRITER_LOCK_ROOT", str(root))
        write_canonical_leontief_sbf_and_arrow(
            source["priors"],
            arrow_path=priors_json.with_suffix(".arrow"),
            checkpoint_seq=source["checkpoint_seq"],
            snapshot_sha256=source["snapshot_sha256"],
            imported_at=source.get("imported_at"),
            describes_code_at=source.get("describes_code_at"),
            modeled_effect_lag=source.get("modeled_effect_lag", "1_tick"),
            metadata=source.get("metadata"),
        )
    return root


@pytest.fixture(scope="module")
def envelope(export_root):
    return load_real_leontief_atlas_priors(export_root)


@pytest.fixture(scope="module")
def edge_records(export_root):
    return load_real_dual_graph_edges(export_root)


@pytest.fixture(scope="module")
def contagion(edge_records):
    return solve_real_edge_leontief_contagion(edge_records)


def _generation(envelope):
    return {
        "snapshot_sha256": envelope["snapshot_sha256"],
        "checkpoint_seq": envelope["checkpoint_seq"],
    }


def test_real_export_generation_identity_across_json_sbf_arrow(envelope, export_root):
    priors_json = export_root / REAL_LEONTIEF_PRIORS_REL_PATH
    priors_sbf = priors_json.with_suffix(".sbf")
    priors_arrow = priors_json.with_suffix(".arrow")
    edges_json = export_root / REAL_DUAL_GRAPH_RELS_REL_PATH
    for path in (priors_json, priors_sbf, priors_arrow, edges_json):
        assert path.is_file(), f"current export artifact missing: {path}"
    assert priors_json.read_bytes() == (ROOT / REAL_LEONTIEF_PRIORS_REL_PATH).read_bytes()
    assert priors_sbf.read_bytes() == (ROOT / REAL_LEONTIEF_PRIORS_REL_PATH).with_suffix(".sbf").read_bytes()

    sbf = priors_sbf.read_bytes()
    assert sbf[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    assert sbf[16:48].hex() == envelope["snapshot_sha256"]
    checkpoint, _published_ns, record_count = struct.unpack_from("<QQI", sbf, 48)
    assert checkpoint == envelope["checkpoint_seq"] > 0
    assert record_count == len(envelope["priors"])
    assert sbf[-40:-32] == b"SBF_END1"
    assert sbf[-32:] == hashlib.sha256(sbf[:-40] + b"SBF_END1").digest()

    with pa.memory_map(str(priors_arrow), "r") as source:
        table = ipc.open_file(source).read_all()
    assert table.schema.metadata[b"snapshot_sha256"].decode() == envelope["snapshot_sha256"]
    assert table.schema.metadata[b"checkpoint_seq"] == str(envelope["checkpoint_seq"]).encode()
    assert table.num_rows == len(envelope["priors"])
    assert all(0.0 < float(value) <= 0.20 for value in table["bounded_e1_prior"].to_pylist())


def test_primal_adjoint_residuum_and_guards_on_real_edges(contagion):
    # Real DualGraph topology from the current export.
    assert contagion["edges"] >= 80
    assert contagion["nodes"] >= 120
    assert contagion["cross_protocol_edges"] >= 3

    # Guards 1..3 on the real system.
    assert contagion["spectral_radius"] < 1.0 - 1e-10
    assert contagion["condition_bound"] <= 1e12
    assert all(value >= -1e-9 for value in contagion["total_effort"].values())
    assert all(value >= -1e-9 for value in contagion["adjoint"].values())

    # Guard 4: relative L1 and L-inf residuum for Primal and Adjoint.
    assert contagion["primal_rel_l1"] <= 1e-9
    assert contagion["primal_rel_linf"] <= 1e-9
    assert contagion["adjoint_rel_l1"] <= 1e-9
    assert contagion["adjoint_rel_linf"] <= 1e-9

    # Real cascade effect: downstream exposure strictly above direct exposure.
    positive_gains = [gain for gain in contagion["cascade_gains"] if gain["gain"] > 1e-12]
    assert positive_gains, "real-edge cascade must amplify at least one downstream target"
    best = max(positive_gains, key=lambda gain: gain["gain"])
    assert best["after_cascade"] > best["direct"]

    # Top-K cascade ordering strictly descending in total effort.
    top = contagion["top_k_cascade"]
    assert len(top) >= 8
    efforts = [entry["total_effort"] for entry in top]
    assert efforts == sorted(efforts, reverse=True)


def test_top_k_cascade_nodes_carry_real_inbound_edges(contagion, edge_records):
    in_degree: dict[str, int] = {}
    for record in edge_records:
        if record["rel_type"] == "DUAL_GRAPH_EDGE":
            in_degree[record["target_id"]] = in_degree.get(record["target_id"], 0) + 1
    top_nodes = [entry["node"] for entry in contagion["top_k_cascade"]]
    assert top_nodes, "top-K cascade must not be empty"
    for node in top_nodes:
        assert in_degree.get(node, 0) >= 1, f"top-K node {node} must have real inbound edges"


def test_discounted_ucb1_gamma_reserve_and_decay_on_real_priors(envelope):
    queue = DiscountedUcb1AuditQueue(envelope["priors"], generation=_generation(envelope))
    assert queue.gamma == PKG148_UCB_GAMMA == 0.95
    assert queue.exploration_reserve_ratio == PKG148_EXPLORATION_RESERVE_RATIO == 0.15
    assert queue.quarantined == [], "the real export must pass all guards"
    assert queue.entries

    for entry in queue.entries:
        assert 0.0 < entry["bounded_e1_prior"] <= 0.20
        assert entry["spectral_radius_hat"] < 1.0 - 1e-10
        assert 0.0 < entry["kappa_cond"] <= 1e12

    steps = 2 * len(queue.entries) + 40
    for _ in range(steps):
        queue.select_next_with_reason()
    assert queue.total_steps == steps
    assert len(queue.consumed_order) == steps
    assert len(set(queue.consumed_order)) == len(queue.entries)

    ratio = queue.exploration_ratio()
    assert ratio >= 0.15 - 1.0 / steps

    sum_raw = sum(entry["raw_pulls"] for entry in queue.entries)
    sum_discounted = math.fsum(entry["discounted_pulls"] for entry in queue.entries)
    assert sum_discounted < sum_raw, "gamma=0.95 decay must stay active"
    assert any(
        entry["raw_pulls"] == 1 and entry["discounted_pulls"] < 0.5
        for entry in queue.entries
    ), "an early single probe must decay under gamma=0.95"

    top = queue.top_k_cascade(5)
    efforts = [entry["stage_effort_x"] for entry in top]
    assert efforts == sorted(efforts, reverse=True)

    first_key = queue.consumed_order[0]
    with pytest.raises(InputError, match="reward"):
        queue.record_reward(first_key, 1.5, steps)
    with pytest.raises(InputError, match="unknown queue target"):
        queue.record_reward("no-such-target", 1.0, steps)
    with pytest.raises(InputError, match="anti-lookahead"):
        queue.record_reward(first_key, 0.5, 0)
    with pytest.raises(InputError, match="future reward"):
        queue.record_reward(first_key, 1.0, steps + 1)
    last_key = queue.consumed_order[-1]
    queue.record_reward(last_key, 1.0, steps)
    with pytest.raises(InputError, match="stale reward"):
        queue.record_reward(last_key, 1.0, steps)


def test_reward_requires_latest_open_selection_and_no_future_step(envelope):
    queue = DiscountedUcb1AuditQueue(envelope["priors"][:1], generation=_generation(envelope))
    target_key = queue.entries[0]["target_key"]
    with pytest.raises(InputError, match="latest open selection"):
        queue.record_reward(target_key, 1.0, 0)

    assert queue.select_next_with_reason()[0] == target_key
    with pytest.raises(InputError, match="future reward"):
        queue.record_reward(target_key, 1.0, 2)

    # Reselecting the arm closes the earlier, still-unrewarded selection.
    assert queue.select_next_with_reason()[0] == target_key
    with pytest.raises(InputError, match="anti-lookahead"):
        queue.record_reward(target_key, 1.0, 1)
    queue.record_reward(target_key, 0.75, 2)
    with pytest.raises(InputError, match="stale reward"):
        queue.record_reward(target_key, 0.75, 2)


def test_delayed_reward_is_discounted_to_open_selection_step(envelope):
    queue = DiscountedUcb1AuditQueue(
        envelope["priors"][:3], generation=_generation(envelope)
    )
    target_keys = [entry["target_key"] for entry in queue.entries]
    for expected_key in target_keys:
        assert queue.select_next_with_reason()[0] == expected_key

    reward = 0.8
    queue.record_reward(target_keys[0], reward, 1)
    queue.record_reward(target_keys[2], reward, 3)

    delay = queue.total_steps - 1
    assert delay == 2
    delayed = queue.entries[0]
    immediate = queue.entries[2]
    assert math.isclose(
        delayed["discounted_reward"], reward * queue.gamma**delay, abs_tol=1e-12
    )
    assert math.isclose(delayed["discounted_pulls"], queue.gamma**delay, abs_tol=1e-12)
    assert math.isclose(
        delayed["discounted_reward"] / delayed["discounted_pulls"], reward, abs_tol=1e-12
    )
    assert math.isclose(immediate["discounted_reward"], reward, abs_tol=1e-12)


def test_leontief_cascade_boost_changes_next_audit_assignments(envelope, contagion):
    boost_info = build_cascade_protocol_boosts(contagion, envelope["priors"])
    assert boost_info["matched_prior_rows"] > 0

    queue = DiscountedUcb1AuditQueue(
        envelope["priors"],
        generation=_generation(envelope),
        cascade_boosts=boost_info["boosts"],
    )
    baseline = DiscountedUcb1AuditQueue(envelope["priors"], generation=_generation(envelope))
    steps = len(queue.entries) + 12
    with_keys = [queue.select_next_with_reason()[0] for _ in range(steps)]
    base_keys = [baseline.select_next_with_reason()[0] for _ in range(steps)]

    assert with_keys != base_keys, "the real cascade boost must change the assignment order"

    def first_ranks(sequence):
        ranks: dict[str, int] = {}
        for index, key in enumerate(sequence):
            ranks.setdefault(key, index)
        return ranks

    rank_with = first_ranks(with_keys)
    rank_base = first_ranks(base_keys)
    boosted = [entry["target_key"] for entry in queue.entries if entry["leontief_cascade_boost"] > 0.0]
    deltas = {key: rank_base.get(key, steps) - rank_with.get(key, steps) for key in boosted}
    assert deltas, "the real cascade must join at least one real prior target"
    assert all(delta > 0 for delta in deltas.values()), (
        "every boosted real target must strictly improve its next-assignment rank"
    )


def test_sophia_dead_end_and_calibration_only_filters_fail_closed(envelope):
    assert is_sophia_dead_end_verdict("dead_end_refuted")
    assert is_sophia_dead_end_verdict("WITNESS_REJECTED_FP")
    assert not is_sophia_dead_end_verdict("ACCEPTED_VERIFIED")
    assert is_calibration_only_provenance("CALIBRATION_ONLY")
    assert is_calibration_only_provenance("CALIBRATION_HARNESS")
    assert is_calibration_only_provenance("CALIB-07")
    assert not is_calibration_only_provenance("BYTECODE_GROUNDED_SMT2")

    reference = DiscountedUcb1AuditQueue(envelope["priors"], generation=_generation(envelope))
    verdicts = {
        entry["target_key"]: "dead_end_refuted" for entry in reference.top_k_cascade(3)
    }
    provenance: dict[str, str] = {}
    for entry in reference.entries:
        if entry["target_key"] not in verdicts and len(provenance) < 2:
            value = "CALIBRATION_ONLY" if not provenance else "CALIBRATION_HARNESS"
            provenance[entry["target_key"]] = value
    assert set(provenance.values()) == {"CALIBRATION_ONLY", "CALIBRATION_HARNESS"}

    queue = DiscountedUcb1AuditQueue(
        envelope["priors"],
        generation=_generation(envelope),
        sophia_verdicts=verdicts,
        provenance=provenance,
    )
    assert len(queue.quarantined) == 5
    reasons = [item["reason"] for item in queue.quarantined]
    assert reasons.count("sophia_dead_end_refuted") == 3
    assert reasons.count("calibration_only_provenance") == 2
    assert len(queue.entries) == len(reference.entries) - 5

    steps = 2 * len(queue.entries) + 40
    for _ in range(steps):
        target_key, _ = queue.select_next_with_reason()
        assert target_key not in verdicts, "Sophia dead-end target must never be prioritized"
        assert target_key not in provenance, "calibration target must never be prioritized"


def test_reader_receipts_fail_closed_on_real_generation(envelope):
    queue = DiscountedUcb1AuditQueue(envelope["priors"], generation=_generation(envelope))
    for _ in range(24):
        queue.select_next_with_reason()
    consumed = list(queue.consumed_order)
    exploration = queue.reserve_pulls

    receipt = queue.issue_reader_receipt("pkg148-python-reader", consumed, exploration)
    queue.verify_reader_receipts([receipt])  # positive path

    with pytest.raises(InputError, match="empty_receipts_for_consumed_queue"):
        queue.verify_reader_receipts([])

    stale = dict(receipt, checkpoint_seq=receipt["checkpoint_seq"] - 1)
    with pytest.raises(InputError, match="generation_checkpoint_mismatch"):
        queue.verify_reader_receipts([stale])

    wrong_first = "0" if receipt["snapshot_sha256"][0] != "0" else "1"
    wrong_sha = dict(receipt, snapshot_sha256=wrong_first + receipt["snapshot_sha256"][1:])
    with pytest.raises(InputError, match="generation_sha_mismatch"):
        queue.verify_reader_receipts([wrong_sha])

    wrong_gamma = dict(receipt, gamma=0.90)
    with pytest.raises(InputError, match="gamma_mismatch"):
        queue.verify_reader_receipts([wrong_gamma])
    for non_finite_gamma in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(InputError, match="gamma_mismatch"):
            queue.verify_reader_receipts([dict(receipt, gamma=non_finite_gamma)])

    unknown = dict(receipt, consumed_target_keys=consumed + ["not-a-real-target"])
    with pytest.raises(InputError, match="unknown_consumed_target"):
        queue.verify_reader_receipts([unknown])

    partial = dict(receipt, consumed_target_keys=consumed[:-1])
    with pytest.raises(InputError, match="missing_receipt_coverage"):
        queue.verify_reader_receipts([partial])

    under = dict(receipt, exploration_pulls=exploration - 1)
    with pytest.raises(InputError, match="exploration_reserve_undercounted"):
        queue.verify_reader_receipts([under])

    wrong_total = dict(receipt, total_steps=receipt["total_steps"] + 1)
    with pytest.raises(InputError, match="total_steps_mismatch"):
        queue.verify_reader_receipts([wrong_total])

    with pytest.raises(InputError, match="receipt_coverage_overlap"):
        queue.verify_reader_receipts([receipt, receipt])

    with pytest.raises(InputError, match="unknown queue target"):
        queue.issue_reader_receipt("reader", ["not-a-real-target"], 0)
    with pytest.raises(InputError, match="reader_id"):
        queue.issue_reader_receipt("   ", consumed, exploration)


def test_reader_receipts_cover_every_selection_index_not_only_target_set(envelope):
    queue = DiscountedUcb1AuditQueue(envelope["priors"][:1], generation=_generation(envelope))
    target_key, _ = queue.select_next_with_reason()
    first = queue.issue_reader_receipt("reader-a", [target_key], 1)
    assert queue.select_next_with_reason()[0] == target_key
    second = queue.issue_reader_receipt(
        "reader-b", [target_key], int(queue.exploration_history[-1])
    )
    queue.verify_reader_receipts([first, second])

    # The target set is fully covered by this forged receipt, but step 1 is not.
    forged = dict(second, exploration_pulls=queue.reserve_pulls)
    with pytest.raises(InputError, match="missing_receipt_coverage: 1:"):
        queue.verify_reader_receipts([forged])
    with pytest.raises(InputError, match="receipt_coverage_overlap: step 1"):
        queue.verify_reader_receipts([first, first])


def test_plan_fails_closed_when_quarantine_leaves_no_queue(envelope, export_root):
    verdicts = {row["module_fn"]: "dead_end_refuted" for row in envelope["priors"]}
    with pytest.raises(InputError, match="queue_empty_after_quarantine"):
        plan_next_audit_assignments(export_root, steps=1, sophia_verdicts=verdicts)


def test_protocol_join_is_deterministic():
    assert protocol_tokens_match("Cetus", "Cetus_CLMM")
    assert protocol_tokens_match("Haedal", "Haedal_LST")
    assert protocol_tokens_match("NAVI_Prime", "navi prime")
    assert not protocol_tokens_match("Cetus", "Scallop")
    assert not protocol_tokens_match("Suilend", "Wormhole_Bridge")
    assert normalized_protocol_token("DeepBook_v3") == "deepbookv3"


def test_demo_top_cascade_rewards_baseline_and_boosted_queue_equally(monkeypatch, envelope, export_root):
    created = []

    class TrackingQueue(DiscountedUcb1AuditQueue):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(
        "research.quality_atlas.release_learning.DiscountedUcb1AuditQueue",
        TrackingQueue,
    )
    report = plan_next_audit_assignments(
        export_root,
        steps=len(envelope["priors"]),
        reward_policy="demo_top_cascade",
    )

    assert report["leontief_effect"]["reward_policy"] == "demo_top_cascade"
    assert len(created) == 2
    boosted, baseline = created
    top_cascade_key = boosted.top_k_cascade(1)[0]["target_key"]
    for queue in (boosted, baseline):
        entry = next(e for e in queue.entries if e["target_key"] == top_cascade_key)
        assert entry["raw_pulls"] > 0, "the demo target must be selected in both queues"
        assert entry["last_reward_step"] > 0, "both queues must receive the same demo reward"
        assert math.isclose(
            entry["discounted_reward"], entry["discounted_pulls"], abs_tol=1e-12
        )


def test_plan_next_audit_assignments_real_report(export_root):
    report = plan_next_audit_assignments(export_root)
    assert report["status"] == "SUCCESS"
    contagion = report["contagion"]
    queue = report["queue"]
    effect = report["leontief_effect"]

    assert report["inputs"]["priors_count"] >= 100
    assert contagion["edges"] >= 80 and contagion["nodes"] >= 120
    assert contagion["primal_rel_l1"] <= 1e-9 and contagion["adjoint_rel_l1"] <= 1e-9
    assert contagion["positive_cascade_gains"] > 0
    assert queue["gamma"] == 0.95 and queue["exploration_reserve_ratio"] == 0.15
    assert queue["exploration_ratio"] >= 0.15 - 1.0 / queue["total_steps"]
    assert queue["gamma_decay_active"] is True
    assert effect["sequences_differ"] is True
    assert effect["improved_boosted_targets"] == effect["boosted_target_count"] > 0
    assert effect["mean_boosted_rank_delta"] > 0
    assert report["receipts"]["verified"] is True

    # Real computation output on real edges (evidence for the collector).
    print(
        json.dumps(
            {
                "contagion": {
                    key: contagion[key]
                    for key in (
                        "nodes",
                        "edges",
                        "cross_protocol_edges",
                        "spectral_radius",
                        "condition_bound",
                        "primal_rel_l1",
                        "adjoint_rel_l1",
                    )
                },
                "top_k_cascade_head": contagion["top_k_cascade"][:3],
                "queue": {
                    key: queue[key]
                    for key in ("entry_count", "total_steps", "reserve_pulls", "exploration_ratio")
                },
                "leontief_effect": {
                    key: effect[key]
                    for key in (
                        "sequences_differ",
                        "improved_boosted_targets",
                        "boosted_target_count",
                        "mean_boosted_rank_delta",
                        "distinct_exploitation_targets",
                    )
                },
            },
            indent=2,
        )
    )
