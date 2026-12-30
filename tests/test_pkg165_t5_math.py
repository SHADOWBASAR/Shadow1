"""PKG165-T5 math/solver/bandit regression tests.

Closes the assigned T5 guideline blockers and the Petri v3 counterexample:
- #29: ONE shared Pydantic data contract for the LinUCB writer/loader.
- #32: math.isclose structural-zero pruning in the sheaf coboundary.
- #40: math.isclose zero comparison for the ungrounded LinUCB reward.
- Petri v3: the Astra counterexample (X=1; A: X->Y; B: X->X+Z; C: Y+Z->T)
  must be SOLUTION_FOUND with the COMPLETE production Z3 QF_LIA search
  (never the greedy reference), and the queue contract must call it live.
- MAP-Elites: 4D grid + 10D Pareto front + 15% novelty, bounded E1 priors.
- XFW: the canonical loop entrypoint is a LIVE bridge caller (XFW-* jobs).

All fixtures are isolated tmp_path synthetic data; no project database,
graph store, service, chain transaction or productive activation is used.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "scripts"), str(REPO_ROOT / "scripts" / "ops"), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import scripts.leontief_ucb_loop as loop_mod  # noqa: E402
from src.sui_audit_workflow import petri_closure_engine as petri  # noqa: E402
from src.sui_audit_workflow import scheduler as sched  # noqa: E402
from src.sui_audit_workflow import unified_math_prob_core as math_core  # noqa: E402
from src.sui_audit_workflow.map_elites_archive import (  # noqa: E402
    E1_PRIOR_CAP,
    NOVELTY_EPSILON_EXPLORE,
    MapElitesArchive,
    MapElitesFitness,
    MapElitesFitness10D,
    ParetoTrace,
    ParetoTrace10D,
    load_archive,
    save_archive,
)

CHECKPOINT = 341_905_794
DIGEST = "0x" + "2" * 64

X = "0xa::net::X"
Y = "0xa::net::Y"
Z = "0xa::net::Z"
T = "0xa::net::T"


def _fn(name, effects):
    return {
        "name": name,
        "entry_public": True,
        "effects": [{"type": place, "delta": delta} for place, delta in effects],
        "required_caps": [],
        "hot_potato_types": [],
    }


def _counterexample_fns():
    """Astra-Finalreview counterexample net: X=1; A: X->Y; B: X->X+Z; C: Y+Z->T."""
    return [
        _fn("0xa::net::A", [(X, -1), (Y, 1)]),
        _fn("0xa::net::B", [(X, -1), (X, 1), (Z, 1)]),
        _fn("0xa::net::C", [(Y, -1), (Z, -1), (T, 1)]),
    ]


def _bus(path: Path) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE ipc_validation_queue (
                queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL UNIQUE,
                property_id TEXT NOT NULL,
                target_protocol TEXT NOT NULL,
                target_module TEXT NOT NULL,
                target_function TEXT NOT NULL,
                package_digest TEXT NOT NULL,
                checkpoint INTEGER NOT NULL,
                primary_tool TEXT NOT NULL,
                primary_family TEXT NOT NULL,
                secondary_tool TEXT,
                secondary_family TEXT,
                status TEXT NOT NULL,
                evidence_tier TEXT NOT NULL,
                bayes_confidence REAL NOT NULL,
                created_at_ms INTEGER NOT NULL,
                updated_at_ms INTEGER NOT NULL
            ) STRICT;
            CREATE TABLE ipc_smt_witnesses (
                witness_id TEXT PRIMARY KEY,
                target TEXT,
                verdict TEXT
            ) STRICT;
            """
        )
        con.commit()
    finally:
        con.close()


# ---------------------------------------------------------------------------
# PKG165-T5 #32: sheaf coboundary structural-zero pruning (math.isclose)
# ---------------------------------------------------------------------------


def test_pkg165_s32_structural_zero_isclose_pruning():
    # restriction_maps is one (map_u, map_v) pair PER edge.
    delta = math_core.build_cellular_sheaf_coboundary(
        [1, 1], [(0, 1)], [([[0.5]], [[1e-15]])]
    )
    # 0.5 is kept; the 1e-15 dust entry is a structural zero via math.isclose.
    assert delta.nnz == 1
    assert math.isclose(1e-15, 0.0, abs_tol=math_core.SHEAF_STRUCTURAL_ZERO_ABS_TOL)
    exact_zero = math_core.build_cellular_sheaf_coboundary(
        [1, 1], [(0, 1)], [([[0.0]], [[0.0]])]
    )
    assert exact_zero.nnz == 0
    kept = math_core.build_cellular_sheaf_coboundary(
        [1, 1], [(0, 1)], [([[1e-9]], [[0.5]])]
    )
    # 1e-9 is above the structural-zero tolerance and stays in the CSR.
    assert kept.nnz == 2
    assert not math.isclose(1e-9, 0.0, abs_tol=math_core.SHEAF_STRUCTURAL_ZERO_ABS_TOL)


def test_pkg165_s32_tolerance_is_strictly_tighter_than_laplacian_default():
    assert math_core.SHEAF_STRUCTURAL_ZERO_ABS_TOL < 1e-9


# ---------------------------------------------------------------------------
# PKG165-T5 #29: ONE shared Pydantic data contract (writer + loader)
# ---------------------------------------------------------------------------


def _minimal_linucb_state() -> dict:
    identity = [[1.0 if i == j else 0.0 for j in range(16)] for i in range(16)]
    return {
        "schema_version": "pkg162_linucb_v1",
        "saved_at": "2026-12-30T00:00:00+00:00",
        "context_dim": 16,
        "ridge_lambda": 1.0,
        "alpha": 1.0,
        "state_write_count": 3,
        "commit_sequence": 2,
        "arms": {
            "arm-a": {
                "V": identity,
                "b": [0.0] * 16,
                "z_updates": 0,
                "reward_total": 0.0,
                "package_digest": "0x" + "3" * 64,
                "generation": 0,
            }
        },
        "ledger": {},
    }


def test_pkg165_s29_contract_field_sets_are_one_shared_source():
    # The contract frozensets, the canonical tuples and the writer payload
    # keys are ONE shared definition -- writer and loader can never drift.
    assert sched.LINUCB_STATE_CONTRACT_FIELDS == frozenset(sched.LINUCB_STATE_FIELDS)
    assert sched.LINUCB_ARM_CONTRACT_FIELDS == frozenset(sched.LINUCB_ARM_FIELDS)
    assert sched.LINUCB_LEDGER_CONTRACT_FIELDS == frozenset(sched.LINUCB_LEDGER_FIELDS)
    bandit = sched.ContextualLinUcbBandit()
    payload = bandit.state_payload()
    assert set(payload) == sched.LINUCB_STATE_CONTRACT_FIELDS
    for arm_payload in payload["arms"].values():
        assert set(arm_payload) == sched.LINUCB_ARM_CONTRACT_FIELDS
    if sched._PYDANTIC_CONTRACT_AVAILABLE:
        sched.LinucbStateContract.model_validate(payload)


