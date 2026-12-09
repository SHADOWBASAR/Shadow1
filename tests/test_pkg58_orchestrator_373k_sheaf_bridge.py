"""PKG-58 (Stufe 12 / Slot 12B) tests for live 373k Multi-Tier + Hebbian-Sheaf-Leontief orchestrator bridge."""

from __future__ import annotations

import inspect
import json
import math
import os
from pathlib import Path
from unittest import mock

import pytest

import scripts.movy_dual_solver_sync_orchestrator as orch
from scripts.ops.install_and_sync_sui_protocols import CANONICAL_17_SUI_PROTOCOLS


RUST_SHEAF_HOTSPOT_FIELDS = {
    "source_module",
    "target_module",
    "interface_kind",
    "tension_score",
    "adjoint_sensitivity",
    "recommended_defect_classes",
}

CANONICAL_INTERFACE_KINDS = {
    "Decimals",
    "FlashLoan-Receipt",
    "Oracle-Timestamp",
    "Version-Skew",
}


def test_publish_sheaf_hotspots_rust_schema_and_five_leontief_guards(tmp_path: Path) -> None:
    """`sheaf_tension_hotspots.json` must match Rust `Vec<SheafTensionHotspot>` and satisfy all 5 Leontief guards."""
    ipc_dir = tmp_path / "shadow_ipc"
    result = orch.publish_sheaf_hotspots_and_373k_batch(
        ipc_dir=ipc_dir,
        active_targets=["cetus_clmm", "navi_prime", "scallop_protocol"],
        batch_size=9,
    )

    assert result["ok"] is True
    assert result["leontief_guards_verified"] is True
    assert result["t1_spectral_radius"] < 1.0 - 1e-10
    assert result["t1_condition_bound"] <= 1e12
    assert result["t1_primal_rel_l1"] <= 1e-9
    assert result["t1_primal_rel_linf"] <= 1e-9
    # UNPROVEN default must yield 0 Hebbian plasticity
    assert result["hebbian_effective_g"] == 0.0

    hotspots_path = ipc_dir / "sheaf_tension_hotspots.json"
    assert hotspots_path.is_file()
    hotspots = json.loads(hotspots_path.read_text(encoding="utf-8"))
    assert isinstance(hotspots, list)
    assert len(hotspots) >= 4

    seen_interfaces = set()
    for item in hotspots:
        assert set(item.keys()) == RUST_SHEAF_HOTSPOT_FIELDS
        assert isinstance(item["source_module"], str) and item["source_module"]
        assert isinstance(item["target_module"], str) and item["target_module"]
        assert item["interface_kind"] in CANONICAL_INTERFACE_KINDS
        seen_interfaces.add(item["interface_kind"])
        assert isinstance(item["tension_score"], (int, float))
        assert math.isfinite(item["tension_score"]) and item["tension_score"] >= 0.0
        assert isinstance(item["adjoint_sensitivity"], (int, float))
        assert math.isfinite(item["adjoint_sensitivity"]) and item["adjoint_sensitivity"] >= 0.0
        assert isinstance(item["recommended_defect_classes"], list)
        assert len(item["recommended_defect_classes"]) >= 2
        assert all(isinstance(dc, str) and dc for dc in item["recommended_defect_classes"])

    # All 4 canonical Rust interface kinds should be exercised by the causal mesh + Kuzu W-Index
    assert seen_interfaces == CANONICAL_INTERFACE_KINDS


def test_multitier_373k_batch_excludes_falsified_recombinations_from_file_and_arg(tmp_path: Path) -> None:
    """Slugs in `<ipc_dir>/falsified_recombinations.json` and `falsified_slugs` arg must never be emitted."""
    ipc_dir = tmp_path / "ipc_falsified"
    first = orch.publish_sheaf_hotspots_and_373k_batch(ipc_dir=ipc_dir, batch_size=9)
    batch1 = json.loads(Path(first["batch_path"]).read_text(encoding="utf-8"))
    assert batch1["schema_version"] == "pkg58-373k-batch-v1"
    assert batch1["leontief_guards_verified"] is True
    assert batch1["ucb_positive_reward_allowed"] is False
    assert len(batch1["candidates"]) == 9

    # Verify T1 -> T2 -> T3 monotonic tier ordering
    tier_rank = {
        "T1_SAME_CHANNEL": 0,
        "T2_CROSS_CHANNEL": 1,
        "T3_CROSS_PROTOCOL_FLASH_PTB": 2,
    }
    ranks = [tier_rank[c["tier"]] for c in batch1["candidates"]]
    assert ranks == sorted(ranks)

    # Mark first 3 slugs in falsified_recombinations.json and 2 more via falsified_slugs argument
    file_falsified = [c["recombination_slug"] for c in batch1["candidates"][:3]]
    arg_falsified = [c["recombination_slug"] for c in batch1["candidates"][3:5]]
    (ipc_dir / "falsified_recombinations.json").write_text(
        json.dumps([
            file_falsified[0],
            {"recombination_slug": file_falsified[1], "status": "FALSIFIED"},
            {"slug": file_falsified[2]},
        ]),
        encoding="utf-8",
    )

    second = orch.publish_sheaf_hotspots_and_373k_batch(
        ipc_dir=ipc_dir,
        falsified_slugs=arg_falsified,
        batch_size=9,
    )
    batch2 = json.loads(Path(second["batch_path"]).read_text(encoding="utf-8"))
    emitted_slugs = {c["recombination_slug"].lower() for c in batch2["candidates"]}
    forbidden = {s.lower() for s in (*file_falsified, *arg_falsified)}

    assert second["excluded_falsified_count"] == len(forbidden)
    assert emitted_slugs.isdisjoint(forbidden)
    assert len(batch2["candidates"]) == 9


