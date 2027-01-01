#!/usr/bin/env python3
"""Focused R3 tests for the v7 static probe cache poisoning finding.

CR-STATIC-PROBE-R3 pins the classification distinction in
scripts/ops/vm2_static_decompile_loop.py that CodeRabbit reported: a DAMAGED
(e.g. truncated) v7 module whose deserialization fails must never write the
global negative per-binary-identity version cache (_V7_PROBE_CACHE,
hard=True) and must never stop the candidate loop - only a PROVEN GLOBAL
version error may hard-cache and abort.

The distinction is derived from the probed binary's own error behavior:

* the binary's version gate rejects the version itself BEFORE any module
  body is parsed and reports the PartialVMError status UNKNOWN_VERSION
  ("Error: failed to deserialize module blob: PartialVMError with status
  UNKNOWN_VERSION") for EVERY v7 module, intact or damaged - that signature
  is the proven global version error: it hard-caches NOT_V7_CAPABLE per
  binary identity and stops the candidate loop;
* a deserialization failure WITHOUT that status ("unexpected EOF" and
  similar module-body parse errors) is module-specific damage of a
  header-verified v7 sample: it stays uncached (hard=False) and the next
  candidate - e.g. an intact v7 module behind the damaged one - is probed
  and can still prove capability and promote the whole v7 batch into the
  native MoveScanner run.

Honesty rules mirror tests/test_ersin5_static_probe_review.py: the
production functions run for real; test doubles exist only at true
boundaries - real subprocess fixture binaries whose successes are asserted
only as probe/cache mechanics, never as real MoveScanner or Revela
capability claims - plus boundary monkeypatches (SUI_BIN,
_run_movescanner_native) only where the real production binaries do not
exist on this host.  No assertion is weakened to make a test pass.
"""
from __future__ import annotations

import os
from pathlib import Path

from scripts.ops import vm2_static_decompile_loop as loop

DESER_EOF_ERROR = (
    "Error: failed to deserialize module blob: deserialization error: "
    "unexpected EOF while parsing module body"
)
GLOBAL_VERSION_GATE_ERROR = (
    "Error: failed to deserialize module blob: PartialVMError with status UNKNOWN_VERSION"
)
REVELA_GLOBAL_VERSION_ERROR = (
    "Error: UNKNOWN_VERSION: this Revela build does not know bytecode version 7"
)
OK_DECOMPILE_STDOUT = "module 0x2::demo { public fun ok(): u64 { 1 } }"


def _reset_probe_cache() -> None:
    loop._V7_PROBE_CACHE.clear()


def _v7_sample(parent: Path, name: str, body: bytes) -> Path:
    """A real on-disk v7 bytecode sample with a valid magic/version header."""
    p = parent / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(loop.MOVE_MAGIC_BYTES + bytes([7, 0, 0, 0]) + body)
    return p


def _truncated_v7_module(parent: Path, name: str = "a_truncated.mv") -> Path:
    """A v7 module whose magic/version header is valid but whose body is cut
    short mid-table: the header check passes, deserialization cannot."""
    return _v7_sample(parent, name, b"\x00\x01\x02")


def _intact_v7_module(parent: Path, name: str = "b_intact.mv") -> Path:
    """A plausibly sized v7 sample the fixture binaries 'read' without error."""
    return _v7_sample(parent, name, bytes(range(96)))


def _movescanner_dispatch_fixture(
    tmp_path: Path,
    name: str,
    rules: dict[str, tuple[str, int]],
) -> Path:
    """Real subprocess fixture dispatching on the staged sample module stem.

    The MoveScanner probe stages exactly one .mv sample into its private
    sandbox and calls the detector command '<bin> -p <sandbox> -o <det_out>
    --skip-build -n detector' with the sandbox as cwd, so the fixture
    derives the module stem from the sandbox's single .mv file.  rules maps
    module stem -> (stderr_text, exit_code); every other module gets a real
    detector JSON answer (rc 0).  Exists to exercise probe classification
    only - never to claim a real MoveScanner capability verdict.
    """
    if os.name == "nt":
        lines = [
            "@echo off",
            "set MOD=",
            'for %%f in ("%~2\\*.mv") do set MOD=%%~nf',
        ]
        for needle, (err_text, rc) in rules.items():
            lines.append('if "%MOD%"=="' + needle + '" (')
            if err_text:
                lines.append("  echo " + err_text + " 1>&2")
            lines.append("  exit /b " + str(rc) + ")")
        lines.append('echo {"findings": []}> probe_detector.json')
        lines.append("exit /b 0")
        p = tmp_path / (name + ".cmd")
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    lines = [
        "#!/bin/sh",
        'mod="$(basename "$(ls "$2"/*.mv 2>/dev/null | head -n 1)" .mv)"',
        'case "$mod" in',
    ]
    for needle, (err_text, rc) in rules.items():
        lines.append("  " + needle + ")")
        if err_text:
            lines.append('    echo "' + err_text + '" >&2')
        lines.append("    exit " + str(rc) + ";;")
    lines.append("  *)")
    lines.append("    echo '{\"findings\": []}' > probe_detector.json")
    lines.append("    exit 0;;")
    lines.append("esac")
    p = tmp_path / name
    p.write_text("\n".join(lines) + "\n", encoding="ascii")
    p.chmod(0o755)
    return p


