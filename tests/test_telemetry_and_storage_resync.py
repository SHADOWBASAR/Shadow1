"""Regression tests for Prometheus exporter honesty and StorageRouter delta resync wiring."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def test_prometheus_exporter_includes_all_12_movy_targets_and_honest_cvlm_probe(monkeypatch) -> None:
    import scripts.monitoring.shadow_prometheus_exporter as exp

    for expected in (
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
    ):
        assert expected in exp.MOVY_TARGETS
    assert len(exp.MOVY_TARGETS) == 12

    exp._TTL_CACHE.clear()
    exp._TTL_TS.clear()
    monkeypatch.setattr(exp.shutil, "which", lambda _name: None)
    monkeypatch.setattr(exp.os, "access", lambda p, m: str(p) == "/usr/local/bin/cvlm")
    monkeypatch.setattr(
        exp.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0,
            stdout="cvlm-honest-wrapper 1.0.0 (certoraSuiProver=MISSING, CERTORAKEY=UNSET)\n",
            stderr="",
        ),
    )
    assert exp.probe_cvlm_available(ttl=0.0) == 0


def test_rust_main_calls_storage_router_delta_replay() -> None:
    main_rs = (REPO_ROOT / "rust_controller" / "src" / "main.rs").read_text(encoding="utf-8")
    router_rs = (REPO_ROOT / "rust_controller" / "src" / "storage_router" / "mod.rs").read_text(encoding="utf-8")
    assert "replay_delta_log_to_bigquery(&cloud_sync, None)" in main_rs
    assert "pub async fn replay_delta_log_to_bigquery(" in router_rs
    assert "self.restore_bigquery_primary();" in router_rs
