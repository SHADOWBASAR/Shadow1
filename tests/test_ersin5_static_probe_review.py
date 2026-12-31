#!/usr/bin/env python3
"""Focused negative tests for the CodeRabbit review of the v7 probe hardening.

Pins the three review findings on scripts/ops/vm2_static_decompile_loop.py:

1. _v7_probe_tmp_root: a NEW probe root is created privately (mode 0700,
   umask-defeated, POSIX enforcement); an EXISTING root - including an
   intentionally shared operator root such as the canonical production IPC
   directory - is only validated (usable directory) and never re-chmod-ed,
   preserving the explicit shared-root semantics.
2. probe_movescanner_v7_capability: when the sandbox itself cannot be
   created inside an available root (TemporaryDirectory OSError), the probe
   fails closed with the NON-cached PROBE_TMP_ROOT_UNAVAILABLE verdict instead
   of crashing the static loop; the binary is never executed for that attempt
   and the next cycle retries honestly.
3. probe_revela_v7_capability: the OK_V7_ENUM_ONLY_SAMPLES hard cache is
   written only when EVERY probed candidate failed with the module-specific
   enum limitation exclusively; a mixed batch (enum + timeout / unrelated
   panic / other failure) stays UNPROVEN, uncached and is re-probed.

Honesty rules (mirroring tests/test_ersin5_v7_verifiers.py): the production
functions run for real; test doubles exist only at true boundaries - real
subprocess fixture binaries for probe classification (their successes are
asserted only as probe/cache mechanics, never as real Revela/MoveScanner
capability claims) - plus boundary monkeypatches (tempfile.TemporaryDirectory,
os.access) only where the OS itself cannot be made to fail deterministically
on both platforms.  No assertion is weakened to make a test pass.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from scripts.ops import vm2_static_decompile_loop as loop

ENUM_ERROR = (
    "SUI_V7_ENUM_UNSUPPORTED: module uses Move enum datatypes which this "
    "Revela build cannot represent"
)
UNRELATED_PANIC = (
    "thread 'main' panicked at src/decompiler/mod.rs:12:3: unrelated decompiler bug"
)
OK_DECOMPILE_STDOUT = "module 0x2::demo { public fun ok(): u64 { 1 } }"


def _reset_probe_cache() -> None:
    loop._V7_PROBE_CACHE.clear()


def _v7_module(tmp_path: Path, name: str) -> Path:
    """A real on-disk v7 bytecode sample for the probe candidates."""
    bc = tmp_path / "bytecode_modules"
    bc.mkdir(parents=True, exist_ok=True)
    p = bc / name
    p.write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
    return p


def _revela_dispatch_fixture(
    tmp_path: Path,
    name: str,
    rules: dict[str, tuple[str, int, int | None]],
) -> Path:
    """Real subprocess fixture dispatching on the probed module filename.

    rules maps module filename -> (stderr_text, exit_code, hang_seconds).
    An unmatched module gets a successful decompile answer.  Fixtures exist to
    exercise probe classification only - never to claim a real tool success.
    """
    if os.name == "nt":
        lines = ["@echo off", "set ARG=%~nx2"]
        for needle, (err_text, rc, hang) in rules.items():
            lines.append('if "%ARG%"=="' + needle + '" (')
            if hang:
                lines.append("  ping -n " + str(hang + 1) + " 127.0.0.1 >nul")
            if err_text:
                lines.append("  echo " + err_text + " 1>&2")
            lines.append("  exit /b " + str(rc) + ")")
        lines.append("echo " + OK_DECOMPILE_STDOUT)
        lines.append("exit /b 0")
        p = tmp_path / (name + ".cmd")
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    lines = ["#!/bin/sh", 'arg="$(basename "$2")"', 'case "$arg" in']
    for needle, (err_text, rc, hang) in rules.items():
        lines.append("  " + needle + ")")
        if hang:
            lines.append("    sleep " + str(hang))
        if err_text:
            lines.append('    echo "' + err_text + '" >&2')
        lines.append("    exit " + str(rc) + ";;")
    lines.append("  *)")
    lines.append('    echo "' + OK_DECOMPILE_STDOUT + '"')
    lines.append("    exit 0;;")
    lines.append("esac")
    p = tmp_path / name
    p.write_text("\n".join(lines) + "\n", encoding="ascii")
    p.chmod(0o755)
    return p


def _movescanner_graph_fixture(tmp_path: Path, name: str, graph: str | None) -> Path:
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


class TestProbeTmpRootPrivacy:
    """CodeRabbit finding 1: private 0700 for NEW roots; existing (explicitly
    shared) roots are validated only, never re-chmod-ed."""

    def test_new_probe_root_is_created_private_0700(self, tmp_path, monkeypatch):
        fresh = tmp_path / "fresh_probe_ipc"
        assert not fresh.exists()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(fresh))
        resolved = loop._v7_probe_tmp_root()
        assert resolved == str(fresh)
        assert fresh.is_dir()
        if os.name == "posix":
            # exact private mode; Windows has no per-mode dir permissions
            assert stat.S_IMODE(os.stat(fresh).st_mode) == 0o700

    def test_new_probe_root_mode_defeats_a_hostile_umask(self, tmp_path, monkeypatch):
        """mkdir's mode argument is umask-filtered; the private mode of a new
        probe root must not depend on the ambient umask."""
        if os.name != "posix":
            pytest.skip("umask semantics are POSIX-only")
        fresh = tmp_path / "umask_probe_ipc"
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(fresh))
        old_umask = os.umask(0o700)
        try:
            resolved = loop._v7_probe_tmp_root()
        finally:
            os.umask(old_umask)
        assert resolved == str(fresh)
        assert stat.S_IMODE(os.stat(fresh).st_mode) == 0o700

    def test_existing_shared_root_is_validated_but_never_chmod_ed(self, tmp_path, monkeypatch):
        shared = tmp_path / "shared_ipc"
        shared.mkdir()
        if os.name == "posix":
            os.chmod(shared, 0o755)  # explicit shared-root semantics
        mode_before = stat.S_IMODE(os.stat(shared).st_mode)
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(shared))
        resolved = loop._v7_probe_tmp_root()
        assert resolved == str(shared)
        mode_after = stat.S_IMODE(os.stat(shared).st_mode)
        assert mode_after == mode_before
        if os.name == "posix":
            # neither tightened to 0700 nor loosened: shared semantics intact
            assert mode_after == 0o755

    def test_existing_shared_root_survives_a_real_probe_run(self, tmp_path, monkeypatch):
        """Integration: a real probe subprocess runs in a private sandbox
        under the shared root while the root keeps its shared permissions."""
        _reset_probe_cache()
        shared = tmp_path / "shared_ipc"
        shared.mkdir()
        if os.name == "posix":
            os.chmod(shared, 0o755)
        mode_before = stat.S_IMODE(os.stat(shared).st_mode)
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(shared))
        fake = _movescanner_graph_fixture(
            tmp_path, "fake_movescanner_graph", '{"nodes": [{"id": 1}], "edges": []}'
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _v7_module(tmp_path, "demo.mv")
        probe = loop.probe_movescanner_v7_capability(sample)
        assert probe["capable"] is True
        assert probe["status"] == "OK"
        assert probe["sandbox_root"] == str(shared)
        assert stat.S_IMODE(os.stat(shared).st_mode) == mode_before
        if os.name == "posix":
            assert stat.S_IMODE(os.stat(shared).st_mode) == 0o755
        # the private sandbox was cleaned up again under the untouched root
        assert list(shared.iterdir()) == []

    def test_existing_root_not_writable_fails_closed(self, tmp_path, monkeypatch):
        """An existing root that cannot host sandboxes is rejected by
        validation - never by chmod-ing it - and the probe stays uncached
        without executing the binary.  POSIX (non-root) proves it with real
        directory permissions; Windows cannot express directory
        non-writability via the readonly attribute, so the os.access
        permission boundary is simulated there.
        """
        _reset_probe_cache()
        root = tmp_path / "readonly_ipc"
        root.mkdir()
        calls = {"n": 0}

        def refusing_run_safe(cmd, **kw):
            calls["n"] += 1
            raise AssertionError(
                "probe must not execute the binary when the root is unusable"
            )

        monkeypatch.setattr(loop, "run_safe", refusing_run_safe)
        fake = _movescanner_graph_fixture(
            tmp_path, "fake_movescanner_unused", '{"nodes": [], "edges": []}'
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(root))
        sample = _v7_module(tmp_path, "demo.mv")
        real_permissions = os.name == "posix" and os.geteuid() != 0
        if real_permissions:
            os.chmod(root, 0o555)
            try:
                probe = loop.probe_movescanner_v7_capability(sample)
                # validation must not have chmod-ed the unusable root either
                assert stat.S_IMODE(os.stat(root).st_mode) == 0o555
            finally:
                os.chmod(root, 0o755)
        else:
            real_access = os.access

            def denying_access(path, mode):
                if Path(path) == root and (mode & os.W_OK):
                    return False
                return real_access(path, mode)

            monkeypatch.setattr(os, "access", denying_access)
            probe = loop.probe_movescanner_v7_capability(sample)
        assert probe["capable"] is False
        assert probe["probed"] is False
        assert probe["hard"] is False
        assert probe["status"] == "PROBE_TMP_ROOT_UNAVAILABLE"
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        assert calls["n"] == 0

    def test_root_occupied_by_a_file_fails_closed(self, tmp_path, monkeypatch):
        blocker = tmp_path / "blocker"
        blocker.write_text("not a directory", encoding="utf-8")
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(blocker))
        with pytest.raises(RuntimeError):
            loop._v7_probe_tmp_root()


class TestMovescannerProbeSandboxCreationFailure:
    """CodeRabbit finding 2: TemporaryDirectory creation failure inside
    OSError handling -> non-cached fail-closed verdict, no crash, no binary
    execution, honest retry on the next cycle."""

    def test_sandbox_creation_oserror_fails_closed_and_retries(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        root = tmp_path / "ipc_root"
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(root))
        calls = {"n": 0}

        def refusing_run_safe(cmd, **kw):
            calls["n"] += 1
            raise AssertionError(
                "probe must not execute the binary when the sandbox cannot be created"
            )

        real_run_safe = loop.run_safe
        real_tempdir = loop.tempfile.TemporaryDirectory

        def refusing_tempdir(*args, **kwargs):
            # boundary: the OS-level sandbox creation itself fails (EACCES)
            raise OSError(13, "Permission denied", str(root))

        monkeypatch.setattr(loop, "run_safe", refusing_run_safe)
        monkeypatch.setattr(loop.tempfile, "TemporaryDirectory", refusing_tempdir)
        fake = _movescanner_graph_fixture(
            tmp_path, "fake_movescanner_retry", '{"nodes": [], "edges": []}'
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _v7_module(tmp_path, "demo.mv")
        probe = loop.probe_movescanner_v7_capability(sample)
        # the root itself was resolved/created; only the sandbox creation failed
        assert root.is_dir()
        assert probe["capable"] is False
        assert probe["probed"] is False
        assert probe["hard"] is False
        assert probe["status"] == "PROBE_TMP_ROOT_UNAVAILABLE"
        assert "Permission denied" in probe["err_tail"]
        assert probe["sandbox_root"] == str(root)
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        assert calls["n"] == 0
        # uncached verdict: after restoring the boundary, the very next call
        # really retries sandbox creation and runs the binary again
        monkeypatch.setattr(loop.tempfile, "TemporaryDirectory", real_tempdir)
        monkeypatch.setattr(loop, "run_safe", real_run_safe)
        retry = loop.probe_movescanner_v7_capability(sample)
        assert retry["capable"] is True
        assert retry["status"] == "OK"
        assert retry["sandbox_root"] == str(root)


class TestRevelaProbeMixedEnumFailures:
    """CodeRabbit finding 3: the enum-only hard cache requires EXCLUSIVELY
    enum errors; mixed batches stay UNPROVEN and uncached."""

    def test_exclusive_enum_failures_still_hard_prove_the_v7_gate(self, tmp_path, monkeypatch):
        """Positive control: the fix must not over-tighten - candidates that
        ALL fail with the enum limitation still prove the version gate."""
        _reset_probe_cache()
        fake = _revela_dispatch_fixture(
            tmp_path,
            "fake_revela_enum_only",
            {
                "enum_one.mv": (ENUM_ERROR, 101, None),
                "enum_two.mv": (ENUM_ERROR, 101, None),
            },
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        one = _v7_module(tmp_path, "enum_one.mv")
        two = _v7_module(tmp_path, "enum_two.mv")
        probe = loop.probe_revela_v7_capability([one, two])
        assert probe["capable"] is True
        assert probe["hard"] is True
        assert probe["status"] == "OK_V7_ENUM_ONLY_SAMPLES"
        assert ("revela", loop._binary_identity(str(fake))) in loop._V7_PROBE_CACHE

    def test_mixed_enum_and_timeout_is_unproven_and_uncached(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setattr(loop, "REVELA_V7_PROBE_TIMEOUT", 1)
        fake = _revela_dispatch_fixture(
            tmp_path,
            "fake_revela_enum_then_hang",
            {
                "enum_demo.mv": (ENUM_ERROR, 101, None),
                "hang_demo.mv": ("", 0, 3),
            },
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        enum_mv = _v7_module(tmp_path, "enum_demo.mv")
        hang_mv = _v7_module(tmp_path, "hang_demo.mv")
        probe = loop.probe_revela_v7_capability([enum_mv, hang_mv])
        assert probe["capable"] is False
        assert probe["probed"] is True
        assert probe["hard"] is False
        assert probe["status"] == "UNPROVEN"
        assert probe.get("mixed_enum_and_other_failures") is True
        assert probe["rc"] == -1  # the timeout outcome is reported honestly
        assert ("revela", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        # uncached: the next cycle re-probes instead of reusing the verdict
        probe2 = loop.probe_revela_v7_capability([enum_mv, hang_mv])
        assert probe2["status"] == "UNPROVEN"
        assert probe2["hard"] is False
        assert ("revela", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE

    def test_mixed_enum_and_unrelated_panic_is_unproven_and_uncached(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        fake = _revela_dispatch_fixture(
            tmp_path,
            "fake_revela_enum_then_panic",
            {
                "enum_demo.mv": (ENUM_ERROR, 101, None),
                "panic_demo.mv": (UNRELATED_PANIC, 101, None),
            },
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        enum_mv = _v7_module(tmp_path, "enum_demo.mv")
        panic_mv = _v7_module(tmp_path, "panic_demo.mv")
        probe = loop.probe_revela_v7_capability([enum_mv, panic_mv])
        assert probe["capable"] is False
        assert probe["probed"] is True
        assert probe["hard"] is False
        assert probe["status"] == "UNPROVEN"
        assert probe.get("mixed_enum_and_other_failures") is True
        assert ("revela", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE

    def test_mixed_failure_order_does_not_matter(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        fake = _revela_dispatch_fixture(
            tmp_path,
            "fake_revela_panic_then_enum",
            {
                "panic_demo.mv": (UNRELATED_PANIC, 101, None),
                "enum_demo.mv": (ENUM_ERROR, 101, None),
            },
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        panic_mv = _v7_module(tmp_path, "panic_demo.mv")
        enum_mv = _v7_module(tmp_path, "enum_demo.mv")
        probe = loop.probe_revela_v7_capability([panic_mv, enum_mv])
        assert probe["capable"] is False
        assert probe["hard"] is False
        assert probe["status"] == "UNPROVEN"
        assert probe.get("mixed_enum_and_other_failures") is True
        assert ("revela", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE

    def test_enum_then_real_success_still_proves_capability(self, tmp_path, monkeypatch):
        """Positive control: an enum failure on one candidate must not poison
        a decisive success on the next (per-module honesty preserved)."""
        _reset_probe_cache()
        fake = _revela_dispatch_fixture(
            tmp_path,
            "fake_revela_enum_then_ok",
            {"enum_demo.mv": (ENUM_ERROR, 101, None)},
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        enum_mv = _v7_module(tmp_path, "enum_demo.mv")
        ok_mv = _v7_module(tmp_path, "ok_demo.mv")
        probe = loop.probe_revela_v7_capability([enum_mv, ok_mv])
        assert probe["capable"] is True
        assert probe["hard"] is True
        assert probe["status"] == "OK"
        assert probe["proving_module"] == "ok_demo.mv"
        cached = loop._V7_PROBE_CACHE[("revela", loop._binary_identity(str(fake)))]
        assert cached["proving_module"] == "ok_demo.mv"


