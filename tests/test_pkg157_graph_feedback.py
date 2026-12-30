"""PKG-157 regression: real Arrow-IPC -> Ladybug -> Leontief/UCB -> next
framework combination feedback loop.

Strictly real inputs, strictly temporary stores:
- the versioned real Leontief Atlas prior export and the real exported
  DualGraph relationships are copied byte-identical into a pytest temp export
  root (no production DB/VM access, no DB/graph resets),
- the Ladybug store, the IPC directory and both bus files live inside the
  pytest temporary directory only,
- the rich L2 Arrow stream is produced by the unmodified real generator,
- the Leontief/UCB stage uses the unmodified PKG-148 oracle over the real
  edges/priors (Guards 1..5, gamma=0.95, 15% exploration reserve,
  reward_policy=zero - no fabricated rewards),
- the fail-closed _blend_jetson_priors_arrow contract is never called or
  modified by this loop.

Assertions are relational against the real export contents (no hardcoded
dummy numbers): measured node/edge counts before/after, deduplication on the
canonical L2 finding identity, a provable queue priority change from the real
cascade boost, deterministic idempotency of the whole second cycle, and a
verified readback of the published UCB1 steering bus generation.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.ladybug_graph_engine import (  # noqa: E402
    CANONICAL_W1_TO_W10_KEYS,
    L2_ARROW_ROW_FIELDS,
    L2_TARGET_KEY_FIELDS,
)
from research.quality_atlas.release_learning import (  # noqa: E402
    REAL_DUAL_GRAPH_RELS_REL_PATH,
    REAL_LEONTIEF_PRIORS_REL_PATH,
)
from scripts.ops.shadow_graph_feedback_loop import (  # noqa: E402
    BUS_FILENAME,
    REPORT_FILENAME,
    SUPER_ARM_FORMAL_TRIPLE,
    SUPER_ARM_ORACLE_PTB,
    run_graph_feedback_cycle,
)


@pytest.fixture(scope="module")
def real_export_root(tmp_path_factory):
    """Isolated, byte-identical copy of the real versioned exports."""
    root = tmp_path_factory.mktemp("pkg157_real_export")
    priors_json = root / REAL_LEONTIEF_PRIORS_REL_PATH
    edges_json = root / REAL_DUAL_GRAPH_RELS_REL_PATH
    priors_json.parent.mkdir(parents=True, exist_ok=True)
    edges_json.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REPO_ROOT / REAL_LEONTIEF_PRIORS_REL_PATH, priors_json)
    shutil.copyfile(
        (REPO_ROOT / REAL_LEONTIEF_PRIORS_REL_PATH).with_suffix(".sbf"),
        priors_json.with_suffix(".sbf"),
    )
    shutil.copyfile(REPO_ROOT / REAL_DUAL_GRAPH_RELS_REL_PATH, edges_json)
    return root


@pytest.fixture(scope="module")
def cycle(tmp_path_factory, real_export_root):
    """One complete real feedback cycle in fully temporary stores."""
    work = tmp_path_factory.mktemp("pkg157_loop")
    report = run_graph_feedback_cycle(
        real_export_root,
        ipc_dir=work / "ipc",
        ladybug_db_path=work / "ladybug_graph_feedback.lbug",
        buffer_pool_mb=128,
    )
    return {
        "report": report,
        "root": real_export_root,
        "ipc": work / "ipc",
        "db": work / "ladybug_graph_feedback.lbug",
    }


def _real_json(name: str):
    return json.loads((REPO_ROOT / name).read_text(encoding="utf-8"))


def test_real_inputs_provenance_and_honest_evidence_limits(cycle):
    report = cycle["report"]
    inputs = report["inputs"]
    real_priors_path = REPO_ROOT / REAL_LEONTIEF_PRIORS_REL_PATH
    real_edges_path = REPO_ROOT / REAL_DUAL_GRAPH_RELS_REL_PATH

    assert inputs["priors_count"] >= 100
    assert inputs["priors_count"] == len(_real_json(REAL_LEONTIEF_PRIORS_REL_PATH)["priors"])
    assert inputs["dual_graph_edges"] >= 80
    assert inputs["dual_graph_edges"] == sum(
        1 for r in _real_json(REAL_DUAL_GRAPH_RELS_REL_PATH) if r.get("rel_type") == "DUAL_GRAPH_EDGE"
    )
    assert inputs["source_priors_sha256"] == hashlib.sha256(real_priors_path.read_bytes()).hexdigest()
    assert inputs["source_edges_sha256"] == hashlib.sha256(real_edges_path.read_bytes()).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", inputs["generation"]["snapshot_sha256"])
    assert inputs["generation"]["checkpoint_seq"] > 0
    assert inputs["input_mode"] == "static_real_exports"
    # the isolated export is byte-identical to the real tracked input
    assert (cycle["root"] / REAL_LEONTIEF_PRIORS_REL_PATH).read_bytes() == real_priors_path.read_bytes()

    # honest evidence limits: this loop is E1 planning/observation only
    assert report["evidence_grade"] == "E1"
    assert report["e2"] == 0 and report["e3"] == 0
    assert report["full_loop_accepted"] is False
    assert report["mainnet_transaction_count"] == 0


def test_arrow_ipc_stream_published_and_migrated_with_canonical_dedup(cycle):
    report = cycle["report"]
    arrow = cycle["ipc"] / "lbug_l2_w1_w10.arrow"
    assert arrow.is_file()
    with pa.memory_map(str(arrow), "r") as src:
        table = ipc.open_stream(src).read_all()
    assert table.num_rows == report["arrow_ipc"]["arrow_rows"] > 0
    assert set(table.schema.names) == set(L2_ARROW_ROW_FIELDS)
    arrow_predicates = set(table["w_predicate"].to_pylist())
    assert arrow_predicates
    assert arrow_predicates <= set(CANONICAL_W1_TO_W10_KEYS)

    # the index companion is published and carries the same corpus identity
    index = json.loads((cycle["ipc"] / "kuzu_l2_w1_w10_index.json").read_text(encoding="utf-8"))
    assert index.get("corpus_sha256") == report["arrow_ipc"]["corpus_sha256"]

    # Arrow -> Ladybug migration: fresh store, real growth
    tracked = report["ladybug"]
    assert tracked["before_tracked_counts"]["node:L2WTargetNode"] == 0
    l2_after = tracked["after_tracked_counts"]["node:L2WTargetNode"]
    assert l2_after > 0

    # dedup: the stored L2 rows are exactly the distinct canonical finding
    # identities over the arrow stream plus the index hint rows (mirroring
    # the migration's own row expansion), never the raw row counts.
    identities = set()
    for row in table.to_pylist():
        identities.add(
            tuple(str(row.get(field) or "").strip() for field in L2_TARGET_KEY_FIELDS)
        )
    for target_key, rec in (index.get("by_target") or {}).items():
        target = str(rec.get("target") or target_key or "").strip()
        module = str(rec.get("module") or "").strip()
        function = str(rec.get("function") or "").strip()
        if not target and module and function:
            target = f"{module}::{function}"
        hints = [str(h) for h in (rec.get("hints") or []) if str(h)] or [""]
        for hint in hints:
            identities.add((hint, target, module))
    raw_rows = table.num_rows + sum(
        len([str(h) for h in (rec.get("hints") or []) if str(h)] or [""])
        for rec in (index.get("by_target") or {}).values()
    )
    assert raw_rows >= len(identities)
    assert l2_after == len(identities)
    assert tracked["read_only_verification"]["migration_receipt_status"] == "OK"
    assert int(tracked["read_only_verification"]["migration_receipt_seq"]) >= 1


def test_dual_graph_materialized_in_ladybug_with_writer_reader_parity(cycle):
    report = cycle["report"]
    tracked = report["ladybug"]
    ingest = tracked["dual_graph_ingest"]
    real_edges = _real_json(REAL_DUAL_GRAPH_RELS_REL_PATH)
    dual = [r for r in real_edges if r.get("rel_type") == "DUAL_GRAPH_EDGE"]

    node_ids = set()
    secprop_records = []
    for record in dual:
        src = record.get("source_props") or {}
        dst = record.get("target_props") or {}
        for props in (src, dst):
            if props.get("node_id"):
                node_ids.add(str(props["node_id"]))
        if src.get("node_label") == "SecurityProperty" and dst.get("node_label") == "Function":
            secprop_records.append(src)

    assert ingest["dual_nodes_merged"] == len(node_ids)
    assert ingest["dual_edges_merged"] == len(dual)
    assert ingest["edges_skipped_missing_endpoint"] == 0
    assert tracked["before_tracked_counts"]["node:DualGraphNode"] == 0
    assert tracked["before_tracked_counts"]["rel:DualGraphEdge"] == 0
    assert tracked["after_tracked_counts"]["node:DualGraphNode"] == len(node_ids)
    assert tracked["after_tracked_counts"]["rel:DualGraphEdge"] == len(dual)
    assert ingest["security_properties_written"] == len(secprop_records)
    assert tracked["after_tracked_counts"]["node:SecurityProperty"] == len(
        {str(p.get("node_id")) for p in secprop_records}
    )
    # measured before/after totals really grew on the real stores
    assert tracked["after_totals"]["nodes"] > tracked["before_totals"]["nodes"]
    assert tracked["after_totals"]["relations"] > tracked["before_totals"]["relations"]
    # read-only verification pass reproduced every count (Writer -> Reader)
    assert tracked["read_only_verification"]["count_parity"] is True


def test_leontief_ucb_guards_and_provable_queue_priority_change(cycle):
    report = cycle["report"]
    lu = report["leontief_ucb"]
    contagion = lu["contagion"]

    assert contagion["edges"] >= 80 and contagion["nodes"] >= 120
    assert contagion["cross_protocol_edges"] >= 3
    assert contagion["spectral_radius"] < 1.0 - 1e-10
    assert contagion["condition_bound"] <= 1e12
    assert contagion["primal_rel_l1"] <= 1e-9 and contagion["primal_rel_linf"] <= 1e-9
    assert contagion["adjoint_rel_l1"] <= 1e-9 and contagion["adjoint_rel_linf"] <= 1e-9
    assert contagion["positive_cascade_gains"] > 0
    assert lu["matched_prior_rows"] > 0

    queue = lu["queue"]
    assert queue["gamma"] == 0.95
    assert queue["exploration_reserve_ratio"] == 0.15
    assert queue["entry_count"] > 0
    assert queue["quarantined_count"] == 0
    assert queue["gamma_decay_active"] is True
    assert queue["distinct_consumed_targets"] == queue["entry_count"]
    assert queue["exploration_ratio"] >= 0.15 - 1.0 / queue["total_steps"]

    effect = lu["effect"]
    assert effect["sequences_differ"] is True
    assert effect["boosted_target_count"] > 0
    assert effect["improved_boosted_targets"] == effect["boosted_target_count"]
    assert effect["mean_boosted_rank_delta"] > 0
    assert effect["exploitation_selections"] > 0
    assert effect["distinct_exploitation_targets"] > 0
    assert effect["baseline_rank1"] and effect["boosted_rank1"]
    # the real cascade boost must change the queue's next-assignment order
    assert effect["boosted_rank1"] != effect["baseline_rank1"] or effect["mean_boosted_rank_delta"] > 0


def test_next_framework_combination_derived_from_real_leontief_profile(cycle):
    report = cycle["report"]
    combo = report["next_framework_combination"]
    assert combo["super_arm"] in (SUPER_ARM_FORMAL_TRIPLE, SUPER_ARM_ORACLE_PTB)
    assert combo["movy_flags"]
    assert combo["module_fn"] and combo["protocol"]
    assert 0.0 < combo["bounded_e1_prior"] <= 0.20
    assert combo["planning_observation_only"] is True

    # the CAP34 steering law holds for the measured real profile
    if combo["adjoint_y"] >= combo["stage_effort_x"]:
        assert combo["steering"] == "adjoint_upstream_leverage"
        assert combo["super_arm"] == SUPER_ARM_FORMAL_TRIPLE
        assert "--privilege-functions" in combo["movy_flags"]
    else:
        assert combo["steering"] == "primal_downstream_sink"
        assert combo["super_arm"] == SUPER_ARM_ORACLE_PTB
        assert "--include-functions" in combo["movy_flags"]

    # the selected target is a real row of the real prior export
    # (PKG161-CODERABBIT-TRIAGE: matched on the complete execution identity
    # doc_package_key + module_fn; the prior rows' own target_key field is
    # package-level and no longer the selection key)
    priors = _real_json(REAL_LEONTIEF_PRIORS_REL_PATH)["priors"]
    matches = [
        p
        for p in priors
        if p.get("doc_package_key") == combo["protocol"]
        and p.get("module_fn") == combo["module_fn"]
    ]
    assert matches, "rank-1 target must be a real prior export row"
    row = matches[0]
    assert row["module_fn"] == combo["module_fn"]
    assert float(row["adjoint_y"]) == pytest.approx(combo["adjoint_y"])
    assert float(row["stage_effort_x"]) == pytest.approx(combo["stage_effort_x"])
    assert float(row["bounded_e1_prior"]) == pytest.approx(combo["bounded_e1_prior"])

    # L2 W-evidence comes from the migrated real Ladybug rows and is canonical
    assert set(combo["l2_w_predicates"]) <= set(CANONICAL_W1_TO_W10_KEYS)
    if combo["l2_w_evidence_rows"] > 0:
        assert combo["l2_w_predicates"]

    # the defect class is a real export value (or honestly UNCLASSIFIED)
    assert combo["defect_class"] == "UNCLASSIFIED" or re.fullmatch(
        r"[A-F][1-5]", combo["defect_class"]
    )

    # the decision itself is persisted in Ladybug (ExecutionRunNode)
    writeback = report["feedback"]["ladybug_execution_run"]
    assert writeback["run_id"] == report["run_id"]
    assert writeback["verdict"] == "UNPROVEN" and writeback["evidence_grade"] == "E1"
    assert writeback["execution_run_nodes_total"] == 1
    assert report["ladybug"]["after_tracked_counts"]["node:ExecutionRunNode"] == 1
    assert writeback["tests_property_links"] >= 0
    assert writeback["tests_property_total"] == writeback["tests_property_links"]


def test_observation_projected_into_strict_wal_bus_and_arrow(cycle):
    report = cycle["report"]
    observation = report["feedback"]["observation"]
    assert observation["status"] == "OBSERVATION_PROJECTED"
    assert observation["evidence_tier"] == "E1_OBSERVATION_ONLY"
    assert observation["sqlite_rows"] >= 1 and observation["arrow_rows"] >= 1
    readback = observation["readback"]
    assert readback["reward_class"] == "UNPROVEN"
    assert float(readback["observed_delta"]) == 0.0
    assert readback["source_sha256"] == report["inputs"]["source_priors_sha256"]

    bus = cycle["ipc"] / BUS_FILENAME
    ro = sqlite3.connect(f"file:{bus.as_posix()}?mode=ro", uri=True)
    try:
        ro.execute("PRAGMA query_only=ON")
        assert ro.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        strict = ro.execute(
            "SELECT strict FROM pragma_table_list WHERE name='ipc_framework_observations'"
        ).fetchone()
        assert strict and strict[0] == 1
        assert (
            ro.execute("SELECT COUNT(*) FROM ipc_framework_observations").fetchone()[0]
            == observation["sqlite_rows"]
        )
        row = ro.execute(
            "SELECT run_id, framework_id, target_slug, module_fn, defect_class, "
            "reward_class, observed_delta, source_sha256 FROM ipc_framework_observations "
            "ORDER BY run_id"
        ).fetchone()
        combo = report["next_framework_combination"]
        assert row[0] == report["run_id"]
        assert row[1] == combo["framework_id"]
        assert row[2] == combo["protocol"]
        assert row[3] == combo["module_fn"]
        assert row[4] == combo["defect_class"]
        assert row[5] == "UNPROVEN"
        assert float(row[6]) == 0.0
        assert row[7] == report["inputs"]["source_priors_sha256"]
    finally:
        ro.close()

    arrow = Path(observation["arrow_path"])
    assert arrow.read_bytes()[:6] == b"ARROW1"
    with pa.memory_map(str(arrow), "r") as src:
        table = ipc.open_file(src).read_all()
    selected = [r for r in table.to_pylist() if r["run_id"] == report["run_id"]]
    assert len(selected) == 1
    assert selected[0]["source_sha256"] == report["inputs"]["source_priors_sha256"]


def test_ucb1_bus_generation_published_and_verified_reader_steers_next(cycle):
    report = cycle["report"]
    readback = report["feedback"]["ucb1_verified_readback"]
    inputs = report["inputs"]
    combination = report["next_framework_combination"]

    assert readback["generation_id"] == inputs["generation"]["snapshot_sha256"]
    assert readback["checkpoint_seq"] == inputs["generation"]["checkpoint_seq"]
    assert readback["gamma"] == 0.95
    assert readback["exploration_reserve_ratio"] == 0.15
    assert readback["assignment_count"] >= 1
    assert readback["rank1_target_key"] == combination["target_key"]
    assert readback["target_keys_head"][0] == readback["rank1_target_key"]
    assert readback["receipts_verified"] >= 1
    assert readback["effect"]["sequences_differ"] is True

    # PKG161-CODERABBIT-TRIAGE (execution keys): the published bus keys are
    # the COMPLETE execution identities (protocol::module::function) that the
    # Rust live-steering consumer full-string matches; the old rewrite to the
    # bare doc_package_key collapsed every function of a package onto one key
    # and selected the wrong function.
    assert readback["rank1_target_key"].startswith(combination["protocol"] + "::")
    assert combination["module_fn"] in readback["rank1_target_key"]
    assert all("::" in str(k) for k in readback["target_keys_head"])

    bus = cycle["ipc"] / BUS_FILENAME

    def _execution_key(p: dict) -> str:
        # mirrors research.quality_atlas.release_learning
        # .leontief_execution_target_key (PKG-148 CR3 no-double-prefix rule)
        doc = str(p.get("doc_package_key") or "").strip()
        fn = str(p.get("module_fn") or "").strip()
        if not doc:
            return fn
        if not fn:
            return doc
        if fn == doc or fn.lower().startswith(doc.lower() + "::"):
            return fn
        return f"{doc}::{fn}"

    # PKG161-CODERABBIT-TRIAGE (execution keys): bus assignment keys are the
    # complete execution identities of the real prior rows.
    prior_keys = {
        _execution_key(p)
        for p in _real_json(REAL_LEONTIEF_PRIORS_REL_PATH)["priors"]
    }
    ro = sqlite3.connect(f"file:{bus.as_posix()}?mode=ro", uri=True)
    try:
        ro.execute("PRAGMA query_only=ON")
        gen = ro.execute(
            "SELECT generation_id, status, reward_policy, receipts_verified, checkpoint_seq "
            "FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
        ).fetchone()
        assert gen is not None
        assert gen[0] == inputs["generation"]["snapshot_sha256"]
        assert gen[1] == "SUCCESS"
        assert gen[2] == "zero"
        assert int(gen[3]) == 1
        assert int(gen[4]) == inputs["generation"]["checkpoint_seq"]
        rows = ro.execute(
            "SELECT rank, target_key, is_exploration, channel FROM leontief_ucb1_assignment "
            "WHERE generation_id = ? ORDER BY rank",
            (gen[0],),
        ).fetchall()
        assert [r[0] for r in rows] == list(range(1, len(rows) + 1))
        assert rows[0][1] == readback["rank1_target_key"]
        assert {r[1] for r in rows} <= prior_keys
        verified = ro.execute(
            "SELECT COUNT(*) FROM leontief_ucb1_receipt "
            "WHERE generation_id = ? AND verified = 1",
            (gen[0],),
        ).fetchone()[0]
        assert verified >= 1
    finally:
        ro.close()


def test_report_artifact_written(cycle):
    path = cycle["ipc"] / REPORT_FILENAME
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["task_id"] == "PKG157-GRAPH-FEEDBACK"
    assert data["status"] == "OK"
    assert data["evidence_grade"] == "E1" and data["e2"] == 0 and data["e3"] == 0
    assert data["full_loop_accepted"] is False
    for section in (
        "inputs",
        "arrow_ipc",
        "ladybug",
        "leontief_ucb",
        "next_framework_combination",
        "feedback",
    ):
        assert section in data


def test_second_cycle_is_idempotent_deduplicated_and_deterministic(cycle):
    report1 = cycle["report"]
    report2 = run_graph_feedback_cycle(
        cycle["root"],
        ipc_dir=cycle["ipc"],
        ladybug_db_path=cycle["db"],
        buffer_pool_mb=128,
    )
    assert report2["status"] == "OK"

    # the same real inputs deterministically steer the same next combination
    assert report2["run_id"] == report1["run_id"]
    combo1 = report1["next_framework_combination"]
    combo2 = report2["next_framework_combination"]
    assert combo2["target_key"] == combo1["target_key"]
    assert combo2["super_arm"] == combo1["super_arm"]
    assert combo2["adjoint_y"] == pytest.approx(combo1["adjoint_y"])
    assert combo2["stage_effort_x"] == pytest.approx(combo1["stage_effort_x"])
    assert report2["leontief_ucb"]["effect"] == report1["leontief_ucb"]["effect"]

    # Ladybug: no duplicated graph data on the re-run (dedup on stable keys)
    t1 = report1["ladybug"]["after_tracked_counts"]
    t2 = report2["ladybug"]["after_tracked_counts"]
    for key in (
        "node:L2WTargetNode",
        "node:DualGraphNode",
        "rel:DualGraphEdge",
        "node:SecurityProperty",
        "node:ExecutionRunNode",
    ):
        assert t2[key] == t1[key], f"second cycle must not change {key}"
    delta2 = report2["ladybug"]["tracked_count_delta"]
    assert delta2["node:L2WTargetNode"] == 0
    assert delta2["node:DualGraphNode"] == 0
    assert delta2["rel:DualGraphEdge"] == 0
    assert delta2["node:SecurityProperty"] == 0
    assert delta2["node:ExecutionRunNode"] == 0
    # receipt bookkeeping may append at most one new receipt sequence
    assert 0 <= t2["node:MigrationReceiptNode"] - t1["node:MigrationReceiptNode"] <= 1
    writeback2 = report2["feedback"]["ladybug_execution_run"]
    assert writeback2["execution_run_nodes_total"] == 1
    assert writeback2["tests_property_total"] == report1["feedback"]["ladybug_execution_run"][
        "tests_property_total"
    ]

    # observation bus: the identical immutable run_id is not re-inserted
    obs2 = report2["feedback"]["observation"]
    assert obs2["status"] == "ALREADY_PROJECTED_IDENTICAL"
    assert obs2["sqlite_rows"] == report1["feedback"]["observation"]["sqlite_rows"]
    assert obs2["readback"]["reward_class"] == "UNPROVEN"

    # steering bus: monotonic write_seq, same generation, same rank-1 steering
    rb1 = report1["feedback"]["ucb1_verified_readback"]
    rb2 = report2["feedback"]["ucb1_verified_readback"]
    assert rb2["write_seq"] > rb1["write_seq"]
    assert rb2["generation_id"] == rb1["generation_id"]
    assert rb2["rank1_target_key"] == rb1["rank1_target_key"]
    assert rb2["assignment_count"] == rb1["assignment_count"]