def _revela_dispatch_fixture(
    tmp_path: Path,
    name: str,
    rules: dict[str, tuple[str, int]],
) -> Path:
    """Real subprocess fixture dispatching on the probed module filename.

    The Revela probe calls '<bin> --bytecode <module>', so the fixture
    dispatches on the module filename.  rules maps module filename ->
    (stderr_text, exit_code); every other module gets a successful
    decompile answer.  Exists to exercise probe classification only -
    never to claim a real Revela capability verdict.
    """
    if os.name == "nt":
        lines = ["@echo off", "set ARG=%~nx2"]
        for needle, (err_text, rc) in rules.items():
            lines.append('if "%ARG%"=="' + needle + '" (')
            if err_text:
                lines.append("  echo " + err_text + " 1>&2")
            lines.append("  exit /b " + str(rc) + ")")
        lines.append("echo " + OK_DECOMPILE_STDOUT)
        lines.append("exit /b 0")
        p = tmp_path / (name + ".cmd")
        p.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
        return p
    lines = ["#!/bin/sh", 'arg="$(basename "$2")"', 'case "$arg" in']
    for needle, (err_text, rc) in rules.items():
        lines.append("  " + needle + ")")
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


def _native_stub(tdir: Path, bc_dir: Path, out_dir: Path) -> dict:
    return {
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
    }


