"""Unit tests for multi-role Movy v0.0.4 subcommands, flags, and solver env knobs."""

from __future__ import annotations

import importlib.util
import json
import shlex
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


def test_all_eight_plus_movy_subcommands_match_cli_contracts(orch, monkeypatch, tmp_path):
    _materialize_non_fuzz_prereqs(orch, monkeypatch, tmp_path)
    cmds = orch.build_extended_movy_role_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(tmp_path / "movy_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
        ipc_dir=str(tmp_path / "ipc"),
        tx_digest="7k2dVbJ4YmLcRMTs9gqEnfWjGUZaAQoyicvhrNKSXdM",
        seed_path=str(tmp_path / "ipc" / "seeds" / "seed_1.bin"),
        env_path=str(tmp_path / "hydrated_master_snapshot" / "env.bin"),
        object_mapping="suilend::lending_market::LendingMarket/0xabc",
        test_ty="suilend::tests::test_borrow:0/0x2::sui::SUI",
    )

    assert "movy analysis call-graph" in cmds["analysis_call_graph"]
    assert "movy analysis type-graph" in cmds["analysis_type_graph"]
    assert "movy analysis export-repo-info" in cmds["analysis_export_repo_info"]

    sa = cmds["sui_static_analysis"]
    assert "movy sui static-analysis" in sa
    sa_argv = shlex.split(sa, posix=False)
    assert sa_argv[sa_argv.index("-o") + 1].strip("'") == str(tmp_path / "movy_runs" / "movy_static_analysis" / "output_latest")
    assert "--include-packages" not in sa
    assert "--time-limit" not in sa

    rs = cmds["sui_replay_seed"]
    assert "movy sui replay-seed" in rs
    rs_argv = shlex.split(rs, posix=False)
    assert rs_argv[rs_argv.index("--seed") + 1].strip("'") == str(tmp_path / "ipc" / "seeds" / "seed_1.bin")
    assert rs_argv[rs_argv.index("--env") + 1].strip("'") == str(tmp_path / "hydrated_master_snapshot" / "env.bin")
    assert "--trace" in rs
    assert "--seed-dir" not in rs

    fo = cmds["sui_fuzz_one"]
    assert "movy sui fuzz-one" in fo
    fo_argv = shlex.split(fo, posix=False)
    assert fo_argv[fo_argv.index("--seed") + 1] == str(orch.MAINNET_LATEST_CHECKPOINT)
    assert "--trace" in fo
    assert "--locals" not in fo
    assert "--lcov" not in fo

    tt = cmds["sui_trace_tx"]
    assert "movy sui trace-tx" in tt
    assert "--tx 7k2dVbJ4YmLcRMTs9gqEnfWjGUZaAQoyicvhrNKSXdM" in tt
    assert "--sequence" in tt
    assert "--trace" in tt
    assert " -r " not in tt
    assert "--time-limit" not in tt

    st = cmds["sui_test"]
    assert "movy sui test" in st
    assert "--object-mapping suilend::lending_market::LendingMarket/0xabc" in st
    assert "--test-ty suilend::tests::test_borrow:0/0x2::sui::SUI" in st
    st_argv = shlex.split(st, posix=False)
    assert st_argv[st_argv.index("--machine-output") + 1].strip("'") == str(tmp_path / "movy_runs" / "movy_sui_test" / "output_latest" / "test_report.json")
    assert st_argv[st_argv.index("--lcov") + 1].strip("'") == str(tmp_path / "movy_runs" / "movy_sui_test" / "output_latest" / "test.info")

    bd = cmds["sui_build_deploy"]
    assert "movy sui build-deploy" in bd
    bd_argv = shlex.split(bd, posix=False)
    assert bd_argv[bd_argv.index("--lcov") + 1].strip("'") == str(tmp_path / "movy_runs" / "movy_build_deploy" / "output_latest" / "build_deploy.info")


