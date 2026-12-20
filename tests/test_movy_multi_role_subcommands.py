"""Unit tests for multi-role Movy v0.0.4 subcommands, flags, and solver env knobs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def orch():
    path = Path(__file__).resolve().parents[1] / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("movy_orch_multi_role_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_movy_worker_env_sets_all_solver_graphql_and_force_knobs(orch):
    env = orch.build_movy_worker_env(base_env={}, target="cetus_clmm", max_workers=8)
    assert env["SHADOW_WORKER_TARGET"] == "cetus_clmm"
    assert env["SHADOW_MAX_MOVY_WORKERS"] == "8"
    assert env["SHADOW_MOVY_GRAPHQL_MAX_PAGES"] == "25"
    assert env["SHADOW_MOVY_HISTORY_MAX_PAGES"] == "25"
    assert env["SHADOW_MOVY_GRAPHQL_TIMEOUT_SECS"] == "30"
    assert env["SHADOW_MOVY_SOLVER_TIMEOUT_MS"] == "15000"
    assert env["SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS"] == "45000"
    assert env["SHADOW_MOVY_Z3_RLIMIT"] == "10000000"
    assert env["SHADOW_MOVY_Z3_MAX_MEMORY_MB"] == "8192"
    assert env["SHADOW_MOVY_MAX_Z3_WORKERS"] == "8"
    assert env["MOVY_MAX_STARTUP_SEEDS"] == "64"
    assert env["MOVY_FORCE_REMOVAL"] == "false"
    assert env["MOVY_FORCE_REMOVAl"] == "false"


def test_bounded_fuzz_commands_parity_flags_and_14400_default(orch, monkeypatch):
    monkeypatch.setattr(orch, "WORKER_ROTATION_SECS", 14400)
    cmds = orch.build_rotating_17_plus_triplet_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/movy_runs",
        pyth_vaa_prefix="deadbeef0102",
        include_functions="0x1::m::f",
        lcov_dir="/tmp/lcov",
        typed_bug_abort=True,
    )
    sample = cmds["cetus_clmm"]
    assert "--time-limit 14400" in sample
    assert "--pyth-vaa-prefix deadbeef0102" in sample
    assert "--include-functions 0x1::m::f" in sample
    assert "--locals" not in sample
    assert "--lcov" not in sample
    assert "--typed-bug-abort" in sample


def test_all_eight_plus_movy_subcommands_match_cli_contracts(orch):
    cmds = orch.build_extended_movy_role_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/runs",
        move_targets_dir="/tmp/targets",
        ipc_dir="/tmp/ipc",
        tx_digest="DnftpcPEwokNyfPytMAJWmG4BmCwSrQXSkZ4Dt5bhAUF",
        seed_path="/tmp/ipc/seeds/seed0.bin",
        env_path="/tmp/env.bin",
        object_mapping="suilend::lending_market::LendingMarket/0xabc",
        test_ty="suilend::tests::test_borrow:0/0x2::sui::SUI",
    )

    assert "movy analysis call-graph" in cmds["analysis_call_graph"]
    assert "movy analysis type-graph" in cmds["analysis_type_graph"]
    assert "movy analysis export-repo-info" in cmds["analysis_export_repo_info"]

    sa = cmds["sui_static_analysis"]
    assert "movy sui static-analysis" in sa
    assert "-o /tmp/runs/movy_static_analysis/output_latest" in sa
    assert "--include-packages" not in sa
    assert "--time-limit" not in sa

    rs = cmds["sui_replay_seed"]
    assert "movy sui replay-seed" in rs
    assert "--seed /tmp/ipc/seeds/seed0.bin" in rs
    assert "--env /tmp/env.bin" in rs
    assert "--trace" in rs
    assert "--seed-dir" not in rs

    fo = cmds["sui_fuzz_one"]
    assert "movy sui fuzz-one" in fo
    assert "--seed /tmp/ipc/seeds/seed0.bin" in fo
    assert "--trace" in fo
    assert "--locals" not in fo
    assert "--lcov" not in fo

    tt = cmds["sui_trace_tx"]
    assert "movy sui trace-tx" in tt
    assert "--tx DnftpcPEwokNyfPytMAJWmG4BmCwSrQXSkZ4Dt5bhAUF" in tt
    assert "--sequence" in tt
    assert "--trace" in tt
    assert " -r " not in tt
    assert "--time-limit" not in tt

    st = cmds["sui_test"]
    assert "movy sui test" in st
    assert "--object-mapping suilend::lending_market::LendingMarket/0xabc" in st
    assert "--test-ty suilend::tests::test_borrow:0/0x2::sui::SUI" in st
    assert "--machine-output /tmp/runs/movy_sui_test/output_latest/test_report.json" in st
    assert "--lcov /tmp/runs/movy_sui_test/output_latest/test.info" in st

    bd = cmds["sui_build_deploy"]
    assert "movy sui build-deploy" in bd
    assert "--lcov /tmp/runs/movy_build_deploy/output_latest/build_deploy.info" in bd


def test_build_multi_role_movy_commands_preserves_10_base_and_supports_extended(orch):
    base = orch.build_multi_role_movy_commands(rpc_url="http://127.0.0.1:9002")
    assert len(base) == 10
    assert "--include-packages" not in base["movy_static_analysis"]
    assert "--time-limit" not in base["movy_static_analysis"]
    assert " -r " not in base["movy_trace_tx_worker"]
    assert "--tx " in base["movy_trace_tx_worker"]
    assert "--sequence" in base["movy_trace_tx_worker"]

    ext = orch.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        include_extended_roles=True,
    )
    assert len(ext) > 10
    assert "analysis_call_graph" in ext
    assert "sui_build_deploy" in ext


def test_offline_warm_mode_omits_graphql_deployment_and_attaches_objects_and_oracles(
    orch, monkeypatch, tmp_path
):
    runs_dir = tmp_path / "movy_runs"
    out_dir = runs_dir / "cetus_clmm" / "output_latest"
    out_dir.mkdir(parents=True)
    (out_dir / "env.bin").write_bytes(b"\x01" * (70 * 1024))
    (out_dir / "fuzz_meta.json").write_text(
        f'{{"checkpoint": {orch.MAINNET_LATEST_CHECKPOINT}}}',
        encoding="utf-8",
    )

    ipc_dir = tmp_path / "shm_ipc"
    oracles_dir = ipc_dir / "oracles"
    oracles_dir.mkdir(parents=True)
    oracle_file = oracles_dir / "shadow_oracle_cetus_clmm.move"
    oracle_file.write_text("module 0x0::shadow_oracle_cetus_clmm {}", encoding="utf-8")

    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    monkeypatch.setenv("SHADOW_MOVY_OFFLINE_WARM_MODE", "1")
    monkeypatch.setattr(orch, "SHM_IPC", str(ipc_dir))

    cmds = orch.build_rotating_17_plus_triplet_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(runs_dir),
    )

    # Warm target omits --graphql-deployment
    cetus_cmd = cmds["cetus_clmm"]
    assert "--graphql-deployment" not in cetus_cmd
    assert "-r http://127.0.0.1:9002" in cetus_cmd
    assert f"--extra-sources {oracle_file}" in cetus_cmd
    assert orch.PYTH_SUI_USD_PRICE_INFO in cetus_cmd
    assert orch.CLOCK_OBJECT_ID in cetus_cmd

    # Cold target (no env.bin) still keeps --graphql-deployment
    flowx_cmd = cmds["flowx"]
    assert "--graphql-deployment" in flowx_cmd
    assert orch.PYTH_SUI_USD_PRICE_INFO in flowx_cmd
    assert orch.CLOCK_OBJECT_ID in flowx_cmd

    # All 4 cross-protocol triplets present
    for triplet in (
        "triplet1_cetus_navi_deepbook",
        "triplet2_scallop_suilend_xoracle",
        "triplet3_kriya_flowx_bluefin",
        "triplet4_haedal_volo_nemo_typus",
    ):
        assert triplet in cmds


def test_shadow_node_role_resolution_and_secondary_hybrid(orch, monkeypatch):
    monkeypatch.delenv("SHADOW_NODE_ROLE", raising=False)
    monkeypatch.delenv("SHADOW_ENABLE_MULTI_ROLE_MOVY", raising=False)
    assert orch.resolve_shadow_node_role() == "legacy"

    monkeypatch.setenv("SHADOW_ENABLE_MULTI_ROLE_MOVY", "1")
    assert orch.resolve_shadow_node_role() == "gcp_primary_multirole"

    monkeypatch.setenv("SHADOW_NODE_ROLE", "azure_primary_multirole")
    assert orch.resolve_shadow_node_role() == "gcp_primary_multirole"

    monkeypatch.setenv("SHADOW_NODE_ROLE", "azure_heavy_verifier")
    assert orch.resolve_shadow_node_role() == "azure_heavy_verifier"

    heavy_non_fuzz = orch.build_azure_heavy_non_fuzz_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/runs",
        move_targets_dir="/tmp/targets",
        ipc_dir="/tmp/ipc",
    )
    assert len(heavy_non_fuzz) >= 9
    assert all(" sui fuzz " not in f" {cmd} " for cmd in heavy_non_fuzz.values())
    assert any("movy sui static-analysis" in cmd for cmd in heavy_non_fuzz.values())
    assert any("movy sui replay-seed" in cmd for cmd in heavy_non_fuzz.values())
    assert any("movy sui trace-tx" in cmd for cmd in heavy_non_fuzz.values())
    assert any("movy analysis export-repo-info" in cmd for cmd in heavy_non_fuzz.values())

    monkeypatch.setenv("SHADOW_NODE_ROLE", "gcp_secondary_hybrid")
    assert orch.resolve_shadow_node_role() == "gcp_secondary_hybrid"

    hybrid = orch.build_gcp_secondary_hybrid_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir="/tmp/runs",
        ipc_dir="/tmp/ipc",
    )
    assert list(hybrid.keys()) == [
        "cetus_clmm",
        "navi_prime",
        "treetracer_concolic_slot1",
        "movy_static_analysis",
    ]
    assert "movy sui fuzz" in hybrid["cetus_clmm"]
    assert "movy sui replay-seed --trace" in hybrid["treetracer_concolic_slot1"]
    assert "movy sui static-analysis" in hybrid["movy_static_analysis"]


def test_native_movy_processes_and_lcov_info_fallback(orch, monkeypatch, tmp_path):
    ps_lines = [
        "201 user 1.0 0.5 00:10 /usr/local/bin/movy sui fuzz-one -o /runs/fo/output_latest",
        "202 user 1.0 0.5 00:10 /usr/local/bin/movy analysis call-graph -o /runs/cg/output_latest",
        "203 user 1.0 0.5 00:10 /usr/local/bin/movy analysis type-graph -o /runs/tg/output_latest",
        "204 user 1.0 0.5 00:10 /usr/local/bin/movy analysis export-repo-info -o /runs/er/output_latest",
    ]
    procs = orch._native_movy_processes(ps_lines)
    assert set(procs.keys()) == {201, 202, 203, 204}

    runs_dir = tmp_path / "movy_runs"
    out_dir = runs_dir / "cetus_clmm" / "output_latest"
    out_dir.mkdir(parents=True)
    lcov_dir = tmp_path / "lcov"
    lcov_dir.mkdir(parents=True)
    (lcov_dir / "cetus_clmm.info").write_text("SF:foo.move\nDA:1,3\nDA:2,0\nDA:3,5\nend_of_record\n", encoding="utf-8")

    monkeypatch.setenv("SHADOW_MOVY_LCOV_DIR", str(lcov_dir))
    monkeypatch.setattr(orch, "TARGET_COMMANDS", {"cetus_clmm": "movy sui fuzz"})
    metrics = orch.collect_movy_execution_metrics(movy_runs_dir=str(runs_dir))
    assert metrics["cetus_clmm"]["lcov_hit_lines"] == 2

