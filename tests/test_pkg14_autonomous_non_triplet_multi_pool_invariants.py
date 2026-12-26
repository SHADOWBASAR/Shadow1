"""PKG-14 regression tests: Autonomous Non-Triplet Invariant & Multi-Pool PTB Synthesis,
5 Knowledge Stores (codewissen_static_map.py + 101 domain patterns), PUMA MeTTa validation,
TreeTracer feedback loop, `--extra-sources` Move Oracles, `movy_control_<target>.json`, and Grounded `.smt2`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.puma_symbolic_engine import PumaSymbolicEngine
from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine
from src.sui_audit_workflow.combinatorics_engine import (
    BelobogMoveCombinatoricsEngine,
    CANONICAL_ACTIVE_POOL_TARGETS,
    synthesize_adaptive_non_triplet_missions,
    synthesize_bytecode_grounded_smt2,
)
from src.sui_audit_workflow.memory_graph import CogneePropertyGraph, SophiaEpisodicMemory


ALL_9_POOLS = (
    "cetus_clmm",
    "navi_prime",
    "suilend",
    "scallop_protocol",
    "x_oracle",
    "deepbook",
    "turbos_bucket_aftermath",
    "w9_clmm_hydrated",
    "w10_orderbook_hydrated",
)


def test_pkg14_adaptive_non_triplet_synthesis_all_9_pools_and_dynamic_k_couplings() -> None:
    """Task 1: synthesize_adaptive_non_triplet_missions supports K in {1, 2, 3, 4} without rigid 3-triplet constraints."""
    assert CANONICAL_ACTIVE_POOL_TARGETS == ALL_9_POOLS

    kuzu_l2_hints = {
        "W2_VERSION_SKEW": {
            "hit_count": 1,
            "hits": [["navi_prime::storage::borrow", "scallop_protocol", "navi_prime", "Storage"]],
        },
        "W4_LAG_WINDOW_BREAKER": {
            "hit_count": 1,
            "hits": [["x_oracle::x_oracle::confirm_price_update_request", "pyth_feed", "90000"]],
        },
        "auto_combos": [
            {
                "combo_id": "COMBO-NEO4J-CUSTOM-K3-ZERO-DAY",
                "protocols": ["x_oracle", "navi_prime", "suilend"],
                "edge_types": ["reads_feed", "writes_shared"],
                "ptb_commands": [
                    "x_oracle::x_oracle::confirm_price_update_request",
                    "navi_prime::lending::liquidation_call",
                    "suilend::lending_market::liquidate",
                ],
                "title": "X-Oracle Drift -> Navi Prime -> Suilend Cascade Liquidation",
            }
        ],
    }
    cpg_taint_flows = [
        {
            "target": "cetus_clmm",
            "source": "Param(amount)",
            "sink": "SharedObjectWrite(Pool)",
        },
        {
            "kind": "treetrace",
            "target": "navi_prime",
            "function": "lending::liquidation_call",
            "branch_pc": 42,
            "magic_number": "3500",
        },
    ]

    result = synthesize_adaptive_non_triplet_missions(
        targets=list(ALL_9_POOLS),
        kuzu_l2_hints=kuzu_l2_hints,
        cpg_taint_flows=cpg_taint_flows,
        domain_patterns=[
            {
                "pattern_code": "DOM-CETUS-SHLW-001",
                "entry_protocol": "Cetus",
                "module_name": "clmm_math",
                "title": "Cetus checked_shlw overflow",
            }
        ],
        knowledge_map={"stores_loaded": ["codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen"]},
    )

    assert result["non_triplet_mode"] is True
    assert result["triplet_constraint_removed"] is True
    assert set(result["supported_k_arities"]) >= {1, 2, 3, 4}

    # Verify (a) Single-Target / Pool-specific invariants for all 9 pools
    for pool in ALL_9_POOLS:
        assert pool in result["single_target_invariants"]
        assert pool in result["by_target"]
        invs = result["single_target_invariants"][pool]
        assert len(invs) >= 2, f"Expected >=2 pool-specific invariants for {pool}"
        bundle = result["by_target"][pool]
        assert len(bundle["kuzu_hints"]) >= 3
        assert len(bundle["ptb_commands"]) >= 3
        assert "module shadow_oracle::shadow_oracle_" in bundle["move_oracle_source"]

    # Verify specific invariant categories across the 9 pools
    all_categories = {
        inv["category"]
        for invs in result["single_target_invariants"].values()
        for inv in invs
    }
    assert "reserve_share_conservation" in all_categories
    assert "rounding_precision_asymmetry" in all_categories
    assert "liquidation_threshold_bypass" in all_categories
    assert "oracle_staleness_confidence_drift" in all_categories
    assert "capability_version_skew_w2" in all_categories
    assert "hot_potato_flash_repayment" in all_categories
    assert "dynamic_field_key_isolation_w9" in all_categories
    assert "object_wrapping_provenance_w10" in all_categories

    # Verify (b) Dynamic K-Protocol Couplings (K=2, K=3, K=4)
    two_pool_ids = {c["combo_id"] for c in result["two_pool_couplings"]}
    assert "COMBO-K2-XORACLE-NAVI_PRIME-LIQ" in two_pool_ids
    assert "COMBO-K2-XORACLE-SUILEND-LIQ" in two_pool_ids
    assert "COMBO-K2-FLASH-DEEPBOOK-SCALLOP_PROTOCOL" in two_pool_ids
    assert "COMBO-K2-FLASH-CETUS_CLMM-SUILEND" in two_pool_ids
    assert any("COMBO-K2-UPGRADE-W2-" in cid for cid in two_pool_ids)

    n_pool_ids = {c["combo_id"] for c in result["n_pool_dynamic_couplings"]}
    assert "COMBO-K3-DEEPBOOK-SCALLOP-SUILEND-COLLATERAL" in n_pool_ids
    assert "COMBO-K3-CETUS-XORACLE-NAVI-LIQUIDATION" in n_pool_ids
    assert "COMBO-K4-DEEPBOOK-CETUS-XORACLE-SUILEND" in n_pool_ids
    assert "COMBO-NEO4J-CUSTOM-K3-ZERO-DAY" in n_pool_ids

    # Also verify instance method on BelobogMoveCombinatoricsEngine
    mem = SophiaEpisodicMemory(db_path=":memory:")
    graph = CogneePropertyGraph(mem)
    comb_engine = BelobogMoveCombinatoricsEngine(mem, graph)
    inst_res = comb_engine.synthesize_adaptive_non_triplet_missions(targets=["navi_prime", "x_oracle"])
    assert inst_res["non_triplet_mode"] is True
    assert "navi_prime" in inst_res["by_target"]
    assert "x_oracle" in inst_res["by_target"]


def test_pkg14_five_knowledge_stores_101_domain_patterns_and_puma_metta_validation(tmp_path: Path) -> None:
    """Task 2(a) & 2(b): Load all 5 knowledge stores (via map_codewissen) + 101 domain patterns + PUMA MeTTa rule check."""
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        shm_dir=str(tmp_path / "shm"),
        search_paths=[],
        run_movy_campaigns=False,
    )

    km = engine.load_five_knowledge_stores_and_domain_patterns()
    assert set(km["stores_loaded"]) == {
        "codewissen",
        "dokuwissen",
        "graphwissen",
        "laufzeitwissen",
        "verifikationswissen",
    }
    assert km["codewissen_projection"]["modules_count"] > 0
    assert km["codewissen_projection"]["functions_count"] > 0
    assert km["codewissen_projection"]["edges_count"] > 0
    assert km["domain_patterns_count"] == 101
    assert len(km["domain_patterns"]) == 101
    assert len(km["verifikationswissen_invariants"]) >= 12
    assert len(km["laufzeitwissen_telemetry"]) >= 1

    # Synthesize and run PUMA MeTTa validation
    synthesis = synthesize_adaptive_non_triplet_missions(
        targets=list(ALL_9_POOLS),
        domain_patterns=km["domain_patterns"],
        knowledge_map=km,
    )
    puma_summary = engine.validate_invariants_with_puma(synthesis)
    assert puma_summary["total_checked"] >= 18
    assert puma_summary["total_approved"] == puma_summary["total_checked"]
    assert puma_summary["total_rejected"] == 0
    assert "is-hot-potato" in puma_summary["loaded_metta_rules"]
    assert "validate-hot-potato-consumption" in puma_summary["loaded_metta_rules"]

    # Verify PUMA deterministically rejects an unconsumed Hot-Potato candidate
    puma = PumaSymbolicEngine()
    bad_candidate = {
        "invariant_id": "INV-BAD-HOT-POTATO-LEAK",
        "structs": [{"name": "UnconsumedFlashReceipt", "abilities": []}],
        "ptb_commands": [
            {
                "command_index": 0,
                "command_type": "MoveCall",
                "target_module": "pool",
                "target_function": "flash_loan",
                "arguments": ["1000"],
                "produces_output": ["UnconsumedFlashReceipt"],
            }
        ],
    }
    bad_verdicts = puma.validate_candidate_invariants([bad_candidate])
    assert len(bad_verdicts) == 1
    assert bad_verdicts[0].is_valid is False
    assert "validate-hot-potato-consumption" in bad_verdicts[0].matched_rules
    assert bad_verdicts[0].rejection_reason is not None


def test_pkg14_live_cycle_generates_extra_source_oracles_movy_control_and_grounded_smt2_for_all_pools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task 2(c) & Task 3: Full cycle invokes CPG + TreeTracer feedback and writes Move Oracles, movy_control_<target>.json, and Grounded .smt2 for all 9 pools."""
    # The production default reserves 20 GiB for full-corpus CPG ingestion.
    # This one-package fixture keeps the same fail-closed filesystem probe,
    # but declares the bounded workload budget instead of depending on the
    # amount of free space on a particular CI runner.
    import scripts.shadow_movy_l0_l9_engine as l0l9_module

    monkeypatch.setattr(l0l9_module, "KUZU_CPG_MIN_FREE_BYTES", 64 * 1024 * 1024)

    workdir = tmp_path / "movy_engine"
    shm_dir = tmp_path / "shadow_ipc"
    shm_dir.mkdir(parents=True, exist_ok=True)

    # Write a runtime TreeTracer feedback file `/dev/shm/shadow_ipc/treetrace_navi_prime.json`
    treetrace_file = shm_dir / "treetrace_navi_prime.json"
    treetrace_file.write_text(
        json.dumps({
            "target": "navi_prime",
            "branches": [
                {
                    "target": "navi_prime",
                    "function": "lending::liquidation_call",
                    "branch_pc": 77,
                    "abort_code": 914006,
                    "magic_number": "8500",
                    "taken": True,
                }
            ],
        }),
        encoding="utf-8",
    )

    # Track invocation of KuzuCpgEngine.populate_ast_cfg_cpg_from_sources
    cpg_calls: list[dict[str, object]] = []
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    orig_method = getattr(KuzuCpgEngine, "populate_ast_cfg_cpg_from_sources", None)

    def _spy_populate_ast_cfg_cpg_from_sources(self, package_dirs, movy_analysis_json=None, treetrace_json=None):
        cpg_calls.append({
            "package_dirs": list(package_dirs),
            "treetrace_count": len(treetrace_json or []),
        })
        if callable(orig_method):
            return orig_method(
                self,
                package_dirs,
                movy_analysis_json=movy_analysis_json,
                treetrace_json=treetrace_json,
            )
        return {
            "rel_edges_written": 6,
            "taint_flows": [
                {"target": "navi_prime", "source": "Param(repay_amount)", "sink": "SharedObjectWrite(Storage)"}
            ],
        }

    monkeypatch.setattr(
        KuzuCpgEngine,
        "populate_ast_cfg_cpg_from_sources",
        _spy_populate_ast_cfg_cpg_from_sources,
        raising=False,
    )

    # Create a small Move package in targets_root so L0-L9 executes its full delta build path
    targets_root = tmp_path / "move_targets"
    pkg_dir = targets_root / "navi_prime" / "sources"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (targets_root / "navi_prime" / "Move.toml").write_text('[package]\nname = "navi_prime"\n', encoding="utf-8")
    (pkg_dir / "lending.move").write_text(
        """
        module navi_prime::lending {
            public struct Storage has key {
                id: UID,
                reserve: u64,
            }
            public fun liquidation_call(storage: &mut Storage, price_feed: &PriceFeed, amount: u64): u64 {
                let price = pyth::get_price(price_feed);
                let seized = (price / 1000000) * amount;
                storage.reserve = storage.reserve + seized;
                seized
            }
        }
        """,
        encoding="utf-8",
    )

    engine = MovyOfflineEngine(
        workdir=str(workdir),
        shm_dir=str(shm_dir),
        search_paths=[str(targets_root)],
        run_movy_campaigns=False,
    )

    report = engine.execute_full_cycle()
    assert "autonomous_non_triplet" in report
    auto_rep = report["autonomous_non_triplet"]
    assert auto_rep["non_triplet_mode"] is True
    assert auto_rep["domain_patterns_count"] == 101
    assert auto_rep["treetrace_feedback_count"] >= 1
    assert auto_rep["kuzu_cpg_sync"]["method_available"] is True
    assert auto_rep["kuzu_cpg_sync"]["populated"] is True
    assert len(cpg_calls) == 1
    assert cpg_calls[0]["treetrace_count"] == 1

    # Verify all 9 pools have:
    # 1. `/dev/shm/shadow_ipc/oracles/shadow_oracle_<target>.move`
    # 2. `/dev/shm/shadow_ipc/movy_control_<target>.json` with `kuzu_hints`, `ptb_commands`, `auto_combos`
    # 3. `/dev/shm/shadow_ipc/synthetic_hypothesis_queue/<target>__*.smt2` with `;; [SYNTHETIC_HYPOTHESIS_TEMPLATE]`
    #    (while `grounded_smt_queue/` stays clean of synthetic templates per F-46)
    oracles_dir = shm_dir / "oracles"
    smt_dir = shm_dir / "synthetic_hypothesis_queue"
    assert list((shm_dir / "grounded_smt_queue").glob("*.smt2")) == []

    for pool in ALL_9_POOLS:
        oracle_file = oracles_dir / f"shadow_oracle_{pool}.move"
        assert oracle_file.is_file(), f"Missing Move oracle for {pool}"
        oracle_text = oracle_file.read_text(encoding="utf-8")
        assert f"module shadow_oracle::shadow_oracle_{pool}" in oracle_text
        assert "verify_reserve_and_hot_potato_conservation" in oracle_text
        assert "verify_oracle_and_version_guards" in oracle_text

        ctrl_file = shm_dir / f"movy_control_{pool}.json"
        assert ctrl_file.is_file(), f"Missing movy_control_{pool}.json"
        ctrl = json.loads(ctrl_file.read_text(encoding="utf-8"))
        assert ctrl["schema_version"] == "shadow-movy-ipc-v1"
        assert ctrl["non_triplet_mode"] is True
        assert ctrl["target_name"] == pool
        assert isinstance(ctrl["kuzu_hints"], list) and len(ctrl["kuzu_hints"]) >= 3
        assert isinstance(ctrl["ptb_commands"], list) and len(ctrl["ptb_commands"]) >= 3
        assert isinstance(ctrl["auto_combos"], list) and len(ctrl["auto_combos"]) >= 1
        assert isinstance(ctrl["invariants"], list) and len(ctrl["invariants"]) >= 2
        assert Path(ctrl["extra_oracle_source"]).is_file()

        pool_smts = list(smt_dir.glob(f"{pool}__*.smt2"))
        assert len(pool_smts) >= 2, f"Expected >=2 synthetic hypothesis .smt2 files for {pool}"
        for smt_path in pool_smts:
            smt_content = smt_path.read_text(encoding="utf-8")
            assert ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]" in smt_content
            assert ";; [BYTECODE_GROUNDED_SMT2]" not in smt_content
            assert "(= post_balance " in smt_content
            assert "(= post_val " in smt_content
            assert "(= fee_charged " in smt_content
            assert "(define-fun " in smt_content
            assert "(check-sat)" in smt_content
            assert "(get-model)" in smt_content
            assert "[UNGROUNDED_FREE_VAR_TEMPLATE]" not in smt_content
            assert "[MODEL_SPEC_TEMPLATE]" not in smt_content

    # Verify TreeTracer feedback was coupled back into navi_prime's movy_control_navi_prime.json
    navi_ctrl = json.loads((shm_dir / "movy_control_navi_prime.json").read_text(encoding="utf-8"))
    assert any("treetrace_branch:lending::liquidation_call@pc=77" in h for h in navi_ctrl["kuzu_hints"])
    assert "8500" in navi_ctrl["magic_numbers"]
