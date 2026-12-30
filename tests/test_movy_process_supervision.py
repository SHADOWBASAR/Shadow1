"""Test-only ps snapshots; no Movy launch, production logs, or data writes."""

import glob
import importlib.util
import io
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def supervisor(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy_supervision_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "log", Mock())
    monkeypatch.setattr(module, "IS_VM", True)
    monkeypatch.setattr(module.os.path, "exists", lambda path: path == "/usr/local/bin/movy")
    monkeypatch.setattr(module.os, "makedirs", Mock())
    monkeypatch.setattr(module.os, "setpgrp", Mock(), raising=False)
    monkeypatch.setattr(module, "open", lambda *args, **kwargs: io.StringIO(), raising=False)
    monkeypatch.setattr(module, "check_system_resource_budget", Mock(return_value={
        "within_budget": True, "ram_used_pct": 20, "shm_used_pct": 7,
    }))
    monkeypatch.setattr(module.subprocess, "Popen", Mock(return_value=SimpleNamespace(pid=99001)))
    monkeypatch.setattr(module, "_STARTED_WORKER_CHILDREN", {})
    return module


@pytest.fixture
def real_supervisor():
    """Unpatched supervisor for real child-process exit and reap regressions."""
    path = Path(__file__).resolve().parents[1] / "scripts/movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy_supervision_real_process_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    for child in list(module._STARTED_WORKER_CHILDREN.values()):
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)


def command(target):
    return f"/usr/local/bin/movy sui fuzz -o /mnt/disks/shadow-data/movy_runs/{target}/output_latest --time-limit 86400"


def test_worker_rlimit_as_preserves_mmap_headroom(supervisor):
    assert supervisor._effective_worker_rlimit_as_gb(12.0, 10.0) == 20.0
    assert supervisor._effective_worker_rlimit_as_gb(24.0, 10.0) == 24.0
    assert supervisor._effective_worker_rlimit_as_gb(0.0, 10.0) == 0.0


def ps_row(pid, argv):
    return f"{pid:7d} root 97.2 0.7 02:14:03 {argv}"


def monitor(supervisor, monkeypatch, rows, targets):
    snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n" + "\n".join(rows)
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=snapshot))
    monkeypatch.setattr(supervisor, "TARGET_COMMANDS", targets)
    return supervisor.check_and_monitor_processes()


def test_shell_wrappers_and_duplicate_pids_count_native_worker_once(supervisor):
    cmd = command("test_worker")
    native = ps_row(2002, cmd)
    rows = [ps_row(2001, f"/bin/sh -c {cmd}"), native, native,
            ps_row(2003, f"bash -c '{cmd}'"), ps_row(2004, f"grep {cmd}"),
            ps_row(2005, f"python3 monitor.py {cmd}"),
            ps_row(2006, cmd.replace("/movy sui", "/not-movy sui")),
            ps_row(2007, cmd.replace("sui fuzz", "sui fuzz-one"))]
    processes = supervisor._native_movy_processes(rows)
    assert list(processes) == [2002, 2007]
    assert processes[2002]["output_dir"].endswith("/test_worker/output_latest")


def test_eight_native_workers_with_shells_allow_two_missing_restarts(supervisor, monkeypatch):
    targets = {f"test_worker_{i}": command(f"test_worker_{i}") for i in range(10)}
    rows = []
    for i, cmd in enumerate(list(targets.values())[:8]):
        rows.extend([ps_row(2100 + i * 2, f"/bin/sh -c {cmd}"), ps_row(2101 + i * 2, cmd)])
    # These shells survived, but their actual fuzz workers are gone.
    rows.extend(ps_row(2200 + i, f"/bin/sh -c {cmd}") for i, cmd in enumerate(list(targets.values())[8:]))
    result = monitor(supervisor, monkeypatch, rows, targets)
    # PKG-160-P0A cold-hydration stagger: at most SHADOW_MOVY_COLD_SPAWNS_PER_PASS
    # (default 1) cold spawns per monitor pass, so the graphql.mainnet.sui.io 429
    # thundering herd can never repeat. The first missing worker restarts
    # immediately; the second is honestly deferred as STAGGERED_COLD_START (with
    # the pkg160 reason) and restarts on the NEXT pass when the budget resets.
    statuses = {target: result[target]["status"] for target in targets}
    assert [statuses[f"test_worker_{i}"] for i in range(8)] == ["RUNNING"] * 8
    deferred = [t for t in targets if statuses[t] == "STAGGERED_COLD_START"]
    restarted = [t for t in targets if statuses[t] == "RESTARTED"]
    assert len(restarted) == 1 and len(deferred) == 1
    assert result[deferred[0]]["reason"] == "pkg160_cold_hydration_stagger"
    assert supervisor.subprocess.Popen.call_count == 1
    # Counter-case (operator knob): raising the documented per-pass budget via
    # SHADOW_MOVY_COLD_SPAWNS_PER_PASS lets both missing workers start in one
    # pass; the eight warm workers stay untouched and are never killed.
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "2")
    result2 = monitor(supervisor, monkeypatch, rows, targets)
    assert result2[deferred[0]]["status"] == "RESTARTED"


def test_ten_actual_workers_block_restart(supervisor, monkeypatch):
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 10)
    rows = [ps_row(3000 + i, command(f"test_other_{i}")) for i in range(10)]
    result = monitor(supervisor, monkeypatch, rows, {"test_dead": command("test_dead")})
    assert result["test_dead"]["status"] == "THROTTLED_RESOURCE_BUDGET"
    assert result["test_dead"]["active_movy_workers"] == 10
    supervisor.subprocess.Popen.assert_not_called()


def test_restarts_increment_count_and_honor_cap(supervisor, monkeypatch):
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 10)
    rows = [ps_row(4000 + i, command(f"test_other_{i}")) for i in range(9)]
    targets = {name: command(name) for name in ("test_dead_a", "test_dead_b")}
    result = monitor(supervisor, monkeypatch, rows, targets)
    assert result["test_dead_a"]["status"] == "RESTARTED"
    assert result["test_dead_b"]["active_movy_workers"] == 10
    supervisor.subprocess.Popen.assert_called_once()


def test_twelve_default_workers_cap_matches_configured_targets(supervisor, monkeypatch):
    assert supervisor.MAX_ACTIVE_MOVY_WORKERS == 12
    assert len(supervisor.TARGET_COMMANDS) == 12
    assert "w9_clmm_hydrated" in supervisor.TARGET_COMMANDS
    assert "w10_orderbook_hydrated" in supervisor.TARGET_COMMANDS
    rows = [ps_row(4500 + i, command(f"test_other_{i}")) for i in range(12)]
    result = monitor(supervisor, monkeypatch, rows, {"test_dead_13": command("test_dead_13")})
    assert result["test_dead_13"]["status"] == "THROTTLED_RESOURCE_BUDGET"
    assert result["test_dead_13"]["active_movy_workers"] == 12
    supervisor.subprocess.Popen.assert_not_called()


def test_target_requires_exact_output_argument(supervisor, monkeypatch):
    rows = [ps_row(5001, command("test_dead_suffix")),
            ps_row(5002, command("test_other") + " --lcov /mnt/disks/shadow-data/movy_runs/test_dead/output_latest/coverage.lcov")]
    result = monitor(supervisor, monkeypatch, rows, {"test_dead": command("test_dead")})
    assert result["test_dead"]["status"] == "RESTARTED"


def test_quoted_launch_uses_argv_without_shell(supervisor, monkeypatch):
    cmd = command("test_dead") + " -l '/test fixtures/Move package' --install-dir '/test fixtures/builds;literal'"
    result = monitor(supervisor, monkeypatch, [], {"test_dead": cmd})
    args, kwargs = supervisor.subprocess.Popen.call_args
    launch_argv = args[0]
    base = shlex.split(cmd)
    # PKG-160-P0A idempotent --graphql-deployment injection: a COLD fuzz worker
    # without the flag crashes in movy-replay db.rs ("can not load 0x...") before
    # the first execution, so the monitor injects the REAL CLI flag exactly once,
    # directly after the subcommand, for every non-warm, non-fork-RPC fuzz spawn.
    assert launch_argv[:3] == base[:3]
    assert launch_argv[3] == "--graphql-deployment"
    assert launch_argv[4:] == base[3:]
    assert launch_argv.count("--graphql-deployment") == 1
    assert launch_argv[-3:] == ["/test fixtures/Move package", "--install-dir", "/test fixtures/builds;literal"]
    assert kwargs["shell"] is False
    assert kwargs["stderr"] == supervisor.subprocess.STDOUT
    assert callable(kwargs["preexec_fn"])
    kwargs["preexec_fn"]()
    supervisor.os.setpgrp.assert_called_once()
    assert result["test_dead"]["pid"] == 99001
    # Counter-case (idempotence/fork guard): a gRPC-only local fork RPC
    # (:9002/:9005/:9006) never gets the flag injected; the argv stays exactly
    # the operator-provided (quoted) command.
    fork_cmd = (
        command("test_dead_fork")
        + " -r http://127.0.0.1:9005 -l '/test fixtures/Move package'"
    )
    supervisor.subprocess.Popen.reset_mock()
    monitor(supervisor, monkeypatch, [], {"test_dead_fork": fork_cmd})
    fork_args, _ = supervisor.subprocess.Popen.call_args
    assert "--graphql-deployment" not in fork_args[0]
    assert fork_args[0] == shlex.split(fork_cmd)


def test_only_owned_finished_children_are_polled_and_reaped(supervisor):
    child = Mock()
    child.poll.side_effect = [None, 101]
    supervisor._STARTED_WORKER_CHILDREN[43210] = child
    assert supervisor._reap_started_worker_children() == {}
    assert 43210 in supervisor._STARTED_WORKER_CHILDREN
    assert supervisor._reap_started_worker_children() == {43210: 101}
    assert supervisor._STARTED_WORKER_CHILDREN == {}
    assert child.poll.call_count == 2
    child.wait.assert_not_called()


def test_multi_role_onchain_fuzz_never_requests_local_only_lcov(supervisor):
    cmds = supervisor.build_multi_role_movy_commands(lcov_dir="/tmp/lcov")
    for target in ("cetus_clmm", "navi_prime", "deepbook", "scallop_protocol",
                   "triplet1_cetus_navi_deepbook", "suilend"):
        argv = shlex.split(cmds[target])
        assert "-l" not in argv and "--locals" not in argv
        assert "--lcov" not in argv, target


def test_rotating_onchain_roles_omit_lcov_but_local_roles_keep_it(supervisor, tmp_path):
    targets_dir = tmp_path / "targets"
    runs_dir = tmp_path / "runs"
    kwargs = dict(move_targets_dir=str(targets_dir), movy_runs_dir=str(runs_dir),
                  lcov_dir="/tmp/lcov")
    cmds = supervisor.build_rotating_17_plus_triplet_commands(**kwargs)
    assert all("--lcov" not in shlex.split(cmd) for cmd in cmds.values())
    for spec in supervisor.CANONICAL_17_MOVY_PROTOCOLS.values():
        if spec.get("local_dir"):
            directory = targets_dir / spec["local_dir"]
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "Move.toml").write_text("[package]\nname='lcov_test'\n", encoding="utf-8")
    cmds = supervisor.build_rotating_17_plus_triplet_commands(**kwargs)
    local_commands = [shlex.split(cmd) for cmd in cmds.values() if "-l" in shlex.split(cmd)]
    assert local_commands
    assert all("--lcov" in argv for argv in local_commands)


@pytest.mark.parametrize("value", [None, "", "1", "yes", "true", "0", "false"])
def test_child_environment_disables_destructive_force_removal(supervisor, value):
    inherited = {} if value is None else {"MOVY_FORCE_REMOVAL": value, "MOVY_FORCE_REMOVAl": value}
    child = supervisor.build_movy_worker_env(inherited)
    assert child["MOVY_FORCE_REMOVAL"] == "false"
    assert child["MOVY_FORCE_REMOVAl"] == "false"
    assert inherited == ({} if value is None else {"MOVY_FORCE_REMOVAL": value, "MOVY_FORCE_REMOVAl": value})


def test_native_target_returns_real_pid_and_metrics(supervisor, monkeypatch):
    cmd = command("test_worker")
    result = monitor(supervisor, monkeypatch, [ps_row(6000, f"/bin/sh -c {cmd}"), ps_row(6001, cmd)],
                     {"test_worker": cmd})
    assert result["test_worker"] == {"pid": 6001, "cpu": 97.2, "mem": 0.7, "etime": "02:14:03", "status": "RUNNING"}
    supervisor.subprocess.Popen.assert_not_called()


def test_harvested_args_select_graphql_once_and_preserve_inputs(supervisor, monkeypatch):
    monkeypatch.setattr(supervisor.os.path, "exists", lambda path: path == supervisor.OBJECTS_ARGS_FILE)
    monkeypatch.setattr(supervisor, "open", lambda *args, **kwargs: io.StringIO("--objects 0xfeed,0xbeef"))
    argv = shlex.split(supervisor.get_harvested_onchain_args())
    assert sum(arg in ("-g", "--graphql-deployment") for arg in argv) == 1
    assert "--graphql-deployment" in argv
    values = dict(zip(argv[1::2], argv[2::2]))
    assert values["--checkpoint"] == str(supervisor.MAINNET_LATEST_CHECKPOINT)
    assert values["--epoch"] == str(supervisor.MAINNET_LATEST_EPOCH)
    assert values["--epoch-ms"] == str(supervisor.MAINNET_LATEST_EPOCH_MS)
    expected_onchains = [
        pkg for pkg in supervisor.VERIFIED_ONCHAINS
        if pkg not in supervisor._UNRESOLVED_ONCHAIN_PACKAGES
    ]
    assert values["--onchains"].split(",") == expected_onchains
    assert values["--histories"] == values["--onchains"]
    expected_roots = [
        obj for obj in supervisor.CANONICAL_ROOT_OBJECTS
        if obj not in supervisor._UNRESOLVED_ROOT_OBJECTS
    ]
    assert values["--objects"].split(",") == ["0xfeed", "0xbeef", *expected_roots]
    supervisor.subprocess.Popen.assert_not_called()


def test_configured_workers_do_not_repeat_graphql_deployment_aliases(supervisor):
    for target, cmd in supervisor.TARGET_COMMANDS.items():
        argv = shlex.split(cmd)
        assert sum(arg in ("-g", "--graphql-deployment") for arg in argv) <= 1, target
        assert "_defensive_audit" not in cmd, f"{target} must not load local defensive_audit mocks"
        assert "-f" not in argv and "--force-removal" not in argv, target


def _init_minimal_sqlite_and_fs(supervisor, monkeypatch, tmp_path: Path) -> tuple[Path, Path]:
    monkeypatch.setattr(supervisor.os.path, "exists", lambda p: Path(p).exists())
    monkeypatch.delattr(supervisor, "open", raising=False)
    sqlite_path = tmp_path / "shadow_unified_graph.sqlite3"
    sq = sqlite3.connect(str(sqlite_path))
    sq.executescript(
        """
        CREATE TABLE contract (id INTEGER PRIMARY KEY, name TEXT, relative_file_path TEXT);
        CREATE TABLE function (id INTEGER PRIMARY KEY, name TEXT, args TEXT, relative_file_path TEXT);
        CREATE TABLE function_call (lhs_id INTEGER, rhs_id INTEGER);
        CREATE TABLE move_struct (id INTEGER PRIMARY KEY, contract_id INTEGER, name TEXT, generic_params TEXT, fields TEXT);
        CREATE TABLE contract_functions (contract_id INTEGER, function_id INTEGER);
        INSERT INTO contract VALUES (1, 'pool', 'sources/pool.move');
        INSERT INTO function VALUES (1, 'pool::flash_swap', 'pool: &mut Pool, clock: &Clock', 'sources/pool.move');
        INSERT INTO move_struct VALUES (1, 1, 'Pool', 'A,B', 'id: UID, reserve: u64');
        """
    )
    sq.commit()
    sq.close()
    kuzu_dir = tmp_path / "kuzu_db"
    kuzu_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(supervisor, "IS_VM", False)
    monkeypatch.setattr(supervisor, "SHADOW_UNIFIED_SQLITE", str(sqlite_path))
    monkeypatch.setattr(supervisor, "KUZU_DIR", str(kuzu_dir))
    monkeypatch.setattr(supervisor, "SHM_IPC", str(tmp_path / "shm_ipc"))
    monkeypatch.setattr(supervisor, "NEO4J_URI", "bolt://127.0.0.1:1")
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
    return sqlite_path, kuzu_dir


def test_kuzu_subprocess_handles_sigsegv_signal_exit_without_crashing_supervisor(
    supervisor, monkeypatch, tmp_path: Path
):
    _, kuzu_dir = _init_minimal_sqlite_and_fs(supervisor, monkeypatch, tmp_path)
    monkeypatch.setattr(
        supervisor.subprocess,
        "run",
        Mock(return_value=SimpleNamespace(returncode=-11, stdout="", stderr="Segmentation fault")),
    )

    probe = supervisor._probe_kuzu_readonly_counts(str(kuzu_dir))
    assert probe["mode"] == "subproc_signal_-11"
    assert probe["counts"] == {}
    assert "signal 11" in probe["error"]

    sync_res = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert sync_res["kuzu_synced"] is False
    assert sync_res["kuzu_stats"]["mode"] == "subproc_signal_-11"
    assert sync_res["kuzu_stats"]["ro_probes"]["kuzu_db"]["mode"] == "subproc_signal_-11"

    move_pkg = tmp_path / "pkg_segv"
    move_pkg.mkdir()
    (move_pkg / "pool.move").write_text(
        "module demo::pool { public fun swap(p: &mut Pool, c: &clock::Clock) { assert!(true, 0); } }",
        encoding="utf-8",
    )
    fw = supervisor.forward_movy_candidates_to_orthogonal_frameworks(str(move_pkg))
    assert fw["skry_datalog"]["edges_derived"] >= 2
    assert fw["skry_datalog"]["kuzu_ingest"]["ok"] is False
    assert fw["skry_datalog"]["kuzu_ingest"]["mode"] == "subproc_signal_-11"


def test_kuzu_subprocess_handles_timeout_nonzero_and_malformed_json(
    supervisor, monkeypatch, tmp_path: Path
):
    _, kuzu_dir = _init_minimal_sqlite_and_fs(supervisor, monkeypatch, tmp_path)

    # 1. TimeoutExpired
    def _raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=kwargs.get("timeout", 15.0))

    monkeypatch.setattr(supervisor.subprocess, "run", _raise_timeout)
    t_res = supervisor._run_kuzu_isolated_subprocess("probe_ro", {"db_path": str(kuzu_dir)}, timeout_secs=15.0)
    assert t_res["ok"] is False
    assert t_res["mode"] == "subproc_timeout"
    sync_timeout = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert sync_timeout["kuzu_synced"] is False
    assert sync_timeout["kuzu_stats"]["mode"] == "subproc_timeout"

    # 2. Non-zero exit code (returncode=1)
    monkeypatch.setattr(
        supervisor.subprocess,
        "run",
        Mock(return_value=SimpleNamespace(returncode=1, stdout="", stderr="kuzu fatal exception")),
    )
    nz_res = supervisor._run_kuzu_isolated_subprocess("sync_graph", {"db_path": str(kuzu_dir)})
    assert nz_res["ok"] is False
    assert nz_res["mode"] == "subproc_exit_1"
    assert nz_res["exit_code"] == 1
    sync_nz = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert sync_nz["kuzu_synced"] is False
    assert sync_nz["kuzu_stats"]["mode"] == "subproc_exit_1"

    # 3. Empty and malformed JSON stdout
    for bad_stdout in ("", "{bad json", "[1, 2, 3]"):
        monkeypatch.setattr(
            supervisor.subprocess,
            "run",
            Mock(return_value=SimpleNamespace(returncode=0, stdout=bad_stdout, stderr="")),
        )
        bad_res = supervisor._run_kuzu_isolated_subprocess("sync_graph", {"db_path": str(kuzu_dir)})
        assert bad_res["ok"] is False
        assert bad_res["mode"] == "subproc_invalid_json"
        sync_bad = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
        assert sync_bad["kuzu_synced"] is False
        assert sync_bad["kuzu_stats"]["mode"] == "subproc_invalid_json"

    # 4. RO probe succeeds, but sync_graph write fails -> kuzu_synced MUST remain False
    def _ro_ok_write_fail(*args, **kwargs):
        req = json.loads(kwargs.get("input") or "{}")
        if req.get("op") == "probe_ro":
            payload = {"ok": True, "status": "read_only_verified", "counts": {"FunctionNode": 7}, "tables": ["FunctionNode"]}
        else:
            payload = {"ok": False, "mode": "lock_held_by_active_daemon", "error": "Could not set lock on file"}
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", _ro_ok_write_fail)
    sync_lock_fail = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert sync_lock_fail["kuzu_synced"] is False
    assert sync_lock_fail["kuzu_stats"]["ro_probes"]["kuzu_db"]["mode"] == "read_only_verified"
    assert sync_lock_fail["kuzu_stats"]["mode"] == "lock_held_by_active_daemon"


def test_repeated_kuzu_probes_and_parallel_scan_batch_single_kuzu_subprocess(
    supervisor, monkeypatch, tmp_path: Path
):
    _, kuzu_dir = _init_minimal_sqlite_and_fs(supervisor, monkeypatch, tmp_path)
    recorded_calls = []

    def _fake_kuzu_subproc(*args, **kwargs):
        req = json.loads(kwargs.get("input") or "{}")
        op = req.get("op")
        payload = req.get("payload") or {}
        recorded_calls.append((op, kwargs.get("timeout"), payload))
        if op == "probe_ro":
            out = {"ok": True, "status": "read_only_verified", "counts": {"FunctionNode": 12}, "tables": ["FunctionNode"]}
        elif op == "ingest_skry":
            edges = payload.get("skry_edges") or []
            out = {"ok": True, "mode": "ingested", "skry_edges": len(edges), "skry_edges_derived": len(edges)}
        else:
            out = {"ok": True, "mode": "synced"}
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", _fake_kuzu_subproc)

    # Repeated bounded read-only probes
    for _ in range(5):
        p = supervisor._probe_kuzu_readonly_counts(str(kuzu_dir))
        assert p["mode"] == "read_only_verified"
        assert p["counts"]["FunctionNode"] == 12
    assert len(recorded_calls) == 5
    assert all(op == "probe_ro" and timeout == 15.0 for op, timeout, _ in recorded_calls)

    # Parallel orthogonal scan across 4 target directories batches Kuzu ingest into 1 subprocess call
    recorded_calls.clear()
    move_targets = tmp_path / "move_targets"
    for idx in range(4):
        tdir = move_targets / f"target_{idx}"
        tdir.mkdir(parents=True, exist_ok=True)
        (tdir / f"mod_{idx}.move").write_text(
            "module demo::m { public fun act(s: &mut State, ctx: &TxContext) { assert!(tx_context::sender(ctx) != @0x0, 1); } }",
            encoding="utf-8",
        )
    movy_runs = tmp_path / "movy_runs"
    movy_runs.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(supervisor, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(movy_runs))
    monkeypatch.setattr(
        supervisor,
        "ORTHOGONAL_SCAN_SUMMARY_PATH",
        str(movy_runs / "orthogonal_scan_summary.json"),
    )
    monkeypatch.setattr(supervisor, "_find_tool_bin", lambda *a, **kw: None)

    scan_summary = supervisor.run_parallel_orthogonal_scans(force=True)
    assert scan_summary["targets_scanned"] == 4
    assert len(recorded_calls) == 1
    op, timeout, payload = recorded_calls[0]
    assert op == "ingest_skry"
    assert timeout == 25.0
    assert len(payload["skry_edges"]) >= 3
    assert scan_summary["kuzu_batch_ingest"]["ok"] is True


def test_single_worker_start_and_clean_stop_lifecycle(supervisor, monkeypatch):
    cmd = command("cetus_clmm")
    targets = {"cetus_clmm": cmd}

    # 1. Initial start when no worker is running -> launches exactly one worker in its own process group
    res_start = monitor(supervisor, monkeypatch, [], targets)
    assert res_start["cetus_clmm"]["status"] == "RESTARTED"
    assert res_start["cetus_clmm"]["pid"] == 99001
    assert supervisor.subprocess.Popen.call_count == 1
    _, popen_kwargs = supervisor.subprocess.Popen.call_args
    assert popen_kwargs["shell"] is False
    assert callable(popen_kwargs["preexec_fn"])
    popen_kwargs["preexec_fn"]()
    supervisor.os.setpgrp.assert_called_once()

    # 2. Subsequent monitor pass while worker 99001 is alive -> reports RUNNING without duplicate spawn
    res_running = monitor(supervisor, monkeypatch, [ps_row(99001, cmd)], targets)
    assert res_running["cetus_clmm"]["status"] == "RUNNING"
    assert res_running["cetus_clmm"]["pid"] == 99001
    assert supervisor.subprocess.Popen.call_count == 1

    # 3. After service/cgroup stop clears the process table, no orphan native process remains
    assert supervisor._native_movy_processes([]) == {}
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 0)
    res_stopped = monitor(supervisor, monkeypatch, [], targets)
    assert res_stopped["cetus_clmm"]["status"] == "THROTTLED_RESOURCE_BUDGET"
    assert res_stopped["cetus_clmm"]["active_movy_workers"] == 0
    assert supervisor.subprocess.Popen.call_count == 1


