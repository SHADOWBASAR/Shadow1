"""Test-only ps snapshots; no Movy launch, production logs, or data writes."""

import importlib.util
import io
import shlex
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
    return module


def command(target):
    return f"/usr/local/bin/movy sui fuzz -o /mnt/disks/shadow-data/movy_runs/{target}/output_latest --time-limit 86400"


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
    assert list(processes) == [2002]
    assert processes[2002]["output_dir"].endswith("/test_worker/output_latest")


def test_eight_native_workers_with_shells_allow_two_missing_restarts(supervisor, monkeypatch):
    targets = {f"test_worker_{i}": command(f"test_worker_{i}") for i in range(10)}
    rows = []
    for i, cmd in enumerate(list(targets.values())[:8]):
        rows.extend([ps_row(2100 + i * 2, f"/bin/sh -c {cmd}"), ps_row(2101 + i * 2, cmd)])
    # These shells survived, but their actual fuzz workers are gone.
    rows.extend(ps_row(2200 + i, f"/bin/sh -c {cmd}") for i, cmd in enumerate(list(targets.values())[8:]))
    result = monitor(supervisor, monkeypatch, rows, targets)
    assert [result[target]["status"] for target in targets] == ["RUNNING"] * 8 + ["RESTARTED"] * 2
    assert supervisor.subprocess.Popen.call_count == 2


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
    assert args == (shlex.split(cmd),)
    assert args[0][-3:] == ["/test fixtures/Move package", "--install-dir", "/test fixtures/builds;literal"]
    assert kwargs["shell"] is False
    assert kwargs["stderr"] == supervisor.subprocess.STDOUT
    assert kwargs["preexec_fn"] is supervisor.os.setpgrp
    assert result["test_dead"]["pid"] == 99001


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
    assert values["--checkpoint"] == "342286025"
    assert values["--epoch"] == "1303"
    assert values["--epoch-ms"] == "1793971010672"
    assert values["--onchains"].split(",") == supervisor.VERIFIED_ONCHAINS
    assert values["--histories"] == values["--onchains"]
    assert values["--objects"].split(",") == ["0xfeed", "0xbeef", *supervisor.CANONICAL_ROOT_OBJECTS]
    supervisor.subprocess.Popen.assert_not_called()


def test_configured_workers_do_not_repeat_graphql_deployment_aliases(supervisor):
    for target, cmd in supervisor.TARGET_COMMANDS.items():
        argv = shlex.split(cmd)
        assert sum(arg in ("-g", "--graphql-deployment") for arg in argv) <= 1, target
