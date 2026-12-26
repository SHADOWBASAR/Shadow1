from __future__ import annotations

import gc
import hashlib
import json
import os
import sys
import time
import weakref
from contextlib import contextmanager
from pathlib import Path

import pytest

from edge_memory import tree_sitter_move_ingest as tmi
from scripts.ops import vm2_static_decompile_loop as loop


class _FakeNode:
    def __init__(
        self,
        node_type: str,
        start_byte: int,
        end_byte: int,
        children: list["_FakeNode"] | None = None,
    ) -> None:
        self.type = node_type
        self.start_byte = start_byte
        self.end_byte = end_byte
        self.start_point = (0, start_byte)
        self.is_named = True
        self.is_error = False
        self.has_error = False
        self.children = children or []
        self.named_children = self.children


class _FakeTree:
    def __init__(self, root_node: _FakeNode) -> None:
        self.root_node = root_node


class _RecordingEngine:
    def __init__(self, *args, **kwargs) -> None:
        self.ast_nodes: list[dict] = []
        self.cpg_nodes: list[dict] = []
        self.cfg_blocks: list[dict] = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def upsert_ast_node(self, record: dict) -> None:
        self.ast_nodes.append(record)

    def upsert_cpg_node(self, record: dict) -> None:
        self.cpg_nodes.append(record)

    def upsert_cfg_block(self, record: dict) -> None:
        self.cfg_blocks.append(record)

    def _upsert_knowledge_node(self, *args, **kwargs) -> None:
        return None

    def _exec(self, *args, **kwargs) -> None:
        return None


def test_tree_sitter_ingest_aborts_when_source_changes_after_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "sources"
    source_root.mkdir()
    source = source_root / "demo.move"
    original = b"module 0x1::demo { public fun original(): u64 { 11 } }"
    changed = b"module 0x1::demo { public fun replaced(): u64 { 999 } }"
    source.write_bytes(original)

    number_start = original.rindex(b"11")
    number = _FakeNode("number", number_start, number_start + 2)
    root = _FakeNode("module", 0, len(original), [number])
    tree = _FakeTree(root)
    parse_inputs: list[bytes] = []

    class RecordingParser:
        def parse(self, raw: bytes):
            parse_inputs.append(raw)
            return tree

    engines: list[_RecordingEngine] = []

    def engine_factory(*args, **kwargs):
        engine = _RecordingEngine(*args, **kwargs)
        engines.append(engine)
        return engine

    @contextmanager
    def fake_writer_lock(*args, **kwargs):
        # Simulate a concurrent update once the writer lock is acquired. The
        # locked digest pass must abort before constructing the graph engine.
        source.write_bytes(changed)
        yield True

    monkeypatch.setattr(tmi, "load_move_parser", lambda *args: (RecordingParser(), {"status": "VALIDATED"}))
    monkeypatch.setattr(tmi, "LadybugGraphEngine", engine_factory)
    monkeypatch.setattr(tmi, "ladybug_writer_lock", fake_writer_lock)

    with pytest.raises(tmi.MoveTreeSitterSourceChanged, match="changed after preflight"):
        tmi.ingest_move_sources(
            source_root,
            tmp_path / "fixture.lbug",
            ipc_root=tmp_path / "ipc",
            require_tree_sitter=True,
        )

    assert parse_inputs == [original]
    assert engines == []
    assert not (tmp_path / "fixture.lbug").exists()
    assert not list((tmp_path / "ipc").glob("move_ingest_preflight_*"))


