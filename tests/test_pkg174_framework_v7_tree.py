from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.ops import vm2_static_decompile_loop as loop


def _target_with_modules(tmp_path: Path, names: tuple[str, ...], version: int = 7) -> Path:
    target = tmp_path / "target"
    bytecode = target / "bytecode_modules"
    bytecode.mkdir(parents=True)
    for name in names:
        (bytecode / name).write_bytes(
            loop.MOVE_MAGIC_BYTES + bytes([version, 0, 0, 0]) + b"\x00" * 24
        )
    return target


def _native_result(status: str = "OK", rc: int = 0) -> dict:
    failed = status != "OK"
    return {
        "detector_rc": rc,
        "detector_attempted": True,
        "detector_status": status,
        "detector_output_mode": "graph_only",
        "graph_valid": not failed,
        "detector_command": ["move-scanner", "--path", "bytecode_modules"],
        "findings": [],
        "findings_count": None if failed else 0,
        "irs": {
            ir: {
                "rc": rc if failed else 0,
                "status": f"RC_{rc}" if failed else "OK",
                "files": 0 if failed else 1,
                "bytes": 0 if failed else 10,
                "error": "panic" if failed else "",
            }
            for ir in loop.IR_TYPES
        },
        "graph_nodes": None if failed else 1,
        "graph_edges": None if failed else 0,
        "errors": ["DETECTOR_RC_101:stackless_control_flow_graph panic"] if failed else [],
    }


def test_movescanner_probe_stages_sample_below_bytecode_modules(tmp_path, monkeypatch):
    loop._V7_PROBE_CACHE.clear()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc"))
    target = _target_with_modules(tmp_path, ("demo.mv",))
    sample = target / "bytecode_modules" / "demo.mv"
    monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(tmp_path / "move-scanner"))
    (tmp_path / "move-scanner").write_bytes(b"fixture")
    observed = {}

    def fake_run(command, **kwargs):
        path = Path(command[command.index("--path") + 1])
        observed["path"] = path
        observed["sample_staged"] = (path / "demo.mv").is_file()
        Path(kwargs["cwd"], "detector_graph.json").write_text(
            '{"nodes": [{"id": 1}], "edges": []}', encoding="utf-8"
        )
        return {"rc": 0, "stdout": "", "stderr": "", "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run)
    result = loop.probe_movescanner_v7_capability(sample)
    assert result["capable"] is True
    assert observed == {
        "path": Path(observed["path"]),
        "sample_staged": True,
    }
    assert observed["path"].name == "bytecode_modules"
    assert observed["path"] != sample.parent


def test_movescanner_probe_rejects_empty_graph_after_deserialize_skip(tmp_path, monkeypatch):
    loop._V7_PROBE_CACHE.clear()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc"))
    target = _target_with_modules(tmp_path, ("v7.mv",))
    sample = target / "bytecode_modules" / "v7.mv"
    monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(tmp_path / "move-scanner"))
    (tmp_path / "move-scanner").write_bytes(b"fixture")

    def fake_run(_command, **kwargs):
        Path(kwargs["cwd"], "detector_graph.json").write_text(
            '{"nodes": [], "edges": []}', encoding="utf-8"
        )
        return {
            "rc": 0,
            "stdout": "Fail to deserialize v7.mv, Skip.",
            "stderr": "",
            "err_tail": "",
        }

    monkeypatch.setattr(loop, "run_safe", fake_run)
    result = loop.probe_movescanner_v7_capability(sample)
    assert result["capable"] is False
    assert result["input_deserialization_failed"] is True
    assert result["graph_valid"] is True
    assert "Fail to deserialize" in result["err_tail"]


