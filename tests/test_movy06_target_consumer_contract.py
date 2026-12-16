"""MOVY06 target-scoped worker-seed consumer contract regression.

SAT witness JSON may become a Movy worker seed only when it is scoped to the
same target and to the current Mainnet checkpoint.  This test does not launch
Movy, solvers, databases, cloud services, or mutate shared status files.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def orchestrator(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy06_target_consumer_under_test", script)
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
    return module


def _write_sat_bcs_seed(path: Path, *, target: str, checkpoint: int, package_digest: str = "cetus_pkg") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "grounded": True,
                "provenance": "BYTECODE_GROUNDED_SMT2",
                "target": target,
                "checkpoint": checkpoint,
                "package_digest": package_digest,
                "sequence": {"commands": [{"Call": {"function": "pool::flash_swap"}}]},
            }
        ),
        encoding="utf-8",
    )


def test_wrong_target_or_stale_checkpoint_sat_json_never_enters_worker_corpus(orchestrator):
    target = "cetus_clmm"
    eff_runs = Path(orchestrator.MOVY_RUNS)
    eff_ipc = Path(orchestrator.SHM_IPC)
    current_checkpoint = 341905794
    (eff_runs / target / "output_latest").mkdir(parents=True)

    _write_sat_bcs_seed(
        eff_ipc / "seeds" / "sat_bcs_seed_wrong_target.json",
        target="deepbook",
        checkpoint=current_checkpoint,
    )
    _write_sat_bcs_seed(
        eff_ipc / "seeds" / "sat_bcs_seed_stale_checkpoint.json",
        target=target,
        checkpoint=current_checkpoint - 1,
    )

    grounded_smt, seed_digests, seed_delta = orchestrator._collect_target_grounded_smt_and_seed_delta(
        target,
        str(eff_ipc),
        str(eff_runs),
        {"cetus_pkg"},
        current_checkpoint,
    )

    assert grounded_smt == []
    assert seed_digests == []
    assert seed_delta == 0
    assert not list((eff_runs / target / "output_latest" / "corpus").glob("sat_bcs_seed_*.json"))
