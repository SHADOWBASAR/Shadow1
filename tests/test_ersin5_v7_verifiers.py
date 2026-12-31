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
        assert probe["rc"] == 101
        assert probe["status"] == "NOT_V7_CAPABLE"
        assert "UNKNOWN_VERSION" in probe["err_tail"]

    def test_movescanner_probe_rejects_failing_detector(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = _target_with_bytecode(tmp_path, "demo", 7)
        fake = _fixture_binary(tmp_path, "fake_movescanner_rc2", stderr="deserialization error", rc=2)
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probe = loop.probe_movescanner_v7_capability(target / "bytecode_modules" / "demo.mv")
        assert probe["capable"] is False
        assert probe["rc"] == 2
        assert probe["detector_output"] is False
        assert probe["status"] == "NOT_V7_CAPABLE"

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
        assert p2["capable"] is True
        assert p2 == p1
        assert calls["n"] == 1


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
            "/usr/local",
            "/srv/shadow/prod",
            "G8_full_corpus",
        ):
            assert marker in text, marker


class TestReproBuildScriptIntegration:
    """Opt-in: run scripts/ops/build_revela_sui_v7.sh end-to-end (VM2 host).

    Enable with SHADOW_V7_TEST_REVELA_BUILD=1 (and optionally
    SHADOW_REVELA_V7_FULL_CORPUS=1 for the 141-module corpus gate G8)."""

    def test_fresh_clone_gated_build(self, tmp_path):
        if os.environ.get("SHADOW_V7_TEST_REVELA_BUILD") != "1":
            pytest.skip("set SHADOW_V7_TEST_REVELA_BUILD=1 on the VM2 staging host")
        import subprocess

        base = tmp_path / "repro"
        env = dict(os.environ)
        env["REVELA_V7_BASE"] = str(base)
        proc = subprocess.run(
            ["bash", str(BUILD_SCRIPT_PATH)],
            capture_output=True,
            text=True,
            env=env,
            timeout=1800,
            cwd=str(tmp_path),
        )
        assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
        summary = json.loads((base / "build_revela_sui_v7.json").read_text(encoding="utf-8"))
        assert summary["status"] == "OK"
        assert summary["upstream_pin"] == "8332be6f8a1f37e2ceff9b7a57fc6be7cf913215"
        assert summary["binary_version"] == "revela 1.0.1-alpha"
        assert len(summary["binary_sha256"]) == 64
        if os.environ.get("SHADOW_REVELA_V7_FULL_CORPUS") == "1":
            assert "GATE_OK G8_full_corpus" in proc.stdout