def test_mixed_batch_stages_supported_modules_below_bytecode_modules(tmp_path, monkeypatch):
    target = _target_with_modules(tmp_path, ("supported.mv",), version=6)
    bytecode = target / "bytecode_modules"
    (bytecode / "unsupported.mv").write_bytes(
        loop.MOVE_MAGIC_BYTES + bytes([8, 0, 0, 0]) + b"\x00" * 24
    )
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    observed = {}

    def fake_native(_tdir, bytecode_dir, _out_dir):
        path = Path(bytecode_dir)
        observed["path"] = path
        observed["files"] = {item.name: item.read_bytes() for item in path.glob("*.mv")}
        return _native_result()

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda mv, timeout=30: {
            "ok": True,
            "rc": 0,
            "stdout": "// Move bytecode v8\nmodule 0x2::unsupported {\n\n}\n",
            "version": 8,
            "err": "",
        },
    )
    result = loop.run_movescanner_6ir(target)
    assert observed["path"].name == "bytecode_modules"
    assert observed["path"] != bytecode
    assert observed["files"] == {"supported.mv": (bytecode / "supported.mv").read_bytes()}
    assert result["status"] == "UNSUPPORTED_BYTECODE_V8"


def test_batch_ir_error_preserves_cross_module_finding_without_isolation_or_fallback(
    tmp_path, monkeypatch
):
    target = _target_with_modules(tmp_path, ("a.mv", "b.mv"))
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(
        loop,
        "probe_movescanner_v7_capability",
        lambda _sample: {"capable": True, "hard": True, "status": "OK"},
    )
    finding = {
        "rule": "CROSS_MODULE_FINDING",
        "severity": "HIGH",
        "module": "a",
        "related_module": "b",
    }
    native = _native_result()
    native.update(
        detector_status="IR_ERROR",
        findings=[finding],
        findings_count=1,
        errors=["IR_cg_RC_101:cross-module IR printer panic"],
    )
    native["irs"]["cg"].update(
        rc=101,
        status="RC_101",
        files=0,
        bytes=0,
        error="cross-module IR printer panic",
    )
    calls = []

    def fake_native(_tdir, bytecode_dir, _out_dir):
        calls.append(Path(bytecode_dir))
        return native

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    monkeypatch.setattr(
        loop,
        "_run_movescanner_native_per_module",
        lambda *_args, **_kwargs: pytest.fail("IR-only failure must not trigger isolation"),
    )
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda *_args, **_kwargs: pytest.fail("IR-only failure must not trigger fallback"),
    )
    result = loop.run_movescanner_6ir(target)
    assert calls == [target / "bytecode_modules"]
    assert result["status"] == "IR_ERROR"
    assert result["native_batch_failure"] is None
    assert result["findings"] == [finding]
    assert result["findings_count"] == 1
    assert result["irs"]["cg"]["rc"] == 101
    assert "IR_cg_RC_101" in result["error"]
    assert result["fallback"] == {
        "status": "NOT_REQUESTED",
        "mode": None,
        "files": 0,
        "bytes": 0,
        "results": [],
    }


def test_batch_panic_recovers_all_modules_with_native_isolation(tmp_path, monkeypatch):
    loop._V7_PROBE_CACHE.clear()
    target = _target_with_modules(tmp_path, ("a.mv", "b.mv"))
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(tmp_path / "move-scanner"))
    (tmp_path / "move-scanner").write_bytes(b"fixture")
    monkeypatch.setattr(
        loop,
        "probe_movescanner_v7_capability",
        lambda _sample: {"capable": True, "hard": True, "status": "OK"},
    )
    calls = []

    def fake_native(_tdir, bytecode_dir, _out_dir):
        modules = sorted(Path(bytecode_dir).glob("*.mv"))
        calls.append([path.name for path in modules])
        if len(modules) > 1:
            return _native_result("DETECTOR_RC_101", 101)
        return _native_result()

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda *_args, **_kwargs: pytest.fail("successful native modules must not fall back"),
    )
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "OK"
    assert result["native_batch_failure"]["detector_status"] == "DETECTOR_RC_101"
    assert result["native_modules_total"] == 2
    assert result["native_modules_ok"] == 2
    assert result["native_failed_modules"] == []
    assert result["fallback"]["status"] == "NOT_REQUESTED"
    assert calls == [["a.mv", "b.mv"], ["a.mv"], ["b.mv"]]