class TestMovescannerDeserializeClassification:
    """Probe level: the global-vs-module-specific distinction itself."""

    def test_module_specific_deserialize_failure_is_soft_and_uncached(
        self, tmp_path, monkeypatch
    ):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _movescanner_dispatch_fixture(
            tmp_path, "fake_movescanner_r3_eof", {"demo": (DESER_EOF_ERROR, 2)}
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _truncated_v7_module(tmp_path, "demo.mv")
        p1 = loop.probe_movescanner_v7_capability(sample)
        assert p1["capable"] is False
        assert p1["probed"] is True
        assert p1["hard"] is False  # module-specific damage: never hard-cached
        assert p1["version_gate_error"] is False  # no version-gate signature
        assert p1["deserialization_failure"] is True
        assert p1["module_specific_deserialization"] is True
        assert p1["status"] == "NOT_V7_CAPABLE"  # honest fail-closed attempt
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        p2 = loop.probe_movescanner_v7_capability(sample)
        assert calls["n"] == 2  # uncached: the retry really re-probes
        assert p2["hard"] is False

    def test_global_version_gate_signature_hard_caches(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _movescanner_dispatch_fixture(
            tmp_path, "fake_movescanner_r3_v6only", {"demo": (GLOBAL_VERSION_GATE_ERROR, 101)}
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        # Even a TRUNCATED sample proves the global gate when the binary
        # itself names the version status: the gate fires before the body.
        sample = _truncated_v7_module(tmp_path, "demo.mv")
        p1 = loop.probe_movescanner_v7_capability(sample)
        assert p1["capable"] is False
        assert p1["probed"] is True
        assert p1["hard"] is True  # the binary's version-gate status is global
        assert p1["version_gate_error"] is True
        assert p1["deserialization_failure"] is True  # stderr still says deserialize
        assert p1["module_specific_deserialization"] is False
        assert p1["status"] == "NOT_V7_CAPABLE"
        p2 = loop.probe_movescanner_v7_capability(sample)
        assert calls["n"] == 1  # hard-cached: no re-run
        assert p2 == p1

    def test_damaged_then_intact_probe_sequence_proves_capability(self, tmp_path, monkeypatch):
        """The CodeRabbit scenario at probe level: a damaged v7 module first
        must not poison the per-binary-identity cache; the intact v7 module
        behind it still proves capability."""
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        fake = _movescanner_dispatch_fixture(
            tmp_path, "fake_movescanner_r3_dispatch", {"a_truncated": (DESER_EOF_ERROR, 2)}
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        damaged = _truncated_v7_module(tmp_path)
        intact = _intact_v7_module(tmp_path)
        p1 = loop.probe_movescanner_v7_capability(damaged)
        assert p1["capable"] is False
        assert p1["hard"] is False
        assert p1["module_specific_deserialization"] is True
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE
        p2 = loop.probe_movescanner_v7_capability(intact)
        assert p2["capable"] is True
        assert p2["hard"] is True
        assert p2["version_gate_error"] is False
        assert p2["status"] == "OK"
        ident = ("movescanner", loop._binary_identity(str(fake)))
        assert ident in loop._V7_PROBE_CACHE
        assert loop._V7_PROBE_CACHE[ident]["capable"] is True  # no negative poison

    def test_intact_candidate_capability_is_hard_cached(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        calls = {"n": 0}
        real_run_safe = loop.run_safe

        def counting_run_safe(cmd, **kw):
            calls["n"] += 1
            return real_run_safe(cmd, **kw)

        monkeypatch.setattr(loop, "run_safe", counting_run_safe)
        fake = _movescanner_dispatch_fixture(tmp_path, "fake_movescanner_r3_ok", {})
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        sample = _intact_v7_module(tmp_path, "demo.mv")
        p1 = loop.probe_movescanner_v7_capability(sample)
        assert p1["capable"] is True
        assert p1["probed"] is True
        assert p1["hard"] is True  # a proven capability hard-caches
        assert p1["version_gate_error"] is False
        assert p1["deserialization_failure"] is False
        assert p1["module_specific_deserialization"] is False
        assert p1["status"] == "OK"
        p2 = loop.probe_movescanner_v7_capability(sample)
        assert calls["n"] == 1  # hard-cached: no re-run
        assert p2 == p1


class TestTruncatedV7BeforeIntactV7Routing:
    """Routing level (run_movescanner_6ir with the REAL probe): the damaged
    first candidate must not stop the loop; only a proven global version
    error may."""

    def _prepare_target(self, tmp_path: Path) -> Path:
        target = tmp_path / "demo"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        # sorted() probing order: a_truncated.mv FIRST, b_intact.mv second.
        _truncated_v7_module(bc)
        _intact_v7_module(bc)
        return target

    def _track_candidates(self, monkeypatch) -> list[str]:
        probed: list[str] = []
        real_probe = loop.probe_movescanner_v7_capability

        def tracking_probe(mv):
            probed.append(Path(mv).name)
            return real_probe(mv)

        monkeypatch.setattr(loop, "probe_movescanner_v7_capability", tracking_probe)
        return probed

    def test_truncated_before_intact_promotes_native_v7(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = self._prepare_target(tmp_path)
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        fake = _movescanner_dispatch_fixture(
            tmp_path, "fake_movescanner_r3_route", {"a_truncated": (DESER_EOF_ERROR, 2)}
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probed = self._track_candidates(monkeypatch)
        monkeypatch.setattr(loop, "_run_movescanner_native", _native_stub)
        res = loop.run_movescanner_6ir(target)
        # The damaged first candidate was probed and did NOT stop the loop;
        # the intact second candidate proved capability for the whole batch.
        assert probed == ["a_truncated.mv", "b_intact.mv"]
        assert res["v7_capability"]["capable"] is True
        assert res["v7_capability"]["hard"] is True
        assert res["v7_capability"]["status"] == "OK"
        assert res["bytecode"]["native_v7"] == 2
        assert res["bytecode"]["native_v6"] == 0
        assert res["bytecode"]["unsupported"] == []
        assert res["mode"] == "movescanner_native_v7"
        assert res["status"] == "OK"
        assert res["technical_error"] is False
        ident = ("movescanner", loop._binary_identity(str(fake)))
        assert ident in loop._V7_PROBE_CACHE
        # No negative poison: the only cached verdict is the proven capability.
        assert loop._V7_PROBE_CACHE[ident]["capable"] is True

    def test_all_module_specific_deserialize_failures_stay_soft(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = tmp_path / "demo"
        bc = target / "bytecode_modules"
        bc.mkdir(parents=True)
        _truncated_v7_module(bc, "a_truncated.mv")
        _truncated_v7_module(bc, "b_truncated.mv")
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        fake = _movescanner_dispatch_fixture(
            tmp_path,
            "fake_movescanner_r3_all_eof",
            {"a_truncated": (DESER_EOF_ERROR, 2), "b_truncated": (DESER_EOF_ERROR, 2)},
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probed = self._track_candidates(monkeypatch)
        res = loop.run_movescanner_6ir(target)
        # Every candidate is probed; none of the module-specific failures
        # writes a global negative cache entry.
        assert probed == ["a_truncated.mv", "b_truncated.mv"]
        assert res["v7_capability"]["capable"] is False
        assert res["v7_capability"]["probed"] is True
        assert res["v7_capability"]["hard"] is False
        assert res["v7_capability"]["version_gate_error"] is False
        assert res["v7_capability"]["module_specific_deserialization"] is True
        assert res["v7_capability"]["status"] == "NOT_V7_CAPABLE"
        assert res["bytecode"]["native_v7"] == 0
        assert res["mode"] == "sui_disassemble_v7_fallback"
        assert res["status"] == "UNSUPPORTED_BYTECODE_V7"
        assert res["technical_error"] is True
        # Honest per-module fallback evidence (sui unavailable here: ERROR,
        # never a fabricated zero-finding native scan).
        assert res["fallback"]["status"] == "ERROR"
        assert [item["status"] for item in res["fallback"]["results"]] == ["ERROR", "ERROR"]
        assert ("movescanner", loop._binary_identity(str(fake))) not in loop._V7_PROBE_CACHE

    def test_global_version_error_stops_candidates_after_first(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        target = self._prepare_target(tmp_path)
        monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc_root"))
        monkeypatch.setattr(loop, "IR_WORK_DIR", tmp_path / "irs")
        monkeypatch.setattr(loop, "SUI_BIN", str(tmp_path / "missing-sui"))
        fake = _movescanner_dispatch_fixture(
            tmp_path,
            "fake_movescanner_r3_gate",
            {
                "a_truncated": (GLOBAL_VERSION_GATE_ERROR, 101),
                "b_intact": (GLOBAL_VERSION_GATE_ERROR, 101),
            },
        )
        monkeypatch.setattr(loop, "MOVESCANNER_BIN", str(fake))
        probed = self._track_candidates(monkeypatch)
        res = loop.run_movescanner_6ir(target)
        # The proven global version error is decisive: no further candidate.
        assert probed == ["a_truncated.mv"]
        assert res["v7_capability"]["capable"] is False
        assert res["v7_capability"]["hard"] is True
        assert res["v7_capability"]["version_gate_error"] is True
        assert res["v7_capability"]["module_specific_deserialization"] is False
        assert res["bytecode"]["native_v7"] == 0
        assert res["mode"] == "sui_disassemble_v7_fallback"
        assert res["status"] == "UNSUPPORTED_BYTECODE_V7"
        ident = ("movescanner", loop._binary_identity(str(fake)))
        assert ident in loop._V7_PROBE_CACHE
        assert loop._V7_PROBE_CACHE[ident]["capable"] is False


class TestRevelaDamagedCandidateDoesNotPoison:
    """The same damaged-first/intact-second scenario for the Revela probe:
    its classification is already derived from binary error behavior alone
    (UNKNOWN_VERSION = global; everything else module-specific and
    uncached), so a damaged candidate can never hard-cache a negative
    verdict there either."""

    def test_truncated_then_intact_revela_candidates_prove_capability(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        fake = _revela_dispatch_fixture(
            tmp_path, "fake_revela_r3_dispatch", {"a_truncated.mv": (DESER_EOF_ERROR, 2)}
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        damaged = _truncated_v7_module(tmp_path)
        intact = _intact_v7_module(tmp_path)
        result = loop.probe_revela_v7_capability([damaged, intact])
        assert result["capable"] is True
        assert result["probed"] is True
        assert result["hard"] is True
        assert result["proving_module"] == "b_intact.mv"
        assert result["status"] == "OK"
        ident = ("revela", loop._binary_identity(str(fake)))
        assert ident in loop._V7_PROBE_CACHE
        assert loop._V7_PROBE_CACHE[ident]["capable"] is True

    def test_revela_global_version_error_hard_caches_negative(self, tmp_path, monkeypatch):
        _reset_probe_cache()
        fake = _revela_dispatch_fixture(
            tmp_path, "fake_revela_r3_v6only", {"demo.mv": (REVELA_GLOBAL_VERSION_ERROR, 101)}
        )
        monkeypatch.setattr(loop, "REVELA_BIN", str(fake))
        sample = _intact_v7_module(tmp_path, "demo.mv")
        result = loop.probe_revela_v7_capability([sample])
        assert result["capable"] is False
        assert result["probed"] is True
        assert result["hard"] is True
        assert result["status"] == "NOT_V7_CAPABLE"
        ident = ("revela", loop._binary_identity(str(fake)))
        assert ident in loop._V7_PROBE_CACHE
        assert loop._V7_PROBE_CACHE[ident]["capable"] is False
