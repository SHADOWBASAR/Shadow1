"""PKG-17B regression tests: F-34 Mainnet shared objects (21 targets @ CP 341905794),
F-36b non-zero SMT guards (bvugt) and zero-witness filtering, F-38 lock-free Kuzu fastpath,
F-39 supplemental data/ sources + streaming 373,740 corpus, and worker launch --extra-sources/--pyth-vaa-prefix."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine


def _load_racer():
    mod_path = REPO_ROOT / "scripts" / "real_dual_solver_smt_racer.py"
    spec = importlib.util.spec_from_file_location("real_dual_solver_smt_racer", mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pkg17_f34_all_21_targets_mainnet_shared_objects_and_checkpoint_341905794(tmp_path: Path) -> None:
    """F-34: All 21 targets get real Mainnet shared objects (not Clock-only 0x6) and checkpoint 341905794."""
    ipc_dir = tmp_path / "shm_ipc"
    ipc_dir.mkdir(parents=True)

    assert orchestrator.normalize_mainnet_checkpoint(339738000) == 341905794
    assert orchestrator.normalize_mainnet_checkpoint(341905794) == 341905794

    written = orchestrator.generate_target_movy_objects(
        ipc_dir=str(ipc_dir),
        workspace_dir=REPO_ROOT,
        checkpoint=339738000,
    )
    expected_21 = (
        "cetus_clmm",
        "deepbook",
        "navi_prime",
        "scallop_protocol",
        "suilend",
        "pyth_oracle",
        "x_oracle",
        "sui_x_oracle_rules",
        "aftermath",
        "bucket",
        "turbos",
        "turbos_bucket_aftermath",
        "haedal",
        "kriya",
        "nemo",
        "typus",
        "wormhole_bridge",
        "w9_clmm_hydrated",
        "w10_orderbook_hydrated",
        "triplet1_cetus_navi_deepbook",
        "triplet2_scallop_suilend_xoracle",
    )
    assert set(written.keys()) == set(expected_21)

    clock_id = "0x" + "0" * 63 + "6"
    for target in expected_21:
        obj_path = Path(written[target])
        assert obj_path.is_file()
        arr = json.loads(obj_path.read_text(encoding="utf-8"))
        assert isinstance(arr, list) and len(arr) >= 2, f"{target} must not be Clock-only"
        non_clock = [item for item in arr if item.get("object_id") != clock_id]
        assert len(non_clock) >= 1, f"{target} missing non-Clock shared objects"
        for item in arr:
            assert item["checkpoint"] == 341905794
            assert str(item["object_id"]).startswith("0x") and len(item["object_id"]) == 66
            assert str(item["package_id"]).startswith("0x")
            assert "::" in str(item["type_tag"])


def test_pkg17_f36b_nonzero_smt_guards_and_zero_witness_filtering(tmp_path: Path) -> None:
    """F-36b: Inject bvugt / > 0 guards and strictly strip #x0000...0000 zero dummies from magic_numbers & SHM witnesses."""
    racer = _load_racer()

    raw_bv_smt = (
        ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=clmm_math function=checked_shlw\n"
        "(set-logic QF_BV)\n"
        "(declare-const amount_in (_ BitVec 256))\n"
        "(declare-const shift_val (_ BitVec 64))\n"
        "(check-sat)\n"
    )
    guarded_bv = racer.inject_nonzero_smt_guards(raw_bv_smt)
    assert "(assert (bvugt amount_in #x" + ("0" * 64) + "))" in guarded_bv
    assert "(assert (bvugt shift_val #x" + ("0" * 16) + "))" in guarded_bv

    # _extract_bv_witnesses_hex must discard all-zero bitvectors while retaining non-zero ones
    zero_256 = "#x" + ("0" * 64)
    nonzero_256 = "#x" + ("0" * 60) + "1a2b"
    extracted = racer._extract_bv_witnesses_hex(f"sat\n((z {zero_256}) (x {nonzero_256}))")
    assert extracted == [nonzero_256]

    assert racer.filter_nonzero_magic_numbers(["0", "0x0", zero_256, "#x0000000000000000", "42", nonzero_256]) == [
        "42",
        nonzero_256,
    ]

    # build_balanced_shm_witnesses drops zero-only entries and strips zero magic_numbers
    balanced = racer.build_balanced_shm_witnesses(
        [
            {"target": "cetus_clmm", "grounded": True, "witness_hex": [zero_256], "magic_numbers": ["0", zero_256]},
            {
                "target": "cetus_clmm",
                "grounded": True,
                "witness_hex": [zero_256, nonzero_256],
                "magic_numbers": ["0", zero_256, "6699", nonzero_256],
            },
        ],
        require_grounded=True,
    )
    assert len(balanced) == 1
    assert balanced[0]["witness_hex"] == [nonzero_256]
    assert balanced[0]["magic_numbers"] == ["6699", nonzero_256]

    # Engine publish_autonomous_pool_artifacts writes synthetic bv256_* templates into synthetic_hypothesis_queue/
    # (never into grounded_smt_queue/, F-46) with explicit non-zero bvugt guards
    workdir = tmp_path / "work"
    shm_dir = tmp_path / "shm"
    engine = MovyOfflineEngine(workdir=str(workdir), shm_dir=str(shm_dir), search_paths=[], run_movy_campaigns=False)
    rep = engine.run_autonomous_non_triplet_cycle([], {})
    assert list((shm_dir / "grounded_smt_queue").glob("*.smt2")) == []
    bv256_files = list((shm_dir / "synthetic_hypothesis_queue").glob("bv256_*.smt2"))
    assert len(bv256_files) >= 9
    sample_bv = bv256_files[0].read_text(encoding="utf-8")
    assert ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]" in sample_bv
    assert "(assert (bvugt amount_in #x" in sample_bv
    assert rep["published_artifacts"]["objects_generated_count"] == 21


