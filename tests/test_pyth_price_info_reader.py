"""Isolated Hermes and local :9005 PriceInfoObject reader regression tests."""

import base64
import io
import json
import sys
import time
import types
import urllib.error
from pathlib import Path

import pytest
from google.protobuf import struct_pb2

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import movy_dual_solver_sync_orchestrator as orch
from scripts import pyth_price_info_reader as reader


def _varint(value):
    encoded = bytearray()
    while value > 127:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def _wire(tag, value):
    if isinstance(value, int):
        return _varint(tag << 3) + _varint(value)
    return _varint((tag << 3) | 2) + _varint(len(value)) + value


def _onchain_response(object_id, feed_id):
    content = {
        "price_info": {
            "price_feed": {
                "price_identifier": {"bytes": base64.b64encode(bytes.fromhex(feed_id[2:])).decode()},
                "price": {
                    "price": {"magnitude": "325000000", "negative": False},
                    "expo": {"magnitude": "8", "negative": True},
                    "timestamp": str(int(time.time()) - 1),
                },
            },
            "arrival_time": str(int(time.time())),
        }
    }
    value = struct_pb2.Value()
    value.struct_value.update(content)
    obj = b"".join((
        _wire(2, object_id.encode()), _wire(3, 42), _wire(4, b"object-digest"),
        _wire(6, (orch.PYTH_PRICE_PACKAGE_ID + "::price_info::PriceInfoObject").encode()),
        _wire(100, value.SerializeToString()),
    ))
    return _wire(1, obj)


def _clean_environment(monkeypatch):
    for name in (
        "SHADOW_PYTH_VAA_HEX",
        "SHADOW_PYTH_HERMES_HTTP_STATUS",
        "PYTH_API_KEY",
        "HERMES_API_KEY",
        "SHADOW_PYTH_HERMES_URL",
        "SHADOW_HERMES_ENDPOINT",
    ):
        monkeypatch.delenv(name, raising=False)


def test_hermes_200_signed_vaa_with_explicit_user_agent(tmp_path, monkeypatch):
    _clean_environment(monkeypatch)
    vaa_hex = "ab" * 96  # Synthetic response fixture; no claim of cryptographic verification.

    def fake_urlopen(request, timeout):
        assert request.full_url.startswith("https://hermes.pyth.network/v2/updates/price/latest?")
        assert request.get_header("User-agent") == "SHADOW-Pyth-PriceReader/1.0"
        assert request.get_header("Accept") == "application/json"
        assert request.get_header("Authorization") is None
        assert timeout == 5.0
        return io.BytesIO(json.dumps({"binary": {"data": [vaa_hex]}, "parsed": [
            {"price": {"price": "325000000", "expo": -8}}
        ]}).encode())

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    vaa, telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path))
    assert vaa == vaa_hex
    assert telemetry["status"] == "HERMES_VERIFIED_VAA"
    assert telemetry["observed_price_usd"] == pytest.approx(3.25)
    assert telemetry["http_status"] == 200
    assert telemetry["vaa_hex"] == vaa_hex
    assert json.loads((tmp_path / "pyth_vaa_cache.json").read_text())["vaa_hex"] == vaa_hex


def test_hermes_api_key_and_custom_url_authenticated_fetch(tmp_path, monkeypatch):
    _clean_environment(monkeypatch)
    monkeypatch.setenv("HERMES_API_KEY", "secret-hermes-token")
    monkeypatch.setenv("SHADOW_PYTH_HERMES_URL", "https://custom.hermes.pyth.network")

    vaa_hex = "cd" * 96
    recorded = []

    def auth_urlopen(request, timeout):
        recorded.append((request.full_url, request.get_header("Authorization")))
        payload = {
            "binary": {"data": [vaa_hex]},
            "parsed": [{"price": {"price": "325000000", "expo": -8}}],
        }
        return io.BytesIO(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", auth_urlopen)
    vaa, telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path))
    assert vaa == vaa_hex
    assert len(recorded) == 1
    assert recorded[0][0].startswith("https://custom.hermes.pyth.network/v2/updates/price/latest")
    assert recorded[0][1] == "Bearer secret-hermes-token"
    assert telemetry["status"] == "HERMES_VERIFIED_VAA"
    assert telemetry["observed_price_usd"] == pytest.approx(3.25)