def test_tree_sitter_ingest_processes_one_disk_snapshot_and_tree_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "sources"
    source_root.mkdir()
    sources = [
        b"module 0x1::alpha { public fun first(): u64 { 11 } }",
        b"module 0x1::beta { public fun second(): u64 { 22 } }",
    ]
    for name, raw in zip(("alpha.move", "beta.move"), sources, strict=True):
        (source_root / name).write_bytes(raw)

    class SnapshotParser:
        def __init__(self) -> None:
            self.parse_digests: list[str] = []
            self.tree_refs: list[weakref.ReferenceType[_FakeTree]] = []

        def parse(self, raw: bytes):
            gc.collect()
            assert all(ref() is None for ref in self.tree_refs), "previous syntax tree is still retained"
            self.parse_digests.append(hashlib.sha256(raw).hexdigest())
            tree = _FakeTree(_FakeNode("module", 0, len(raw)))
            self.tree_refs.append(weakref.ref(tree))
            return tree

    parser = SnapshotParser()
    engines: list[_RecordingEngine] = []

    def engine_factory(*args, **kwargs):
        engine = _RecordingEngine(*args, **kwargs)
        engines.append(engine)
        return engine

    @contextmanager
    def fake_writer_lock(*args, **kwargs):
        yield True

    monkeypatch.setattr(tmi, "load_move_parser", lambda *args: (parser, {"status": "VALIDATED"}))
    monkeypatch.setattr(tmi, "LadybugGraphEngine", engine_factory)
    monkeypatch.setattr(tmi, "ladybug_writer_lock", fake_writer_lock)

    result = tmi.ingest_move_sources(
        source_root,
        tmp_path / "fixture.lbug",
        ipc_root=tmp_path / "ipc",
        require_tree_sitter=True,
    )

    expected_digests = [hashlib.sha256(raw).hexdigest() for raw in sources]
    assert result["status"] == "OK_TREE_SITTER"
    assert result["stats"]["tree_sitter_files_parsed"] == 2
    assert result["stats"]["files_ingested"] == 2
    assert parser.parse_digests == expected_digests + expected_digests
    assert len(engines) == 1
    engine = engines[0]
    records = engine.ast_nodes + engine.cpg_nodes + engine.cfg_blocks
    assert records
    assert {record["content_digest"] for record in records} == set(expected_digests)
    assert [record["function_name"] for record in engine.cpg_nodes] == ["first", "second"]
    gc.collect()
    assert all(ref() is None for ref in parser.tree_refs)
    assert not list((tmp_path / "ipc").glob("move_ingest_preflight_*"))


def _install_process_target_fakes(monkeypatch: pytest.MonkeyPatch) -> tuple[list[str], list[str]]:
    facts_targets: list[str] = []
    knowdit_targets: list[str] = []
    monkeypatch.setattr(loop, "decompile_target_mvs", lambda target: {
        "fns_by_mod": {}, "revela_ok": 0, "disasm_v7": 0,
    })
    monkeypatch.setattr(loop, "compute_w2_version_skew", lambda *args: [
        {"rule": "W2_VERSION_SKEW", "severity": "HIGH", "module": "demo"}
    ])
    monkeypatch.setattr(loop, "run_skry_target", lambda target: {
        "rc": 1,
        "status": "OK",
        "outcome": "FINDINGS",
        "findings": [{"rule": "oracle-stale", "severity": "HIGH", "module": "demo"}],
        "scanned_dirs": ["sources"],
        "err_tail": "",
        "error": "",
        "runs": [],
        "suppressed_rules": [],
        "skip_tests": True,
    })
    monkeypatch.setattr(loop, "run_tree_sitter_ingest_cycle", lambda target: {
        "status": "OK", "results": [], "errors": [],
    })
    monkeypatch.setattr(loop, "run_movescanner_6ir", lambda target: {
        "status": "OK",
        "mode": "movescanner_native_v6",
        "native_status": "OK",
        "detector_rc": 0,
        "detector_attempted": True,
        "detector_status": "OK",
        "findings": [{"rule": "cap-leak", "severity": "CRITICAL", "module": "demo"}],
        "findings_count": 1,
        "graph_nodes": 1,
        "graph_edges": 0,
        "irs": {},
        "fallback": {"status": "NOT_REQUESTED"},
        "bytecode": {"total": 1},
        "technical_error": False,
        "error": "",
    })

    def fake_facts(target_name: str, *args):
        facts_targets.append(target_name)
        return []

    def fake_knowdit(target: Path):
        knowdit_targets.append(target.name)
        return "SKIPPED_TEST"

    monkeypatch.setattr(loop, "write_static_kuzu_facts", fake_facts)
    monkeypatch.setattr(loop, "maybe_run_knowdit_neo4j", fake_knowdit)
    monkeypatch.setattr(loop, "_SKRY_RULE_INVENTORY", {"gate_status": "OK"})
    return facts_targets, knowdit_targets


