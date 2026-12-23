"""Test-only ps snapshots; no Movy launch, production logs, or data writes."""

import importlib.util
import io
import json
import shlex
import sqlite3
import subprocess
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
    assert callable(kwargs["preexec_fn"])
    kwargs["preexec_fn"]()
    supervisor.os.setpgrp.assert_called_once()
    assert result["test_dead"]["pid"] == 99001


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


def test_checkpoint_341905794_pyth_objects_and_w10_w9_movy_controls(supervisor, tmp_path: Path):
    assert supervisor.MAINNET_LATEST_CHECKPOINT == 341905794
    assert supervisor.MAINNET_LATEST_EPOCH == 1302
    assert supervisor.PARALLAX_RPC == "http://127.0.0.1:9005"
    # Verified Mainnet Pyth PriceInfoObject IDs (grpc-status: 0 on :9005 CP 341905794)
    assert "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab" in supervisor.CANONICAL_ROOT_OBJECTS
    assert "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37" in supervisor.CANONICAL_ROOT_OBJECTS
    for target, cmd in supervisor.TARGET_COMMANDS.items():
        assert "--checkpoint 341905794" in cmd, target
        assert "-r http://127.0.0.1:9005" in cmd, target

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
    monkeypatch.setattr(supervisor, "SHADOW_UNIFIED_SQLITE", str(stale_db))
    monkeypatch.setattr(supervisor, "MOVY_ANALYSIS_SQLITE", str(fresh_db))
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
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda pid: 21.5 if pid == 7101 else 1.2)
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
    assert "hard_rss=21.50GB>=20.0GB" in recycled_calls[0][2]

    # Fast 5s sweep also catches an immediate 22.0 GB spike without waiting 60s
    recycled_calls.clear()
    monkeypatch.setattr(supervisor, "_read_proc_rss_gb", lambda pid: 22.0)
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
    assert recycled and recycled[0][0] == 8101
    assert result["legacy_stale_worker"]["status"] == "ROTATED_OUT"
    assert supervisor.subprocess.Popen.call_count == 4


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




