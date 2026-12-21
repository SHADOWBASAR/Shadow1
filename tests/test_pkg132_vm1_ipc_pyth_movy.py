"""Unit tests for WP-1 / PKG-132: Pyth refresher & orchestrator auth/Kuzu/gRPC fixes."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
REFRESHER_PATH = REPO_ROOT / "scripts" / "ops" / "pyth_hermes_vaa_refresher.py"
ORCH_PATH = REPO_ROOT / "scripts" / "movy_dual_solver_sync_orchestrator.py"


def _load_refresher():
    spec = importlib.util.spec_from_file_location("pyth_hermes_vaa_refresher", REFRESHER_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_fake_pnau_vaa_hex() -> str:
    # Header: b"PNAU" + version(1) + num_updates(1)
    # Wormhole v1: version(1) + guardian_set(4) + num_sigs(1) + sig(66 non-zero) + body(60)
    sig = b"\x01" + b"\xab" * 65
    wormhole = bytes([1, 0, 0, 0, 1, 1]) + sig + b"\x02" * 60
    pnau = b"PNAU" + bytes([1, 1]) + wormhole
    return "0x" + pnau.hex()


def test_is_valid_signed_vaa_hex():
    mod = _load_refresher()
    assert mod.is_valid_signed_vaa_hex(_make_fake_pnau_vaa_hex()) is True
    assert mod.is_valid_signed_vaa_hex("") is False
    assert mod.is_valid_signed_vaa_hex("0xdeadbeef") is False
    # All-zero signatures must be rejected
    zero_wh = bytes([1, 0, 0, 0, 1, 1]) + (b"\x00" * 66) + b"\x02" * 60
    assert mod.is_valid_signed_vaa_hex(zero_wh.hex()) is False


def test_parse_pyth_i64_price():
    mod = _load_refresher()
    # Sui Move GraphQL shape
    assert mod.parse_pyth_i64_price(
        {"price": {"negative": False, "magnitude": "80864996"}, "expo": {"negative": True, "magnitude": "8"}}
    ) == pytest.approx(0.80864996, rel=1e-6)
    # Hermes v2 shape
    assert mod.parse_pyth_i64_price({"price": "99990000", "expo": -8}) == pytest.approx(0.9999, rel=1e-6)
    # Reject negative / zero / malformed
    assert mod.parse_pyth_i64_price(
        {"price": {"negative": True, "magnitude": "100"}, "expo": {"negative": True, "magnitude": "8"}}
    ) is None
    assert mod.parse_pyth_i64_price({}) is None


def test_refresh_prefers_hermes_verified_vaa(tmp_path: Path):
    mod = _load_refresher()
    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "mem"
    vaa = _make_fake_pnau_vaa_hex()
    hermes_payload = {
        "status": "HERMES_VERIFIED_VAA",
        "source": "pyth_hermes_v2",
        "hermes_status": "OK",
        "vaa_verified": True,
        "hermes_ready_only": False,
        "vaa_hex": vaa,
        "feed_ids": [mod.PYTH_CANONICAL_FEED_IDS["SUI_USD"]],
        "freshness_epoch_ms": 1793923544000,
        "refreshed_at_epoch_ms": 1793923544123,
        "checkpoint": mod.PINNED_CHECKPOINT,
        "observed_price_usd": 1.23,
        "feeds": {"SUI_USD": {"price_usd": 1.23}},
    }
    with patch.object(mod, "fetch_hermes_latest", return_value=(hermes_payload, "OK")):
        res = mod.refresh_pyth_telemetry(ipc_dir=ipc_dir, memory_dir=mem_dir)
    assert res["status"] == "HERMES_VERIFIED_VAA"
    assert res["vaa_verified"] is True
    for p in (
        ipc_dir / "pyth_telemetry_snapshot.json",
        ipc_dir / "pyth_feed_telemetry.json",
        mem_dir / "pyth_telemetry_snapshot.json",
    ):
        assert p.is_file()
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["vaa_verified"] is True
        assert data["vaa_hex"] == vaa


def test_refresh_falls_back_honestly_on_hermes_401(tmp_path: Path):
    mod = _load_refresher()
    ipc_dir = tmp_path / "ipc"
    gql_payload = {
        "status": "ONCHAIN_PYTH_PRICE_INFO",
        "source": "sui_graphql_mainnet_price_info",
        "vaa_verified": False,
        "hermes_ready_only": False,
        "vaa_hex": None,
        "feed_ids": [mod.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]],
        "freshness_epoch_ms": 1789759156000,
        "refreshed_at_epoch_ms": 1793923544000,
        "checkpoint": mod.PINNED_CHECKPOINT,
        "onchain_object_id": mod.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
        "observed_price_usd": 0.80864996,
        "feeds": {"SUI_USD": {"price_usd": 0.80864996}},
    }
    with patch.object(mod, "fetch_hermes_latest", return_value=(None, "AUTH_REQUIRED_401")), patch.object(
        mod, "fetch_sui_graphql_price_info", return_value=(gql_payload, "OK")
    ):
        res = mod.refresh_pyth_telemetry(ipc_dir=ipc_dir, memory_dir=None)
    assert res["status"] == "ONCHAIN_PYTH_PRICE_INFO"
    assert res["vaa_verified"] is False
    assert res["hermes_ready_only"] is False
    assert res["hermes_status"] == "AUTH_REQUIRED_401"
    assert res["observed_price_usd"] == pytest.approx(0.80864996, rel=1e-6)
    saved = json.loads((ipc_dir / "pyth_feed_telemetry.json").read_text(encoding="utf-8"))
    assert saved["status"] == "ONCHAIN_PYTH_PRICE_INFO"
    assert saved["onchain_object_id"] == mod.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]


def test_refresh_reports_unavailable_when_both_fail(tmp_path: Path):
    mod = _load_refresher()
    ipc_dir = tmp_path / "ipc"
    with patch.object(mod, "fetch_hermes_latest", return_value=(None, "AUTH_REQUIRED_401")), patch.object(
        mod, "fetch_sui_graphql_price_info", return_value=(None, "GQL_ERROR:URLError")
    ):
        res = mod.refresh_pyth_telemetry(ipc_dir=ipc_dir, memory_dir=None)
    assert res["status"] == "AUTH_REQUIRED_401"
    assert res["vaa_verified"] is False
    assert res["hermes_ready_only"] is True


def test_orchestrator_env_neo4j_kuzu_and_grpc_guard(monkeypatch, tmp_path: Path):
    fake_kuzu = tmp_path / "kuzu_cpg_v25_full.db"
    fake_kuzu.mkdir()
    monkeypatch.setenv("NEO4J_USER", "neo4j_env_test")
    monkeypatch.setenv("NEO4J_PASSWORD", "test_only_not_a_secret")
    monkeypatch.setenv("SHADOW_KUZU_CPG_DB_PATH", str(fake_kuzu))

    src = ORCH_PATH.read_text(encoding="utf-8")
    assert 'os.environ.get("NEO4J_PASSWORD"' in src
    assert 'os.environ.get("SHADOW_KUZU_CPG_DB_PATH")' in src
    assert "def _is_grpc_only_local_fork(" in src

    spec = importlib.util.spec_from_file_location("movy_orch_pkg132_test", ORCH_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.NEO4J_AUTH == ("neo4j_env_test", "test_only_not_a_secret")
    assert mod.KUZU_DIR == str(fake_kuzu)
    assert mod._is_grpc_only_local_fork("http://127.0.0.1:9002") is True
    assert mod._is_grpc_only_local_fork("http://127.0.0.1:9005") is True
    assert mod._is_grpc_only_local_fork("https://fullnode.mainnet.sui.io:443") is False
