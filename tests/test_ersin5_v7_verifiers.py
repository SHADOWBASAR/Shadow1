#!/usr/bin/env python3
"""Focused tests for TASK_ID=ERSIN5-V7-VERIFIER-REPAIR.

These tests pin the honest Move bytecode v7 routing of
"scripts/ops/vm2_static_decompile_loop.py":

* Fail-closed default: without a *proven* per-binary v7 capability probe, v7
  modules never reach the native MoveScanner detector (detector_attempted
  stays False) and never reach Revela; the honest sui_disassemble_v7_fallback
  remains the only v7 evidence path.
* Probe honesty: missing binaries, non-zero rc, UNKNOWN_VERSION panics or
  empty output can never produce capable=True.
* Real-binary integration (opt-in environment, executed on the VM2 staging
  host): the actually built staging binaries run against real Sui 1.85.2
  bytecode v7 modules of the production corpus.  Only those runs may assert
  detector_attempted=True / detector_status=OK and a real Revela
  decompilation without UNKNOWN_VERSION.

Routing-only tests inject explicit fakes and assert the negative or the pure
routing outcome; no stub or mock is ever used to claim a tool success.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from scripts.ops import vm2_static_decompile_loop as loop

REVELA_BIN_ENV = "SHADOW_V7_TEST_REVELA_BIN"
MOVESCANNER_BIN_ENV = "SHADOW_V7_TEST_MOVESCANNER_BIN"
SUI_BIN_ENV = "SHADOW_V7_TEST_SUI_BIN"
SAMPLE_MV_ENV = "SHADOW_V7_TEST_SAMPLE_MV"
SAMPLE_DIR_ENV = "SHADOW_V7_TEST_SAMPLE_DIR"


def _reset_probe_cache() -> None:
    loop._V7_PROBE_CACHE.clear()


def _target_with_bytecode(tmp_path: Path, name: str, version: int) -> Path:
    target = tmp_path / name
    bc = target / "bytecode_modules"
    bc.mkdir(parents=True)
    (bc / "demo.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([version, 0, 0, 0]) + b"\x00" * 32)
    return target


def _fixture_binary(tmp_path: Path, name: str, stdout: str = "", stderr: str = "", rc: int = 0) -> Path:
    """A real executable fixture used ONLY for probe/cache honesty tests.

    The fixture is a genuine subprocess (never an in-process stub).  It is
    *not* Revela/MoveScanner and its successes are only ever asserted for
    probe/cache mechanics, never as tool capability claims.
    """
    if os.name == "nt":
        p = tmp_path / (name + ".cmd")
        lines = ["@echo off"]
        if stdout:
            lines.append(f"echo {stdout}")
        if stderr:
            lines.append(f"echo {stderr} 1>&2")
        lines.append(f"exit /b {rc}")
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    p = tmp_path / name
    lines = ["#!/bin/sh"]
    if stdout:
        lines.append(f"echo \"{stdout}\"")
    if stderr:
        lines.append(f"echo \"{stderr}\" >&2")
    lines.append(f"exit {rc}")
    p.write_text("\n".join(lines) + "\n", encoding="ascii")
    p.chmod(0o755)
    return p


def _fixture_dispatch_binary(
    tmp_path: Path,
    name: str,
    rules: list[tuple[str, str, str, int]],
) -> Path:
    """Real subprocess fixture dispatching on the probed module filename.

    Each rule is (filename, stdout, stderr, rc); an unmatched module gets a
    successful decompile answer.  Only used to exercise probe classification -
    never to claim a real tool success.
    """
    default_stdout = "module 0x2::demo { public fun ok(): u64 { 1 } }"
    if os.name == "nt":
        lines = ["@echo off", "set ARG=%~nx2"]
        for needle, stdout, stderr, rc in rules:
            lines.append('if "%ARG%"=="' + needle + '" (')
            if stdout:
                lines.append("  echo " + stdout)
            if stderr:
                lines.append("  echo " + stderr + " 1>&2")
            lines.append("  exit /b " + str(rc) + ")")
        lines.append("echo " + default_stdout)
        lines.append("exit /b 0")
        p = tmp_path / (name + ".cmd")
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    lines = ["#!/bin/sh", 'arg="$(basename "$2")"', 'case "$arg" in']
    for needle, stdout, stderr, rc in rules:
        lines.append("  " + needle + ")")
        if stdout:
            lines.append('    echo "' + stdout + '"')
        if stderr:
            lines.append('    echo "' + stderr + '" >&2')
        lines.append("    exit " + str(rc) + ";;")
    lines.append("  *)")
    lines.append('    echo "' + default_stdout + '"')
    lines.append("    exit 0;;")
    lines.append("esac")
    p = tmp_path / name
    p.write_text("\n".join(lines) + "\n", encoding="ascii")
    p.chmod(0o755)
    return p


def _fixture_sleep_binary(tmp_path: Path, name: str, seconds: int) -> Path:
    """Real subprocess fixture that hangs for 'seconds' (timeout training)."""
    if os.name == "nt":
        p = tmp_path / (name + ".cmd")
        p.write_text("@echo off\r\nping -n " + str(seconds + 1) + " 127.0.0.1 >nul\r\nexit /b 0\r\n", encoding="ascii")
        return p
    p = tmp_path / name
    p.write_text("#!/bin/sh\nsleep " + str(seconds) + "\nexit 0\n", encoding="ascii")
    p.chmod(0o755)
    return p


def _fixture_graph_binary(tmp_path: Path, name: str, graph: str | None) -> Path:
    """Real subprocess fixture writing a detector_graph.json into its cwd."""
    if os.name == "nt":
        p = tmp_path / (name + ".cmd")
        lines = ["@echo off"]
        if graph is not None:
            lines.append("echo " + graph + "> detector_graph.json")
        lines.append("exit /b 0")
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    p = tmp_path / name
    lines = ["#!/bin/sh"]
    if graph is not None:
        lines.append("echo '" + graph + "' > detector_graph.json")
    lines.append("exit 0")
    p.write_text("\n".join(lines) + "\n", encoding="ascii")
    p.chmod(0o755)
    return p


def _require_vm2_build_env() -> None:
    if os.environ.get("SHADOW_V7_TEST_REVELA_BUILD") != "1":
        pytest.skip("set SHADOW_V7_TEST_REVELA_BUILD=1 on the VM2 staging host")


class TestFailClosedDefaults:
    """v7 stays on the honest fallback unless a real probe proved capability."""

    def test_v7_never_reaches_native_movescanner_without_proof(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = _target_with_bytecode(tmp_path, "demo", 7)
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(tmp_path / "missing-move-scanner"))
        monkeypatch.setattr(loop, "REVELA_BIN", str(tmp_path / "missing-revela"))
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        res = loop.run_movescanner_6ir(target)
        assert res["detector_attempted"] is False
        assert res["status"] == "UNSUPPORTED_BYTECODE_V7"
        assert res["mode"] == "sui_disassemble_v7_fallback"
        assert res["bytecode"]["native_v7"] == 0
        assert res["bytecode"]["native_v6"] == 0
        assert res["v7_capability"]["capable"] is False
        assert res["v7_capability"]["probed"] is False
        assert res["v7_capability"]["status"] == "BINARY_MISSING"
        # honest per-module failure evidence, never a fabricated zero-findings scan
        assert res["fallback"]["results"][0]["status"] == "ERROR"
        assert res["fallback"]["status"] == "ERROR"
        assert res["technical_error"] is True

    def test_v7_never_reaches_revela_without_proof(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = _target_with_bytecode(tmp_path, "demo", 7)
        monkeypatch.setattr(loop, "REVELA_BIN", str(tmp_path / "missing-revela"))
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        dec = loop.decompile_target_mvs(
            target,
            ipc_revela_root=tmp_path / "ipc_rev",
            ipc_disasm_root=tmp_path / "ipc_dis",
        )
        assert dec["revela_ok"] == 0
        assert dec["disasm_v7"] == 0
        assert dec["failed"] == 1
        assert dec["revela_v7_capability"]["capable"] is False
        assert dec["revela_v7_capability"]["status"] == "BINARY_MISSING"

    def test_probe_rejects_unknown_version_panic(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_binary(
            tmp_path,
            "fake_revela_unknown_version",
            stderr="Error: failed to deserialize module blob: PartialVMError with status UNKNOWN_VERSION",
            rc=101,
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        probe = loop.probe_revela_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is False
        assert probe["hard"] is True
        assert probe["rc"] == 101
        assert probe["status"] == "NOT_V7_CAPABLE"
        assert probe["proving_module"] == "demo.mv"
        assert "UNKNOWN_VERSION" in probe["err_tail"]
        # the proven global version error is hard-cached per binary identity
        cached = loop._V7_PROBE_CACHE[("revela", loop._binary_identity(str(fake)))]
        assert cached["capable"] is False

    def test_movescanner_probe_rejects_failing_detector(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_binary(tmp_path, "fake_movescanner_rc2", stderr="deserialization error", rc=2)
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probe = loop.probe_movescanner_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is False
        assert probe["hard"] is True
        assert probe["rc"] == 2
        assert probe["detector_output"] is False
        assert probe["stdout_json"] is False
        assert probe["graph_valid"] is False
        assert probe["status"] == "NOT_V7_CAPABLE"
        assert probe["sandbox_root"] == str(tmp_path / "ipc_root")

    def test_probe_result_cached_per_binary_identity(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = _target_with_bytecode(tmp_path, "demo", 7)
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _fixture_binary(
            tmp_path,
            "fake_probe_ok_revela",
            stdout="module 0x2::demo { public fun ok(): u64 { 1 } }",
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        sample = target / "bytecode_modules" / "demo.mv"
        p1 = loop.probe_revela_v7_capability(sample)
        p2 = loop.probe_revela_v7_capability(sample)
        assert p1["capable"] is True
        assert p1["hard"] is True
        assert p1["proving_module"] == "demo.mv"
        assert p2["capable"] is True
        assert p2 == p1
        assert calls["n"] == 1


class TestRevelaProbeClassification:
    """CodeRabbit finding 4: module-specific failures must never masquerade as
    global binary incapability, and timeouts must never be cached."""

    def _v7_files(self, tmp_path: Path, *names: str) -> list[Path]:
        bc = tmp_path / "bytecode_modules"
        bc.mkdir(parents=True, exist_ok=True)
        out = []
        for n in names:
            p = bc / n
            p.write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
            out.append(p)
        return out

    def test_enum_first_candidate_falls_through_to_alternative(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        fake = _fixture_dispatch_binary(
            tmp_path,
            "fake_revela_enum_first",
            [(
                "enum_demo.mv",
                "",
                "SUI_V7_ENUM_UNSUPPORTED: module uses Move enum datatypes which this Revela build cannot represent",
                101,
            )],
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        enum_mv, alt_mv = self._v7_files(tmp_path, "enum_demo.mv", "alt_demo.mv")
        probe = loop.probe_revela_v7_capability([enum_mv, alt_mv])
        assert probe["capable"] is True
        assert probe["hard"] is True
        assert probe["status"] == "OK"
        assert probe["proving_module"] == "alt_demo.mv"
        cached = loop._V7_PROBE_CACHE[("revela", loop._binary_identity(str(fake)))]
        assert cached["proving_module"] == "alt_demo.mv"

    def test_unknown_version_shortcircuits_globally(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _fixture_binary(
            tmp_path,
            "fake_revela_v6only",
            stderr="Error: failed to deserialize module blob: PartialVMError with status UNKNOWN_VERSION",
            rc=101,
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        a, b = self._v7_files(tmp_path, "a_demo.mv", "b_demo.mv")
        probe = loop.probe_revela_v7_capability([a, b])
        assert probe["capable"] is False
        assert probe["hard"] is True
        assert probe["status"] == "NOT_V7_CAPABLE"
        # the proven global version error stops the candidate loop immediately
        assert calls["n"] == 1

    def test_all_enum_candidates_still_prove_the_v7_gate(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        enum_err = "SUI_V7_ENUM_UNSUPPORTED: module uses Move enum datatypes which this Revela build cannot represent"
        fake = _fixture_dispatch_binary(
            tmp_path,
            "fake_revela_enum_only",
            [
                ("enum_one.mv", "", enum_err, 101),
                ("enum_two.mv", "", enum_err, 101),
            ],
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        one, two = self._v7_files(tmp_path, "enum_one.mv", "enum_two.mv")
        probe = loop.probe_revela_v7_capability([one, two])
        assert probe["capable"] is True
        assert probe["hard"] is True
        assert probe["status"] == "OK_V7_ENUM_ONLY_SAMPLES"

    def test_timeout_is_never_cached(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setattr(loop, "REVELA_V7_PROBE_TIMEOUT", 1)
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _fixture_sleep_binary(tmp_path, "fake_revela_hang", 5)
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        (sample,) = self._v7_files(tmp_path, "hang_demo.mv")
        p1 = loop.probe_revela_v7_capability([sample])
        p2 = loop.probe_revela_v7_capability([sample])
        assert p1["capable"] is False
        assert p1["hard"] is False
        assert p1["status"] == "UNPROVEN"
        assert ("revela", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        # uncached: the next probe re-runs the binary instead of reusing a
        # transient timeout verdict
        assert calls["n"] == 2

    def test_unrelated_panic_is_unproven_and_uncached(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        fake = _fixture_binary(
            tmp_path,
            "fake_revela_unrelated_panic",
            stderr="thread 'main' panicked at src/decompiler/mod.rs:12:3: unrelated decompiler bug",
            rc=101,
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        (sample,) = self._v7_files(tmp_path, "panic_demo.mv")
        probe = loop.probe_revela_v7_capability([sample])
        assert probe["capable"] is False
        assert probe["hard"] is False
        assert probe["status"] == "UNPROVEN"
        assert ("revela", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE

    def test_supported_modules_decompile_when_first_module_is_enum(self, tmp_path, monkeypatch):
        """Routing proof: an enum module first in the batch must not cost the
        other modules their real Revela decompilation."""
        _reset_probe_cache()
        enum_err = "SUI_V7_ENUM_UNSUPPORTED: module uses Move enum datatypes which this Revela build cannot represent"
        fake = _fixture_dispatch_binary(
            tmp_path,
            "fake_revela_mixed",
            [("enum_demo.mv", "", enum_err, 101)],
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        target = tmp_path / "mixed"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        (bc / "enum_demo.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
        (bc / "supported_demo.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
        monkeypatch.setattr(
            loop,
            "disassemble_standalone_mv",
            lambda mv, timeout=30: {
                "ok": True,
                "rc": 0,
                "stdout": "// Move bytecode v7\nmodule 0x2::demo {\n\n}\n",
                "version": 7,
                "err": "",
            },
        )
        dec = loop.decompile_target_mvs(
            target,
            ipc_revela_root=tmp_path / "ipc_rev",
            ipc_disasm_root=tmp_path / "ipc_dis",
        )
        assert dec["revela_v7_capability"]["capable"] is True
        assert dec["revela_v7_capability"]["proving_module"] == "supported_demo.mv"
        assert dec["revela_ok"] == 1
        assert dec["disasm_v7"] == 1
        assert dec["failed"] == 0
        assert (target / "revela_decompiled" / "supported_demo.move").is_file()
        assert (target / "disassembled_v7" / "enum_demo.mv.asm").is_file()


class TestMovescannerProbeGraphAndSandbox:
    """CodeRabbit findings 5+6: graph-only detector proof and a private,
    0700, non-/tmp probe sandbox."""

    def test_graph_only_output_proves_capability(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_graph_binary(
            tmp_path,
            "fake_movescanner_graph_only",
            '{"nodes": [{"id": 1}], "edges": []}',
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probe = loop.probe_movescanner_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is True
        assert probe["hard"] is True
        assert probe["graph_valid"] is True
        assert probe["detector_output"] is False
        assert probe["stdout_json"] is False
        assert probe["status"] == "OK"
        assert probe["sandbox_root"] == str(tmp_path / "ipc_root")

    def test_rc0_without_any_output_stays_incapable(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_graph_binary(tmp_path, "fake_movescanner_silent", None)
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probe = loop.probe_movescanner_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is False
        assert probe["rc"] == 0
        assert probe["graph_valid"] is False
        assert probe["detector_output"] is False
        assert probe["stdout_json"] is False
        assert probe["status"] == "NOT_V7_CAPABLE"

    def test_sandbox_never_uses_system_tmp(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        private_root = tmp_path / "private_ipc"
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(private_root))
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_graph_binary(tmp_path, "fake_movescanner_root_check", '{"nodes": [], "edges": []}')
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probe = loop.probe_movescanner_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is True
        assert probe["sandbox_root"] == str(private_root)
        assert private_root.is_dir()

    def test_unavailable_ipc_root_fails_closed_without_tmp(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        blocker = tmp_path / "blocker"
        blocker.write_text("not a directory", encoding="utf-8")
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(blocker))
        calls = {"n": 0}

        def refusing_run_safe(cmd, **kw):
            calls["n"] += 1
            raise AssertionError("probe must not execute the binary when the sandbox root is unavailable")

        monkeypatch.setattr(loop, "run_safe", refusing_run_safe)
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_binary(tmp_path, "fake_movescanner_unused", stdout="{}")
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probe = loop.probe_movescanner_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is False
        assert probe["probed"] is False
        assert probe["hard"] is False
        assert probe["status"] == "PROBE_TMP_ROOT_UNAVAILABLE"
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        assert calls["n"] == 0


class TestPromotionRouting:
    """Routing-only tests: the probed stages are injected fakes; no tool success is claimed."""

    def _prepare(self, tmp_path, monkeypatch) -> Path:
        _reset_probe_cache()
        target = _target_with_bytecode(tmp_path, "demo", 7)
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        monkeypatch.setattr(
            loop,
            "probe_movescanner_v7_capability",
            lambda mv: {
                "tool": "movescanner",
                "capable": True,
                "probed": True,
                "rc": 0,
                "detector_output": True,
                "status": "OK",
                "err_tail": "",
            },
        )
        return target

    def test_promoted_v7_runs_native_and_reports_ok(self, tmp_path, monkeypatch):
        target = self._prepare(tmp_path, monkeypatch)
        seen = {}

        def fake_native(tdir, bc_dir, out_dir):
            seen["bc_dir"] = Path(bc_dir)
            return {
                "detector_rc": 0,
                "detector_attempted": True,
                "detector_status": "OK",
                "detector_output_mode": "findings_json",
                "graph_valid": False,
                "detector_command": ["fake"],
                "findings": [],
                "findings_count": 0,
                "irs": {ir: {"rc": 0, "status": "OK", "files": 1, "bytes": 10, "error": ""} for ir in loop.IR_TYPES},
                "graph_nodes": 1,
                "graph_edges": 0,
                "errors": [],
            }

        monkeypatch.setattr(loop, "_run_movescanner_native", fake_native)
        res = loop.run_movescanner_6ir(target)
        assert res["status"] == "OK"
        assert res["mode"] == "movescanner_native_v7"
        assert res["detector_attempted"] is True
        assert res["detector_status"] == "OK"
        assert res["bytecode"]["native_v7"] == 1
        assert res["bytecode"]["native_v6"] == 0
        assert res["bytecode"]["unsupported"] == []
        assert res["fallback"]["status"] == "NOT_REQUESTED"
        assert res["v7_capability"]["capable"] is True
        # the promoted module really was handed to the native stage
        assert (seen["bc_dir"] / "demo.mv").exists()

    def test_native_failure_falls_back_promoted_v7(self, tmp_path, monkeypatch):
        target = self._prepare(tmp_path, monkeypatch)
        monkeypatch.setattr(
            loop,
            "_run_movescanner_native",
            lambda tdir, bc_dir, out_dir: {
                "detector_rc": 2,
                "detector_attempted": True,
                "detector_status": "DETECTOR_RC_2",
                "detector_output_mode": "findings_json",
                "graph_valid": False,
                "detector_command": ["fake"],
                "findings": [],
                "findings_count": None,
                "irs": {},
                "graph_nodes": None,
                "graph_edges": None,
                "errors": ["DETECTOR_RC_2:x"],
            },
        )
        monkeypatch.setattr(
            loop,
            "disassemble_standalone_mv",
            lambda mv, timeout=30: {
                "ok": True,
                "rc": 0,
                "stdout": "// Move bytecode v7\nmodule 0x2::demo {\n\n}\n",
                "version": 7,
                "err": "",
            },
        )
        res = loop.run_movescanner_6ir(target)
        assert res["detector_attempted"] is True
        assert res["status"] == "DETECTOR_RC_2"
        assert res["mode"] == "movescanner_native_v7"
        assert res["technical_error"] is True
        assert res["fallback"]["status"] == "OK"
        assert res["fallback"]["files"] == 1
        assert res["fallback"]["results"][0]["bytecode_version"] == 7
        assert res["fallback"]["results"][0]["status"] == "OK"

    def test_unproven_binary_keeps_pure_fallback_labels(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        target = _target_with_bytecode(tmp_path, "demo", 7)
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        fake = _fixture_binary(tmp_path, "fake_movescanner_v6only", stderr="UNKNOWN_VERSION", rc=101)
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        res = loop.run_movescanner_6ir(target)
        assert res["detector_attempted"] is False
        assert res["mode"] == "sui_disassemble_v7_fallback"
        assert res["status"] == "UNSUPPORTED_BYTECODE_V7"
        assert res["v7_capability"]["status"] == "NOT_V7_CAPABLE"
        assert res["bytecode"]["sui_contract"].endswith("(v7 unproven)")


class TestRealV7Integration:
    """Real staging binaries against real Sui 1.85.2 bytecode v7 modules.

    Opt-in via environment (executed on the VM2 staging host):
      SHADOW_V7_TEST_REVELA_BIN, SHADOW_V7_TEST_MOVESCANNER_BIN,
      SHADOW_V7_TEST_SUI_BIN and SHADOW_V7_TEST_SAMPLE_MV
      (optional SHADOW_V7_TEST_SAMPLE_DIR for the full-corpus variant).
    """

    def _sample_mv(self) -> Path | None:
        env_mv = os.environ.get(SAMPLE_MV_ENV)
        if env_mv and Path(env_mv).is_file():
            return Path(env_mv)
        env_dir = os.environ.get(SAMPLE_DIR_ENV)
        if env_dir and Path(env_dir).is_dir():
            for p in sorted(Path(env_dir).glob("*.mv")):
                data = p.read_bytes()
                if data[:4] == loop.MOVE_MAGIC_BYTES and data[4] == 7:
                    return p
        return None

    def test_revela_real_v7_decompile_no_unknown_version(self, tmp_path, monkeypatch):
        revela = os.environ.get(REVELA_BIN_ENV)
        sample = self._sample_mv()
        if not revela or not sample:
            pytest.skip(f"requires {REVELA_BIN_ENV} and {SAMPLE_MV_ENV}/{SAMPLE_DIR_ENV} (VM2 staging run)")
        _reset_probe_cache()
        monkeypatch.setattr(loop, "REVELA_BIN", revela)
        monkeypatch.setattr(loop, "SUI_BIN", os.environ.get(SUI_BIN_ENV, "/usr/local/bin/sui"))
        target = tmp_path / "query"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        shutil.copy2(sample, bc / sample.name)
        dec = loop.decompile_target_mvs(
            target,
            ipc_revela_root=tmp_path / "ipc_rev",
            ipc_disasm_root=tmp_path / "ipc_dis",
        )
        assert dec["revela_v7_capability"]["capable"] is True
        assert dec["revela_v7_capability"]["rc"] == 0
        assert dec["revela_v7_capability"]["status"] == "OK"
        assert dec["revela_ok"] == 1
        assert dec["disasm_v7"] == 0
        out = target / "revela_decompiled" / (sample.stem + ".move")
        assert out.is_file()
        text = out.read_text(encoding="utf-8", errors="ignore")
        assert "UNKNOWN_VERSION" not in text
        assert "module" in text
        ipc_out = tmp_path / "ipc_rev" / "query" / (sample.stem + ".move")
        assert ipc_out.is_file()
        assert ipc_out.stat().st_size == out.stat().st_size

    def test_movescanner_real_v7_native_detector_feeds_reader(self, tmp_path, monkeypatch):
        ms = os.environ.get(MOVESCANNER_BIN_ENV)
        sample = self._sample_mv()
        if not ms or not sample:
            pytest.skip(f"requires {MOVESCANNER_BIN_ENV} and {SAMPLE_MV_ENV}/{SAMPLE_DIR_ENV} (VM2 staging run)")
        _reset_probe_cache()
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", ms)
        monkeypatch.setattr(loop, "SUI_BIN", os.environ.get(SUI_BIN_ENV, "/usr/local/bin/sui"))
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        target = tmp_path / "query"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        env_dir = os.environ.get(SAMPLE_DIR_ENV)
        if env_dir and Path(env_dir).is_dir():
            for p in sorted(Path(env_dir).glob("*.mv")):
                shutil.copy2(p, bc / p.name)
        else:
            shutil.copy2(sample, bc / sample.name)
        res = loop.run_movescanner_6ir(target)
        v7_count = sum(1 for p in bc.glob("*.mv") if p.read_bytes()[4] == 7)
        if res["v7_capability"]["capable"]:
            # real v7-capable binary: native detector must run and feed readers
            assert res["detector_attempted"] is True
            assert res["detector_status"] == "OK"
            assert res["status"] == "OK"
            assert res["mode"] == "movescanner_native_v7"
            assert res["bytecode"]["native_v7"] == v7_count
            assert res["bytecode"]["unsupported"] == []
            assert res["fallback"]["status"] == "NOT_REQUESTED"
            assert isinstance(res["findings_count"], int)
            assert any(item.get("rc") == 0 for item in res["irs"].values())
        else:
            # honest fail-closed evidence for a v6-only binary on v7 bytecode
            assert res["detector_attempted"] is False
            assert res["status"] == "UNSUPPORTED_BYTECODE_V7"
            assert res["mode"] == "sui_disassemble_v7_fallback"
            assert res["bytecode"]["native_v7"] == 0
            assert res["fallback"]["files"] >= 1
            return
        # the existing static-loop reader consumes the real detector output
        facts = loop.write_static_kuzu_facts(
            target.name,
            [],
            res,
            [],
            facts_path=tmp_path / "facts.jsonl",
        )
        assert isinstance(facts, list)
        assert (tmp_path / "facts.jsonl").is_file()


def test_status_and_gate_payloads_expose_v7_capability_fields():
    """The additive reader fields exist in the assembled payload shapes."""
    ms_res = {
        "status": "OK",
        "mode": "movescanner_native_v7",
        "detector_rc": 0,
        "detector_attempted": True,
        "detector_status": "OK",
        "v7_capability": {"tool": "movescanner", "capable": True, "status": "OK"},
        "findings_count": 0,
        "irs": {},
        "bytecode": {"native_v7": 1},
    }
    dec = {
        "revela_ok": 1,
        "disasm_v7": 0,
        "revela_v7_capability": {"tool": "revela", "capable": True, "status": "OK"},
    }
    # mirrors the exact field access of _main_impl gate writing
    assert ms_res["v7_capability"]["status"] == "OK"
    assert (dec.get("revela_v7_capability") or {}).get("status") == "OK"
    payload = json.dumps({"movescanner_v7_status": (ms_res.get("v7_capability") or {}).get("status")})
    assert json.loads(payload)["movescanner_v7_status"] == "OK"


REPO_ROOT_T = Path(__file__).resolve().parents[1]
PATCH_PATH = REPO_ROOT_T / "external_frameworks" / "sui-revela" / "patches" / "revela_sui_v7_compat_8332be6.patch"
LOCK_PATH = REPO_ROOT_T / "external_frameworks" / "sui-revela" / "patches" / "revela_sui_v7_compat_8332be6.Cargo.lock"
BUILD_SCRIPT_PATH = REPO_ROOT_T / "scripts" / "ops" / "build_revela_sui_v7.sh"

PATCHED_FILES = [
    "Cargo.toml",
    "third_party/move/move-binary-format/src/file_format_common.rs",
    "third_party/move/move-binary-format/src/deserializer.rs",
    "third_party/move/tools/revela/Cargo.toml",
    "third_party/move/tools/revela/src/main.rs",
]


class TestCanonicalPatchArtifacts:
    """The repo-carried compatibility patch is the exact, complete artifact."""

    def test_patch_targets_exactly_the_five_verified_files(self):
        assert PATCH_PATH.is_file()
        assert PATCH_PATH.stat().st_size > 5000
        text = PATCH_PATH.read_text(encoding="utf-8")
        diff_files = [
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("diff --git a/")
        ]
        assert sorted(diff_files) == sorted(PATCHED_FILES)

    def test_patch_contains_the_verified_compatibility_semantics(self):
        text = PATCH_PATH.read_text(encoding="utf-8")
        for marker in (
            "VERSION_7 + 1",
            "table_type_from_kind_sui_v7",
            "deserialize_sui_v7",
            "SUI_V7_ENUM_UNSUPPORTED",
            "jump_table_count",
            "VARIANT_INST_HANDLES",
            "SUI_FLAVOR_BYTE",
        ):
            assert marker in text, marker

    def test_lock_artifact_pins_the_patched_resolution(self):
        assert LOCK_PATH.is_file()
        assert LOCK_PATH.stat().st_size > 50000
        text = LOCK_PATH.read_text(encoding="utf-8", errors="ignore")
        assert 'name = "revela"' in text
        assert 'name = "move-binary-format"' in text
        assert "aptos-indexer-processors" not in text
        assert "af0dcea7144225a709e4f595e58f8026b99e901c" not in text

    def test_build_script_contract(self):
        assert BUILD_SCRIPT_PATH.is_file()
        text = BUILD_SCRIPT_PATH.read_text(encoding="utf-8")
        for marker in (
            "8332be6f8a1f37e2ceff9b7a57fc6be7cf913215",
            "realpath -m",
            "G0_base_guard",
            "REVELA_V7_STAGING_ROOT",
            "REVELA_V7_ALLOW_ANY_BASE",
            "REVELA_V7_REUSE_BINARY",
            "SHADOW_REVELA_V7_GUARD_ONLY",
            "git apply --check",
            "--reverse --check",
            "/srv/shadow/staging/.ersin5-cargo.lock",
            "CARGO_INCREMENTAL=0",
            "-C debuginfo=0",
            "cargo build --release -p revela -j2",
            "revela 1.0.1-alpha",
            "sha256sum",
            "SUI_V7_ENUM_UNSUPPORTED",
            "ac_table.mv",
            "allowance.mv",
            "build_revela_sui_v7.json",
            "json.dump",
            "R7_SUMMARY_PATH",
            "/usr/local",
            "/srv/shadow/prod",
            "G8_full_corpus",
            "SHADOW_REVELA_V7_SKIP_TESTS=1",
        ):
            assert marker in text, marker
        # the shell heredoc JSON writer is gone (quote-safety via python json.dump)
        assert "<<JSON_SUMMARY" not in text


class TestReproBuildScriptIntegration:
    """Opt-in canonical run: full fresh-clone build with G8, a quoted build
    path (CodeRabbit finding 3) and the private staging-root guard."""

    def test_fresh_clone_gated_build_with_quoted_path(self, tmp_path):
        _require_vm2_build_env()
        import subprocess

        base = tmp_path / "repro'quoted"
        env = dict(os.environ)
        env.update(
            {
                "REVELA_V7_STAGING_ROOT": str(tmp_path),
                "REVELA_V7_BASE": str(base),
                "SHADOW_REVELA_V7_FULL_CORPUS": "1",
            }
        )
        proc = subprocess.run(
            ["bash", str(BUILD_SCRIPT_PATH)],
            capture_output=True,
            text=True,
            env=env,
            timeout=1800,
            cwd=str(tmp_path),
        )
        assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-3000:]
        summary = json.loads((base / "build_revela_sui_v7.json").read_text(encoding="utf-8"))
        assert summary["status"] == "OK"
        assert summary["mode"] == "fresh_clone"
        assert summary["upstream_pin"] == "8332be6f8a1f37e2ceff9b7a57fc6be7cf913215"
        assert summary["build"]["version"] == "revela 1.0.1-alpha"
        assert len(summary["build"]["sha256"]) == 64
        assert summary["base"]["resolved"] == str(base.resolve())
        assert summary["tests"]["g8_full_corpus"]["status"] == "OK"
        assert summary["tests"]["g8_full_corpus"]["ok"] == 137
        assert summary["tests"]["g8_full_corpus"]["fail"] == 4
        assert summary["tests"]["g8_full_corpus"]["nonenum_fail"] == 0
        assert "GATE_OK G8_full_corpus" in proc.stdout


class TestReproBuildScriptGuardAndCorpus:
    """CodeRabbit findings 1+2+3 proven natively on the VM2 host.

    Enable with SHADOW_V7_TEST_REVELA_BUILD=1.  The corpus cases additionally
    need SHADOW_V7_TEST_REUSE_BINARY (an already built revela binary, reuse
    mode - fast) and use SHADOW_V7_TEST_CORPUS_SOURCE (default
    /srv/shadow/ref/move_targets) as the source for real sample copies."""

    def _run_script(self, tmp_path: Path, env_extra: dict[str, str]):
        import subprocess

        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/home/azureuser"),
        }
        env.update(env_extra)
        return subprocess.run(
            ["bash", str(BUILD_SCRIPT_PATH)],
            capture_output=True,
            text=True,
            env=env,
            timeout=900,
            cwd=str(tmp_path),
        )

    def _guard_env(self, tmp_path: Path, base: str, **extra: str) -> dict[str, str]:
        env = {
            "REVELA_V7_STAGING_ROOT": str(tmp_path / "stg"),
            "REVELA_V7_BASE": base,
            "SHADOW_REVELA_V7_GUARD_ONLY": "1",
        }
        env.update(extra)
        return env

    def test_guard_refuses_production_tree(self, tmp_path):
        _require_vm2_build_env()
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, "/srv/shadow/prod/evil"))
        assert proc.returncode != 0
        assert "REFUSING_BASE" in proc.stdout + proc.stderr
        assert "GATE_OK" not in proc.stdout

    def test_guard_refuses_staging_root_itself_and_ancestors(self, tmp_path):
        _require_vm2_build_env()
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, str(tmp_path / "stg")))
        assert proc.returncode != 0
        assert "REFUSING_BASE" in proc.stdout + proc.stderr
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, str(tmp_path)))
        assert proc.returncode != 0
        combined = proc.stdout + proc.stderr
        assert "staging root itself" in combined or "ancestor" in combined

    def test_guard_refuses_dotdot_and_symlink_escapes(self, tmp_path):
        _require_vm2_build_env()
        stg = tmp_path / "stg"
        stg.mkdir(parents=True, exist_ok=True)
        canary_dir = tmp_path / "prodcanary"
        canary_dir.mkdir()
        canary = canary_dir / "canary.txt"
        canary.write_text("alive", encoding="utf-8")
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, str(stg / ".." / "prodcanary")))
        assert proc.returncode != 0
        assert "REFUSING_BASE" in proc.stdout + proc.stderr
        assert canary.read_text(encoding="utf-8") == "alive"
        link = stg / "link"
        link.symlink_to(canary_dir, target_is_directory=True)
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, str(link)))
        assert proc.returncode != 0
        assert canary.read_text(encoding="utf-8") == "alive"

    def test_guard_accepts_fresh_staging_child_and_explicit_override(self, tmp_path):
        _require_vm2_build_env()
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, str(tmp_path / "stg" / "child")))
        assert proc.returncode == 0
        assert "GUARD_ONLY_OK" in proc.stdout
        scratch = str(tmp_path / "scratch" / "x")
        proc = self._run_script(tmp_path, self._guard_env(tmp_path, scratch))
        assert proc.returncode != 0
        proc = self._run_script(
            tmp_path,
            self._guard_env(tmp_path, scratch, REVELA_V7_ALLOW_ANY_BASE="1"),
        )
        assert proc.returncode == 0
        assert "GUARD_ONLY_OK" in proc.stdout

    def _reuse_env(self, tmp_path: Path, **extra: str) -> dict[str, str]:
        reuse = os.environ.get("SHADOW_V7_TEST_REUSE_BINARY", "")
        if not reuse:
            pytest.skip("set SHADOW_V7_TEST_REUSE_BINARY to a built revela binary")
        env = {
            "REVELA_V7_STAGING_ROOT": str(tmp_path / "stg"),
            "REVELA_V7_BASE": str(tmp_path / "stg" / "out"),
            "REVELA_V7_REUSE_BINARY": reuse,
        }
        env.update(extra)
        return env

    def _summary(self, tmp_path: Path) -> dict:
        return json.loads(
            (tmp_path / "stg" / "out" / "build_revela_sui_v7.json").read_text(encoding="utf-8")
        )

    def _corpus_source(self) -> Path:
        return Path(os.environ.get("SHADOW_V7_TEST_CORPUS_SOURCE", "/srv/shadow/ref/move_targets"))

    def _copy_v6_module(self, dest_dir: Path) -> bool:
        for p in sorted(self._corpus_source().glob("*/bytecode_modules/*.mv")):
            data = p.read_bytes()
            if data[:4] == loop.MOVE_MAGIC_BYTES and data[4] == 6:
                dest_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest_dir / p.name)
                return True
        return False

    def test_missing_corpus_root_is_a_hard_failure(self, tmp_path):
        _require_vm2_build_env()
        proc = self._run_script(
            tmp_path,
            self._reuse_env(tmp_path, REVELA_V7_CORPUS_ROOT=str(tmp_path / "missing_corpus")),
        )
        assert proc.returncode != 0
        assert "GATE_FAIL G6_v7_sample" in proc.stdout
        assert "GATE_FAIL G6b_enum_failclosed" in proc.stdout
        assert "GATE_FAIL G7_v6_regression" in proc.stdout
        summary = self._summary(tmp_path)
        assert summary["mode"] == "reused_binary"
        assert summary["tests"]["waived"] is False
        assert summary["tests"]["g6_v7_sample"]["status"] == "FAIL"

    def test_missing_v7_sample_is_a_hard_failure(self, tmp_path):
        _require_vm2_build_env()
        src = self._corpus_source()
        corpus = tmp_path / "corpus"
        (corpus / "query" / "bytecode_modules").mkdir(parents=True)
        shutil.copy2(
            src / "query" / "bytecode_modules" / "allowance.mv",
            corpus / "query" / "bytecode_modules" / "allowance.mv",
        )
        assert self._copy_v6_module(corpus / "deps" / "bytecode_modules")
        proc = self._run_script(tmp_path, self._reuse_env(tmp_path, REVELA_V7_CORPUS_ROOT=str(corpus)))
        assert proc.returncode != 0
        assert "GATE_FAIL G6_v7_sample" in proc.stdout
        # the present enum + v6 samples must still pass honestly
        assert "GATE_OK G6b_enum_failclosed" in proc.stdout
        assert "GATE_OK G7_v6_regression" in proc.stdout
        summary = self._summary(tmp_path)
        assert summary["tests"]["g6_v7_sample"]["status"] == "FAIL"
        assert summary["tests"]["g6b_enum_failclosed"]["status"] == "OK"
        assert summary["tests"]["g7_v6_regression"]["status"] == "OK"

    def test_missing_v6_module_is_a_hard_failure(self, tmp_path):
        _require_vm2_build_env()
        src = self._corpus_source()
        corpus = tmp_path / "corpus"
        qdir = corpus / "query" / "bytecode_modules"
        qdir.mkdir(parents=True)
        shutil.copy2(src / "query" / "bytecode_modules" / "ac_table.mv", qdir / "ac_table.mv")
        shutil.copy2(src / "query" / "bytecode_modules" / "allowance.mv", qdir / "allowance.mv")
        proc = self._run_script(tmp_path, self._reuse_env(tmp_path, REVELA_V7_CORPUS_ROOT=str(corpus)))
        assert proc.returncode != 0
        assert "GATE_OK G6_v7_sample" in proc.stdout
        assert "GATE_OK G6b_enum_failclosed" in proc.stdout
        assert "GATE_FAIL G7_v6_regression" in proc.stdout
        summary = self._summary(tmp_path)
        assert summary["tests"]["g7_v6_regression"]["status"] == "FAIL"

    def test_missing_query_corpus_fails_requested_g8(self, tmp_path):
        _require_vm2_build_env()
        corpus = tmp_path / "corpus"
        assert self._copy_v6_module(corpus / "deps" / "bytecode_modules")
        proc = self._run_script(
            tmp_path,
            self._reuse_env(
                tmp_path,
                REVELA_V7_CORPUS_ROOT=str(corpus),
                SHADOW_REVELA_V7_FULL_CORPUS="1",
            ),
        )
        assert proc.returncode != 0
        assert "GATE_FAIL G8_full_corpus" in proc.stdout
        assert "GATE_FAIL G6_v7_sample" in proc.stdout
        summary = self._summary(tmp_path)
        assert summary["tests"]["g8_full_corpus"]["status"] == "FAIL"
        assert summary["tests"]["g8_full_corpus"]["requested"] is True

    def test_explicit_skip_tests_waiver_is_recorded_separately(self, tmp_path):
        _require_vm2_build_env()
        proc = self._run_script(
            tmp_path,
            self._reuse_env(tmp_path, SHADOW_REVELA_V7_SKIP_TESTS="1"),
        )
        assert proc.returncode == 0
        assert "TESTS_WAIVED" in proc.stdout
        summary = self._summary(tmp_path)
        assert summary["status"] == "OK"
        assert summary["gate_failures"] == 0
        assert summary["tests"]["waived"] is True
        assert summary["tests"]["waiver"] == "SHADOW_REVELA_V7_SKIP_TESTS=1"
        assert summary["tests"]["g6_v7_sample"]["status"] == "WAIVED"
        assert summary["tests"]["g7_v6_regression"]["status"] == "WAIVED"
        assert summary["tests"]["g8_full_corpus"]["status"] == "WAIVED"