def test_hermes_publish_time_is_preserved_in_telemetry_and_cache(tmp_path, monkeypatch):
    _clean_environment(monkeypatch)
    vaa_hex = "ef" * 96
    publish_time = 1798062707

    def fake_urlopen(request, timeout):
        payload = {
            "binary": {"data": [vaa_hex]},
            "parsed": [{"price": {"price": "56767862", "expo": -8, "publish_time": publish_time}}],
        }
        return io.BytesIO(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    vaa, telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path))
    assert vaa == vaa_hex
    assert telemetry["freshness_epoch_ms"] == publish_time * 1000
    assert telemetry["freshness_epoch_ms"] != telemetry["epoch_ms"]
    cached = json.loads((tmp_path / "pyth_vaa_cache.json").read_text())
    assert cached["freshness_epoch_ms"] == publish_time * 1000

    def no_network(_request, _timeout):
        raise AssertionError("cached VAA must not trigger another Hermes request")

    monkeypatch.setattr("urllib.request.urlopen", no_network)
    _, cached_telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path))
    assert cached_telemetry["freshness_epoch_ms"] == publish_time * 1000


@pytest.mark.parametrize("status", [401, 403])
def test_hermes_auth_failure_stays_fail_closed_without_onchain_object(tmp_path, monkeypatch, status):
    _clean_environment(monkeypatch)

    def rejected(request, timeout):
        assert request.get_header("Authorization") is None
        raise urllib.error.HTTPError(request.full_url, status, "denied", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", rejected)
    monkeypatch.setattr(reader, "get_price_info_object_grpc", lambda *_args: (_ for _ in ()).throw(OSError("offline")))
    vaa, telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path))
    assert vaa is None
    assert telemetry["status"] == "AUTH_REQUIRED_401"
    assert telemetry["http_status"] == status
    assert telemetry["vaa_verified"] is False
    assert telemetry["price_valid"] is False
    assert telemetry["observed_price_usd"] is None
    assert not (tmp_path / "pyth_vaa_cache.json").exists()


def test_local_grpc_getobject_decodes_price_and_orchestrator_uses_it(tmp_path, monkeypatch):
    _clean_environment(monkeypatch)
    object_id = orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]
    feed_id = orch.PYTH_CANONICAL_FEED_IDS["SUI_USD"]
    response = _onchain_response(object_id, feed_id)
    calls = []

    class Channel:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def unary_unary(self, method):
            assert method == "/sui.rpc.v2.LedgerService/GetObject"

            def invoke(request, timeout):
                calls.append((request, timeout))
                assert object_id.encode() in request
                return response

            return invoke

    def channel(endpoint):
        assert endpoint == "127.0.0.1:9005"
        return Channel()

    monkeypatch.setitem(sys.modules, "grpc", types.SimpleNamespace(insecure_channel=channel))
    obj = reader.get_price_info_object_grpc(object_id)
    evidence = reader.price_telemetry_from_object(obj, object_id, feed_id, 341905794)
    assert evidence["observed_price_usd"] == pytest.approx(3.25)
    assert 0 <= int(time.time() * 1000) - evidence["freshness_epoch_ms"] < 120000
    assert evidence["object_version"] == 42
    assert evidence["vaa_verified"] is False
    assert evidence["price_valid"] is True

    def rejected(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "denied", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", rejected)
    vaa, telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path))
    assert vaa is None
    assert telemetry["status"] == "ONCHAIN_PYTH_PRICE_INFO"
    assert telemetry["http_status"] == 403
    assert telemetry["observed_price_usd"] == pytest.approx(3.25)
    assert telemetry["vaa_verified"] is False
    # 1 direct probe + 12 canonical 149B feeds probed by build_canonical_pyth_telemetry + 1 SUI_USD fallback
    assert len(calls) == 2 + len(orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS)

    with pytest.raises(ValueError, match="feed identifier mismatch"):
        reader.price_telemetry_from_object(obj, object_id, orch.PYTH_CANONICAL_FEED_IDS["USDC_USD"], 341905794)
    with pytest.raises(ValueError, match="object ID/checkpoint mismatch"):
        reader.price_telemetry_from_object(obj, object_id, feed_id, 341905793)
    with pytest.raises(ValueError, match="only local"):
        reader.get_price_info_object_grpc(object_id, endpoint="public.example:9005")