def test_w11_profile_builds_discovery_and_mapping_stages(orch, monkeypatch, tmp_path):
    _materialize_non_fuzz_prereqs(orch, monkeypatch, tmp_path)
    monkeypatch.setenv("SHADOW_DEFECT_CLUSTER", "W11")
    kwargs = dict(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(tmp_path / "movy_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
        ipc_dir=str(tmp_path / "ipc"),
    )
    with_mapping = orch.build_extended_movy_role_commands(
        object_mapping="suilend::lending_market::LendingMarket/0xabc", **kwargs
    )
    assert "sui_test" in with_mapping
    sequenced = with_mapping["sui_test"]
    assert sequenced.startswith("/bin/sh -c ")
    discovery, normal = sequenced.split(" && ", 1)
    assert "--only-init" in discovery
    assert "--object-mapping" not in discovery
    assert "--machine-output" not in discovery
    assert "--object-mapping suilend::lending_market::LendingMarket/0xabc" in normal
    assert "--machine-output" in normal
    assert "--only-init" not in normal
    without_mapping = orch.build_extended_movy_role_commands(**kwargs)
    assert "sui_test" in without_mapping
    assert " && " not in without_mapping["sui_test"]
    assert "--only-init" in without_mapping["sui_test"]
    assert "--machine-output" not in without_mapping["sui_test"]
    generic_ty = "0x2::coin::Coin<0x2::sui::SUI>"
    wrapped = orch.build_multi_role_movy_commands(
        object_mapping="suilend::lending_market::LendingMarket/0xabc",
        test_ty=generic_ty,
        defect_cluster="W11",
        include_extended_roles=True,
        **kwargs,
    )
    assert " && " in wrapped["sui_test"]
    assert "--object-mapping suilend::lending_market::LendingMarket/0xabc" in wrapped["sui_test"]
    inner = shlex.split(wrapped["sui_test"])[2]
    _discovery, normal = inner.split(" && ", 1)
    assert generic_ty in shlex.split(normal)


def test_w11_wrapper_preserves_supervisor_identity_and_output_prereqs(orch, monkeypatch, tmp_path):
    _materialize_non_fuzz_prereqs(orch, monkeypatch, tmp_path)
    monkeypatch.setenv("SHADOW_DEFECT_CLUSTER", "W11")
    command = orch.build_extended_movy_role_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(tmp_path / "movy_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
        ipc_dir=str(tmp_path / "ipc"),
        object_mapping="suilend::lending_market::LendingMarket/0xabc",
    )["sui_test"]
    argv = shlex.split(command)
    assert orch._movy_cli_subcommand(argv) == "test"
    assert orch.build_worker_launch_argv("sui_test", command) == argv
    inner = argv[2]
    discovery, normal = inner.split(" && ", 1)
    native_argv = shlex.split(normal)
    assert orch._movy_worker_anchor(argv) == orch._movy_worker_anchor(native_argv)
    native_line = f"4242 1 0.1 0.2 00:10 {normal}"
    discovery_line = f"4243 1 0.1 0.2 00:10 {discovery}"
    wrapper_line = f"4343 1 0.1 0.2 00:10 {command}"
    processes = orch._native_movy_processes([native_line, discovery_line, wrapper_line])
    assert len(processes) == 3
    assert orch._active_movy_worker_count(processes) == 1
    variants = orch._movy_worker_anchor_variants(argv)
    assert len(variants) == 2
    for pid in (4242, 4243, 4343):
        assert orch._movy_process_anchor_matches(processes[pid], variants)
    assert processes[4242]["anchor"] == orch._movy_worker_anchor(argv)
    legacy_anchor = orch._movy_worker_anchor(native_argv)
    assert orch._movy_process_anchor_matches({"anchor": legacy_anchor}, variants)
    gap_processes = orch._native_movy_processes([wrapper_line])
    assert orch._active_movy_worker_count(gap_processes) == 1
    assert orch._movy_process_anchor_matches(gap_processes[4343], variants)
    assert orch._missing_movy_worker_prereqs(argv) == []
    orch._ensure_movy_worker_output_parent_dirs(argv)
    assert (tmp_path / "movy_runs" / "movy_sui_test" / "output_latest").is_dir()


def test_build_multi_role_movy_commands_preserves_10_base_and_supports_extended(orch, monkeypatch, tmp_path):
    _materialize_non_fuzz_prereqs(orch, monkeypatch, tmp_path)
    base = orch.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(tmp_path / "movy_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
        ipc_dir=str(tmp_path / "ipc"),
    )
    assert len(base) == 10
    assert "--include-packages" not in base["movy_static_analysis"]
    assert "--time-limit" not in base["movy_static_analysis"]
    assert " -r " not in base["movy_trace_tx_worker"]
    assert "--tx " in base["movy_trace_tx_worker"]
    assert "--sequence" in base["movy_trace_tx_worker"]

    ext = orch.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(tmp_path / "movy_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
        ipc_dir=str(tmp_path / "ipc"),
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

    # A local gRPC fork never needs GraphQL deployment; non-affected
    # targets nevertheless retain their target-scoped histories.
    flowx_cmd = cmds["flowx"]
    assert "--graphql-deployment" not in flowx_cmd
    assert "--histories" in flowx_cmd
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


def _materialize_non_fuzz_prereqs(orch, monkeypatch, tmp_path):
    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "movy_runs"
    targets_dir = tmp_path / "move_targets"
    seeds_dir = ipc_dir / "seeds"
    seeds_dir.mkdir(parents=True)
    runs_dir.mkdir(parents=True)
    for slot in (1, 2):
        (seeds_dir / f"seed_{slot}.bin").write_text(
            json.dumps({
                "sequence": {
                    "inputs": [{"U64": 7}],
                    "commands": [{
                        "Call": {
                            "module_id": "0x2",
                            "module_name": "coin",
                            "function": "split",
                            "type_arguments": [],
                            "arguments": [{"Input": 0}],
                        }
                    }],
                },
                "outcome": None,
                "magic_number_pool": {},
                "flash": None,
                "display": f"multi-role-test-{slot}",
            }),
            encoding="utf-8",
        )
    snapshot = tmp_path / "hydrated_master_snapshot"
    snapshot.mkdir()
    (snapshot / "env.bin").write_bytes(b"E" * 131072)
    package = targets_dir / "suilend"
    (package / "bytecode_modules").mkdir(parents=True)
    (package / "Move.toml").write_text('[package]\nname = "suilend"\n', encoding="utf-8")
    (package / "bytecode_modules" / "suilend.mv").write_bytes(b"\x00mv")
    monkeypatch.setattr(orch, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(orch, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(orch, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(orch, "PARALLAX_RPC", "http://127.0.0.1:9002")
    monkeypatch.setattr(orch, "resolve_move_targets_dir", lambda: str(targets_dir))
    monkeypatch.setattr(
        orch,
        "resolve_movy_trace_tx_digest",
        lambda ipc_dir=None: "7k2dVbI4YmLcRMTs9gqEnfWjGUZaAQoyicvhrNKSXdM",
    )
    monkeypatch.setattr(orch, "_load_oneshot_state", lambda: {})


def test_shadow_node_role_resolution_and_secondary_hybrid(orch, monkeypatch, tmp_path):
    monkeypatch.delenv("SHADOW_NODE_ROLE", raising=False)
    monkeypatch.delenv("SHADOW_ENABLE_MULTI_ROLE_MOVY", raising=False)
    assert orch.resolve_shadow_node_role() == "legacy"

    monkeypatch.setenv("SHADOW_ENABLE_MULTI_ROLE_MOVY", "1")
    assert orch.resolve_shadow_node_role() == "gcp_primary_multirole"

    monkeypatch.setenv("SHADOW_NODE_ROLE", "azure_primary_multirole")
    assert orch.resolve_shadow_node_role() == "gcp_primary_multirole"

    monkeypatch.setenv("SHADOW_NODE_ROLE", "azure_heavy_verifier")
    assert orch.resolve_shadow_node_role() == "azure_heavy_verifier"

    _materialize_non_fuzz_prereqs(orch, monkeypatch, tmp_path)
    heavy_non_fuzz = orch.build_azure_heavy_non_fuzz_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        movy_runs_dir=str(tmp_path / "movy_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
        ipc_dir=str(tmp_path / "ipc"),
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
        movy_runs_dir=str(tmp_path / "movy_runs"),
        ipc_dir=str(tmp_path / "ipc"),
    )
    assert list(hybrid.keys()) == [
        "cetus_clmm",
        "navi_prime",
        "treetracer_concolic_slot1",
        "movy_static_analysis",
    ]
    assert "movy sui fuzz" in hybrid["cetus_clmm"]
    assert "movy sui replay-seed" in hybrid["treetracer_concolic_slot1"]
    assert "--trace" in hybrid["treetracer_concolic_slot1"]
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