def test_pkg17_f38_f39_lockfree_kuzu_fastpath_supplemental_sources_and_worker_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-38 & F-39: Lock-free kuzu_l2_summary.json fastpath avoids 30s Kuzu subprocess; supplemental data/ + worker argv."""
    ipc_dir = tmp_path / "shm_ipc"
    ipc_dir.mkdir(parents=True)
    summary_path = ipc_dir / "kuzu_l2_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "kuzu_nodes": 512,
                "kuzu_edges": 1440,
                "w1_w10_total_hits": 42,
                "kuzu_schema_valid": True,
                "kuzu_index_complete": True,
            }
        ),
        encoding="utf-8",
    )

    # Create dummy SQLite + monkeypatch SHM_IPC so sync_movy_graphs_to_neo4j_and_kuzu hits lock-free fastpath
    import sqlite3

    db_file = tmp_path / "movy_analysis.sqlite3"
    with sqlite3.connect(str(db_file)) as conn:
        conn.execute("CREATE TABLE contract (id INT, name TEXT, relative_file_path TEXT)")
        conn.execute("CREATE TABLE function (id INT, name TEXT, args TEXT, relative_file_path TEXT)")
        conn.execute("CREATE TABLE function_call (lhs_id INT, rhs_id INT)")
        conn.execute("CREATE TABLE move_struct (id INT, contract_id INT, name TEXT, generic_params TEXT, fields TEXT)")
        conn.execute("CREATE TABLE contract_functions (contract_id INT, function_id INT)")
        conn.execute("INSERT INTO contract VALUES (1, 'pool', 'cetus/sources/pool.move')")
        conn.execute("INSERT INTO function VALUES (1, 'cetus::pool::flash_swap', '&mut Pool, u64', 'cetus/sources/pool.move')")
        conn.execute("INSERT INTO function_call VALUES (1, 1)")
        conn.execute("INSERT INTO move_struct VALUES (1, 1, 'Pool', '', 'reserve: u64')")
        conn.execute("INSERT INTO contract_functions VALUES (1, 1)")

    kuzu_dir = tmp_path / "data" / "memory" / "kuzu_db"
    kuzu_dir.mkdir(parents=True, exist_ok=True)
    (kuzu_dir / "data.kz").write_bytes(b"kuzu")
    monkeypatch.setattr(orchestrator, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(orchestrator, "KUZU_DIR", str(kuzu_dir))
    monkeypatch.setattr(orchestrator, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(orchestrator, "MOVY_ANALYSIS_SQLITE", str(db_file))
    monkeypatch.setattr(orchestrator, "SHADOW_UNIFIED_SQLITE", str(tmp_path / "missing.sqlite3"))

    def _fail_if_subproc_called(*_args, **_kwargs):
        raise AssertionError("Kuzu subprocess must NOT be spawned when lock-free kuzu_l2_summary.json is fresh!")

    monkeypatch.setattr(orchestrator, "_run_kuzu_isolated_subprocess", _fail_if_subproc_called)
    sync_res = orchestrator.sync_movy_graphs_to_neo4j_and_kuzu()
    assert sync_res["kuzu_synced"] is True
    assert sync_res["kuzu_stats"]["mode"] == "lockfree_kuzu_summary_fastpath"
    assert sync_res["kuzu_stats"]["kuzu_nodes"] == 512

    # F-39: Real repo supplemental corpus + streaming 373,740 reader
    supp = orchestrator.load_supplemental_corpus_and_mission_sources(workspace_dir=REPO_ROOT, max_eval_rows=32)
    assert supp["stats"]["verified_multi_combination_count"] >= 1
    assert supp["stats"]["synthesized_cross_protocol_count"] >= 1
    assert supp["stats"]["eval_373740_streamed_rows"] >= 32
    assert len(supp["top_eval_vectors"]) == 32

    # Also test SEED-COMB-*.json discovery with a temp data/seeds fixture
    fake_ws = tmp_path / "ws"
    (fake_ws / "data" / "seeds").mkdir(parents=True)
    (fake_ws / "data" / "seeds" / "SEED-COMB-001.json").write_text(
        json.dumps({"seed_id": "SEED-COMB-001", "target": "cetus_clmm"}),
        encoding="utf-8",
    )
    supp_seed = orchestrator.load_supplemental_corpus_and_mission_sources(workspace_dir=fake_ws, max_eval_rows=8)
    assert supp_seed["stats"]["seed_comb_count"] == 1
    assert "SEED:SEED-COMB-001" in supp_seed["hints_by_target"]["cetus_clmm"]

    # Worker launch argv attaches --extra-sources shadow_oracle_<target>.move and --pyth-vaa-prefix
    oracle_dir = ipc_dir / "oracles"
    oracle_dir.mkdir(parents=True)
    oracle_file = oracle_dir / "shadow_oracle_cetus_clmm.move"
    oracle_file.write_text("module shadow_oracle::shadow_oracle_cetus_clmm {}\n", encoding="utf-8")

    argv = orchestrator.build_worker_launch_argv(
        "cetus_clmm",
        "/usr/local/bin/movy sui fuzz --flash-wrapper cetus -r http://127.0.0.1:9005 -o /tmp/out --time-limit 86400",
        ipc_dir=str(ipc_dir),
    )
    assert "--extra-sources" in argv
    assert str(oracle_file) in argv

    # Without a real >=128-hex-char VAA, dummy 504e415501000000 must NOT be attached (F-47)
    monkeypatch.delenv("SHADOW_PYTH_VAA_HEX", raising=False)
    monkeypatch.delenv("PYTH_API_KEY", raising=False)
    argv_navi = orchestrator.build_worker_launch_argv(
        "navi_prime",
        "/usr/local/bin/movy sui fuzz --flash-wrapper navi --pyth-vaa-prefix 504e415501000000 -r http://127.0.0.1:9005 -o /tmp/out --time-limit 86400",
        ipc_dir=str(ipc_dir),
    )
    assert "--pyth-vaa-prefix" not in argv_navi
    assert "504e415501000000" not in argv_navi

    # With a real signed >=128-hex-char VAA, --pyth-vaa-prefix IS attached
    real_vaa = "504e415501000000" + ("ab" * 64)
    monkeypatch.setenv("SHADOW_PYTH_VAA_HEX", real_vaa)
    argv_navi_real = orchestrator.build_worker_launch_argv(
        "navi_prime",
        "/usr/local/bin/movy sui fuzz --flash-wrapper navi -r http://127.0.0.1:9005 -o /tmp/out --time-limit 86400",
        ipc_dir=str(ipc_dir),
    )
    assert "--pyth-vaa-prefix" in argv_navi_real
    assert real_vaa in argv_navi_real


def test_pkg17_inject_smt_witnesses_normalizes_checkpoint_and_filters_zero_dummies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression test for inject_smt_witnesses_into_ipc_and_queues (eff_checkpoint defined + zero-dummy filter)."""
    ipc_dir = tmp_path / "shm_ipc"
    runs_dir = tmp_path / "movy_runs"
    (runs_dir / "cetus_clmm" / "output_latest").mkdir(parents=True)
    ipc_dir.mkdir(parents=True)

    metrics_file = runs_dir / "solver_racing_metrics.json"
    metrics_file.write_text(
        json.dumps(
            {
                "total_races": 1,
                "recent_races": [
                    {
                        "target": "cetus_clmm",
                        "grounded": True,
                        "provenance": "BYTECODE_GROUNDED_SMT2",
                        "checkpoint": 341905794,
                        "predicate": "A1_SHLW_NONZERO",
                        "winner": "z3-4.11.2",
                        "z3": {"status": "SAT"},
                        "cvc5": {"status": "SAT"},
                        "witness_hex": ["#x" + ("0" * 64), "#x" + ("0" * 62) + "2a"],
                        "witness_u64": [0, 42],
                        "magic_numbers": ["0", "0x0", "#x" + ("0" * 64), "42", "0x2a"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    shm_wit_file = ipc_dir / "solver_witnesses.json"
    monkeypatch.setattr(orchestrator, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(orchestrator, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(orchestrator, "SOLVER_METRICS", str(metrics_file))
    monkeypatch.setattr(orchestrator, "SHM_WITNESSES", str(shm_wit_file))

    injected = orchestrator.inject_smt_witnesses_into_ipc_and_queues()
    assert injected == 1

    shm_data = json.loads(shm_wit_file.read_text(encoding="utf-8"))
    assert len(shm_data) == 1
    assert shm_data[0]["checkpoint"] == 341905794
    assert shm_data[0]["witness_hex"] == ["0x2a"]
    assert shm_data[0]["witness_u64"] == [42]
    assert shm_data[0]["magic_numbers"] == ["42", "0x2a"]

    sat_wit_file = runs_dir / "cetus_clmm" / "output_latest" / "solver_witnesses" / "sat_witness_0.json"
    assert sat_wit_file.is_file()
    sat_wit = json.loads(sat_wit_file.read_text(encoding="utf-8"))
    assert sat_wit["checkpoint"] == 341905794
    assert sat_wit["witness_hex"] == ["0x2a"]
    assert sat_wit["witness_u64"] == [42]
    assert sat_wit["magic_numbers"] == ["42", "0x2a"]


def test_pkg17_inject_smt_witnesses_rejects_mismatched_checkpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ipc_dir = tmp_path / "shm_ipc"
    runs_dir = tmp_path / "movy_runs"
    runs_dir.mkdir()
    metrics_file = runs_dir / "solver_racing_metrics.json"
    metrics_file.write_text(
        json.dumps({
            "total_races": 1,
            "recent_races": [{
                "target": "cetus_clmm",
                "grounded": True,
                "provenance": "BYTECODE_GROUNDED_SMT2",
                "checkpoint": 339738000,
                "z3": {"status": "SAT"},
                "witness_hex": ["0x2a"],
            }],
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(orchestrator, "SHM_IPC", str(ipc_dir))
    monkeypatch.setattr(orchestrator, "SOLVER_METRICS", str(metrics_file))
    monkeypatch.setattr(orchestrator, "SHM_WITNESSES", str(ipc_dir / "solver_witnesses.json"))
    assert orchestrator.inject_smt_witnesses_into_ipc_and_queues() == 0