def test_only_failed_native_module_uses_disassembly_fallback(tmp_path, monkeypatch):
    loop._V7_PROBE_CACHE.clear()
    target = _target_with_modules(tmp_path, ("bad.mv", "good.mv"))
    monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
    monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(tmp_path / "move-scanner"))
    (tmp_path / "move-scanner").write_bytes(b"fixture")
    monkeypatch.setattr(
        loop,
        "probe_movescanner_v7_capability",
        lambda _sample: {"capable": True, "hard": True, "status": "OK"},
    )

    def fake_native(_tdir, bytecode_dir, _out_dir):
        modules = sorted(Path(bytecode_dir).glob("*.mv"))
        if len(modules) > 1 or modules[0].name == "bad.mv":
            return _native_result("DETECTOR_RC_101", 101)
        return _native_result()

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda mv, timeout=30: {
            "ok": True,
            "rc": 0,
            "stdout": "// Move bytecode v7\nmodule 0x2::bad {\n\n}\n",
            "version": 7,
            "err": "",
        },
    )
    result = loop.run_movescanner_6ir(target)
    assert result["status"] == "DETECTOR_RC_101"
    assert result["native_failed_modules"] == ["bad.mv"]
    assert result["native_modules_ok"] == 1
    assert result["fallback"]["files"] == 1
    assert [item["file"] for item in result["fallback"]["results"]] == ["bad.mv"]
    assert result["technical_error"] is True


def test_native_per_module_aggregates_complete_graphs_including_zero(tmp_path, monkeypatch):
    target = _target_with_modules(tmp_path, ("a.mv", "b.mv", "c.mv"))
    values = {
        "a.mv": (0, 0, 0),
        "b.mv": (2, 0, 3),
        "c.mv": (0, 4, 0),
    }

    def fake_native(_tdir, bytecode_dir, _out_dir):
        name = next(Path(bytecode_dir).glob("*.mv")).name
        graph_nodes, graph_edges, findings_count = values[name]
        result = _native_result()
        result.update(
            graph_nodes=graph_nodes,
            graph_edges=graph_edges,
            findings_count=findings_count,
        )
        return result

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    result = loop._run_movescanner_native_per_module(
        tmp_path,
        sorted((target / "bytecode_modules").glob("*.mv")),
        tmp_path / "native",
    )
    assert result["graph_nodes"] == 2
    assert result["graph_edges"] == 4
    assert result["findings_count"] == 3


@pytest.mark.parametrize(
    ("module_graphs", "expected_nodes", "expected_edges"),
    [
        (((None, 5), (2, 0)), None, 5),
        (((0, None), (2, 4)), 2, None),
        (((None, None), (None, None)), None, None),
    ],
)
def test_native_per_module_keeps_unknown_graph_sums_none(
    tmp_path, monkeypatch, module_graphs, expected_nodes, expected_edges
):
    target = _target_with_modules(tmp_path, ("a.mv", "b.mv"))
    graphs = dict(zip(("a.mv", "b.mv"), module_graphs))

    def fake_native(_tdir, bytecode_dir, _out_dir):
        name = next(Path(bytecode_dir).glob("*.mv")).name
        result = _native_result()
        result.update(
            graph_nodes=graphs[name][0],
            graph_edges=graphs[name][1],
            findings_count=1 if name == "a.mv" else 2,
        )
        return result

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    result = loop._run_movescanner_native_per_module(
        tmp_path,
        sorted((target / "bytecode_modules").glob("*.mv")),
        tmp_path / "native",
    )
    assert result["graph_nodes"] == expected_nodes
    assert result["graph_edges"] == expected_edges
    assert result["findings_count"] == 3
    assert result["successful_findings_count"] == 3


