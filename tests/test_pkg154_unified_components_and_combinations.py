"""PKG-154 isolated component and combination contracts.

All tests use synthetic fixtures, temporary directories, or mocked process and
socket boundaries.  No production database, graph store, network endpoint, or
mainnet transaction is touched.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory import sync_unified_multi_graph as sync_graph  # noqa: E402
from scripts import movy_dual_solver_sync_orchestrator as orchestrator  # noqa: E402
from scripts import real_dual_solver_smt_racer as racer  # noqa: E402
from scripts.monitoring import shadow_otlp_acceptance_exporter as otlp  # noqa: E402
from scripts.monitoring import shadow_prometheus_exporter as prometheus  # noqa: E402
from scripts.ops import generate_rich_kuzu_l2_arrow_and_index as generator  # noqa: E402
from scripts.ops import seed_local_parallax_fork_and_master_env as seeder  # noqa: E402
from scripts.ops import shadow_multi_graph_feedback_daemon as daemon  # noqa: E402
from scripts.ops import vm2_static_decompile_loop as decompile_loop  # noqa: E402
from src.sui_audit_workflow.nonlinear_graph_engine import (  # noqa: E402
    SparseCsrMatrix,
    solve_sparse_leontief_and_adjoint,
)
from src.sui_audit_workflow.unified_math_prob_core import (  # noqa: E402
    defect_cluster_flag_profile,
)


def _parse_movy_long_flags(
    filenames: tuple[str, ...] = ("env.rs", "fuzz.rs", "test.rs"),
) -> set[str]:
    """Parse long flags from the selected Rust arg fields, including multiline attrs."""
    flags: set[str] = set()
    attribute = re.compile(
        r"#\[arg\((?P<body>.*?)\)\]\s*"
        r"(?:#\[[^\]]*\]\s*)*"
        r"pub\s+(?P<field>[A-Za-z_]\w*)\s*:",
        re.DOTALL,
    )
    for name in filenames:
        source = (
            REPO_ROOT
            / "external_frameworks"
            / "movy"
            / "crates"
            / "movy"
            / "src"
            / "sui"
            / name
        ).read_text(encoding="utf-8")
        for match in attribute.finditer(source):
            body = match.group("body")
            explicit = re.search(r'\blong\s*=\s*"([^"]+)"', body)
            if explicit:
                long_name = explicit.group(1)
            elif re.search(r"\blong\b", body):
                long_name = match.group("field").replace("_", "-")
            else:
                continue
            flags.add("--" + long_name.removeprefix("--"))
    return flags


def test_rust_arg_parser_is_non_vacuous_and_covers_specialized_flags() -> None:
    flags = _parse_movy_long_flags()
    assert {
        "--include-functions",
        "--privilege-functions",
        "--typed-bug-abort",
        "--onchains",
        "--objects",
        "--histories",
        "--only-init",
        "--object-mapping",
        "--machine-output",
    } <= flags
    assert "--flash-wrapper" in flags
    assert "--pyth-vaa-prefix" in flags


@pytest.mark.parametrize("cluster", list("ABCDEF"))
def test_defect_cluster_profiles_have_zero_invalid_movy_flags(cluster: str) -> None:
    profile = defect_cluster_flag_profile(cluster)
    valid_flags = _parse_movy_long_flags()
    valid_fuzz_flags = _parse_movy_long_flags(("env.rs", "fuzz.rs"))
    valid_test_flags = _parse_movy_long_flags(("env.rs", "test.rs"))
    invalid_fuzz = set(profile["movy_flags"]) - valid_fuzz_flags
    invalid_test = set(profile["movy_test_flags"]) - valid_test_flags
    assert invalid_fuzz == set()
    assert invalid_test == set()
    assert len(profile["movy_flags"]) == len(set(profile["movy_flags"]))
    assert len(profile["movy_test_flags"]) == len(set(profile["movy_test_flags"]))
    assert profile["flag_matrix"]["movy"] == profile["movy_flags"]
    assert profile["flag_matrix"]["movy_test"] == profile["movy_test_flags"]
    # Test-only object mapping and PTB synthesizer tokens must not leak into fuzz.
    assert "--object-mapping" not in profile["movy_flags"]
    assert not set(profile["parallax_ptb_synthesizer_flags"]) & valid_flags


@pytest.mark.parametrize(
    "function",
    (
        racer._race_smt2_with_optional,
        racer.race_smt2,
        racer.run_grounded_race_cycle,
    ),
    ids=("optional-race", "legacy-race", "grounded-cycle"),
)
def test_include_bitwuzla_defaults_to_true(function) -> None:
    assert inspect.signature(function).parameters["include_bitwuzla"].default is True


def test_default_triple_race_keeps_bitwuzla_only_sat_out_of_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queue = tmp_path / "grounded"
    shm = tmp_path / "shm"
    legacy = tmp_path / "legacy"
    runs = tmp_path / "runs"
    for directory in (queue, shm, legacy, runs):
        directory.mkdir()
    smt = queue / "grounded.smt2"
    smt.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=math function=checked\n"
        "(set-logic QF_BV)\n(check-sat)\n",
        encoding="utf-8",
    )
    bitwuzla = tmp_path / "bitwuzla"
    bitwuzla.write_text("offline fixture", encoding="utf-8")
    monkeypatch.setattr(racer, "BITWUZLA_BIN", str(bitwuzla))
    monkeypatch.setattr(racer, "LOG_PATH", str(tmp_path / "racer.log"))
    monkeypatch.setattr(racer, "_probe_solver_version", lambda _path: "bitwuzla-test")
    calls: list[bool] = []

    def solver_result(
        name: str,
        status: str,
        witness: list[str] | None = None,
        elapsed_ms: float = 1.0,
    ) -> dict:
        return {
            "solver": name,
            "status": status,
            "elapsed_ms": elapsed_ms,
            "returncode": 0,
            "witness_hex": list(witness or []),
            "witness_int": [],
            "raw_output": status.lower(),
        }

    def fake_optional(_path: str, include_bitwuzla: bool = False):
        calls.append(include_bitwuzla)
        return (
            solver_result("cvc5-test", "UNSAT"),
            solver_result("z3-test", "UNSAT"),
            solver_result("bitwuzla", "SAT", ["#x" + "01" * 32], elapsed_ms=0.5),
        )

    monkeypatch.setattr(racer, "_race_smt2_with_optional", fake_optional)
    monkeypatch.setattr(
        racer,
        "race_smt2",
        lambda _path: pytest.fail("default grounded cycle bypassed the optional triple race"),
    )
    metrics = racer._empty_grounded_metrics("cvc5-test", "z3-test")
    result = racer.run_grounded_race_cycle(
        metrics,
        {},
        grounded_queue_dir=str(queue),
        shm_dir=str(shm),
        smt_dir=str(legacy),
        metrics_path=str(tmp_path / "metrics.json"),
        shm_witness_path=str(shm / "witnesses.json"),
        movy_runs_dir=str(runs),
        workers=1,
    )
    assert calls == [True]
    assert result["raced"] == 1
    assert result["sat_added"] == 0
    assert result["triple_smt_enabled"] is True
    assert metrics["solver_mode"] == "triple"
    assert metrics["bitwuzla_races"] == 1
    assert metrics["avg_bitwuzla_ms"] == 0.5
    row = metrics["recent_races"][0]
    assert row["telemetry_winner"] == "bitwuzla"
    assert row["winner"] in {"cvc5-1.4.2", "z3-4.11.2"}
    assert row["bitwuzla"]["witness_hex"] == ["#x" + "01" * 32]
    assert row["witness_hex"] == []
    assert row["evidence_solver_families"] == []
    assert metrics["recent_witness_races"] == []


def test_ladybug_lock_retries_fail_closed_without_raw_db_snapshot(tmp_path, monkeypatch):
    delays = []

    class LockedDatabase:
        def __init__(self, _path, read_only=False):
            raise RuntimeError("Could not set lock on file")

    class FakeModule:
        Database = LockedDatabase

        @staticmethod
        def Connection(_db):
            raise AssertionError("no connection may be opened")

    monkeypatch.setattr(generator.importlib, "import_module", lambda _name: FakeModule)
    monkeypatch.setattr(generator.time, "sleep", lambda seconds: delays.append(seconds))
    db_path = tmp_path / "ladybug_cpg_v27.lbug"
    db_path.write_bytes(b"locked")
    opened = generator._open_ladybug_first_readonly(db_path)
    assert opened["conn"] is None
    assert opened["read_fallback"] == "failed_closed_concurrent_writer"
    assert opened["lock_retry_count"] == 3
    assert delays == [0.4, 0.8, 1.5]
    assert any("snapshot_unavailable_concurrent_writer" in error for error in opened["errors"])
    assert not list(tmp_path.glob("shadow-l2-ro-*"))


def test_generator_conn_none_returns_honest_errors_without_key_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "fixture.lbug"
    db_path.write_bytes(b"not-a-real-store")
    monkeypatch.setattr(
        generator,
        "_open_ladybug_first_readonly",
        lambda _path: {
            "backend": "missing",
            "backend_module": "",
            "db": None,
            "conn": None,
            "errors": ["ladybug:ImportError:offline-fixture"],
        },
    )
    result = generator._extract_graph_grounded_l2(db_path)
    assert result["backend"] == "missing"
    assert result["triples"] == []
    assert result["facts"] == []
    assert result["query_errors"] == ["ladybug:ImportError:offline-fixture"]
    assert result["read_fallback"] == "not_opened"
    assert "Failed to open CPG graph read-only" in capsys.readouterr().err


def test_generator_lock_failure_status_reaches_graph_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "locked.lbug"
    db_path.write_bytes(b"locked")
    monkeypatch.setattr(
        generator,
        "_open_ladybug_first_readonly",
        lambda _path: {
            "backend": "ladybug",
            "backend_module": "ladybug",
            "db": None,
            "conn": None,
            "errors": ["ladybug:RuntimeError:writer-lock"],
            "lock_retry_count": 3,
            "read_fallback": "failed_closed_concurrent_writer",
        },
    )
    result = generator._extract_graph_grounded_l2(db_path)
    assert result["lock_retry_count"] == 3
    assert result["read_fallback"] == "failed_closed_concurrent_writer"
    assert result["query_errors"] == ["ladybug:RuntimeError:writer-lock"]
    monkeypatch.setattr(generator, "_extract_auxiliary_l2_triples", lambda extra_roots=None: [])
    _rows, _index, summary = generator.build_rich_l2_dataset(db_path, extra_roots=[])
    assert summary["graph_lock_retry_count"] == 3
    assert summary["graph_read_fallback"] == "failed_closed_concurrent_writer"


def test_atlas_publish_uses_real_projection_with_ok_status_and_no_fallback(
    tmp_path: Path,
) -> None:
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    memory.mkdir()
    (memory / "move_rules.metta").write_text(
        "(rule W1_UNCHECKED_SHARED_OBJECT)\n",
        encoding="utf-8",
    )
    (memory / "graphnosis.gai").write_text(
        json.dumps({"schema_version": 1, "nodes": [], "edges": []}),
        encoding="utf-8",
    )
    outcome = {
        "finding_id": "PKG154-OFFLINE-1",
        "target_module": "pool",
        "protocol": "cetus",
        "defect_class": "A1",
        "release": "v29.1",
        "evidence_tier": "E2_TECHNICAL",
    }
    (memory / "verified_findings_ledger.jsonl").write_text(
        json.dumps(outcome) + "\n",
        encoding="utf-8",
    )
    published = sync_graph.publish_ipc_cognitive_and_atlas_artifacts(memory, ipc)
    atlas = json.loads((ipc / "quality_atlas_4maps.json").read_text(encoding="utf-8"))
    cube = json.loads((ipc / "evidence_cube.json").read_text(encoding="utf-8"))
    assert atlas["status"] == "ok"
    assert cube["status"] == "ok"
    assert atlas["status"] != "fallback"
    assert cube["status"] != "fallback"
    assert atlas["outcome_count"] == 1
    assert atlas["atlas_nodes_count"] >= 3
    assert atlas["atlas_edges_count"] >= 2
    assert cube["changes_count"] == 1
    assert cube["problem_count"] == 1
    assert published["published_bytes"]["quality_atlas_4maps.json"] > 0
    assert published["published_bytes"]["evidence_cube.json"] > 0


def test_atlas_filters_unverified_and_calibration_outcomes(tmp_path: Path) -> None:
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    memory.mkdir()
    (memory / "move_rules.metta").write_text("(rule W1)\n", encoding="utf-8")
    (memory / "graphnosis.gai").write_text(
        json.dumps({"schema_version": 1, "nodes": [], "edges": []}), encoding="utf-8"
    )
    rows = [
        {"finding_id": "NO-WITNESS-CAMEL", "verdict": "NoWitness", "evidence_tier": "E2_TECHNICAL", "overall_verified": True, "target_module": "pool"},
        {"finding_id": "NO-WITNESS-DASH", "status": "NO-WITNESS", "evidence_tier": "E2_TECHNICAL", "overall_verified": True, "target_module": "pool"},
        {"finding_id": "CAL", "status": "CalibrationOnly", "evidence_tier": "E2_TECHNICAL", "overall_verified": True, "target_module": "pool"},
        {"finding_id": "STATIC", "status": "E1_STATIC", "overall_verified": True, "target_module": "pool"},
        {
            "finding_id": "E2-OK",
            "evidence_tier": "E2_TECHNICAL",
            "target_module": "pool",
            "protocol": "cetus",
            "defect_class": "A1",
            "release": "v29.1",
        },
    ]
    (memory / "verified_findings_ledger.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
    )
    sync_graph.publish_ipc_cognitive_and_atlas_artifacts(memory, ipc)
    atlas = json.loads((ipc / "quality_atlas_4maps.json").read_text(encoding="utf-8"))
    cube = json.loads((ipc / "evidence_cube.json").read_text(encoding="utf-8"))
    assert atlas["status"] == "ok"
    assert atlas["outcome_count"] == 1
    assert atlas["filtered_outcome_count"] == 4
    assert atlas["atlas_nodes_count"] >= 3
    assert cube["changes_count"] == 1


def _leontief_p0_case():
    dense = np.array(
        [[0.0, 0.20, 0.10], [0.10, 0.0, 0.15], [0.05, 0.10, 0.0]],
        dtype=np.float64,
    )
    rows, cols = np.nonzero(dense)
    csr = SparseCsrMatrix.from_coo(
        dense.shape,
        rows.tolist(),
        cols.tolist(),
        dense[rows, cols].tolist(),
    )
    direct = np.array([2.0, 1.0, 0.5], dtype=np.float64)
    costs = np.array([1.0, 1.2, 0.8], dtype=np.float64)
    alpha = 0.5
    solved = solve_sparse_leontief_and_adjoint(
        csr,
        direct,
        costs,
        alpha=alpha,
        max_iters=400,
        tol=1e-12,
    )
    return dense, direct, costs, alpha, solved


def test_leontief_p0_primal_residual_orientation_and_non_negativity() -> None:
    dense, direct, _costs, alpha, solved = _leontief_p0_case()
    primal = np.asarray(solved["total_effort"], dtype=np.float64)
    residual = (np.eye(len(direct)) - alpha * dense) @ primal - direct
    assert solved["orientation"] == "A[target, source]"
    assert np.all(np.isfinite(primal))
    assert np.all(primal >= 0.0)
    np.testing.assert_allclose(residual, np.zeros_like(direct), rtol=0.0, atol=2e-9)


def test_leontief_p0_adjoint_residual_and_non_negativity() -> None:
    dense, _direct, costs, alpha, solved = _leontief_p0_case()
    adjoint = np.asarray(solved["adjoint_sensitivity"], dtype=np.float64)
    residual = (np.eye(len(costs)) - alpha * dense).T @ adjoint - costs
    assert np.all(np.isfinite(adjoint))
    assert np.all(adjoint >= 0.0)
    np.testing.assert_allclose(residual, np.zeros_like(costs), rtol=0.0, atol=2e-9)


def test_leontief_p0_primal_adjoint_duality_identity() -> None:
    _dense, direct, costs, _alpha, solved = _leontief_p0_case()
    primal = np.asarray(solved["total_effort"], dtype=np.float64)
    adjoint = np.asarray(solved["adjoint_sensitivity"], dtype=np.float64)
    assert float(costs @ primal) == pytest.approx(float(adjoint @ direct), abs=2e-9)


def test_daemon_leontief_feedback_preserves_vectors_ranks_and_deterministic_id() -> None:
    signals = {
        "solver_witnesses_count": 2,
        "movy_static_findings": 3,
        "movy_control_files": 4,
    }
    first = daemon._run_nonlinear_and_4maps(signals)
    second = daemon._run_nonlinear_and_4maps(signals)
    assert first == second
    assert first["orientation"] == "A[target, source]"
    assert first["primal_effort_sum"] > 0.0
    assert first["adjoint_leverage_sum"] > 0.0
    labels = first["labels"]
    sensitivities = first["sparse_adjoint_sensitivities"]
    assert [row["protocol"] for row in sensitivities] == labels
    assert [row["index"] for row in sensitivities] == list(range(len(labels)))
    assert sum(row["adjoint_sensitivity"] for row in sensitivities) == pytest.approx(
        first["adjoint_leverage_sum"],
        abs=1e-6,
    )
    paths = first["spa_top_path_ranks"]
    assert paths
    assert [row["rank"] for row in paths] == list(range(1, len(paths) + 1))
    for row in paths:
        assert row["path"] == [labels[index] for index in row["path_indices"]]
        assert row["source"] == row["path"][0]
        assert row["target"] == row["path"][-1]
        assert row["hops"] == len(row["path"]) - 1
    identity = {
        "orientation": first["orientation"],
        "spa_top_path_ranks": paths,
        "sparse_adjoint_sensitivities": sensitivities,
        "spa_truncated": first["spa_truncated"],
    }
    expected = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert first["math_feedback_id"] == expected


def test_revela_receives_absolute_existing_bytecode_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    target = Path("relative_target")
    bytecode = target / "bytecode_modules"
    bytecode.mkdir(parents=True)
    mv = bytecode / "pool.mv"
    mv.write_bytes(decompile_loop.MOVE_MAGIC_BYTES + b"\x06\x00\x00\x00" + b"\x00" * 16)
    calls: list[list[str]] = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        calls.append(cmd)
        stdout = "module 0x1::pool { public fun swap(): u64 { 1 } }\n"
        return {
            "rc": 0,
            "stdout": stdout,
            "stderr": "",
            "out_len": len(stdout),
            "err_tail": "",
        }

    monkeypatch.setattr(decompile_loop, "run_safe", fake_run_safe)
    monkeypatch.setattr(
        decompile_loop,
        "disassemble_standalone_mv",
        lambda *_args, **_kwargs: pytest.fail("valid Revela output must not enter disassembly fallback"),
    )
    result = decompile_loop.decompile_target_mvs(
        target,
        ipc_revela_root=tmp_path / "ipc_revela",
        ipc_disasm_root=tmp_path / "ipc_disasm",
    )
    assert result["revela_ok"] == 1
    assert len(calls) == 1
    command = calls[0]
    supplied = Path(command[command.index("--bytecode-file") + 1])
    assert supplied.is_absolute()
    assert supplied.resolve() == mv.resolve()
    assert supplied.is_file()


def test_knowdit_missing_deployed_script_uses_in_tree_fallback_without_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing = tmp_path / "missing" / "import_to_neo4j.py"
    monkeypatch.setattr(decompile_loop, "KNOWDIT_SCRIPT", missing)
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_PASSWORD", "offline-secret-that-must-be-removed")
    monkeypatch.setattr(
        decompile_loop.socket,
        "create_connection",
        lambda _address, timeout: nullcontext(),
    )
    calls = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        calls.append((cmd, env, cwd))
        return {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""}

    monkeypatch.setattr(decompile_loop, "run_safe", fake_run_safe)
    assert decompile_loop.maybe_run_knowdit_neo4j(tmp_path) == "OK"
    assert len(calls) == 1
    command, env, cwd = calls[0]
    fallback = Path(command[1])
    assert fallback != missing
    assert fallback.name == "import_to_neo4j.py"
    assert fallback.parent.name == "knowdit"
    assert fallback.is_file()
    assert cwd == str(fallback.parent)
    assert "--neo4j-pass" not in command
    assert "NEO4J_PASSWORD" not in env


def test_otlp_git_commit_uses_explicit_repo_and_never_unknown_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        repo_dir = Path(command[2])
        if repo_dir == Path("/opt/shadow/current"):
            return SimpleNamespace(returncode=128, stdout="", stderr="offline")
        return SimpleNamespace(returncode=0, stdout="0123456789abcdef\n", stderr="")

    monkeypatch.setattr(otlp.subprocess, "run", fake_run)
    assert otlp._read_git_head() == "0123456789abcdef"
    record = otlp.build_shadow_acceptance_record(
        {"ts_utc": "2026-12-26T00:00:00Z"},
        node_name="offline-test",
        node_role="test",
        run_id="pkg154-offline",
        failed_units=0,
    )
    assert record["GitCommit"] == "0123456789abcdef"
    assert record["GitCommit"] != "unknown"
    assert calls
    for command, _kwargs in calls:
        assert command[:2] == ["git", "-C"]
    assert Path(calls[-1][0][2]) == otlp.REPO_ROOT


def test_grounded_seed_filter_rejects_untagged_templates_and_keeps_real_files(
    tmp_path: Path,
) -> None:
    queue = tmp_path / "queue"
    shm = tmp_path / "shm"
    legacy = tmp_path / "legacy"
    for directory in (queue, shm, legacy):
        directory.mkdir()
    grounded = queue / "grounded.smt2"
    grounded.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=math function=checked\n"
        "(set-logic QF_BV)\n(check-sat)\n",
        encoding="utf-8",
    )
    (queue / "template.smt2").write_text(
        "(set-logic QF_BV)\n(check-sat)\n",
        encoding="utf-8",
    )
    second = legacy / "second.smt2"
    second.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=deepbook module=pool function=swap\n"
        "(set-logic QF_BV)\n(check-sat)\n",
        encoding="utf-8",
    )
    (shm / "notes.txt").write_text("not an SMT candidate", encoding="utf-8")
    selected, rejected = racer.discover_grounded_smt_files(
        grounded_queue_dir=str(queue),
        shm_dir=str(shm),
        smt_dir=str(legacy),
    )
    assert rejected == 1
    assert {Path(path).resolve() for path in selected} == {grounded.resolve(), second.resolve()}
    assert all(racer.is_grounded_smt2_file(path)[0] for path in selected)


def test_legacy_bitwuzla_only_race_is_excluded_from_shm_witnesses(tmp_path: Path) -> None:
    legacy_bitwuzla = {
        "grounded": True,
        "target": "cetus",
        "smt2_file": "legacy_bitwuzla.smt2",
        "witness_hex": ["#x" + "01" * 32],
        "winner": "bitwuzla",
        "bitwuzla": {"status": "SAT"},
        "cvc5": {"status": "UNSAT"},
        "z3": {"status": "UNSAT"},
    }
    legacy_z3 = {
        "grounded": True,
        "target": "cetus",
        "smt2_file": "legacy_z3.smt2",
        "witness_hex": ["#x" + "02" * 32],
        "winner": "z3-4.11.2",
        "cvc5": {"status": "UNSAT"},
        "z3": {"status": "SAT"},
    }
    metrics = {
        "grounded_only": True,
        "ungrounded_rejected_count": 0,
        "recent_races": [legacy_bitwuzla, legacy_z3],
        "recent_witness_races": [legacy_bitwuzla, legacy_z3],
    }
    witness_path = tmp_path / "solver_witnesses.json"
    racer.run_grounded_race_cycle(
        metrics,
        {},
        grounded_queue_dir=str(tmp_path / "empty"),
        shm_dir=str(tmp_path / "shm"),
        smt_dir=str(tmp_path / "legacy"),
        metrics_path=str(tmp_path / "metrics.json"),
        shm_witness_path=str(witness_path),
        movy_runs_dir=str(tmp_path / "runs"),
        include_bitwuzla=True,
        workers=1,
    )
    payload = json.loads(witness_path.read_text(encoding="utf-8"))
    assert len(payload["witnesses"]) == 1
    assert payload["witnesses"][0]["smt2_file"] == "legacy_z3.smt2"
    assert payload["grounded_sat_count"] == 1


def test_seed_historical_filter_skips_only_catalog_absences_after_live_proof() -> None:
    registry = seeder.parallax.CANONICAL_17_PROTOCOL_REGISTRY["pyth"]
    raw_pyth = next(
        raw
        for key in ("packages", "shared_objects")
        for raw in registry.get(key, ())
    )
    pyth_id = seeder._normalize_object_id(raw_pyth)
    historical_id = "0x" + "a" * 64
    live_missing_id = "0x" + "b" * 64
    results = [
        {
            "object_id": seeder._normalize_object_id(raw),
            "status": "warmed",
            "kinds": ["canonical_package"],
            "protocols": [],
        }
        for metadata in seeder.parallax.CANONICAL_17_PROTOCOL_REGISTRY.values()
        for raw in metadata.get("packages", ())
    ]
    pyth_ids = {
        seeder._normalize_object_id(raw)
        for key in ("packages", "shared_objects")
        for raw in registry.get(key, ())
    }
    pyth_ids.update(
        seeder._normalize_object_id(raw)
        for name, raw in seeder.parallax.default_onchain_probe_ids().items()
        if name.startswith("pyth_")
    )
    results.extend(
        {
            "object_id": object_id,
            "status": "warmed",
            "kinds": ["pyth_shared_object"],
            "protocols": ["pyth"],
        }
        for object_id in sorted(pyth_ids)
    )
    results.extend([
        {
            "object_id": historical_id,
            "status": "missing",
            "kinds": ["hydration_catalog"],
            "protocols": [],
        },
        {
            "object_id": live_missing_id,
            "status": "missing",
            "kinds": ["canonical_shared_object"],
            "protocols": ["cetus"],
        },
    ])
    warmup = {
        "status": "blocked",
        "missing_count": 2,
        "error_count": 0,
        "results": results,
    }
    master = {"status": "ok", "destinations": [{"verified": True}]}
    skips, blockers = seeder._reclassify_historical_not_at_checkpoint(warmup, master)
    assert skips == [f"warmup_object_not_at_checkpoint:{historical_id}"]
    assert blockers == ["warmup_objects_missing:1"]
    assert next(item for item in results if item["object_id"] == historical_id)["status"] == "skipped_not_at_checkpoint"
    assert next(item for item in results if item["object_id"] == live_missing_id)["status"] == "missing"
    assert warmup["skipped_not_at_checkpoint_count"] == 1
    assert warmup["missing_count"] == 1
    assert warmup["status"] == "blocked"


def test_non_fuzz_rotation_prioritizes_unattempted_and_yields_quarantined(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = {
        "sui_test": "movy sui test",
        "movy_static_analysis": "movy sui static-analysis",
        "analysis_call_graph": "movy analysis call-graph",
    }
    monkeypatch.setattr(
        orchestrator,
        "_load_oneshot_state",
        lambda: {"sui_test": {"last_success_ts": 900.0}},
    )
    monkeypatch.setattr(
        orchestrator,
        "_WORKER_LAST_EXIT",
        {"movy_static_analysis": {"exit_code": 0, "exited_at": 950.0}},
    )
    monkeypatch.setattr(orchestrator, "_WORKER_RESTART_BACKOFF_UNTIL", {})
    monkeypatch.setattr(orchestrator, "_WORKER_RESTART_FAILURES", {})
    monkeypatch.setattr(orchestrator, "_WORKER_CRASH_RESTARTS", {})
    assert orchestrator._rotate_non_fuzz_pool_items(pool, 1, now_ts=1000.0)[0][0] == (
        "analysis_call_graph"
    )
    monkeypatch.setattr(
        orchestrator,
        "_WORKER_RESTART_FAILURES",
        {"analysis_call_graph": orchestrator.WORKER_MAX_CONSECUTIVE_RESTART_FAILURES},
    )
    assert orchestrator._rotate_non_fuzz_pool_items(pool, 1, now_ts=1000.0)[0][0] == (
        "movy_static_analysis"
    )


def test_execution_telemetry_deduplicates_and_separates_timeout_error_and_witness(
    tmp_path: Path,
) -> None:
    common = {
        "arm": "Movy_Fuzzer",
        "job_id": "job-success",
        "timestamp": "2026-12-26T00:00:00Z",
        "execution_status": "success",
        "exit_code": 0,
    }
    timeout = {
        "arm": "Movy_Fuzzer",
        "job_id": "job-timeout",
        "timestamp": "2026-12-26T00:00:01Z",
        "execution_status": "timeout",
        "exit_code": 124,
    }
    counterexample = {
        "arm": "Movy_Fuzzer",
        "job_id": "job-counterexample",
        "timestamp": "2026-12-26T00:00:02Z",
        "execution_status": "completed",
        "formal_verdict": "CounterexampleFound",
        "exit_code": 1,
    }
    failed = {
        "arm": "sui-prover",
        "job_id": "job-failed",
        "timestamp": "2026-12-26T00:00:03Z",
        "execution_status": "failed",
        "exit_code": 2,
    }
    first = tmp_path / "events-a.jsonl"
    second = tmp_path / "events-b.jsonl"
    first.write_text(
        "\n".join(json.dumps(event) for event in (common, timeout, counterexample, failed)) + "\n",
        encoding="utf-8",
    )
    second.write_text(json.dumps(common) + "\nnot-json\n", encoding="utf-8")
    metrics = prometheus.get_arm_execution_metrics([first, second])
    assert metrics["Movy_Fuzzer"] == {"runs": 3, "errors": 0, "timeouts": 1}
    assert metrics["sui-prover"] == {"runs": 1, "errors": 1, "timeouts": 0}


def test_readme_documents_v29_1_topology_and_super_arm_combinations() -> None:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for required in (
        "SHADOW v29.1",
        "172.191.172.47",
        "20.121.136.17",
        "192.168.178.36",
        "LadybugDB v0.24",
        "Super-Arm",
        "Bitwuzla",
        "PARALLAX",
    ):
        assert required in text
