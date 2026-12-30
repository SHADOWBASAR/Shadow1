"""PKG-162 R1 evidence-producer closure (Coordinator task
PKG162-R1-EVIDENCE-PRODUCER-CLOSURE, 2026-12-29).

R1 contract (Astra final review, manifest c861fe78...):
- The SMT2 race producer (extract_movy_traces_to_smt2_and_race, single OR dual
  same-family SMT SAT) is an E1 CANDIDATE producer, never E2_TECHNICAL.
- The real wired orthogonal-scan collector (_collect_orthogonal_scan_findings,
  reached via run_single_pass -> run_parallel_orthogonal_scans) demotes a
  sui-prover counterexample to E1: a single-family verifier signal without an
  orthogonal witness and without a provenance-bound :9006 patched-control
  read-back is never E2.
- The _build_leontief_finding_record helper DEFAULT tier is E1 (fail-closed);
  E2 is granted only by the canonical gate-verifier path (permanently
  fail-closed in the 18 P0 release regressions).
- No fabricated framework fallbacks (["z3", "cvc5"] is gone); frameworks carry
  ONLY the families that actually reported SAT.
- E1 data keeps flowing to the Knowledge Writer (feed_new_findings_to_leontief_
  priors -> edge_memory ingest) unchanged -- the sink is disjoint from R1.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def orch():
    path = REPO_ROOT / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("pkg162_r1_evidence_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GROUNDED_SMT2 = """;; [BYTECODE_GROUNDED_SMT2] obligation pool_invariant
