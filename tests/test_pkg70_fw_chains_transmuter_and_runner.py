"""Regression tests for PKG-70 framework chains: 32B u256 Z3SeedFeedbackTransmuter,
RealFrameworkRunner Azure/env binary discovery + SKRY_NO_LLM=1 probe, and audit solver resolution."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from sui_audit_workflow.real_framework_runner import RealFrameworkRunner


def _load_script_module(rel_path: str, name: str):
    mod_path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_z3_seed_feedback_transmuter_emits_32byte_u256_bcs_for_bv256_models() -> None:
    racer = _load_script_module("scripts/real_dual_solver_smt_racer.py", "real_dual_solver_smt_racer_pkg70")
    transmuter = racer.Z3SeedFeedbackTransmuter(checkpoint=341905794)
    val_2_192 = 1 << 192
    with tempfile.TemporaryDirectory() as tmp:
        ipc_dir = Path(tmp) / "shm_ipc"
        res = transmuter.transmute_sat_model_to_movy_seeds(
            {"n": f"#x{val_2_192:064x}"},
            "cetus_clmm",
            ipc_dir,
        )
        payload = json.loads(Path(res["json_path"]).read_text(encoding="utf-8"))
        by_strat = {row["strategy"]: row for row in payload["variants"]}
        assert set(by_strat.keys()) == {"Exact", "Plus1", "Minus1", "BitFlip", "Dust"}

        # Full 256-bit preservation (no clamping loss above 2^128)
        assert int(by_strat["Exact"]["u256_value"]) == val_2_192
        assert int(by_strat["Plus1"]["u256_value"]) == val_2_192 + 1
        assert int(by_strat["Minus1"]["u256_value"]) == val_2_192 - 1
        assert int(by_strat["BitFlip"]["u256_value"]) == (val_2_192 ^ (1 << 255))
        assert int(by_strat["Dust"]["u256_value"]) == 1

        # Exact 32-byte little-endian Move BCS encoding for u256
        exact_hex = by_strat["Exact"]["u256_bcs_hex"]
        assert by_strat["Exact"]["u256_bcs_len"] == 32
        assert exact_hex.startswith("0x") and len(exact_hex) == 66
        assert int.from_bytes(bytes.fromhex(exact_hex[2:]), "little") == val_2_192


def test_real_framework_runner_honors_env_overrides_and_sets_skry_no_llm() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fake_skry = Path(tmp) / "skry"
        fake_boogie = Path(tmp) / "boogie"
        fake_skry.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_boogie.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")

        runner = RealFrameworkRunner()
        with mock.patch.dict(
            os.environ,
            {
                "SHADOW_SKRY_BIN": str(fake_skry),
                "BOOGIE_EXE": str(fake_boogie),
                "SKRY_LLM_MODE": "manual",
            },
            clear=False,
        ):
            inv = runner.inspect_all_frameworks()
            assert inv["skry"]["binary_path"] == str(fake_skry)
            assert inv["boogie"]["binary_path"] == str(fake_boogie)

            seen_env: dict[str, str] = {}

            def _fake_subproc(cmd, **kwargs):
                if str(fake_skry) in cmd[0]:
                    seen_env.update(kwargs.get("env") or {})
                    assert kwargs.get("stdin") is not None
                res = mock.MagicMock()
                res.returncode = 0
                res.stdout = "ok"
                res.stderr = ""
                return res

            with mock.patch("sui_audit_workflow.real_framework_runner.subprocess.run", side_effect=_fake_subproc):
                health = runner.check_native_cli_health(timeout_sec=1.0)
                assert health["skry"]["status"] == "Available"
                assert seen_env.get("SKRY_NO_LLM") == "1"
                assert "SKRY_LLM_MODE" not in seen_env


def test_orchestrator_audit_solver_resolves_env_binary_overrides() -> None:
    orch = _load_script_module("scripts/movy_dual_solver_sync_orchestrator.py", "movy_orch_pkg70")
    with tempfile.TemporaryDirectory() as tmp:
        fake_z3 = Path(tmp) / "z3_custom"
        fake_cvc5 = Path(tmp) / "cvc5_custom"
        fake_z3.write_text("stub", encoding="utf-8")
        fake_cvc5.write_text("stub", encoding="utf-8")
        with mock.patch.dict(
            os.environ,
            {"SHADOW_Z3_BIN": str(fake_z3), "SHADOW_CVC5_BIN": str(fake_cvc5)},
            clear=False,
        ):
            assert orch._resolve_audit_solver_bin("z3") == str(fake_z3)
            assert orch._resolve_audit_solver_bin("cvc5") == str(fake_cvc5)
