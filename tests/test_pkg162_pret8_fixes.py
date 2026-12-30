"""PKG-162 pre-T8 fixes: Design- & Testvertrag (framework-engineer, Coordinator-Triage 29.12.).
P0-1: warm fuzz fleet never self-terminates on a Movy-internal --time-limit.
P1-7: WAL watcher keeps row-authoritative semantics; the inotify wake-up is a hint only.
Isolierte Tests, keine Produktiv-Writes, keine VM-Zugriffe. E2=0/E3=0/full_loop_accepted=false."""
import importlib.util
import os
import sqlite3
import time

import pytest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _load_module(relpath: str, name: str):
    path = os.path.join(_REPO, relpath)
    if not os.path.isfile(path):
        pytest.skip(f"module file missing: {relpath}")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:  # heavy optional deps unavailable on this host
        pytest.skip(f"module import failed: {type(exc).__name__}: {exc}")
    return mod


orch = _load_module(os.path.join("scripts", "movy_dual_solver_sync_orchestrator.py"), "pkg162_orch")


def test_pkg162_p01_default_omits_time_limit(monkeypatch):
    monkeypatch.delenv("SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS", raising=False)
    assert orch._warm_fuzz_time_limit_arg(3600) == ""


def test_pkg162_p01_env_opt_in_bounded(monkeypatch):
    monkeypatch.setenv("SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS", "120")
    assert orch._warm_fuzz_time_limit_arg(3600) == "--time-limit 120 "


@pytest.mark.parametrize("bad", ["abc", "0", "-5", "1.5"])
def test_pkg162_p01_invalid_env_fails_closed(monkeypatch, bad):
    monkeypatch.setenv("SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS", bad)
    with pytest.raises(ValueError):
        orch._warm_fuzz_time_limit_arg(3600)


def test_pkg162_p01_multi_role_fleet_commands_have_no_time_limit(monkeypatch):
    monkeypatch.delenv("SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS", raising=False)
    builder = getattr(orch, "build_multi_role_movy_commands", None)
    if builder is None:
        pytest.skip("build_multi_role_movy_commands not present at this revision")
    commands = builder()
    fuzz_cmds = [c for c in commands.values() if "sui fuzz" in c]
    assert fuzz_cmds, "expected at least one movy sui fuzz fleet command"
    offenders = [c for c in fuzz_cmds if "--time-limit" in c]
    assert not offenders, offenders


def test_pkg162_p01_multi_role_fleet_env_opt_in(monkeypatch):
    monkeypatch.setenv("SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS", "90")
    builder = getattr(orch, "build_multi_role_movy_commands", None)
    if builder is None:
        pytest.skip("build_multi_role_movy_commands not present at this revision")
    commands = builder()
    fuzz_cmds = [c for c in commands.values() if "sui fuzz" in c]
    assert fuzz_cmds
    assert all("--time-limit 90" in c for c in fuzz_cmds)


daemon = _load_module(os.path.join("scripts", "ops", "shadow_multi_graph_feedback_daemon.py"), "pkg162_daemon")


def _make_bus(tmp_path):
    import pathlib
    bus = pathlib.Path(tmp_path) / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(bus)
    con.execute("CREATE TABLE ipc_validation_queue (job_id TEXT PRIMARY KEY, primary_tool TEXT)")
    con.commit()
    con.close()
    return bus


def test_pkg162_p17_wakeup_without_rows_creates_no_event(tmp_path):
    bus = _make_bus(tmp_path)
    state = {}
    result = daemon._wait_for_validation_queue_change(bus, state, timeout_secs=0.4, poll_interval_secs=0.05)
    assert result["new_job_ids"] == []
    assert result["reason"] == "interval"
    assert state["trigger_generation"] == 0


def test_pkg162_p17_new_rows_detected_exactly_once(tmp_path):
    bus = _make_bus(tmp_path)
    state = {}
    # Contract: the FIRST observation establishes the high-watermark, so rows that
    # already exist are startup backlog and are NOT misreported as fresh events.
    baseline = daemon._wait_for_validation_queue_change(
        bus, state, timeout_secs=0.2, poll_interval_secs=0.05
    )
    assert baseline["new_job_ids"] == []
    con = sqlite3.connect(bus)
    con.execute("INSERT INTO ipc_validation_queue (job_id, primary_tool) VALUES ('j1', 'skry')")
    con.commit()
    con.close()
    result = daemon._wait_for_validation_queue_change(bus, state, timeout_secs=2.0, poll_interval_secs=0.05)
    assert result["new_job_ids"] == ["j1"]
    assert result["reason"] == "new_validation_queue_entries"
    # Second call with no new rows must NOT re-report j1 (no double counting).
    result2 = daemon._wait_for_validation_queue_change(bus, state, timeout_secs=0.3, poll_interval_secs=0.05)
    assert result2["new_job_ids"] == []
    assert result2["reason"] == "interval"
    assert state["trigger_generation"] == 1


def test_pkg162_p17_wakeup_helper_fallback_is_bounded_and_safe(tmp_path):
    import pathlib
    bus = pathlib.Path(tmp_path) / "bus.sqlite3"
    bus.write_text("x", encoding="utf-8")
    started = time.monotonic()
    daemon._wal_inotify_wakeup(bus, 0.05, 0.3)
    elapsed = time.monotonic() - started
    assert 0.03 <= elapsed <= 2.0
