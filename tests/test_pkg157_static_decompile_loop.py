from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from scripts.ops import vm2_static_decompile_loop as loop


def _completed(payload: dict, *, reaped: bool = True) -> dict:
    return {
        "rc": 0,
        "stdout": json.dumps(payload) + "\n",
        "stderr": "",
        "err_tail": "",
        "timed_out": False,
        "pid": 123,
        "reaped": reaped,
    }


def _writer_payload(file_count: int) -> dict:
    return {
        "status": "OK_TREE_SITTER",
        "backend": "tree_sitter_move",
        "parser": {"status": "TREE_SITTER_MOVE_VALIDATED"},
        "stats": {
            "files_seen": file_count,
            "files_total": file_count,
            "files_deferred": 0,
            "files_ingested": file_count,
            "tree_sitter_files_parsed": file_count,
            "functions_merged": file_count,
            "ast_nodes_merged": file_count * 2,
            "ast_child_edges_merged": file_count,
            "cfg_blocks_merged": file_count,
        },
        "written_at": "2026-12-26T00:00:00Z",
    }


def _reader_payload(*, with_edges: bool = True) -> dict:
    count = 1 if with_edges else 0
    return {
        "status": "EMBEDDED_SYNCED",
        "mode": "read_only_verified",
        "counts": {
            "target_cpg_nodes": count,
            "target_ast_of_function_edges": count,
            "target_cfg_of_function_edges": count,
            "target_ast_child_edges": count,
            "economic_nodes": 0,
            "producer_to_propagator_edges": 0,
            "propagator_to_monetizer_edges": 0,
        },
    }


def test_reaped_subprocess_roundtrip_uses_real_process() -> None:
    result = loop._run_reaped_subprocess(
        [sys.executable, "-c", "import json; print(json.dumps({'ok': True}))"],
        timeout=5.0,
    )
    assert result["rc"] == 0
    assert result["reaped"] is True
    assert result["timed_out"] is False
    assert json.loads(result["stdout"]) == {"ok": True}


def test_reaped_subprocess_timeout_reaps_real_child() -> None:
    started = time.monotonic()
    result = loop._run_reaped_subprocess(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        timeout=0.2,
    )
    assert time.monotonic() - started < 5.0
    assert result["rc"] == -1
    assert result["timed_out"] is True
    assert result["reaped"] is True


def _posix_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").split()[2]
    except (FileNotFoundError, IndexError, PermissionError):
        return False
    return state != "Z"


@pytest.mark.skipif(os.name == "nt", reason="POSIX process-group semantics")
def test_timeout_kills_grandchild_in_same_process_group() -> None:
    worker = (
        "import subprocess,sys,time; "
        "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        "print(child.pid,flush=True); time.sleep(60)"
    )
    result = loop._run_reaped_subprocess(
        [sys.executable, "-c", worker],
        timeout=0.5,
    )
    assert result["timed_out"] is True
    grandchild_pid = int(result["stdout"].splitlines()[0])
    deadline = time.monotonic() + 3.0
    while _posix_pid_alive(grandchild_pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _posix_pid_alive(grandchild_pid)


def test_isolated_ingest_processes_every_batch_and_reads_back(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "sources"
    for index in range(5):
        source = root / f"module_{index}.move"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(
            f"module 0x1::module_{index} {{ public fun value(): u64 {{ {index} }} }}",
            encoding="utf-8",
        )
    writer_calls = 0
    reader_calls = 0
    seen_relative: list[str] = []

    def fake_runner(cmd: list[str], **kwargs):
        nonlocal writer_calls, reader_calls
        if "-m" in cmd:
            writer_calls += 1
            view_root = Path(cmd[cmd.index("--source-root") + 1])
            files = sorted(view_root.rglob("*.move"))
            seen_relative.extend(str(path.relative_to(view_root)) for path in files)
            return _completed(_writer_payload(len(files)))
        reader_calls += 1
        request = json.loads(kwargs["input_text"])
        assert request["target"] == "demo"
        return _completed(_reader_payload())

    monkeypatch.setattr(loop, "_run_reaped_subprocess", fake_runner)
    monkeypatch.setattr(loop, "_LADYBUG_BATCH_YIELD_SECONDS", 0.0)
    result = loop._run_ladybug_ingest_isolated(
        root,
        tmp_path / "fixture.lbug",
        ipc_root=tmp_path / "ipc",
        target="demo",
        max_files=None,
        batch_size=2,
    )
    assert writer_calls == 3
    assert reader_calls == 1
    assert sorted(seen_relative) == [f"module_{index}.move" for index in range(5)]
    assert result["stats"]["files_ingested"] == 5
    assert result["stats"]["files_total"] == 5
    assert result["stats"]["files_deferred"] == 0
    assert result["writer_processes_reaped"] == 3
    assert result["reader_verification"]["process_reaped"] is True
    assert result["cpg_store_status"] == "EMBEDDED_SYNCED"


def test_isolated_ingest_rejects_missing_target_edges(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "sources"
    root.mkdir()
    (root / "demo.move").write_text(
        "module 0x1::demo { public fun value(): u64 { 1 } }",
        encoding="utf-8",
    )
    calls = iter([
        _completed(_writer_payload(1)),
        _completed(_reader_payload(with_edges=False)),
    ])
    monkeypatch.setattr(loop, "_run_reaped_subprocess", lambda *args, **kwargs: next(calls))
    with pytest.raises(RuntimeError, match="LADYBUG_READBACK_MISSING:target_cpg_nodes"):
        loop._run_ladybug_ingest_isolated(
            root,
            tmp_path / "fixture.lbug",
            ipc_root=tmp_path / "ipc",
            target="demo",
            max_files=None,
            batch_size=1,
        )


def test_parallel_targets_propagate_isolation_without_leaking_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[bool] = []

    def fake_process(target: Path) -> dict:
        observed.append(loop._LADYBUG_INGEST_ISOLATED.get())
        return {"target": target.name}

    monkeypatch.setattr(loop, "process_target", fake_process)
    results = loop.run_parallel_targets(
        [Path("one"), Path("two")],
        max_workers=1,
        isolate_ladybug=True,
    )
    assert [result["target"] for result in results] == ["one", "two"]
    assert observed == [True, True]
    assert loop._LADYBUG_INGEST_ISOLATED.get() is False


def test_main_once_enables_isolated_ladybug_workers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    targets = tmp_path / "targets"
    (targets / "demo").mkdir(parents=True)
    captured: dict[str, bool] = {}

    def fake_parallel(_targets, *, isolate_ladybug=False):
        captured["isolate_ladybug"] = isolate_ladybug
        return []

    monkeypatch.setattr(loop, "TARGETS_DIR", targets)
    monkeypatch.setattr(loop, "_SKRY_RULE_INVENTORY", {"llm_rules": [], "skip_tests_supported": True})
    monkeypatch.setattr(loop, "run_parallel_targets", fake_parallel)
    monkeypatch.setattr(loop, "load_skry_rule_inventory", lambda: {"rule_count": 0})
    monkeypatch.setattr(loop, "emit_json_event", lambda *args, **kwargs: {})
    monkeypatch.setattr(sys, "argv", ["vm2_static_decompile_loop.py", "--once"])
    loop._main_impl()
    assert captured["isolate_ladybug"] is True