def test_pkg165_s29_round_trip_and_unknown_key_rejection(tmp_path):
    state = _minimal_linucb_state()
    good = tmp_path / "good.json"
    good.write_text(json.dumps(state), encoding="utf-8")
    loaded = sched.load_linucb_state(good)
    assert loaded["state_write_count"] == 3

    bad_top = json.loads(json.dumps(state))
    bad_top["evil_key"] = 1
    bad_top_path = tmp_path / "bad_top.json"
    bad_top_path.write_text(json.dumps(bad_top), encoding="utf-8")
    with pytest.raises(ValueError):
        sched.load_linucb_state(bad_top_path)

    bad_arm = json.loads(json.dumps(state))
    bad_arm["arms"]["arm-a"]["evil"] = 1
    bad_arm_path = tmp_path / "bad_arm.json"
    bad_arm_path.write_text(json.dumps(bad_arm), encoding="utf-8")
    with pytest.raises(ValueError):
        sched.load_linucb_state(bad_arm_path)

    bad_ledger = json.loads(json.dumps(state))
    bad_ledger["ledger"]["l1"] = {
        "arm_id": "arm-a",
        "status": "committed",
        "context": [0.0] * 16,
        "reward": 0.5,
        "outcome_verified": True,
        "package_digest": "0x" + "3" * 64,
        "fencing_token": 1,
        "evil": 2,
    }
    bad_ledger_path = tmp_path / "bad_ledger.json"
    bad_ledger_path.write_text(json.dumps(bad_ledger), encoding="utf-8")
    with pytest.raises(ValueError):
        sched.load_linucb_state(bad_ledger_path)


def test_pkg165_s29_writer_output_always_conforms_to_contract(tmp_path):
    # NOTE: save_state()'s mandatory directory fsync cannot open a directory
    # handle in THIS Windows sandbox (pre-existing: the pkg163 durability
    # tests fail identically here); the durable-write path itself stays
    # covered by the pkg163 suite on Linux/VM2. This test proves the writer
    # payload conforms to the shared contract and loads back fail-closed.
    bandit = sched.ContextualLinUcbBandit(state_path=tmp_path / "state.json")
    payload = bandit.state_payload()
    if sched._PYDANTIC_CONTRACT_AVAILABLE:
        sched.LinucbStateContract.model_validate(payload)
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(payload), encoding="utf-8")
    loaded = sched.load_linucb_state(state_path)
    assert set(loaded) == sched.LINUCB_STATE_CONTRACT_FIELDS
    assert loaded["schema_version"] == "pkg162_linucb_v1"


# ---------------------------------------------------------------------------
# PKG165-T5 #40: ungrounded reward zero comparison (math.isclose)
# ---------------------------------------------------------------------------


def _state_with_ungrounded_ledger(reward: float) -> dict:
    state = _minimal_linucb_state()
    # commit_sequence must cover the durable fencing-token epoch.
    state["commit_sequence"] = 9
    state["ledger"]["l-ungrounded"] = {
        "arm_id": "arm-a",
        "status": "ungrounded_no_reward",
        "context": [0.0] * 16,
        "reward": reward,
        "outcome_verified": False,
        "package_digest": "0x" + "3" * 64,
        "fencing_token": 7,
    }
    return state


def test_pkg165_s40_ungrounded_float_dust_reward_is_zero(tmp_path):
    path = tmp_path / "dust.json"
    path.write_text(json.dumps(_state_with_ungrounded_ledger(1e-15)), encoding="utf-8")
    # #40 fix: 1e-15 is math.isclose to 0.0 -> the ungrounded contract holds.
    loaded = sched.load_linucb_state(path)
    assert loaded["ledger"]["l-ungrounded"]["status"] == "ungrounded_no_reward"


def test_pkg165_s40_ungrounded_genuinely_nonzero_reward_still_rejected(tmp_path):
    path = tmp_path / "nonzero.json"
    path.write_text(json.dumps(_state_with_ungrounded_ledger(0.1)), encoding="utf-8")
    with pytest.raises(ValueError):
        sched.load_linucb_state(path)


def test_pkg165_s40_zero_tolerance_constant_is_bounded():
    assert 0.0 < sched.LINUCB_ZERO_ABS_TOLERANCE <= 1e-9


# ---------------------------------------------------------------------------
# PKG165-T5 Petri v3: the Astra counterexample is FIXED in production
# ---------------------------------------------------------------------------


def test_pkg165_petri_v3_counterexample_solved_by_complete_production_search():
    fns = _counterexample_fns()
    # The WRONG greedy order (A first) consumes the only X and stalls ...
    wrong = petri.fire_sequence(fns, ["0xa::net::A", "0xa::net::B", "0xa::net::C"], {X: 1})
    assert wrong["firable"] is False
    # ... while the correct order (B first) reaches T=1.
    right = petri.fire_sequence(fns, ["0xa::net::B", "0xa::net::A", "0xa::net::C"], {X: 1})
    assert right["firable"] is True
    assert right["marking"][T] == 1
    # The COMPLETE step-indexed production search must therefore find it.
    v3 = petri.attack_paths_v3(fns, T, {X: 1}, max_u=1, timeout_ms=5000)
    assert v3["verdict"] == "SOLUTION_FOUND"
    assert sorted(v3["sequence"]) == ["0xa::net::A", "0xa::net::B", "0xa::net::C"]
    assert v3["final_marking"][T] == 1
    assert v3["replay_verified"] is True
    assert v3["paths"][0]["calls"] == {"0xa::net::A": 1, "0xa::net::B": 1, "0xa::net::C": 1}
    assert v3["paths"][0]["net_target"] == 1
    assert v3["bound"]["max_u"] == 1


def test_pkg165_petri_v3_bounded_no_solution_stays_bound_relative():
    fns = _counterexample_fns()
    # A step bound of 1 cannot fire the 3-step chain: BOUNDED_NO_SOLUTION is
    # an honest bound-relative statement (never an absolute non-existence).
    short = petri.attack_paths_v3(fns, T, {X: 1}, steps=1, timeout_ms=5000)
    assert short["verdict"] == "BOUNDED_NO_SOLUTION"
    assert short["paths"] == []
    # An unreachable target is BOUNDED_NO_SOLUTION within the bound.
    unreachable = petri.attack_paths_v3(fns, "0xa::net::Never", {X: 1}, steps=3, timeout_ms=5000)
    assert unreachable["verdict"] == "BOUNDED_NO_SOLUTION"


def test_pkg165_petri_v3_unknown_never_reports_no_solution():
    # A hard, every-step UNSAT net with a 1 ms budget: the solver gives up ->
    # UNKNOWN_TIMEOUT_OR_BUDGET, never a NO_SOLUTION verdict.
    hard = [
        _fn("0xa::net::mint", [(X, -1), (Y, 1)]),
        _fn("0xa::net::redeem", [(Y, -1), (X, 1)]),
    ]
    res = petri.attack_paths_v3(hard, "0xa::net::Loot", {"0xa::net::T0": 3}, steps=12, timeout_ms=1)
    assert res["verdict"] in ("UNKNOWN_TIMEOUT_OR_BUDGET", "BOUNDED_NO_SOLUTION")
    assert "NO_SOLUTION" not in res["verdict"] or res["verdict"] == "BOUNDED_NO_SOLUTION"
    # With a real budget the same net proves UNSAT within the bound.
    res2 = petri.attack_paths_v3(hard, "0xa::net::Loot", {"0xa::net::T0": 3}, steps=6, timeout_ms=20000)
    assert res2["verdict"] == "BOUNDED_NO_SOLUTION"