def test_live_stagnation_from_strategy_pivots_steers_coupling(tmp_path: Path) -> None:
    """Stagnant `strategy_pivots.jsonl` entries trigger stagnation steering while keeping g=0 on UNPROVEN."""
    ipc_dir = tmp_path / "ipc_stagnant"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    (ipc_dir / "strategy_pivots.jsonl").write_text(
        json.dumps({"target": "cetus_clmm", "abort_rate": 0.98, "zero_crash_cycles": 3, "stagnant": True}) + "\n",
        encoding="utf-8",
    )

    res = orch.publish_sheaf_hotspots_and_373k_batch(
        ipc_dir=ipc_dir,
        evidence_status="UNPROVEN",
        modulatory_signal_g=0.9,
        batch_size=6,
    )
    assert res["stagnation_detected"] is True
    assert res["hebbian_effective_g"] == 0.0
    assert res["leontief_guards_verified"] is True


def test_atomic_write_and_sonar_safe_ipc_dir_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No hardcoded /tmp or /dev/shm default params; IPC dir resolved via SHADOW_IPC_DIR and written atomically."""
    for fn in (orch.publish_sheaf_hotspots_and_373k_batch, orch._validate_ipc_dir):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            if isinstance(param.default, str):
                assert "/tmp" not in param.default
                assert "/dev/shm" not in param.default

    # Path traversal and invalid inputs must be blocked
    with pytest.raises(ValueError):
        orch._validate_ipc_dir(str(tmp_path / ".." / "escape"))
    with pytest.raises(ValueError):
        orch._validate_ipc_dir("")
    with pytest.raises(ValueError):
        orch._resolve_ipc_child_path(tmp_path, "../escape.json")

    # Resolve via SHADOW_IPC_DIR env var and verify os.replace is invoked atomically
    env_ipc = tmp_path / "env_ipc"
    monkeypatch.setenv("SHADOW_IPC_DIR", str(env_ipc))
    real_replace = os.replace
    replaced_targets: list[str] = []

    def tracking_replace(src, dst):
        replaced_targets.append(Path(dst).name)
        return real_replace(src, dst)

    with mock.patch("scripts.movy_dual_solver_sync_orchestrator.os.replace", side_effect=tracking_replace):
        res = orch.publish_sheaf_hotspots_and_373k_batch(batch_size=6)

    assert Path(res["ipc_dir"]).resolve() == env_ipc.resolve()
    assert "sheaf_tension_hotspots.json" in replaced_targets
    assert "multitier_373k_active_batch.json" in replaced_targets
    # Ensure no leftover temporary files remain in ipc_dir
    leftover = sorted(p.name for p in env_ipc.iterdir())
    assert leftover == ["multitier_373k_active_batch.json", "sheaf_tension_hotspots.json"]


def test_verified_onchains_contains_all_17_canonical_sui_protocols() -> None:
    """All 17 canonical Sui protocol mainnet & upgraded package IDs must be present in VERIFIED_ONCHAINS."""
    onchains_set = {pkg.lower() for pkg in orch.VERIFIED_ONCHAINS}
    missing: list[tuple[str, str]] = []
    for slug, meta in CANONICAL_17_SUI_PROTOCOLS.items():
        for field in ("mainnet_package_id", "upgraded_package_id"):
            pkg_id = str(meta.get(field) or "").strip().lower()
            if pkg_id and pkg_id not in onchains_set:
                missing.append((slug, pkg_id))
    assert missing == [], f"Missing canonical 17-protocol package IDs in VERIFIED_ONCHAINS: {missing}"
    # Core Sui stdlib/framework (0x1/0x2/0x3) are loaded via std_abi and excluded from VERIFIED_ONCHAINS
    # (PKG-78B) so Movy does not fuzz object_bag/kiosk/table_queue utility modules; Cetus/DeepBook remain preserved.
    assert {"0x1", "0x2", "0x3"}.isdisjoint(onchains_set)
    assert "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb" in onchains_set
    assert len(orch.VERIFIED_ONCHAINS) >= 37


def test_run_single_pass_invokes_sheaf_373k_bridge() -> None:
    """Main sync loop `run_single_pass` must invoke `publish_sheaf_hotspots_and_373k_batch`."""
    src = inspect.getsource(orch.run_single_pass)
    assert "publish_sheaf_hotspots_and_373k_batch" in src
