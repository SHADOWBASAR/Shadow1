"""MOVY06 grounded solver witness injection regressions.

The consumer for SAT witnesses is the target-scoped
`<MOVY_RUNS>/<target>/output_latest/solver_witnesses/*.json` directory.  These
checks never launch Movy, solvers, databases, or cloud services.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def orchestrator(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy06_orchestrator_under_test", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    movy_runs = tmp_path / "movy_runs"
    shm_ipc = tmp_path / "shadow_ipc"
    monkeypatch.setattr(module, "MOVY_RUNS", str(movy_runs))
    monkeypatch.setattr(module, "SHM_IPC", str(shm_ipc))
    monkeypatch.setattr(module, "SHM_WITNESSES", str(shm_ipc / "solver_witnesses.json"))
    monkeypatch.setattr(module, "SOLVER_METRICS", str(movy_runs / "solver_racing_metrics.json"))
    monkeypatch.setattr(module, "MAINNET_LATEST_CHECKPOINT", 341905794)
    monkeypatch.setattr(module, "log", Mock())
    monkeypatch.setattr(module, "feed_new_findings_to_leontief_priors", Mock())
    return module


def _sat_race(target: str, pred: str = "CHECKED_SHLW", value: int = 42) -> dict:
    return {
        "grounded": True,
        "provenance": "BYTECODE_GROUNDED_SMT2",
        "target": target,
        "predicate": pred,
        "checkpoint": 341905794,
        "witness_u64": [value],
        "witness_hex": [f"#x{value:064x}"],
        "cvc5": {"status": "SAT"},
        "z3": {"status": "UNSAT"},
    }


def _write_metrics(module, races: list[dict]) -> None:
    Path(module.SOLVER_METRICS).parent.mkdir(parents=True, exist_ok=True)
    Path(module.SOLVER_METRICS).write_text(
        json.dumps({"grounded_only": True, "total_races": len(races), "recent_races": races}),
        encoding="utf-8",
    )


def _make_consumer(module, target: str) -> Path:
    out = Path(module.MOVY_RUNS) / target / "output_latest"
    out.mkdir(parents=True, exist_ok=True)
    return out


def test_grounded_sat_race_injects_into_exact_existing_target_consumer(orchestrator):
    _make_consumer(orchestrator, "cetus_clmm")
    _write_metrics(orchestrator, [_sat_race("cetus_clmm")])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 1

    witness_files = list((Path(orchestrator.MOVY_RUNS) / "cetus_clmm" / "output_latest" / "solver_witnesses").glob("sat_witness_*.json"))
    assert len(witness_files) == 1
    record = json.loads(witness_files[0].read_text(encoding="utf-8"))
    assert record["grounded"] is True
    assert record["target"] == "cetus_clmm"
    assert record["provenance"] == "BYTECODE_GROUNDED_SMT2"
    assert record["magic_numbers"]


def test_unknown_grounded_sat_target_fails_closed_instead_of_round_robin(orchestrator):
    _make_consumer(orchestrator, "cetus_clmm")
    _make_consumer(orchestrator, "deepbook")
    _write_metrics(orchestrator, [_sat_race("unknown_protocol_from_header")])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 0

    assert not list(Path(orchestrator.MOVY_RUNS).glob("*/output_latest/solver_witnesses/sat_witness_*.json"))
    shm_payload = json.loads(Path(orchestrator.SHM_WITNESSES).read_text(encoding="utf-8"))
    assert len(shm_payload) == 1  # IPC readback keeps the grounded row for diagnostics/control generation.
    assert shm_payload[0]["target"] == "unknown_protocol_from_header"
    log_text = "\n".join(str(call.args[0]) for call in orchestrator.log.call_args_list if call.args)
    assert "skipped_unroutable=1" in log_text


def test_alias_target_injects_only_when_combined_worker_consumer_exists(orchestrator):
    _make_consumer(orchestrator, "turbos_bucket_aftermath")
    _write_metrics(orchestrator, [_sat_race("turbos")])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 1

    witness_files = list((Path(orchestrator.MOVY_RUNS) / "turbos_bucket_aftermath" / "output_latest" / "solver_witnesses").glob("sat_witness_*.json"))
    assert len(witness_files) == 1
    assert json.loads(witness_files[0].read_text(encoding="utf-8"))["target"] == "turbos_bucket_aftermath"


def test_empty_sat_model_remains_fail_closed(orchestrator):
    _make_consumer(orchestrator, "cetus_clmm")
    race = _sat_race("cetus_clmm")
    race["witness_u64"] = []
    race["witness_hex"] = []
    race["magic_numbers"] = ["0", "0x0", "#x" + "0" * 64]
    _write_metrics(orchestrator, [race])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 0
    assert not list(Path(orchestrator.MOVY_RUNS).glob("*/output_latest/solver_witnesses/sat_witness_*.json"))
    log_text = "\n".join(str(call.args[0]) for call in orchestrator.log.call_args_list if call.args)
    assert "skipped_empty_model=1" in log_text


@pytest.mark.parametrize("invalid_provenance", [None, "UNVERIFIED", "LEGACY_SMT2"])
def test_unverified_provenance_never_becomes_grounded_bytecode(orchestrator, invalid_provenance):
    _make_consumer(orchestrator, "cetus_clmm")
    race = _sat_race("cetus_clmm")
    race["provenance"] = invalid_provenance
    _write_metrics(orchestrator, [race])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 0
    assert not list(Path(orchestrator.MOVY_RUNS).glob("*/output_latest/solver_witnesses/sat_witness_*.json"))
    assert json.loads(Path(orchestrator.SHM_WITNESSES).read_text(encoding="utf-8")) == []


def test_stale_magic_numbers_without_fresh_model_fail_closed(orchestrator):
    _make_consumer(orchestrator, "cetus_clmm")
    race = _sat_race("cetus_clmm")
    race["witness_u64"] = []
    race["witness_hex"] = []
    race["magic_numbers"] = ["18446744073709551615"]
    _write_metrics(orchestrator, [race])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 0
    assert not list(Path(orchestrator.MOVY_RUNS).glob("*/output_latest/solver_witnesses/sat_witness_*.json"))


@pytest.mark.parametrize("invalid_checkpoint", [None, 339738000, 341905793, "341905794", True])
def test_missing_legacy_or_stale_checkpoint_is_not_relabelled(orchestrator, invalid_checkpoint):
    _make_consumer(orchestrator, "cetus_clmm")
    race = _sat_race("cetus_clmm")
    race["checkpoint"] = invalid_checkpoint
    _write_metrics(orchestrator, [race])

    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 0
    assert not list(Path(orchestrator.MOVY_RUNS).glob("*/output_latest/solver_witnesses/sat_witness_*.json"))
    assert json.loads(Path(orchestrator.SHM_WITNESSES).read_text(encoding="utf-8")) == []


def test_grounded_race_producer_preserves_target_checkpoint_and_provenance(orchestrator, tmp_path, monkeypatch):
    smt_dir = tmp_path / "smt"
    movy_run_dir = Path(orchestrator.MOVY_RUNS) / "cetus_clmm"
    smt_dir.mkdir(parents=True)
    movy_run_dir.mkdir(parents=True)
    smt_file = smt_dir / "prop_checked.smt2"
    smt_file.write_text(
        ";; [BYTECODE_GROUNDED_SMT2]\n(model\n  (define-fun amount () (_ BitVec 64) #x000000000000002a)\n)\n(check-sat)\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(orchestrator.shutil, "which", lambda name: str(tmp_path / name))

    def fake_run(args, capture_output, text, timeout):
        class Result:
            returncode = 0
            stdout = "sat\n(model (define-fun amount () (_ BitVec 64) #x000000000000002a))"
            stderr = ""

        return Result()

    monkeypatch.setattr(orchestrator.subprocess, "run", fake_run)
    monkeypatch.setattr(orchestrator.os.path, "isfile", lambda path: path.endswith("z3") or path.endswith("cvc5"))

    result = orchestrator.extract_movy_traces_to_smt2_and_race(str(movy_run_dir), str(smt_dir))

    assert result["sat_count"] == 1
    race = result["races"][0]
    assert race["target"] == "cetus_clmm"
    assert race["checkpoint"] == 341905794
    assert race["provenance"] == "BYTECODE_GROUNDED_SMT2"
    assert race["witness_hex"]