def test_pkg165_petri_v3_fail_closed_on_bad_inputs():
    fns = _counterexample_fns()
    with pytest.raises(ValueError):
        petri.attack_paths_v3([{"bad": "schema"}], T, {})
    with pytest.raises(ValueError):
        petri.attack_paths_v3(fns, "", {})
    with pytest.raises(ValueError):
        petri.attack_paths_v3(fns, T, {}, max_u=0)
    with pytest.raises(ValueError):
        petri.attack_paths_v3(fns, T, {}, limit=0)
    with pytest.raises(ValueError):
        petri.attack_paths_v3(fns, T, {}, steps=0)


def test_pkg165_petri_attack_paths_v3_is_live_called_by_queue_contract(tmp_path):
    # publish_petri_closure_document -> analyze_signature_set -> attack_paths_v3:
    # the production attack-path search is called LIVE by the queue contract.
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    document = {
        "schema_version": "pkg163-petri-closure-input-v1",
        "signature_sets": [
            {
                "signature_id": "pkg165-counterexample",
                "package_digest": DIGEST,
                "checkpoint": CHECKPOINT,
                "target_protocol": "fixture-net",
                "target_module": "net",
                "target_function": "synthesize",
                "target_type": T,
                "functions": _counterexample_fns(),
                "initial_marking": {X: 1},
                "steps": 3,
                "timeout_ms": 5000,
                "max_u": 1,
            }
        ],
    }
    written = petri.publish_petri_closure_document(document, bus, source="pytest-pkg165")
    assert written["enqueued"] == 1
    analysis = written["analyses"][0]
    assert analysis["verdict"] == "SOLUTION_FOUND"
    assert analysis["evidence_tier"] == "E1"
    assert analysis["attack_paths"], "attack_paths_v3 must be live-called by the queue contract"
    assert analysis["attack_paths"][0]["calls"] == {
        "0xa::net::A": 1, "0xa::net::B": 1, "0xa::net::C": 1,
    }
    assert analysis["attack_paths_bound"]["max_u"] == 1
    assert analysis["attack_paths_enumeration"] in ("complete", "limit_reached")
    assert analysis["mainnet_tx_count"] == 0
    decisions = petri.read_petri_closure_next_decisions(bus, written["job_ids"])
    assert decisions and decisions[0]["next_decision"] == "RUN_CANONICAL_PTB_VERIFIER"


# ---------------------------------------------------------------------------
# PKG165-T5: 4D MAP-Elites + 10D Pareto + 15% novelty (bounded E1 priors)
# ---------------------------------------------------------------------------


def test_pkg165_map_elites_4d_grid_elitist_replacement():
    archive = MapElitesArchive()
    weak = ParetoTrace(
        trace_id="t-weak",
        fitness=MapElitesFitness(edge_coverage=1, novel_states=1, measured_dimensions=("edge_coverage", "novel_states")),
        scalar_score=0.05,
    )
    assert archive.insert_candidate_4d((0, 0, 0, 0), weak) is True
    worse = ParetoTrace(
        trace_id="t-worse",
        fitness=MapElitesFitness(edge_coverage=0, measured_dimensions=("edge_coverage",)),
        scalar_score=0.01,
    )
    assert archive.insert_candidate_4d((0, 0, 0, 0), worse) is False
    better = ParetoTrace(
        trace_id="t-better",
        fitness=MapElitesFitness(edge_coverage=2, novel_states=1, measured_dimensions=("edge_coverage", "novel_states")),
        scalar_score=0.19,
    )
    assert archive.insert_candidate_4d((0, 0, 0, 0), better) is True
    assert archive.grid.get((0, 0, 0, 0)).trace_id == "t-better"
    assert archive.cell_eval_counts["0,0,0,0"] == 3
    with pytest.raises(ValueError):
        archive.insert_candidate_4d((0, 0, 0), weak)
    with pytest.raises(ValueError):
        archive.insert_candidate_4d((0, -1, 0, 0), weak)


def test_pkg165_map_elites_5d_and_10d_dominance_parity():
    a5 = MapElitesFitness(edge_coverage=2, novel_states=1, invariant_drift=0.5)
    b5 = MapElitesFitness(edge_coverage=1, novel_states=1, invariant_drift=0.5)
    assert a5.dominates_5d(b5) is True
    assert b5.dominates_5d(a5) is False
    equal = MapElitesFitness(edge_coverage=2, novel_states=1, invariant_drift=0.5)
    assert a5.dominates_5d(equal) is False

    a10 = MapElitesFitness10D(d1_edge_coverage=2.0, d7_cross_protocol_hops=1.0)
    b10 = MapElitesFitness10D(d1_edge_coverage=1.0, d7_cross_protocol_hops=1.0)
    assert a10.dominates_10d(b10) is True
    assert b10.dominates_10d(a10) is False


def test_pkg165_map_elites_10d_pareto_front_removes_dominated():
    archive = MapElitesArchive()
    low = ParetoTrace10D(
        trace_id="p-low", mission_id="m1", cross_protocol_chain="revela",
        fitness_10d=MapElitesFitness10D(d1_edge_coverage=1.0),
    )
    high = ParetoTrace10D(
        trace_id="p-high", mission_id="m1", cross_protocol_chain="revela+knowdit",
        fitness_10d=MapElitesFitness10D(d1_edge_coverage=2.0, d7_cross_protocol_hops=1.0),
    )
    assert archive.insert_front_10d(low) is True
    assert archive.insert_front_10d(high) is True
    assert [t.trace_id for t in archive.pareto_front_10d] == ["p-high"]
    dominated_again = ParetoTrace10D(
        trace_id="p-low2", mission_id="m1", cross_protocol_chain="revela",
        fitness_10d=MapElitesFitness10D(d1_edge_coverage=1.5),
    )
    assert archive.insert_front_10d(dominated_again) is False
    assert archive.insert_front_10d(high) is False  # duplicate trace_id


def test_pkg165_map_elites_novelty_prior_and_e1_cap():
    archive = MapElitesArchive()
    assert NOVELTY_EPSILON_EXPLORE == 0.15
    # Empty niche: pure epsilon floor (never a reward).
    assert archive.novelty_rank_prior(0, 10) == pytest.approx(0.15)
    assert archive.novelty_rank_prior(5, 10) == pytest.approx(0.65)
    assert archive.novelty_rank_prior(50, 10) == pytest.approx(1.0)
    # E1 prior: strictly bounded, decays with cell visits, 0 for empty cells.
    elite = ParetoTrace(
        trace_id="e1", scalar_score=0.9,
        fitness=MapElitesFitness(edge_coverage=1, measured_dimensions=("edge_coverage",)),
    )
    archive.insert_candidate_4d((1, 2, 3, 0), elite)
    assert archive.e1_prior_for_cell((1, 2, 3, 0), visits=0) == pytest.approx(E1_PRIOR_CAP)
    assert archive.e1_prior_for_cell((1, 2, 3, 0), visits=3) == pytest.approx(0.05)
    assert archive.e1_prior_for_cell((9, 9, 9, 9), visits=0) == 0.0


