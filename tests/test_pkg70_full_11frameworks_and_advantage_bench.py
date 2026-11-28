"""Deterministic offline tests for PKG-70: 6-Graph, Leontief & 11-Framework Audit + Advantage Benchmark."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

import pytest

from scripts.ops import run_full_system_audit_6graphs_leontief_11frameworks as pkg70


def _seed_move_targets(base_dir: Path) -> Path:
    mt = base_dir / "move_targets"
    pkg_dir = mt / "typus"
    src_dir = pkg_dir / "sources"
    src_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "typus"\nversion = "0.0.1"\n', encoding="utf-8")
    (src_dir / "vault.move").write_text(
        (
            "module typus::vault {\n"
            "    public fun get_reserve(): u64 { 0 }\n"
            "    fun helper_scale(x: u64): u64 { x }\n"
            "    public fun bad_shift(x: u256): u256 {\n"
            "        x << 4\n"
            "    }\n"
            "    public fun bad_div_mul(a: u64, b: u64, c: u64): u64 {\n"
            "        a / b * c\n"
            "    }\n"
            "    public fun flash_loan(amt: u64): u64 {\n"
            "        amt\n"
            "    }\n"
            "}\n"
        ),
        encoding="utf-8",
    )
    return mt


def _seed_memory_dir(base_dir: Path) -> Path:
    mem = base_dir / "memory"
    mem.mkdir(parents=True, exist_ok=True)
    (mem / "leontief_atlas_priors.json").write_text(
        json.dumps({"snapshot_sha256": "abc123", "priors": []}),
        encoding="utf-8",
    )
    asi_db = mem / "asi_arch_memory.db"
    conn = sqlite3.connect(str(asi_db))
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS sophia_episodes (id INTEGER PRIMARY KEY, note TEXT)")
        conn.execute("INSERT INTO sophia_episodes (note) VALUES ('ep1')")
        conn.commit()
    finally:
        conn.close()
    (mem / "cognee_feedback.json").write_text(json.dumps({"penalties": []}), encoding="utf-8")
    return mem


def test_audit_six_graph_engines_offline_parity(tmp_path: Path) -> None:
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"
    ipc.mkdir(parents=True, exist_ok=True)

    sec1 = pkg70.audit_six_graph_engines(mem, ipc, enable_live_probes=False)
    assert "real_ladybug" not in sys.modules
    assert sec1["ladybugdb"]["isolated_subprocess"] is True
    assert sec1["arcadedb"]["revision_consistency"]["readonly_verified"] is True
    assert sec1["helixdb"]["leontief_weight_allowed"] is True
    assert sec1["helixdb"]["confirmed_paths"] >= 1
    assert sec1["duckdb_pgq"]["shortest_paths_count"] >= 1
    assert sec1["sophia_cognee_puma_neo4j"]["sophia_episodes"] == 1
    assert sec1["sophia_cognee_puma_neo4j"]["cognee_feedback_present"] is True


def test_eleven_frameworks_honest_unavailable_when_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"
    monkeypatch.setattr(pkg70.shutil, "which", lambda _name: None)

    sec2 = pkg70.audit_eleven_frameworks_and_e2_corroboration(
        mt,
        mem,
        ipc,
        solver_bins={"z3": None, "cvc5": None},
    )
    assert len(sec2["frameworks"]) == 11
    by_name = {f["tool"]: f["status"] for f in sec2["frameworks"]}
    assert by_name["knowdit"] == "OK"
    assert by_name["z3_cvc5_dual_solver"] == "UNAVAILABLE"
    assert by_name["skry"] == "UNAVAILABLE"


def test_qf_bv256_dual_solver_e2_proof_and_patched_control(tmp_path: Path) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"

    def _fake_dual_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        smt_path = argv[-1]
        if smt_path.endswith("_candidate.smt2"):
            return {"returncode": 0, "stdout": "sat\n((val #x01))\n", "stderr": "", "duration_ms": 1.0}
        if smt_path.endswith("_patched.smt2"):
            return {"returncode": 0, "stdout": "unsat\n", "stderr": "", "duration_ms": 1.0}
        return {"returncode": 0, "stdout": "ok\n", "stderr": "", "duration_ms": 1.0}

    sec2 = pkg70.audit_eleven_frameworks_and_e2_corroboration(
        mt,
        mem,
        ipc,
        command_runner=_fake_dual_runner,
        solver_bins={"z3": "z3", "cvc5": "cvc5"},
    )
    assert sec2["e2_proofs_count"] >= 2
    assert sec2["e2_ledger_appended"] >= 2
    for finding in sec2["findings"]:
        if finding["evidence_tier"] == "E2_TECHNICAL_PROOF":
            assert finding["reward"] > 0.0
            assert finding["patched_control"] == "unsat"
            assert "FAMILY_STATIC_AST_DATALOG" in finding["verifier_families"]
            assert "FAMILY_FORMAL_SMT_DUAL_SOLVER" in finding["verifier_families"]

    ledger_lines = (mem / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ledger_lines) == sec2["e2_ledger_appended"]


def test_single_family_stays_e1_candidate_zero_reward(tmp_path: Path) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"

    def _single_solver_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        if argv[0] == "z3":
            return {"returncode": 0, "stdout": "sat\n", "stderr": "", "duration_ms": 1.0}
        return {"returncode": 1, "stdout": "unknown\n", "stderr": "", "duration_ms": 1.0}

    sec2 = pkg70.audit_eleven_frameworks_and_e2_corroboration(
        mt,
        mem,
        ipc,
        command_runner=_single_solver_runner,
        solver_bins={"z3": "z3", "cvc5": "cvc5"},
    )
    assert sec2["e2_proofs_count"] == 0
    assert sec2["e1_candidates_count"] >= 1
    assert all(f["reward"] == 0.0 for f in sec2["findings"])


def test_e2_ledger_deduplication_by_finding_id(tmp_path: Path) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"

    def _fake_dual_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        smt_path = argv[-1]
        out = "sat\n" if smt_path.endswith("_candidate.smt2") else "unsat\n"
        return {"returncode": 0, "stdout": out, "stderr": "", "duration_ms": 1.0}

    first = pkg70.audit_eleven_frameworks_and_e2_corroboration(
        mt, mem, ipc, command_runner=_fake_dual_runner, solver_bins={"z3": "z3", "cvc5": "cvc5"}
    )
    second = pkg70.audit_eleven_frameworks_and_e2_corroboration(
        mt, mem, ipc, command_runner=_fake_dual_runner, solver_bins={"z3": "z3", "cvc5": "cvc5"}
    )
    assert first["e2_ledger_appended"] >= 2
    assert second["e2_ledger_appended"] == 0


def test_advantage_benchmark_metrics_and_smw_speedup(tmp_path: Path) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"

    def _fake_dual_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        smt_path = argv[-1]
        out = "sat\n" if smt_path.endswith("_candidate.smt2") else "unsat\n"
        return {"returncode": 0, "stdout": out, "stderr": "", "duration_ms": 1.0}

    sec2 = pkg70.audit_eleven_frameworks_and_e2_corroboration(
        mt, mem, ipc, command_runner=_fake_dual_runner, solver_bins={"z3": "z3", "cvc5": "cvc5"}
    )
    bench = pkg70.compute_advantage_benchmark(sec2["scanned_functions"], sec2["findings"])
    assert bench["prioritization_advantage"]["shadow"]["mrr"] >= bench["prioritization_advantage"]["uniform_alphabetical"]["mrr"]
    assert bench["red_herring_efficiency"]["damped_percent"] > 0.0
    assert bench["solver_speedup"]["smw_ms"] >= 0.0
    assert bench["false_positive_reduction"]["e2_verified_proofs"] >= 2


def test_full_system_audit_writes_atomic_output_json(tmp_path: Path) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"
    out_json = tmp_path / "out" / "pkg70_report.json"

    report = pkg70.run_full_system_audit(
        move_targets_dir=mt,
        memory_dir=mem,
        ipc_dir=ipc,
        output_json=out_json,
        enable_live_probes=False,
        solver_bins={"z3": None, "cvc5": None},
    )
    assert report["schema_version"] == pkg70.SCHEMA_VERSION
    assert out_json.is_file()
    parsed = json.loads(out_json.read_text(encoding="utf-8"))
    assert "six_graph_audit" in parsed
    assert "eleven_frameworks_and_e2" in parsed
    assert "advantage_benchmark" in parsed


def test_cli_main_executes_and_writes_output_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mt = _seed_move_targets(tmp_path)
    mem = _seed_memory_dir(tmp_path)
    ipc = tmp_path / "ipc"
    out_json = tmp_path / "cli_report.json"
    monkeypatch.setattr(pkg70.shutil, "which", lambda _name: None)

    rc = pkg70.main([
        "--move-targets-dir", str(mt),
        "--memory-dir", str(mem),
        "--ipc-dir", str(ipc),
        "--output-json", str(out_json),
        "--max-packages", "2",
    ])
    assert rc == 0
    assert out_json.is_file()


def test_sonarqube_compliance_and_path_traversal_guard(tmp_path: Path) -> None:
    forbidden_prefixes = ("/" + "tmp", "/" + "dev/shm")
    for fn in (
        pkg70.audit_six_graph_engines,
        pkg70.audit_eleven_frameworks_and_e2_corroboration,
        pkg70.run_full_system_audit,
    ):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            if isinstance(param.default, str):
                assert not param.default.startswith(forbidden_prefixes)

    src_text = Path(pkg70.__file__).read_text(encoding="utf-8")
    assert "192.168." not in src_text

    with pytest.raises(ValueError, match="Path traversal"):
        pkg70.audit_six_graph_engines("../escape", tmp_path / "ipc", enable_live_probes=False)