def test_native_per_module_incomplete_detector_keeps_all_totals_unknown(tmp_path, monkeypatch):
    target = _target_with_modules(tmp_path, ("bad.mv", "good.mv"))

    def fake_native(_tdir, bytecode_dir, _out_dir):
        name = next(Path(bytecode_dir).glob("*.mv")).name
        if name == "bad.mv":
            return _native_result("DETECTOR_RC_101", 101)
        result = _native_result()
        result.update(graph_nodes=2, graph_edges=3, findings_count=4)
        return result

    monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
    result = loop._run_movescanner_native_per_module(
        tmp_path,
        sorted((target / "bytecode_modules").glob("*.mv")),
        tmp_path / "native",
    )
    assert result["graph_nodes"] is None
    assert result["graph_edges"] is None
    assert result["findings_count"] is None
    assert result["successful_findings_count"] == 4


def test_revela_enum_failure_keeps_real_fallback_evidence(tmp_path, monkeypatch):
    loop._V7_PROBE_CACHE.clear()
    target = _target_with_modules(tmp_path, ("allowance.mv",))
    monkeypatch.setattr(loop, "REVELA_BIN", str(tmp_path / "revela"))
    (tmp_path / "revela").write_bytes(b"fixture")
    monkeypatch.setattr(
        loop,
        "run_safe",
        lambda *_args, **_kwargs: {
            "rc": 101,
            "stdout": "",
            "stderr": "SUI_V7_ENUM_UNSUPPORTED: enum datatype",
            "out_len": 0,
            "err_tail": "SUI_V7_ENUM_UNSUPPORTED: enum datatype",
        },
    )
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda mv, timeout=20: {
            "ok": True,
            "rc": 0,
            "stdout": "// Move bytecode v7\nmodule 0x2::allowance {\n\n}\n",
            "version": 7,
            "err": "",
        },
    )
    result = loop.decompile_target_mvs(
        target,
        ipc_revela_root=tmp_path / "ipc_revela",
        ipc_disasm_root=tmp_path / "ipc_disasm",
    )
    assert result["revela_enum_unsupported"] == 1
    assert result["failed"] == 0
    failure = result["revela_failures"][0]
    assert failure["file"] == "allowance.mv"
    assert failure["status"] == "SUI_V7_ENUM_UNSUPPORTED"
    assert failure["disassembly"]["status"] == "OK"
    assert failure["disassembly"]["bytes"] > 0
    assert Path(failure["disassembly"]["path"]).is_file()


def test_disassembly_stub_normalizes_live_v7_grammar():
    asm = (
        "// Move bytecode v7\n"
        "module 779b5c547976899f5474f3a5bc0db36ddf4697ad7e5a901db0415c2281d28162.ac_table {\n"
        "public new<Ty0: drop>(Arg0: Ty0): AcTable<Ty0> * AcTableCap {\n}\n"
        "public(friend) root_id(Arg0: &TxContext): &UID {\n}\n"
        "entry public add(Arg0: u64) {\n}\n"
        "native public borrow<Ty0>(Arg0: &vector<Ty0>): &Ty0;\n"
        "}"
    )
    generated = loop.disassembly_to_move_stub(asm, "ac_table")
    assert generated is not None
    assert "module 0x779b5c547976899f5474f3a5bc0db36ddf4697ad7e5a901db0415c2281d28162::ac_table" in generated
    assert "public fun new<Ty0: drop>(Arg0: Ty0): (AcTable<Ty0>, AcTableCap)" in generated
    assert "public(friend) fun root_id" in generated
    assert "public entry fun add" in generated
    assert "public native fun borrow<Ty0>" in generated
    assert "fun public" not in generated
    assert ": AcTable<Ty0> * AcTableCap" not in generated


