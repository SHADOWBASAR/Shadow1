#!/usr/bin/env python3
"""Focused negative tests for the CodeRabbit review rounds of the v7 probe hardening.

Pins the three R2 review findings on scripts/ops/vm2_static_decompile_loop.py:

1. _v7_probe_tmp_root: a NEW probe root is created privately (mode 0700,
   umask-defeated, POSIX enforcement) and an EXISTING provably private
   (owner-only) root keeps hosting sandboxes directly; an EXISTING shared
   root - such as the canonical production IPC directory - is only validated
   (usable directory) and never re-chmod-ed, and never hosts probe sandboxes
   itself: they go into the PRIVATE 0700 probe subroot below it.  A
   non-private or occupied subroot fails closed.
2. probe_movescanner_v7_capability: when the sandbox cannot be created
   (TemporaryDirectory OSError) or PREPARED (chmod/copy2 OSError) inside an
   available root, the probe fails closed with the NON-cached
   PROBE_TMP_ROOT_UNAVAILABLE verdict instead of crashing the static loop;
   the binary is never executed for that attempt and the next cycle retries
   honestly.
3. probe_movescanner_v7_capability / run_movescanner_6ir: module-specific
   failures (rc != 0 without a version-gate signature, rc 0 without any
   output) are never hard-cached as a global NOT_V7_CAPABLE - only a proven
   global version error (UNKNOWN_VERSION / deserialization failure of the
   verified v7 sample) or a proven capability may hard-cache; soft failures
   move on to further v7 candidates and stay uncached for an honest retry.
   The R1 revela classification stays pinned: the OK_V7_ENUM_ONLY_SAMPLES
   hard cache is written only when EVERY probed candidate failed with the
   module-specific enum limitation exclusively; a mixed batch (enum +
   timeout / unrelated panic / other failure) stays UNPROVEN, uncached and
   is re-probed.

Honesty rules (mirroring tests/test_ersin5_v7_verifiers.py): the production
functions run for real; test doubles exist only at true boundaries - real
subprocess fixture binaries for probe classification (their successes are
asserted only as probe/cache mechanics, never as real Revela/MoveScanner
capability claims) - plus boundary monkeypatches (tempfile.TemporaryDirectory,
os.access, os.chmod) only where the OS itself cannot be made to fail
deterministically on both platforms.  No assertion is weakened to make a
test pass.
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


def _failing_movescanner_fixture(tmp_path: Path, name: str, stderr: str, rc: int) -> Path:
    """Real subprocess fixture failing with the given stderr and exit code.

    Exists to exercise probe failure classification only - never to claim a
    real MoveScanner capability verdict.
    """
    if os.name == "nt":
        p = tmp_path / (name + ".cmd")
        lines = ["@echo off"]
        if stderr:
            lines.append("echo " + stderr + " 1>&2")
        lines.append("exit /b " + str(rc))
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    p = tmp_path / name
    lines = ["#!/bin/sh"]
    if stderr:
        lines.append('echo "' + stderr + '" >&2')
    lines.append("exit " + str(rc))
    p.write_text("\n".join(lines) + "\n", encoding="ascii")
    p.chmod(0o755)
    return p


class TestProbeTmpRootPrivacy:
    """CodeRabbit finding 1 (R2): private 0700 for NEW roots; existing
    provably private roots host sandboxes directly, existing shared roots are
    validated only (never re-chmod-ed) and host sandboxes in the PRIVATE
    probe subroot below them."""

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

    def test_existing_shared_root_uses_private_probe_subroot(self, tmp_path, monkeypatch):
        shared = tmp_path / "shared_ipc"
        shared.mkdir()
        if os.name == "posix":
            os.chmod(shared, 0o755)  # explicit shared-root semantics
        mode_before = stat.S_IMODE(os.stat(shared).st_mode)
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(shared))
        resolved = loop._v7_probe_tmp_root()
        subroot = shared / loop.PROBE_SUBROOT_NAME
        # a shared existing root never hosts probe sandboxes directly: the
        # sandbox parent is the PRIVATE subroot below it
        assert resolved == str(subroot)
        assert subroot.is_dir()
        mode_after = stat.S_IMODE(os.stat(shared).st_mode)
        assert mode_after == mode_before
        if os.name == "posix":
            # neither tightened to 0700 nor loosened: shared semantics intact
            assert mode_after == 0o755
            assert stat.S_IMODE(os.stat(subroot).st_mode) == 0o700

    def test_existing_shared_root_survives_a_real_probe_run(self, tmp_path, monkeypatch):
        """Integration: a real probe subprocess runs in a private sandbox
        under the PRIVATE subroot of a shared root while the shared root
        keeps its shared permissions untouched."""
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
        subroot = shared / loop.PROBE_SUBROOT_NAME
        assert probe["capable"] is True
        assert probe["status"] == "OK"
        assert probe["sandbox_root"] == str(subroot)
        assert stat.S_IMODE(os.stat(shared).st_mode) == mode_before
        if os.name == "posix":
            assert stat.S_IMODE(os.stat(shared).st_mode) == 0o755
            assert stat.S_IMODE(os.stat(subroot).st_mode) == 0o700
        # the private sandbox was cleaned up again; only the empty private
        # subroot remains under the untouched shared root
        assert [p.name for p in shared.iterdir()] == [loop.PROBE_SUBROOT_NAME]
        assert list(subroot.iterdir()) == []

    def test_existing_private_root_hosts_sandboxes_directly(self, tmp_path, monkeypatch):
        """Positive control (POSIX): an existing root that is PROVABLY private
        (owner-only 0700) satisfies the private-root requirement itself and
        keeps hosting sandboxes directly - no subroot is needed."""
        if os.name != "posix":
            pytest.skip("directory privacy is only provable via POSIX mode bits")
        private = tmp_path / "private_ipc"
        private.mkdir()
        os.chmod(private, 0o700)
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(private))
        resolved = loop._v7_probe_tmp_root()
        assert resolved == str(private)
        assert not (private / loop.PROBE_SUBROOT_NAME).exists()
        assert stat.S_IMODE(os.stat(private).st_mode) == 0o700

    def test_existing_non_private_probe_subroot_fails_closed(self, tmp_path, monkeypatch):
        """Negative (POSIX): an existing probe subroot that is NOT owner-only
        fails closed, uncached and without executing the binary - it is never
        chmod-ed back into privacy and neither is the shared root above it."""
        if os.name != "posix":
            pytest.skip("directory privacy is only provable via POSIX mode bits")
        _reset_probe_cache()
        shared = tmp_path / "shared_ipc"
        shared.mkdir()
        os.chmod(shared, 0o755)
        subroot = shared / loop.PROBE_SUBROOT_NAME
        subroot.mkdir()
        os.chmod(subroot, 0o755)  # e.g. an operator loosened it
        calls = {"n": 0}

        def refusing_run_safe(cmd, **kw):
            calls["n"] += 1
            raise AssertionError(
                "probe must not execute the binary when the subroot is not private"
            )

        monkeypatch.setattr(loop, "run_safe", refusing_run_safe)
        fake = _movescanner_graph_fixture(
            tmp_path, "fake_movescanner_unused_sub", '{"nodes": [], "edges": []}'
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(shared))
        sample = _v7_module(tmp_path, "demo.mv")
        probe = loop.probe_movescanner_v7_capability(sample)
        assert probe["capable"] is False
        assert probe["probed"] is False
        assert probe["hard"] is False
        assert probe["status"] == "PROBE_TMP_ROOT_UNAVAILABLE"
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        assert calls["n"] == 0
        # nothing was chmod-ed: the shared root AND the subroot keep their modes
        assert stat.S_IMODE(os.stat(shared).st_mode) == 0o755
        assert stat.S_IMODE(os.stat(subroot).st_mode) == 0o755

    def test_probe_subroot_occupied_by_a_file_fails_closed(self, tmp_path, monkeypatch):
        shared = tmp_path / "shared_ipc"
        shared.mkdir()
        if os.name == "posix":
            os.chmod(shared, 0o755)  # deterministic shared semantics
        blocker = shared / loop.PROBE_SUBROOT_NAME
        blocker.write_text("not a directory", encoding="utf-8")
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(shared))
        with pytest.raises(RuntimeError):
            loop._v7_probe_tmp_root()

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
    """CodeRabbit finding 2 (R2): TemporaryDirectory creation AND sandbox
    preparation (chmod/copy2) OSErrors -> non-cached fail-closed verdict, no
    crash, no binary execution, honest retry on the next cycle."""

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
        # the root was created fresh and private: POSIX keeps hosting the
        # sandboxes directly; Windows cannot prove directory privacy, so the
        # honest retry sandboxes under the private subroot below it
        assert retry["sandbox_root"] in (str(root), str(root / loop.PROBE_SUBROOT_NAME))
        if os.name == "posix":
            assert retry["sandbox_root"] == str(root)


class TestMovescannerSandboxPreparationFailure:
    """CodeRabbit finding 2 (R2), continued: OSError from the chmod/copy2
    sandbox preparation AFTER TemporaryDirectory also fails closed uncached
    (PROBE_TMP_ROOT_UNAVAILABLE), never executes the binary, cleans the
    sandbox up and retries honestly on the next cycle."""

    def test_sandbox_chmod_oserror_fails_closed_and_retries(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        root = tmp_path / "ipc_root"
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(root))
        calls = {"n": 0}

        def refusing_run_safe(cmd, **kw):
            calls["n"] += 1
            raise AssertionError(
                "probe must not execute the binary when sandbox preparation fails"
            )

        fake = _movescanner_graph_fixture(
            tmp_path, "fake_movescanner_chmod_retry", '{"nodes": [], "edges": []}'
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        real_run_safe = loop.run_safe
        monkeypatch.setattr(loop, "run_safe", refusing_run_safe)
        real_chmod = os.chmod

        def refusing_chmod(path, mode):
            # boundary: the OS-level chmod itself fails (EACCES); root
            # resolution keeps its best-effort suppress() semantics
            raise OSError(13, "Permission denied", str(path))

        monkeypatch.setattr(os, "chmod", refusing_chmod)
        sample = _v7_module(tmp_path, "demo.mv")
        probe = loop.probe_movescanner_v7_capability(sample)
        assert probe["capable"] is False
        assert probe["probed"] is False
        assert probe["hard"] is False
        assert probe["status"] == "PROBE_TMP_ROOT_UNAVAILABLE"
        assert "Permission denied" in probe["err_tail"]
        assert probe["sandbox_root"] == str(root)
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        assert calls["n"] == 0
        # the failed sandbox attempt was cleaned up again
        assert list(Path(root).iterdir()) == []
        monkeypatch.setattr(os, "chmod", real_chmod)
        monkeypatch.setattr(loop, "run_safe", real_run_safe)
        retry = loop.probe_movescanner_v7_capability(sample)
        assert retry["capable"] is True
        assert retry["status"] == "OK"

    def test_vanished_sample_copy2_failure_fails_closed(self, tmp_path, monkeypatch):
        """Real OS boundary (no monkeypatch): the selected sample vanishing
        before staging makes copy2 raise a real OSError; the probe fails
        closed uncached instead of crashing the loop and never runs the
        binary; the next cycle retries honestly."""
        _reset_probe_cache()
        root = tmp_path / "ipc_root"
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(root))
        calls = {"n": 0}

        def refusing_run_safe(cmd, **kw):
            calls["n"] += 1
            raise AssertionError(
                "probe must not execute the binary when the sample cannot be staged"
            )

        real_run_safe = loop.run_safe
        fake = _movescanner_graph_fixture(
            tmp_path, "fake_movescanner_vanished", '{"nodes": [], "edges": []}'
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        monkeypatch.setattr(loop, "run_safe", refusing_run_safe)
        sample = _v7_module(tmp_path, "demo.mv")
        sample.unlink()  # vanished between candidate selection and staging
        probe = loop.probe_movescanner_v7_capability(sample)
        assert probe["capable"] is False
        assert probe["probed"] is False
        assert probe["hard"] is False
        assert probe["status"] == "PROBE_TMP_ROOT_UNAVAILABLE"
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        assert calls["n"] == 0
        # the failed sandbox attempt was cleaned up again under its parent
        sandbox_parent = Path(probe["sandbox_root"])
        assert sandbox_parent.is_dir()
        assert list(sandbox_parent.iterdir()) == []
        # honest retry: a re-selected sample really probes again
        monkeypatch.setattr(loop, "run_safe", real_run_safe)
        fresh = _v7_module(tmp_path, "demo.mv")
        retry = loop.probe_movescanner_v7_capability(fresh)
        assert retry["capable"] is True
        assert retry["status"] == "OK"


class TestMovescannerModuleSpecificFailures:
    """CodeRabbit finding 3 (R2): module-specific movescanner failures are
    never hard-cached as a global NOT_V7_CAPABLE; only proven global version
    errors may hard-cache, everything else allows candidates and retry."""

    def test_module_specific_panic_is_uncached_and_retried(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _failing_movescanner_fixture(
            tmp_path,
            "fake_movescanner_module_panic",
            "thread 'main' panicked at src/detector.rs:9:2: module-specific bug",
            101,
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _v7_module(tmp_path, "demo.mv")
        p1 = loop.probe_movescanner_v7_capability(sample)
        assert p1["capable"] is False
        assert p1["probed"] is True
        assert p1["hard"] is False  # module-specific: never a global hard cache
        assert p1["version_gate_error"] is False
        assert p1["status"] == "NOT_V7_CAPABLE"  # honest fail-closed attempt
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        p2 = loop.probe_movescanner_v7_capability(sample)
        assert calls["n"] == 2  # uncached: the retry really re-probes
        assert p2["hard"] is False

    def test_rc0_without_output_is_uncached_and_retried(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _movescanner_graph_fixture(tmp_path, "fake_movescanner_silent", None)
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _v7_module(tmp_path, "demo.mv")
        p1 = loop.probe_movescanner_v7_capability(sample)
        assert p1["capable"] is False
        assert p1["rc"] == 0
        assert p1["hard"] is False  # rc 0 without output is not a version error
        assert p1["version_gate_error"] is False
        assert p1["status"] == "NOT_V7_CAPABLE"
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        p2 = loop.probe_movescanner_v7_capability(sample)
        assert calls["n"] == 2
        assert p2["hard"] is False

    def test_proven_global_version_error_hard_caches(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _failing_movescanner_fixture(
            tmp_path,
            "fake_movescanner_v6only",
            "Error: failed to deserialize module blob: PartialVMError with status UNKNOWN_VERSION",
            101,
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _v7_module(tmp_path, "demo.mv")
        p1 = loop.probe_movescanner_v7_capability(sample)
        assert p1["capable"] is False
        assert p1["probed"] is True
        assert p1["hard"] is True  # the proven global version error hard-caches
        assert p1["version_gate_error"] is True
        assert p1["status"] == "NOT_V7_CAPABLE"
        p2 = loop.probe_movescanner_v7_capability(sample)
        assert calls["n"] == 1  # hard-cached: no re-run
        assert p2 == p1

    def test_deserialization_failure_of_verified_v7_hard_caches(self, tmp_path, monkeypatch):
        """Pins the established detector contract: a deserialization failure
        on a header-verified v7 sample is the version gate itself."""
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        fake = _failing_movescanner_fixture(
            tmp_path, "fake_movescanner_deser", "deserialization error", 2
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _v7_module(tmp_path, "demo.mv")
        probe = loop.probe_movescanner_v7_capability(sample)
        assert probe["capable"] is False
        assert probe["hard"] is True
        assert probe["version_gate_error"] is True
        assert probe["status"] == "NOT_V7_CAPABLE"
        assert ("movescanner", loop._binary_identity(str(fake))) in loop._V7_PROBE_CACHE

    def test_soft_failure_moves_on_to_the_next_v7_candidate(self, tmp_path, monkeypatch):
        """Routing: a module-specific failure on the first v7 sample lets the
        loop probe the NEXT candidate; a decisive success there promotes v7."""
        _reset_probe_cache()
        target = tmp_path / "demo"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        (bc / "bad.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
        (bc / "good.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        probed = []

        def fake_probe(mv):
            probed.append(Path(mv).name)
            if Path(mv).name == "bad.mv":
                return {
                    "tool": "movescanner",
                    "capable": False,
                    "probed": True,
                    "hard": False,
                    "rc": 101,
                    "detector_output": False,
                    "status": "NOT_V7_CAPABLE",
                    "err_tail": "module-specific panic",
                }
            return {
                "tool": "movescanner",
                "capable": True,
                "probed": True,
                "hard": True,
                "rc": 0,
                "detector_output": True,
                "status": "OK",
                "err_tail": "",
            }

        monkeypatch.setattr(loop, "probe_movescanner_v7_capability", fake_probe)
        monkeypatch.setattr(
            loop,
            "_run_movescanner_native",
            lambda tdir, bc_dir, out_dir: {
                "detector_rc": 0,
                "detector_attempted": True,
                "detector_status": "OK",
                "detector_output_mode": "findings_json",
                "graph_valid": False,
                "detector_command": ["fake"],
                "findings": [],
                "findings_count": 0,
                "irs": {},
                "graph_nodes": 1,
                "graph_edges": 0,
                "errors": [],
            },
        )
        res = loop.run_movescanner_6ir(target)
        assert probed == ["bad.mv", "good.mv"]  # candidates allowed after a soft failure
        assert res["v7_capability"]["capable"] is True
        assert res["bytecode"]["native_v7"] == 2
        assert res["mode"] == "movescanner_native_v7"
        assert res["status"] == "OK"

    def test_hard_version_error_stops_the_candidate_loop(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = tmp_path / "demo"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        (bc / "bad.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
        (bc / "good.mv").write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + b"\x00" * 24)
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        probed = []

        def fake_probe(mv):
            probed.append(Path(mv).name)
            return {
                "tool": "movescanner",
                "capable": False,
                "probed": True,
                "hard": True,
                "rc": 101,
                "detector_output": False,
                "status": "NOT_V7_CAPABLE",
                "err_tail": "UNKNOWN_VERSION",
            }

        monkeypatch.setattr(loop, "probe_movescanner_v7_capability", fake_probe)
        res = loop.run_movescanner_6ir(target)
        assert probed == ["bad.mv"]  # decisive: no further candidates probed
        assert res["v7_capability"]["status"] == "NOT_V7_CAPABLE"
        assert res["mode"] == "sui_disassemble_v7_fallback"
        assert res["bytecode"]["native_v7"] == 0


class TestRevelaProbeMixedEnumFailures:
    """Kept R1 finding 3 (revela): the enum-only hard cache requires
    EXCLUSIVELY enum errors; mixed batches stay UNPROVEN and uncached."""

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

