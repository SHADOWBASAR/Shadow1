"""Isolated writer-to-reader checks; never invoke the production corpus injector."""

import importlib.util
import json
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py"


@pytest.fixture
def injector(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("isolated_solver_injector", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "SOLVER_WITNESSES_SHM", str(tmp_path / "solver_witnesses.json"))
    monkeypatch.setattr(module, "SOLVER_METRICS", str(tmp_path / "solver_racing_metrics.json"))
    return module


def test_grounded_sat_witness_reaches_ptb_seed_consumer(injector):
    witness = {
        "grounded": True,
        "provenance": "BYTECODE_GROUNDED_SMT2",
        "target": "cetus_clmm",
        "checkpoint": 341905794,
        "predicate": "CHECKED_SHLW",
        "witness_u64": [42, 65],
        "witness_hex": ["#x2a"],
        "z3": {"status": "SAT"},
    }
    Path(injector.SOLVER_WITNESSES_SHM).write_text(
        json.dumps({"grounded_only": True, "grounded_sat_count": 1, "witnesses": [witness]}),
        encoding="utf-8",
    )
    loaded = injector.load_solver_witnesses()
    assert loaded == [witness]
    seeds = injector.generate_multi_hop_ptb_seeds(loaded)
    assert seeds
    assert seeds[0]["magic_number_pool"]["predicate"] == "CHECKED_SHLW"
    assert seeds[0]["sequence"]["inputs"][0]["U64"] == 42


@pytest.mark.parametrize("payload", [
    None,
    {"grounded_only": True, "grounded_sat_count": 0, "witnesses": []},
    {"grounded_only": True, "grounded_sat_count": 0, "witnesses": [
        {"grounded": False, "target": "cetus_clmm", "predicate": "NEGATIVE", "witness_u64": [42]}
    ]},
])
def test_absent_empty_or_ungrounded_solver_never_generates_ptb_seed(injector, payload):
    if payload is not None:
        Path(injector.SOLVER_WITNESSES_SHM).write_text(json.dumps(payload), encoding="utf-8")
    witnesses = injector.load_solver_witnesses()
    assert witnesses == []
    assert injector.generate_multi_hop_ptb_seeds(witnesses) == []