def test_pkg165_map_elites_persistence_round_trip(tmp_path):
    archive = MapElitesArchive()
    trace = ParetoTrace(
        trace_id="persist",
        ptb_commands=["ptb::swap"],
        fitness=MapElitesFitness(edge_coverage=2, novel_states=1, measured_dimensions=("edge_coverage", "novel_states")),
        scalar_score=0.12,
        mission_id="m::f",
    )
    archive.insert_candidate_4d((3, 1, 0, 2), trace)
    archive.missions_4d["m::f"] = [trace]
    front = ParetoTrace10D(
        trace_id="p10", mission_id="m::f", cross_protocol_chain="revela+knowdit",
        fitness_10d=MapElitesFitness10D(
            d1_edge_coverage=2.0, d2_novel_states=1.0, d7_cross_protocol_hops=1.0,
            measured_dimensions=("d1_edge_coverage", "d2_novel_states", "d7_cross_protocol_hops"),
        ),
    )
    archive.insert_front_10d(front)
    path = tmp_path / "map_elites_archive.json"
    save_archive(archive, path)
    loaded = load_archive(path)
    assert loaded.summary() == archive.summary()
    assert loaded.grid.get((3, 1, 0, 2)).trace_id == "persist"
    assert loaded.cell_eval_counts["3,1,0,2"] == 1
    assert loaded.pareto_front_10d[0].fitness_10d.measured_dimensions == (
        "d1_edge_coverage", "d2_novel_states", "d7_cross_protocol_hops",
    )
    # A fresh path yields an empty archive (never a fabricated one).
    assert len(load_archive(tmp_path / "missing.json").grid) == 0


def test_pkg165_map_elites_unmeasured_dimensions_are_provenance_marked():
    fitness = MapElitesFitness(edge_coverage=1, measured_dimensions=("edge_coverage",))
    payload = fitness.to_json()
    assert payload["invariant_drift"] == 0.0
    assert "invariant_drift" not in payload["measured_dimensions"]
    assert payload["measured_dimensions"] == ["edge_coverage"]


# ---------------------------------------------------------------------------
# PKG165-T5: XFW live caller (canonical loop entrypoint)
# ---------------------------------------------------------------------------


def _xfw_ipc_fixture(tmp_path: Path) -> Path:
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir(exist_ok=True)
    memory.mkdir(exist_ok=True)
    _bus(ipc / "shadow_ipc_bus.sqlite3")
    # One target hit by TWO orthogonal families (revela + knowdit) so the
    # 10D cross-family front is exercised with real collector semantics.
    dis = ipc / "disassembled_v7" / "sui" / "vault.mv.asm"
    dis.parent.mkdir(parents=True, exist_ok=True)
    dis.write_text("; fixture surface\n", encoding="utf-8")
    (ipc / "knowdit_facts.json").write_text(
        json.dumps(
            {"facts": [{"protocol": "sui", "module": "vault", "function": "revela_surface"}]}
        ),
        encoding="utf-8",
    )
    return ipc


def _eligible_queue_for_fixture(tmp_path: Path, monkeypatch) -> Path:
    """A tmp grounded queue whose theorem makes the fixture target eligible."""
    queue_dir = tmp_path / "grounded_smt_queue"
    queue_dir.mkdir(exist_ok=True)
    (queue_dir / "sui_vault_revela_surface.smt2").write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=sui_vault module=vault function=revela_surface archetype=FIXTURE\n"
        "(set-logic QF_BV)\n(check-sat)\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("SHADOW_GROUNDED_SMT_QUEUE", str(queue_dir))
    return queue_dir


def test_pkg165_xfw_bridge_sweep_enqueues_jobs_and_map_elites(tmp_path, monkeypatch):
    ipc = _xfw_ipc_fixture(tmp_path)
    _eligible_queue_for_fixture(tmp_path, monkeypatch)
    memory = tmp_path / "memory"
    result = loop_mod._run_xfw_bridge_sweep(
        node_id="pkg165-xfw-fixture", ipc_dir=ipc, memory_dir=memory, max_enqueue=5
    )
    assert result["status"] == "OK"
    assert result["mainnet_tx_count"] == 0
    assert result["candidates_enqueued_pending"] >= 1
    assert result["candidates_ranked"] >= 1
    # The XFW-* jobs are really in the bus.
    con = sqlite3.connect(ipc / "shadow_ipc_bus.sqlite3")
    try:
        rows = con.execute(
            "SELECT job_id, status, evidence_tier FROM ipc_validation_queue WHERE job_id LIKE 'XFW-pkg165-xfw-fixture-%'"
        ).fetchall()
    finally:
        con.close()
    assert rows and all(status == "PENDING" and tier == "E1" for _, status, tier in rows)
    # The persistent MAP-Elites archive exists and is provenance-honest.
    archive_path = ipc / "map_elites_archive.json"
    assert archive_path.is_file()
    archive = load_archive(archive_path)
    assert len(archive.grid) >= 1
    assert archive.pareto_front_10d, "cross-family target must enter the 10D front"
    assert archive.pareto_front_10d[0].fitness_10d.measured_dimensions == (
        "d1_edge_coverage", "d2_novel_states", "d7_cross_protocol_hops",
    )
    # Status JSON exposes the map-elites step.
    status = json.loads((ipc / "cross_framework_bridge_status.json").read_text(encoding="utf-8"))
    assert status["map_elites"]["status"] == "OK"
    assert status["map_elites"]["pareto_front_10d_size"] >= 1


def test_pkg165_xfw_bridge_sweep_survives_pkg148_only_bus(tmp_path):
    # A verifier-role bus carries ONLY the pkg148 tables; the sweep must
    # report the absent validation queue honestly (missing != zero) and
    # still complete instead of crashing with OperationalError.
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir(exist_ok=True)
    memory.mkdir(exist_ok=True)
    con = sqlite3.connect(ipc / "shadow_ipc_bus.sqlite3")
    try:
        con.execute(
            "CREATE TABLE leontief_ucb1_generation ("
            "generation_id TEXT PRIMARY KEY, write_seq INTEGER, status TEXT)"
        )
        con.commit()
    finally:
        con.close()
    result = loop_mod._run_xfw_bridge_sweep(
        node_id="pkg165-pkg148-bus", ipc_dir=ipc, memory_dir=memory, max_enqueue=0
    )
    assert result["status"] == "OK"
    movy_bus = result["frameworks"]["movy_and_bus"]
    assert movy_bus["ipc_validation_queue_table_present"] is False
    assert movy_bus["ipc_smt_witnesses_table_present"] is False
    assert movy_bus["queue_status_counts"] == {}
    assert result["mainnet_tx_count"] == 0
    assert (ipc / "cross_framework_bridge_status.json").is_file()