(set-logic QF_LIA)
(declare-fun x () Int)
(assert (> x 0))
(check-sat)
"""


def _fake_solver_run(z3_status: str, cvc5_status: str):
    """Canned z3/cvc5 solver outputs keyed by the invoked binary name."""

    def _run(args, *a, **k):
        binary = str(args[0]).lower()
        if binary.endswith("z3"):
            out = {"SAT": "sat", "UNSAT": "unsat", "ERROR": "unknown"}[z3_status]
        elif binary.endswith("cvc5"):
            out = {"SAT": "sat", "UNSAT": "unsat", "ERROR": "unknown"}[cvc5_status]
        else:
            raise AssertionError(f"unexpected solver binary: {args[0]}")
        return SimpleNamespace(returncode=0, stdout=out + "\n", stderr="")

    return _run


@pytest.fixture()
def race_harness(orch, monkeypatch, tmp_path):
    fed: list[dict] = []
    monkeypatch.setattr(
        orch,
        "feed_new_findings_to_leontief_priors",
        lambda findings: (fed.extend(findings), {"status": "TEST_HOOK"})[1],
    )
    # force the shutil.which branch so no real solver binary is required
    monkeypatch.setattr(orch.shutil, "which", lambda name: f"/fake/{name}")

    def run_race(z3_status: str, cvc5_status: str):
        run_dir = tmp_path / f"run_{z3_status}_{cvc5_status}"
        smt_dir = run_dir / "smt2_obligations"
        smt_dir.mkdir(parents=True)
        (smt_dir / "pool_invariant.smt2").write_text(GROUNDED_SMT2, encoding="utf-8")
        monkeypatch.setattr(orch.subprocess, "run", _fake_solver_run(z3_status, cvc5_status))
        fed.clear()
        result = orch.extract_movy_traces_to_smt2_and_race(str(run_dir))
        return result, list(fed)

    return run_race


# ---------------------------------------------------------------------------
# R1 producer 1: SMT2 race (single OR dual same-family SAT) -> E1 candidate
# ---------------------------------------------------------------------------


def test_r1_single_sat_race_producer_is_e1_never_e2(orch, race_harness):
    """z3 SAT / cvc5 UNSAT (the Astra-cited single-SAT shape): the finding fed to
    the Knowledge Writer is an E1 candidate -- never E2_TECHNICAL."""
    result, fed = race_harness("SAT", "UNSAT")
    assert result["sat_count"] == 1
    assert len(fed) == 1
    finding = fed[0]
    assert finding["evidence_tier"] == "E1"
    assert "E2" not in finding["evidence_tier"]
    assert finding["frameworks"] == ["z3"]  # only the family that actually said SAT
    assert "E1_CANDIDATE" in finding["detector"]


def test_r1_dual_same_family_sat_race_producer_is_e1_never_e2(orch, race_harness):
    """z3 AND cvc5 SAT (same DPLL(T) family): still E1 -- dual same-family SMT SAT
    is not a pair of orthogonal witnesses and carries no bound patched read-back."""
    result, fed = race_harness("SAT", "SAT")
    assert result["sat_count"] == 1
    assert len(fed) == 1
    finding = fed[0]
    assert finding["evidence_tier"] == "E1"
    assert "E2" not in finding["evidence_tier"]
    assert sorted(finding["frameworks"]) == ["cvc5", "z3"]


def test_r1_race_frameworks_never_fabricated(orch, race_harness):
    """A cvc5 transport ERROR must not produce a fabricated ["z3", "cvc5"]
    fallback; only the family that actually reported SAT is listed."""
    _result, fed = race_harness("SAT", "ERROR")
    assert len(fed) == 1
    assert fed[0]["frameworks"] == ["z3"]


def test_r1_no_sat_race_yields_no_finding_but_e1_flow_intact(orch, race_harness):
    """UNSAT/UNSAT yields no finding (no fabricated candidates), while SAT races
    keep flowing as E1 -- E1 data is never switched off."""
    result, fed = race_harness("UNSAT", "UNSAT")
    assert result["sat_count"] == 0
    assert fed == []


# ---------------------------------------------------------------------------
# R1 producer 2: real wired orthogonal-scan collector (sui-prover counterexample)
# ---------------------------------------------------------------------------


def test_r1_wired_collector_sui_prover_counterexample_is_e1(orch):
    """_collect_orthogonal_scan_findings (the collector actually wired into
    run_single_pass -> run_parallel_orthogonal_scans) demotes a sui-prover
    counterexample to E1: single verifier family, no orthogonal witness, no
    provenance-bound :9006 patched-control read-back."""
    findings = orch._collect_orthogonal_scan_findings(
        "cetus_clmm",
        {
            "sui_prover": {
                "status": "COUNTEREXAMPLE_FOUND",
                "stdout_excerpt": "error: prover::ensures does not hold",
            }
        },
    )
    sp = [f for f in findings if f["detector"] == "SUI_PROVER_COUNTEREXAMPLE"]
    assert len(sp) == 1
    assert sp[0]["evidence_tier"] == "E1"
    assert "E2" not in sp[0]["evidence_tier"]
    assert sp[0]["frameworks"] == ["sui_prover"]


def test_r1_collector_clean_prover_result_yields_no_counterexample_finding(orch):
    findings = orch._collect_orthogonal_scan_findings(
        "cetus_clmm",
        {"sui_prover": {"status": "EXECUTED", "verification_passed": True}},
    )
    assert all(f["detector"] != "SUI_PROVER_COUNTEREXAMPLE" for f in findings)


# ---------------------------------------------------------------------------
# R1 helper default: fail-closed E1 (no helper default can mint E2)
# ---------------------------------------------------------------------------


def test_r1_leontief_record_helper_default_tier_is_e1(orch):
    record = orch._build_leontief_finding_record(
        protocol="cetus_clmm",
        module="smt2_race",
        function="pool_invariant",
        detector="SMT_RACE_SAT",
        evidence_tier="",  # omitted/empty -> fail-closed default
        frameworks=["z3"],
        summary="grounded race",
    )
    assert record["evidence_tier"] == "E1"
    assert "E2" not in record["evidence_tier"]


def test_r1_only_canonical_gate_path_may_name_e2(orch):
    """The single remaining E2 mention in the orchestrator is the canonical
    gate-verifier branch (independent family AND bound receipt), which the 18
    P0 release regressions prove is permanently fail-closed (no receipt on this
    path can ever satisfy it). No other producer names E2."""
    source = (REPO_ROOT / "scripts" / "movy_dual_solver_sync_orchestrator.py").read_text(
        encoding="utf-8"
    )
    producers = [
        line for line in source.splitlines()
        if "evidence_tier=" in line and "E2_TECHNICAL" in line
    ]
    assert len(producers) == 1, producers
    assert "e2_confirmed" in producers[0]  # the fail-closed canonical gate only
