from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from edge_memory import tree_sitter_move_ingest as tmi
from scripts.ops import vm2_static_decompile_loop as loop


def _target_with_source(tmp_path: Path, name: str = "demo") -> Path:
    target = tmp_path / name
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text(
        "module 0x1::demo { public fun price(): u64 { 7 } }",
        encoding="utf-8",
    )
    return target


def _bytecode(path: Path, version: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(loop.MOVE_MAGIC_BYTES + bytes([version, 0, 0, 0]) + b"\x00" * 24)


def _create_queue_db(db_path: Path) -> None:
    con = sqlite3.connect(str(db_path))
    con.execute(
        """
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL UNIQUE,
            property_id TEXT NOT NULL,
            target_protocol TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            checkpoint INTEGER NOT NULL,
            primary_tool TEXT NOT NULL,
            primary_family TEXT NOT NULL,
            secondary_tool TEXT,
            secondary_family TEXT,
            witness_families_mask INTEGER NOT NULL DEFAULT 0,
            non_vacuous_verified INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
            status TEXT NOT NULL CHECK (status IN ('PENDING','CLAIMED','VERIFIED_E2','VERIFIED_E3','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
            patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
            patched_control TEXT NOT NULL DEFAULT 'NOT_RUN',
            evidence_tier TEXT NOT NULL DEFAULT 'E1',
            net_delta_usd REAL NOT NULL DEFAULT 0.0,
            patched_profit_usd REAL,
            bayes_confidence REAL NOT NULL DEFAULT 0.0,
            verifier_signoff INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
            claimed_by TEXT,
            lease_until_ms INTEGER,
            created_at_ms INTEGER NOT NULL,
            updated_at_ms INTEGER NOT NULL
        ) STRICT
        """
    )
    con.commit()
    con.close()


def test_skry_rc1_da_json_skip_tests_and_high_critical_wal_enqueue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _target_with_source(tmp_path)
    payload = json.dumps({"violations": [
        {"rule": "oracle-stale", "severity": "high", "function": "demo::price"},
        {"rule": "generic-type-mismatch", "severity": "critical", "function": "demo::price"},
        {"rule": "unused-arg", "severity": "low", "function": "demo::price"},
    ]})
    commands: list[list[str]] = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        commands.append(cmd)
        return {"rc": 1, "stdout": "AST preamble\n" + payload, "stderr": "", "out_len": len(payload), "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.run_skry_target(target)
    assert result["status"] == "OK"
    assert result["rc"] == 1
    assert len(result["findings"]) == 3
    # PKG171 (PKG-165-T3 contract): the scan prepends ["-r", SKRY_RULES_DIR]
    # whenever the rules dir exists (service WorkingDirectory independence;
    # true on the VM2 host, absent on Windows CI runners).
    expected_cmd = [loop.SKRY_BIN]
    if loop.SKRY_RULES_DIR.is_dir():
        expected_cmd += ["-r", str(loop.SKRY_RULES_DIR)]
    expected_cmd += [
        str(target / "sources"),
        "-da",
        "-o",
        "json",
        "--skip-tests",
    ]
    assert commands[0][: len(expected_cmd)] == expected_cmd

    db_path = tmp_path / "shadow_ipc_bus.sqlite3"
    _create_queue_db(db_path)
    enq = loop.enqueue_high_findings(target.name, result["findings"], "Skry", db_path=db_path)
    assert enq == 2
    con = sqlite3.connect(str(db_path))
    assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    rows = con.execute(
        "SELECT primary_tool, status, evidence_tier FROM ipc_validation_queue"
    ).fetchall()
    con.close()
    assert len(rows) == 2
    assert all(row == ("Skry", "PENDING", "E1") for row in rows)


def test_process_target_skry_high_finding_enqueues_through_real_wal_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _target_with_source(tmp_path)
    payload = json.dumps({"violations": [
        {"rule": "oracle-stale", "severity": "critical", "function": "demo::price"}
    ]})
    monkeypatch.setattr(loop, "run_safe", lambda *args, **kwargs: {
        "rc": 1, "stdout": payload, "stderr": "", "out_len": len(payload), "err_tail": "",
    })
    monkeypatch.setattr(loop, "decompile_target_mvs", lambda *args: {
        "fns_by_mod": {}, "revela_ok": 0, "disasm_v7": 0,
    })
    monkeypatch.setattr(loop, "compute_w2_version_skew", lambda *args: [])
    monkeypatch.setattr(loop, "run_tree_sitter_ingest_cycle", lambda *args: {
        "status": "OK", "results": [], "errors": [],
    })
    monkeypatch.setattr(loop, "run_movescanner_6ir", lambda *args: {
        "status": "SKIPPED_NO_BYTECODE", "mode": "not_applicable", "detector_rc": None,
        "detector_attempted": False, "findings": [], "findings_count": None,
        "graph_nodes": None, "graph_edges": None, "irs": {},
    })
    monkeypatch.setattr(loop, "write_static_kuzu_facts", lambda *args: [])
    monkeypatch.setattr(loop, "maybe_run_knowdit_neo4j", lambda *args: "SKIPPED_TEST")
    monkeypatch.setattr(loop, "_SKRY_RULE_INVENTORY", {"gate_status": "OK"})
    db_path = tmp_path / "shadow_ipc_bus.sqlite3"
    _create_queue_db(db_path)
    monkeypatch.setattr(loop, "IPC_DB_PATH", db_path)

    result = loop.process_target(target)
    assert result["status"] == "OK"
    assert result["skry"]["outcome"] == "FINDINGS"
    assert result["skry"]["enqueued_high"] == 1
    assert result["enqueued_total"] == 1
    con = sqlite3.connect(str(db_path))
    assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    row = con.execute(
        "SELECT primary_tool, target_module, target_function, status, evidence_tier "
        "FROM ipc_validation_queue"
    ).fetchone()
    con.close()
    assert row == ("Skry", "demo", "price", "PENDING", "E1")


def test_skry_rc0_valid_empty_json_is_a_real_successful_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _target_with_source(tmp_path)
    monkeypatch.setattr(loop, "run_safe", lambda *args, **kwargs: {
        "rc": 0,
        "stdout": '{"findings": []}',
        "stderr": "",
        "out_len": 16,
        "err_tail": "",
    })
    result = loop.run_skry_target(target)
    assert result["status"] == "OK"
    assert result["outcome"] == "NO_FINDINGS"
    assert result["rc"] == 0
    assert result["findings"] == []


@pytest.mark.parametrize(
    ("rc", "stdout", "expected"),
    [
        (0, "not-json", "PARSE_ERROR"),
        (0, '{"findings": []} trailing-garbage', "PARSE_ERROR"),
        (1, "{broken", "PARSE_ERROR"),
        (2, json.dumps({"findings": [{"rule": "oracle-stale", "severity": "high"}]}), "RC_2"),
        (-1, "", "TIMEOUT"),
        (-2, "", "SPAWN_ERROR"),
    ],
)
def test_skry_technical_failures_are_never_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rc: int, stdout: str, expected: str
) -> None:
    target = _target_with_source(tmp_path)
    monkeypatch.setattr(
        loop,
        "run_safe",
        lambda *args, **kwargs: {
            "rc": rc,
            "stdout": stdout,
            "stderr": "spawn failed" if rc == -2 else "",
            "out_len": len(stdout),
            "err_tail": "spawn failed" if rc == -2 else "",
        },
    )
    result = loop.run_skry_target(target)
    assert result["status"] == expected
    assert result["status"] != "OK"
    assert result["findings"] == []
    assert result["runs"][0]["status"] == expected


def test_process_target_rc2_is_degraded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = _target_with_source(tmp_path)
    monkeypatch.setattr(loop, "decompile_target_mvs", lambda *args: {
        "fns_by_mod": {}, "revela_ok": 0, "disasm_v7": 0,
    })
    monkeypatch.setattr(loop, "compute_w2_version_skew", lambda *args: [])
    monkeypatch.setattr(loop, "run_skry_target", lambda *args: {
        "rc": 2, "status": "RC_2", "findings": [], "scanned_dirs": ["sources"],
        "err_tail": "usage", "error": "usage", "runs": [],
    })
    monkeypatch.setattr(loop, "run_tree_sitter_ingest_cycle", lambda *args: {
        "status": "OK", "results": [], "errors": [],
    })
    monkeypatch.setattr(loop, "run_movescanner_6ir", lambda *args: {
        "status": "OK", "mode": "movescanner_native_v6", "detector_rc": 0,
        "findings": [], "findings_count": 0, "graph_nodes": 0, "graph_edges": 0, "irs": {},
    })
    monkeypatch.setattr(loop, "enqueue_high_findings", lambda *args: 0)
    monkeypatch.setattr(loop, "write_static_kuzu_facts", lambda *args: [])
    monkeypatch.setattr(loop, "maybe_run_knowdit_neo4j", lambda *args: "SKIPPED_TEST")
    monkeypatch.setattr(loop, "_SKRY_RULE_INVENTORY", {"gate_status": "OK"})
    result = loop.process_target(target)
    assert result["status"] == "DEGRADED"
    assert result["skry"]["status"] == "RC_2"
    assert result["skry"]["gate_status"] == "RC_2"

    monkeypatch.setattr(loop, "TARGETS_DIR", target.parent)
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
    heartbeat = json.loads(loop.HEARTBEAT_PATH.read_text(encoding="utf-8"))
    assert gate["status"] == "DEGRADED"
    assert gate["skry_status"] == "RC_2"
    assert heartbeat["status"] == "DEGRADED"


def test_movescanner_detector_subcommand_and_real_v6_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "demo"
    _bytecode(target / "bytecode_modules" / "pool.mv", 6)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(loop, "IR_TYPES", [])
    commands: list[list[str]] = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        commands.append(cmd)
        output = Path(cmd[cmd.index("-o") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"findings": [
            {"detector": "cap-leak", "severity": "critical", "module": "pool", "function": "swap"}
        ]}), encoding="utf-8")
        return {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "OK"
    assert result["mode"] == "movescanner_native_v6"
    assert result["detector_attempted"] is True
    assert result["findings_count"] == 1
    assert commands[0][-2:] == ["-n", "detector"]
    assert commands[0].index("-p") < commands[0].index("detector")
    assert "--scan" not in commands[0]
    assert "--package" not in commands[0]


def test_movescanner_detector_valid_empty_findings_is_a_real_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "demo"
    _bytecode(target / "bytecode_modules" / "pool.mv", 6)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(loop, "IR_TYPES", [])

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        output = Path(cmd[cmd.index("-o") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text('{"findings": []}', encoding="utf-8")
        return {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "OK"
    assert result["detector_attempted"] is True
    assert result["findings_count"] == 0



def test_movescanner_valid_graph_only_is_a_real_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "demo"
    _bytecode(target / "bytecode_modules" / "pool.mv", 6)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(loop, "IR_TYPES", [])

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        output = Path(cmd[cmd.index("-o") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.with_name(output.stem + "_graph.json").write_text(
            json.dumps({"nodes": [{"type": "Module", "id": "pool"}], "edges": []}),
            encoding="utf-8",
        )
        return {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "OK"
    assert result["detector_status"] == "OK"
    assert result["detector_output_mode"] == "graph_only"
    assert result["graph_valid"] is True
    assert result["findings_count"] == 0
    assert result["graph_nodes"] == 1
    assert result["graph_edges"] == 0


@pytest.mark.parametrize(
    ("rc", "stdout", "expected_status"),
    [
        (2, '{"findings": []}', "DETECTOR_RC_2"),
        (0, "not-json", "DETECTOR_PARSE_ERROR"),
        (0, '{"findings": []} trailing-garbage', "DETECTOR_PARSE_ERROR"),
        (0, "", "DETECTOR_PARSE_ERROR"),
    ],
)
def test_movescanner_exit_parse_and_empty_success_are_never_ok(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rc: int,
    stdout: str,
    expected_status: str,
) -> None:
    target = tmp_path / "demo"
    _bytecode(target / "bytecode_modules" / "pool.mv", 6)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(loop, "IR_TYPES", [])
    monkeypatch.setattr(loop, "run_safe", lambda *args, **kwargs: {
        "rc": rc,
        "stdout": stdout,
        "stderr": "usage" if rc == 2 else "",
        "out_len": len(stdout),
        "err_tail": "usage" if rc == 2 else "",
    })

    result = loop.run_movescanner_6ir(target)

    assert result["status"] == expected_status
    assert result["status"] != "OK"
    assert result["technical_error"] is True
    assert result["findings_count"] is None
    assert result["findings"] == []
    assert result["error"]


def test_movescanner_v7_uses_honest_sui_disassembly_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "cetus_clmm"
    _bytecode(target / "bytecode_modules" / "pool.mv", 7)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")

    def forbidden_native(*args, **kwargs):
        raise AssertionError("v7 must not be sent to the v6 MoveScanner deserializer")

    monkeypatch.setattr(loop, "run_safe", forbidden_native)
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda path, timeout=20: {
            "ok": True,
            "rc": 0,
            "stdout": "// Move bytecode v7\nmodule 0x1.pool { public swap(): u64 { B0: 0: Ret } }\n",
            "version": 7,
            "err": "",
        },
    )
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "UNSUPPORTED_BYTECODE_V7"
    assert result["mode"] == "sui_disassemble_v7_fallback"
    assert result["detector_attempted"] is False
    assert result["findings_count"] is None
    assert result["findings_count"] != 0
    assert result["fallback"]["status"] == "OK"
    assert result["fallback"]["files"] == 1
    assert result["fallback"]["bytes"] > 0
    assert Path(result["fallback"]["results"][0]["path"]).is_file()


def test_movescanner_v7_fallback_failure_is_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "cetus_clmm"
    _bytecode(target / "bytecode_modules" / "pool.mv", 7)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda path, timeout=20: {"ok": False, "rc": 2, "stdout": "", "version": 7, "err": "usage"},
    )
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "UNSUPPORTED_BYTECODE_V7"
    assert result["fallback"]["status"] == "ERROR"
    assert result["technical_error"] is True
    assert result["findings_count"] is None
    assert "SUI_DISASSEMBLE_RC_2" in result["error"]


@pytest.mark.parametrize("stdout", ["", "Fail to deserialize"])
def test_movescanner_v7_fallback_rejects_empty_or_invalid_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stdout: str
) -> None:
    target = tmp_path / "cetus_clmm"
    _bytecode(target / "bytecode_modules" / "pool.mv", 7)
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda path, timeout=20: {
            "ok": True,
            "rc": 0,
            "stdout": stdout,
            "version": 7,
            "err": "",
        },
    )

    result = loop.run_movescanner_6ir(target)

    assert result["status"] == "UNSUPPORTED_BYTECODE_V7"
    assert result["fallback"]["status"] == "ERROR"
    assert result["fallback"]["files"] == 0
    assert result["fallback"]["bytes"] == 0
    assert result["technical_error"] is True
    assert result["findings_count"] is None
    assert "EMPTY_OR_INVALID_DISASSEMBLY" in result["error"]
    assert not list(Path(result["output_dir"]).rglob("*.asm"))


def test_cetus_decompile_and_ingest_have_no_default_40_file_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "cetus_clmm"
    bytecode = target / "bytecode_modules"
    revela = target / "revela_decompiled"
    bytecode.mkdir(parents=True)
    revela.mkdir()
    for index in range(45):
        name = f"module_{index:02d}"
        _bytecode(bytecode / f"{name}.mv", 6)
        (revela / f"{name}.move").write_text(
            f"module 0x1::{name} {{ public fun value(): u64 {{ {index} }} }}",
            encoding="utf-8",
        )
    result = loop.decompile_target_mvs(
        target,
        ipc_revela_root=tmp_path / "ipc_revela",
        ipc_disasm_root=tmp_path / "ipc_disasm",
    )
    assert result["mv_total"] == 45
    assert result["mv_processed"] == 45
    assert result["mv_deferred"] == 0
    assert result["revela_ok"] == 45
    assert result["modules_indexed"] == 45

    class FakeEngine:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def upsert_ast_node(self, *args):
            return None

        def upsert_cpg_node(self, *args):
            return None

        def upsert_cfg_block(self, *args):
            return None

        def _upsert_knowledge_node(self, *args, **kwargs):
            return None

        def _exec(self, *args, **kwargs):
            return None

    monkeypatch.setattr(tmi, "LadybugGraphEngine", FakeEngine)
    monkeypatch.setattr(
        tmi,
        "load_move_parser",
        lambda *args: (_ for _ in ()).throw(tmi.MoveTreeSitterUnavailable("fixture unavailable")),
    )
    ingested = tmi.ingest_move_sources(
        revela,
        tmp_path / "fixture.lbug",
        ipc_root=tmp_path / "ipc",
        target="cetus_clmm",
    )
    assert ingested["stats"]["files_total"] == 45
    assert ingested["stats"]["files_ingested"] == 45
    assert ingested["stats"]["files_deferred"] == 0


def test_tree_sitter_cycle_requires_real_parser_and_passes_no_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _target_with_source(tmp_path, "cetus_clmm")
    monkeypatch.setattr(loop, "STATUS_PATH", tmp_path / "ipc" / "status.json")
    monkeypatch.setattr(loop, "IPC_REVELA_DIR", tmp_path / "revela")
    monkeypatch.setattr(loop, "IPC_DISASM_SOURCE_DIR", tmp_path / "disassembled")
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(tmp_path / "fixture.lbug"))
    monkeypatch.delenv("SHADOW_TREE_SITTER_INGEST_MAX_FILES", raising=False)
    captured = {}

    def fake_ingest(*args, **kwargs):
        captured.update(kwargs)
        return {
            "status": "OK_TREE_SITTER",
            "stats": {"files_ingested": 1, "ast_nodes_merged": 4, "ast_child_edges_merged": 3},
        }

    monkeypatch.setattr(tmi, "ingest_move_sources", fake_ingest)
    result = loop.run_tree_sitter_ingest_cycle(target)
    assert result["status"] == "OK"
    assert result["files_ingested"] == 1
    assert result["ast_nodes_merged"] == 4
    assert captured["require_tree_sitter"] is True
    assert captured["max_files"] is None


def _grammar_fixture(path: Path) -> Path:
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    header[4] = 2
    header[5] = 1
    header[16:18] = (3).to_bytes(2, "little")
    header[18:20] = (62).to_bytes(2, "little")
    path.write_bytes(header)
    return path


def test_default_tree_sitter_loader_uses_validated_fallback_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = _grammar_fixture(tmp_path / "bad.so")
    good = _grammar_fixture(tmp_path / "good.so")
    monkeypatch.setattr(tmi, "grammar_candidates", lambda _root: [
        {"path": str(bad), "exists": True, "source_hint": "bad fixture"},
        {"path": str(good), "exists": True, "source_hint": "good fixture"},
    ])
    seen: list[Path] = []

    def fake_load(path: Path):
        seen.append(path)
        if path == bad:
            raise tmi.MoveTreeSitterUnavailable("bad candidate")
        return 0x1234, {"snapshot": {"sha256": "abc", "size_bytes": 64}}

    class FakeLanguage:
        abi_version = 15
        semantic_version = None
        name = "move"

        def __init__(self, pointer):
            self.pointer = pointer

    class FakeParser:
        def __init__(self, language=None):
            self.language = language

    runtime = SimpleNamespace(
        Language=FakeLanguage,
        Parser=FakeParser,
        LANGUAGE_VERSION=15,
        MIN_COMPATIBLE_LANGUAGE_VERSION=13,
        __version__="fixture",
    )
    monkeypatch.setitem(sys.modules, "tree_sitter", runtime)
    monkeypatch.setattr(tmi, "load_grammar_library", fake_load)
    _parser, info = tmi.load_move_parser()
    assert seen == [bad, good]
    assert info["grammar_fallback_used"] is True
    assert len(info["grammar_rejection_reasons"]) == 1
    assert info["language_construction"] == "ctypes-c_void_p"


def test_tree_sitter_error_nodes_fail_before_db_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "sources"
    source_root.mkdir()
    (source_root / "broken.move").write_text("module 0x1::broken { fun f( { }", encoding="utf-8")
    root = SimpleNamespace(type="ERROR", is_error=True, has_error=True, children=[])
    tree = SimpleNamespace(root_node=root)

    class FakeParser:
        def parse(self, _raw):
            return tree

    monkeypatch.setattr(tmi, "load_move_parser", lambda *args: (FakeParser(), {"status": "VALIDATED"}))

    def forbidden_engine(*args, **kwargs):
        raise AssertionError("parse errors must be rejected before Ladybug is opened")

    monkeypatch.setattr(tmi, "LadybugGraphEngine", forbidden_engine)
    with pytest.raises(tmi.MoveTreeSitterParseError, match="ERROR node"):
        tmi.ingest_move_sources(
            source_root,
            tmp_path / "must-not-exist.lbug",
            ipc_root=tmp_path / "ipc",
            require_tree_sitter=True,
        )
    assert not (tmp_path / "must-not-exist.lbug").exists()
