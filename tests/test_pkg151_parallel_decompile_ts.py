from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from edge_memory import tree_sitter_move_ingest as tmi
from scripts.ops import vm2_static_decompile_loop as loop


def _grammar_fixture(path: Path) -> Path:
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    header[4] = 2
    header[5] = 1
    header[16:18] = (3).to_bytes(2, "little")
    header[18:20] = (62).to_bytes(2, "little")
    path.write_bytes(header)
    return path


def _fake_runtime(language_factory, parser_factory=None):
    class FakeParser:
        def __init__(self, language=None):
            self.language = language

    return SimpleNamespace(
        Language=language_factory,
        Parser=parser_factory or FakeParser,
        LANGUAGE_VERSION=15,
        MIN_COMPATIBLE_LANGUAGE_VERSION=13,
        __version__="test-runtime",
    )


def test_native_language_uses_raw_c_void_p_and_unversioned_abi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    grammar = _grammar_fixture(tmp_path / "move.so")
    seen: list[object] = []

    class FakeLanguage:
        abi_version = 15
        semantic_version = None
        name = "move"

        def __init__(self, pointer):
            seen.append(pointer)

    runtime = _fake_runtime(FakeLanguage)
    monkeypatch.setitem(sys.modules, "tree_sitter", runtime)
    monkeypatch.setattr(tmi, "load_grammar_library", lambda _path: (0x1234, {"snapshot": {}}))
    parser, info = tmi.load_move_parser(grammar)
    assert isinstance(seen[0], ctypes.c_void_p)
    assert seen[0].value == 0x1234
    assert parser.language.__class__ is FakeLanguage
    assert info["language_construction"] == "ctypes-c_void_p"
    assert info["grammar_semantic_version"] == "abi_15_unversioned"
    assert info["tree_sitter_abi"] == 15


@pytest.mark.parametrize(("abi", "name"), [(12, "move"), (16, "move"), (15, "rust")])
def test_native_language_rejects_bad_abi_and_grammar_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, abi: int, name: str
) -> None:
    grammar = _grammar_fixture(tmp_path / "move.so")

    class FakeLanguage:
        semantic_version = None

        def __init__(self, _pointer):
            self.abi_version = abi
            self.name = name

    runtime = _fake_runtime(FakeLanguage)
    monkeypatch.setitem(sys.modules, "tree_sitter", runtime)
    monkeypatch.setattr(tmi, "load_grammar_library", lambda _path: (0x1234, {"snapshot": {}}))
    with pytest.raises(tmi.MoveTreeSitterUnavailable):
        tmi.load_move_parser(grammar)


def test_systemd_pythonpath_bootstrap_contains_installed_and_repo_roots() -> None:
    assert str(loop.REPO_ROOT) in sys.path
    assert "/opt/shadow/current" in sys.path
    assert "/opt/shadow/current/src" in sys.path


def test_skry_inventory_suppresses_only_llm_rules_and_keeps_datalog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "demo"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
    listing = "\n".join([
        "Available rules (3):",
        "  oracle-stale [HIGH]",
        "  llm-oracle-check [LLM]",
        "  manual-prompt [LLM] - Paste JSON response",
    ])
    commands: list[list[str]] = []
    environments: list[dict[str, str]] = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        commands.append(cmd)
        if cmd == [loop.SKRY_BIN, "--list-rules"]:
            return {"rc": 0, "stdout": listing, "stderr": "", "out_len": len(listing), "err_tail": ""}
        environments.append(env)
        payload = json.dumps({"violations": [
            {"rule": "oracle-stale", "severity": "high", "function": "demo::price"},
            {"rule": "llm-oracle-check", "severity": "high", "function": "demo::price"},
        ]})
        return {"rc": 1, "stdout": "Paste JSON response\n" + payload, "stderr": "", "out_len": len(payload), "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    inventory = loop.load_skry_rule_inventory()
    assert inventory["deterministic_rules"] == ["oracle-stale"]
    assert set(inventory["llm_rules"]) == {"llm-oracle-check", "manual-prompt"}
    result = loop.run_skry_target(target, rule_inventory=inventory)
    scan_command = commands[-1]
    suppressed = {scan_command[i + 1] for i, arg in enumerate(scan_command[:-1]) if arg == "--suppress-rule"}
    assert "--skip-tests" in scan_command
    assert "llm-oracle-check" in suppressed
    assert "manual-prompt" in suppressed
    assert "oracle-stale" not in suppressed
    assert [item["rule"] for item in result["findings"]] == ["oracle-stale"]
    assert environments[0]["SKRY_NO_LLM"] == "1"
    assert "Paste JSON response" not in scan_command


def test_parallel_targets_are_bounded_and_preserve_order(monkeypatch: pytest.MonkeyPatch) -> None:
    active = 0
    maximum = 0
    guard = threading.Lock()

    def fake_process(target: Path):
        nonlocal active, maximum
        with guard:
            active += 1
            maximum = max(maximum, active)
        time.sleep(0.025)
        with guard:
            active -= 1
        return {"target": target.name}

    monkeypatch.setattr(loop, "process_target", fake_process)
    targets = [Path(f"target-{index}") for index in range(6)]
    results = loop.run_parallel_targets(targets, max_workers=2)
    assert maximum == 2
    assert [item["target"] for item in results] == [target.name for target in targets]


def test_ladybug_file_lock_serializes_cycles_and_is_reentrant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock_calls = 0
    active = 0
    maximum = 0
    guard = threading.Lock()

    @contextmanager
    def fake_flock(_root, _name, *, blocking=True):
        nonlocal lock_calls
        assert blocking is True
        with guard:
            lock_calls += 1
        yield True

    def fake_ingest(_root, _database, **kwargs):
        nonlocal active, maximum
        # This nested acquisition must not flock a second descriptor.
        with tmi.ladybug_writer_lock(kwargs["ipc_root"]):
            with guard:
                active += 1
                maximum = max(maximum, active)
            time.sleep(0.03)
            with guard:
                active -= 1
        return {"status": "OK_TREE_SITTER"}

    monkeypatch.setattr(tmi, "private_flock", fake_flock)
    monkeypatch.setattr(tmi, "ingest_move_sources", fake_ingest)
    monkeypatch.setattr(loop, "STATUS_PATH", tmp_path / "status.json")
    monkeypatch.setattr(loop, "IPC_REVELA_DIR", tmp_path / "revela")
    monkeypatch.setattr(loop, "IPC_DISASM_SOURCE_DIR", tmp_path / "disassembled")
    targets = []
    for name in ("one", "two"):
        target = tmp_path / name
        (target / "sources").mkdir(parents=True)
        (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
        targets.append(target)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(loop.run_tree_sitter_ingest_cycle, targets))
    assert all(result["status"] == "OK" for result in results)
    assert maximum == 1
    assert lock_calls == 2


def test_skry_skip_tests_can_be_disabled_for_older_wrapper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "demo"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
    commands = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        commands.append(cmd)
        return {"rc": 0, "stdout": json.dumps({"findings": []}), "stderr": "", "out_len": 2, "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.run_skry_target(target, rule_inventory={"llm_rules": [], "skip_tests_supported": False})
    assert result["skip_tests"] is False
    assert "--skip-tests" not in commands[0]