def test_checkpoint_341905794_pyth_objects_and_w10_w9_movy_controls(supervisor, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(supervisor, "PARALLAX_RPC", "http://127.0.0.1:9002")
    monkeypatch.setattr(supervisor, "TARGET_COMMANDS", {name: cmd.replace("http://127.0.0.1:9005", "http://127.0.0.1:9002") for name, cmd in supervisor.TARGET_COMMANDS.items()})
    assert supervisor.MAINNET_LATEST_CHECKPOINT == 341905794
    assert supervisor.MAINNET_LATEST_EPOCH == 1302
    assert supervisor.PARALLAX_RPC == "http://127.0.0.1:9002"
    # Verified Mainnet Pyth PriceInfoObject IDs (grpc-status: 0 on :9005 CP 341905794)
    assert "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab" in supervisor.CANONICAL_ROOT_OBJECTS
    assert "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37" in supervisor.CANONICAL_ROOT_OBJECTS
    for target, cmd in supervisor.TARGET_COMMANDS.items():
        assert "--checkpoint 341905794" in cmd, target
        assert "-r http://127.0.0.1:9002" in cmd, target

    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "runs"
    ipc_dir.mkdir()
    runs_dir.mkdir()
    # Seed a legacy dirty control file containing /850 suffix and 0xdee9:: prefix to verify cleanup
    (ipc_dir / "movy_control_deepbook.json").write_text(
        json.dumps({
            "function_scores": {
                "0xdee9::pool::borrow_flashloan_base/850": 900,
                "0xdee9::validator_set::request_withdraw_stake/1000": 945,
            }
        }),
        encoding="utf-8",
    )
    # Restore real open for file IO
    import builtins
    orig_open = getattr(supervisor, "open", None)
    supervisor.open = builtins.open
    try:
        written = supervisor.generate_target_movy_controls(
            ipc_dir=str(ipc_dir),
            movy_runs_dir=str(runs_dir),
            solver_witnesses_path=str(ipc_dir / "solver_witnesses.json"),
        )
    finally:
        if orig_open is not None:
            supervisor.open = orig_open

    db_ctrl = json.loads(Path(written["deepbook"]).read_text(encoding="utf-8"))
    w10_ctrl = json.loads(Path(written["w10_orderbook_hydrated"]).read_text(encoding="utf-8"))
    cetus_ctrl = json.loads(Path(written["cetus_clmm"]).read_text(encoding="utf-8"))
    w9_ctrl = json.loads(Path(written["w9_clmm_hydrated"]).read_text(encoding="utf-8"))

    # DeepBook v3 package ID used (never 0xdee9), and zero /score suffixes in function_scores
    assert db_ctrl["package_digest"] == "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
    assert w10_ctrl["package_digest"] == "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
    for ctrl in (db_ctrl, w10_ctrl, cetus_ctrl, w9_ctrl):
        assert ctrl["checkpoint"] == 341905794
        for key in ctrl["function_scores"].keys():
            assert not key.lower().startswith("0xdee9::"), f"Legacy 0xdee9 leaked: {key}"
            assert not key.endswith("/850") and not key.endswith("/1000"), f"Suffix leaked: {key}"

    # Distinct worker_role and search_focus between W10 vs deepbook and W9 vs cetus_clmm
    assert w10_ctrl["worker_role"] != db_ctrl["worker_role"]
    assert w10_ctrl["search_focus"] != db_ctrl["search_focus"]
    assert "flashloan" in w10_ctrl["search_focus"]
    assert w9_ctrl["worker_role"] != cetus_ctrl["worker_role"]
    assert w9_ctrl["search_focus"] != cetus_ctrl["search_focus"]
    assert "tick" in w9_ctrl["search_focus"]


def test_per_worker_sustained_rss_ceiling_recycles_only_runaway_worker(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    targets = {
        "w10_orderbook_hydrated": command("w10_orderbook_hydrated"),
        "cetus_clmm": command("cetus_clmm"),
    }
    rows = [
        ps_row(7001, targets["w10_orderbook_hydrated"]),
        ps_row(7002, targets["cetus_clmm"]),
    ]
    recycled_calls = []
    monkeypatch.setattr(supervisor, "WORKER_MAX_RSS_GB", 14.0)
    monkeypatch.setattr(supervisor, "WORKER_RSS_CONSECUTIVE_LIMIT", 2)
    monkeypatch.setattr(
        supervisor,
        "_read_proc_rss_gb",
        lambda pid: 16.5 if pid == 7001 else 4.2,
    )
    monkeypatch.setattr(supervisor, "_read_worker_eval_snapshot", lambda _d: None)
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, target, reason: recycled_calls.append((pid, target, reason)) or True,
    )

    # Strike 1: warns without killing
    r1 = monitor(supervisor, monkeypatch, rows, targets)
    assert r1["w10_orderbook_hydrated"]["status"] == "RUNNING"
    assert r1["cetus_clmm"]["status"] == "RUNNING"
    assert recycled_calls == []
    assert supervisor.subprocess.Popen.call_count == 0

    # Strike 2 (>= 2 consecutive checks > 14 GB): recycles ONLY w10 and respawns it cleanly
    r2 = monitor(supervisor, monkeypatch, rows, targets)
    assert len(recycled_calls) == 1
    assert recycled_calls[0][0] == 7001
    assert recycled_calls[0][1] == "w10_orderbook_hydrated"
    assert r2["w10_orderbook_hydrated"]["status"] == "RECYCLED_RSS_GUARD"
    assert r2["cetus_clmm"]["status"] == "RUNNING"
    assert supervisor.subprocess.Popen.call_count == 1


def test_stagnant_worker_eval_json_watchdog_recycles_cleanly(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    targets = {"sui_x_oracle_rules": command("sui_x_oracle_rules")}
    rows = [ps_row(8001, targets["sui_x_oracle_rules"])]
    recycled_calls = []
    monkeypatch.setattr(supervisor, "WORKER_STAGNANT_SECS", 600.0)
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda _pid: 2.0)
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, target, reason: recycled_calls.append((pid, target, reason)) or True,
    )

    # First check at t=1000 observes eval snapshot (execs=100, cycle=5, mtime=1000)
    monkeypatch.setattr(supervisor.time, "time", lambda: 1000.0)
    monkeypatch.setattr(supervisor, "_read_worker_eval_snapshot", lambda _d: (100, 5, 1000.0))
    r1 = monitor(supervisor, monkeypatch, rows, targets)
    assert r1["sui_x_oracle_rules"]["status"] == "RUNNING"
    assert recycled_calls == []

    # Second check at t=1700 (> 600s later) with unchanged execs/cycle/mtime -> recycles cleanly
    monkeypatch.setattr(supervisor.time, "time", lambda: 1700.0)
    r2 = monitor(supervisor, monkeypatch, rows, targets)
    assert len(recycled_calls) == 1
    assert recycled_calls[0][0] == 8001
    assert r2["sui_x_oracle_rules"]["status"] == "RECYCLED_STAGNANT_WORKER"
    assert supervisor.subprocess.Popen.call_count == 1


def test_graph_sync_prefers_fresher_movy_analysis_sqlite(supervisor, monkeypatch, tmp_path: Path):
    import os
    monkeypatch.setattr(supervisor.os.path, "exists", lambda p: Path(p).exists())
    monkeypatch.delattr(supervisor, "open", raising=False)

    stale_db = tmp_path / "shadow_unified_graph.sqlite3"
    fresh_db = tmp_path / "movy_analysis.sqlite3"
    for p, cnt in ((stale_db, 1), (fresh_db, 3)):
        conn = sqlite3.connect(str(p))
        conn.execute("CREATE TABLE contract (id INTEGER PRIMARY KEY, name TEXT, relative_file_path TEXT)")
        conn.execute("CREATE TABLE function (id INTEGER PRIMARY KEY, name TEXT, args TEXT, relative_file_path TEXT)")
        for idx in range(1, cnt + 1):
            conn.execute("INSERT INTO contract VALUES (?, ?, 'a.move')", (idx, f"mod_{idx}"))
        conn.commit()
        conn.close()

    os.utime(stale_db, (1000, 1000))
    os.utime(fresh_db, (5000, 5000))
    monkeypatch.setattr(supervisor, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(supervisor, "WORKSPACE_DIR", str(tmp_path))
    monkeypatch.setattr(supervisor, "_discover_per_package_repo_info_paths", lambda: [])
    monkeypatch.setattr(supervisor, "SHADOW_UNIFIED_SQLITE", str(stale_db))
    monkeypatch.setattr(supervisor, "MOVY_ANALYSIS_SQLITE", str(fresh_db))
    # VM2 host isolation (R1 fixture closure): the resolver draws candidates from
    # THREE roots -- (a) the canonical specs (MOVY_ANALYSIS_SQLITE /
    # SHADOW_UNIFIED_SQLITE / <MOVY_RUNS>/movy_analysis/repo_info.sqlite3),
    # (b) per-package export DBs under SHADOW_MOVY_ANALYSIS_DIR or
    # <BASE_DIR>/data/memory/movy_analysis, and (c) the withheld-generation
    # registry. On the real VM the persistent /srv/shadow/prod roots hold proven
    # export generations that legitimately win on mtime. All roots are pointed at
    # EMPTY tmp locations so only the two tmp SQLite files compete -- the real
    # freshness resolver, the real tmp DB files, and all assertions stay intact.
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(tmp_path / "runs"))
    monkeypatch.setattr(supervisor, "BASE_DIR", str(tmp_path / "isolated_base"))
    monkeypatch.delenv("SHADOW_MOVY_ANALYSIS_DIR", raising=False)
    (tmp_path / "isolated_base" / "data" / "memory" / "movy_analysis").mkdir(parents=True)
    assert supervisor.select_freshest_graph_sqlite_path() == str(fresh_db)


def test_stage_persistent_shm_cache_atomically_stages_master_env_and_abis(supervisor, monkeypatch, tmp_path: Path):
    import builtins
    monkeypatch.setattr(supervisor.os.path, "exists", lambda p: Path(p).exists())
    monkeypatch.setattr(supervisor.os, "makedirs", lambda p, exist_ok=False: Path(p).mkdir(parents=True, exist_ok=exist_ok))
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)

    shm_shadow = tmp_path / "shm_shadow"
    small_env = tmp_path / "too_small_env.bin"
    small_env.write_bytes(b"tiny")
    verified_env = tmp_path / "verified_master_env.bin"
    verified_env.write_bytes(b"M" * 4096)
    abi_src = tmp_path / "canonical_defi_oracle_abis.json"
    abi_src.write_text('{"testing_abis": {}}', encoding="utf-8")

    res = supervisor.stage_persistent_shm_cache(
        shm_shadow=str(shm_shadow),
        persistent_abis=str(abi_src),
        master_env_candidates=[str(small_env), str(verified_env)],
        min_master_bytes=1024,
    )
    assert res["abis_staged"] is True
    assert res["master_env_staged"] is True
    assert res["master_env_source"] == str(verified_env)
    assert res["master_env_bytes"] == 4096
    assert (shm_shadow / "master_env.bin").read_bytes() == b"M" * 4096
    assert (shm_shadow / "canonical_defi_oracle_abis.json").is_file()
    assert not list(shm_shadow.glob("*.tmp.*"))


def test_scoped_histories_rust_log_env_log_rotation_and_coldstart_watchdog(supervisor, monkeypatch, tmp_path: Path):
    import builtins
    # 1. Every configured worker scopes --histories to 1-3 packages instead of all 29
    for target, cmd in supervisor.TARGET_COMMANDS.items():
        argv = shlex.split(cmd)
        hist_idx = argv.index("--histories") + 1
        hist_pkgs = argv[hist_idx].split(",")
        assert 1 <= len(hist_pkgs) <= 3, f"{target} should have 1-3 scoped --histories, got {len(hist_pkgs)}"
        assert len(hist_pkgs) < len(supervisor.VERIFIED_ONCHAINS)

    # 2. Worker launch sets RUST_LOG filter suppressing linkage::resolution WARN flood
    cmd = command("w10_orderbook_hydrated")
    supervisor.reset_worker_watchdog_state()
    monitor(supervisor, monkeypatch, [], {"w10_orderbook_hydrated": cmd})
    _, popen_kwargs = supervisor.subprocess.Popen.call_args
    assert (
        popen_kwargs["env"]["RUST_LOG"]
        == "info,sui_adapter_latest::static_programmable_transactions::linkage::resolution=error"
    )
    assert popen_kwargs["env"]["SHADOW_WORKER_TARGET"] == "w10_orderbook_hydrated"

    # 3. Cold-start timeout (> WORKER_COLDSTART_SECS without eval.json) recycles cleanly
    supervisor.reset_worker_watchdog_state()
    supervisor.subprocess.Popen.reset_mock()
    recycled = []
    monkeypatch.setattr(supervisor, "WORKER_COLDSTART_SECS", 600.0)
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda _pid: 1.5)
    monkeypatch.setattr(supervisor, "_read_worker_eval_snapshot", lambda _d: None)
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, target, reason: recycled.append((pid, target, reason)) or True,
    )
    rows = [ps_row(8801, cmd)]
    monkeypatch.setattr(supervisor.time, "time", lambda: 2000.0)
    r1 = monitor(supervisor, monkeypatch, rows, {"w10_orderbook_hydrated": cmd})
    assert r1["w10_orderbook_hydrated"]["status"] == "RUNNING"
    assert recycled == []

    monkeypatch.setattr(supervisor.time, "time", lambda: 2700.0)
    r2 = monitor(supervisor, monkeypatch, rows, {"w10_orderbook_hydrated": cmd})
    assert len(recycled) == 1
    assert recycled[0][0] == 8801
    assert r2["w10_orderbook_hydrated"]["status"] == "RECYCLED_COLDSTART_TIMEOUT"
    assert supervisor.subprocess.Popen.call_count == 1

    # 4. Oversized worker .log is copytruncated safely
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    big_log = tmp_path / "w10_orderbook_hydrated.log"
    big_log.write_bytes(b"WARN package missing\n" * 200)
    rotated = supervisor.rotate_worker_log_if_oversized(str(big_log), max_bytes=1024, keep_tail_bytes=256)
    assert rotated is True
    assert big_log.stat().st_size == 0
    assert (tmp_path / "w10_orderbook_hydrated.log.1").stat().st_size == 256


def test_materialize_autocombo_ptb_seeds_real_movecalls_and_preserves_controller_fields(
    supervisor, monkeypatch, tmp_path: Path
):
    import builtins
    monkeypatch.setattr(supervisor.os.path, "exists", lambda p: Path(p).exists())
    monkeypatch.setattr(supervisor.os, "makedirs", lambda p, exist_ok=False: Path(p).mkdir(parents=True, exist_ok=exist_ok))
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)

    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "runs"
    out_dir = runs_dir / "w10_orderbook_hydrated" / "output_latest"
    ipc_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)

    db_pkg = supervisor.DEEPBOOK_V3_PACKAGE_ID
    # Pre-seed controller-written ptb_commands, elite_bonus, kuzu_hints
    (ipc_dir / "movy_control_w10_orderbook_hydrated.json").write_text(
        json.dumps(
            {
                "ptb_commands": [
                    f"{db_pkg}::pool::borrow_flashloan_base",
                    f"{db_pkg}::pool::return_flashloan_base",
                ],
                "elite_bonus": 0.42,
                "kuzu_hints": ["shared_pool_borrow_repay_mismatch", "flash_loan_receipt_hot_potato"],
                "magic_numbers": ["1000000000", "0x2a"],
            }
        ),
        encoding="utf-8",
    )

    # 1. generate_target_movy_controls must NOT wipe controller ptb_commands / elite_bonus / kuzu_hints
    supervisor.generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
        solver_witnesses_path=str(ipc_dir / "solver_witnesses.json"),
    )
    ctrl_after = json.loads((ipc_dir / "movy_control_w10_orderbook_hydrated.json").read_text(encoding="utf-8"))
    assert ctrl_after["ptb_commands"] == [
        f"{db_pkg}::pool::borrow_flashloan_base",
        f"{db_pkg}::pool::return_flashloan_base",
    ]
    assert ctrl_after["elite_bonus"] == 0.42
    assert "shared_pool_borrow_repay_mismatch" in ctrl_after["kuzu_hints"]

    # 2. Provide minimal fuzz_meta.json for DeepBook v3 pool flashloan borrow+return
    pool_handle = {
        "module_id": {"module_address": db_pkg, "module_name": "pool"},
        "struct_name": "Pool",
        "abilities": 8,
        "type_parameters": [{"constraints": 0, "phantom": True}, {"constraints": 0, "phantom": True}],
    }
    receipt_handle = {
        "module_id": {"module_address": db_pkg, "module_name": "vault"},
        "struct_name": "FlashLoan",
        "abilities": 0,
        "type_parameters": [],
    }
    coin_handle = {
        "module_id": {"module_address": "0x" + "0" * 63 + "2", "module_name": "coin"},
        "struct_name": "Coin",
        "abilities": 12,
        "type_parameters": [{"constraints": 0, "phantom": True}],
    }
    tx_ctx_handle = {
        "module_id": {"module_address": "0x" + "0" * 63 + "2", "module_name": "tx_context"},
        "struct_name": "TxContext",
        "abilities": 2,
        "type_parameters": [],
    }
    pool_type_tag = {
        "Struct": {
            "address": db_pkg,
            "module": "pool",
            "name": "Pool",
            "tys": [
                {"Struct": {"address": "0x" + "0" * 63 + "2", "module": "sui", "name": "SUI", "tys": []}},
                {"Struct": {"address": "0x" + "0" * 63 + "2", "module": "sui", "name": "SUI", "tys": []}},
            ],
        }
    }
    fuzz_meta = {
        "base": {
            "testing_abis": {
                db_pkg: {
                    "package_id": db_pkg,
                    "modules": [
                        {
                            "module_id": {"module_address": db_pkg, "module_name": "pool"},
                            "functions": [
                                {
                                    "name": "borrow_flashloan_base",
                                    "type_parameters": [0, 0],
                                    "parameters": [
                                        {"MutableReference": {"StructInstantiation": [pool_handle, [{"TypeParameter": [0, 0]}, {"TypeParameter": [1, 0]}]]}},
                                        "U64",
                                        {"MutableReference": {"Struct": tx_ctx_handle}},
                                    ],
                                    "return_paramters": [
                                        {"StructInstantiation": [coin_handle, [{"TypeParameter": [0, 0]}]]},
                                        {"Struct": receipt_handle},
                                    ],
                                },
                                {
                                    "name": "return_flashloan_base",
                                    "type_parameters": [0, 0],
                                    "parameters": [
                                        {"MutableReference": {"StructInstantiation": [pool_handle, [{"TypeParameter": [0, 0]}, {"TypeParameter": [1, 0]}]]}},
                                        {"StructInstantiation": [coin_handle, [{"TypeParameter": [0, 0]}]]},
                                        {"Struct": receipt_handle},
                                    ],
                                    "return_paramters": [],
                                },
                            ],
                        }
                    ],
                }
            },
            "types_pool": {
                json.dumps(pool_type_tag): [supervisor.CANONICAL_ROOT_OBJECTS[0]],
            },
        }
    }
    (out_dir / "fuzz_meta.json").write_text(json.dumps(fuzz_meta), encoding="utf-8")

    mat = supervisor.materialize_autocombo_and_elite_ptb_seeds(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
    )
    assert "w10_orderbook_hydrated" in mat
    seed_path = Path(mat["w10_orderbook_hydrated"]["seed_path"])
    assert seed_path.is_file()
    assert seed_path.name.startswith("sat_bcs_seed_autocombo_")

    seed_obj = json.loads(seed_path.read_text(encoding="utf-8"))
    cmds = seed_obj["sequence"]["commands"]
    assert len(cmds) == 2
    assert all("Call" in c and "MakeMoveVec" not in c for c in cmds)
    assert cmds[0]["Call"]["function"] == "borrow_flashloan_base"
    assert cmds[1]["Call"]["function"] == "return_flashloan_base"
    # Second call receives NestedResult from first call's (Coin, FlashLoan) return!
    assert {"NestedResult": [0, 0]} in cmds[1]["Call"]["arguments"]
    assert {"NestedResult": [0, 1]} in cmds[1]["Call"]["arguments"]

    elite_magic = Path(mat["w10_orderbook_hydrated"]["elite_magic_path"])
    assert elite_magic.is_file()
    elite_data = json.loads(elite_magic.read_text(encoding="utf-8"))
    assert 1000000000 in elite_data["witness_u64"]

    # Refuses MakeMoveVec-only empty seeds
    with pytest.raises(ValueError, match="REFUSED_EMPTY_MAKEMOVEVEC_SEED"):
        supervisor.build_movy_smt_seed_payload([1], ["0x1"], "P1", "z3", move_calls=[])


def test_no_fake_gate_stamps_on_raw_crashes_l1_hash_skip_and_honest_orthogonal(
    supervisor, monkeypatch, tmp_path: Path
):
    import builtins
    _, kuzu_dir = _init_minimal_sqlite_and_fs(supervisor, monkeypatch, tmp_path)
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    monkeypatch.setattr(supervisor.os, "makedirs", lambda p, exist_ok=False: Path(p).mkdir(parents=True, exist_ok=exist_ok))

    # 1. Raw crash consolidation must NEVER stamp fake Gate A/B/C PASSED / 93.46% / VERIFIED_OFFLINE
    runs_dir = tmp_path / "movy_runs"
    crash_dir = runs_dir / "cetus_clmm" / "output_latest" / "crashes"
    crash_dir.mkdir(parents=True)
    (crash_dir / "raw_crash_1.json").write_text(
        json.dumps({"sequence": {"inputs": [], "commands": []}, "outcome": {"findings": []}, "display": "raw abort"}),
        encoding="utf-8",
    )
    poc_cat = tmp_path / "pocs.json"
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(supervisor, "POC_CATALOG_PATH", str(poc_cat))

    res_poc = supervisor.consolidate_all_crashes_and_pocs()
    assert res_poc["total_pocs"] == 1
    saved_cat = json.loads(poc_cat.read_text(encoding="utf-8"))
    ge = saved_cat["pocs"][0]["gate_evaluation"]
    assert ge["gate_a"]["status"] == "PENDING_VERIFICATION"
    assert ge["gate_b"]["status"] == "PENDING_INDEPENDENT_WITNESS"
    assert ge["gate_b"]["bayes_confidence"] is None
    assert ge["gate_c_replay"]["status"] == "NOT_EXECUTED"

    # 2. L1 Kuzu hash-gating skips RW sync_graph when SQLite & Skry inputs are unchanged
    supervisor.reset_worker_watchdog_state()
    sync_calls = []

    def _ok_kuzu(*args, **kwargs):
        req = json.loads(kwargs.get("input") or "{}")
        op = req.get("op")
        if op == "sync_graph":
            sync_calls.append(op)
            out = {"ok": True, "mode": "synced"}
        else:
            out = {"ok": True, "status": "read_only_verified", "counts": {"FunctionNode": 1}, "tables": ["FunctionNode"]}
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", _ok_kuzu)
    first_sync = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    second_sync = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert first_sync["kuzu_synced"] is True
    assert second_sync["kuzu_synced"] is True
    assert second_sync["kuzu_stats"]["mode"] == "skipped_unchanged_hash"
    assert len(sync_calls) == 1

    # 3. extract_movy_traces_to_smt2_and_race refuses to emit ungrounded synthetic templates
    smt_res = supervisor.extract_movy_traces_to_smt2_and_race(str(runs_dir / "cetus_clmm" / "output_latest"))
    assert smt_res["status"] == "NO_GROUNDED_SMT2_OBLIGATIONS"
    assert smt_res["smt_files_generated"] == 0
    assert smt_res["sat_count"] == 0
    assert smt_res["bcs_seeds_injected"] == 0

    # 4. Orthogonal forwarding reports NOT_EXECUTED for uninvoked binaries and parses move-scanner stdout
    pkg_dir = tmp_path / "pkg_honest"
    pkg_dir.mkdir()
    (pkg_dir / "vault.move").write_text(
        "module demo::vault { public fun withdraw(v: &mut Vault, cap: &AdminCap) { assert!(true, 1); } }",
        encoding="utf-8",
    )
    monkeypatch.setattr(supervisor, "_find_tool_bin", lambda name, *a: f"/usr/local/bin/{name}")

    def _fake_subproc_ms(cmd, *args, **kwargs):
        if isinstance(cmd, list) and cmd and "move-scanner" in str(cmd[0]):
            return SimpleNamespace(returncode=0, stdout='[{"detector": "CAP-01", "file": "vault.move"}]', stderr="")
        return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "mode": "ingested"}), stderr="")

    monkeypatch.setattr(supervisor.subprocess, "run", _fake_subproc_ms)
    fw_no_cli = supervisor.forward_movy_candidates_to_orthogonal_frameworks(str(pkg_dir), run_cli=False)
    assert fw_no_cli["revela_decompiler"]["status"] == "NOT_EXECUTED"
    assert fw_no_cli["sui_prover"]["status"] == "NOT_EXECUTED"
    assert fw_no_cli["skry_datalog"]["skry_binary_executed"] is False

    fw = supervisor.forward_movy_candidates_to_orthogonal_frameworks(str(pkg_dir), run_cli=True)
    assert fw["revela_decompiler"]["status"] == "NO_BYTECODE_INPUT"
    assert fw["sui_prover"]["status"] == "EXECUTED"
    assert fw["skry_datalog"]["skry_binary_executed"] is True
    assert fw["move_scanner"]["status"] == "EXECUTED"
    assert fw["move_scanner"]["findings_count"] == 1
    assert fw["move_scanner"]["findings"][0]["detector"] == "CAP-01"


def test_hard_rss_ceiling_recycles_immediately_on_first_strike_and_fast_sweep(supervisor, monkeypatch):
    """P1 OOM-prevention regression: crossing WORKER_HARD_MAX_RSS_GB (20 GB) recycles
    immediately on strike 1 (no 120s blind window) and fast 5s sweep also recycles it."""
    supervisor.reset_worker_watchdog_state()
    recycled_calls = []
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, target, reason: (recycled_calls.append((pid, target, reason)), True)[1],
    )
    threshold = supervisor.WORKER_HARD_MAX_RSS_GB
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda pid: threshold + 1.5 if pid == 7101 else 1.2)
    cmd = command("w10_orderbook_hydrated")
    res = monitor(
        supervisor,
        monkeypatch,
        [ps_row(7101, cmd)],
        {"w10_orderbook_hydrated": cmd},
    )
    assert res["w10_orderbook_hydrated"]["status"] == "RECYCLED_RSS_HARD_GUARD"
    assert len(recycled_calls) == 1
    assert recycled_calls[0][0] == 7101
    assert f"hard_rss={threshold + 1.5:.2f}GB>={threshold:.1f}GB" in recycled_calls[0][2]

    # Fast 5s sweep also catches an immediate 22.0 GB spike without waiting 60s
    recycled_calls.clear()
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda pid: threshold + 2.0)
    snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n" + ps_row(7102, cmd)
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=snapshot))
    monkeypatch.setattr(supervisor, "TARGET_COMMANDS", {"w10_orderbook_hydrated": cmd})
    assert supervisor._enforce_fast_worker_rss_sweep() == 1
    assert len(recycled_calls) == 1
    assert recycled_calls[0][0] == 7102


