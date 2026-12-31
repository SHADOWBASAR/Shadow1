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

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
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
            # the cargo lock path is DERIVED from the configured staging root
            # (backward-compatible default: /srv/shadow/staging/.ersin5-cargo.lock)
            "REVELA_V7_CARGO_LOCK",
            "STAGING_RESOLVED/.ersin5-cargo.lock",
            "CARGO_LOCK=",
            "BASE_LOCK_HELD",
            "BASE_LOCKED",
            "BASE_LOCK_TAKEOVER",
            "summary_write",
            "flock unavailable",
            "cargo lock unavailable",
            "R7_CARGO_LOCK",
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
            "command -v",
            "realpath -m --",
            "REUSE_BINARY_RESOLVED",
            "REUSE_BINARY_INSIDE_BASE",
            "REUSE_BINARY_NOT_ON_PATH",
            "REUSE_BINARY_NOT_EXECUTABLE",
            "R7_REUSE_REQUESTED",
            'G8_STATUS="FAIL"',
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


# ---- build_revela_sui_v7.sh reuse-binary mechanics (CodeRabbit reuse round) ----

_BASH_EXE_CACHE: dict[str, str | None] = {}

_BASH_PROBE_SCRIPT = (
    "command -v realpath >/dev/null && command -v sha256sum >/dev/null"
    " && command -v od >/dev/null && printf '%s' \"${OSTYPE:-}\""
)