def test_process_target_preserves_committed_enqueues_and_other_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts_targets, knowdit_targets = _install_process_target_fakes(monkeypatch)

    def fake_enqueue(target_name: str, items: list[dict], source_tool: str, db_path=None) -> int:
        if target_name == "bad":
            if source_tool == "MoveScanner":
                raise RuntimeError("validation queue unavailable")
            return 1
        return 0

    monkeypatch.setattr(loop, "enqueue_high_findings", fake_enqueue)
    targets = [tmp_path / "bad", tmp_path / "good"]
    for target in targets:
        target.mkdir()

    results = loop.run_parallel_targets(targets, max_workers=1)

    assert [result["target"] for result in results] == ["bad", "good"]
    bad, good = results
    assert bad["status"] == "ERROR"
    assert bad["enqueue_status"] == "ERROR"
    assert bad["skry"]["enqueued_high"] == 1
    assert bad["move_scanner"]["enqueued_high"] == 0
    assert bad["enqueued_skew"] == 1
    assert bad["enqueued_total"] == 2
    assert bad["enqueue_errors"] == [{
        "source_tool": "MoveScanner",
        "error_type": "RuntimeError",
        "error": "validation queue unavailable",
    }]
    assert good["status"] == "OK"
    assert good["enqueue_status"] == "OK"
    assert good["enqueue_errors"] == []
    assert facts_targets == ["bad", "good"]
    assert knowdit_targets == ["bad", "good"]


def test_enqueue_database_helper_remains_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        loop.enqueue_high_findings(
            "demo",
            [{"rule": "oracle-stale", "severity": "HIGH"}],
            "Skry",
            db_path=tmp_path / "missing.sqlite3",
        )


@pytest.mark.parametrize("scanner_status", ["DETECTOR_RC_2", "DETECTOR_PARSE_ERROR", "SKIPPED_LIMIT"])
def test_gate_movescanner_failures_are_never_top_level_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scanner_status: str
) -> None:
    _install_process_target_fakes(monkeypatch)
    monkeypatch.setattr(loop, "run_movescanner_6ir", lambda target: {
        "status": scanner_status,
        "mode": "movescanner_native_v6",
        "native_status": scanner_status,
        "detector_rc": 2 if scanner_status == "DETECTOR_RC_2" else 0,
        "detector_attempted": scanner_status != "SKIPPED_LIMIT",
        "detector_status": scanner_status,
        "findings": [],
        "findings_count": None,
        "graph_nodes": None,
        "graph_edges": None,
        "irs": {},
        "fallback": {"status": "NOT_REQUESTED"},
        "bytecode": {"total": 1},
        "technical_error": True,
        "error": "synthetic scanner gate failure",
    })
    monkeypatch.setattr(loop, "enqueue_high_findings", lambda *args, **kwargs: 0)
    target = tmp_path / "demo"
    target.mkdir()
    monkeypatch.setattr(loop, "TARGETS_DIR", tmp_path)
    for name in ("STATUS_PATH", "HEARTBEAT_PATH", "GATE_STATUS_PATH", "SKEW_REPORT_PATH"):
        monkeypatch.setattr(loop, name, tmp_path / f"{name.lower()}.json")
    monkeypatch.setattr(loop, "load_skry_rule_inventory", lambda: {
        "rule_count": 1,
        "rules_status": "OK",
        "list_rules_rc": 0,
        "rules_error": "",
        "gate_status": "OK",
    })
    monkeypatch.setattr(sys, "argv", ["vm2_static_decompile_loop.py", "--once"])

    loop.main()

    gate = json.loads(loop.GATE_STATUS_PATH.read_text(encoding="utf-8"))
    assert gate["status"] == "DEGRADED"
    assert gate["movescanner_status"] == scanner_status
    assert gate["movescanner_findings"] is None
    assert gate["movescanner_error"]