def test_rotating_17_protocols_and_triplets_with_4_worker_window_and_leontief_ranking(
    supervisor, monkeypatch, tmp_path
):
    """Phase-2 rotation: 4-worker window advances cleanly across all 17 Sui protocols + 4 triplets."""
    move_targets = tmp_path / "move_targets"
    kriya_dir = move_targets / "kriya"
    kriya_dir.mkdir(parents=True)
    (kriya_dir / "Move.toml").write_text('[package]\nname = "kriya"\n', encoding="utf-8")

    movy_runs = tmp_path / "movy_runs"
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir(parents=True)
    movy_runs.mkdir(parents=True)

    priors = [
        {
            "protocol_slug": "kriya",
            "module_fn": "kriya::spot_dex::swap_token_x",
            "bounded_e1_prior": 0.19,
            "adjoint_y": 2.4,
            "privilege_score_u64": 4200,
        },
        {
            "protocol_slug": "flowx",
            "module_fn": "flowx::router::swap_exact_input",
            "bounded_e1_prior": 0.16,
            "adjoint_y": 1.8,
            "privilege_score_u64": 3600,
        },
    ]
    (ipc_dir / "leontief_atlas_priors.json").write_text(json.dumps({"priors": priors}), encoding="utf-8")

    commands = supervisor.build_rotating_17_plus_triplet_commands(
        rpc_url="http://127.0.0.1:9005",
        time_limit_secs=600,
        move_targets_dir=str(move_targets),
        movy_runs_dir=str(movy_runs),
    )
    assert len(commands) == 21
    for proto in supervisor.CANONICAL_17_MOVY_PROTOCOLS:
        assert proto in commands
    for triplet in supervisor.CROSS_PROTOCOL_TRIPLET_SPECS:
        assert triplet in commands
    assert "-f" not in shlex.split(commands["kriya"])
    assert "--install-dir" in shlex.split(commands["kriya"])
    assert "--time-limit 600" in commands["flowx"]

    seen_targets = set()
    state_path = ipc_dir / "movy_rotation_state.json"
    for step in range(6):
        active_slice, meta = supervisor.rank_and_rotate_movy_targets(
            commands,
            ipc_dir=str(ipc_dir),
            max_workers=4,
            state_path=str(state_path),
            now_ts=1_800_000_000.0 + step * 601.0,
            rotation_interval_secs=600,
        )
        assert len(active_slice) == 4
        seen_targets.update(t for t, _ in active_slice)
        assert meta["total_targets"] == 21
    assert seen_targets == set(commands.keys())

    # Verify check_and_monitor_processes rotates out an expired non-slice worker and uses MOVY_RUNS
    monkeypatch.setattr(supervisor, "IS_VM", True)
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(movy_runs))
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 4)
    monkeypatch.setenv("SHADOW_ENABLE_17_ROTATION", "1")
    monkeypatch.setenv("SHADOW_WORKER_ROTATION_SECS", "600")
    monkeypatch.setattr(supervisor.os.path, "exists", lambda p: p == "/usr/local/bin/movy")
    recycled = []
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, target, reason: (recycled.append((pid, target, reason)), True)[1],
    )
    monkeypatch.setattr(supervisor, "check_system_resource_budget", lambda: {
        "within_budget": True, "ram_used_pct": 25.0, "shm_used_pct": 5.0
    })
    stale_cmd = f"/usr/local/bin/movy sui fuzz -o {movy_runs}/legacy_stale_worker/output_latest --time-limit 86400"
    ps_out = "    PID USER %CPU %MEM ELAPSED COMMAND\n" + f"  8101 azureuser 97.2 0.7 20:00 {stale_cmd}"
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=ps_out))
    monkeypatch.setattr(supervisor.subprocess, "Popen", Mock(return_value=Mock(pid=99100)))
    result = supervisor.check_and_monitor_processes()
    # PKG-161 STAGE-B contract: NO timer/cursor/etime kill. A warm-RAM worker
    # OUTSIDE the current scored slice (etime 20:00 here) is NEVER recycled
    # without a REAL AntiLoop/Sophia event -- its multi-GiB RocksCachedStore
    # corpus stays warm and it keeps RUNNING.
    assert recycled == []
    assert result["legacy_stale_worker"]["status"] == "RUNNING"
    # free slice slots refill under the cold-spawn stagger budget (never a herd)
    assert supervisor.subprocess.Popen.call_count <= 1

    # Counter-case (the ONLY legitimate rotation reason): a strictly validated
    # movy_rotation_events.json entry (concrete target, allowlisted reason,
    # positive epoch, non-empty hypothesis id) rotates exactly the affected
    # worker; the slot then refills under the cold-spawn stagger budget.
    (ipc_dir / "movy_rotation_events.json").write_text(json.dumps({
        "events": [{
            "target": "legacy_stale_worker",
            "reason": "hypothesis_falsified",
            "epoch": 7,
            "hypothesis_id": "hyp-42",
        }]
    }), encoding="utf-8")
    result2 = supervisor.check_and_monitor_processes()
    assert recycled and recycled[0][0] == 8101
    assert "antiloop_or_sophia" in recycled[0][2]
    assert result2["legacy_stale_worker"]["status"] == "EVENT_ROTATED_OUT"
    assert supervisor.subprocess.Popen.call_count >= 1  # freed slot refills (staggered)


def test_verify_e2_ptb_on_parallax_9005_azure_paths(monkeypatch, tmp_path):
    """Phase-2 verifier path discovery includes Azure /srv/shadow paths without /tmp or /dev/shm defaults."""
    import sys as _sys
    import scripts.ops.verify_e2_ptb_on_parallax_9005 as mod

    az_targets = tmp_path / "az_move_targets"
    az_targets.mkdir()
    az_runs = tmp_path / "az_movy_runs"
    az_runs.mkdir()
    monkeypatch.setattr(mod, "_AZURE_MOVE_TARGETS_REF", az_targets)
    monkeypatch.setattr(mod, "_AZURE_MOVY_RUNS_DIR", az_runs)
    assert az_targets in mod.discover_default_move_targets_dirs()
    assert az_runs.resolve() in mod.discover_ipc_dirs()
    assert _sys.modules.get(mod.__name__) is mod


def test_azure_first_path_resolvers_and_no_legacy_gcp_defaults(monkeypatch, tmp_path):
    """Phase-3 resolvers prefer SHADOW_* -> Azure paths and 0 /mnt/disks/shadow-data hits remain."""
    import sui_audit_workflow.azure_paths as ap

    custom_root = tmp_path / "az_data"
    custom_targets = tmp_path / "az_ref_targets"
    custom_bin = tmp_path / "az_bin"
    custom_root.mkdir()
    custom_targets.mkdir()
    custom_bin.mkdir()

    monkeypatch.setenv("SHADOW_DATA_ROOT", str(custom_root))
    monkeypatch.setenv("SHADOW_MOVE_TARGETS_DIR", str(custom_targets))
    monkeypatch.setenv("SHADOW_BIN_DIR", str(custom_bin))
    assert ap.resolve_data_root(tmp_path) == str(custom_root)
    assert ap.resolve_move_targets_dir(tmp_path) == str(custom_targets)
    assert ap.resolve_bin_dir(tmp_path) == str(custom_bin)
    assert ap.resolve_movy_runs_dir(tmp_path) == str(custom_root / "movy_runs")

    root = Path(__file__).resolve().parents[1]
    cleaned_files = [
        root / "src" / "sui_audit_workflow" / "azure_paths.py",
        root / "src" / "sui_audit_workflow" / "real_framework_runner.py",
        root / "src" / "sui_audit_workflow" / "framework_execution_matrix.py",
        root / "src" / "sui_audit_workflow" / "mcp_server.py",
        root / "src" / "sui_audit_workflow" / "adk_canonical_pipeline.py",
        root / "scripts" / "shadow_movy_l0_l9_engine.py",
        root / "scripts" / "movy_dual_solver_sync_orchestrator.py",
        root / "scripts" / "inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py",
        root / "scripts" / "knowdit_rex_ityfuzz_graph_engine.py",
        root / "scripts" / "real_dual_solver_smt_racer.py",
    ]
    for fp in cleaned_files:
        text = fp.read_text(encoding="utf-8")
        assert "/mnt/disks/shadow-data" not in text, f"Legacy GCP path found in {fp}"


# --- PKG-147: reliable child reap, zombie prevention, and fail-closed restart backoff ---