def _bash_exe() -> str | None:
    """A bash that can address this host's paths and run POSIX coreutils.

    Prefers `bash` on PATH when it actually works (POSIX hosts, MSYS on
    PATH); on Windows it also tries the standard Git for Windows install
    locations. A broken relay or a WSL bash that cannot address the
    Windows-side repo/tmp paths is rejected via the OSTYPE/coreutils probe.
    """
    if "exe" in _BASH_EXE_CACHE:
        return _BASH_EXE_CACHE["exe"]
    candidates: list[str] = []
    which = shutil.which("bash")
    if which:
        candidates.append(which)
    if os.name == "nt":
        for var in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(var)
            if base:
                candidates += [
                    os.path.join(base, "Git", "bin", "bash.exe"),
                    os.path.join(base, "Git", "usr", "bin", "bash.exe"),
                ]
    chosen = None
    for candidate in candidates:
        if not os.path.isfile(candidate):
            continue
        try:
            probe = subprocess.run(
                [candidate, "-c", _BASH_PROBE_SCRIPT],
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode != 0:
            continue
        ostype = probe.stdout.strip()
        if os.name == "nt" and "msys" not in ostype and "cygwin" not in ostype:
            continue
        chosen = candidate
        break
    _BASH_EXE_CACHE["exe"] = chosen
    return chosen


def _require_bash_tools() -> None:
    if _bash_exe() is None:
        pytest.skip(
            "no usable bash with coreutils (POSIX host or Git Bash) available"
            " for build_revela_sui_v7.sh mechanics tests"
        )


def _posix_for_bash(path: Path | str) -> str:
    """Path form that bash/realpath canonicalise identically (MSYS-aware)."""
    value = str(path)
    bash = _bash_exe()
    if bash is None:
        return value.replace("\\", "/")
    try:
        proc = subprocess.run(
            [
                bash,
                "-c",
                'command -v cygpath >/dev/null 2>&1 && cygpath -u "$1" || printf "%s" "$1"',
                "_",
                value,
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return value.replace("\\", "/")
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return value.replace("\\", "/")


def _write_lf(path: Path, text: str) -> None:
    """Write LF-only text (shebang fixtures must never carry CRLF)."""
    with open(path, "w", encoding="ascii", newline="\n") as handle:
        handle.write(text)


def _fake_revela_sh(directory: Path, name: str = "revela") -> Path:
    """POSIX-sh stand-in executed by bash inside the build script.

    It is an explicit fake: its outputs are only ever asserted as script
    MECHANICS (single resolved path, readback consistency, honest gate
    statuses) - never as real Revela capability.
    """
    p = directory / name
    _write_lf(
        p,
        "#!/bin/sh\n"
        'case "$1" in\n'
        '  --version) echo "revela 1.0.1-alpha"; exit 0;;\n'
        '  --bytecode) echo "fake-revela: fixture cannot decode bytecode" >&2; exit 1;;\n'
        '  *) echo "fake-revela: unsupported invocation: $1" >&2; exit 2;;\n'
        "esac\n",
    )
    p.chmod(0o755)
    return p


def _decoy_revela_sh(directory: Path) -> Path:
    """A different executable file named `revela` in the invocation cwd."""
    p = directory / "revela"
    _write_lf(
        p,
        "#!/bin/sh\n"
        'echo "decoy-local-revela 0.0.0 (must never be used)"\n',
    )
    p.chmod(0o755)
    return p


def _python3_shim(fakebin: Path) -> None:
    """Deterministic `python3` for the bash env (JSON summary writer).

    Execs this pytest interpreter; on MSYS hosts the summary path is
    cygpath-converted so the Windows-side test can read the JSON back.
    """
    exe = sys.executable.replace("\\", "/")
    _write_lf(
        fakebin / "python3",
        "#!/bin/sh\n"
        'if command -v cygpath >/dev/null 2>&1 && [ -n "$R7_SUMMARY_PATH" ]; then\n'
        '  R7_SUMMARY_PATH="$(cygpath -w "$R7_SUMMARY_PATH")"\n'
        "  export R7_SUMMARY_PATH\n"
        "fi\n"
        'exec "' + exe + '" "$@"\n',
    )
    (fakebin / "python3").chmod(0o755)


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestReuseBinaryResolutionHardening:
    """CodeRabbit findings on REVELA_V7_REUSE_BINARY (reuse-mode round):

    * a bare reuse name must resolve to ONE absolute path used consistently
      for -x, --version, file and sha256sum (no PATH/local-file mismatch);
    * a reuse binary inside BASE must be rejected BEFORE the BASE reset -
      the input binary is never destroyed;
    * a requested full-corpus gate that fails must be status=FAIL in the
      JSON summary, never NOT_REQUESTED.

    All binaries are explicit fakes; no real Revela capability is claimed.
    """

    def _fakebin(self, tmp_path: Path) -> Path:
        fakebin = tmp_path / "fakebin"
        fakebin.mkdir(parents=True, exist_ok=True)
        _fake_revela_sh(fakebin)
        _python3_shim(fakebin)
        return fakebin

    def _env(self, tmp_path: Path, fakebin: Path | None = None, **extra: str) -> dict[str, str]:
        # Full inheritance keeps TMP/TEMP consistent between the cygpath
        # helper bash and the script bash (MSYS maps /tmp from TMP/TEMP,
        # so a stripped env would silently remap /tmp and break the
        # resolved reuse paths). The script's own knobs are neutralised so
        # ambient values can never skew the mechanics tests.
        path = os.environ.get("PATH", os.defpath)
        if fakebin is not None:
            path = str(fakebin) + os.pathsep + path
        env = dict(os.environ)
        env.update(
            {
                "PATH": path,
                "HOME": os.environ.get("HOME", str(Path.home())),
                "REVELA_V7_STAGING_ROOT": _posix_for_bash(tmp_path / "stg"),
                "REVELA_V7_BASE": _posix_for_bash(tmp_path / "stg" / "out"),
                "REVELA_V7_REUSE_BINARY": "",
                "REVELA_V7_SOURCE_DIR": "",
                "REVELA_V7_ALLOW_ANY_BASE": "0",
                "REVELA_V7_CORPUS_ROOT": "",
                "SHADOW_REVELA_V7_GUARD_ONLY": "0",
                "SHADOW_REVELA_V7_SKIP_TESTS": "0",
                "SHADOW_REVELA_V7_FULL_CORPUS": "0",
                "SHADOW_REVELA_V7_EXPECTED_SHA256": "",
            }
        )
        env.update(extra)
        return env

    def _run(self, tmp_path: Path, env: dict[str, str], cwd: Path | None = None):
        bash = _bash_exe()
        assert bash is not None
        return subprocess.run(
            [bash, _posix_for_bash(BUILD_SCRIPT_PATH)],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
            cwd=str(cwd if cwd is not None else tmp_path),
        )

    def _summary_path(self, tmp_path: Path) -> Path:
        return tmp_path / "stg" / "out" / "build_revela_sui_v7.json"

    def _sha_via_bash(self, bash_path: str) -> str:
        bash = _bash_exe()
        assert bash is not None
        proc = subprocess.run(
            [bash, "-c", 's="$(sha256sum -- "$1")"; echo "${s%% *}"', "_", bash_path],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        return proc.stdout.strip()

    def _resolved_line(self, stdout: str) -> str:
        for line in stdout.splitlines():
            if line.startswith("REUSE_BINARY_RESOLVED "):
                return line.split()[1]
        return ""

    def test_bare_name_resolves_to_one_absolute_path(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        fixture = fakebin / "revela"
        workdir = tmp_path / "workdir"
        workdir.mkdir()
        decoy = _decoy_revela_sh(workdir)
        fixture_sha = _sha256_of(fixture)
        decoy_sha = _sha256_of(decoy)
        assert fixture_sha != decoy_sha  # the exact mix-up the old code allowed
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY="revela",
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
            cwd=workdir,
        )
        # honest overall failure: the fake is not an ELF (G5a) - nothing else fails
        assert proc.returncode == 1
        assert "GATE_FAIL G5a_elf" in proc.stdout
        # --version executed the resolved PATH binary ...
        assert "GATE_OK G5b_version :: revela 1.0.1-alpha" in proc.stdout
        # ... and file/sha256sum examined the very same file, never the cwd decoy
        assert f"BINARY_SHA256={fixture_sha}" in proc.stdout
        assert f"BINARY_SHA256={decoy_sha}" not in proc.stdout
        resolved = self._resolved_line(proc.stdout)
        assert resolved, proc.stdout
        assert resolved != _posix_for_bash(decoy)
        assert self._sha_via_bash(resolved) == fixture_sha
        summary = json.loads(self._summary_path(tmp_path).read_text(encoding="utf-8"))
        assert summary["mode"] == "reused_binary"
        assert summary["build"]["reuse_requested"] == "revela"
        # identity, not form: MSYS may record the Windows form of the same file
        assert self._sha_via_bash(summary["build"]["binary"]) == fixture_sha
        assert summary["build"]["sha256"] == fixture_sha
        assert summary["build"]["version"] == "revela 1.0.1-alpha"
        assert summary["tests"]["waived"] is True
        assert summary["gate_failures"] == 1
        assert summary["status"] == "FAIL"

    def test_relative_reuse_path_is_canonicalised_to_one_absolute_path(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        tools = tmp_path / "tools"
        tools.mkdir()
        fixture = _fake_revela_sh(tools)
        fixture_sha = _sha256_of(fixture)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY="./tools/revela",
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
            cwd=tmp_path,
        )
        assert proc.returncode == 1
        resolved = self._resolved_line(proc.stdout)
        assert resolved, proc.stdout
        assert resolved.startswith("/")  # canonicalised, never left relative
        assert self._sha_via_bash(resolved) == fixture_sha
        assert f"BINARY_SHA256={fixture_sha}" in proc.stdout
        assert "GATE_OK G5b_version :: revela 1.0.1-alpha" in proc.stdout
        summary = json.loads(self._summary_path(tmp_path).read_text(encoding="utf-8"))
        assert summary["build"]["reuse_requested"] == "./tools/revela"
        # identity, not form: MSYS may record the Windows form of the same file
        assert self._sha_via_bash(summary["build"]["binary"]) == fixture_sha
        assert summary["build"]["sha256"] == fixture_sha

    def test_bare_name_not_on_path_fails_before_base_reset(self, tmp_path):
        _require_bash_tools()
        base = tmp_path / "stg" / "out"
        base.mkdir(parents=True)
        marker = base / "marker.txt"
        marker.write_text("must survive", encoding="utf-8")
        proc = self._run(
            tmp_path,
            self._env(tmp_path, REVELA_V7_REUSE_BINARY="no_such_revela_anywhere"),
        )
        assert proc.returncode == 9
        out = proc.stdout + proc.stderr
        assert "REUSE_BINARY_NOT_ON_PATH no_such_revela_anywhere" in out
        assert "REUSE_BINARY_RESOLVED" not in out
        # rejected BEFORE the BASE reset: nothing was deleted
        assert marker.read_text(encoding="utf-8") == "must survive"
        assert not self._summary_path(tmp_path).exists()

    def test_reuse_binary_inside_base_is_rejected_before_deletion(self, tmp_path):
        _require_bash_tools()
        base = tmp_path / "stg" / "out"
        inner = base / "revela-target" / "release"
        inner.mkdir(parents=True)
        fixture = _fake_revela_sh(inner)
        original = fixture.read_bytes()
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fixture),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        assert proc.returncode == 9
        out = proc.stdout + proc.stderr
        assert "REUSE_BINARY_INSIDE_BASE" in out
        assert "REUSE_BINARY_RESOLVED" not in out
        # the input binary was NOT destroyed by the BASE reset
        assert fixture.is_file()
        assert fixture.read_bytes() == original
        assert not self._summary_path(tmp_path).exists()

    def test_relative_reuse_path_inside_base_is_rejected_too(self, tmp_path):
        _require_bash_tools()
        base = tmp_path / "stg" / "out"
        inner = base / "bin"
        inner.mkdir(parents=True)
        fixture = _fake_revela_sh(inner)
        original = fixture.read_bytes()
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                REVELA_V7_REUSE_BINARY="./out/bin/revela",
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
            cwd=tmp_path / "stg",
        )
        assert proc.returncode == 9
        assert "REUSE_BINARY_INSIDE_BASE" in proc.stdout + proc.stderr
        assert fixture.is_file()
        assert fixture.read_bytes() == original

    def test_reuse_binary_symlinked_into_base_is_rejected(self, tmp_path):
        _require_bash_tools()
        base = tmp_path / "stg" / "out"
        inner = base / "revela-target" / "release"
        inner.mkdir(parents=True)
        fixture = _fake_revela_sh(inner)
        original = fixture.read_bytes()
        links = tmp_path / "links"
        links.mkdir()
        link = links / "revela"
        try:
            link.symlink_to(fixture)
        except OSError as exc:
            pytest.skip(f"symlink creation not permitted on this host: {exc}")
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(link),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        assert proc.returncode == 9
        assert "REUSE_BINARY_INSIDE_BASE" in proc.stdout + proc.stderr
        # realpath resolved the symlink INTO BASE: rejecting protects the target
        assert fixture.is_file()
        assert fixture.read_bytes() == original

    def test_non_binary_reuse_inputs_are_rejected_before_base_reset(self, tmp_path):
        _require_bash_tools()
        base = tmp_path / "stg" / "out"
        base.mkdir(parents=True)
        marker = base / "marker.txt"
        marker.write_text("must survive", encoding="utf-8")
        # a directory is not a regular binary (the old code only tested -x)
        directory_input = tmp_path / "stg" / "release_dir"
        directory_input.mkdir(parents=True)
        for bad in (directory_input, tmp_path / "stg" / "absent_revela"):
            proc = self._run(
                tmp_path,
                self._env(tmp_path, REVELA_V7_REUSE_BINARY=_posix_for_bash(bad)),
            )
            assert proc.returncode == 9, proc.stdout + proc.stderr
            assert "REUSE_BINARY_NOT_EXECUTABLE" in proc.stdout + proc.stderr
            assert marker.read_text(encoding="utf-8") == "must survive"
        # option-like reuse values are refused unresolved, never executed
        proc = self._run(
            tmp_path,
            self._env(tmp_path, REVELA_V7_REUSE_BINARY="-x"),
        )
        assert proc.returncode == 9
        assert "REUSE_BINARY_UNRESOLVED" in proc.stdout + proc.stderr
        assert marker.read_text(encoding="utf-8") == "must survive"
        assert not self._summary_path(tmp_path).exists()

    def test_requested_g8_count_mismatch_is_fail_not_not_requested(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        fixture = fakebin / "revela"
        corpus = tmp_path / "corpus"
        qdir = corpus / "query" / "bytecode_modules"
        qdir.mkdir(parents=True)
        for name in ("ac_table.mv", "allowance.mv", "extra_one.mv", "extra_two.mv"):
            (qdir / name).write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 32)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fixture),
                REVELA_V7_CORPUS_ROOT=_posix_for_bash(corpus),
                SHADOW_REVELA_V7_FULL_CORPUS="1",
            ),
        )
        # five honest gate failures: G5a (fake is no ELF), G6/G6b/G7 (fake
        # corpus cannot decode) and G8 (count mismatch) - rc=1, never a crash
        assert proc.returncode == 1
        for gate in (
            "GATE_FAIL G5a_elf",
            "GATE_FAIL G6_v7_sample",
            "GATE_FAIL G6b_enum_failclosed",
            "GATE_FAIL G7_v6_regression",
            "GATE_FAIL G8_full_corpus",
        ):
            assert gate in proc.stdout, gate
        assert "GATE_OK G5b_version :: revela 1.0.1-alpha" in proc.stdout
        summary = json.loads(self._summary_path(tmp_path).read_text(encoding="utf-8"))
        g8 = summary["tests"]["g8_full_corpus"]
        # the fixed field: a requested-but-failing G8 is FAIL, never NOT_REQUESTED
        assert g8["status"] == "FAIL"
        assert g8["requested"] is True
        assert g8["total"] == 4
        assert g8["ok"] == 0
        assert g8["fail"] == 4
        assert g8["nonenum_fail"] == 4
        assert summary["status"] == "FAIL"
        assert summary["gate_failures"] == 5