def test_stale_parallax_price_is_not_usable_even_when_bcs_and_feed_match():
    object_id = orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]
    feed_id = orch.PYTH_CANONICAL_FEED_IDS["SUI_USD"]
    # Observed from actual shadow-control :9005 GetObject at checkpoint 341905794.
    raw = bytes.fromhex(
        "801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
        "b48ead6a00000000b48ead6a0000000020"
        "23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"
        "00e4e6d10400000000bce1000000000000010800000000000000b08ead6a00000000"
        "00f0e9c7040000000096f4000000000000010800000000000000b08ead6a00000000"
    )
    response = {"objectId": object_id, "version": 1064338720, "digest": "CxxEPC8fJkexo5VJKgjKGDJiPB3zTcGgQYnWB41dDVCg",
                "objType": orch.PYTH_PRICE_PACKAGE_ID + "::price_info::PriceInfoObject", "contents": raw}
    with pytest.raises(ValueError, match="stale"):
        reader.price_telemetry_from_object(response, object_id, feed_id, 341905794)


def test_checkpoint_relative_149b_bcs_and_zero_mock_protocols_17():
    from edge_memory.kuzu_cpg_engine import PROTOCOLS_14, PROTOCOLS_17
    from scripts.ops.install_and_sync_sui_protocols import (
        CANONICAL_12_PYTH_FEEDS,
        CANONICAL_17_SUI_PROTOCOLS,
        compute_revela_v1_v2_skew_diff,
        verify_all_protocols_and_feeds,
    )

    # 1. Checkpoint-relative 149B BCS decoding succeeds on frozen :9005 bytes
    object_id = orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]
    feed_id = orch.PYTH_CANONICAL_FEED_IDS["SUI_USD"]
    raw = bytes.fromhex(
        "801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
        "b48ead6a00000000b48ead6a0000000020"
        "23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"
        "00e4e6d10400000000bce1000000000000010800000000000000b08ead6a00000000"
        "00f0e9c7040000000096f4000000000000010800000000000000b08ead6a00000000"
    )
    response = {
        "objectId": object_id,
        "version": 1064338720,
        "digest": "CxxEPC8fJkexo5VJKgjKGDJiPB3zTcGgQYnWB41dDVCg",
        "objType": orch.PYTH_PRICE_PACKAGE_ID + "::price_info::PriceInfoObject",
        "contents": raw,
    }
    ev_cp = reader.price_telemetry_at_checkpoint(response, object_id, feed_id, 341905794)
    assert ev_cp["price_valid"] is True
    assert ev_cp["staleness_reference"] == "checkpoint_relative"
    assert ev_cp["observed_price_usd"] > 0

    # 2. Zero-mock Pyth feeds: no fabricated hex IDs; unhydrated feeds fail closed to None
    unhyd = reader.resolve_pyth_price_info_via_state_dynamic_field([], None)
    assert unhyd["onchain_status"] == "UNHYDRATED_AT_CHECKPOINT"
    assert unhyd["object_id"] is None
    assert CANONICAL_12_PYTH_FEEDS["VSUI_USD"]["feed_id"] is None
    assert "VSUI_USD" not in orch.PYTH_CANONICAL_FEED_IDS

    # 3. PROTOCOLS_17 real 64-hex digests & distinct Haedal/Volo/Wormhole IDs
    assert len(PROTOCOLS_14) == 14
    assert len(PROTOCOLS_17) == 17
    for _pid, _name, addr, _tier, _cross in PROTOCOLS_17:
        assert addr.startswith("0x") and len(addr) == 66
    assert CANONICAL_17_SUI_PROTOCOLS["haedal"]["mainnet_package_id"] != CANONICAL_17_SUI_PROTOCOLS["wormhole_bridge"]["mainnet_package_id"]
    assert CANONICAL_17_SUI_PROTOCOLS["volo"]["mainnet_package_id"] != CANONICAL_17_SUI_PROTOCOLS["wormhole_bridge"]["upgraded_package_id"]
    ver = verify_all_protocols_and_feeds()
    assert ver["ok"] is True and ver["protocols_count"] == 17

    # 4. Revela V1 -> V2 version-skew detector
    v1_src = "module pool::vault { struct Pool has key { id: UID, reserve: u64 } public entry fun deposit(p: &mut Pool, amt: u64) {} }"
    v2_src = "module pool::vault { struct Pool has key { id: UID, reserve: u64, fee_bps: u64 } public entry fun deposit(p: &mut Pool, amt: u128) {} public fun migrate(p: &mut Pool) {} }"
    skew = compute_revela_v1_v2_skew_diff(v1_src, v2_src)
    assert skew["has_version_skew"] is True
    assert skew["added_public_fns"] == ["migrate"]
    assert skew["signature_drift_fns"] == ["deposit"]
    assert skew["struct_layout_drift"] == ["Pool"]


