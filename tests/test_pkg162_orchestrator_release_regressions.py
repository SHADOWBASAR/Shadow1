"""PKG-162 P0 orchestrator release regressions (Coordinator task
PKG162-P0-ORCHESTRATOR-REGRESSION-CLOSURE, 2026-12-29).

Covers exactly the two release-blocking P0 findings from the VM2 rapid-bloom
run (299 passed / 16 failed / VM2_FINAL_PY_RC=1):

1. build_worker_launch_argv IndexError: `movy sui test --machine-output <report>`
   (and every other subcommand without -o/--output) crashed the monitor pass at
   the unguarded `_movy_flag_values(cmd_argv, ("-o", "--output"))[0]` lookup.
2. E2 evidence inflation: the SOLVER_METRICS/solver_witnesses correlation path
   delivers EXCLUSIVELY E1 / UNVERIFIED_PENDING_CONTROL. Same-family SMT
   solvers are NOT two orthogonal witnesses, a boogie/sui-prover SAT label is
   not a proven independent witness, and NO receipt accepted on this
   self-reported IPC path (however syntactically valid: invented 64-hex
   digests, mismatched checkpoints/targets, diff text without patch bytes)
   proves a REAL :9006 patched-control replay. E2/ControlPASS is granted only
   by an already-existing canonical gate verifier with provenance-bound
   read-back receipts; none is wired into this path, so promotion stays
   fail-closed while the productive E1 candidate flow continues.

No existing tests or verifiers are modified here; nothing is weakened.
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
    spec = importlib.util.spec_from_file_location("pkg162_orchestrator_release_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# P0-1: no IndexError for argv without -o/--output (real Movy CLI contract:
# 'movy sui test -l <pkg> --machine-output <report>' carries no output flag)
# ---------------------------------------------------------------------------


def test_p0_machine_output_sui_test_argv_without_o_never_indexerrors(orch):
    argv = orch.build_worker_launch_argv(
        "sui_test_vm2",
        "/usr/local/bin/movy sui test -l /tmp/pkg --machine-output /tmp/test_report.json",
    )
    assert argv[0] == "/usr/local/bin/movy"
    assert "--machine-output" in argv
    # must not raise and must not invent an -o flag
    assert "-o" not in argv
    assert "--output" not in argv


@pytest.mark.parametrize(
    "cmd",
    [
        "/usr/local/bin/movy sui build-deploy -l /tmp/pkg --checkpoint 341905794",
        "/usr/local/bin/movy sui static-analysis -l /tmp/pkg",
        "/usr/local/bin/movy sui trace-tx --tx ABC --sequence 1 --trace",
    ],
)
def test_p0_no_output_flag_subcommands_never_indexerror(orch, cmd):
    argv = orch.build_worker_launch_argv("vm2_worker", cmd)
    assert isinstance(argv, list) and argv


def test_p0_output_flag_argv_still_resolved(orch):
    argv = orch.build_worker_launch_argv(
        "cetus_clmm",
        "/usr/local/bin/movy sui fuzz -o /srv/shadow/prod/movy_runs/cetus_clmm/output_latest --time-limit 86400",
    )
    assert "-o" in argv
    assert argv[argv.index("-o") + 1].endswith("output_latest")


# ---------------------------------------------------------------------------
# P0-2: same-family dual SMT SAT stays E1; E2 only with an independent family
# AND a digest-bound :9006 patched-control replay receipt
# ---------------------------------------------------------------------------


_VALID_REPLAY = {
    "rpc": "http://127.0.0.1:9006",
    "checkpoint": 341905794,
    "source_diff": "--- a/sources/x.move\n+++ b/sources/x.move\n@@ -1,2 +1,3 @@",
    "bytecode_diff": "0xa11ceb0b..00010203 >> modules/x.mv",
    "reader_receipt": {"receipt_sha256": "c" * 64, "verified": True},
}


def _race(orch, target, predicate, **families):
    cp = orch.normalize_mainnet_checkpoint(orch.MAINNET_LATEST_CHECKPOINT)
    race = {
        "grounded": True,
        "provenance": "BYTECODE_GROUNDED_SMT2",
        "checkpoint": cp,
        "target": target,
        "predicate": predicate,
        "witness_hex": ["0x1"],
        "witness_u64": [7],
    }
    race.update(families)
    return race


@pytest.fixture()
def leontief_capture(orch, monkeypatch, tmp_path):
    metrics_file = tmp_path / "solver_racing_metrics.json"
    shm_wit = tmp_path / "solver_witnesses.json"
    fed: list[dict] = []
    monkeypatch.setattr(orch, "SOLVER_METRICS", str(metrics_file))
    monkeypatch.setattr(orch, "SHM_WITNESSES", str(shm_wit))
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.setattr(
        orch,
        "feed_new_findings_to_leontief_priors",
        lambda findings: (fed.extend(findings), {"status": "TEST_HOOK"})[1],
    )

    def run(races):
        metrics_file.write_text(json.dumps({"total_races": len(races), "recent_races": races}), encoding="utf-8")
        fed.clear()
        orch.inject_smt_witnesses_into_ipc_and_queues()
        return {f["function"]: f for f in fed}

    return run


def test_p0_dual_same_family_smt_sat_alone_stays_e1(orch, leontief_capture):
    """z3 AND cvc5 are the SAME solver family: dual SMT SAT alone must be
    delivered as an E1 candidate -- no E2_TECHNICAL, no confirmed reward."""
    fed = leontief_capture([
        _race(orch, "cetus_clmm", "dual_smt_only", z3={"status": "SAT"}, cvc5={"status": "SAT"}),
    ])
    cand = fed["dual_smt_only"]
    assert cand["evidence_tier"] == "E1"
    assert "E2" not in cand["evidence_tier"]
    assert sorted(cand["frameworks"]) == ["cvc5", "z3"]  # real SAT families only
    assert "E1_CANDIDATE" in cand["detector"]


def test_p0_single_smt_sat_stays_e1(orch, leontief_capture):
    fed = leontief_capture([
        _race(orch, "navi_prime", "single_smt", z3={"status": "SAT"}, cvc5={"status": "TIMEOUT"}),
    ])
    assert fed["single_smt"]["evidence_tier"] == "E1"
    assert fed["single_smt"]["frameworks"] == ["z3"]


def test_p0_no_sat_yields_no_finding(orch, leontief_capture):
    fed = leontief_capture([
        _race(orch, "suilend", "no_sat", z3={"status": "UNSAT"}, cvc5={"status": "UNSAT"}),
    ])
    assert fed == {}


def test_p0_independent_family_without_bound_receipt_stays_e1(orch, leontief_capture):
    """An independent family (boogie) confirming the obligation is STILL only E1
    without a digest-bound :9006 patched-control replay receipt."""
    fed = leontief_capture([
        _race(
            orch, "kriya", "independent_no_receipt",
            z3={"status": "SAT"}, cvc5={"status": "SAT"}, boogie={"status": "SAT"},
        ),
    ])
    assert fed["independent_no_receipt"]["evidence_tier"] == "E1"


def test_p0_independent_family_label_with_invented_valid_hex_receipt_stays_e1(orch, leontief_capture):
    """Adversarial: a boogie SAT label PLUS a syntactically valid, fully-shaped
    (but invented) 64-hex receipt must STILL be E1 -- no acceptance schema on
    this self-reported correlation path."""
    race = _race(
        orch, "flowx", "invented_hex_receipt",
        z3={"status": "SAT"}, cvc5={"status": "SAT"}, boogie={"status": "SAT"},
    )
    race["patched_control_replay"] = json.loads(json.dumps(_VALID_REPLAY))
    fed = leontief_capture([race])
    assert fed["invented_hex_receipt"]["evidence_tier"] == "E1"
    assert "E2" not in fed["invented_hex_receipt"]["evidence_tier"]


def test_p0_checkpoint_mismatch_receipt_stays_e1(orch, leontief_capture):
    """Adversarial: receipt checkpoint != race checkpoint (binding mismatch)."""
    race = _race(
        orch, "kriya", "cp_mismatch",
        z3={"status": "SAT"}, cvc5={"status": "SAT"}, boogie={"status": "SAT"},
    )
    replay = json.loads(json.dumps(_VALID_REPLAY))
    replay["checkpoint"] = 12345  # != race checkpoint
    race["patched_control_replay"] = replay
    fed = leontief_capture([race])
    assert fed["cp_mismatch"]["evidence_tier"] == "E1"


def test_p0_target_mismatch_receipt_stays_e1(orch, leontief_capture):
    """Adversarial: replay bound to a different target than the race."""
    race = _race(
        orch, "kriya", "target_mismatch",
        z3={"status": "SAT"}, cvc5={"status": "SAT"}, boogie={"status": "SAT"},
    )
    replay = json.loads(json.dumps(_VALID_REPLAY))
    replay["target"] = "cetus_clmm"  # != race target
    race["patched_control_replay"] = replay
    fed = leontief_capture([race])
    assert fed["target_mismatch"]["evidence_tier"] == "E1"


def test_p0_diff_text_without_patch_bytes_stays_unverified(orch, tmp_path):
    """Adversarial: plain 'diff' strings without any patch bytes/markers."""
    fake = json.loads(json.dumps(_VALID_REPLAY))
    fake["source_diff"] = "no patch here at all"
    fake["bytecode_diff"] = "also nothing"
    cands = _candidates(orch, tmp_path, [_witness("patchless_diff", fake)])
    assert cands[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands[0]["patched_control_passed"] is False


# ---------------------------------------------------------------------------
# P0-2b: manipulated / missing receipt digests fail closed in the candidate
# builder (patched-control pass is never granted from a bad receipt)
# ---------------------------------------------------------------------------


def _witness(predicate: str, replay) -> dict:
    wit = {
        "target_protocol": "scallop",
        "predicate": predicate,
        "z3": {"status": "SAT"},
        "cvc5": {"status": "SAT"},
        "patched_control": "ZERO_LOSS_PASS",
        "patched_control_passed": True,
    }
    if replay is not None:
        wit["patched_control_replay"] = replay
    return wit


def _candidates(orch, tmp_path, witnesses):
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir(parents=True, exist_ok=True)
    movy_runs = tmp_path / "movy_runs"
    movy_runs.mkdir(parents=True, exist_ok=True)
    (ipc_root / "solver_witnesses.json").write_text(json.dumps(witnesses), encoding="utf-8")
    return orch._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )


def test_p0_missing_receipt_fails_closed(orch, tmp_path):
    cands = _candidates(orch, tmp_path, [_witness("no_receipt", None)])
    assert cands[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands[0]["patched_control_passed"] is False


def test_p0_manipulated_receipt_digest_fails_closed(orch, tmp_path):
    bad_digest = json.loads(json.dumps(_VALID_REPLAY))
    bad_digest["reader_receipt"]["receipt_sha256"] = "deadbeef"  # not a 64-hex sha256
    cands = _candidates(orch, tmp_path, [_witness("bad_digest", bad_digest)])
    assert cands[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands[0]["patched_control_passed"] is False


def test_p0_receipt_verified_flag_falsified_fails_closed(orch, tmp_path):
    unverified = json.loads(json.dumps(_VALID_REPLAY))
    unverified["reader_receipt"]["verified"] = False
    cands = _candidates(orch, tmp_path, [_witness("unverified_receipt", unverified)])
    assert cands[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands[0]["patched_control_passed"] is False


def test_p0_missing_checkpoint_binding_fails_closed(orch, tmp_path):
    unbound = json.loads(json.dumps(_VALID_REPLAY))
    del unbound["checkpoint"]
    cands = _candidates(orch, tmp_path, [_witness("unbound_receipt", unbound)])
    assert cands[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands[0]["patched_control_passed"] is False


def test_p0_even_fully_shaped_receipt_never_passes_control_on_this_path(orch, tmp_path):
    """FINAL contract: on this correlation path NO receipt -- not even a fully
    shaped, digest-valid, checkpoint-bound one -- grants a ControlPASS; the
    predicate is permanently fail-closed pending a canonical gate verifier."""
    cands = _candidates(orch, tmp_path, [_witness("shaped_receipt_still_e1", json.loads(json.dumps(_VALID_REPLAY)))])
    assert cands[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands[0]["patched_control_passed"] is False