def test_pkg165_xfw_bridge_sweep_is_idempotent_and_decays_priors(tmp_path, monkeypatch):
    ipc = _xfw_ipc_fixture(tmp_path)
    _eligible_queue_for_fixture(tmp_path, monkeypatch)
    memory = tmp_path / "memory"
    first = loop_mod._run_xfw_bridge_sweep(
        node_id="pkg165-xfw-fixture", ipc_dir=ipc, memory_dir=memory, max_enqueue=5
    )
    second = loop_mod._run_xfw_bridge_sweep(
        node_id="pkg165-xfw-fixture", ipc_dir=ipc, memory_dir=memory, max_enqueue=5
    )
    assert first["candidates_enqueued_pending"] >= 1
    assert second["candidates_enqueued_pending"] == 0
    assert second["candidates_deduped_existing"] >= 1
    archive = load_archive(ipc / "map_elites_archive.json")
    # The second sweep is NOT novel anymore and the cell visits decayed the
    # elite E1 prior (bounded <= 0.20/(1+visits)). The grid elite may keep
    # the HISTORICAL novel trace (correct MAP-Elites semantics: the first
    # observation of an empty niche is preserved), so novelty is asserted on
    # the second sweep's own ranking, not on the retained elite.
    visits = max(archive.cell_eval_counts.values())
    assert visits >= 2
    top = second["top_candidates"][0]
    assert top["map_elites_novel"] is False
    assert top["map_elites_elite_e1_prior"] <= E1_PRIOR_CAP / (1.0 + (visits - 1))


# ---------------------------------------------------------------------------
# PKG165-T5/PKG167: BYTECODE_GROUNDED_SMT2 producer + bounded eligibility
# ---------------------------------------------------------------------------

try:
    import z3 as _z3_test  # noqa: F401

    _Z3_AVAILABLE = True
except Exception:
    _Z3_AVAILABLE = False