def test_orchestrator_uses_checkpoint_relative_149b_bcs_when_hermes_401(tmp_path, monkeypatch):
    """When Hermes returns 401, orchestrator decodes verified 149B BCS on-chain CP 341905794 and exporter marks usable."""
    from scripts.monitoring import shadow_prometheus_exporter as exporter

    _clean_environment(monkeypatch)
    object_id = orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]
    feed_id = orch.PYTH_CANONICAL_FEED_IDS["SUI_USD"]
    raw = bytes.fromhex(
        "801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
        "b48ead6a00000000b48ead6a0000000020"
        "23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"
        "00e4e6d10400000000bce1000000000000010800000000000000b08ead6a00000000"
        "00f0e9c7040000000096f4000000000000010800000000000000b08ead6a00000000"
    )
    response = {
        "objectId": object_id,
        "version": 1064338720,
        "digest": "CxxEPC8fJkexo5VJKgjKGDJiPB3zTcGgQYnWB41dDVCg",
        "objType": orch.PYTH_PRICE_PACKAGE_ID + "::price_info::PriceInfoObject",
        "contents": raw,
    }

    def rejected(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", rejected)
    monkeypatch.setattr(reader, "get_price_info_object_grpc", lambda _oid: response)

    vaa, telemetry = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(tmp_path), checkpoint=341905794)
    assert vaa is None
    assert telemetry["status"] == "ONCHAIN_PYTH_PRICE_INFO"
    assert telemetry["price_valid"] is True
    assert telemetry["observed_price_usd"] == pytest.approx(0.80864996)
    assert telemetry["staleness_reference"] == "checkpoint_relative"
    assert exporter._is_pyth_telemetry_usable(telemetry) is True