def test_materialize_disassembled_sources_replaces_cached_invalid_stub(tmp_path):
    target = tmp_path / "query"
    asm_dir = target / "disassembled_v7"
    asm_dir.mkdir(parents=True)
    (asm_dir / "demo.mv.asm").write_text(
        "// Move bytecode v7\nmodule 2.demo {\npublic value(): u64 * bool {\n}\n}",
        encoding="utf-8",
    )
    source_root = tmp_path / "ipc_sources"
    cached = source_root / "query" / "demo.move"
    cached.parent.mkdir(parents=True)
    cached.write_text("module 2::demo { public fun value(): u64 * bool { abort 0 } }", encoding="utf-8")
    result = loop.materialize_disassembled_sources(target, ipc_source_root=source_root)
    assert result["status"] == "OK"
    assert result["count"] == 1
    text = cached.read_text(encoding="utf-8")
    assert "module 0x2::demo" in text
    assert ": (u64, bool)" in text


def test_isolated_tree_sitter_writer_receives_selected_grammar(tmp_path, monkeypatch):
    source = tmp_path / "sources"
    source.mkdir()
    (source / "demo.move").write_text(
        "module 0x1::demo { public fun value(): u64 { 1 } }", encoding="utf-8"
    )
    grammar = tmp_path / "move.so"
    grammar.write_bytes(b"fixture")
    commands = []

    def fake_runner(command, **kwargs):
        commands.append(command)
        if "-m" in command:
            payload = {
                "status": "OK_TREE_SITTER",
                "backend": "tree_sitter_move",
                "parser": {"status": "TREE_SITTER_MOVE_VALIDATED"},
                "stats": {
                    "files_ingested": 1,
                    "functions_merged": 1,
                    "ast_child_edges_merged": 1,
                },
            }
        else:
            payload = {
                "status": "EMBEDDED_SYNCED",
                "mode": "read_only_verified",
                "counts": {
                    "target_cpg_nodes": 1,
                    "target_ast_of_function_edges": 1,
                    "target_cfg_of_function_edges": 1,
                    "target_ast_child_edges": 1,
                },
            }
        import json
        return {
            "rc": 0,
            "stdout": json.dumps(payload) + "\n",
            "stderr": "",
            "err_tail": "",
            "timed_out": False,
            "reaped": True,
        }

    monkeypatch.setattr(loop, "_run_reaped_subprocess", fake_runner)
    result = loop._run_ladybug_ingest_isolated(
        source,
        tmp_path / "fresh.lbug",
        ipc_root=tmp_path / "ipc",
        target="pkg174",
        max_files=1,
        batch_size=1,
        grammar_path=grammar,
    )
    writer = next(command for command in commands if "-m" in command)
    assert writer[writer.index("--grammar") + 1] == str(grammar)
    assert result["status"] == "OK_TREE_SITTER"
    assert result["cpg_store_status"] == "EMBEDDED_SYNCED"