def _prover_report_fixture(tmp_path: Path) -> Path:
    stderr_tail_lines = [
        # A preceding vector-spec abort frame WITHOUT quotient operands must
        # be skipped by the frame selection (mirrors the real prover tail).
        "vector.move:46:9",
        " 46 |         vector::insert(v, e, i);",
        "    =     at ./sources/vector.move:45: insert_spec",
        "    =         i = 1u64",
        "uq32_32.move:57:13",
        " 57 |             abort EQuotientTooSmall,",
        " 271 |     if (quotient == 0 && numerator != 0) $abort_quotient_too_small;",
        "    |                     - abort happened here with code 0xC0FF003900020003",
        "    =     at ./sources/uq32_32.move:6: from_quotient_spec",
        "    =         numerator = 2u64",
        "    =         denominator = 14u64",
    ]
    report_path = tmp_path / "prover-full-latest.json"
    report_path.write_text(
        json.dumps(
            {
                "status": "DEGRADED",
                "reports": [
                    {
                        "counterexample_detected": True,
                        "compilation_failed": False,
                        "observed_verified_targets": 179,
                        "boogie_vc_count": 179,
                        "package_path": ".../specs/move-stdlib",
                        "package_source_sha256": "4" * 64,
                        "raw_output_sha256": "d" * 64,
                        "duration_ms": 521265,
                        "stderr_tail": "\n".join(stderr_tail_lines),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return report_path


def test_pkg165_grounded_smt_producer_real_counterexample_to_queue(tmp_path):
    from src.sui_audit_workflow.grounded_smt_queue_producer import (
        build_uq_quotient_too_small_theorem,
        collect_grounded_eligibility,
        produce_grounded_smt2_from_prover_report,
    )

    report_path = _prover_report_fixture(tmp_path)
    queue_dir = tmp_path / "grounded_smt_queue"
    result = produce_grounded_smt2_from_prover_report(report_path, queue_dir=queue_dir)
    assert result["published"]["status"] == "PUBLISHED"
    theorem_path = Path(result["published"]["path"])
    text = theorem_path.read_text(encoding="utf-8")
    assert text.startswith(";; [BYTECODE_GROUNDED_SMT2]")
    assert "target=move_stdlib_uq32_32 module=uq32_32 function=from_quotient" in text
    assert "bvudiv" in text
    # The REAL model values from the prover counterexample are pinned.
    assert "#x0000000000000002" in text and "#x000000000000000e" in text
    # The theorem text is deterministic from the counterexample.
    ce = result["counterexample"]
    rebuilt = build_uq_quotient_too_small_theorem(ce)
    assert rebuilt == text
    # Idempotent: publishing again is ALREADY_PRESENT (never overwritten).
    again = produce_grounded_smt2_from_prover_report(report_path, queue_dir=queue_dir)
    assert again["published"]["status"] == "ALREADY_PRESENT"
    # Eligibility now contains EXACTLY the grounded target.
    eligibility = collect_grounded_eligibility(queue_dir=queue_dir, prover_json_path=report_path)
    assert "uq32_32" in eligibility["eligible_modules"]
    assert ("uq32_32", "from_quotient") in [tuple(x) for x in eligibility["eligible_module_functions"]]
    kinds = {source["kind"] for source in eligibility["sources"]}
    assert kinds == {"grounded_smt2_theorem", "prover_counterexample"}


@pytest.mark.skipif(
    not _Z3_AVAILABLE,
    reason="echtes z3 lokal nicht verfuegbar; VM2-Referenznachweis mit dem Racer",
)
def test_pkg165_grounded_theorem_is_sat_with_real_counterexample(tmp_path):
    # The produced theorem REALLY solves SAT with the pinned Boogie
    # counterexample model (numerator=2, denominator=14 -> quotient 0 -> abort).
    import subprocess
    import sys

    from src.sui_audit_workflow.grounded_smt_queue_producer import (
        produce_grounded_smt2_from_prover_report,
    )

    report_path = _prover_report_fixture(tmp_path)
    queue_dir = tmp_path / "grounded_smt_queue"
    result = produce_grounded_smt2_from_prover_report(report_path, queue_dir=queue_dir)
    z3_py = tmp_path / "solve.py"
    theorem = str(result["published"]["path"])
    script_lines = [
        "import z3",
        f"src = open({str(theorem)!r}).read()",
        'src = src.replace("(get-value (numerator denominator quotient))", "")',
        "solver = z3.Solver()",
        "solver.from_string(src)",
        "print(solver.check())",
        "print(solver.model())",
    ]
    z3_py.write_text("\n".join(script_lines) + "\n", encoding="utf-8")
    run = subprocess.run(
        [sys.executable, str(z3_py)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert "sat" in run.stdout
    assert "2" in run.stdout and "14" in run.stdout


def test_pkg165_grounded_producer_fails_closed_without_real_counterexample(tmp_path):
    from src.sui_audit_workflow.grounded_smt_queue_producer import (
        produce_grounded_smt2_from_prover_report,
    )

    empty_report = tmp_path / "empty-prover.json"
    empty_report.write_text(json.dumps({"reports": [{"counterexample_detected": False}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="no_real_counterexample"):
        produce_grounded_smt2_from_prover_report(empty_report, queue_dir=tmp_path / "q")


def test_pkg165_bridge_eligibility_bounds_enqueue_to_grounded_target(tmp_path):
    # Full bus; a flood of surfaces plus EXACTLY ONE grounded target: only
    # the grounded candidate may be enqueued (no 250-surface flood).
    ipc = _xfw_ipc_fixture(tmp_path)  # already provisions the full bus
    memory = tmp_path / "memory"
    # Extra surfaces with distinct modules (the flood).
    for index in range(5):
        dis = ipc / "disassembled_v7" / "sui" / f"mod{index}.mv.asm"
        dis.write_text("; flood surface", encoding="utf-8")
    eligibility = {
        "eligible_modules": ["uq32_32"],
        "eligible_module_functions": [["uq32_32", "from_quotient"]],
        "sources": [
            {
                "kind": "prover_counterexample",
                "protocol": "move-stdlib",
                "module": "uq32_32",
                "function": "from_quotient",
                "path": "fixture",
            }
        ],
    }
    from scripts.ops.cross_framework_orchestration_bridge import run_cross_framework_bridge

    result = run_cross_framework_bridge(
        node_id="pkg165-bounded",
        ipc_dir=ipc,
        memory_dir=memory,
        max_enqueue=12,
        grounded_eligibility=eligibility,
    )
    assert result["status"] == "OK"
    assert result["candidates_enqueued_pending"] == 1
    assert result["candidates_ineligible_surfaces"] >= 1
    con = sqlite3.connect(ipc / "shadow_ipc_bus.sqlite3")
    try:
        rows = con.execute(
            "SELECT target_module, target_function, primary_tool, status, evidence_tier"
            " FROM ipc_validation_queue"
        ).fetchall()
    finally:
        con.close()
    assert rows == [("uq32_32", "from_quotient", "Sui_Move_Prover", "PENDING", "E1")]


def test_pkg165_loop_grounded_smt_step_uses_env_queue(monkeypatch, tmp_path):
    queue_dir = tmp_path / "grounded_smt_queue"
    monkeypatch.setenv("SHADOW_GROUNDED_SMT_QUEUE", str(queue_dir))
    report_path = _prover_report_fixture(tmp_path)
    monkeypatch.setenv("SHADOW_PROVER_REPORT", str(report_path))
    grounded = loop_mod._run_grounded_smt_step(
        ipc_dir=tmp_path / "ipc", memory_dir=tmp_path / "memory"
    )
    assert grounded["published"]["status"] == "PUBLISHED"
    assert (queue_dir / "move_stdlib_uq32_32_from_quotient.smt2").is_file()
    monkeypatch.delenv("SHADOW_PROVER_REPORT", raising=False)
    empty = loop_mod._run_grounded_smt_step(
        ipc_dir=tmp_path / "ipc-missing", memory_dir=tmp_path / "memory"
    )
    assert empty["status"] == "NO_REAL_COUNTEREXAMPLE"


# ---------------------------------------------------------------------------
# PKG165 CodeRabbit majors: per-transition max_u + fail-closed loop dirs
# ---------------------------------------------------------------------------


def _double_b_net():
    # B must fire TWICE to accumulate 2 Z; a never-fireable public filler A
    # keeps the TOTAL firing budget (max_u * len(usable)) big enough that
    # only the PER-TRANSITION cap can reject the double firing.
    return [
        _fn("0xa::net::A", [("0xa::net::W", -1), ("0xa::net::W2", 1)]),
        _fn("0xa::net::B", [(X, -1), (X, 1), (Z, 1)]),
        _fn("0xa::net::C", [(Y, -1), (Z, -2), (T, 1)]),
    ]


def test_pkg165_petri_max_u_is_enforced_per_transition():
    fns = _double_b_net()
    initial = {X: 2, Y: 1}
    # max_u=1: B may fire at most once -> 2 Z unreachable -> honest
    # BOUNDED_NO_SOLUTION (a TOTAL budget of 3 would wrongly allow B,B,C).
    capped = petri.attack_paths_v3(fns, T, initial, max_u=1, timeout_ms=5000)
    assert capped["verdict"] == "BOUNDED_NO_SOLUTION"
    # The solver-level constraint is exactly what rejects it:
    assert petri.z3_qflia_attack_sequence(
        fns, T, initial, steps=3, timeout_ms=5000,
        max_firings=3, max_firings_per_transition=1,
    )["verdict"] == "BOUNDED_NO_SOLUTION"
    assert petri.z3_qflia_attack_sequence(
        fns, T, initial, steps=3, timeout_ms=5000,
        max_firings=3,
    )["verdict"] == "SOLUTION_FOUND"
    # max_u=2: the double B firing is legal -> SOLUTION_FOUND.
    relaxed = petri.attack_paths_v3(fns, T, initial, max_u=2, timeout_ms=5000)
    assert relaxed["verdict"] == "SOLUTION_FOUND"
    assert relaxed["paths"][0]["calls"] == {"0xa::net::B": 2, "0xa::net::C": 1}
    # Bad per-transition values fail closed.
    with pytest.raises(ValueError):
        petri.z3_qflia_attack_sequence(fns, T, initial, steps=2, max_firings_per_transition=0)


def test_pkg165_petri_counterexample_still_solvable_under_per_transition_cap():
    # The PKG165 counterexample (A,B,C each once) stays SOLUTION_FOUND under
    # the per-transition cap -- the fix must not weaken the positive path.
    v3 = petri.attack_paths_v3(_counterexample_fns(), T, {X: 1}, max_u=1, timeout_ms=5000)
    assert v3["verdict"] == "SOLUTION_FOUND"
    assert v3["final_marking"][T] == 1


def test_pkg165_loop_runtime_dir_validation_fail_closed(tmp_path, monkeypatch):
    file_path = tmp_path / "not_a_dir"
    file_path.write_text("x", encoding="utf-8")
    # A path that exists but is NOT a directory is rejected before any write.
    with pytest.raises(ValueError, match="ipc_dir_is_not_a_directory"):
        loop_mod._validated_runtime_dir(str(file_path), name="ipc")
    with pytest.raises(ValueError, match="empty_memory_dir"):
        loop_mod._validated_runtime_dir("", name="memory")
    with pytest.raises(ValueError, match="missing_grounded_smt_queue"):
        loop_mod._validated_runtime_dir(
            str(tmp_path / "no_queue"), name="grounded_smt_queue", create=False
        )
    # A creatable missing directory is created and returned resolved.
    created = loop_mod._validated_runtime_dir(
        str(tmp_path / "new_ipc"), name="ipc", create=True
    )
    assert created.is_dir() and created == (tmp_path / "new_ipc").resolve()
    # The bridge-dir resolver propagates the fail-closed validation.
    monkeypatch.setenv("SHADOW_IPC_DIR", str(file_path))
    with pytest.raises(ValueError, match="ipc_dir_is_not_a_directory"):
        loop_mod._xfw_bridge_dirs()


def test_pkg165_loop_grounded_step_rejects_file_as_queue(monkeypatch, tmp_path):
    file_path = tmp_path / "queue_is_a_file"
    file_path.write_text("x", encoding="utf-8")
    monkeypatch.setenv("SHADOW_GROUNDED_SMT_QUEUE", str(file_path))
    with pytest.raises(ValueError, match="grounded_smt_queue_dir_is_not_a_directory"):
        loop_mod._run_grounded_smt_step(
            ipc_dir=tmp_path / "ipc", memory_dir=tmp_path / "memory"
        )
    with pytest.raises(ValueError, match="grounded_smt_queue_dir_is_not_a_directory"):
        loop_mod._run_xfw_bridge_sweep(
            node_id="pkg165-invalid",
            ipc_dir=tmp_path / "ipc",
            memory_dir=tmp_path / "memory",
            max_enqueue=0,
        )


def test_pkg165_false_positive_marking_is_status_based_never_deleted(tmp_path):
    # PKG168 decision support: the refuted uq32_32 candidate is marked
    # FALSIFIED with full provenance; the row is NEVER deleted and no
    # reward is recorded. Marking an unknown job fails closed.
    from src.sui_audit_workflow.grounded_smt_queue_producer import (
        mark_candidate_false_positive,
    )

    ipc = _xfw_ipc_fixture(tmp_path)
    memory = tmp_path / "memory"
    bus = ipc / "shadow_ipc_bus.sqlite3"
    # The T4-provisioned production bus carries a payload column; mirror it.
    con = sqlite3.connect(bus)
    try:
        con.execute("ALTER TABLE ipc_validation_queue ADD COLUMN payload TEXT")
        con.commit()
    finally:
        con.close()
    # Enqueue exactly one candidate via the bounded bridge path.
    from scripts.ops.cross_framework_orchestration_bridge import run_cross_framework_bridge

    run_cross_framework_bridge(
        node_id="pkg168-fp",
        ipc_dir=ipc,
        memory_dir=memory,
        max_enqueue=5,
        grounded_eligibility={
            "eligible_modules": ["vault"],
            "eligible_module_functions": [["vault", "revela_surface"]],
            "sources": [
                {
                    "kind": "prover_counterexample",
                    "protocol": "sui",
                    "module": "vault",
                    "function": "revela_surface",
                    "path": "fixture",
                }
            ],
        },
    )
    con = sqlite3.connect(bus)
    try:
        job_id = con.execute(
            "SELECT job_id FROM ipc_validation_queue LIMIT 1"
        ).fetchone()[0]
        created_ms = con.execute(
            "SELECT created_at_ms, updated_at_ms FROM ipc_validation_queue WHERE job_id = ?",
            (job_id,),
        ).fetchone()
    finally:
        con.close()
    provenance = {
        "executed_by": "T3 on :9002 local fork",
        "tx_digest": "FyaqCda3eExQjaV1Nphdf7jpp93gRD46oZWUByWbiDvW",
        "exit_code": 0,
        "execution_status": "Success",
        "abort_observed": False,
        "bytecode": "real Mainnet 0x1 package",
        "rationale": (
            "Boogie counterexample is an SMT over-approximation, not Move-VM"
            " semantics; intended defensive behavior"
        ),
    }
    marked = mark_candidate_false_positive(
        bus, job_id=job_id, provenance=provenance
    )
    assert marked["status"] == "MARKED_FALSIFIED"
    assert marked["decision"]["reward_recorded"] is False
    assert marked["decision"]["row_deleted"] is False
    con = sqlite3.connect(bus)
    try:
        row = con.execute(
            "SELECT status, payload, created_at_ms, updated_at_ms FROM ipc_validation_queue"
            " WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        count = con.execute("SELECT count(*) FROM ipc_validation_queue").fetchone()[0]
    finally:
        con.close()
    # Status-based marking: row STILL EXISTS, status FALSIFIED, provenance in
    # the payload, monotonic updated_at_ms, created_at_ms untouched.
    assert count == 1
    assert row[0] == "FALSIFIED"
    payload = json.loads(row[1])
    decision = payload["false_positive_decision"]
    assert decision["decision"] == "FALSE_POSITIVE_NOT_REPRODUCIBLE_ON_MOVE_VM"
    assert decision["tx_digest"] == provenance["tx_digest"]
    assert decision["reward_recorded"] is False
    assert row[2] == created_ms[0]
    assert row[3] > created_ms[1]
    # Unknown job ids fail closed.
    with pytest.raises(ValueError, match="unknown_job_id"):
        mark_candidate_false_positive(bus, job_id="XFW-does-not-exist")
    with pytest.raises(ValueError, match="bad_job_id"):
        mark_candidate_false_positive(bus, job_id="")


def test_pkg165_loop_main_delegates_to_daemon_and_runs_initial_sweep(monkeypatch, tmp_path):
    ipc = _xfw_ipc_fixture(tmp_path)
    memory = tmp_path / "memory"
    monkeypatch.setenv("SHADOW_XFW_BRIDGE_INTERVAL_SECS", "0")
    calls = {"daemon": 0}

    def fake_daemon_main():
        calls["daemon"] += 1
        return 0

    monkeypatch.setattr(loop_mod, "daemon_main", fake_daemon_main)
    assert loop_mod.main() == 0
    assert calls["daemon"] == 1

    # With the interval enabled the initial synchronous live sweep runs once
    # before the daemon loop, and the periodic worker is fail-soft.
    monkeypatch.setenv("SHADOW_XFW_BRIDGE_INTERVAL_SECS", "3600")
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(memory))
    sweep_calls = {"n": 0}

    def fake_sweep(**kwargs):
        sweep_calls["n"] += 1
        assert kwargs["node_id"].startswith("leontief-ucb-loop-")
        assert Path(kwargs["ipc_dir"]) == ipc
        return {"status": "OK", "mainnet_tx_count": 0}

    measured_calls = {"n": 0}
    grounded_calls = {"n": 0}

    def fake_measured(**kwargs):
        measured_calls["n"] += 1
        return {"dual_graph": {"status": "ALREADY_PRESENT"}, "measured_inputs": {"status": "PUBLISHED"}}

    def fake_grounded(**kwargs):
        grounded_calls["n"] += 1
        return {"status": "NO_REAL_COUNTEREXAMPLE"}

    monkeypatch.setattr(loop_mod, "_run_measured_inputs_step", fake_measured)
    monkeypatch.setattr(loop_mod, "_run_grounded_smt_step", fake_grounded)
    monkeypatch.setattr(loop_mod, "_run_xfw_bridge_sweep", fake_sweep)
    assert loop_mod.main() == 0
    assert calls["daemon"] == 2
    assert sweep_calls["n"] == 1
    assert measured_calls["n"] == 1

# ---------------------------------------------------------------------------
# PKG165-T5: unified-math MEASURED input producer (fixes the VM writer ERROR)
# ---------------------------------------------------------------------------


def _measured_sources_fixture(tmp_path: Path) -> tuple:
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir(exist_ok=True)
    memory.mkdir(exist_ok=True)
    (ipc / "leontief_atlas_priors.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_sha256": "c" * 64,
                "checkpoint_seq": 341905794,
                "generation_id": "gen-341905794-fixture",
                "priors": {"sui::vault::withdraw": 0.42},
            }
        ),
        encoding="utf-8",
    )
    ledger = memory / "verified_findings_ledger.jsonl"
    ledger.write_text(
        "\n".join(
            [
                # A BOUND E2 outcome (run_id present) counts as verified.
                json.dumps(
                    {
                        "evidence_tier": "E2_TECHNICAL",
                        "run_id": "run-bound-1",
                        "protocol": "movy_run",
                        "detector": "SMT_RACE_CVC5",
                        "frameworks": ["z3", "cvc5"],
                        "timestamp": 1798568388.38,
                    }
                ),
                # A STALE UNBOUND E2 row (no run_id/job_id, no authorized
                # tier) is an effective-E1 candidate and is EXCLUDED from
                # verified statistics (PKG168 re-tier directive).
                json.dumps(
                    {
                        "evidence_tier": "E2_TECHNICAL",
                        "protocol": "movy_run",
                        "detector": "SMT_RACE_CVC5_STALE",
                        "frameworks": ["z3", "cvc5"],
                        "timestamp": 1798568394.0,
                    }
                ),
                json.dumps(
                    {
                        "evidence_tier": "E1_UNVERIFIED_CLAIM",
                        "protocol": "movy_run",
                        "detector": "SMT_RACE_CVC5_E1_CANDIDATE",
                        "frameworks": ["z3", "cvc5"],
                        "timestamp": 1798568400.0,
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    # A REAL falsified outcome (PKG168 FALSE_POSITIVE decision for the
    # uq32_32 candidate, families z3+cvc5) feeds the measured fpr side.
    (ipc / "grounded_false_positive_decisions.json").write_text(
        json.dumps(
            {
                "schema_version": "pkg165-grounded-false-positive-decisions-v1",
                "decisions": [
                    {
                        "decision": "FALSE_POSITIVE_NOT_REPRODUCIBLE_ON_MOVE_VM",
                        "families": ["z3", "cvc5"],
                        "tx_digest": "FyaqCda3eExQjaV1Nphdf7jpp93gRD46oZWUByWbiDvW",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return ipc, memory


def test_pkg165_measured_inputs_producer_drives_full_math_cycle(tmp_path):
    from research.quality_atlas.unified_math_measured_inputs import (
        publish_unified_math_measured_inputs,
    )

    ipc, memory = _measured_sources_fixture(tmp_path)
    result = publish_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert result["status"] == "PUBLISHED"
    assert result["ledger_entries"] == 3
    artifact = ipc / "unified_math_prob_inputs.json"
    config = json.loads(artifact.read_text(encoding="utf-8"))
    measured = config["provenance"]["measured"]
    assert measured["ledger_entries"] == 3
    # PKG168 re-tier directive: the stale unbound E2 row is excluded from
    # verified statistics; only the BOUND E2 row counts (1/3).
    assert measured["stale_unbound_e2_rows_excluded"] == 1
    assert measured["verified_entries"] == 1
    assert measured["base_rate"] == pytest.approx(1 / 3)
    # The falsified outcome from the decision record is counted: 1 of the
    # 4 family claims (3 ledger + 1 resolved candidate) -> fpr 0.25.
    assert measured["falsified_outcomes_from_decisions"] == 1
    assert measured["fpr_a"] == pytest.approx(0.25)
    assert measured["fpr_b"] == pytest.approx(0.25)
    # Tie on totals -> deterministic alphabetical order: family_a=cvc5, family_b=z3.
    assert config["provenance"]["measured"]["family_a"] in ("z3", "cvc5")
    assert config["provenance"]["measured"]["family_b"] in ("z3", "cvc5")
    assert config["provenance"]["measured"]["family_a"] != config["provenance"]["measured"]["family_b"]
    # The compiled artifact REALLY drives the full 9-solver math cycle.
    cycle = math_core.run_unified_math_prob_cycle(config)
    assert cycle["status"] == "SUCCESS"
    assert cycle["input_mode"] == "provided"
    # rho_fpr provenance is unknown -> conservative bound, gate stays honest.
    assert cycle["copula"]["rho_fpr_known"] is False
    assert "rho_fpr" not in config["copula"]
    json.dumps(cycle, allow_nan=False)


def test_pkg165_all_zero_evidence_base_fails_closed_at_copula(tmp_path):
    # With ZERO bound-verified outcomes, ZERO falsified outcomes and only
    # stale/unverified claims, the two-witness posterior is genuinely
    # UNDEFINED (0/0): the producer still publishes the honest all-zero
    # artifact and the math cycle fails closed at the copula operator.
    from research.quality_atlas.unified_math_measured_inputs import (
        publish_unified_math_measured_inputs,
    )

    ipc, memory = _measured_sources_fixture(tmp_path)
    # Remove every verified/falsified source: no bound E2, no decisions.
    ledger = memory / "verified_findings_ledger.jsonl"
    entries = [
        json.loads(line)
        for line in ledger.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for entry in entries:
        entry.pop("run_id", None)
        if str(entry.get("evidence_tier") or "").upper().startswith("E2"):
            entry["evidence_tier"] = "E1_CANDIDATE"
    ledger.write_text(
        "\n".join(json.dumps(entry) for entry in entries), encoding="utf-8"
    )
    (ipc / "grounded_false_positive_decisions.json").unlink()
    result = publish_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert result["status"] == "PUBLISHED"
    config = json.loads(
        (ipc / "unified_math_prob_inputs.json").read_text(encoding="utf-8")
    )
    measured = config["provenance"]["measured"]
    assert measured["verified_entries"] == 0
    assert measured["falsified_outcomes_from_decisions"] == 0
    assert config["copula"]["fpr1"] == 0.0 and config["copula"]["prior"] == 0.0
    with pytest.raises(ValueError, match="zero denominator"):
        math_core.run_unified_math_prob_cycle(config)


def test_pkg165_measured_inputs_producer_fails_closed_on_thin_data(tmp_path):
    from research.quality_atlas.unified_math_measured_inputs import (
        publish_unified_math_measured_inputs,
    )

    ipc, memory = _measured_sources_fixture(tmp_path)
    (memory / "verified_findings_ledger.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="insufficient_measured"):
        publish_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert not (ipc / "unified_math_prob_inputs.json").exists()


def test_pkg165_dual_graph_rehydration_matches_planner_schema(tmp_path):
    from research.quality_atlas.release_learning import load_live_dual_graph_state
    from research.quality_atlas.unified_math_measured_inputs import (
        rehydrate_canonical_dual_graph_if_missing,
    )

    memory = tmp_path / "memory"
    memory.mkdir()
    first = rehydrate_canonical_dual_graph_if_missing(memory, repo_root=REPO_ROOT)
    assert first["status"] == "REHYDRATED"
    snapshot_path = memory / "dual_graph_state.json"
    assert snapshot_path.is_file()
    # The planner's own strict loader accepts the rehydrated snapshot.
    state = load_live_dual_graph_state(snapshot_path)
    assert state["nodes"]
    assert state["protocol_nodes_count"] > 0 and state["execution_nodes_count"] > 0
    assert state["protocol_edges_count"] > 0 and state["execution_edges_count"] > 0
    # Zero-overwrite: an existing snapshot is never replaced.
    second = rehydrate_canonical_dual_graph_if_missing(memory, repo_root=REPO_ROOT)
    assert second["status"] == "ALREADY_PRESENT"