def test_local_env_bin_149b_bcs_fallback_recovers_12_feeds_without_401(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When :9005 is a local genesis node (NOT_FOUND), build_canonical_pyth_telemetry reads 149B BCS from env.bin."""
    from scripts.monitoring import shadow_prometheus_exporter as exporter
    from scripts.ops.install_and_sync_sui_protocols import verify_all_protocols_and_feeds

    ver = verify_all_protocols_and_feeds()
    assert ver["ok"] is True
    assert ver["verified_149b_bcs_feeds_count"] >= 12

    object_id = "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
    raw = bytes.fromhex(
        "801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
        "b48ead6a00000000b48ead6a0000000020"
        "23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"
        "00e4e6d10400000000bce1000000000000010800000000000000b08ead6a00000000"
        "00f0e9c7040000000096f4000000000000010800000000000000b08ead6a00000000"
    )
    snap_dir = tmp_path / "data" / "movy_runs" / "cetus_clmm" / "output_latest"
    snap_dir.mkdir(parents=True)
    (snap_dir / "env.bin").write_bytes(b"PREFIX_PADDING" + raw + b"SUFFIX")

    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    monkeypatch.setattr(reader, "get_price_info_object_grpc", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("NOT_FOUND")))

    tel = reader.build_canonical_pyth_telemetry(
        ipc_dir,
        snapshot_roots=[tmp_path / "data"],
    )
    assert tel["status"] == "ONCHAIN_PYTH_PRICE_INFO"
    assert tel["onchain_object_id"] == object_id
    assert tel["observed_price_usd"] == pytest.approx(0.80864996)
    assert tel["price_valid"] is True
    assert tel["hermes_ready_only"] is False
    assert exporter._is_pyth_telemetry_usable(tel) is True


def test_get_price_info_object_grpc_multi_port_support(monkeypatch):
    """Verify get_price_info_object_grpc accepts :9002, :9005, :9006 with and without scheme prefixes."""
    object_id = orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]
    feed_id = orch.PYTH_CANONICAL_FEED_IDS["SUI_USD"]
    response = _onchain_response(object_id, feed_id)
    seen_endpoints = []

    class FakeChannel:
        def __init__(self, ep):
            self.ep = ep

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def unary_unary(self, method):
            def invoke(request, timeout):
                return response
            return invoke

    def fake_insecure_channel(endpoint):
        seen_endpoints.append(endpoint)
        return FakeChannel(endpoint)

    monkeypatch.setitem(sys.modules, "grpc", types.SimpleNamespace(insecure_channel=fake_insecure_channel))

    test_endpoints = [
        "127.0.0.1:9002",
        "http://127.0.0.1:9002/",
        "localhost:9002",
        "127.0.0.1:9005",
        "https://127.0.0.1:9005",
        "127.0.0.1:9006",
        "localhost:9006",
    ]

    for ep in test_endpoints:
        res = reader.get_price_info_object_grpc(object_id, endpoint=ep)
        assert res is not None

    assert "127.0.0.1:9002" in seen_endpoints
    assert "localhost:9002" in seen_endpoints
    assert "127.0.0.1:9005" in seen_endpoints
    assert "127.0.0.1:9006" in seen_endpoints
    assert "localhost:9006" in seen_endpoints

    for ep in seen_endpoints:
        assert not ep.startswith("http")
        assert not ep.endswith("/")

    with pytest.raises(ValueError, match="only local PARALLAX"):
        reader.get_price_info_object_grpc(object_id, endpoint="127.0.0.1:8080")


def test_get_sui_reference_gas_price_and_epoch_telemetry(monkeypatch):
    """Verify live GraphQL parsing and graceful fallback for Sui reference gas price and epoch telemetry."""
    import io
    import urllib.request

    # 1. Successful GraphQL response
    sample_payload = json.dumps({
        "data": {
            "epoch": {
                "epochId": 1338,
                "referenceGasPrice": "100",
                "totalCheckpoints": 349400,
            }
        }
    }).encode("utf-8")

    class FakeResponse:
        def __init__(self, data):
            self.data = data
        def __enter__(self):
            return io.BytesIO(self.data)
        def __exit__(self, *args):
            pass

    def fake_urlopen_ok(req, timeout=5.0, context=None):
        return FakeResponse(sample_payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen_ok)
    price = reader.get_sui_reference_gas_price()
    assert price == 100

    telemetry = reader.get_sui_epoch_telemetry()
    assert telemetry["epoch_id"] == 1338
    assert telemetry["reference_gas_price"] == 100
    assert telemetry["total_checkpoints"] == 349400
    assert telemetry["status"] == "LIVE_SUI_EPOCH_OK"

    # 2. Failure fallback to standard 1000 MIST
    def fake_urlopen_fail(req, timeout=5.0, context=None):
        raise urllib.error.URLError("Network unreachable")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen_fail)
    price_fb = reader.get_sui_reference_gas_price()
    assert price_fb == 1000

    tel_fb = reader.get_sui_epoch_telemetry()
    assert tel_fb["epoch_id"] == 0
    assert tel_fb["reference_gas_price"] == 1000
    assert "FALLBACK_UNAVAILABLE" in tel_fb["status"]