def test_graceful_recycle_reaps_registered_child_immediately_no_zombie(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    child = Mock()
    child.poll.return_value = -15
    supervisor._STARTED_WORKER_CHILDREN[4321] = child
    supervisor._WORKER_CHILD_TARGETS[4321] = "test_worker"
    supervisor._WORKER_START_TS[4321] = 1000.0
    monkeypatch.setattr(supervisor.time, "time", lambda: 1050.0)
    kills = []

    def fake_kill(pid, sig):
        kills.append((pid, sig))
        if sig == 0:
            raise ProcessLookupError()

    monkeypatch.setattr(supervisor.os, "kill", fake_kill)
    assert supervisor._gracefully_recycle_worker(4321, "test_worker", "unit_test_recycle") is True
    assert kills[0][1] == supervisor.signal.SIGTERM
    # The stopped own child is reaped synchronously: no defunct PID survives the recycle.
    assert 4321 not in supervisor._STARTED_WORKER_CHILDREN
    assert child.poll.called
    exit_rec = supervisor._WORKER_LAST_EXIT["test_worker"]
    assert exit_rec["exit_code"] == -15
    assert exit_rec["runtime_secs"] == 50.0
    # A SIGTERM'd quick crash counts towards the crash-loop backoff (kill/spawn thrash guard)
    assert supervisor._WORKER_CRASH_RESTARTS["test_worker"] == 1
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL["test_worker"] == 1050.0 + 60.0


def test_reap_worker_child_now_is_bounded_and_fail_closed(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    # Foreign/unregistered PID: nothing to reap, no error
    assert supervisor._reap_worker_child_now(99999, grace_secs=0.1) is None
    # Registered child not reaped within the grace window stays registered (fail-closed)
    stubborn = Mock()
    stubborn.poll.return_value = None
    stubborn.wait.side_effect = subprocess.TimeoutExpired(cmd="movy", timeout=1.0)
    supervisor._STARTED_WORKER_CHILDREN[555] = stubborn
    supervisor._WORKER_CHILD_TARGETS[555] = "test_worker"
    assert supervisor._reap_worker_child_now(555, grace_secs=0.2) is None
    assert supervisor._STARTED_WORKER_CHILDREN[555] is stubborn
    assert "test_worker" not in supervisor._WORKER_LAST_EXIT
    # A child that already exited is reaped synchronously with its exit code recorded
    monkeypatch.setattr(supervisor.time, "time", lambda: 160.0)
    finished = Mock()
    finished.poll.return_value = 9
    supervisor._STARTED_WORKER_CHILDREN[556] = finished
    supervisor._WORKER_CHILD_TARGETS[556] = "test_worker2"
    supervisor._WORKER_START_TS[556] = 100.0
    assert supervisor._reap_worker_child_now(556, grace_secs=1.0) == 9
    assert 556 not in supervisor._STARTED_WORKER_CHILDREN
    assert supervisor._WORKER_LAST_EXIT["test_worker2"]["exit_code"] == 9
    assert supervisor._WORKER_CRASH_RESTARTS["test_worker2"] == 1


def test_fast_rss_sweep_reaps_exited_own_children_between_passes(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    dead = Mock()
    dead.poll.return_value = 0
    supervisor._STARTED_WORKER_CHILDREN[99001] = dead
    supervisor._WORKER_CHILD_TARGETS[99001] = "w10_orderbook_hydrated"
    snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n"
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=snapshot))
    monkeypatch.setattr(
        supervisor, "TARGET_COMMANDS", {"w10_orderbook_hydrated": command("w10_orderbook_hydrated")}
    )
    assert supervisor._enforce_fast_worker_rss_sweep() == 0
    # The 5s sweep reaps the exited own child instead of leaving it defunct for 60s
    assert supervisor._STARTED_WORKER_CHILDREN == {}
    assert supervisor._WORKER_LAST_EXIT["w10_orderbook_hydrated"]["exit_code"] == 0


def _observe_real_child_exit(child):
    """Observe a POSIX zombie without wait(); use the real handle on other platforms."""
    if os.name != "posix":
        assert child.wait(timeout=10) is not None
        return
    deadline = time.monotonic() + 10
    stat_path = Path(f"/proc/{child.pid}/stat")
    while time.monotonic() < deadline:
        stat = stat_path.read_text(encoding="utf-8")
        if stat.rsplit(")", 1)[1].split()[0] == "Z":
            return
        time.sleep(0.02)
    raise AssertionError(f"child {child.pid} did not become a reapable zombie")


def test_fast_sweep_reaps_real_defunct_child_even_without_vm_detection(
    real_supervisor, tmp_path: Path
):
    """A real exited child must not depend on VM detection to be reaped."""
    real_supervisor.IS_VM = False
    real_supervisor.MOVY_RUNS = str(tmp_path)
    child = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.exit(23)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    real_supervisor._STARTED_WORKER_CHILDREN[child.pid] = child
    real_supervisor._WORKER_CHILD_TARGETS[child.pid] = "real_harness_child"
    real_supervisor._WORKER_START_TS[child.pid] = time.time()
    real_supervisor._WORKER_CHILD_LAUNCH_ARGV[child.pid] = [
        "/usr/local/bin/movy", "sui", "fuzz", "--time-limit", "1"
    ]
    _observe_real_child_exit(child)

    assert real_supervisor._enforce_fast_worker_rss_sweep() == 0

    assert child.pid not in real_supervisor._STARTED_WORKER_CHILDREN
    assert real_supervisor._WORKER_LAST_EXIT["real_harness_child"]["exit_code"] == 23
    assert real_supervisor._WORKER_CRASH_RESTARTS["real_harness_child"] == 1


def test_native_process_count_excludes_defunct_rows(real_supervisor):
    live = "/usr/local/bin/movy sui fuzz-one --seed 1 --trace"
    rows = [
        ps_row(8101, live),
        ps_row(8102, "[movy] <defunct>"),
        ps_row(8103, live),
    ]
    processes = real_supervisor._native_movy_processes(rows)
    assert list(processes) == [8101, 8103]
    assert real_supervisor._active_movy_worker_count(processes) == 2


def _fuzz_one_target_report() -> str:
    return (
        "FAIL 0xabc::set::new: execution failed\n"
        "  status: Failure { error: UnusedValueWithoutDrop { result_idx: 1 }, command: None }\n"
        "FAIL 0xabc::set::empty: unable to construct a test sequence\n"
        "summary: total=5 ok=0 oracle_crash=0 execution_failure=2 sequence_build_failure=3\n"
        "The application panicked (crashed).\n"
        "Message: sui command failed: Other(\n"
        "  0: 0xabc::set::new: execution failed (status: Failure)\n"
        "Location:\n"
        "   crates/movy/src/sui/fuzz_one.rs:100\n"
        "Location: crates/movy/src/main.rs:25\n"
    )


def _spawn_logged_exit(real_supervisor, target: str, log_path: Path, output: str, exit_code: int):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    start_offset = log_path.stat().st_size if log_path.exists() else 0
    program = f"import sys; sys.stdout.write({output!r}); sys.stdout.flush(); sys.exit({exit_code})"
    with log_path.open("ab") as log_file:
        child = subprocess.Popen(
            [sys.executable, "-c", program],
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    real_supervisor._STARTED_WORKER_CHILDREN[child.pid] = child
    real_supervisor._WORKER_CHILD_TARGETS[child.pid] = target
    real_supervisor._WORKER_START_TS[child.pid] = time.time()
    real_supervisor._WORKER_CHILD_LAUNCH_ARGV[child.pid] = [
        "/usr/local/bin/movy", "sui", "fuzz-one", "--seed", "1", "--trace"
    ]
    real_supervisor.__dict__.setdefault("_WORKER_LOG_START_OFFSET", {})[child.pid] = start_offset
    return child


def test_five_real_fuzz_one_target_outcomes_never_enter_crash_quarantine(
    real_supervisor, tmp_path: Path
):
    """Movy's documented any-target-failure -> 101 contract is not a harness crash loop."""
    target = "sui_fuzz_one"
    log_path = tmp_path / f"{target}.log"
    real_supervisor.MOVY_RUNS = str(tmp_path)
    observed_exit_codes = []

    for _ in range(real_supervisor.WORKER_MAX_CONSECUTIVE_RESTART_FAILURES):
        child = _spawn_logged_exit(
            real_supervisor, target, log_path, _fuzz_one_target_report(), 101
        )
        observed_exit_codes.append(child.wait(timeout=10))
        assert real_supervisor._reap_started_worker_children() == {child.pid: 101}

    assert observed_exit_codes == [101] * 5
    assert real_supervisor._WORKER_CRASH_RESTARTS.get(target, 0) == 0
    last_exit = real_supervisor._WORKER_LAST_EXIT[target]
    assert last_exit["exit_code"] == 101
    assert last_exit["classification"] == "TARGET_OUTCOME"
    assert last_exit["target_outcome"] == {
        "total": 5,
        "ok": 0,
        "oracle_crash": 0,
        "execution_failure": 2,
        "sequence_build_failure": 3,
    }
    assert real_supervisor._WORKER_RESTART_BACKOFF_UNTIL[target] > time.time()


def test_stale_target_report_cannot_hide_real_fuzz_one_harness_crash(
    real_supervisor, tmp_path: Path
):
    target = "sui_fuzz_one"
    log_path = tmp_path / f"{target}.log"
    real_supervisor.MOVY_RUNS = str(tmp_path)
    log_path.write_text(_fuzz_one_target_report(), encoding="utf-8")
    harness_panic = (
        "The application panicked (crashed).\n"
        "Message: sui command failed: internal harness invariant\n"
        "Location: crates/movy/src/main.rs:25\n"
    )
    child = _spawn_logged_exit(real_supervisor, target, log_path, harness_panic, 101)

    assert child.wait(timeout=10) == 101
    assert real_supervisor._reap_started_worker_children() == {child.pid: 101}
    assert real_supervisor._WORKER_LAST_EXIT[target]["exit_code"] == 101
    assert real_supervisor._WORKER_LAST_EXIT[target]["classification"] == "HARNESS_CRASH"
    assert real_supervisor._WORKER_CRASH_RESTARTS[target] == 1


def test_worker_spawn_failure_is_fail_closed_with_backoff_and_quarantine(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    clock = {"now": 5000.0}
    monkeypatch.setattr(supervisor.time, "time", lambda: clock["now"])
    monkeypatch.setattr(
        supervisor.subprocess,
        "Popen",
        Mock(side_effect=OSError("spawn failed: movy binary not executable")),
    )
    targets = {"test_dead": command("test_dead")}

    # Failure 1: honest RESTART_FAILED status; the exception never escapes the monitor pass
    r1 = monitor(supervisor, monkeypatch, [], targets)
    assert r1["test_dead"]["status"] == "RESTART_FAILED"
    assert "movy binary not executable" in r1["test_dead"]["error"]
    assert r1["test_dead"]["consecutive_spawn_failures"] == 1
    assert r1["test_dead"]["backoff_secs"] == 60.0
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL["test_dead"] == 5060.0

    # Immediate retry inside the backoff window: no spawn attempt at all
    r2 = monitor(supervisor, monkeypatch, [], targets)
    assert r2["test_dead"]["status"] == "RESTART_BACKOFF"
    assert supervisor.subprocess.Popen.call_count == 1

    # Failures 2..5 double the backoff exponentially (60 -> 120 -> 240 -> 480 -> 960)
    expected = [(5061.0, 2, 120.0), (5181.0, 3, 240.0), (5421.0, 4, 480.0), (5901.0, 5, 960.0)]
    for t, failures, backoff in expected:
        clock["now"] = t
        rn = monitor(supervisor, monkeypatch, [], targets)
        assert rn["test_dead"]["status"] == "RESTART_FAILED"
        assert rn["test_dead"]["consecutive_spawn_failures"] == failures
        assert rn["test_dead"]["backoff_secs"] == backoff
    assert supervisor.subprocess.Popen.call_count == 5

    # After the final backoff the target is quarantined fail-closed: never respawned again
    clock["now"] = 6861.0
    r6 = monitor(supervisor, monkeypatch, [], targets)
    assert r6["test_dead"]["status"] == "RESTART_QUARANTINED"
    assert r6["test_dead"]["consecutive_spawn_failures"] == 5
    assert "movy binary not executable" in r6["test_dead"]["last_spawn_error"]
    clock["now"] = 99999.0
    r7 = monitor(supervisor, monkeypatch, [], targets)
    assert r7["test_dead"]["status"] == "RESTART_QUARANTINED"
    assert supervisor.subprocess.Popen.call_count == 5

    # Explicit watchdog reset (manual intervention) un-quarantines the target again
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor.subprocess, "Popen", Mock(return_value=SimpleNamespace(pid=99001)))
    r8 = monitor(supervisor, monkeypatch, [], targets)
    assert r8["test_dead"]["status"] == "RESTARTED"
    assert supervisor._WORKER_CHILD_TARGETS[99001] == "test_dead"
    assert supervisor._WORKER_START_TS[99001] == 99999.0


def test_quick_crash_worker_gets_exponential_backoff_then_quarantine(supervisor, monkeypatch):
    """PKG-147: a worker dying within WORKER_CRASH_LOOP_SECS of start is not blindly respawned;
    it gets exponential backoff and is finally quarantined fail-closed (no zombie churn)."""
    supervisor.reset_worker_watchdog_state()
    clock = {"now": 1000.0}
    monkeypatch.setattr(supervisor.time, "time", lambda: clock["now"])
    targets = {"test_dead": command("test_dead")}

    r1 = monitor(supervisor, monkeypatch, [], targets)
    assert r1["test_dead"]["status"] == "RESTARTED"
    assert supervisor._WORKER_START_TS[99001] == 1000.0

    def _kill_worker(exit_code=101):
        dead = Mock()
        dead.poll.return_value = exit_code
        supervisor._STARTED_WORKER_CHILDREN[99001] = dead

    # Crash 1 (60s after start): reaped, honest exit telemetry, respawn delayed 60s
    _kill_worker()
    clock["now"] = 1060.0
    r2 = monitor(supervisor, monkeypatch, [], targets)
    assert 99001 not in supervisor._STARTED_WORKER_CHILDREN
    assert r2["test_dead"]["status"] == "RESTART_BACKOFF"
    assert r2["test_dead"]["consecutive_crash_restarts"] == 1
    assert r2["test_dead"]["last_exit"]["exit_code"] == 101
    assert supervisor.subprocess.Popen.call_count == 1

    # Backoff expired: exactly one respawn (crash 2 -> 120s backoff)
    clock["now"] = 1121.0
    r3 = monitor(supervisor, monkeypatch, [], targets)
    assert r3["test_dead"]["status"] == "RESTARTED"
    _kill_worker()
    clock["now"] = 1181.0
    r4 = monitor(supervisor, monkeypatch, [], targets)
    assert r4["test_dead"]["status"] == "RESTART_BACKOFF"
    assert r4["test_dead"]["consecutive_crash_restarts"] == 2
    assert supervisor.subprocess.Popen.call_count == 2

    # Crashes 3..5: 240s and 480s backoff, then fail-closed quarantine on the 5th quick crash
    schedule = [(1302.0, 1362.0), (1603.0, 1663.0), (2144.0, 2204.0)]
    for idx, (spawn_t, die_t) in enumerate(schedule, start=3):
        clock["now"] = spawn_t
        rn = monitor(supervisor, monkeypatch, [], targets)
        assert rn["test_dead"]["status"] == "RESTARTED"
        _kill_worker()
        clock["now"] = die_t
        rd = monitor(supervisor, monkeypatch, [], targets)
        if idx < 5:
            assert rd["test_dead"]["status"] == "RESTART_BACKOFF"
            assert rd["test_dead"]["consecutive_crash_restarts"] == idx
        else:
            assert rd["test_dead"]["status"] == "RESTART_QUARANTINED"
            assert rd["test_dead"]["consecutive_crash_restarts"] == 5
            assert rd["test_dead"]["last_exit"]["exit_code"] == 101
    assert supervisor.subprocess.Popen.call_count == 5

    # Quarantine persists: no respawn attempt even much later (fail-closed, no silent churn)
    clock["now"] = 99999.0
    r_final = monitor(supervisor, monkeypatch, [], targets)
    assert r_final["test_dead"]["status"] == "RESTART_QUARANTINED"
    assert supervisor.subprocess.Popen.call_count == 5


# ---------------------------------------------------------------------------
# PKG162-QUARANTINE (Astra finding 2026-12-29): quarantined targets are HARD-excluded
# from every selection / respawn / spawn plan -- never merely sorted last.
# ---------------------------------------------------------------------------


def test_pkg162_quarantined_target_never_selected_even_when_slots_cover_all_items(supervisor):
    """Negative test for the exact Astra finding: with slots >= len(items) the old
    rotator returned the full pool unfiltered and re-scheduled the quarantined
    target immediately. The hard filter must hold in EVERY slots regime."""
    supervisor.reset_worker_watchdog_state()
    pool = {
        "analysis_a": command("analysis_a"),
        "model_specs_quarantine": command("model_specs_quarantine"),
        "analysis_b": command("analysis_b"),
    }
    supervisor._WORKER_RESTART_FAILURES["model_specs_quarantine"] = (
        supervisor.WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
    )
    # slots >= len(items): quarantined target must NOT be accepted
    selected = supervisor._rotate_non_fuzz_pool_items(pool, max_slots=10, now_ts=1000.0)
    assert [t for t, _cmd in selected] == ["analysis_a", "analysis_b"]
    # bounded slots: still excluded (never merely sorted last)
    selected_bounded = supervisor._rotate_non_fuzz_pool_items(pool, max_slots=1, now_ts=1000.0)
    assert "model_specs_quarantine" not in {t for t, _cmd in selected_bounded}
    # slots == 0: empty selection, never the quarantined item
    assert supervisor._rotate_non_fuzz_pool_items(pool, max_slots=0, now_ts=1000.0) == []
    # crash-loop quarantine is an equally hard exclusion (shared predicate)
    supervisor._WORKER_RESTART_FAILURES.pop("model_specs_quarantine", None)
    supervisor._WORKER_CRASH_RESTARTS["model_specs_quarantine"] = (
        supervisor.WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
    )
    selected_crash = supervisor._rotate_non_fuzz_pool_items(pool, max_slots=10, now_ts=1000.0)
    assert "model_specs_quarantine" not in {t for t, _cmd in selected_crash}
    supervisor.reset_worker_watchdog_state()


def test_pkg162_quarantined_target_hard_excluded_from_scored_fuzz_rotation(supervisor, tmp_path):
    """The scored fuzz rotation (Spawnplanung) never admits a quarantined target
    either -- not even with a window covering the whole pool."""
    supervisor.reset_worker_watchdog_state()
    pool = {
        "cetus_clmm": command("cetus_clmm"),
        "navi_prime": command("navi_prime"),
    }
    supervisor._WORKER_CRASH_RESTARTS["navi_prime"] = (
        supervisor.WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
    )
    active_slice, meta = supervisor.rank_and_rotate_movy_targets(
        dict(pool),
        ipc_dir=str(tmp_path),
        max_workers=8,  # window >= pool size
        state_path=str(tmp_path / "movy_rotation_state.json"),
        now_ts=1000.0,
    )
    assert {t for t, _cmd in active_slice} == {"cetus_clmm"}
    assert "navi_prime" not in meta["active_targets"]
    supervisor.reset_worker_watchdog_state()


def test_pkg162_quarantined_respawn_never_spawned(supervisor, monkeypatch):
    """Respawn negative: a pre-quarantined target must never reach Popen in a
    monitor pass; the honest RESTART_QUARANTINED status is reported instead."""
    supervisor.reset_worker_watchdog_state()
    clock = {"now": 5000.0}
    monkeypatch.setattr(supervisor.time, "time", lambda: clock["now"])
    spawn_calls = []
    monkeypatch.setattr(
        supervisor.subprocess,
        "Popen",
        Mock(side_effect=lambda *a, **k: spawn_calls.append(a) or SimpleNamespace(pid=99001)),
    )
    supervisor._WORKER_RESTART_FAILURES["test_dead"] = (
        supervisor.WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
    )
    targets = {"test_dead": command("test_dead")}
    for now in (5000.0, 99999.0):
        clock["now"] = now
        result = monitor(supervisor, monkeypatch, [], targets)
        assert result["test_dead"]["status"] == "RESTART_QUARANTINED"
        assert result["test_dead"]["consecutive_spawn_failures"] == 5
        assert spawn_calls == []  # no spawn attempt at any point in time
    supervisor.reset_worker_watchdog_state()


def test_pkg162_sui_prover_hard_excludes_quarantine_model_spec_dirs(supervisor, monkeypatch, tmp_path):
    """Only real target-bound spec packages reach the sui-prover; a quarantine /
    generated model-spec package is excluded BEFORE any resolve/spawn work with a
    typed QUARANTINE_EXCLUDED skip result."""
    quar_dir = tmp_path / "model_specs_quarantine" / "gen_pkg"
    quar_dir.mkdir(parents=True)
    (quar_dir / "Move.toml").write_text("[package]\nname = \"gen_pkg\"\n", encoding="utf-8")
    (quar_dir / "sources").mkdir()
    (quar_dir / "sources" / "gen.move").write_text(
        "// SHADOW_MODEL_SPEC generated\nmodule gen_pkg::gen {}\n", encoding="utf-8"
    )

    def fake_find_tool_bin(name, win_rel=None):
        return str(tmp_path / "sui-prover") if name == "sui-prover" else None

    monkeypatch.setattr(supervisor, "_find_tool_bin", fake_find_tool_bin)

    def forbidden_run(*args, **kwargs):
        raise AssertionError(f"sui-prover must never run for quarantine input: {args}")

    monkeypatch.setattr(supervisor.subprocess, "run", forbidden_run)

    # path-based exclusion (model_specs_quarantine directory)
    res = supervisor.forward_movy_candidates_to_orthogonal_frameworks(
        str(quar_dir), run_cli=True, skip_kuzu_ingest=True
    )
    assert res["sui_prover"]["status"] == "QUARANTINE_EXCLUDED"
    assert res["sui_prover"]["executed"] is False
    assert res["sui_prover"]["binary_present"] is True

    # marker-based exclusion (clean dir name, generated model-spec content)
    marker_dir = tmp_path / "clean_pkg"
    marker_dir.mkdir()
    (marker_dir / "Move.toml").write_text("[package]\nname = \"clean_pkg\"\n", encoding="utf-8")
    (marker_dir / "sources").mkdir()
    (marker_dir / "sources" / "bound.move").write_text(
        "// MODEL_SPEC_BOUND_TO_TARGET_DIGEST deadbeef\nmodule clean_pkg::bound {}\n",
        encoding="utf-8",
    )
    res2 = supervisor.forward_movy_candidates_to_orthogonal_frameworks(
        str(marker_dir), run_cli=True, skip_kuzu_ingest=True
    )
    assert res2["sui_prover"]["status"] == "QUARANTINE_EXCLUDED"
    assert res2["sui_prover"]["executed"] is False


def test_long_lived_worker_exit_allows_immediate_respawn_with_exit_telemetry(supervisor, monkeypatch):
    """A worker that ran longer than WORKER_CRASH_LOOP_SECS and then exited is respawned
    immediately (no crash-loop penalty) while its exit code is reported honestly."""
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor.time, "time", lambda: 5000.0)
    cmd = command("test_dead")
    child = Mock()
    child.poll.return_value = 3
    supervisor._STARTED_WORKER_CHILDREN[99001] = child
    supervisor._WORKER_CHILD_TARGETS[99001] = "test_dead"
    supervisor._WORKER_START_TS[99001] = 1400.0  # ran 3600s before exiting with code 3

    result = monitor(supervisor, monkeypatch, [], {"test_dead": cmd})
    assert result["test_dead"]["status"] == "RESTARTED"
    assert result["test_dead"]["last_exit"]["exit_code"] == 3
    assert result["test_dead"]["last_exit"]["runtime_secs"] == 3600.0
    assert supervisor._WORKER_CRASH_RESTARTS == {}
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL == {}
    assert supervisor.subprocess.Popen.call_count == 1
    assert supervisor._WORKER_CHILD_TARGETS[99001] == "test_dead"


def test_missing_racer_script_is_reported_not_silently_dropped(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    result = monitor(supervisor, monkeypatch, [], {"test_dead": command("test_dead")})
    assert result["real_dual_solver_smt_racer"]["status"] == "RACER_SCRIPT_MISSING"
    assert result["real_dual_solver_smt_racer"]["script"] == supervisor.SOLVER_RACER_PY
    assert result["test_dead"]["status"] == "RESTARTED"
    supervisor.subprocess.Popen.assert_called_once()


def test_smt_racer_spawn_failure_is_fail_closed_with_backoff(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(
        supervisor.os.path,
        "exists",
        lambda p: p == "/usr/local/bin/movy" or p == supervisor.SOLVER_RACER_PY,
    )

    def popen_side_effect(argv, *args, **kwargs):
        if isinstance(argv, (list, tuple)) and any(str(a) == supervisor.SOLVER_RACER_PY for a in argv):
            raise OSError("cannot allocate memory for racer child")
        return SimpleNamespace(pid=99005)

    monkeypatch.setattr(supervisor.subprocess, "Popen", Mock(side_effect=popen_side_effect))
    result = monitor(supervisor, monkeypatch, [], {"test_dead": command("test_dead")})
    racer = result["real_dual_solver_smt_racer"]
    assert racer["status"] == "RACER_RESTART_FAILED"
    assert "cannot allocate memory" in racer["error"]
    assert racer["consecutive_spawn_failures"] == 1
    # The monitor pass survives the racer spawn failure and still restarts the Movy worker
    assert result["test_dead"]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 2

    # Immediate second pass: racer respawn is backed off; the running worker is untouched
    result2 = monitor(
        supervisor, monkeypatch, [ps_row(99005, command("test_dead"))], {"test_dead": command("test_dead")}
    )
    assert result2["real_dual_solver_smt_racer"]["status"] == "RACER_RESTART_BACKOFF"
    assert result2["test_dead"]["status"] == "RUNNING"
    assert supervisor.subprocess.Popen.call_count == 2
    assert supervisor._WORKER_RESTART_FAILURES["real_dual_solver_smt_racer"] == 1


def test_smt_racer_restart_registers_child_for_reap_and_exit_telemetry(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(
        supervisor.os.path,
        "exists",
        lambda p: p == "/usr/local/bin/movy" or p == supervisor.SOLVER_RACER_PY,
    )
    monkeypatch.setattr(supervisor.subprocess, "Popen", Mock(return_value=SimpleNamespace(pid=99077)))
    monkeypatch.setattr(supervisor.time, "time", lambda: 2000.0)
    result = monitor(supervisor, monkeypatch, [], {})
    assert result["real_dual_solver_smt_racer"]["status"] == "RESTARTED"
    assert result["real_dual_solver_smt_racer"]["pid"] == 99077
    assert 99077 in supervisor._STARTED_WORKER_CHILDREN
    assert supervisor._WORKER_CHILD_TARGETS[99077] == "real_dual_solver_smt_racer"
    assert supervisor._WORKER_START_TS[99077] == 2000.0

    # Racer exits cleanly 50s later: honest exit telemetry, no crash-loop backoff state
    monkeypatch.setattr(supervisor.time, "time", lambda: 2050.0)
    racer_child = Mock()
    racer_child.poll.return_value = 0
    supervisor._STARTED_WORKER_CHILDREN[99077] = racer_child
    assert supervisor._reap_started_worker_children() == {99077: 0}
    assert supervisor._WORKER_LAST_EXIT["real_dual_solver_smt_racer"]["exit_code"] == 0
    assert supervisor._WORKER_CRASH_RESTARTS == {}
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL == {}


def test_rotation_stop_is_not_counted_as_spontaneous_crash(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor.time, "time", lambda: 1050.0)

    def fake_kill(_pid, sig):
        if sig == 0:
            raise ProcessLookupError()

    monkeypatch.setattr(supervisor.os, "kill", fake_kill)
    for offset in range(5):
        pid = 4400 + offset
        child = Mock()
        child.poll.side_effect = [None, -15]
        supervisor._STARTED_WORKER_CHILDREN[pid] = child
        supervisor._WORKER_CHILD_TARGETS[pid] = "rotation_target"
        supervisor._WORKER_START_TS[pid] = 1000.0
        assert supervisor._gracefully_recycle_worker(pid, "rotation_target", "rotation_slice=60s") is True
        assert supervisor._WORKER_LAST_EXIT["rotation_target"]["planned_stop_reason"] == "rotation_slice=60s"

    assert supervisor._WORKER_CRASH_RESTARTS == {}
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL == {}
    assert supervisor._STARTED_WORKER_CHILDREN == {}


def test_exit_runtime_is_bound_to_pid_not_replacement_target(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor.time, "time", lambda: 5000.0)
    supervisor._WORKER_CHILD_TARGETS[99001] = "test_dead"
    supervisor._WORKER_START_TS[99001] = 1400.0
    supervisor._WORKER_START_TS[99002] = 4990.0

    supervisor._record_worker_child_exit(99001, 3)

    last = supervisor._WORKER_LAST_EXIT["test_dead"]
    assert last["runtime_secs"] == 3600.0
    assert supervisor._WORKER_CRASH_RESTARTS == {}
    assert supervisor._WORKER_START_TS[99002] == 4990.0


def test_preexisting_exit_before_rotation_is_not_relabelled_as_planned(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor.time, "time", lambda: 1070.0)
    child = Mock()
    child.poll.return_value = 101
    supervisor._STARTED_WORKER_CHILDREN[4499] = child
    supervisor._WORKER_CHILD_TARGETS[4499] = "rotation_target"
    supervisor._WORKER_START_TS[4499] = 1000.0
    kill = Mock()
    monkeypatch.setattr(supervisor.os, "kill", kill)

    assert supervisor._gracefully_recycle_worker(4499, "rotation_target", "rotation_slice=60s") is True

    kill.assert_not_called()
    last = supervisor._WORKER_LAST_EXIT["rotation_target"]
    assert last["exit_code"] == 101
    assert last["planned_stop_reason"] is None
    assert supervisor._WORKER_CRASH_RESTARTS["rotation_target"] == 1
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL["rotation_target"] == 1130.0


def test_smt_racer_crash_loop_quarantine_blocks_respawn(supervisor, monkeypatch):
    supervisor.reset_worker_watchdog_state()
    racer_key = "real_dual_solver_smt_racer"
    supervisor._WORKER_CRASH_RESTARTS[racer_key] = 5
    supervisor._WORKER_LAST_EXIT[racer_key] = {"exit_code": 101, "runtime_secs": 10.0}
    monkeypatch.setattr(
        supervisor.os.path,
        "exists",
        lambda p: p == "/usr/local/bin/movy" or p == supervisor.SOLVER_RACER_PY,
    )
    popen = Mock()
    monkeypatch.setattr(supervisor.subprocess, "Popen", popen)

    result = monitor(supervisor, monkeypatch, [], {})

    racer = result[racer_key]
    assert racer["status"] == "RACER_RESTART_QUARANTINED"
    assert racer["consecutive_crash_restarts"] == 5
    assert racer["last_exit"]["exit_code"] == 101
    popen.assert_not_called()


# --- PKG-148: azure_heavy_verifier (VM2) non-fuzz Movy fleet across all 9 subcommands ---

_AZURE_TEST_TX_DIGEST = "7k2dVbI4YmLcRMTs9gqEnfWjGUZaAQoyicvhrNKSXdM"


def _movy_fuzz_input_payload(slot: int = 1) -> dict:
    """Strict replay-seed schema: movy/src/sui/replay.rs -> read_value<MoveFuzzInput>."""
    return {
        "sequence": {
            "inputs": [{"U64": 7}],
            "commands": [
                {
                    "Call": {
                        "module_id": "0x2",
                        "module_name": "coin",
                        "function": "split",
                        "type_arguments": [],
                        "arguments": [{"Input": 0}],
                    }
                }
            ],
        },
        "outcome": None,
        "magic_number_pool": {},
        "flash": None,
        "display": f"supervision-test-slot-{slot}",
    }


def _write_movy_fuzz_input(path: Path, slot: int = 1) -> None:
    path.write_text(json.dumps(_movy_fuzz_input_payload(slot)), encoding="utf-8")


def _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path: Path) -> Path:
    """Materialize REAL non-fuzz prerequisites (seeds, verified env.bin snapshot, local Move
    package with built bytecode modules) so the azure fleet resolves provably correct commands."""
    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "movy_runs"
    targets_dir = tmp_path / "move_targets"
    seeds_dir = ipc_dir / "seeds"
    seeds_dir.mkdir(parents=True)
    runs_dir.mkdir(parents=True)
    import builtins

    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    for slot in (1, 2):
        _write_movy_fuzz_input(seeds_dir / f"seed_{slot}.bin", slot)
    snapshot_dir = tmp_path / "hydrated_master_snapshot"
    snapshot_dir.mkdir()
    (snapshot_dir / "env.bin").write_bytes(b"E" * 131072)  # > 64 KiB verified CachedSnapshot
    pkg_dir = targets_dir / "suilend"
    (pkg_dir / "bytecode_modules").mkdir(parents=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "suilend"\n', encoding="utf-8")
    (pkg_dir / "bytecode_modules" / "suilend.mv").write_bytes(b"\x00mv")
    monkeypatch.setattr(supervisor, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(supervisor, "PARALLAX_RPC", "http://127.0.0.1:9002")
    monkeypatch.setattr(supervisor, "resolve_move_targets_dir", lambda: str(targets_dir))
    monkeypatch.setattr(
        supervisor, "resolve_movy_trace_tx_digest", lambda ipc_dir=None: _AZURE_TEST_TX_DIGEST
    )
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    return pkg_dir


def test_azure_heavy_non_fuzz_pool_covers_nine_subcommands_with_verified_cli_contract(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 contract: azure_heavy_verifier runs 0x `movy sui fuzz` while ALL 9 non-fuzz
    subcommands are scheduled with real prerequisites and Movy-v0.0.4-verified flags."""
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    cmds = supervisor.build_azure_heavy_non_fuzz_movy_commands()
    assert cmds, "azure non-fuzz pool must not be empty"
    subs = {supervisor._movy_cli_subcommand(shlex.split(c)) for c in cmds.values()}
    assert subs == {
        "replay-seed", "static-analysis", "trace-tx", "fuzz-one", "test", "build-deploy", "analysis",
    }
    for name, cmd in cmds.items():
        assert " sui fuzz " not in f" {cmd} ", name
    assert any(" sui fuzz-one " in f" {c} " for c in cmds.values())
    # Deduplicated fleet: no duplicate command texts, two distinct replay-seed slots
    assert len(set(cmds.values())) == len(cmds)
    replay_cmds = [c for c in cmds.values() if " sui replay-seed " in f" {c} "]
    assert len(replay_cmds) == 2 and len(set(replay_cmds)) == 2
    for cmd in replay_cmds:
        argv = shlex.split(cmd)
        seed_val = argv[argv.index("--seed") + 1]
        env_val = argv[argv.index("--env") + 1]
        assert Path(seed_val).is_file() and Path(seed_val).stat().st_size > 0
        assert Path(env_val).is_file() and Path(env_val).stat().st_size > 65536
        assert argv[argv.index("--checkpoint") + 1] == str(supervisor.MAINNET_LATEST_CHECKPOINT)
        assert argv[argv.index("--epoch") + 1] == str(supervisor.MAINNET_LATEST_EPOCH)
        assert argv[argv.index("--epoch-ms") + 1] == str(supervisor.MAINNET_LATEST_EPOCH_MS)
        assert "-r" not in argv  # replay-seed has no rpc flag
    # static-analysis keeps the proven gRPC :9002 form (gRPC-only fork, no --graphql-deployment)
    sa = next(c for c in cmds.values() if " sui static-analysis " in f" {c} ")
    assert "-r http://127.0.0.1:9002" in sa
    # trace-tx uses the resolved REAL digest, never the fabricated legacy default
    tx_argv = shlex.split(next(c for c in cmds.values() if " sui trace-tx " in f" {c} "))
    assert tx_argv[tx_argv.index("--tx") + 1] == _AZURE_TEST_TX_DIGEST
    assert "DnftpcPEwokNyfPytMAJWmG4BmCwSrQXSkZ4Dt5bhAUF" not in " ".join(tx_argv)
    assert "-r" not in tx_argv
    # fuzz-one: deterministic u64 rng seed (NOT a file path), Pyth price package + objects
    f1_argv = shlex.split(next(c for c in cmds.values() if " sui fuzz-one " in f" {c} "))
    assert f1_argv[f1_argv.index("--seed") + 1].isdigit()
    assert "-r http://127.0.0.1:9002" in " ".join(f1_argv)
    objs = f1_argv[f1_argv.index("--objects") + 1].split(",")
    assert supervisor.PYTH_SUI_USD_PRICE_INFO in objs and supervisor.CLOCK_OBJECT_ID in objs
    onchains = f1_argv[f1_argv.index("--onchains") + 1].split(",")
    assert supervisor.PYTH_PRICE_PACKAGE_ID in onchains
    assert "--pyth-vaa-prefix" not in f1_argv
    # sui test: --machine-output (always exits 0) against a real local package
    tst_argv = shlex.split(next(c for c in cmds.values() if " sui test " in f" {c} "))
    l_val = tst_argv[tst_argv.index("-l") + 1]
    assert (Path(l_val) / "Move.toml").is_file()
    assert tst_argv[tst_argv.index("--machine-output") + 1].endswith("test_report.json")
    assert "--unpublished-dependencies" in tst_argv
    assert "--lcov" in tst_argv and "--install-dir" in tst_argv
    # build-deploy: SuiBuildDeployArgs has NO rpc flag (verified in crates/movy/src/sui/deploy.rs)
    bd_argv = shlex.split(next(c for c in cmds.values() if " sui build-deploy " in f" {c} "))
    assert "-r" not in bd_argv
    assert bd_argv[bd_argv.index("--checkpoint") + 1] == str(supervisor.MAINNET_LATEST_CHECKPOINT)
    assert "--unpublished-dependencies" in bd_argv
    assert "--lcov" in bd_argv
    # analysis graph dumps: --modules pattern matches real .mv bytecode files
    for sub in ("call-graph", "type-graph"):
        cg_argv = shlex.split(next(c for c in cmds.values() if f" analysis {sub} " in f" {c} "))
        pattern = cg_argv[cg_argv.index("--modules") + 1]
        assert glob.glob(pattern), pattern
        out_val = cg_argv[cg_argv.index("--output") + 1]
        assert Path(out_val).parent == Path(supervisor.MOVY_RUNS) / "movy_analysis"
    # export-repo-info: fresh timestamped per-package DB inside the PKG-145 discovery dir
    eri_argv = shlex.split(next(c for c in cmds.values() if " export-repo-info " in f" {c} "))
    pkg_val = eri_argv[eri_argv.index("--package") + 1]
    assert (Path(pkg_val) / "Move.toml").is_file()
    db_url = eri_argv[eri_argv.index("--database-url") + 1]
    assert db_url.startswith("sqlite://") and db_url.endswith("?mode=rwc")
    db_path = Path(db_url[len("sqlite://"):].split("?")[0])
    assert db_path.parent == Path(supervisor.BASE_DIR) / "data" / "memory" / "movy_analysis"
    assert re.fullmatch(r"suilend_\d{8}T\d{6}Z\.sqlite3", db_path.name)


def test_azure_heavy_filtered_fuzz_one_uses_function_package_and_verified_seed(
    supervisor, monkeypatch, tmp_path: Path
):
    """A function filter must not hydrate unrelated Pyth objects or select zero targets."""
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    monkeypatch.setenv("SHADOW_MOVY_INCLUDE_FUNCTIONS", "0x1::u64::sqrt")

    cmds = supervisor.build_azure_heavy_non_fuzz_movy_commands()
    argv = shlex.split(next(c for c in cmds.values() if " sui fuzz-one " in f" {c} "))

    assert argv[argv.index("--onchains") + 1] == "0x1"
    assert argv[argv.index("--include-functions") + 1] == "0x1::u64::sqrt"
    assert argv[argv.index("--seed") + 1] == "1"
    assert "--objects" not in argv


def test_azure_heavy_local_target_override_selects_real_source_package(
    supervisor, monkeypatch, tmp_path: Path
):
    pkg_dir = _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    source_pkg = pkg_dir.parent / "scallop_protocol"
    source_pkg.mkdir()
    (source_pkg / "bytecode_modules").mkdir()
    (source_pkg / "Move.toml").write_text((pkg_dir / "Move.toml").read_text(encoding="utf-8"), encoding="utf-8")
    for module in (pkg_dir / "bytecode_modules").glob("*.mv"):
        (source_pkg / "bytecode_modules" / module.name).write_bytes(module.read_bytes())
    monkeypatch.setenv("SHADOW_MOVY_LOCAL_TARGET", "scallop_protocol")

    cmds = supervisor.build_azure_heavy_non_fuzz_movy_commands()
    argv = shlex.split(next(c for c in cmds.values() if " sui test " in f" {c} "))

    assert Path(argv[argv.index("-l") + 1]) == source_pkg


def test_azure_heavy_verifier_monitor_activates_full_non_fuzz_fleet(supervisor, monkeypatch, tmp_path: Path):
    """PKG-161 owner update (2026-12-28): azure_heavy_verifier (VM2) runs 0x Movy
    processes of ANY subcommand -- the full 10-subcommand fleet moved to VM1
    (gcp_primary_multirole). The monitor reports the honest movy-zero plan and never
    spawns. Counter-case: on every OTHER role the same FULL deduplicated non-fuzz
    fleet stays activatable via MOVY_FUZZ_PROCS=0 (real-input prerequisite gates,
    cold starts bounded by the documented SHADOW_MOVY_COLD_SPAWNS_PER_PASS knob)."""
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setenv("SHADOW_NODE_ROLE", "azure_heavy_verifier")
    monkeypatch.delenv("SHADOW_HEAVY_NON_FUZZ_MOVY_SLOTS", raising=False)
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 12)
    snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n"
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=snapshot))
    result = supervisor.check_and_monitor_processes()
    assert result["_node_role"] == "azure_heavy_verifier"
    fleet = result["_movy_fleet"]
    assert fleet["movy_worker_count"] == 0
    assert fleet["movy_worker_plan"] == []
    assert fleet["role_scope"] == "movy_zero:azure_heavy_verifier"
    supervisor.subprocess.Popen.assert_not_called()

    # Counter-case: on a non-azure_heavy_verifier role, MOVY_FUZZ_PROCS=0 keeps the
    # BOUNDED non-fuzz cycle (static-analysis / replay-seed / trace-tx with
    # real-input prerequisite gates); the extended subcommands (test, build-deploy,
    # fuzz-one, analysis graphs) are VM1-only by role separation.
    supervisor.reset_worker_watchdog_state()
    supervisor.subprocess.Popen.reset_mock()
    monkeypatch.setenv("SHADOW_NODE_ROLE", "gcp_primary_multirole")
    monkeypatch.setenv("MOVY_FUZZ_PROCS", "0")
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "12")
    result2 = supervisor.check_and_monitor_processes()
    fleet2 = result2["_non_fuzz_fleet"]
    assert set(fleet2["subcommands"]) <= {"replay-seed", "static-analysis", "trace-tx"}
    assert fleet2["pool_size"] >= 1
    spawned = [call.args[0] for call in supervisor.subprocess.Popen.call_args_list]
    assert 0 < len(spawned) <= 12
    for argv in spawned:
        sub = supervisor._movy_cli_subcommand(argv)
        assert sub in {"replay-seed", "static-analysis", "trace-tx"}
        assert "--time-limit" not in argv  # one-shot workers, cooldown-managed
    for target in fleet2["targets"]:
        assert result2[target]["status"] in {"RESTARTED", "STAGGERED_COLD_START", "PREREQ_MISSING", "ONESHOT_COOLDOWN"}


def test_replay_seed_workers_are_omitted_until_real_env_snapshot_exists(supervisor, monkeypatch, tmp_path: Path):
    """Without a verified env.bin the fleet honestly omits replay-seed instead of scheduling a
    worker that crash-loops into quarantine (the pre-PKG-148 VM2 failure mode: exit 101 after
    ~14s because /srv/shadow/prod/hydrated_master_snapshot/env.bin did not exist)."""
    ipc_dir = tmp_path / "ipc"
    (ipc_dir / "seeds").mkdir(parents=True)
    (tmp_path / "movy_runs").mkdir()
    import builtins

    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    for slot in (1, 2):
        _write_movy_fuzz_input(ipc_dir / "seeds" / f"seed_{slot}.bin", slot)
    monkeypatch.setattr(supervisor, "BASE_DIR", str(tmp_path))
    # VM2 host isolation: a REAL /srv/shadow/prod/hydrated_master_snapshot/env.bin
    # (or /dev/shm snapshot) on the VM would satisfy the resolver and break the
    # "honestly omitted without a verified snapshot" contract. Point both module
    # level snapshot dirs at empty tmp locations so the absence is deterministic.
    monkeypatch.setattr(supervisor, "DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR", str(tmp_path / "no_snapshot"))
    monkeypatch.setattr(supervisor, "DEFAULT_SHM_SNAPSHOT_DIR", str(tmp_path / "no_shm_snapshot"))
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(tmp_path / "movy_runs"))
    monkeypatch.setattr(supervisor, "DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR", str(tmp_path / "missing_hydrated"))
    monkeypatch.setattr(supervisor, "DEFAULT_SHM_SNAPSHOT_DIR", str(tmp_path / "missing_shm_hydrated"))
    monkeypatch.setattr(supervisor, "SHM_SHADOW_DIR", str(tmp_path / "missing_shm_shadow"))
    monkeypatch.setattr(supervisor, "resolve_movy_trace_tx_digest", lambda ipc_dir=None: None)
    cmds = supervisor.build_multi_role_movy_commands(include_extended_roles=True)
    assert all(" sui replay-seed " not in f" {c} " for c in cmds.values())
    assert "sui_replay_seed" not in cmds
    assert "treetracer_concolic_slot1" not in cmds and "treetracer_concolic_slot2" not in cmds
    # Once a verified snapshot exists, both slots come back (ext's sui_replay_seed is deduped
    # into treetracer slot 1 instead of double-scheduling the same worker).
    snapshot_dir = tmp_path / "hydrated_master_snapshot"
    snapshot_dir.mkdir()
    (snapshot_dir / "env.bin").write_bytes(b"E" * 131072)
    cmds2 = supervisor.build_multi_role_movy_commands(include_extended_roles=True)
    replay = [c for c in cmds2.values() if " sui replay-seed " in f" {c} "]
    assert len(replay) == 2
    assert {"treetracer_concolic_slot1", "treetracer_concolic_slot2"} <= set(cmds2)


def test_oneshot_cooldown_and_prereq_missing_are_honest_no_churn(supervisor, monkeypatch, tmp_path: Path):
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setenv("SHADOW_NON_FUZZ_FAST_COOLDOWN_SECS", "300")
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    seed_path = (Path(supervisor.SHM_IPC) / "seeds" / "seed_1.bin").as_posix()
    env_path = (Path(supervisor.BASE_DIR) / "hydrated_master_snapshot" / "env.bin").as_posix()
    replay_cmd = (
        f"/usr/local/bin/movy sui replay-seed --seed {seed_path} --env {env_path} "
        f"--checkpoint 341905794 --epoch 1302 --epoch-ms 1793923544619 --trace"
    )
    stale_env = (tmp_path / "missing_env.bin").as_posix()
    targets = {
        "treetracer_concolic_slot1": replay_cmd,
        "treetracer_dead": replay_cmd.replace(env_path, stale_env),
    }
    # 1. Missing env snapshot -> honest PREREQ_MISSING: no spawn, no crash-loop counters
    r1 = monitor(supervisor, monkeypatch, [], targets)
    assert r1["treetracer_dead"]["status"] == "PREREQ_MISSING"
    assert stale_env in r1["treetracer_dead"]["missing_prereqs"]
    assert r1["treetracer_concolic_slot1"]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 1
    assert supervisor._WORKER_CRASH_RESTARTS == {}
    assert supervisor._WORKER_RESTART_FAILURES == {}
    # 2. Fresh one-shot success -> ONESHOT_COOLDOWN skips the respawn (no churn)
    supervisor.subprocess.Popen.reset_mock()
    now = supervisor.time.time()
    monkeypatch.setattr(
        supervisor, "_load_oneshot_state",
        lambda: {"treetracer_concolic_slot1": {"last_success_ts": now - 60}},
    )
    r2 = monitor(supervisor, monkeypatch, [], targets)
    assert r2["treetracer_concolic_slot1"]["status"] == "ONESHOT_COOLDOWN"
    assert r2["treetracer_concolic_slot1"]["retry_after_secs"] > 0
    assert r2["treetracer_dead"]["status"] == "PREREQ_MISSING"
    assert supervisor.subprocess.Popen.call_count == 0
    # 3. Cooldown elapsed -> exactly one respawn
    monkeypatch.setattr(
        supervisor, "_load_oneshot_state",
        lambda: {"treetracer_concolic_slot1": {"last_success_ts": now - 301}},
    )
    r3 = monitor(supervisor, monkeypatch, [], targets)
    assert r3["treetracer_concolic_slot1"]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 1


def test_running_replay_seed_and_fuzz_one_workers_match_by_anchor_without_output_dir(
    supervisor, monkeypatch, tmp_path: Path
):
    """replay-seed/fuzz-one have no -o flag; a RUNNING worker must be matched via subcommand +
    value anchors so the supervisor never stacks duplicate spawns every 60s pass."""
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    seed_path = (Path(supervisor.SHM_IPC) / "seeds" / "seed_1.bin").as_posix()
    env_path = (Path(supervisor.BASE_DIR) / "hydrated_master_snapshot" / "env.bin").as_posix()
    replay_cmd = (
        f"/usr/local/bin/movy sui replay-seed --seed {seed_path} --env {env_path} "
        f"--checkpoint 341905794 --epoch 1302 --epoch-ms 1793923544619 --trace"
    )
    fuzz_one_cmd = (
        "/usr/local/bin/movy sui fuzz-one -r http://127.0.0.1:9002 "
        "--checkpoint 341905794 --onchains 0xabc --seed 7 --trace"
    )
    targets = {"treetracer_concolic_slot1": replay_cmd, "movy_fuzz_one_worker": fuzz_one_cmd}
    rows = [ps_row(7701, replay_cmd), ps_row(7702, fuzz_one_cmd)]
    r1 = monitor(supervisor, monkeypatch, rows, targets)
    assert r1["treetracer_concolic_slot1"] == {
        "pid": 7701, "cpu": 97.2, "mem": 0.7, "etime": "02:14:03", "status": "RUNNING",
    }
    assert r1["movy_fuzz_one_worker"]["pid"] == 7702
    assert supervisor.subprocess.Popen.call_count == 0
    # build-deploy is a recognized native Movy worker process
    bd_row = ps_row(7703, "/usr/local/bin/movy sui build-deploy --checkpoint 341905794 -l /srv/x --lcov /tmp/y")
    assert 7703 in supervisor._native_movy_processes([bd_row])
    # Once the workers are gone they respawn exactly once
    r2 = monitor(supervisor, monkeypatch, [], targets)
    assert r2["treetracer_concolic_slot1"]["status"] == "RESTARTED"
    # PKG-160-P0A cold-spawn stagger: only ONE cold start per pass; the second
    # missing worker is honestly deferred (STAGGERED_COLD_START) and starts on
    # the next pass -- never a duplicate-spawn herd.
    assert r2["movy_fuzz_one_worker"]["status"] == "STAGGERED_COLD_START"
    assert supervisor.subprocess.Popen.call_count == 1
    # (the ps snapshot stays empty, so the previously restarted slot is re-seen as
    # missing and consumes the next pass budget first; the documented operator
    # knob raises it so the deferred worker starts in the very next pass)
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "2")
    r3 = monitor(supervisor, monkeypatch, [], targets)
    assert r3["movy_fuzz_one_worker"]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 3


def test_oneshot_success_records_cooldown_state_file(supervisor, monkeypatch, tmp_path: Path):
    import builtins
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    supervisor.reset_worker_watchdog_state()
    supervisor._WORKER_CHILD_TARGETS[4242] = "movy_static_analysis"
    supervisor._WORKER_START_TS[4242] = 4900.0
    supervisor._WORKER_ONESHOT_TARGETS.add("movy_static_analysis")
    monkeypatch.setattr(supervisor.time, "time", lambda: 5000.0)
    supervisor._record_worker_child_exit(4242, 0)
    state = json.loads((ipc_dir / "movy_oneshot_state.json").read_text(encoding="utf-8"))
    assert state["movy_static_analysis"]["last_success_ts"] == 5000.0
    assert supervisor._WORKER_CRASH_RESTARTS == {}
    assert supervisor._WORKER_RESTART_BACKOFF_UNTIL == {}


def test_trace_tx_digest_resolution_real_fetch_cache_and_honest_absence(supervisor, monkeypatch, tmp_path: Path):
    import builtins
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    monkeypatch.delenv("SHADOW_MOVY_TRACE_TX", raising=False)
    monkeypatch.delenv("SHADOW_MOVY_TRACE_TX_TTL_SECS", raising=False)
    real_digest = "5JsttzR2tLfvQvc6P7cE5cHWCkQzk4YEjMFArKDHcvdU"
    assert supervisor._TRACE_TX_DIGEST_RE.fullmatch(real_digest)
    fetch_calls = []
    monkeypatch.setattr(
        supervisor, "_fetch_latest_mainnet_tx_digest_via_graphql",
        lambda timeout_s=8.0: (fetch_calls.append(1), real_digest)[1],
    )
    # 1. Operator override wins without any fetch
    monkeypatch.setenv("SHADOW_MOVY_TRACE_TX", real_digest)
    assert supervisor.resolve_movy_trace_tx_digest() == real_digest
    assert fetch_calls == []
    # 2. An invalid override falls through to a live fetch which is cached
    monkeypatch.setenv("SHADOW_MOVY_TRACE_TX", "not-a-real-digest!!")
    assert supervisor.resolve_movy_trace_tx_digest() == real_digest
    assert len(fetch_calls) == 1
    cache = json.loads((ipc_dir / "movy_trace_tx_digest_cache.json").read_text(encoding="utf-8"))
    assert cache["digest"] == real_digest and cache["source"] == "public_sui_graphql"
    # 3. A fresh cache is reused without a second fetch
    assert supervisor.resolve_movy_trace_tx_digest() == real_digest
    assert len(fetch_calls) == 1
    # 4. A stale-but-real cache wins when the live fetch fails
    (ipc_dir / "movy_trace_tx_digest_cache.json").write_text(
        json.dumps({"digest": real_digest, "resolved_at_ms": 1}), encoding="utf-8"
    )
    monkeypatch.setattr(supervisor, "_fetch_latest_mainnet_tx_digest_via_graphql", lambda timeout_s=8.0: None)
    assert supervisor.resolve_movy_trace_tx_digest() == real_digest
    # 5. No cache + failed fetch -> honest None (never a fabricated digest)
    (ipc_dir / "movy_trace_tx_digest_cache.json").unlink()
    assert supervisor.resolve_movy_trace_tx_digest() is None


def test_worker_launch_argv_gates_injections_by_movy_subcommand(supervisor, monkeypatch, tmp_path: Path):
    """Injections honor the Movy v0.0.4 CLI surface per subcommand: filter flags only on
    fuzz/fuzz-one/test, extra-sources/trace-movy-init also on build-deploy/static-analysis,
    --pyth-vaa-prefix only on fuzz; --seed-inject-z3 is a strategy label, never a CLI flag."""
    ipc_dir = tmp_path / "ipc"
    oracles = ipc_dir / "oracles"
    oracles.mkdir(parents=True)
    (oracles / "shadow_oracle_test_dead.move").write_text("module t::o {}", encoding="utf-8")
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor.os.path, "exists", lambda p: Path(p).exists() or p == "/usr/local/bin/movy")
    ctrl = {"active_strategy_flags": ["--include-functions", "swap", "--trace-movy-init", "--seed-inject-z3"]}
    (ipc_dir / "movy_control_test_dead.json").write_text(json.dumps(ctrl), encoding="utf-8")
    (ipc_dir / "movy_control_navi_prime.json").write_text(json.dumps(ctrl), encoding="utf-8")
    monkeypatch.setattr(supervisor, "resolve_supradiim_privilege_selectors", lambda target, ipc_dir=None: ["0xabc::m::f"])
    monkeypatch.setattr(supervisor, "resolve_real_pyth_vaa_hex", lambda ipc_dir=None: "ab" * 80)

    fuzz_cmd = "/usr/local/bin/movy sui fuzz -r http://127.0.0.1:9002 -o /tmp/o --time-limit 60"
    argv_fuzz = supervisor.build_worker_launch_argv("test_dead", fuzz_cmd)
    assert "--include-functions" in argv_fuzz and argv_fuzz[argv_fuzz.index("--include-functions") + 1] == "swap"
    assert "--trace-movy-init" in argv_fuzz
    assert "--seed-inject-z3" not in argv_fuzz
    assert "--extra-sources" in argv_fuzz
    assert "--privilege-functions" in argv_fuzz
    argv_navi = supervisor.build_worker_launch_argv("navi_prime", fuzz_cmd)
    assert "--pyth-vaa-prefix" in argv_navi

    # replay-seed accepts none of the injected flags
    replay_cmd = f"/usr/local/bin/movy sui replay-seed --seed {ipc_dir}/s.bin --env {ipc_dir}/e.bin --trace"
    assert supervisor.build_worker_launch_argv("test_dead", replay_cmd) == shlex.split(replay_cmd)

    # fuzz-one: filter/isolation flags OK; --pyth-vaa-prefix is fuzz-only
    argv_f1 = supervisor.build_worker_launch_argv(
        "navi_prime", "/usr/local/bin/movy sui fuzz-one -r http://127.0.0.1:9002 --seed 7 --trace"
    )
    assert "--include-functions" in argv_f1 and "--trace-movy-init" in argv_f1
    assert "--pyth-vaa-prefix" not in argv_f1

    # static-analysis: extra-sources/trace-movy-init OK; filter flags NOT (no FuzzTargetArgs)
    argv_sa = supervisor.build_worker_launch_argv(
        "test_dead", "/usr/local/bin/movy sui static-analysis -r http://127.0.0.1:9002 -c 341905794 -o /tmp/sa"
    )
    assert "--trace-movy-init" in argv_sa and "--extra-sources" in argv_sa
    assert "--include-functions" not in argv_sa and "--privilege-functions" not in argv_sa


def test_master_env_hydration_tick_gate_covers_azure_heavy_verifier(supervisor, monkeypatch):
    monkeypatch.delenv("SHADOW_HYDRATION_CADENCE_SECS", raising=False)
    monkeypatch.delenv("SHADOW_AZURE_MASTER_ENV_HYDRATION", raising=False)
    assert supervisor.should_run_master_env_hydration_tick("azure_heavy_verifier", 0.0, 1000.0) is True
    assert supervisor.should_run_master_env_hydration_tick("gcp_primary_multirole", 0.0, 1000.0) is True
    assert supervisor.should_run_master_env_hydration_tick("gcp_secondary_hybrid", 0.0, 1000.0) is False
    assert supervisor.should_run_master_env_hydration_tick("legacy", 0.0, 1000.0) is False
    assert supervisor.should_run_master_env_hydration_tick("azure_heavy_verifier", 500.0, 1000.0) is False
    monkeypatch.setenv("SHADOW_AZURE_MASTER_ENV_HYDRATION", "0")
    assert supervisor.should_run_master_env_hydration_tick("azure_heavy_verifier", 0.0, 1000.0) is False
    assert supervisor.should_run_master_env_hydration_tick("gcp_primary_multirole", 0.0, 1000.0) is True


def test_parallax_rpc_defaults_to_unpatched_9002_on_azure_prod_root(monkeypatch):
    """PKG-148: on /srv/shadow (azure_heavy_verifier VM2, 20.83.33.78) hydrated Movy commands
    target the local unpatched gRPC fork :9002 — VM2 has no :9005 listener (only :9002/:9006)."""
    import os
    monkeypatch.setenv("SHADOW_DATA_ROOT", "/srv/shadow/prod")
    # resolve_data_root only honours env roots that exist; fake only the Azure prod root so the
    # fresh module load computes the Azure-default PARALLAX_RPC exactly as on VM2.
    orig_isdir = os.path.isdir
    monkeypatch.setattr(
        os.path,
        "isdir",
        lambda p: True if str(p).replace("\\", "/") == "/srv/shadow/prod" else orig_isdir(p),
    )
    for var in ("SHADOW_PARALLAX_RPC", "SHADOW_UNPATCHED_FORK_URL", "SHADOW_MOVY_RPC"):
        monkeypatch.delenv(var, raising=False)
    path = Path(__file__).resolve().parents[1] / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy_supervision_azure_rpc_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.PARALLAX_RPC == "http://127.0.0.1:9002"
    assert module.PARALLAX_RPC_HISTORICAL == "http://127.0.0.1:9002"
    assert module._is_grpc_only_local_fork(module.PARALLAX_RPC) is True


def test_rotated_export_repo_info_dbs_are_bounded_and_never_touch_foreign_files(
    supervisor, monkeypatch, tmp_path: Path
):
    """export-repo-info rejects existing sqlite files, so each run writes a fresh timestamped
    per-package DB; pruning is bounded and only ever removes orchestrator-owned rotated exports."""
    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    for stamp in ("20260101T000000Z", "20260102T000000Z", "20260103T000000Z"):
        (analysis_dir / f"suilend_{stamp}.sqlite3").write_bytes(b"db")
    (analysis_dir / "suilend_unrotated.sqlite3").write_bytes(b"db")
    (analysis_dir / "other_20260101T000000Z.sqlite3").write_bytes(b"db")
    monkeypatch.setattr(supervisor, "_movy_per_package_analysis_dir", lambda: str(analysis_dir))
    cmd = supervisor._build_export_repo_info_command(str(tmp_path / "suilend"))
    argv = shlex.split(cmd)
    db_url = argv[argv.index("--database-url") + 1]
    db_name = Path(db_url[len("sqlite://"):].split("?")[0]).name
    assert re.fullmatch(r"suilend_\d{8}T\d{6}Z\.sqlite3", db_name)
    assert Path(db_url[len("sqlite://"):].split("?")[0]).parent == analysis_dir
    remaining = sorted(p.name for p in analysis_dir.glob("*.sqlite3"))
    assert "suilend_unrotated.sqlite3" in remaining
    assert "other_20260101T000000Z.sqlite3" in remaining
    suilend_rotated = [n for n in remaining if re.fullmatch(r"suilend_\d{8}T\d{6}Z\.sqlite3", n)]
    assert len(suilend_rotated) == 3  # keep-set respected; the new DB is written at run time


def test_replay_seed_resolution_honors_ipc_override_in_extended_and_sibling_builders(
    supervisor, monkeypatch, tmp_path: Path
):
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    default_seed = Path(supervisor.SHM_IPC) / "seeds" / "seed_1.bin"
    override_ipc = tmp_path / "override_ipc"
    override_seeds = override_ipc / "seeds"
    override_seeds.mkdir(parents=True)
    for slot in (1, 2):
        _write_movy_fuzz_input(override_seeds / f"seed_{slot}.bin", slot)

    # The no-override contract still uses SHM_IPC; an explicit IPC root wins
    # consistently in both the extended builder and the two sibling slots.
    assert Path(supervisor.resolve_movy_replay_seed_path(slot=1)) == default_seed
    assert Path(supervisor.resolve_movy_replay_seed_path(slot=1, ipc_dir=str(override_ipc))) == (
        override_seeds / "seed_1.bin"
    )
    commands = supervisor.build_multi_role_movy_commands(
        ipc_dir=str(override_ipc),
        include_extended_roles=True,
    )
    replay_commands = [cmd for cmd in commands.values() if " sui replay-seed " in f" {cmd} "]
    assert len(replay_commands) == 2
    used_seeds = {
        Path(shlex.split(cmd)[shlex.split(cmd).index("--seed") + 1])
        for cmd in replay_commands
    }
    assert used_seeds == {override_seeds / "seed_1.bin", override_seeds / "seed_2.bin"}


@pytest.mark.parametrize(
    "worker_command",
    [
        # monitor-managed production shape: the monitor injects --graphql-deployment
        # idempotently for GQL-capable subcommands (PKG-160-P0A), so a REAL supervised
        # sui test worker carries the flag and its subcommand+value anchor matches.
        "/usr/local/bin/movy sui test --graphql-deployment -l /tmp/pkg --machine-output /tmp/test_report.json",
        "/usr/local/bin/movy sui build-deploy -l /tmp/pkg --checkpoint 341905794",
        "/usr/local/bin/movy analysis export-repo-info --package /tmp/pkg "
        "--database-url sqlite:///tmp/movy_analysis/pkg.sqlite3?mode=rwc",
    ],
)
def test_non_eval_workers_never_inherit_fuzz_coldstart_watchdog_but_keep_rss_checks(
    supervisor, monkeypatch, worker_command: str
):
    supervisor.reset_worker_watchdog_state()
    # Focus isolation: this test is about eval/coldstart-watchdog inheritance and
    # RSS guards, NOT about file prerequisites (the honest prereq gate has its own
    # test below). The parametrized commands reference /tmp fixture paths that do
    # not exist on the test host, so the prereq probe is stubbed to "ready".
    monkeypatch.setattr(supervisor, "_missing_movy_worker_prereqs", lambda cmd_argv: [])
    targets = {"non_eval_worker": worker_command}
    rows = [ps_row(8811, worker_command)]
    eval_probe = Mock(return_value=None)
    rss_probe = Mock(return_value=1.5)
    recycled = []
    monkeypatch.setattr(supervisor, "WORKER_COLDSTART_SECS", 600.0)
    monkeypatch.setattr(supervisor, "_read_worker_eval_snapshot", eval_probe)
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", rss_probe)
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, target, reason: recycled.append((pid, target, reason)) or True,
    )

    monkeypatch.setattr(supervisor.time, "time", lambda: 2000.0)
    first = monitor(supervisor, monkeypatch, rows, targets)
    monkeypatch.setattr(supervisor.time, "time", lambda: 2700.0)
    second = monitor(supervisor, monkeypatch, rows, targets)

    assert first["non_eval_worker"]["status"] == "RUNNING"
    assert second["non_eval_worker"]["status"] == "RUNNING"
    assert recycled == []
    eval_probe.assert_not_called()
    # PKG-148 dual RSS guard: the fast hard-ceiling sweep (pre-pass) plus the
    # in-loop sustained-RSS tracking each probe the running worker once per
    # pass -- 2 passes -> 4 probes. Non-eval workers keep BOTH RSS checks
    # while never inheriting the fuzz eval/coldstart watchdog.
    assert rss_probe.call_count == 4
    assert "non_eval_worker" not in supervisor._WORKER_COLDSTART_SEEN


def test_export_repo_info_builder_creates_missing_analysis_dir_before_export(
    supervisor, monkeypatch, tmp_path: Path
):
    analysis_dir = tmp_path / "missing" / "movy_analysis"
    monkeypatch.setattr(supervisor, "_movy_per_package_analysis_dir", lambda: str(analysis_dir))
    monkeypatch.setattr(
        supervisor.os,
        "makedirs",
        lambda path, exist_ok=False: Path(path).mkdir(parents=True, exist_ok=exist_ok),
    )
    command_text = supervisor._build_export_repo_info_command(str(tmp_path / "suilend"))
    assert command_text is not None
    assert analysis_dir.is_dir()
    database_url = shlex.split(command_text)[shlex.split(command_text).index("--database-url") + 1]
    assert Path(database_url[len("sqlite://"):].split("?")[0]).parent == analysis_dir


def test_per_package_keys_are_stable_across_export_generations_and_distinct_per_package(
    supervisor, monkeypatch, tmp_path: Path
):
    from scripts.ops import movy_repo_info_graph_adapter as adapter

    paths = [
        str(tmp_path / "alpha_20260101T000000Z.sqlite3"),
        str(tmp_path / "alpha_20260102T000000Z.sqlite3"),
        str(tmp_path / "beta_20260101T000000Z.sqlite3"),
    ]
    # PKG-148 CR3 contract migration (stronger coverage): every discovered
    # generation is a real materialized snapshot carrying a persisted completion
    # certificate (explicit legacy adoption after full validation) -- an unknown
    # generation is no longer released by default.
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(tmp_path))
    for path in paths:
        _materialize_export_generation(Path(path), complete=True)
        assert supervisor._adopt_legacy_export_generation(path) is True
    monkeypatch.setattr(supervisor, "_discover_per_package_repo_info_paths", lambda: paths)

    def facts(path):
        rows = {
            "contract": [], "function": [], "function_call": [],
            "move_struct": [], "contract_functions": [],
        }
        return SimpleNamespace(source_path=str(path), reader_rows=lambda: rows)

    monkeypatch.setattr(
        adapter,
        "read_repo_info_graph_facts",
        facts,
    )
    rows = supervisor._read_valid_per_package_repo_info()
    assert [package_key for package_key, _facts in rows] == ["alpha", "beta"]
    assert [selected.source_path for _package_key, selected in rows] == [paths[1], paths[2]]


def test_per_package_newest_invalid_export_falls_back_without_losing_mapping_guard(
    supervisor, monkeypatch, tmp_path: Path
):
    from scripts.ops import movy_repo_info_graph_adapter as adapter

    paths = [
        str(tmp_path / "alpha_20260101T000000Z.sqlite3"),
        str(tmp_path / "alpha_20260102T000000Z.sqlite3"),
        str(tmp_path / "beta_20260101T000000Z.sqlite3"),
    ]
    # PKG-148 CR3 contract migration (stronger coverage): every discovered
    # generation is a real materialized snapshot carrying a persisted completion
    # certificate (explicit legacy adoption after full validation) -- an unknown
    # generation is no longer released by default.
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(tmp_path))
    for path in paths:
        _materialize_export_generation(Path(path), complete=True)
        assert supervisor._adopt_legacy_export_generation(path) is True
    monkeypatch.setattr(supervisor, "_discover_per_package_repo_info_paths", lambda: paths)

    def facts(path):
        rows = {
            "contract": [], "function": [], "function_call": [],
            "move_struct": [], "contract_functions": [],
        }
        return SimpleNamespace(source_path=str(path), reader_rows=lambda: rows)

    def newest_corrupt(path):
        if path == paths[1]:
            raise ValueError("truncated newest export")
        return facts(path)

    monkeypatch.setattr(adapter, "read_repo_info_graph_facts", newest_corrupt)
    selected = supervisor._read_valid_per_package_repo_info()
    assert [key for key, _facts in selected] == ["alpha", "beta"]
    assert [item.source_path for _key, item in selected] == [paths[0], paths[2]]

    def no_valid_mapping(path):
        raise ValueError("function without contract_functions link")

    monkeypatch.setattr(adapter, "read_repo_info_graph_facts", no_valid_mapping)
    with pytest.raises(ValueError, match="^missing_function_contract$"):
        supervisor._read_valid_per_package_repo_info()


def test_no_output_worker_anchors_distinguish_multiple_configured_targets(
    supervisor, monkeypatch, tmp_path: Path
):
    pkg_a = tmp_path / "pkg_a"
    pkg_b = tmp_path / "pkg_b"
    pkg_a.mkdir()
    pkg_b.mkdir()
    a = pkg_a.as_posix()
    b = pkg_b.as_posix()
    targets = {
        # monitor-managed production shape: sui test / fuzz-one spawns carry the
        # idempotently injected --graphql-deployment flag (PKG-160-P0A), so their
        # subcommand+value anchors match the RUNNING processes exactly.
        "test_a": f"/usr/local/bin/movy sui test --graphql-deployment -l {a} --seed 7",
        "test_b": f"/usr/local/bin/movy sui test --graphql-deployment --locals {b} --seed 7",
        "fuzz_one_a": "/usr/local/bin/movy sui fuzz-one --graphql-deployment --seed 7 --onchains 0xabc",
        "fuzz_one_b": "/usr/local/bin/movy sui fuzz-one --graphql-deployment --seed 8 --onchains 0xabc",
        "build_a": f"/usr/local/bin/movy sui build-deploy -l {a} --seed 7",
        "build_b": f"/usr/local/bin/movy sui build-deploy -l {b} --seed 7",
        "export_a": (
            f"/usr/local/bin/movy analysis export-repo-info --package {a} "
            "--database-url sqlite:///tmp/alpha.sqlite3?mode=rwc"
        ),
        "export_b": (
            f"/usr/local/bin/movy analysis export-repo-info --package {b} "
            "--database-url sqlite:///tmp/beta.sqlite3?mode=rwc"
        ),
    }
    assert len({supervisor._movy_worker_anchor(shlex.split(cmd)) for cmd in targets.values()}) == len(targets)
    running = ("test_a", "fuzz_one_a", "build_a", "export_a")
    rows = [ps_row(7900 + idx, targets[name]) for idx, name in enumerate(running)]
    result = monitor(supervisor, monkeypatch, rows, targets)
    assert all(result[name]["status"] == "RUNNING" for name in running)
    missing = set(targets) - set(running)
    # PKG-160-P0A stagger: at most one cold spawn per pass; the remaining missing
    # workers are honestly deferred and all start in the next pass once the
    # documented budget knob covers them.
    assert sum(1 for name in missing if result[name]["status"] == "RESTARTED") == 1
    assert all(
        result[name]["status"] == "STAGGERED_COLD_START"
        for name in missing
        if result[name]["status"] != "RESTARTED"
    )
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "8")
    result2 = monitor(supervisor, monkeypatch, rows, targets)
    assert all(result2[name]["status"] in {"RUNNING", "RESTARTED"} for name in targets)


def test_replay_seed_resolver_filters_proven_incompatible_ipc_writers(
    supervisor, monkeypatch, tmp_path: Path
):
    import builtins

    ipc_dir = tmp_path / "ipc"
    seeds_dir = ipc_dir / "seeds"
    seeds_dir.mkdir(parents=True)
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    monkeypatch.delenv("SHADOW_MOVY_REPLAY_SEED", raising=False)

    direct = seeds_dir / "seed_1.bin"
    _write_movy_fuzz_input(direct)
    assert supervisor.resolve_movy_replay_seed_path(slot=1, ipc_dir=str(ipc_dir)) == str(direct)

    # rust_controller/src/main.rs writes this metadata envelope, not MoveFuzzInput.
    companion = tmp_path / "sat_property.movy_input.json"
    _write_movy_fuzz_input(companion, 2)
    (seeds_dir / "sat_bcs_seed_property.json").write_text(
        json.dumps({
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
            "movy_input_json_path": str(companion),
            "witness_u64": [7],
        }),
        encoding="utf-8",
    )
    # multi_protocol_aggregator.rs emits a bare sequence plus cross-protocol metadata.
    cross = seeds_dir / "cross_protocol_ptb_autocombo_1_cp99.json"
    cross.write_text(
        json.dumps({
            "seed_id": "cross_protocol_ptb_autocombo_1_cp99",
            "sequence": {"inputs": [], "commands": [{"Call": {"module_id": "0x2"}}]},
            "tx_bcs_hex": "00",
        }),
        encoding="utf-8",
    )
    direct.write_text(json.dumps({"sequence": {"inputs": [], "commands": []}}), encoding="utf-8")

    assert supervisor.resolve_movy_replay_seed_path(slot=1, ipc_dir=str(ipc_dir)) == str(companion)
    # The actual Rust fallback uses Pure plus package/module; replay's MoveCall/InputArgument
    # deserializer requires numeric variants plus module_id/module_name, so this is rejected too.
    companion.write_text(
        json.dumps({
            "sequence": {
                "inputs": [{"Pure": [7]}],
                "commands": [{
                    "Call": {
                        "package": "0x2", "module": "coin", "function": "split",
                        "type_arguments": [], "arguments": [{"Input": 0}],
                    }
                }],
            },
            "outcome": None, "magic_number_pool": {}, "flash": None, "display": None,
        }),
        encoding="utf-8",
    )
    assert supervisor.resolve_movy_replay_seed_path(slot=1, ipc_dir=str(ipc_dir)) is None
    assert supervisor.resolve_movy_replay_seed_path(explicit=str(cross), ipc_dir=str(ipc_dir)) is None


def test_export_pruning_waits_for_validated_success_and_protects_new_generation(
    supervisor, monkeypatch, tmp_path: Path
):
    import os
    from scripts.ops import movy_repo_info_graph_adapter as adapter

    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    old = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    current = analysis_dir / "suilend_20260102T000000Z.sqlite3"
    old.write_bytes(b"last-valid")
    current.write_bytes(b"new-valid")
    monkeypatch.setenv("SHADOW_MOVY_EXPORT_KEEP_PER_TARGET", "1")
    monkeypatch.setattr(supervisor, "_movy_per_package_analysis_dir", lambda: str(analysis_dir))
    monkeypatch.setattr(
        supervisor.os,
        "makedirs",
        lambda path, exist_ok=False: Path(path).mkdir(parents=True, exist_ok=exist_ok),
    )

    # Command construction is not an export success and must not delete the fallback.
    assert supervisor._build_export_repo_info_command(str(package_dir)) is not None
    assert old.is_file() and current.is_file()

    rows = {
        "contract": [(1, "suilend", "sources/suilend.move")],
        "function": [(1, "suilend::run", "", "sources/suilend.move")],
        "function_call": [],
        "move_struct": [],
        "contract_functions": [(1, 1)],
    }
    monkeypatch.setattr(
        adapter,
        "read_repo_info_graph_facts",
        lambda path: SimpleNamespace(source_path=str(path), reader_rows=lambda: rows),
    )
    # Deliberately skew mtimes: protected_path, not timestamp ordering, protects current.
    os.utime(old, (current.stat().st_mtime + 60, current.stat().st_mtime + 60))
    target = "analysis_export_repo_info"

    def export_argv(db_path: Path):
        return [
            "/usr/local/bin/movy", "analysis", "export-repo-info",
            "--package", str(package_dir),
            "--database-url", f"sqlite://{db_path}?mode=rwc",
        ]

    argv = export_argv(current)
    supervisor._WORKER_CHILD_TARGETS[99101] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99101] = argv
    supervisor._WORKER_LAUNCH_ARGV[target] = argv
    supervisor._record_worker_child_exit(99101, 0)
    assert current.is_file()
    assert not old.exists()

    # Exit 0 with an incompatible DB is not a validated export: retain every fallback.
    invalid = analysis_dir / "suilend_20260103T000000Z.sqlite3"
    invalid.write_bytes(b"truncated")

    def reject_export(_path):
        raise ValueError("truncated export")

    monkeypatch.setattr(adapter, "read_repo_info_graph_facts", reject_export)
    invalid_argv = export_argv(invalid)
    supervisor._WORKER_CHILD_TARGETS[99102] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99102] = invalid_argv
    supervisor._WORKER_LAUNCH_ARGV[target] = invalid_argv
    supervisor._record_worker_child_exit(99102, 0)
    assert current.is_file() and invalid.is_file()


def test_test_and_build_deploy_output_parents_exist_before_spawn(
    supervisor, monkeypatch, tmp_path: Path
):
    import builtins

    package_dir = tmp_path / "package"
    package_dir.mkdir()
    report = tmp_path / "machine" / "nested" / "report.json"
    test_lcov = tmp_path / "test_coverage" / "nested" / "test.info"
    deploy_lcov = tmp_path / "deploy_coverage" / "nested" / "deploy.info"
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(tmp_path / "runs"))
    monkeypatch.setattr(supervisor, "MOVY_BUILD_ROOT", str(tmp_path / "builds"))
    monkeypatch.setattr(supervisor, "SHM_IPC", str(tmp_path / "ipc"))
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    monkeypatch.setattr(
        supervisor.os,
        "makedirs",
        lambda path, exist_ok=False: Path(path).mkdir(parents=True, exist_ok=exist_ok),
    )
    targets = {
        "sui_test": (
            f"/usr/local/bin/movy sui test -l {shlex.quote(package_dir.as_posix())} "
            f"--machine-output {shlex.quote(report.as_posix())} "
            f"--lcov {shlex.quote(test_lcov.as_posix())}"
        ),
        "sui_build_deploy": (
            f"/usr/local/bin/movy sui build-deploy -l {shlex.quote(package_dir.as_posix())} "
            f"--lcov {shlex.quote(deploy_lcov.as_posix())}"
        ),
    }

    def assert_parents_before_spawn(argv, *_args, **_kwargs):
        flags = ("--machine-output", "--lcov") if argv[2] == "test" else ("--lcov",)
        for flag in flags:
            output_path = Path(argv[argv.index(flag) + 1])
            assert output_path.parent.is_dir(), f"missing parent before spawn: {output_path.parent}"
        return SimpleNamespace(pid=99200 + len(supervisor._STARTED_WORKER_CHILDREN))

    supervisor.subprocess.Popen.side_effect = assert_parents_before_spawn
    result = monitor(supervisor, monkeypatch, [], targets)
    assert result["sui_test"]["status"] == "RESTARTED"
    # PKG-160-P0A cold-spawn stagger: only one cold start per pass; the second
    # worker (build-deploy) is deferred to the next pass and its output parents
    # are created by _ensure_movy_worker_output_parent_dirs right before ITS spawn.
    assert result["sui_build_deploy"]["status"] == "STAGGERED_COLD_START"
    assert report.parent.is_dir() and test_lcov.parent.is_dir()
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "2")
    result2 = monitor(supervisor, monkeypatch, [], targets)
    assert result2["sui_build_deploy"]["status"] == "RESTARTED"
    assert deploy_lcov.parent.is_dir()


def test_replay_seed_validator_enforces_all_move_sequence_call_payloads(
    supervisor, monkeypatch, tmp_path: Path
):
    import builtins

    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)

    def seed_with(command):
        return {
            "sequence": {"inputs": [{"U64": 7}], "commands": [command]},
            "outcome": None,
            "magic_number_pool": {},
            "flash": None,
            "display": None,
        }

    valid_commands = [
        {"Call": {
            "module_id": "0x2", "module_name": "coin", "function": "split",
            "type_arguments": [{"Vector": "U64"}], "arguments": [{"Input": 0}],
        }},
        {"TransferObjects": [[{"Input": 0}], "GasCoin"]},
        {"SplitCoins": ["GasCoin", [{"Input": 0}]]},
        {"MergeCoins": ["GasCoin", [{"Result": 0}]]},
        {"Publish": [[[0, 255]], ["0x2"]]},
        {"MakeMoveVec": ["U64", [{"Input": 0}]]},
        {"Upgrade": [[[1]], ["0x2"], "0x3", "GasCoin"]},
    ]
    for command in valid_commands:
        assert supervisor._valid_movy_sequence(seed_with(command)["sequence"]), command

    invalid_commands = [
        {"Call": None},
        {"TransferObjects": [[], None]},
        {"SplitCoins": ["GasCoin", [None]]},
        {"MergeCoins": None},
        {"Publish": None},
        {"Publish": [[[256]], ["0x2"]]},
        {"MakeMoveVec": ["U64", None]},
        {"Upgrade": [[], [], "0x3", None]},
    ]
    for command in invalid_commands:
        assert not supervisor._valid_movy_sequence(seed_with(command)["sequence"]), command

    # Concrete replay seed regression: serde rejects Publish:null instead of treating
    # the variant name alone as sufficient validation.
    null_publish = tmp_path / "publish_null.json"
    null_publish.write_text(json.dumps(seed_with({"Publish": None})), encoding="utf-8")
    assert supervisor._valid_movy_replay_seed_file(str(null_publish)) is None
    valid_publish = tmp_path / "publish_valid.json"
    valid_publish.write_text(
        json.dumps(seed_with({"Publish": [[[0, 1, 255]], ["0x2"]]})), encoding="utf-8"
    )
    assert supervisor._valid_movy_replay_seed_file(str(valid_publish)) == str(valid_publish)


def test_export_db_path_is_reserved_while_running_and_changes_only_next_run(
    supervisor, monkeypatch, tmp_path: Path
):
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    analysis_dir = tmp_path / "analysis"
    first_db = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    second_db = analysis_dir / "suilend_20260102T000000Z.sqlite3"
    target = "analysis_export_repo_info"

    def export_command(db_path: Path):
        return (
            f"/usr/local/bin/movy analysis export-repo-info --package {package_dir.as_posix()} "
            f"--database-url sqlite://{db_path.as_posix()}?mode=rwc"
        )

    first_command = export_command(first_db)
    rebuilt_command = export_command(second_db)
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    first = monitor(supervisor, monkeypatch, [], {target: first_command})
    assert first[target]["status"] == "RESTARTED"
    launched_first = supervisor.subprocess.Popen.call_args[0][0]
    assert first_db.as_posix() in launched_first[launched_first.index("--database-url") + 1]

    # The command builder has already proposed a new timestamp, but the running child
    # remains bound to its reserved first path and must not be duplicated.
    running_row = ps_row(99001, shlex.join(launched_first))
    second = monitor(supervisor, monkeypatch, [running_row], {target: rebuilt_command})
    assert second[target]["status"] == "RUNNING"
    assert supervisor.subprocess.Popen.call_count == 1
    assert supervisor._WORKER_LAUNCH_ARGV[target] == launched_first

    # Once that owned generation has ended, the next permissible start uses the new path.
    supervisor._WORKER_PLANNED_STOP_REASON[99001] = "test_generation_complete"
    supervisor._record_worker_child_exit(99001, 0)
    assert target not in supervisor._WORKER_LAUNCH_ARGV
    third = monitor(supervisor, monkeypatch, [], {target: rebuilt_command})
    assert third[target]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 2
    launched_second = supervisor.subprocess.Popen.call_args[0][0]
    assert second_db.as_posix() in launched_second[launched_second.index("--database-url") + 1]
    assert launched_second != launched_first


def test_monitor_anchor_uses_launched_extra_sources_after_dynamic_file_disappears(
    supervisor, monkeypatch, tmp_path: Path
):
    package_dir = tmp_path / "package"
    package_dir.mkdir()
    ipc_dir = tmp_path / "ipc"
    oracle_dir = ipc_dir / "oracles"
    oracle_dir.mkdir(parents=True)
    oracle = oracle_dir / "shadow_oracle_test_dead.move"
    oracle.write_text("module test::oracle {}", encoding="utf-8")
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    monkeypatch.setattr(
        supervisor, "resolve_supradiim_privilege_selectors", lambda target, ipc_dir=None: []
    )
    target = "test_dead"
    configured = f"/usr/local/bin/movy sui test -l {package_dir.as_posix()} --seed 7"

    first = monitor(supervisor, monkeypatch, [], {target: configured})
    assert first[target]["status"] == "RESTARTED"
    launched = supervisor.subprocess.Popen.call_args[0][0]
    assert "--extra-sources" in launched
    # the argv path is built with posixpath.join over the (host-typed) IPC root,
    # so compare resolved paths -- exact identity, separator-agnostic
    extra_sources_val = launched[launched.index("--extra-sources") + 1]
    assert Path(extra_sources_val).resolve() == oracle.resolve()

    # Rebuilding now would omit the dynamic flag.  The saved actual argv still matches
    # the running process, preventing a second spawn with a different anchor.
    oracle.unlink()
    second = monitor(
        supervisor, monkeypatch, [ps_row(99001, shlex.join(launched))], {target: configured}
    )
    assert second[target]["status"] == "RUNNING"
    assert supervisor.subprocess.Popen.call_count == 1
    assert supervisor._WORKER_LAUNCH_ARGV[target] == launched


# --- PKG-148 CR: fail-closed export generation gating for graph writers ---


def _materialize_export_generation(db_path: Path, *, complete: bool) -> Path:
    """Write one RepoDatabase-0.6.0-shaped export generation at `db_path`.

    complete=False reproduces the exporter's REAL mid-flight snapshot between its two
    write transactions (knowdit-repo-model repo.rs::write_repo_info commits the call
    graph before the package structure): schema + call graph committed, move_struct
    still empty. That snapshot PASSES adapter validation — the exact reason validation
    alone must never gate a graph writer."""
    from tests.test_movy_repo_info_graph_adapter import fixture_db

    scratch = db_path.parent / f".scratch_{db_path.name}"
    fixture_db(scratch)
    (scratch / "repo_info.sqlite3").rename(db_path)
    try:
        scratch.rmdir()
    except OSError:
        pass
    if not complete:
        with sqlite3.connect(db_path) as conn:
            conn.execute("DELETE FROM move_struct")
    return db_path


def _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path: Path) -> Path:
    """Point every canonical/graph-store path at an isolated tmp root (no real store access)."""
    import builtins

    analysis_dir = tmp_path / "data" / "memory" / "movy_analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    runs_dir = tmp_path / "movy_runs"
    runs_dir.mkdir(exist_ok=True)
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(supervisor, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(supervisor, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(supervisor, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(supervisor, "MOVY_ANALYSIS_SQLITE", str(tmp_path / "absent_canonical.sqlite3"))
    monkeypatch.setattr(supervisor, "SHADOW_UNIFIED_SQLITE", str(tmp_path / "absent_unified.sqlite3"))
    monkeypatch.setattr(supervisor, "KUZU_DIR", str(tmp_path / "absent_kuzu"))
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    monkeypatch.setattr(supervisor, "read_lockfree_kuzu_summary_and_dual_graph", lambda: {"fresh": False})
    monkeypatch.setattr(
        supervisor, "_run_kuzu_isolated_subprocess",
        lambda *args, **kwargs: {"ok": False, "mode": "fixture_no_write"},
    )
    monkeypatch.setattr(
        supervisor, "_run_ladybug_isolated_subprocess",
        lambda *args, **kwargs: {"ok": False, "mode": "fixture_no_write"},
    )
    monkeypatch.setattr(supervisor, "_LAST_KUZU_SYNC_HASH", {})
    monkeypatch.delenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", raising=False)
    monkeypatch.delenv("SHADOW_MOVY_EXPORT_KEEP_PER_TARGET", raising=False)
    monkeypatch.setattr(
        "edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
        lambda *args, **kwargs: {"reachable": False, "backend": "fixture_no_write"},
    )
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(analysis_dir))
    return analysis_dir


def _stub_run_single_pass_collaborators(supervisor, monkeypatch):
    """Deterministic run_single_pass harness: heavy side-effectful collaborators are
    Mocks; the process monitor and the graph sync stay REAL (objects under test)."""
    import sys

    monkeypatch.setattr(supervisor, "should_run_master_env_hydration_tick", lambda *args: False)
    monkeypatch.setattr(supervisor, "stage_persistent_shm_cache", Mock())
    monkeypatch.setattr(supervisor, "run_online_hydration_tick", Mock(return_value={"status": "OK"}))
    monkeypatch.setattr(supervisor, "inject_smt_witnesses_into_ipc_and_queues", Mock(return_value={}))
    monkeypatch.setattr(supervisor, "generate_target_movy_objects", Mock())
    monkeypatch.setattr(supervisor, "generate_target_movy_controls", Mock())
    monkeypatch.setattr(supervisor, "materialize_autocombo_and_elite_ptb_seeds", Mock())
    monkeypatch.setattr(supervisor, "publish_sheaf_hotspots_and_373k_batch", Mock(return_value={"ok": True}))
    monkeypatch.setattr(
        supervisor, "refresh_live_leontief_sbf_and_arrow_to_ipc", Mock(return_value={"ok": True})
    )
    monkeypatch.setattr(supervisor, "_run_pkg72_closed_loop_hooks", Mock(return_value={}))
    monkeypatch.setattr(
        supervisor,
        "publish_e1_candidates_from_knowdit_and_domain",
        Mock(return_value={"status": "OK", "inserted": 0, "pending": 0, "patterns": 0}),
    )
    monkeypatch.setattr(supervisor, "run_parallel_orthogonal_scans", Mock(return_value={}))
    monkeypatch.setattr(supervisor, "consolidate_all_crashes_and_pocs", Mock(return_value={}))
    monkeypatch.setattr(supervisor, "collect_movy_execution_metrics", Mock(return_value={}))
    export_status = Mock(side_effect=lambda *args, **kwargs: {})
    monkeypatch.setattr(supervisor, "export_full_status", export_status)
    monkeypatch.setitem(
        sys.modules,
        "scripts.knowdit_rex_ityfuzz_graph_engine",
        SimpleNamespace(scan_all_move_targets_to_ipc=lambda **kwargs: {"ok": True}),
    )
    monkeypatch.setitem(
        sys.modules,
        "edge_memory.live_graph_analytics_and_sheaf_mutator",
        SimpleNamespace(run_live_graph_analytics_and_mutation_pass=lambda **kwargs: {"ok": True}),
    )
    return export_status


def _export_worker_command_and_db(supervisor, tmp_path: Path) -> tuple[str, Path]:
    """Build the real export command for an isolated suilend package and its fresh db path."""
    package_dir = tmp_path / "move_targets" / "suilend"
    package_dir.mkdir(parents=True, exist_ok=True)
    (package_dir / "Move.toml").write_text('[package]\nname = "suilend"\n', encoding="utf-8")
    command_text = supervisor._build_export_repo_info_command(str(package_dir))
    assert command_text is not None
    command_argv = shlex.split(command_text)
    db_path = Path(
        command_argv[command_argv.index("--database-url") + 1][len("sqlite://"):].split("?")[0]
    )
    return command_text, db_path


def test_paused_export_generation_is_withheld_until_validated_exit(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR (1): while `movy analysis export-repo-info` is still running,
    its partially committed generation (call graph committed, package structure pending —
    the real two-transaction exporter state) must never reach a graph writer. The older
    proven generation keeps feeding the writers until the exact child exits 0 AND passes
    full validation."""
    import os

    from scripts.ops.movy_repo_info_graph_adapter import read_repo_info_graph_facts

    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    old_db = _materialize_export_generation(
        analysis_dir / "suilend_20260101T000000Z.sqlite3", complete=True
    )
    # PKG-148 CR3 contract migration (stronger coverage): the fallback generation
    # must now carry a persisted completion certificate (explicit legacy adoption
    # after full validation) -- an unknown generation is no longer released by default.
    assert supervisor._adopt_legacy_export_generation(str(old_db)) is True
    command_text, new_db = _export_worker_command_and_db(supervisor, tmp_path)
    _materialize_export_generation(new_db, complete=False)
    os.utime(old_db, (1000.0, 1000.0))
    os.utime(new_db, (2000.0, 2000.0))
    # Proof of the review finding: the paused mid-flight snapshot PASSES adapter validation.
    paused_counts = read_repo_info_graph_facts(new_db).counts
    assert paused_counts["contract"] == 1 and paused_counts["move_struct"] == 0

    target = "analysis_export_repo_info"
    started = monitor(supervisor, monkeypatch, [], {target: command_text})
    assert started[target]["status"] == "RESTARTED"
    launched = supervisor.subprocess.Popen.call_args[0][0]
    new_gate_key = os.path.normcase(os.path.abspath(str(new_db)))
    assert new_gate_key in supervisor._INFLIGHT_EXPORT_DB_PATHS
    assert supervisor.select_freshest_graph_sqlite_path() == str(old_db)
    withheld = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert withheld["source_sqlite_paths"] == [str(old_db.resolve())]
    assert (withheld["contracts"], withheld["functions"], withheld["calls"], withheld["structs"]) == (
        1,
        2,
        1,
        1,
    )
    gate_logs = [str(call) for call in supervisor.log.call_args_list]
    assert any("EXPORT_GRAPH_GATE" in entry and "in-flight" in entry for entry in gate_logs)

    # The exporter's second transaction lands and the child exits 0: now, and only now,
    # the validated generation may replace the older one for every graph writer.
    with sqlite3.connect(old_db) as source:
        struct_rows = source.execute(
            "SELECT id, contract_id, name, generic_params, fields FROM move_struct"
        ).fetchall()
    with sqlite3.connect(new_db) as conn:
        conn.executemany("INSERT INTO move_struct VALUES (?, ?, ?, ?, ?)", struct_rows)
    supervisor._WORKER_CHILD_TARGETS[99001] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99001] = list(launched)
    supervisor._record_worker_child_exit(99001, 0)
    assert new_gate_key in supervisor._VALIDATED_EXPORT_DB_PATHS
    assert new_gate_key not in supervisor._INFLIGHT_EXPORT_DB_PATHS
    # PKG-148 CR3: the Exit-0-validated generation also carries a persisted
    # completion certificate, so a restarted supervisor keeps releasing exactly
    # this proven-complete generation.
    assert new_gate_key in supervisor._load_validated_export_gate_keys()
    assert old_db.is_file()  # validated success bounds rotation (keep=3 retains the fallback)
    assert supervisor.select_freshest_graph_sqlite_path() == str(new_db)
    promoted = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert promoted["source_sqlite_paths"] == [str(new_db.resolve())]
    assert promoted["structs"] == 1


def test_paused_export_generation_alone_never_reaches_graph_writers(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR (1): with no proven fallback generation, a paused export must
    produce an honest SKIPPED sync — never a partial handover to any graph writer."""
    supervisor.reset_worker_watchdog_state()
    _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    command_text, new_db = _export_worker_command_and_db(supervisor, tmp_path)
    _materialize_export_generation(new_db, complete=False)
    target = "analysis_export_repo_info"
    started = monitor(supervisor, monkeypatch, [], {target: command_text})
    assert started[target]["status"] == "RESTARTED"
    assert supervisor.select_freshest_graph_sqlite_path() is None
    assert supervisor.sync_movy_graphs_to_neo4j_and_kuzu() == {"status": "SKIPPED"}


def test_exit0_invalid_export_snapshot_never_starts_1800s_success_cooldown(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR5: an ``analysis export-repo-info`` one-shot exiting 0 WITHOUT a validated
    snapshot is not a one-shot success. With no older valid generation to fall back on, a
    1800s success cooldown would idle the export for 30 minutes with nothing proven: the
    supervisor must retry the export on the next pass instead. A fully validated Exit 0
    still records the bounded success cooldown; every other one-shot is unchanged."""
    import builtins
    import os

    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    monkeypatch.setenv("SHADOW_NON_FUZZ_ANALYSIS_COOLDOWN_SECS", "1800")
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    target = "analysis_export_repo_info"
    first_db = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    retry_db = analysis_dir / "suilend_20260102T000000Z.sqlite3"

    def export_command(db_path: Path) -> str:
        return (
            f"/usr/local/bin/movy analysis export-repo-info --package {package_dir.as_posix()} "
            f"--database-url sqlite://{db_path.as_posix()}?mode=rwc"
        )

    assert supervisor._movy_oneshot_cooldown_secs(target) == 1800.0
    first = monitor(supervisor, monkeypatch, [], {target: export_command(first_db)})
    assert first[target]["status"] == "RESTARTED"
    launched = supervisor.subprocess.Popen.call_args[0][0]
    assert target in supervisor._WORKER_ONESHOT_TARGETS

    # The exporter exits 0, but the snapshot it left on disk is invalid (truncated write).
    first_db.write_bytes(b"truncated export")
    supervisor._WORKER_CHILD_TARGETS[99001] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99001] = list(launched)
    supervisor._record_worker_child_exit(99001, 0)
    first_key = os.path.normcase(os.path.abspath(str(first_db)))
    assert first_key in supervisor._FAILED_EXPORT_DB_PATHS
    assert first_key not in supervisor._VALIDATED_EXPORT_DB_PATHS

    # CR5: Exit 0 without a validated snapshot persists NO success cooldown state ...
    state_file = Path(supervisor._oneshot_state_path())
    assert not state_file.exists()

    def real_oneshot_state() -> dict:
        try:
            with builtins.open(state_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    monkeypatch.setattr(supervisor, "_load_oneshot_state", real_oneshot_state)
    # ... so the very next pass retries the export instead of idling in ONESHOT_COOLDOWN.
    supervisor.subprocess.Popen.reset_mock()
    retried = monitor(supervisor, monkeypatch, [], {target: export_command(retry_db)})
    assert retried[target]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 1

    # Counter-proof (behavior unchanged): a fully validated Exit 0 DOES record the bounded
    # 1800s success cooldown for the export worker.
    retry_launched = supervisor.subprocess.Popen.call_args[0][0]
    _materialize_export_generation(retry_db, complete=True)
    supervisor._WORKER_CHILD_TARGETS[99001] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99001] = list(retry_launched)
    supervisor._record_worker_child_exit(99001, 0)
    retry_key = os.path.normcase(os.path.abspath(str(retry_db)))
    assert retry_key in supervisor._VALIDATED_EXPORT_DB_PATHS
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state[target]["last_success_ts"] > 0
    supervisor.subprocess.Popen.reset_mock()
    cooled = monitor(supervisor, monkeypatch, [], {target: export_command(retry_db)})
    assert cooled[target]["status"] == "ONESHOT_COOLDOWN"
    assert supervisor.subprocess.Popen.call_count == 0


def test_crashed_export_generation_is_withheld_and_fallback_kept(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR (1): a crashed export (non-zero exit between the exporter's
    two transactions) leaves a partially committed DB that passes adapter validation; it
    must be withheld fail-closed while the last proven generation keeps feeding writers."""
    import os

    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    old_db = _materialize_export_generation(
        analysis_dir / "suilend_20260101T000000Z.sqlite3", complete=True
    )
    # PKG-148 CR3 contract migration (stronger coverage): the fallback generation
    # must now carry a persisted completion certificate (explicit legacy adoption
    # after full validation) -- an unknown generation is no longer released by default.
    assert supervisor._adopt_legacy_export_generation(str(old_db)) is True
    command_text, new_db = _export_worker_command_and_db(supervisor, tmp_path)
    _materialize_export_generation(new_db, complete=False)
    os.utime(old_db, (1000.0, 1000.0))
    os.utime(new_db, (2000.0, 2000.0))
    target = "analysis_export_repo_info"
    monitor(supervisor, monkeypatch, [], {target: command_text})
    launched = supervisor.subprocess.Popen.call_args[0][0]
    new_gate_key = os.path.normcase(os.path.abspath(str(new_db)))
    # The worker dies mid-export (e.g. between the call-graph and structure commits).
    supervisor._WORKER_CHILD_TARGETS[99001] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99001] = list(launched)
    supervisor._record_worker_child_exit(99001, 101)
    assert new_gate_key in supervisor._FAILED_EXPORT_DB_PATHS
    assert new_gate_key not in supervisor._INFLIGHT_EXPORT_DB_PATHS
    # PKG-148 CR3: the crashed generation is persisted UNPROVEN in the completion
    # registry, so a restart keeps withholding it even without in-memory state.
    with sqlite3.connect(
        f"file:{supervisor._export_generation_registry_path()}?mode=ro", uri=True
    ) as registry_conn:
        persisted = registry_conn.execute(
            "SELECT status FROM movy_export_generation_certificate WHERE gate_key = ?",
            (new_gate_key,),
        ).fetchall()
    assert persisted == [("UNPROVEN",)]
    assert supervisor.select_freshest_graph_sqlite_path() == str(old_db)
    fallback = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert fallback["source_sqlite_paths"] == [str(old_db.resolve())]
    assert fallback["structs"] == 1


def test_unwritable_analysis_dir_fails_closed_export_and_keeps_fleet(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR (2): an unwritable analysis dir must not crash the pass — the
    export worker is omitted with an honest EXPORT_BUILD_FAILED report while every other
    worker, the graph sync, and the status export continue."""
    import os

    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    supervisor.reset_worker_watchdog_state()
    blocked_dir = str(Path(supervisor.BASE_DIR) / "data" / "memory" / "movy_analysis")

    def makedirs_fail_closed(path, exist_ok=False):
        if os.path.normcase(str(path)) == os.path.normcase(blocked_dir):
            raise PermissionError(13, "Permission denied", str(path))
        return None

    monkeypatch.setattr(supervisor.os, "makedirs", makedirs_fail_closed)
    package_dir = Path(supervisor.resolve_move_targets_dir()) / "suilend"

    # 1. The builder fails closed, reports, and returns None (worker omitted).
    assert supervisor._build_export_repo_info_command(str(package_dir)) is None
    recorded = list(supervisor._EXPORT_BUILD_FAILURES.values())
    assert len(recorded) == 1
    assert recorded[0]["analysis_dir"] == blocked_dir
    assert recorded[0]["error"].startswith("PermissionError")
    assert any("EXPORT_BUILD_FAILED" in str(call) for call in supervisor.log.call_args_list)

    # 2. The non-fuzz fleet keeps every other subcommand.
    fleet = supervisor.build_azure_heavy_non_fuzz_movy_commands()
    assert "analysis_export_repo_info" not in fleet
    assert {"movy_static_analysis", "sui_fuzz_one", "sui_test", "sui_build_deploy"} <= set(fleet)

    # 3. The monitor reports the failed export and still spawns the remaining workers.
    # PKG-161 role contract: VM2 (azure_heavy_verifier) runs 0x Movy; the full
    # non-fuzz fleet incl. the export worker lives on VM1 (gcp_primary_multirole).
    # The documented knobs activate the whole non-fuzz rotator slice and allow the
    # full cold-start budget in ONE pass (stagger is separately contracted above).
    monkeypatch.setenv("SHADOW_NODE_ROLE", "gcp_primary_multirole")
    monkeypatch.setenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", "12")
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "12")
    monkeypatch.delenv("SHADOW_HEAVY_NON_FUZZ_MOVY_SLOTS", raising=False)
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 12)
    snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n"
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=snapshot))
    proc = supervisor.check_and_monitor_processes()
    assert proc["_node_role"] == "gcp_primary_multirole"
    assert proc["_vm1_fleet"]["nonfuzz_pool_size"] == 9  # export honestly omitted
    assert proc["analysis_export_repo_info"]["status"] == "EXPORT_BUILD_FAILED"
    assert proc["analysis_export_repo_info"]["failures"][0]["analysis_dir"] == blocked_dir
    spawned = [call.args[0] for call in supervisor.subprocess.Popen.call_args_list]
    # 9 non-fuzz workers (export omitted) + the single scored fuzz slot of the
    # normalized VM1 budget (fuzz budget = MAX - nonfuzz = 1)
    assert len(spawned) == 10
    assert all("export-repo-info" not in argv for argv in spawned)
    assert proc["movy_static_analysis"]["status"] == "RESTARTED"


def test_run_single_pass_survives_unwritable_analysis_dir(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR (2) at pass level: run_single_pass must never abort on an
    unbuilt export worker — remaining workers start, the graph sync runs honestly, and
    the status export reports the failed export alongside the skipped graph sync."""
    import os

    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    supervisor.reset_worker_watchdog_state()
    _stub_run_single_pass_collaborators(supervisor, monkeypatch)
    # PKG-161 role contract: the export worker runs on VM1 (gcp_primary_multirole);
    # VM2 (azure_heavy_verifier) is movy-zero. Documented knobs activate the full
    # non-fuzz rotator slice and the full cold-start budget in one pass.
    monkeypatch.setenv("SHADOW_NODE_ROLE", "gcp_primary_multirole")
    monkeypatch.setenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", "12")
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "12")
    monkeypatch.delenv("SHADOW_HEAVY_NON_FUZZ_MOVY_SLOTS", raising=False)
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 12)
    blocked_dir = str(Path(supervisor.BASE_DIR) / "data" / "memory" / "movy_analysis")

    def makedirs_fail_closed(path, exist_ok=False):
        if os.path.normcase(str(path)) == os.path.normcase(blocked_dir):
            raise PermissionError(13, "Permission denied", str(path))
        return None

    monkeypatch.setattr(supervisor.os, "makedirs", makedirs_fail_closed)
    snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n"
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=snapshot))

    report = supervisor.run_single_pass()

    assert isinstance(report, dict)
    assert report["node_role"] == "gcp_primary_multirole"
    status_args = supervisor.export_full_status.call_args
    proc_status = status_args.args[0]
    graph_status = status_args.args[1]
    assert proc_status["analysis_export_repo_info"]["status"] == "EXPORT_BUILD_FAILED"
    assert graph_status == {"status": "SKIPPED"}
    spawned = [call.args[0] for call in supervisor.subprocess.Popen.call_args_list]
    # 9 non-fuzz workers (export omitted) + 1 scored fuzz slot (VM1 budget split)
    assert len(spawned) == 10
    assert all("export-repo-info" not in argv for argv in spawned)


def test_run_single_pass_withholds_paused_export_generation_from_graph_writers(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR (1) at pass level: run_single_pass hands only PROVEN export
    generations to the graph writer. While the export worker is still running (call-graph
    transaction committed, package structure pending), the pass keeps syncing the last
    proven generation and never respawns a duplicate export worker."""
    import os

    supervisor.reset_worker_watchdog_state()
    _materialize_azure_non_fuzz_prereqs(supervisor, monkeypatch, tmp_path)
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    old_db = _materialize_export_generation(
        analysis_dir / "suilend_20260101T000000Z.sqlite3", complete=True
    )
    # PKG-148 CR3 contract migration (stronger coverage): the fallback generation
    # must now carry a persisted completion certificate (explicit legacy adoption
    # after full validation) -- an unknown generation is no longer released by default.
    assert supervisor._adopt_legacy_export_generation(str(old_db)) is True
    export_status = _stub_run_single_pass_collaborators(supervisor, monkeypatch)
    # PKG-161 role contract: the export worker runs on VM1 (gcp_primary_multirole);
    # VM2 (azure_heavy_verifier) is movy-zero. Documented knobs activate the full
    # non-fuzz rotator slice and the full cold-start budget in one pass.
    monkeypatch.setenv("SHADOW_NODE_ROLE", "gcp_primary_multirole")
    monkeypatch.setenv("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", "12")
    monkeypatch.setenv("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "12")
    monkeypatch.delenv("SHADOW_HEAVY_NON_FUZZ_MOVY_SLOTS", raising=False)
    monkeypatch.setattr(supervisor, "MAX_ACTIVE_MOVY_WORKERS", 12)
    empty_snapshot = "    PID USER %CPU %MEM ELAPSED COMMAND\n"
    monkeypatch.setattr(supervisor.subprocess, "check_output", Mock(return_value=empty_snapshot))

    # Pass 1: the export worker (plus the non-fuzz fleet) is spawned and its fresh
    # generation reserved; its DB does not exist yet, so only the proven old generation
    # can feed the graph writer.
    supervisor.run_single_pass()
    reserved = supervisor._WORKER_LAUNCH_ARGV["analysis_export_repo_info"]
    new_db = Path(
        reserved[reserved.index("--database-url") + 1][len("sqlite://"):].split("?")[0]
    )
    _materialize_export_generation(new_db, complete=False)

    # Pass 2: the export worker is STILL RUNNING (ps shows the reserved argv). Its
    # partially committed generation is withheld; the proven generation keeps syncing.
    running_row = f"{424242:7d} root 97.2 0.7 02:14:03 {shlex.join(reserved)}"
    monkeypatch.setattr(
        supervisor.subprocess, "check_output", Mock(return_value=empty_snapshot + running_row)
    )
    report = supervisor.run_single_pass()

    assert isinstance(report, dict)
    status_args = export_status.call_args
    proc_status = status_args.args[0]
    graph_status = status_args.args[1]
    assert proc_status["analysis_export_repo_info"]["status"] == "RUNNING"
    assert graph_status["source_sqlite_paths"] == [str(old_db.resolve())]
    assert graph_status["structs"] == 1
    all_spawned = [call.args[0] for call in supervisor.subprocess.Popen.call_args_list]
    assert sum(1 for argv in all_spawned if "export-repo-info" in argv) == 1
    assert os.path.normcase(os.path.abspath(str(new_db))) in supervisor._INFLIGHT_EXPORT_DB_PATHS


# --- PKG-148 CR2: reservation PID binding, running-export adoption, strict U128/U256
# --- validation, mtime-ordered fallback seeds, rotation protection, and reassigned
# --- numeric export IDs across generations ---


def test_reaped_replacement_exit_never_removes_successor_reservation(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR2 (1): the launch-argv reservation is bound to the PID of
    the process owning the generation.  When a REPLACED worker A is reaped late --
    after its successor B already spawned and reserved the next generation -- A's
    exit must classify A honestly but never remove B's reservation."""
    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    analysis_dir = tmp_path / "analysis"
    target = "analysis_export_repo_info"

    def export_command(db_path: Path):
        return (
            f"/usr/local/bin/movy analysis export-repo-info --package {package_dir.as_posix()} "
            f"--database-url sqlite://{db_path.as_posix()}?mode=rwc"
        )

    first_command = export_command(analysis_dir / "suilend_20260101T000000Z.sqlite3")
    second_command = export_command(analysis_dir / "suilend_20260102T000000Z.sqlite3")
    spawned_pids = iter([99001, 99002])
    supervisor.subprocess.Popen.side_effect = lambda *a, **k: SimpleNamespace(pid=next(spawned_pids))

    first = monitor(supervisor, monkeypatch, [], {target: first_command})
    assert first[target]["status"] == "RESTARTED"
    argv_a = supervisor.subprocess.Popen.call_args[0][0]
    assert supervisor._WORKER_LAUNCH_ARGV[target] == argv_a
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 99001

    # A left ps unobserved: the pass retires A's reservation and spawns replacement B.
    second = monitor(supervisor, monkeypatch, [], {target: second_command})
    assert second[target]["status"] == "RESTARTED"
    argv_b = supervisor.subprocess.Popen.call_args[0][0]
    assert argv_b != argv_a
    assert supervisor._WORKER_LAUNCH_ARGV[target] == argv_b
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 99002

    # The late reap of A (exit 0) is classified per PID and must leave B intact.
    supervisor._WORKER_CHILD_TARGETS[99001] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99001] = list(argv_a)
    supervisor._WORKER_START_TS[99001] = 1000.0
    supervisor._record_worker_child_exit(99001, 0)
    assert supervisor._WORKER_LAST_EXIT[target]["pid"] == 99001
    assert supervisor._WORKER_LAUNCH_ARGV[target] == argv_b
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 99002

    # B keeps running with its own generation: the next pass adopts it, no spawn of C.
    third = monitor(supervisor, monkeypatch, [ps_row(99002, shlex.join(argv_b))], {target: second_command})
    assert third[target]["status"] == "RUNNING"
    assert supervisor.subprocess.Popen.call_count == 2


def test_supervisor_restart_adopts_running_export_without_duplicate(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR2 (2): after a supervisor restart the reservation maps are
    empty and every rebuilt export command proposes a FRESH timestamped generation, so
    a RUNNING export from a previous incarnation can never be matched by its exact
    argv.  The pass must map the running export to the stable target/package identity,
    take over its ACTUAL start argv, and never spawn a duplicate export worker."""
    import os

    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    analysis_dir = tmp_path / "analysis"
    target = "analysis_export_repo_info"

    def export_command(db_path: Path):
        return (
            f"/usr/local/bin/movy analysis export-repo-info --package {package_dir.as_posix()} "
            f"--database-url sqlite://{db_path.as_posix()}?mode=rwc"
        )

    running_argv = shlex.split(export_command(analysis_dir / "suilend_20260101T000000Z.sqlite3"))
    fresh_rebuild = export_command(analysis_dir / "suilend_20260102T000000Z.sqlite3")

    adopted = monitor(
        supervisor, monkeypatch, [ps_row(88001, shlex.join(running_argv))], {target: fresh_rebuild}
    )

    assert adopted[target]["status"] == "RUNNING"
    assert "argv" not in adopted[target]  # status export never leaks the raw argv
    supervisor.subprocess.Popen.assert_not_called()
    assert supervisor._WORKER_LAUNCH_ARGV[target] == running_argv
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 88001
    adopted_key = os.path.normcase(
        os.path.abspath(str(analysis_dir / "suilend_20260101T000000Z.sqlite3"))
    )
    fresh_key = os.path.normcase(
        os.path.abspath(str(analysis_dir / "suilend_20260102T000000Z.sqlite3"))
    )
    assert adopted_key in supervisor._INFLIGHT_EXPORT_DB_PATHS
    assert fresh_key not in supervisor._INFLIGHT_EXPORT_DB_PATHS

    # Once the adopted foreign export vanishes from ps (unobserved exit), the
    # reservation retires fail-closed and the normal respawn cadence resumes.
    retired = monitor(supervisor, monkeypatch, [], {target: fresh_rebuild})
    assert retired[target]["status"] == "RESTARTED"
    assert supervisor.subprocess.Popen.call_count == 1


def test_u128_u256_sequence_inputs_check_format_and_unsigned_range(supervisor):
    """CodeRabbit PKG-148 CR2 (3): U128/U256 numbers AND strings are checked for strict
    format and the unsigned value range; free-form or out-of-range values are rejected
    fail-closed, and U256-width elite magic values are masked into the U128 range
    before they can become U128 sequence inputs."""
    u128_max, u256_max = (1 << 128) - 1, (1 << 256) - 1
    valid = [
        {"U128": 0},
        {"U128": u128_max},
        {"U128": "0x0"},
        {"U128": "0x" + "f" * 32},
        {"U128": "123"},
        {"U256": u256_max},
        {"U256": "0x" + "f" * 64},
        {"U256": "0xF4240"},
        {"U256": "1000000000"},
    ]
    for value in valid:
        assert supervisor._valid_movy_input_argument(value), value
    invalid = [
        {"U128": u128_max + 1},
        {"U128": -1},
        {"U128": "0x" + "f" * 33},
        {"U256": u256_max + 1},
        {"U256": "0x" + "1" + "0" * 64},
        {"U128": ""},
        {"U128": " 123 "},
        {"U128": "-5"},
        {"U128": "+5"},
        {"U128": "1e5"},
        {"U128": "banana"},
        {"U128": "0xG"},
        {"U128": "0x"},
        {"U128": None},
        {"U128": 1.5},
        {"U128": True},
    ]
    for value in invalid:
        assert not supervisor._valid_movy_input_argument(value), value

    def sequence_with_input(value):
        return {
            "inputs": [value],
            "commands": [
                {
                    "Call": {
                        "module_id": "0x2",
                        "module_name": "coin",
                        "function": "split",
                        "type_arguments": [],
                        "arguments": [{"Input": 0}],
                    }
                }
            ],
        }

    assert supervisor._valid_movy_sequence(sequence_with_input({"U128": "0x" + "f" * 32}))
    assert not supervisor._valid_movy_sequence(sequence_with_input({"U128": "0x" + "f" * 33}))

    for magic in ("0xf4240", "0x" + "f" * 40, "0x" + "1" * 64, "0"):
        masked = supervisor._movy_u128_hex_from_magic(magic)
        assert 0 <= int(masked, 16) <= u128_max
        assert supervisor._valid_movy_input_argument({"U128": masked})
    assert supervisor._movy_u128_hex_from_magic("0x" + "f" * 40) == "0x" + "f" * 32


def test_fallback_seed_groups_prefer_newest_mtime_with_operator_priority(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR2 (4): inside each fallback seed group the NEWEST file
    (mtime descending) wins over the previous name-sorted order, while the explicit
    operator choice and the pinned slot seed keep their higher priority."""
    import builtins
    import os

    # The supervisor fixture replaces the module-level open() with a StringIO factory;
    # reading real seed files needs the real builtin open back.
    monkeypatch.setattr(supervisor, "open", builtins.open, raising=False)
    seeds_dir = tmp_path / "ipc" / "seeds"
    seeds_dir.mkdir(parents=True)

    def write_seed(name: str, mtime: float) -> Path:
        payload = {
            "sequence": {
                "inputs": [{"U64": 7}],
                "commands": [
                    {
                        "Call": {
                            "module_id": "0x2",
                            "module_name": "coin",
                            "function": "split",
                            "type_arguments": [],
                            "arguments": [{"Input": 0}],
                        }
                    }
                ],
            },
            "magic_number_pool": {},
            "flash": None,
            "display": None,
        }
        path = seeds_dir / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        os.utime(path, (mtime, mtime))
        return path

    # Name order would pick "aaa" first; mtime makes "zzz" the fresh winner.
    stale_by_name = write_seed("sat_bcs_seed_aaa.json", 1000.0)
    fresh_by_mtime = write_seed("sat_bcs_seed_zzz.json", 2000.0)
    resolved = supervisor.resolve_movy_replay_seed_path(ipc_dir=str(tmp_path / "ipc"))
    assert resolved == str(fresh_by_mtime)
    assert resolved != str(stale_by_name)

    # The pinned slot seed stays ahead of every fallback group despite older mtime.
    slot_seed = write_seed("seed_1.bin", 500.0)
    assert (
        supervisor.resolve_movy_replay_seed_path(slot=1, ipc_dir=str(tmp_path / "ipc"))
        == str(slot_seed)
    )

    # An explicit operator choice still outranks the slot seed and every group.
    explicit = write_seed("sat_bcs_seed_explicit.json", 300.0)
    assert (
        supervisor.resolve_movy_replay_seed_path(
            explicit=str(explicit), slot=1, ipc_dir=str(tmp_path / "ipc")
        )
        == str(explicit)
    )


def test_rotation_protects_inflight_reserved_and_validated_generations(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR2 (5): export rotation never deletes a generation owned by
    a RUNNING export worker (in-flight) nor a reserved generation; the just-validated
    generation (B) keeps its existing protection and only proven-stale rotated
    generations beyond the keep-set are removed."""
    import os

    supervisor.reset_worker_watchdog_state()
    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    package_dir = tmp_path / "suilend"

    def generation(stamp: str, mtime: float) -> Path:
        path = analysis_dir / f"suilend_{stamp}.sqlite3"
        path.write_bytes(b"db")
        os.utime(path, (mtime, mtime))
        return path

    oldest = generation("20260101T000000Z", 1000.0)
    older = generation("20260102T000000Z", 2000.0)
    old = generation("20260103T000000Z", 3000.0)
    running = generation("20260104T000000Z", 4000.0)
    reserved = generation("20260105T000000Z", 5000.0)
    validated_b = generation("20260106T000000Z", 6000.0)

    supervisor._INFLIGHT_EXPORT_DB_PATHS.add(supervisor._export_gate_key(str(running)))
    supervisor._WORKER_LAUNCH_ARGV["analysis_export_repo_info"] = [
        "/usr/local/bin/movy",
        "analysis",
        "export-repo-info",
        "--package",
        str(package_dir),
        "--database-url",
        f"sqlite://{reserved}?mode=rwc",
    ]

    supervisor._prune_rotated_movy_export_dbs(
        str(analysis_dir), "suilend", 1, protected_path=str(validated_b)
    )

    assert validated_b.is_file()
    assert running.is_file()
    assert reserved.is_file()
    assert not oldest.exists()
    assert not older.exists()
    assert not old.exists()
    assert any(
        "EXPORT_ROTATE_PROTECTED" in str(call) for call in supervisor.log.call_args_list
    )


def _export_generation_with_calls(
    db_path: Path, *, fn1: str, fn2: str, edge: tuple[int, int]
) -> Path:
    """One RepoDatabase-0.6.0-shaped suilend export generation with two functions
    (ids 1 and 2) and a single call edge; ids are assigned by the caller so tests can
    reproduce exporter ID reassignment across generations."""
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            f"""
            CREATE TABLE contract(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                relative_file_path TEXT NOT NULL, start_line INTEGER NOT NULL,
                start_column INTEGER NOT NULL, end_line INTEGER NOT NULL,
                end_column INTEGER NOT NULL, content TEXT NOT NULL, description TEXT);
            CREATE TABLE function(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                args TEXT NOT NULL, relative_file_path TEXT NOT NULL,
                start_line INTEGER NOT NULL, start_column INTEGER NOT NULL,
                end_line INTEGER NOT NULL, end_column INTEGER NOT NULL,
                content TEXT, description TEXT);
            CREATE TABLE function_call(id INTEGER PRIMARY KEY, lhs_id INTEGER NOT NULL,
                rhs_id INTEGER NOT NULL, description TEXT,
                FOREIGN KEY(lhs_id) REFERENCES function(id),
                FOREIGN KEY(rhs_id) REFERENCES function(id));
            CREATE TABLE move_struct(id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
                name TEXT NOT NULL, generic_params TEXT NOT NULL, fields TEXT NOT NULL,
                FOREIGN KEY(contract_id) REFERENCES contract(id));
            CREATE TABLE contract_functions(id INTEGER PRIMARY KEY,
                contract_id INTEGER NOT NULL, function_id INTEGER NOT NULL,
                FOREIGN KEY(contract_id) REFERENCES contract(id),
                FOREIGN KEY(function_id) REFERENCES function(id));
            CREATE INDEX ix_function_call_lhs_id ON function_call(lhs_id);
            CREATE INDEX ix_function_call_rhs_id ON function_call(rhs_id);
            CREATE INDEX ix_move_struct_contract_id ON move_struct(contract_id);
            CREATE INDEX ix_contract_functions_contract_id ON contract_functions(contract_id);
            CREATE INDEX ix_contract_functions_function_id ON contract_functions(function_id);
            INSERT INTO contract VALUES(1, '0x1::suilend', 'sources/suilend.move',
                1, 1, 50, 1, 'module source', NULL);
            INSERT INTO function VALUES(1, '{fn1}', '', 'sources/suilend.move',
                10, 1, 19, 1, 'caller source', NULL);
            INSERT INTO function VALUES(2, '{fn2}', '', 'sources/suilend.move',
                20, 1, 30, 1, 'callee source', NULL);
            INSERT INTO contract_functions VALUES(1, 1, 1);
            INSERT INTO contract_functions VALUES(2, 1, 2);
            INSERT INTO function_call VALUES(1, {edge[0]}, {edge[1]}, 'gen call');
            INSERT INTO move_struct VALUES(1, 1, 'Cap', '[]', '[]');
            """
        )
    return db_path


def test_reassigned_export_ids_never_leave_stale_calls_edges(
    supervisor, monkeypatch, tmp_path: Path
):
    """CodeRabbit PKG-148 CR2 (6), A/B: the exporter assigns numeric ids with
    walk-order counters (movy export_call_graph.rs over all_modules_iter and the
    analysis.calls Vec; knowdit-repo-model 0.6.0 write_call_graph clears + re-inserts
    them), so a newer generation can REASSIGN a numeric id to a different function.
    A) reassigned ids: the package's old CALLS edges are deleted before the current
    generation's edges are merged, so no stale edge survives under the stable
    package_key.  B) stable ids: the same cycle re-merges the identical edge and loses
    nothing."""
    import os
    import sys

    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)

    runs: list[tuple[str, dict]] = []

    class FakeSingle:
        def __init__(self, data):
            self._data = data

        def __getitem__(self, key):
            return self._data.get(key, 0)

    class FakeResult:
        def __init__(self, data=None):
            self._data = data or {}

        def single(self):
            return FakeSingle(self._data)

    class FakeSession:
        def run(self, query, parameters=None, **kwargs):
            runs.append((query, dict(parameters or kwargs or {})))
            return FakeResult()

        def execute_write(self, work):
            # PKG-148 CR3 (3): DELETE+MERGE of the CALLS edges run inside ONE
            # execute_write transaction; the fake session doubles as the
            # transaction object so the recorded statement order stays identical.
            return work(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class FakeDriver:
        def session(self):
            return FakeSession()

        def close(self):
            return None

    monkeypatch.setitem(
        sys.modules,
        "neo4j",
        SimpleNamespace(GraphDatabase=SimpleNamespace(driver=lambda *a, **k: FakeDriver())),
    )
    monkeypatch.setattr(
        "edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
        lambda *a, **k: {"reachable": True, "uri": "bolt://fixture", "backend": "fixture_ab_test"},
    )

    # Generation A: id 2 is "old_callee"; A's true edge is 1 -> 2.
    gen_a = _export_generation_with_calls(
        analysis_dir / "suilend_20260101T000000Z.sqlite3",
        fn1="run",
        fn2="old_callee",
        edge=(1, 2),
    )
    # PKG-148 CR3 contract migration (stronger coverage): each synced generation
    # must now carry a persisted completion certificate (explicit legacy adoption
    # after full validation) -- an unknown generation is no longer released by default.
    assert supervisor._adopt_legacy_export_generation(str(gen_a)) is True
    first = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert first["source_sqlite_paths"] == [str(gen_a.resolve())]
    first_runs = list(runs)
    merge_calls_a = [
        params for query, params in first_runs if "MERGE (f1)-[:CALLS]->(f2)" in query
    ]
    assert merge_calls_a == [
        {
            "batch": [
                {
                    "caller": "movy-pkg:suilend:function:1",
                    "callee": "movy-pkg:suilend:function:2",
                }
            ]
        }
    ]

    # Generation B reassigns the numeric ids (id 2 is now "run", id 1 "new_callee")
    # and its true edge is 2 -> 1.  Without replacement, A's stale 1 -> 2 edge would
    # survive under the stable package_key attached to the reused node 2.
    gen_b = _export_generation_with_calls(
        analysis_dir / "suilend_20260102T000000Z.sqlite3",
        fn1="new_callee",
        fn2="run",
        edge=(2, 1),
    )
    assert supervisor._adopt_legacy_export_generation(str(gen_b)) is True
    runs.clear()
    second = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert second["source_sqlite_paths"] == [str(gen_b.resolve())]
    delete_entries = [(i, params) for i, (query, params) in enumerate(runs) if "DELETE r" in query]
    merge_entries = [(i, params) for i, (query, params) in enumerate(runs) if "MERGE (f1)-[:CALLS]->(f2)" in query]
    assert delete_entries and merge_entries
    assert delete_entries[0][0] < merge_entries[0][0]
    assert delete_entries[0][1]["prefixes"] == ["movy-pkg:suilend:"]
    merge_batch_b = merge_entries[0][1]["batch"]
    assert merge_batch_b == [
        {"caller": "movy-pkg:suilend:function:2", "callee": "movy-pkg:suilend:function:1"}
    ]
    assert {
        "caller": "movy-pkg:suilend:function:1",
        "callee": "movy-pkg:suilend:function:2",
    } not in merge_batch_b

    # B) stable ids across generations: the replace cycle is idempotent and the
    # current generation's edge set survives without loss.
    gen_c = _export_generation_with_calls(
        analysis_dir / "suilend_20260103T000000Z.sqlite3",
        fn1="run",
        fn2="old_callee",
        edge=(1, 2),
    )
    assert supervisor._adopt_legacy_export_generation(str(gen_c)) is True
    runs.clear()
    third = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert third["source_sqlite_paths"] == [str(gen_c.resolve())]
    merge_entries_c = [
        params for query, params in runs if "MERGE (f1)-[:CALLS]->(f2)" in query
    ]
    assert merge_entries_c == [
        {
            "batch": [
                {
                    "caller": "movy-pkg:suilend:function:1",
                    "callee": "movy-pkg:suilend:function:2",
                }
            ]
        }
    ]
    assert any(
        "DELETE r" in query and params["prefixes"] == ["movy-pkg:suilend:"]
        for query, params in runs
    )


# ---------------------------------------------------------------------------
# PKG-148 CR3 regressions: persistent export completion registry + fail-closed
# unknown-generation gate, explicit legacy adoption, adopted-export recycling
# reset, single-transaction Neo4j CALLS replacement, and the shared
# STRICT-SQLite-WAL Leontief-UCB1 bus contract for ipc/shadow_ipc_bus.sqlite3.
# ---------------------------------------------------------------------------


def test_export_completion_registry_persists_certificate_and_survives_restart(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR3 (1): Exit 0 + full validation persists a generation-bound
    completion certificate in the separate STRICT-SQLite registry.  A restarted
    supervisor (all in-memory gate state cleared) releases ONLY the certified
    generation; a newer unknown complete-looking snapshot and a partial (mid-flight)
    snapshot stay withheld fail-closed."""
    import os

    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    certified = _materialize_export_generation(
        analysis_dir / "suilend_20260101T000000Z.sqlite3", complete=True
    )
    unknown = _materialize_export_generation(
        analysis_dir / "suilend_20260102T000000Z.sqlite3", complete=True
    )
    partial = _materialize_export_generation(
        analysis_dir / "suilend_20260103T000000Z.sqlite3", complete=False
    )
    os.utime(certified, (1000.0, 1000.0))
    os.utime(unknown, (2000.0, 2000.0))
    os.utime(partial, (3000.0, 3000.0))

    target = "analysis_export_repo_info"
    argv = [
        "/usr/local/bin/movy",
        "analysis",
        "export-repo-info",
        "--package",
        str(tmp_path / "suilend"),
        "--database-url",
        f"sqlite://{certified}?mode=rwc",
    ]
    supervisor._WORKER_CHILD_TARGETS[99001] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99001] = list(argv)
    supervisor._WORKER_LAUNCH_ARGV[target] = list(argv)
    supervisor._WORKER_LAUNCH_ARGV_PID[target] = 99001
    supervisor._record_worker_child_exit(99001, 0)
    certified_key = supervisor._export_gate_key(str(certified))
    assert certified_key in supervisor._VALIDATED_EXPORT_DB_PATHS
    assert certified_key in supervisor._load_validated_export_gate_keys()

    # Registry discipline: STRICT WAL table with a monotonic write_seq.
    registry_path = supervisor._export_generation_registry_path()
    assert registry_path.is_file()
    with sqlite3.connect(f"file:{registry_path}?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table'"
            " AND name = 'movy_export_generation_certificate'"
        ).fetchone()[0]
        assert ddl is not None
        for fragment in (
            "generation_id TEXT PRIMARY KEY",
            "UNIQUE(write_seq)",
            "UNIQUE(gate_key)",
            "CHECK(status IN ('VALIDATED','UNPROVEN'))",
            "STRICT",
        ):
            assert fragment in ddl, fragment
        rows = conn.execute(
            "SELECT gate_key, status, write_seq, schema_version"
            " FROM movy_export_generation_certificate ORDER BY write_seq"
        ).fetchall()
    assert rows and all(r[1] == "VALIDATED" for r in rows)
    assert [r[2] for r in rows] == list(range(1, len(rows) + 1))

    # Supervisor restart: the in-memory gate state is gone; only the certified
    # generation is released -- the newer unknown and the partial snapshots stay
    # withheld fail-closed.
    supervisor.reset_worker_watchdog_state()
    eligible = supervisor._graph_writer_eligible_export_paths(
        [str(partial), str(unknown), str(certified)]
    )
    assert eligible == [str(certified)]
    assert supervisor.select_freshest_graph_sqlite_path() == str(certified)
    gate_logs = [str(call) for call in supervisor.log.call_args_list]
    assert any("without a persisted completion certificate" in entry for entry in gate_logs)


def test_export_gate_requires_certificates_only_for_generation_named_exports(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR3 boundary: only timestamped GENERATION names of the rotating
    export lifecycle require a persisted completion certificate.  A discovered DB
    with a foreign/static name is outside that lifecycle (adoption cannot certify
    it), so it keeps the pre-CR3 contract: the adapter's read-only snapshot
    validation remains its completeness guard, exactly like the ungated canonical
    candidates.  In-flight and unproven states still withhold every path."""
    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    generation_named = _materialize_export_generation(
        analysis_dir / "suilend_20260101T000000Z.sqlite3", complete=True
    )
    static_named = _materialize_export_generation(
        analysis_dir / "alpha-0123456789ab.sqlite3", complete=True
    )

    # The timestamped generation without a certificate stays withheld...
    assert supervisor._graph_writer_eligible_export_paths([str(generation_named)]) == []
    # ...while the non-generation-named static export stays eligible (adapter-validated).
    assert supervisor._graph_writer_eligible_export_paths([str(static_named)]) == [
        str(static_named)
    ]

    # The in-flight guard still withholds every path, regardless of naming.
    static_key = supervisor._export_gate_key(str(static_named))
    supervisor._INFLIGHT_EXPORT_DB_PATHS.add(static_key)
    assert supervisor._graph_writer_eligible_export_paths([str(static_named)]) == []
    supervisor._INFLIGHT_EXPORT_DB_PATHS.discard(static_key)


def test_legacy_export_adoption_requires_full_validation_fail_closed(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR3 (1): the EXPLICIT legacy adoption path releases a pre-registry
    generation only after full validation.  By default unknown and partial
    generations stay withheld; a misplaced or non-export file is rejected without
    any certificate; and adoption never overrides the in-flight gate for a
    generation a RUNNING export worker owns."""
    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)
    complete = _materialize_export_generation(
        analysis_dir / "suilend_20260101T000000Z.sqlite3", complete=True
    )
    partial = _materialize_export_generation(
        analysis_dir / "suilend_20260102T000000Z.sqlite3", complete=False
    )
    foreign = tmp_path / "foreign_suilend_20260103T000000Z.sqlite3"
    foreign.write_bytes(b"not-an-export")

    # Default (no adoption): unknown and partial generations are withheld.
    assert supervisor._graph_writer_eligible_export_paths([str(complete), str(partial)]) == []
    assert supervisor._load_validated_export_gate_keys() == set()

    # A complete legacy generation is adopted after FULL validation and released.
    assert supervisor._adopt_legacy_export_generation(str(complete)) is True
    assert supervisor._export_gate_key(str(complete)) in supervisor._load_validated_export_gate_keys()
    assert supervisor._graph_writer_eligible_export_paths([str(complete)]) == [str(complete)]

    # A misplaced foreign file is rejected without any certificate.
    assert supervisor._adopt_legacy_export_generation(str(foreign)) is False
    assert supervisor._export_gate_key(str(foreign)) not in supervisor._load_validated_export_gate_keys()

    # Adoption is an explicit operator decision and validates content only: the
    # mid-flight-shaped snapshot passes adapter validation, so the operator CAN
    # adopt it -- but the in-flight reservation still withholds any generation a
    # RUNNING export worker owns, even a certified one (defense in depth).
    partial_key = supervisor._export_gate_key(str(partial))
    assert supervisor._adopt_legacy_export_generation(str(partial)) is True
    supervisor._INFLIGHT_EXPORT_DB_PATHS.add(partial_key)
    assert supervisor._graph_writer_eligible_export_paths([str(partial)]) == []
    supervisor._INFLIGHT_EXPORT_DB_PATHS.discard(partial_key)
    assert supervisor._graph_writer_eligible_export_paths([str(partial)]) == [str(partial)]


def test_recycled_adopted_export_resets_reservation_and_replacement_gets_fresh_generation(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR3 (2): after EVERY recycling of an ADOPTED export worker the
    reserved_launch_argv reservation is reset, the recycled generation is marked
    unproven, and the replacement worker is spawned with a FRESH timestamped
    generation -- even though launch_argv_ready was already True and no local
    reservation existed before the adoption."""
    import os

    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    analysis_dir = tmp_path / "analysis"
    target = "analysis_export_repo_info"

    def export_command(db_path: Path) -> str:
        return (
            f"/usr/local/bin/movy analysis export-repo-info --package {package_dir.as_posix()} "
            f"--database-url sqlite://{db_path.as_posix()}?mode=rwc"
        )

    adopted_command = export_command(analysis_dir / "suilend_20260101T000000Z.sqlite3")
    replacement_command = export_command(analysis_dir / "suilend_20260102T000000Z.sqlite3")
    adopted_argv = shlex.split(adopted_command)

    # Pass 1 (supervisor restart): the RUNNING foreign export is adopted by its
    # stable package identity; no duplicate spawn, no prior local reservation.
    first = monitor(
        supervisor, monkeypatch, [ps_row(88001, adopted_command)], {target: replacement_command}
    )
    assert first[target]["status"] == "RUNNING"
    supervisor.subprocess.Popen.assert_not_called()
    assert supervisor._WORKER_LAUNCH_ARGV[target] == adopted_argv
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 88001

    # Pass 2: the adopted worker hits the hard RSS ceiling and is recycled.
    recycled = []
    monkeypatch.setattr(supervisor, "WORKER_HARD_MAX_RSS_GB", 1.0)
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda pid: 2.0)
    monkeypatch.setattr(
        supervisor,
        "_gracefully_recycle_worker",
        lambda pid, tgt, reason: recycled.append((pid, tgt, reason)) or True,
    )
    second = monitor(
        supervisor, monkeypatch, [ps_row(88001, adopted_command)], {target: replacement_command}
    )
    assert recycled and recycled[0][0] == 88001
    assert second[target]["status"] == "RECYCLED_RSS_HARD_GUARD"
    spawned = supervisor.subprocess.Popen.call_args[0][0]
    replacement_db = Path(
        spawned[spawned.index("--database-url") + 1][len("sqlite://"):].split("?")[0]
    )
    adopted_db = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    # The replacement runs a FRESH generation, never the recycled generation URL.
    assert replacement_db != adopted_db
    assert supervisor._WORKER_LAUNCH_ARGV[target] == list(spawned)
    adopted_key = os.path.normcase(os.path.abspath(str(adopted_db)))
    assert adopted_key in supervisor._FAILED_EXPORT_DB_PATHS
    assert adopted_key not in supervisor._VALIDATED_EXPORT_DB_PATHS
    replacement_key = os.path.normcase(os.path.abspath(str(replacement_db)))
    assert replacement_key in supervisor._INFLIGHT_EXPORT_DB_PATHS


def test_neo4j_calls_replacement_is_one_transaction_with_rollback_keep(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR3 (3): DELETE + MERGE of the package-scoped CALLS edges run in ONE
    execute_write transaction.  When the MERGE fails inside the transaction, the
    rollback keeps the previous generation's CALLS edges (the existing stock)
    intact; the session-level auto-commit path never sees a CALLS statement; and
    a healthy retry replaces the edge set atomically."""
    import sys

    supervisor.reset_worker_watchdog_state()
    analysis_dir = _isolate_graph_sync_paths(supervisor, monkeypatch, tmp_path)

    gen_a = _export_generation_with_calls(
        analysis_dir / "suilend_20260101T000000Z.sqlite3",
        fn1="run",
        fn2="old_callee",
        edge=(1, 2),
    )
    assert supervisor._adopt_legacy_export_generation(str(gen_a)) is True

    calls_store: set[tuple[str, str]] = set()
    fail_merge = {"active": False}
    tx_journal: list[tuple[str, dict]] = []
    execute_write_calls = {"count": 0}

    class FakeSingle:
        def __init__(self, data):
            self._data = data

        def __getitem__(self, key):
            return self._data.get(key, 0)

    class FakeResult:
        def __init__(self, data=None):
            self._data = data or {}

        def single(self):
            return FakeSingle(self._data)

    class FakeTx:
        def run(self, query, parameters=None, **kwargs):
            tx_journal.append((query, dict(parameters or kwargs or {})))
            if fail_merge["active"] and "MERGE (f1)-[:CALLS]->(f2)" in query:
                raise RuntimeError("simulated CALLS insert failure")
            return FakeResult()

    class TransactionalSession:
        def run(self, query, parameters=None, **kwargs):
            # Session-level auto-commit statements must never replace CALLS edges.
            assert "DELETE r" not in query, "CALLS DELETE escaped the write transaction"
            assert "MERGE (f1)-[:CALLS]->(f2)" not in query, "CALLS MERGE escaped the write transaction"
            return FakeResult()

        def execute_write(self, work):
            execute_write_calls["count"] += 1
            tx_journal.clear()
            try:
                work(FakeTx())
            except BaseException:
                tx_journal.clear()  # ROLLBACK: nothing from this transaction commits
                raise
            for query, params in tx_journal:  # COMMIT: apply atomically
                if "DELETE r" in query:
                    for caller, callee in list(calls_store):
                        if caller.startswith(tuple(params["prefixes"])):
                            calls_store.discard((caller, callee))
                elif "MERGE (f1)-[:CALLS]->(f2)" in query:
                    calls_store.update((e["caller"], e["callee"]) for e in params["batch"])
            tx_journal.clear()
            return FakeResult()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class FakeDriver:
        def session(self):
            return TransactionalSession()

        def close(self):
            return None

    monkeypatch.setitem(
        sys.modules,
        "neo4j",
        SimpleNamespace(GraphDatabase=SimpleNamespace(driver=lambda *a, **k: FakeDriver())),
    )
    monkeypatch.setattr(
        "edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
        lambda *a, **k: {"reachable": True, "uri": "bolt://fixture", "backend": "fixture_cr3_tx"},
    )

    edge_a = ("movy-pkg:suilend:function:1", "movy-pkg:suilend:function:2")
    edge_b = ("movy-pkg:suilend:function:2", "movy-pkg:suilend:function:1")

    # Sync 1 (healthy): the transaction commits DELETE+MERGE atomically.
    first = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert first["source_sqlite_paths"] == [str(gen_a.resolve())]
    assert first["neo4j_synced"] is True
    assert calls_store == {edge_a}
    assert execute_write_calls["count"] == 1

    # Sync 2 (insert failure): the MERGE fails inside the SAME transaction; the
    # rollback keeps the previous generation's CALLS edges (old stock) intact.
    gen_b = _export_generation_with_calls(
        analysis_dir / "suilend_20260102T000000Z.sqlite3",
        fn1="new_callee",
        fn2="run",
        edge=(2, 1),
    )
    assert supervisor._adopt_legacy_export_generation(str(gen_b)) is True
    fail_merge["active"] = True
    second = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert second["source_sqlite_paths"] == [str(gen_b.resolve())]
    assert second["neo4j_synced"] is False
    assert calls_store == {edge_a}  # the old stock survives the rolled-back replace
    assert execute_write_calls["count"] == 2
    fail_merge["active"] = False

    # Sync 3 (healthy retry of the same replacement): the atomic replace now
    # commits -- no stale edge from generation A survives under the package key.
    third = supervisor.sync_movy_graphs_to_neo4j_and_kuzu()
    assert third["neo4j_synced"] is True
    assert calls_store == {edge_b}


def test_registry_write_failure_keeps_certified_predecessor_and_skips_rotation(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR4 (1): rotation/cleanup runs ONLY after the completion certificate
    was persisted successfully.  When the registry write fails, the Exit-0-validated
    new generation keeps its in-memory release, but NO older generation is pruned:
    the certified predecessor stays on disk AND certified, so a supervisor restart
    never faces a withheld new generation whose certified predecessor was already
    rotated away.  A later successful certificate persistence rotates again."""
    import os
    from scripts.ops import movy_repo_info_graph_adapter as adapter

    supervisor.reset_worker_watchdog_state()
    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    predecessor = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    current = analysis_dir / "suilend_20260102T000000Z.sqlite3"
    successor = analysis_dir / "suilend_20260103T000000Z.sqlite3"
    predecessor.write_bytes(b"certified-predecessor")
    monkeypatch.setenv("SHADOW_MOVY_EXPORT_KEEP_PER_TARGET", "1")
    monkeypatch.setattr(supervisor, "_movy_per_package_analysis_dir", lambda: str(analysis_dir))
    monkeypatch.setattr(
        supervisor.os,
        "makedirs",
        lambda path, exist_ok=False: Path(path).mkdir(parents=True, exist_ok=exist_ok),
    )
    rows = {
        "contract": [(1, "suilend", "sources/suilend.move")],
        "function": [(1, "suilend::run", "", "sources/suilend.move")],
        "function_call": [],
        "move_struct": [],
        "contract_functions": [(1, 1)],
    }
    monkeypatch.setattr(
        adapter,
        "read_repo_info_graph_facts",
        lambda path: SimpleNamespace(source_path=str(path), reader_rows=lambda: rows),
    )
    target = "analysis_export_repo_info"

    def export_argv(db_path: Path):
        return [
            "/usr/local/bin/movy", "analysis", "export-repo-info",
            "--package", str(package_dir),
            "--database-url", f"sqlite://{db_path}?mode=rwc",
        ]

    # 1) The predecessor generation exits 0 + validates and its certificate
    #    persists: it becomes the certified predecessor generation.
    supervisor._WORKER_CHILD_TARGETS[99301] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99301] = export_argv(predecessor)
    supervisor._WORKER_LAUNCH_ARGV[target] = export_argv(predecessor)
    supervisor._record_worker_child_exit(99301, 0)
    pred_key = supervisor._export_gate_key(str(predecessor))
    assert pred_key in supervisor._VALIDATED_EXPORT_DB_PATHS
    assert pred_key in supervisor._load_validated_export_gate_keys()
    assert predecessor.is_file()

    # 2) The current generation validates, but the registry WRITE fails.
    current.write_bytes(b"validated-new")
    registry_path = supervisor._export_generation_registry_path()
    real_connect = sqlite3.connect

    def failing_registry_connect(database, *args, **kwargs):
        if not kwargs.get("uri") and os.path.normcase(os.path.abspath(str(database))) == os.path.normcase(
            os.path.abspath(str(registry_path))
        ):
            raise sqlite3.OperationalError("fixture registry write failure")
        return real_connect(database, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(supervisor.sqlite3, "connect", failing_registry_connect)
        supervisor._WORKER_CHILD_TARGETS[99302] = target
        supervisor._WORKER_CHILD_LAUNCH_ARGV[99302] = export_argv(current)
        supervisor._WORKER_LAUNCH_ARGV[target] = export_argv(current)
        supervisor._record_worker_child_exit(99302, 0)
        cur_key = supervisor._export_gate_key(str(current))
        # The in-memory release is kept (CR3 semantics), but no certificate exists...
        assert cur_key in supervisor._VALIDATED_EXPORT_DB_PATHS
        assert cur_key not in supervisor._load_validated_export_gate_keys()
        # ...and rotation/cleanup is skipped fail-closed: with keep=1 a successful
        # pass would have deleted the predecessor -- the CERTIFIED predecessor
        # generation survives the failed registry write.
        assert predecessor.is_file() and current.is_file()
        assert pred_key in supervisor._load_validated_export_gate_keys()
        held_logs = [str(call) for call in supervisor.log.call_args_list]
        assert any("EXPORT_ROTATE_HELD" in entry for entry in held_logs)

    # 3) Control: after a SUCCESSFUL certificate persistence the same rotation
    #    policy applies again -- the protected newest generation survives and the
    #    older generations (including the formerly kept predecessor) rotate.
    successor.write_bytes(b"validated-successor")
    supervisor._WORKER_CHILD_TARGETS[99303] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[99303] = export_argv(successor)
    supervisor._WORKER_LAUNCH_ARGV[target] = export_argv(successor)
    supervisor._record_worker_child_exit(99303, 0)
    succ_key = supervisor._export_gate_key(str(successor))
    assert succ_key in supervisor._load_validated_export_gate_keys()
    assert successor.is_file()
    assert not predecessor.exists() and not current.exists()


def test_recycled_owned_export_reaped_by_record_exit_still_gets_fresh_launch_argv(
    supervisor, monkeypatch, tmp_path: Path
):
    """PKG-148 CR4 (2): after EVERY export recycling the replacement gets a FRESH
    launch argv -- even when _record_worker_child_exit (reaped inside
    _gracefully_recycle_worker) has ALREADY removed the target's reservation in
    the same pass and launch_argv_ready is still True from the recycled
    generation's argv.  Only a RUNNING process keeps its argv: the recycled
    generation's exact --database-url must never be reused (the exporter rejects
    existing sqlite files, so a reused URL crash-loops the replacement)."""
    import os
    import time

    supervisor.reset_worker_watchdog_state()
    monkeypatch.setattr(supervisor, "_load_oneshot_state", lambda: {})
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    analysis_dir = tmp_path / "analysis"
    target = "analysis_export_repo_info"

    def export_command(db_path: Path) -> str:
        return (
            f"/usr/local/bin/movy analysis export-repo-info --package {package_dir.as_posix()} "
            f"--database-url sqlite://{db_path.as_posix()}?mode=rwc"
        )

    recycled_command = export_command(analysis_dir / "suilend_20260101T000000Z.sqlite3")
    replacement_command = export_command(analysis_dir / "suilend_20260102T000000Z.sqlite3")
    recycled_argv = shlex.split(recycled_command)

    # This supervisor OWNS the running export child (spawned in an earlier pass):
    # the reap inside the recycle is what removes the reservation (CR4 premise).
    child_state = {"exit": None}

    class FakePopen:
        pid = 88002

        def poll(self):
            return child_state["exit"]

    supervisor._STARTED_WORKER_CHILDREN[88002] = FakePopen()
    supervisor._WORKER_CHILD_TARGETS[88002] = target
    supervisor._WORKER_CHILD_LAUNCH_ARGV[88002] = list(recycled_argv)
    supervisor._WORKER_START_TS[88002] = time.time() - 7200.0
    supervisor._WORKER_LAUNCH_ARGV[target] = list(recycled_argv)
    supervisor._WORKER_LAUNCH_ARGV_PID[target] = 88002

    # Pass 1: the RUNNING process keeps its argv (no respawn, no fresh generation).
    first = monitor(
        supervisor, monkeypatch, [ps_row(88002, recycled_command)], {target: replacement_command}
    )
    assert first[target]["status"] == "RUNNING"
    supervisor.subprocess.Popen.assert_not_called()
    assert supervisor._WORKER_LAUNCH_ARGV[target] == recycled_argv
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 88002

    # Pass 2: the owned child hits the hard RSS ceiling and is recycled through the
    # REAL _gracefully_recycle_worker sequence (SIGTERM -> immediate reap), so
    # _record_worker_child_exit removes the reservation BEFORE the respawn decision.
    monkeypatch.setattr(supervisor, "WORKER_HARD_MAX_RSS_GB", 1.0)
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda pid: 2.0)

    def fake_kill(pid, sig):
        if sig == 0:
            if child_state["exit"] is not None:
                raise ProcessLookupError()
            return None
        child_state["exit"] = -15  # SIGTERM delivered: the owned child stops.

    monkeypatch.setattr(supervisor.os, "kill", fake_kill)
    second = monitor(
        supervisor, monkeypatch, [ps_row(88002, recycled_command)], {target: replacement_command}
    )
    assert second[target]["status"] == "RECYCLED_RSS_HARD_GUARD"

    # The replacement is spawned with the configured FRESH generation -- never the
    # recycled generation's URL (the pre-CR4 bug reused the reaped reservation).
    supervisor.subprocess.Popen.assert_called_once()
    spawned = supervisor.subprocess.Popen.call_args[0][0]
    spawned_db = Path(
        spawned[spawned.index("--database-url") + 1][len("sqlite://"):].split("?")[0]
    )
    recycled_db = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    replacement_db = analysis_dir / "suilend_20260102T000000Z.sqlite3"
    assert spawned_db == replacement_db
    assert spawned_db != recycled_db
    assert supervisor._WORKER_LAUNCH_ARGV[target] == list(spawned)
    assert supervisor._WORKER_LAUNCH_ARGV_PID[target] == 99001
    recycled_key = os.path.normcase(os.path.abspath(str(recycled_db)))
    assert recycled_key in supervisor._FAILED_EXPORT_DB_PATHS
    assert recycled_key not in supervisor._VALIDATED_EXPORT_DB_PATHS
    assert recycled_key not in supervisor._INFLIGHT_EXPORT_DB_PATHS
    replacement_key = os.path.normcase(os.path.abspath(str(replacement_db)))
    assert replacement_key in supervisor._INFLIGHT_EXPORT_DB_PATHS
