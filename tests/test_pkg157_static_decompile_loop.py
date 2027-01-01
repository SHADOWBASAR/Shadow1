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


def test_skry_no_llm_worker_requires_and_uses_real_metadata(tmp_path, monkeypatch):
    target = tmp_path / "demo"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
    monkeypatch.setattr(loop, "_skry_no_llm_worker_available", lambda: True)
    metadata = {
        "no_llm": True,
        "selected_rule_count": 2,
        "selected_rules": ["double-init", "unused-arg"],
        "excluded_llm_rules": ["missing-transfer"],
        "excluded_feature_rules": {"version-check-missing": ["version"]},
    }
    payload = json.dumps({"findings": []})
    commands = []

    def fake_run_safe(command, **kwargs):
        commands.append(command)
        return {
            "rc": 0,
            "stdout": payload,
            "stderr": loop._SKRY_NO_LLM_METADATA_PREFIX + json.dumps(metadata),
            "err_tail": "",
            "out_len": len(payload),
        }

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.run_skry_target(target)
    assert result["status"] == "OK"
    assert result["execution_mode"] == "native_no_llm_worker"
    assert result["no_llm"]["verified"] is True
    assert result["no_llm"]["selected_rule_count"] == 2
    assert commands[0][1:2] == ["-c"]
    assert "--suppress-rule" not in commands[0]


def test_skry_no_llm_worker_missing_metadata_fails_closed(tmp_path, monkeypatch):
    target = tmp_path / "demo"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
    monkeypatch.setattr(loop, "_skry_no_llm_worker_available", lambda: True)
    monkeypatch.setattr(loop, "run_safe", lambda *args, **kwargs: {
        "rc": 0,
        "stdout": json.dumps({"findings": []}),
        "stderr": "",
        "err_tail": "",
        "out_len": 2,
    })
    result = loop.run_skry_target(target)
    assert result["status"] == "NO_LLM_METADATA_MISSING"
    assert result["outcome"] == "ERROR"
    assert result["no_llm"]["verified"] is False


def test_process_target_is_functional_with_complete_fail_closed_v7_fallback(tmp_path, monkeypatch):
    target = tmp_path / "query"
    target.mkdir()
    monkeypatch.setattr(loop, "decompile_target_mvs", lambda *args: {
        "fns_by_mod": {},
        "revela_ok": 0,
        "disasm_v7": 2,
        "revela_enum_unsupported": 0,
        "revela_v7_capability": {"status": "NOT_V7_CAPABLE"},
    })
    monkeypatch.setattr(loop, "compute_w2_version_skew", lambda *args: [])
    monkeypatch.setattr(loop, "run_skry_target", lambda *args: {
        "rc": 0,
        "status": "OK",
        "findings": [],
        "scanned_dirs": ["disassembled_source"],
        "err_tail": "",
        "error": "",
        "runs": [],
        "execution_mode": "native_no_llm_worker",
        "no_llm": {"verified": True},
    })
    monkeypatch.setattr(loop, "run_tree_sitter_ingest_cycle", lambda *args: {
        "status": "OK", "results": [], "errors": [],
    })
    monkeypatch.setattr(loop, "run_movescanner_6ir", lambda *args: {
        "status": "UNSUPPORTED_BYTECODE_V7",
        "mode": "sui_disassemble_v7_fallback",
        "native_status": "NOT_RUN_UNSUPPORTED_BYTECODE_V7",
        "native_modules_total": 0,
        "native_detector_modules_ok": 0,
        "detector_rc": None,
        "detector_attempted": False,
        "detector_status": "NOT_RUN_UNSUPPORTED_BYTECODE_V7",
        "findings": [],
        "findings_count": None,
        "graph_nodes": None,
        "graph_edges": None,
        "irs": {},
        "fallback": {"status": "OK", "files": 2},
        "bytecode": {"unsupported": [{"file": "a.mv"}, {"file": "b.mv"}], "invalid": []},
        "technical_error": False,
        "error": "",
    })
    monkeypatch.setattr(loop, "enqueue_high_findings", lambda *args: 0)
    monkeypatch.setattr(loop, "write_static_kuzu_facts", lambda *args: [])
    monkeypatch.setattr(loop, "maybe_run_knowdit_neo4j", lambda *args: "SKIPPED_NO_NEO4J_PASSWORD")
    monkeypatch.setattr(loop, "_SKRY_RULE_INVENTORY", {"gate_status": "OK"})
    result = loop.process_target(target)
    assert result["status"] == "OK_WITH_LIMITATIONS"
    assert result["functional"] is True
    assert "MOVESCANNER_NATIVE_V7_UNPROVEN_SUI_DISASSEMBLY_COMPLETE" in result["limitations"]
    assert "REVELA_NATIVE_V7_UNKNOWN_VERSION_SUI_DISASSEMBLY_COMPLETE" in result["limitations"]
    assert "KNOWDIT_SKIPPED_NO_NEO4J_PASSWORD" in result["limitations"]


def test_incomplete_v7_fallback_is_not_a_functional_limitation():
    result = {
        "status": "UNSUPPORTED_BYTECODE_V7",
        "bytecode": {"unsupported": [{"file": "a.mv"}, {"file": "b.mv"}], "invalid": []},
        "fallback": {"status": "ERROR", "files": 1},
        "native_modules_total": 0,
    }
    assert loop._fail_closed_movescanner_limitations(result) == []


def test_ir_error_with_complete_batch_detector_is_a_documented_limitation():
    result = {
        "status": "UNSUPPORTED_BYTECODE_V7",
        "bytecode": {"unsupported": [{"file": "a.mv"}, {"file": "b.mv"}], "invalid": []},
        "fallback": {"status": "OK", "files": 2},
        "native_status": "IR_ERROR",
        "native_modules_total": None,
        "native_batch_failure": None,
        "detector_rc": 0,
        "graph_valid": True,
        "findings_count": 0,
    }
    limitations = loop._fail_closed_movescanner_limitations(result)
    assert "MOVESCANNER_NATIVE_V7_UNPROVEN_SUI_DISASSEMBLY_COMPLETE" in limitations
    assert "MOVESCANNER_NATIVE_CFG_IR_PARTIAL_DETECTOR_COMPLETE" in limitations
    result["graph_valid"] = False
    assert loop._fail_closed_movescanner_limitations(result) == []