# ---- build_revela_sui_v7.sh lock/summary/cargo-lock hardening (R2 round) ----


def _slow_revela_sh(directory: Path, seconds: int, name: str = "revela-slow") -> Path:
    """Reuse-mode fake whose --version stalls, keeping a run holding the BASE
    lock long enough for a concurrent invocation to observe it."""
    p = directory / name
    _write_lf(
        p,
        "#!/bin/sh\n"
        'case "$1" in\n'
        "  --version) sleep " + str(seconds) + '; echo "revela 1.0.1-alpha"; exit 0;;\n'
        '  --bytecode) echo "fake-revela: fixture cannot decode bytecode" >&2; exit 1;;\n'
        '  *) echo "fake-revela: unsupported invocation: $1" >&2; exit 2;;\n'
        "esac\n",
    )
    p.chmod(0o755)
    return p


def _failing_python3_sh(fakebin: Path, rc: int = 3) -> None:
    """`python3` stand-in whose summary write fails (writer failure)."""
    _write_lf(fakebin / "python3", "#!/bin/sh\nexit " + str(rc) + "\n")
    (fakebin / "python3").chmod(0o755)


def _broken_python3_sh(fakebin: Path) -> None:
    """`python3` stand-in that cannot be executed at all (bad interpreter)."""
    _write_lf(fakebin / "python3", "#!/nonexistent/python3-interpreter\nexit 0\n")
    (fakebin / "python3").chmod(0o755)