def test_movescanner_resolves_relative_bytecode_dir_for_every_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = Path("demo")
    bytecode = tmp_path / target / "bytecode_modules" / "pool.mv"
    bytecode.parent.mkdir(parents=True)
    bytecode.write_bytes(loop.MOVE_MAGIC_BYTES + bytes([6, 0, 0, 0]) + b"\x00" * 24)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    commands: list[list[str]] = []

    def fake_run_safe(cmd: list[str], *args, **kwargs):
        commands.append(cmd)
        return {
            "rc": 0,
            "stdout": '{"findings": []}' if cmd[-1] == "detector" else "",
            "stderr": "",
            "err_tail": "",
        }

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)

    result = loop.run_movescanner_6ir(target)

    assert result["status"] == "OK"
    assert result["retention"]["status"] == "OK"
    assert len(commands) == 1 + len(loop.IR_TYPES)
    expected_bc_dir = bytecode.parent.resolve()
    for command in commands:
        assert command[-1] in {"detector", "printer"}
        assert "--scan" not in command
        assert "--package" not in command
        actual_bc_dir = Path(command[command.index("-p") + 1])
        assert actual_bc_dir.is_absolute()
        assert actual_bc_dir == expected_bc_dir


def test_movescanner_retention_prunes_only_old_target_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "demo"
    bytecode = target / "bytecode_modules" / "pool.mv"
    bytecode.parent.mkdir(parents=True)
    bytecode.write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
    ir_root = tmp_path / "irs"
    run_root = ir_root / target.name
    run_root.mkdir(parents=True)

    old_runs: list[Path] = []
    for index in range(3):
        run = run_root / f"run_old{index}"
        run.mkdir()
        (run / "diagnostic.txt").write_text(f"old-{index}", encoding="utf-8")
        old_timestamp = time.time() - 4 * 60 * 60 + index
        os.utime(run, (old_timestamp, old_timestamp))
        old_runs.append(run)

    recent = run_root / "run_recent"
    recent.mkdir()
    (recent / "diagnostic.txt").write_text("keep", encoding="utf-8")
    diagnostics = run_root / "diagnostics"
    diagnostics.mkdir()
    (diagnostics / "keep.txt").write_text("keep", encoding="utf-8")
    prefixed_file = run_root / "run_not_a_directory"
    prefixed_file.write_text("keep", encoding="utf-8")
    other_target_run = ir_root / "other" / "run_old0"
    other_target_run.mkdir(parents=True)
    old_timestamp = time.time() - 4 * 60 * 60
    os.utime(other_target_run, (old_timestamp, old_timestamp))

    monkeypatch.setattr(loop, "IR_WORK_DIR", ir_root)
    monkeypatch.setattr(loop, "MOVESCANNER_RUN_RETENTION_COUNT", 2)
    monkeypatch.setattr(loop, "MOVESCANNER_RUN_MIN_AGE_SECONDS", 60 * 60)
    monkeypatch.setattr(loop, "disassemble_standalone_mv", lambda *args, **kwargs: {
        "ok": True,
        "rc": 0,
        "stdout": "// Move bytecode v7\nmodule 0x1.pool { public swap(): u64 { B0: 0: Ret } }\n",
        "version": 7,
        "err": "",
    })

    result = loop.run_movescanner_6ir(target)

    current_run = Path(result["output_dir"])
    assert current_run.is_dir()
    assert current_run.is_absolute()
    assert Path(result["fallback"]["results"][0]["path"]).is_file()
    assert all(not run.exists() for run in old_runs)
    assert recent.is_dir()
    assert (recent / "diagnostic.txt").read_text(encoding="utf-8") == "keep"
    assert (diagnostics / "keep.txt").is_file()
    assert prefixed_file.is_file()
    assert other_target_run.is_dir()
    assert set(result["retention"]["removed"]) == {run.name for run in old_runs}
    assert current_run.name in result["retention"]["retained"]
    assert result["retention"]["status"] == "OK"
