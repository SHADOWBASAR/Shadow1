"""Regression contracts from GCP readbacks on 2026-12-17.

These tests only build argv. They do not execute Movy, access VMs, or establish
framework/graph/E2 acceptance. Graph flags match the checked-in Rust CLI and
installed `movy analysis call-graph --help`: --modules/-m and --output/-o.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import shlex
from urllib.parse import urlsplit

import pytest


@pytest.fixture(scope="module")
def orchestrator():
    path = Path(__file__).resolve().parents[1] / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy_live_cli_contract_orchestrator", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("role", ["analysis_call_graph", "analysis_type_graph"])
def test_analysis_graph_uses_modules_not_sui_locals(orchestrator, role):
    commands = orchestrator.build_extended_movy_role_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/contract-runs",
        move_targets_dir="/tmp/contract-targets",
        ipc_dir="/tmp/contract-ipc",
    )
    argv = shlex.split(commands[role])
    assert not ({"-l", "--locals"} & set(argv)), (
        f"{role}: analysis CLI does not accept Sui --locals/-l: {argv}"
    )
    assert {"-m", "--modules"} & set(argv), f"{role}: missing required modules input"
    assert {"-o", "--output"} & set(argv), f"{role}: missing required output"
    assert argv[:3] == ["/usr/local/bin/movy", "analysis", role.removeprefix("analysis_").replace("_", "-")]
    modules_flag = next(flag for flag in ("-m", "--modules") if flag in argv)
    assert argv[argv.index(modules_flag) + 1] == "/tmp/contract-targets/suilend/build/*/bytecode_modules/*.mv"
    output_flag = next(flag for flag in ("-o", "--output") if flag in argv)
    assert argv[argv.index(output_flag) + 1] == (
        f"/tmp/contract-runs/movy_analysis/{role.removeprefix('analysis_')}.dot"
    )


def test_export_repo_info_has_safe_cli_and_isolated_database(orchestrator):
    """The Rust exporter removes an existing target DB and its WAL/SHM before write.

    This checks argv only: never execute it against a production SQLite store.
    """
    commands = orchestrator.build_extended_movy_role_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/contract-runs",
        move_targets_dir="/tmp/contract-targets",
        ipc_dir="/tmp/contract-ipc",
    )
    argv = shlex.split(commands["analysis_export_repo_info"])
    assert not ({"-l", "--locals", "--db"} & set(argv))
    package_index = argv.index("--package")
    assert argv[package_index + 1] == "/tmp/contract-targets/suilend"
    db_index = argv.index("--database-url")
    url = argv[db_index + 1]
    assert url.startswith("sqlite://")
    assert url.split("?", 1)[0].endswith("/tmp/contract-runs/movy_analysis/repo_info.sqlite3")
    assert "shadow_unified_graph.sqlite3" not in url
    assert "movy_analysis.sqlite3" not in url


@pytest.mark.parametrize("role", [
    "analysis_call_graph", "analysis_type_graph", "analysis_export_repo_info",
])
def test_analysis_argv_quotes_paths_with_spaces(orchestrator, role):
    argv = shlex.split(orchestrator.build_extended_movy_role_commands(
        movy_runs_dir="/tmp/isolated run", move_targets_dir="/tmp/move targets",
    )[role])
    assert argv[:2] == ["/usr/local/bin/movy", "analysis"]
    if role == "analysis_export_repo_info":
        assert argv[argv.index("--package") + 1] == "/tmp/move targets/suilend"
        assert argv[argv.index("--database-url") + 1] == (
            "sqlite:///tmp/isolated run/movy_analysis/repo_info.sqlite3?mode=rwc"
        )
    else:
        modules_flag = next(flag for flag in ("-m", "--modules") if flag in argv)
        assert argv[argv.index(modules_flag) + 1] == (
            "/tmp/move targets/suilend/build/*/bytecode_modules/*.mv"
        )
        output_flag = next(flag for flag in ("-o", "--output") if flag in argv)
        assert argv[argv.index(output_flag) + 1] == (
            f"/tmp/isolated run/movy_analysis/{role.removeprefix('analysis_')}.dot"
        )


def test_export_argv_rejects_existing_or_canonical_database_targets(orchestrator, tmp_path):
    """Never execute exporter: Rust removes an existing DB and its WAL/SHM."""
    isolated_runs = tmp_path / "isolated-runs"
    argv = shlex.split(orchestrator.build_extended_movy_role_commands(
        movy_runs_dir=isolated_runs.as_posix(),
        move_targets_dir=(tmp_path / "move-targets").as_posix(),
    )["analysis_export_repo_info"])
    assert argv.count("--database-url") == 1
    assert not ({"--db", "-l", "--locals"} & set(argv))
    url = argv[argv.index("--database-url") + 1]
    parsed = urlsplit(url)
    assert parsed.scheme == "sqlite" and parsed.query == "mode=rwc"
    # On Windows an absolute C:/... path becomes sqlite://C:/... in this
    # POSIX-oriented CLI and urlsplit parses C: as netloc, not as a host.
    db_path = Path(url.removeprefix("sqlite://").split("?", 1)[0])
    assert db_path == isolated_runs / "movy_analysis" / "repo_info.sqlite3"
    assert db_path.name == "repo_info.sqlite3"
    assert not any(Path(f"{db_path}{suffix}").exists() for suffix in ("", "-wal", "-shm"))
    forbidden = (
        "shadow_unified_graph.sqlite3", "movy_analysis.sqlite3", "asi_arch_memory.db",
        "shadow_pgq.duckdb", "kuzu", "neo4j", "sophia", "cognee",
    )
    assert not any(fragment in str(db_path).lower() for fragment in forbidden)
    assert not any(fragment in argv[argv.index("--package") + 1].lower() for fragment in forbidden)


@pytest.mark.parametrize("target", [
    "cetus_clmm", "navi_prime", "deepbook", "scallop_protocol",
    "triplet1_cetus_navi_deepbook", "suilend",
])
def test_fuzz_lcov_never_enabled_without_local_package(orchestrator, monkeypatch, target):
    # Oracle discovery is irrelevant to this argv invariant; keep it local and deterministic.
    monkeypatch.setattr(orchestrator, "get_target_oracle_extra_sources_arg", lambda _target: "")
    commands = orchestrator.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/contract-runs",
        move_targets_dir="/tmp/contract-targets",
        ipc_dir="/tmp/contract-ipc",
        lcov_dir="/tmp/contract-lcov",
    )
    argv = shlex.split(commands[target])
    if "--lcov" in argv:
        local_flag = next((flag for flag in ("-l", "--locals") if flag in argv), None)
        assert local_flag is not None, f"{target}: --lcov without --locals causes worker panic"
        index = argv.index(local_flag)
        assert index + 1 < len(argv) and not argv[index + 1].startswith("-"), (
            f"{target}: missing local package argument"
        )
