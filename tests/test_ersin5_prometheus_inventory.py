"""ERSIN5 live-inventory regression for the isolated Prometheus Movy reader."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.monitoring import shadow_prometheus_exporter as exporter


STALE_12_TARGETS = [
    "cetus_clmm",
    "navi_prime",
    "deepbook",
    "scallop_protocol",
    "suilend",
    "x_oracle",
    "sui_x_oracle_rules",
    "turbos_bucket_aftermath",
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
    "w9_clmm_hydrated",
    "w10_orderbook_hydrated",
]

# VM1 movy_sync_orchestrator_status.json, 2026-12-31T17:54:25Z.
# Values are the confirmed eval/execution snapshot; no abort count is inferred.
CONFIRMED_LIVE_EXECUTIONS = {
    "triplet4_haedal_volo_nemo_typus": 46499,
    "x_oracle": 533075,
    "haedal": 183621,
    "flowx": 11454,
    "volo": 1274156,
    "wormhole_bridge": 251061,
    "nemo": 219702,
    "typus": 1242289,
}


def _live_fixture(tmp_path: Path):
    runs_dir = tmp_path / "movy_runs"
    processes = {
        "_node_role": "gcp_primary_multirole",
        "_vm1_fleet": {
            "fuzz_active_targets": list(CONFIRMED_LIVE_EXECUTIONS),
            "rotation_meta": {"active_targets": list(CONFIRMED_LIVE_EXECUTIONS)},
        },
        # A process-name/status claim alone must never produce liveness.
        "navi_prime": {"status": "RUNNING", "pid": 9001},
        "real_dual_solver_smt_racer": {"status": "RUNNING", "pid": 9002},
        "analysis_call_graph": {"status": "ONESHOT_COOLDOWN"},
    }
    snapshot = {}
    for index, (target, executions) in enumerate(CONFIRMED_LIVE_EXECUTIONS.items(), 1):
        output_dir = runs_dir / target / "output_latest"
        output_dir.mkdir(parents=True)
        (output_dir / "eval.json").write_text(
            json.dumps({
                "executions_total": executions,
                "instructions_sum": executions * 2,
                "coverage_hits": index,
                "abort_seeds": 0,
            }),
            encoding="utf-8",
        )
        processes[target] = {"status": "RUNNING", "pid": 1000 + index}
        snapshot[1000 + index] = str(output_dir)

    # A real measured zero remains distinct from a missing execution value and
    # from the independent abort counter.
    bucket_out = runs_dir / "bucket" / "output_latest"
    bucket_out.mkdir(parents=True)
    (bucket_out / "eval.json").write_text(
        json.dumps({"executions_total": 0, "abort_seeds": 23}),
        encoding="utf-8",
    )

    status_path = runs_dir / "movy_sync_orchestrator_status.json"
    status_path.write_text(
        json.dumps({"node_role": "gcp_primary_multirole", "processes": processes}),
        encoding="utf-8",
    )
    return runs_dir, status_path, snapshot


def test_inventory_is_deterministic_union_of_live_and_canonical_targets(tmp_path: Path) -> None:
    runs_dir, status_path, snapshot = _live_fixture(tmp_path)

    inventory = exporter.resolve_movy_target_inventory(
        runs_dir=str(runs_dir),
        status_path=str(status_path),
        snapshot=snapshot,
    )

    assert inventory == sorted(set(inventory))
    assert set(STALE_12_TARGETS) <= set(inventory)
    assert set(CONFIRMED_LIVE_EXECUTIONS) <= set(inventory)
    assert set(exporter.CANONICAL_PROTOCOLS_17) <= set(inventory)
    assert set(exporter.CANONICAL_TRIPLET_TARGETS) <= set(inventory)
    assert "real_dual_solver_smt_racer" not in inventory
    assert "analysis_call_graph" not in inventory


def test_exporter_registry_matches_orchestrator_canonical_registry() -> None:
    assert list(exporter.MOVY_TARGETS) == STALE_12_TARGETS
    assert list(exporter.CANONICAL_PROTOCOLS_17) == list(
        orchestrator.CANONICAL_17_MOVY_PROTOCOLS
    )
    assert list(exporter.CANONICAL_TRIPLET_TARGETS) == list(
        orchestrator.CROSS_PROTOCOL_TRIPLET_SPECS
    )


def test_isolated_one_shot_reads_every_live_family_without_fake_success(
    tmp_path: Path,
    monkeypatch,
) -> None:
    runs_dir, status_path, snapshot = _live_fixture(tmp_path)
    monkeypatch.setattr(exporter, "MOVY_DIR", str(runs_dir))

    text = exporter._join_prometheus_lines(
        exporter.get_movy_metrics_lines(
            snapshot=snapshot,
            status_path=str(status_path),
        )
    )

    assert "shadow_movy_process_probe_up 1\n" in text
    assert "shadow_movy_active_processes 8\n" in text
    for target, executions in CONFIRMED_LIVE_EXECUTIONS.items():
        assert f'shadow_movy_status{{target="{target}"}} 1\n' in text
        assert f'shadow_movy_executions_present{{target="{target}"}} 1\n' in text
        assert f'shadow_movy_executions_total{{target="{target}"}} {executions}\n' in text
        assert f'movy_fuzz_executions_total{{target="{target}"}} {executions}\n' in text

    # Status JSON says RUNNING, but no exact native output path exists here.
    assert 'shadow_movy_status{target="navi_prime"} 0\n' in text
    assert 'shadow_movy_executions_present{target="navi_prime"} 0\n' in text
    assert 'shadow_movy_executions_total{target="navi_prime"}' not in text
    assert 'movy_fuzz_executions_total{target="navi_prime"}' not in text

    assert 'shadow_movy_status{target="bucket"} 0\n' in text
    assert 'shadow_movy_executions_present{target="bucket"} 1\n' in text
    assert 'shadow_movy_executions_total{target="bucket"} 0\n' in text
    assert 'shadow_movy_abort_seeds_total{target="bucket"} 23\n' in text
    assert " NaN\n" not in text


def test_unavailable_proc_probe_is_unknown_not_down_or_zero(
    tmp_path: Path,
    monkeypatch,
) -> None:
    runs_dir, status_path, _snapshot = _live_fixture(tmp_path)
    monkeypatch.setattr(exporter, "MOVY_DIR", str(runs_dir))

    text = exporter._join_prometheus_lines(
        exporter.get_movy_metrics_lines(snapshot=None, status_path=str(status_path))
    )

    assert "shadow_movy_process_probe_up 0\n" in text
    assert 'shadow_movy_status{target="typus"}' not in text
    assert "\nshadow_movy_active_processes " not in f"\n{text}"
    # Missing liveness does not erase independently measured eval evidence.
    assert 'shadow_movy_executions_total{target="typus"} 1242289\n' in text


def test_only_exact_output_latest_is_associated_with_a_live_target(
    tmp_path: Path,
    monkeypatch,
) -> None:
    runs_dir = tmp_path / "movy_runs"
    custom_out = runs_dir / "cetus_clmm" / "custom_output"
    exact_out = runs_dir / "deepbook" / "output_latest"
    custom_out.mkdir(parents=True)
    exact_out.mkdir(parents=True)
    (custom_out / "eval.json").write_text(
        json.dumps({"executions_total": 777}), encoding="utf-8"
    )
    (exact_out / "eval.json").write_text(
        json.dumps({"executions_total": 888}), encoding="utf-8"
    )
    status_path = runs_dir / "movy_sync_orchestrator_status.json"
    status_path.write_text(
        json.dumps({"processes": {"_vm1_fleet": {"fuzz_active_targets": []}}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(exporter, "MOVY_DIR", str(runs_dir))

    text = exporter._join_prometheus_lines(
        exporter.get_movy_metrics_lines(
            snapshot={9001: str(custom_out), 9002: str(exact_out)},
            status_path=str(status_path),
        )
    )

    # Fault injection: a matching parent name is insufficient for liveness or
    # stats selection when the native worker uses a noncanonical output leaf.
    assert 'shadow_movy_status{target="cetus_clmm"} 0\n' in text
    assert 'shadow_movy_executions_present{target="cetus_clmm"} 0\n' in text
    assert 'shadow_movy_executions_total{target="cetus_clmm"}' not in text

    assert 'shadow_movy_status{target="deepbook"} 1\n' in text
    assert 'shadow_movy_executions_present{target="deepbook"} 1\n' in text
    assert 'shadow_movy_executions_total{target="deepbook"} 888\n' in text
    assert "shadow_movy_active_processes 2\n" in text
