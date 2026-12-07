"""PKG-92 regression tests: UCB combination feedback -> 30-class adaptive Leontief coupling."""

from __future__ import annotations

import json
from pathlib import Path

from edge_memory.sync_unified_multi_graph import (
    PROTOCOLS_17,
    _collect_adaptive_30class_protocol_coupling,
)


def _proto_index_map() -> dict[str, int]:
    return {pname.lower(): idx for idx, (_pid, pname, _addr, _tier, _cross) in enumerate(PROTOCOLS_17)}


def test_pkg92_ucb_combination_feedback_feeds_30class_leontief_and_blocks_calibration(tmp_path: Path) -> None:
    safe_mem = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    safe_mem.mkdir()
    ipc_dir.mkdir()
    idx_by_proto = _proto_index_map()

    baseline = _collect_adaptive_30class_protocol_coupling(safe_mem, ipc_dir, idx_by_proto, [], [])
    assert baseline["source_counts"]["ucb_combo_supports"] == 0
    assert baseline["source_counts"]["ucb_combo_refutes"] == 0

    # Write mixed UCB combination feedback records:
    # 1. Grounded CLASS2_COVERAGE support on cetus_clmm A1+B1 -> MUST feed in
    # 2. Grounded CLASS3_REFUTED refutation on deepbook C1 -> MUST feed in as refute
    # 3. CALIBRATION_ONLY record -> MUST be rejected (0 effect)
    # 4. TechnicalErrorOrTimeout / UNPROVEN record -> MUST be rejected (0 effect)
    fb_path = ipc_dir / "combination_feedback_delta.jsonl"
    records = [
        {
            "run_id": "RUN-0001",
            "protocol": "cetus_clmm",
            "module_fn": "pool::swap",
            "defect_triple_id": "A1_B1_F1",
            "strategy_arm": "Movy_Fuzzer",
            "reward_class": "CLASS2_COVERAGE",
            "is_support": True,
            "weight": 0.25,
            "verified_delta": 0.20,
            "calibration_only": False,
        },
        {
            "run_id": "RUN-0002",
            "protocol": "deepbook_v3",
            "module_fn": "pool::place_limit_order",
            "defect_triple_id": "C1_D2",
            "strategy_arm": "Sui_Move_Prover",
            "reward_class": "CLASS3_REFUTED",
            "is_support": False,
            "weight": 0.30,
            "verified_delta": 0.30,
            "calibration_only": False,
        },
        {
            "run_id": "RUN-CAL-0003",
            "protocol": "cetus_clmm",
            "module_fn": "math::checked_shlw",
            "defect_triple_id": "A1_F1",
            "strategy_arm": "Movy_Fuzzer",
            "reward_class": "CLASS4_CONFIRMED",
            "is_support": True,
            "weight": 0.90,
            "verified_delta": 1.0,
            "calibration_only": True,
        },
        {
            "run_id": "RUN-TIMEOUT-0004",
            "protocol": "navi_prime",
            "module_fn": "lending::borrow",
            "defect_triple_id": "E1_F1",
            "strategy_arm": "Skry_Datalog_CPG",
            "reward_class": "TIMEOUT",
            "is_support": True,
            "weight": 0.50,
            "verified_delta": 0.0,
            "calibration_only": False,
        },
    ]
    fb_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    after = _collect_adaptive_30class_protocol_coupling(safe_mem, ipc_dir, idx_by_proto, [], [])
    assert after["source_counts"]["ucb_combo_supports"] == 1
    assert after["source_counts"]["ucb_combo_refutes"] == 1
    assert after["total_supports_events"] == baseline["total_supports_events"] + 1
    assert after["total_refutes_events"] == baseline["total_refutes_events"] + 1
    cetus_idx = idx_by_proto["cetus_clmm"]
    assert after["proto_supports"][cetus_idx] > baseline["proto_supports"][cetus_idx]
    deepbook_idx = idx_by_proto["deepbook_v3"]
    assert after["proto_refutes"][deepbook_idx] > baseline["proto_refutes"][deepbook_idx]