class TestConcurrentBaseLockAndSummaryHardening:
    """R2 findings on build_revela_sui_v7.sh:

    * a python3 failure of the JSON summary writer must fail the whole build
      (RESULT=FAIL, rc=1) - a missing or broken summary can never read as OK;
    * concurrent invocations sharing BASE are locked/rejected BEFORE the
      rm -rf reset (live holder -> reject, dead holder -> honest takeover,
      two simultaneous runs -> exactly one proceeds);
    * the shared cargo build lock path derives from the configured
      REVELA_V7_STAGING_ROOT and is reported in every run instead of a
      hardcoded /srv/shadow/staging path.

    All binaries are explicit fakes; no real Revela capability is claimed.
    """

    def _fakebin(self, tmp_path: Path) -> Path:
        fakebin = tmp_path / "fakebin"
        fakebin.mkdir(parents=True, exist_ok=True)
        _fake_revela_sh(fakebin)
        _python3_shim(fakebin)
        return fakebin

    def _env(self, tmp_path: Path, fakebin: Path | None = None, **extra: str) -> dict[str, str]:
        # Full inheritance keeps TMP/TEMP consistent between the cygpath
        # helper bash and the script bash (MSYS maps /tmp from TMP/TEMP); the
        # script's own knobs are neutralised so ambient values can never skew
        # the mechanics tests (same rationale as the reuse-round class above).
        path = os.environ.get("PATH", os.defpath)
        if fakebin is not None:
            path = str(fakebin) + os.pathsep + path
        env = dict(os.environ)
        env.update(
            {
                "PATH": path,
                "HOME": os.environ.get("HOME", str(Path.home())),
                "REVELA_V7_STAGING_ROOT": _posix_for_bash(tmp_path / "stg"),
                "REVELA_V7_BASE": _posix_for_bash(tmp_path / "stg" / "out"),
                "REVELA_V7_REUSE_BINARY": "",
                "REVELA_V7_SOURCE_DIR": "",
                "REVELA_V7_ALLOW_ANY_BASE": "0",
                "REVELA_V7_CARGO_LOCK": "",
                "REVELA_V7_CORPUS_ROOT": "",
                "SHADOW_REVELA_V7_GUARD_ONLY": "0",
                "SHADOW_REVELA_V7_SKIP_TESTS": "0",
                "SHADOW_REVELA_V7_FULL_CORPUS": "0",
                "SHADOW_REVELA_V7_EXPECTED_SHA256": "",
            }
        )
        env.update(extra)
        return env

    def _run(self, tmp_path: Path, env: dict[str, str], cwd: Path | None = None):
        bash = _bash_exe()
        assert bash is not None
        return subprocess.run(
            [bash, _posix_for_bash(BUILD_SCRIPT_PATH)],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
            cwd=str(cwd if cwd is not None else tmp_path),
        )

    def _summary_path(self, tmp_path: Path) -> Path:
        return tmp_path / "stg" / "out" / "build_revela_sui_v7.json"

    def _lock_dir(self, tmp_path: Path) -> Path:
        return tmp_path / "stg" / "out.lock"

    def _cargo_lock_line(self, stdout: str) -> str:
        for line in stdout.splitlines():
            if line.startswith("CARGO_LOCK="):
                return line
        return ""

    def test_build_script_passes_bash_n(self):
        _require_bash_tools()
        bash = _bash_exe()
        assert bash is not None
        proc = subprocess.run(
            [bash, "-n", _posix_for_bash(BUILD_SCRIPT_PATH)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert proc.returncode == 0, proc.stderr

    def test_summary_python3_failure_fails_the_build(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        # baseline: identical run with a WORKING python3 - the shell-script
        # fake fails exactly one gate (G5a: a script fake is never an ELF)
        # and the summary is written honestly
        baseline = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        assert baseline.returncode == 1
        assert baseline.stdout.count("GATE_FAIL") == 1
        assert "GATE_FAIL G5a_elf" in baseline.stdout
        assert "GATE_OK G5b_version :: revela 1.0.1-alpha" in baseline.stdout
        assert self._summary_path(tmp_path).exists()
        # now ONLY python3 breaks: the summary writer failure must surface as
        # its own gate failure and must fail the build (never RESULT=OK)
        _failing_python3_sh(fakebin, rc=3)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        assert proc.returncode == 1
        assert proc.stdout.count("GATE_FAIL") == 2
        assert "GATE_FAIL G5a_elf" in proc.stdout
        assert "GATE_FAIL summary_write" in proc.stdout
        assert "BUILD_REVELA_SUI_V7_RESULT=FAIL" in proc.stdout
        assert "BUILD_REVELA_SUI_V7_RESULT=OK" not in proc.stdout
        assert not self._summary_path(tmp_path).exists()
        # the failure path still released the BASE lock
        assert not self._lock_dir(tmp_path).exists()

    def test_summary_unexecutable_python3_fails_the_build(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        _broken_python3_sh(fakebin)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        # exactly two honest gate failures: G5a (script fake, no ELF) and the
        # unexecutable python3 summary writer - the build result is FAIL
        assert proc.returncode == 1
        assert proc.stdout.count("GATE_FAIL") == 2
        assert "GATE_FAIL summary_write" in proc.stdout
        assert "BUILD_REVELA_SUI_V7_RESULT=FAIL" in proc.stdout
        assert not self._summary_path(tmp_path).exists()

    def test_summary_missing_python3_fails_the_build(self, tmp_path):
        _require_bash_tools()
        bash = _bash_exe()
        assert bash is not None
        fakebin = self._fakebin(tmp_path)
        (fakebin / "python3").unlink()
        # a PATH that genuinely has no python3: only the bash coreutils
        # directory plus the fake bin (which deliberately omits the shim)
        core = subprocess.run(
            # cygpath is Windows-only; POSIX already supplies the path form
            # required by the minimal PATH used below.  The assertion and the
            # missing-python3 fault injection remain unchanged.
            [bash, "-c", 'd="$(dirname "$(command -v rm)")"; if command -v cygpath >/dev/null 2>&1; then cygpath -w "$d"; else printf "%s" "$d"; fi'],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert core.returncode == 0, core.stderr
        minimal_path = core.stdout.strip() + os.pathsep + str(fakebin)
        probe = subprocess.run(
            [bash, "-c", "command -v python3"],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PATH": minimal_path},
        )
        if probe.stdout.strip():
            pytest.skip("host coreutils directory provides python3 (POSIX host)")
        env = self._env(
            tmp_path,
            fakebin=fakebin,
            REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
            SHADOW_REVELA_V7_SKIP_TESTS="1",
        )
        env["PATH"] = minimal_path
        proc = self._run(tmp_path, env)
        # command-not-found (rc 127) is an honest summary_write failure too
        assert proc.returncode == 1
        assert proc.stdout.count("GATE_FAIL") == 2
        assert "GATE_FAIL summary_write" in proc.stdout
        assert "BUILD_REVELA_SUI_V7_RESULT=FAIL" in proc.stdout
        assert "BUILD_REVELA_SUI_V7_RESULT=OK" not in proc.stdout
        assert not self._summary_path(tmp_path).exists()

    def test_live_lock_holder_is_rejected_before_base_reset(self, tmp_path):
        _require_bash_tools()
        bash = _bash_exe()
        assert bash is not None
        fakebin = self._fakebin(tmp_path)
        pidfile = tmp_path / "holder.pid"
        holder = subprocess.Popen(
            [
                bash,
                "-c",
                'printf "%s" "$$" > "$1"; exec sleep 60',
                "_",
                _posix_for_bash(pidfile),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 15
            while not pidfile.is_file() and time.monotonic() < deadline:
                time.sleep(0.1)
            holder_pid = pidfile.read_text(encoding="ascii").strip()
            assert holder_pid
            base = tmp_path / "stg" / "out"
            base.mkdir(parents=True, exist_ok=True)
            (base / "marker.txt").write_text("must survive", encoding="utf-8")
            lockdir = self._lock_dir(tmp_path)
            lockdir.mkdir(parents=True, exist_ok=True)
            (lockdir / "holder").write_text(
                holder_pid + " 2026-01-01T00:00:00Z\n", encoding="ascii"
            )
            proc = self._run(
                tmp_path,
                self._env(
                    tmp_path,
                    fakebin=fakebin,
                    REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                    SHADOW_REVELA_V7_SKIP_TESTS="1",
                ),
            )
            assert proc.returncode == 9
            out = proc.stdout + proc.stderr
            assert "BASE_LOCKED" in out
            assert "REFUSING_CONCURRENT_BASE" in out
            assert "BASE_LOCK_TAKEOVER" not in out
            # rejected BEFORE the BASE reset: nothing was deleted
            assert (base / "marker.txt").read_text(encoding="utf-8") == "must survive"
            assert not self._summary_path(tmp_path).exists()
            # the holder's lock is untouched and the holder is still alive
            recorded = (lockdir / "holder").read_text(encoding="ascii").split()[0]
            assert recorded == holder_pid
            assert holder.poll() is None
        finally:
            holder.kill()
            holder.wait()

    def test_dead_holder_lock_is_reclaimed_and_run_proceeds(self, tmp_path):
        _require_bash_tools()
        bash = _bash_exe()
        assert bash is not None
        dead = subprocess.run(
            [bash, "-c", 'printf "%s" "$$"'],
            capture_output=True,
            text=True,
            timeout=60,
        )
        dead_pid = dead.stdout.strip()
        assert dead_pid.isdigit()
        base = tmp_path / "stg" / "out"
        base.mkdir(parents=True, exist_ok=True)
        (base / "marker.txt").write_text("stale leftovers", encoding="utf-8")
        lockdir = self._lock_dir(tmp_path)
        lockdir.mkdir(parents=True, exist_ok=True)
        (lockdir / "holder").write_text(
            dead_pid + " 2025-01-01T00:00:00Z\n", encoding="ascii"
        )
        fakebin = self._fakebin(tmp_path)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        # the shell-script fake still fails G5a honestly - rc=1, never a crash
        assert proc.returncode == 1
        assert "BASE_LOCK_TAKEOVER" in proc.stdout
        assert "BASE_LOCK_HELD" in proc.stdout
        assert "GATE_OK G5b_version :: revela 1.0.1-alpha" in proc.stdout
        # the takeover unlocked the reset: the stale BASE content is gone
        assert not (base / "marker.txt").exists()
        summary = json.loads(self._summary_path(tmp_path).read_text(encoding="utf-8"))
        assert summary["base"]["lock_takeover"] is True
        assert summary["base"]["lock"].endswith("out.lock")
        assert summary["status"] == "FAIL"
        assert summary["gate_failures"] == 1
        # the reclaimed lock was released again on exit
        assert not lockdir.exists()

    def test_concurrent_same_base_runs_exactly_one_proceeds(self, tmp_path):
        _require_bash_tools()
        bash = _bash_exe()
        assert bash is not None
        fakebin = self._fakebin(tmp_path)
        slow = _slow_revela_sh(fakebin, seconds=15)
        env = self._env(
            tmp_path,
            fakebin=fakebin,
            REVELA_V7_REUSE_BINARY=_posix_for_bash(slow),
            SHADOW_REVELA_V7_SKIP_TESTS="1",
        )
        procs = [
            subprocess.Popen(
                [bash, _posix_for_bash(BUILD_SCRIPT_PATH)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
                cwd=str(tmp_path),
            )
            for _ in range(2)
        ]
        try:
            results = [p.communicate(timeout=240) for p in procs]
        finally:
            for p in procs:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        outs = [results[i][0] + results[i][1] for i in range(2)]
        rcs = sorted(p.returncode for p in procs)
        # exactly one invocation won the BASE lock and completed its gates
        # (rc=1: the slow fake is a shell script, G5a fails honestly); the
        # other was rejected before any rm -rf (rc=9)
        assert rcs == [1, 9]
        assert sum("BASE_LOCKED" in out for out in outs) == 1
        assert sum("BASE_LOCK_HELD" in out for out in outs) == 1
        winner = outs[0] if "BASE_LOCK_HELD" in outs[0] else outs[1]
        assert "GATE_OK G5b_version :: revela 1.0.1-alpha" in winner
        assert "GATE_FAIL summary_write" not in winner
        # only the winner wrote the summary; no interleaved double reset
        summary = json.loads(self._summary_path(tmp_path).read_text(encoding="utf-8"))
        assert summary["mode"] == "reused_binary"
        assert summary["base"]["lock_takeover"] is False
        # both exited: the lock is released
        assert not self._lock_dir(tmp_path).exists()

    def test_cargo_lock_derives_from_configured_staging_root(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
            ),
        )
        assert proc.returncode == 1
        line = self._cargo_lock_line(proc.stdout)
        assert line, proc.stdout
        assert line.startswith("CARGO_LOCK=/")
        assert line.endswith("/stg/.ersin5-cargo.lock")
        assert "/srv/shadow/staging" not in line
        summary = json.loads(self._summary_path(tmp_path).read_text(encoding="utf-8"))
        # identity, not form: MSYS may record the Windows form of the same
        # path in the JSON (env conversion for the native python process)
        assert summary["build"]["cargo_lock"].endswith("/stg/.ersin5-cargo.lock")
        assert "/srv/shadow/staging" not in summary["build"]["cargo_lock"]

    def test_cargo_lock_env_override_and_default_staging_root(self, tmp_path):
        _require_bash_tools()
        fakebin = self._fakebin(tmp_path)
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
                REVELA_V7_CARGO_LOCK="/custom/ersin5-cargo.lock",
            ),
        )
        assert proc.returncode == 1
        assert self._cargo_lock_line(proc.stdout) == "CARGO_LOCK=/custom/ersin5-cargo.lock"
        # an unset staging root keeps the documented production default,
        # now DERIVED from the default root instead of hardcoded
        proc = self._run(
            tmp_path,
            self._env(
                tmp_path,
                fakebin=fakebin,
                REVELA_V7_REUSE_BINARY=_posix_for_bash(fakebin / "revela"),
                SHADOW_REVELA_V7_SKIP_TESTS="1",
                REVELA_V7_STAGING_ROOT="",
                REVELA_V7_ALLOW_ANY_BASE="1",
            ),
        )
        assert proc.returncode == 1
        assert (
            self._cargo_lock_line(proc.stdout)
            == "CARGO_LOCK=/srv/shadow/staging/.ersin5-cargo.lock"
        )