@pytest.mark.skipif(
    os.environ.get("SHADOW_PKG174_NATIVE_VM2") != "1",
    reason="native VM2 verification; set SHADOW_PKG174_NATIVE_VM2=1 with tool paths",
)
class TestPkg174NativeVm2:
    def test_real_revela_v7_and_all_four_enum_fallbacks(self, tmp_path, monkeypatch):
        source = Path(os.environ["SHADOW_PKG174_QUERY_BYTECODE"])
        target = tmp_path / "query"
        bytecode = target / "bytecode_modules"
        bytecode.mkdir(parents=True)
        names = (
            "ac_table.mv",
            "allowance.mv",
            "coin_registry.mv",
            "coin_regulation.mv",
            "derived_object.mv",
        )
        for name in names:
            (bytecode / name).write_bytes((source / name).read_bytes())
        monkeypatch.setattr(loop, "REVELA_BIN", os.environ["SHADOW_PKG174_REVELA_BIN"])
        monkeypatch.setattr(loop, "SUI_BIN", os.environ["SHADOW_PKG174_SUI_BIN"])
        loop._V7_PROBE_CACHE.clear()
        result = loop.decompile_target_mvs(
            target,
            ipc_revela_root=tmp_path / "ipc_revela",
            ipc_disasm_root=tmp_path / "ipc_disasm",
        )
        print("REVELA_V7_NATIVE=" + json.dumps({
            "revela_ok": result["revela_ok"],
            "revela_enum_unsupported": result["revela_enum_unsupported"],
            "disasm_v7": result["disasm_v7"],
            "failed": result["failed"],
            "failure_statuses": [item["status"] for item in result["revela_failures"]],
        }, sort_keys=True))
        assert result["revela_ok"] == 1
        assert result["revela_enum_unsupported"] == 4
        assert result["disasm_v7"] == 4
        assert result["failed"] == 0
        assert {item["file"] for item in result["revela_failures"]} == set(names[1:])
        assert all(
            item["status"] == "SUI_V7_ENUM_UNSUPPORTED"
            and item["disassembly"]["status"] == "OK"
            and item["disassembly"]["bytes"] > 0
            for item in result["revela_failures"]
        )

    def test_real_deployed_revela_unknown_version_fails_closed(self, tmp_path, monkeypatch):
        source = Path(os.environ["SHADOW_PKG174_QUERY_BYTECODE"])
        target = tmp_path / "query"
        bytecode = target / "bytecode_modules"
        bytecode.mkdir(parents=True)
        names = (
            "ac_table.mv",
            "allowance.mv",
            "coin_registry.mv",
            "coin_regulation.mv",
            "derived_object.mv",
        )
        for name in names:
            (bytecode / name).write_bytes((source / name).read_bytes())
        monkeypatch.setattr(
            loop,
            "REVELA_BIN",
            os.environ.get("SHADOW_PKG174_DEPLOYED_REVELA_BIN", "/usr/local/bin/revela"),
        )
        monkeypatch.setattr(loop, "SUI_BIN", os.environ["SHADOW_PKG174_SUI_BIN"])
        loop._V7_PROBE_CACHE.clear()
        result = loop.decompile_target_mvs(
            target,
            ipc_revela_root=tmp_path / "ipc_revela",
            ipc_disasm_root=tmp_path / "ipc_disasm",
        )
        capability = result["revela_v7_capability"]
        assert capability["status"] == "NOT_V7_CAPABLE"
        assert capability["hard"] is True
        assert "UNKNOWN_VERSION" in capability["err_tail"]
        assert result["revela_attempted"] == 0
        assert result["revela_ok"] == 0
        assert result["revela_enum_unsupported"] == 0
        assert result["disasm_v7"] == 5
        assert result["failed"] == 0
        assert len(list((tmp_path / "ipc_disasm" / "query").glob("*.asm"))) == 5
        print("REVELA_DEPLOYED_BOUNDARY=" + json.dumps({
            "status": capability["status"],
            "proving_module": capability["proving_module"],
            "revela_attempted": result["revela_attempted"],
            "revela_enum_unsupported": result["revela_enum_unsupported"],
            "sui_disassembly_complete": result["disasm_v7"],
        }, sort_keys=True))

    def test_real_movescanner_v7_deserialize_boundary_and_fallback(self, tmp_path, monkeypatch):
        source = Path(os.environ["SHADOW_PKG174_QUERY_BYTECODE"])
        target = tmp_path / "query_v7"
        bytecode = target / "bytecode_modules"
        bytecode.mkdir(parents=True)
        selected = sorted(source.glob("*.mv"))[:12]
        for sample in selected:
            (bytecode / sample.name).write_bytes(sample.read_bytes())
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", os.environ["SHADOW_PKG174_MOVESCANNER_BIN"])
        monkeypatch.setattr(loop, "SUI_BIN", os.environ["SHADOW_PKG174_SUI_BIN"])
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc"))
        loop._V7_PROBE_CACHE.clear()
        result = loop.run_movescanner_6ir(target)
        assert result["v7_capability"]["capable"] is False
        assert result["v7_capability"]["input_deserialization_failed"] is True
        assert "Fail to deserialize" in result["v7_capability"]["err_tail"]
        assert result["bytecode"]["native_v7"] == 0
        assert len(result["bytecode"]["unsupported"]) == 12
        assert result["detector_attempted"] is False
        assert result["status"] == "UNSUPPORTED_BYTECODE_V7"
        assert result["fallback"]["status"] == "OK"
        assert result["fallback"]["files"] == 12

    def test_real_movescanner_batch_ir_error_preserves_detector_and_honest_boundary(self, tmp_path, monkeypatch):
        target = Path(os.environ["SHADOW_PKG174_KD_TARGET"])
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", os.environ["SHADOW_PKG174_MOVESCANNER_BIN"])
        monkeypatch.setattr(loop, "SUI_BIN", os.environ["SHADOW_PKG174_SUI_BIN"])
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc"))
        loop._V7_PROBE_CACHE.clear()
        result = loop.run_movescanner_6ir(target)
        total = len(list((target / "bytecode_modules").glob("*.mv")))
        print("MOVESCANNER_KD_NATIVE=" + json.dumps({
            "status": result["status"],
            "native_status": result["native_status"],
            "detector_rc": result["detector_rc"],
            "graph_valid": result["graph_valid"],
            "native_v6": result["bytecode"]["native_v6"],
            "unsupported_v7": len(result["bytecode"]["unsupported"]),
            "fallback_files": result["fallback"]["files"],
            "limitations": loop._fail_closed_movescanner_limitations(result),
        }, sort_keys=True))
        assert result["native_batch_failure"] is None
        assert result["native_modules_total"] is None
        assert result["native_detector_modules_ok"] is None
        assert result["native_modules_ok"] is None
        assert result["native_failed_modules"] == []
        assert result["detector_rc"] == 0
        assert result["graph_valid"] is True
        assert result["findings_count"] == 0
        assert result["native_status"] == "IR_ERROR"
        assert result["status"] == "UNSUPPORTED_BYTECODE_V7"
        assert result["bytecode"]["native_v6"] == total - 2
        assert {item["file"] for item in result["bytecode"]["unsupported"]} == {
            "dependencies_Sui_coin_registry.mv",
            "dependencies_Sui_derived_object.mv",
        }
        assert result["fallback"]["status"] == "OK"
        assert result["fallback"]["files"] == 2
        assert result["technical_error"] is True
        assert "MOVESCANNER_NATIVE_CFG_IR_PARTIAL_DETECTOR_COMPLETE" in loop._fail_closed_movescanner_limitations(result)

    def test_real_tree_sitter_grammar_write_and_readback(self, tmp_path, monkeypatch):
        for name in loop._MOVE_GRAMMAR_ENV_VARS:
            monkeypatch.delenv(name, raising=False)
        grammar = loop._resolve_move_grammar_path()
        assert grammar == Path(os.environ["SHADOW_PKG174_TREE_GRAMMAR"])
        result = loop._run_ladybug_ingest_isolated(
            Path(os.environ["SHADOW_PKG174_TREE_SOURCE"]),
            tmp_path / "fresh.lbug",
            ipc_root=tmp_path / "ipc",
            target="pkg174_native",
            max_files=1,
            batch_size=1,
            grammar_path=grammar,
        )
        assert result["status"] == "OK_TREE_SITTER"
        assert result["parser"]["status"] == "TREE_SITTER_MOVE_VALIDATED"
        assert result["stats"]["tree_sitter_files_parsed"] == 1
        assert result["reader_verification"]["status"] == "EMBEDDED_SYNCED"
        assert result["reader_verification"]["process_reaped"] is True

    def test_real_all_five_targets_tree_sitter_write_and_readback(self, tmp_path, monkeypatch):
        from edge_memory.tree_sitter_move_ingest import _parse_validated_tree, load_move_parser

        for name in loop._MOVE_GRAMMAR_ENV_VARS:
            monkeypatch.delenv(name, raising=False)
        grammar = loop._resolve_move_grammar_path()
        assert grammar == Path(os.environ["SHADOW_PKG174_TREE_GRAMMAR"])
        parser, parser_info = load_move_parser(grammar)
        target_root = Path(os.environ.get("SHADOW_PKG174_TARGET_ROOT", "/srv/shadow/ref/move_targets"))
        prod_ipc = Path(os.environ.get("SHADOW_PKG174_PROD_IPC", "/srv/shadow/prod/ipc"))
        summaries = []
        for name in ("math", "query", "decimal", "integer_mate", "kd_wallet_staking"):
            target = target_root / name
            generated = loop.materialize_disassembled_sources(
                target,
                ipc_disasm_root=prod_ipc / "disassembled_v7",
                ipc_source_root=tmp_path / "disassembled_sources",
            )
            assert generated["failures"] == [], (name, generated["failures"])
            generated_root = Path(generated["source_dir"])
            generated_files = sorted(generated_root.rglob("*.move")) if generated["count"] else []
            for source in generated_files:
                _parse_validated_tree(parser, source.read_bytes(), str(source))

            if name == "kd_wallet_staking" and any((target / "sources").rglob("*.move")):
                source_root = target / "sources"
            elif generated_files:
                source_root = generated_root
            elif any((target / "sources").rglob("*.move")):
                source_root = target / "sources"
            else:
                source_root = prod_ipc / "revela_decompiled" / name
            source_files = sorted(source_root.rglob("*.move"))
            assert source_files, name
            if source_root != generated_root:
                for source in source_files:
                    _parse_validated_tree(parser, source.read_bytes(), str(source))

            result = loop._run_ladybug_ingest_isolated(
                source_root,
                tmp_path / f"{name}.lbug",
                ipc_root=tmp_path / "ipc" / name,
                target=name,
                max_files=1,
                batch_size=1,
                grammar_path=grammar,
            )
            assert result["status"] == "OK_TREE_SITTER", name
            assert result["stats"]["tree_sitter_files_parsed"] == 1, name
            assert result["reader_verification"]["status"] == "EMBEDDED_SYNCED", name
            assert result["reader_verification"]["process_reaped"] is True, name
            summaries.append({
                "target": name,
                "source_root": str(source_root),
                "generated_files_parsed": len(generated_files),
                "writer_files_parsed": result["stats"]["tree_sitter_files_parsed"],
                "reader_status": result["reader_verification"]["status"],
                "reader_counts": result["reader_verification"]["counts"],
            })
        print("FIVE_TARGET_TREE_SITTER=" + json.dumps({"parser": parser_info, "targets": summaries}, sort_keys=True))

    def test_real_skry_no_llm_worker_on_production_source(self, tmp_path):
        source_root = Path(os.environ.get("SHADOW_PKG174_TARGET_ROOT", "/srv/shadow/ref/move_targets"))
        candidates = sorted((source_root / "kd_wallet_staking" / "sources").rglob("*.move"))
        assert candidates
        target = tmp_path / "skry_no_llm"
        (target / "sources").mkdir(parents=True)
        (target / "sources" / candidates[0].name).write_bytes(candidates[0].read_bytes())
        result = loop.run_skry_target(
            target,
            timeout=180,
            ipc_revela_root=tmp_path / "no_revela",
            ipc_disasm_root=tmp_path / "no_disassembly",
            ipc_disasm_source_root=tmp_path / "no_generated",
        )
        assert result["status"] == "OK", result
        assert result["execution_mode"] == "native_no_llm_worker"
        assert result["no_llm"]["verified"] is True
        assert result["no_llm"]["selected_rule_count"] > 0
        assert result["no_llm"]["semantic_classification"] == "DISABLED_NO_LLM"
        assert all(run["json_valid"] is True for run in result["runs"])
        assert "DeepSeek not available" not in result["err_tail"]
        assert "LLM PROMPT" not in result["err_tail"]
        print("SKRY_NO_LLM_NATIVE=" + json.dumps({
            "status": result["status"],
            "outcome": result["outcome"],
            "selected_rule_count": result["no_llm"]["selected_rule_count"],
            "excluded_llm_rules": result["no_llm"]["excluded_llm_rules"],
            "excluded_feature_rules": result["no_llm"]["excluded_feature_rules"],
            "runs": result["runs"],
        }, sort_keys=True))
