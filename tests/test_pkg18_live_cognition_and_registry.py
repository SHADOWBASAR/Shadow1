"""PKG-18B regression tests:
- F-44: Expanded `data/knowledge/sui_mainnet_live_registry.json` (Suilend, DeepBook v3, Aftermath, Turbos, Pyth, Supra, Switchboard, x_oracle, Wormhole, Haedal, Volo, Kriya, NAVI Upgrade)
- F-45: 32 MiB `KUZU_INDEX_MAX_BYTES` + W11_PUBLIC_PACKAGE_ENTRY deduplication/compression
- F-46: Quarantine synthetic Always-SAT templates out of `grounded_smt_queue/`, protect `QF_BV` witnesses via `recent_witness_races`, extract positive `Int` witnesses, and enforce 2 GiB solver RAM caps
- F-47 / F-48: Remove 8-byte dummy Pyth VAA `504e415501000000`, add real Pyth `PYTH_API_KEY` cache / on-chain `PriceInfoObject`s, fix `aftermath`/`scallop`/`wormhole`/`suilend`/`navi` IDs, exclude junk/mock targets, sanitize `::`, and preserve `nonlinear_metrics`
- F-49: Rotate 373,740 corpus window (`(cycle * 5000) % 373740`), use real `initial_shared_version` in PTB seeds, and populate non-zero `CALLS_CPG` & `TAINT_REACHES` in `KuzuCpgEngine`.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.shadow_movy_l0_l9_engine import (
    KUZU_INDEX_MAX_BYTES,
    KuzuL2Graph,
    MovePackageInfo,
    MovyOfflineEngine,
    FuncDef,
    _sanitize_oracle_target_slug,
)
from src.sui_audit_workflow.combinatorics_engine import synthesize_bytecode_grounded_smt2


def _load_racer():
    mod_path = REPO_ROOT / "scripts" / "real_dual_solver_smt_racer.py"
    spec = importlib.util.spec_from_file_location("real_dual_solver_smt_racer", mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pkg18_f44_mainnet_live_registry_complete_and_valid() -> None:
    """F-44: `sui_mainnet_live_registry.json` covers all active verified Mainnet packages & shared objects."""
    reg_path = REPO_ROOT / "data" / "knowledge" / "sui_mainnet_live_registry.json"
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    pkg_ids = {str(p.get("package_id", "")).lower() for p in data["packages"]}
    obj_ids = {str(o.get("object_id", "")).lower() for o in data["shared_objects"]}

    required_packages = {
        "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",  # Suilend
        "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",  # DeepBook v3
        "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",  # Aftermath
        "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",  # Turbos
        "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",  # Pyth
        "0x5d8fbbf6f908a4af8c6d072669a462d53e03eb3c1d863bd0359dc818c69ea706",  # Supra (PKG163 proven)
        "0x08d79f4d920b03d88faca1e421af023a87fbb1e4a6fd200248e6e9998d09e470",  # Switchboard
        "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",  # x_oracle
        "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",  # Wormhole
        "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",  # Haedal
        "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",  # Volo
        "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",  # Kriya
        "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f",  # NAVI Upgrade
    }
    missing_pkgs = required_packages - pkg_ids
    assert not missing_pkgs, f"Missing verified Mainnet packages in registry: {missing_pkgs}"

    # PKG163 (2026-12-29): the Haedal staking package was repaired to the live
    # upgrade 0xbde4ba4c... (docs/reports/2026-12-29-pkg163-vm1-registry-repair.json);
    # the stale 0xbfd4f1d4... upgrade must never re-enter the registry packages.
    stale_haedal_package_id = "0xbfd4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3"
    assert stale_haedal_package_id not in pkg_ids, "stale Haedal package id re-entered registry"

    assert "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381" in obj_ids  # Suilend LendingMarket
    assert "0xfcc774493db2c45c79f688f88d28023a3e7d98e4ee9f48bbf5c7990f651577ae" in obj_ids  # Aftermath PoolRegistry
    assert "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37" in obj_ids  # Pyth SUI/USD
    assert data["total_packages"] == len(data["packages"])
    assert data["total_shared_objects"] == len(data["shared_objects"])


def test_pkg18_f45_kuzu_index_32mb_budget_and_w11_dedup(tmp_path: Path) -> None:
    pytest.importorskip("kuzu")
    """F-45: 32 MiB byte budget & W11_PUBLIC_PACKAGE_ENTRY deduplication/compression prevent DEGRADED overflow."""
    assert KUZU_INDEX_MAX_BYTES == 32 * 1024 * 1024

    db_path = tmp_path / "kuzu_l2_db"
    pkgs: list[MovePackageInfo] = []
    for ver, pname in enumerate(("pkg_v1", "pkg_v2", "pkg_v3"), start=1):
        fns = [
            FuncDef(
                id=f"{pname}::pool::swap_{i:03d}",
                pkg=pname,
                module="pool",
                name=f"swap_{i:03d}",
                visibility="public",
                is_entry_or_public=True,
                params=[("amount", "u64")],
                return_type=None,
                raw_body="",
                line_no=i + 1,
            )
            for i in range(60)
        ]
        pkgs.append(MovePackageInfo(name=pname, root_path=str(tmp_path / pname), version=ver, modules={"pool": fns}))

    with KuzuL2Graph(db_path=str(db_path)) as g:
        assert g.ensure_open(read_only=False)
        g.populate(pkgs)
        w_res = g.run_queries_w1_w10()
        assert w_res["W11_PUBLIC_PACKAGE_ENTRY"]["hit_count"] == 180

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_db_path=str(db_path),
        shm_dir=str(tmp_path / "shm"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    payload = engine._build_w1_w10_index_payload(w_res, "pkg18-digest")
    assert payload["stats"]["index_complete"] is True
    assert payload["stats"]["max_index_bytes"] == 32 * 1024 * 1024
    assert payload["stats"]["total_hits"] >= 180
    # W11 deduplicated across the 3 package versions (60 unique pool::swap_XXX instead of 180)
    assert len(payload["entries"]) == 60
    assert all(len(e["findings"]) == 1 for e in payload["entries"])
    engine._publish_complete_index(w_res, "pkg18-digest")
    assert Path(engine.kuzu_w1_w10_index_json).is_file()


def test_pkg18_f46_synthetic_quarantine_and_witness_buffer_protection(tmp_path: Path) -> None:
    """F-46: Synthetic templates never enter `grounded_smt_queue/`; positive Int witnesses extracted;
    `recent_witness_races` prevents witnessless races from evicting `QF_BV` witnesses; 2 GiB solver RAM caps."""
    racer = _load_racer()
    # The production racer intentionally uses an 8 GiB cap on the /srv/shadow
    # VM profile and a 2 GiB cap on the local development profile.  Preserve
    # that resource contract instead of pinning every host to the local cap.
    vm_profile = racer.BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1"
    expected_rlimit = (8 if vm_profile else 2) * 1024 * 1024 * 1024
    expected_memory_mb = 8192 if vm_profile else 2048
    assert racer.SOLVER_RLIMIT_AS_BYTES == int(os.environ.get("SHADOW_SOLVER_RLIMIT_AS_BYTES", str(expected_rlimit)))
    assert racer.SOLVER_MEMORY_MB == int(os.environ.get("SHADOW_SOLVER_MEMORY_MB", str(expected_memory_mb)))

    # Synthetic template must carry SYNTHETIC_HYPOTHESIS_TEMPLATE, not BYTECODE_GROUNDED_SMT2
    synth_text = synthesize_bytecode_grounded_smt2({"invariant_id": "INV-TEST-001"}, "cetus_clmm")
    assert ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]" in synth_text
    assert ";; [BYTECODE_GROUNDED_SMT2]" not in synth_text
    ok_synth, reason = racer.is_grounded_smt2_text(synth_text)
    assert ok_synth is False
    assert "MODEL_TEMPLATE_UNGROUNDED" in reason

    bv_synth = MovyOfflineEngine.build_bv256_guarded_smt2("cetus_clmm", "pool", "flash_swap", {"invariant_id": "INV-1"})
    assert ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]" in bv_synth
    assert ";; [BYTECODE_GROUNDED_SMT2]" not in bv_synth

    # Stale synthetic file in grounded_smt_queue/ is evicted while genuine grounded file is preserved
    shm_dir = tmp_path / "shm"
    q_dir = shm_dir / "grounded_smt_queue"
    q_dir.mkdir(parents=True)
    stale_synth = q_dir / "cetus_clmm__INV-OLD-001.smt2"
    stale_synth.write_text(";; [BYTECODE_GROUNDED_SMT2]\n(check-sat)\n", encoding="utf-8")
    real_grounded = q_dir / "cetus_clmm_grounded_shlw.smt2"
    real_grounded.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=clmm_math function=checked_shlw\n"
        "(set-logic QF_BV)\n(declare-const x (_ BitVec 256))\n(check-sat)\n",
        encoding="utf-8",
    )
    engine = MovyOfflineEngine(workdir=str(tmp_path / "work"), shm_dir=str(shm_dir), search_paths=[], run_movy_campaigns=False)
    rep = engine.run_autonomous_non_triplet_cycle([], {})
    assert not stale_synth.exists()
    assert real_grounded.is_file()
    assert rep["published_artifacts"]["synthetic_hypothesis_smt_generated_count"] >= 18
    assert list((shm_dir / "synthetic_hypothesis_queue").glob("*.smt2"))

    # Positive Int witnesses extracted (non-zero only)
    assert racer._extract_int_witnesses("sat\n(model\n  (define-fun z () Int 0)\n  (define-fun amount_in () Int 123456)\n)") == [123456]

    # Ring buffer protection: 130 witnessless races after 1 QF_BV witness race must NOT empty solver_witnesses.json
    metrics = racer._empty_grounded_metrics("cvc5-test", "z3-test")
    seen: dict = {}
    legacy_smt = tmp_path / "smt_queue"
    runs_dir = tmp_path / "movy_runs"
    legacy_smt.mkdir()
    (runs_dir / "cetus_clmm" / "output_latest").mkdir(parents=True)
    metrics_path = runs_dir / "solver_racing_metrics.json"
    shm_wit_path = shm_dir / "solver_witnesses.json"

    hex_2_192 = "#x" + f"{(1 << 192):064x}"
    orig_race = racer.race_smt2
    try:
        racer.race_smt2 = lambda p: (
            {"solver": "cvc5-1.4.2", "status": "SAT", "elapsed_ms": 2.0, "returncode": 0, "witness_hex": [hex_2_192], "raw_output": "sat"},
            {"solver": "z3-4.11.2", "status": "SAT", "elapsed_ms": 3.0, "returncode": 0, "witness_hex": [hex_2_192], "raw_output": "sat"},
        )
        racer.run_grounded_race_cycle(
            metrics, seen,
            grounded_queue_dir=str(q_dir), shm_dir=str(shm_dir), smt_dir=str(legacy_smt),
            metrics_path=str(metrics_path), shm_witness_path=str(shm_wit_path),
            movy_runs_dir=str(runs_dir), now_ts=100.0,
        )
        # Now flood recent_races with >120 witnessless QF_NIA/UNSAT races
        for i in range(130):
            metrics["recent_races"].append({
                "timestamp": 200 + i,
                "grounded": True,
                "target": "scallop_protocol",
                "checkpoint": 341905794,
                "cvc5": {"status": "SAT"},
                "z3": {"status": "SAT"},
                "witness_hex": [],
                "magic_numbers": [],
            })
        metrics["recent_races"] = metrics["recent_races"][-120:]
        res_later = racer.run_grounded_race_cycle(
            metrics, seen,
            grounded_queue_dir=str(q_dir), shm_dir=str(shm_dir), smt_dir=str(legacy_smt),
            metrics_path=str(metrics_path), shm_witness_path=str(shm_wit_path),
            movy_runs_dir=str(runs_dir), now_ts=500.0,
        )
    finally:
        racer.race_smt2 = orig_race

    assert res_later["witnesses_written"] >= 1
    wit_payload = json.loads(shm_wit_path.read_text(encoding="utf-8"))
    assert len(wit_payload["witnesses"]) >= 1
    assert wit_payload["witnesses"][0]["witness_hex"] == [hex_2_192]


def test_pkg18_f47_f48_pyth_dummy_removed_clean_objects_and_controls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-47 & F-48: No dummy Pyth VAA, Hermes cache + PYTH_API_KEY fetch, clean movy_objects, excluded junk targets, nonlinear_metrics preserved."""
    # 1. No dummy 504e415501000000 in TARGET_COMMANDS
    for t_name, cmd_str in orchestrator.TARGET_COMMANDS.items():
        assert "504e415501000000" not in cmd_str, f"{t_name} still carries dummy Pyth VAA"
    assert "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f" in orchestrator.VERIFIED_ONCHAINS
    assert "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381" in orchestrator.CANONICAL_ROOT_OBJECTS

    # 2. Optional PYTH_API_KEY Hermes fetch populates pyth_vaa_cache.json
    ipc_dir = tmp_path / "shm_ipc"
    ipc_dir.mkdir(parents=True)
    monkeypatch.delenv("SHADOW_PYTH_VAA_HEX", raising=False)
    monkeypatch.setenv("PYTH_API_KEY", "test-key")
    real_vaa = "504e415501000000" + ("cd" * 64)

    class _FakeResp:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"binary": {"data": [real_vaa]}}).encode("utf-8")

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=5.0: _FakeResp())
    fetched = orchestrator.resolve_real_pyth_vaa_hex(ipc_dir=str(ipc_dir))
    assert fetched == real_vaa
    assert (ipc_dir / "pyth_vaa_cache.json").is_file()

    # 3. Clean movy_objects_* schemas and IDs
    written_objs = orchestrator.generate_target_movy_objects(ipc_dir=str(ipc_dir), workspace_dir=REPO_ROOT)
    suilend_objs = json.loads(Path(written_objs["suilend"]).read_text(encoding="utf-8"))
    assert isinstance(suilend_objs, list)
    assert any(o["object_id"] == "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381" for o in suilend_objs)

    aftermath_objs = json.loads(Path(written_objs["aftermath"]).read_text(encoding="utf-8"))
    assert isinstance(aftermath_objs, list)
    assert all(o["object_id"] != "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf" for o in aftermath_objs)
    assert any(o["object_id"] == "0xfcc774493db2c45c79f688f88d28023a3e7d98e4ee9f48bbf5c7990f651577ae" for o in aftermath_objs)

    for arr_tgt in ("scallop_protocol", "wormhole_bridge"):
        loaded = json.loads(Path(written_objs[arr_tgt]).read_text(encoding="utf-8"))
        assert isinstance(loaded, list) and len(loaded) >= 2

    # 4. Junk/mock target exclusion + oracle slug sanitization + nonlinear_metrics preservation
    targets_root = tmp_path / "move_targets"
    for junk in ("belobog_runs", "install_cetus", "concolic_install_deepbook", "navi_prime_defensive_audit", "navi_prime_mock", "shadow_canary_pkg"):
        d = targets_root / junk
        d.mkdir(parents=True)
        (d / "Move.toml").write_text(f'[package]\nname = "{junk}"\n', encoding="utf-8")
    good = targets_root / "cetus_clmm"
    good.mkdir(parents=True)
    (good / "Move.toml").write_text('[package]\nname = "cetus_clmm"\n', encoding="utf-8")

    eng = MovyOfflineEngine(workdir=str(tmp_path / "work"), shm_dir=str(ipc_dir), search_paths=[str(targets_root)], run_movy_campaigns=False)
    discovered = [Path(p).name for p in eng.discover_packages()]
    assert discovered == ["cetus_clmm"]
    assert _sanitize_oracle_target_slug("0x1eab::pool") == "0x1eab__pool"

    stale_junk_ctrl = ipc_dir / "movy_control_belobog_runs.json"
    stale_junk_ctrl.write_text(json.dumps({"target_name": "belobog_runs"}), encoding="utf-8")
    stale_pseudo_ctrl = ipc_dir / "movy_control_0x1eab__pool.json"
    # Also simulate 0x<pkg>::<mod> if OS allows or check _is_excluded_target_name directly
    assert orchestrator._is_excluded_target_name("0x1eab::pool") is True
    assert orchestrator._is_excluded_target_name("concolic_install_01") is True

    # Write engine controls with nonlinear_metrics, then run orchestrator control merge
    cetus_ctrl_path = ipc_dir / "movy_control_cetus_clmm.json"
    cetus_ctrl_path.write_text(
        json.dumps({
            "target_name": "cetus_clmm",
            "pyth_vaa_prefix": "504e415501000000",
            "nonlinear_boost_factor": 1.25,
            "nonlinear_loop_centrality": {"Cetus": {"amplification_product_sum": 25.0}},
            "nonlinear_metrics": {"nonlinear_boost_factor": 1.25, "nonlinear_loop_centrality": {"Cetus": {"amplification_product_sum": 25.0}}},
        }),
        encoding="utf-8",
    )
    monkeypatch.delenv("PYTH_API_KEY", raising=False)
    (ipc_dir / "pyth_vaa_cache.json").unlink(missing_ok=True)
    monkeypatch.setattr(orchestrator, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(orchestrator, "MOVY_RUNS", str(tmp_path / "movy_runs"))
    monkeypatch.setattr(orchestrator, "SHM_WITNESSES", str(ipc_dir / "missing_wit.json"))
    written_ctrls = orchestrator.generate_target_movy_controls(ipc_dir=str(ipc_dir), movy_runs_dir=str(tmp_path / "movy_runs"))
    assert "belobog_runs" not in written_ctrls
    assert not stale_junk_ctrl.exists()
    merged_cetus = json.loads(cetus_ctrl_path.read_text(encoding="utf-8"))
    assert "pyth_vaa_prefix" not in merged_cetus
    assert merged_cetus["nonlinear_metrics"]["nonlinear_boost_factor"] == 1.25
    assert "Cetus" in merged_cetus["nonlinear_metrics"]["nonlinear_loop_centrality"]


def test_pkg18_f49_373740_rotation_real_shared_version_and_cpg_edges(tmp_path: Path) -> None:
    """F-49: Rotating 5,000-row window over 373,740 corpus, real initial_shared_version in PTB seeds, and real CALLS_CPG + TAINT_REACHES."""
    # 1. 373,740 rotation
    s0 = orchestrator.load_supplemental_corpus_and_mission_sources(workspace_dir=REPO_ROOT, max_eval_rows=8, cycle=0)
    s1 = orchestrator.load_supplemental_corpus_and_mission_sources(workspace_dir=REPO_ROOT, max_eval_rows=8, cycle=1)
    assert s0["stats"]["eval_373740_offset"] == 0
    assert s1["stats"]["eval_373740_offset"] == 5000
    ids0 = {v["eval_vector_id"] for v in s0["top_eval_vectors"]}
    ids1 = {v["eval_vector_id"] for v in s1["top_eval_vectors"]}
    assert ids0 and ids1 and ids0 != ids1

    # 2. Real initial_shared_version lookup in materialize_autocombo_and_elite_ptb_seeds
    ipc_dir = tmp_path / "shm_ipc"
    runs_dir = tmp_path / "movy_runs"
    out_dir = runs_dir / "cetus_clmm" / "output_latest"
    ipc_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)
    cetus_pkg = orchestrator.CETUS_CLMM_PACKAGE_ID
    cetus_cfg = "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"
    (ipc_dir / "movy_control_cetus_clmm.json").write_text(
        json.dumps({
            "target_name": "cetus_clmm",
            "package_digest": cetus_pkg,
            "checkpoint": 341905794,
            "ptb_commands": ["pool::flash_swap"],
            "magic_numbers": ["1000000"],
        }),
        encoding="utf-8",
    )
    (out_dir / "fuzz_meta.json").write_text(
        json.dumps({
            "testing_abis": {
                cetus_pkg: {
                    "package_id": cetus_pkg,
                    "modules": [
                        {
                            "module_id": {"module_address": cetus_pkg, "module_name": "pool"},
                            "functions": [
                                {
                                    "name": "flash_swap",
                                    "parameters": [
                                        {
                                            "MutableReference": {
                                                "Struct": {
                                                    "module_id": {"module_address": cetus_pkg, "module_name": "config"},
                                                    "struct_name": "GlobalConfig",
                                                }
                                            }
                                        },
                                        "U64",
                                    ],
                                    "type_parameters": [],
                                    "return_parameters": [],
                                }
                            ],
                        }
                    ],
                }
            },
            "types_pool": {
                json.dumps({"Struct": {"address": cetus_pkg, "module": "config", "name": "GlobalConfig", "tys": []}}): [cetus_cfg]
            },
        }),
        encoding="utf-8",
    )
    res_mat = orchestrator.materialize_autocombo_and_elite_ptb_seeds(ipc_dir=str(ipc_dir), movy_runs_dir=str(runs_dir))
    seed_path = Path(res_mat["cetus_clmm"]["seed_path"])
    seed_doc = json.loads(seed_path.read_text(encoding="utf-8"))
    shared_meta = seed_doc["sequence"]["inputs"][0]["Object"][1]["SharedObject"]
    assert shared_meta["id"] == cetus_cfg
    assert shared_meta["initial_shared_version"] == 1574139

    # 3. KuzuCpgEngine produces real CALLS_CPG & TAINT_REACHES edges
    pkg_src = tmp_path / "sample_pkg" / "sources"
    pkg_src.mkdir(parents=True)
    (tmp_path / "sample_pkg" / "Move.toml").write_text('[package]\nname = "sample_pkg"\n', encoding="utf-8")
    (pkg_src / "pool.move").write_text(
        """
        module sample_pkg::pool {
            public fun swap(pool: &mut Pool, amount: u64): u64 {
                let fee = compute_fee(amount);
                pool.reserve = pool.reserve + fee;
                fee
            }
            fun compute_fee(val: u64): u64 {
                val / 100
            }
        }
        """,
        encoding="utf-8",
    )
    eng = KuzuCpgEngine(db_path=tmp_path / "cpg.db", reset_existing=True, read_only=False)
    try:
        cpg_res = eng.populate_ast_cfg_cpg_from_sources([str(tmp_path / "sample_pkg")])
        assert cpg_res["persisted_rel_counts"]["CALLS_CPG"] >= 1
        assert cpg_res["persisted_rel_counts"]["TAINT_REACHES"] >= 1
    finally:
        eng.close()
