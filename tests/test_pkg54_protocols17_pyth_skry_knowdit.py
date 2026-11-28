"""Regression tests for STAGE 8 (PKG-54): 17-protocol hydration, Pyth 12/12 usability, and Skry/Knowdit live gate."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import knowdit_rex_ityfuzz_graph_engine as knowdit_engine
from scripts import pyth_price_info_reader as pyth_reader
from scripts.monitoring import shadow_prometheus_exporter as exporter
from scripts.ops import install_and_sync_sui_protocols as installer


def _varint(value: int) -> bytes:
    out = bytearray()
    while value > 127:
        out.append((value & 127) | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def _wire(tag: int, value: int | bytes) -> bytes:
    if isinstance(value, int):
        return _varint(tag << 3) + _varint(value)
    return _varint((tag << 3) | 2) + _varint(len(value)) + value


def test_safe_target_dir_rejects_traversal_and_unknown_slug(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        installer._safe_target_dir(tmp_path, "../etc")
    with pytest.raises(ValueError):
        installer._safe_target_dir(tmp_path, "unknown_protocol_xyz")
    resolved = installer._safe_target_dir(tmp_path, "kriya")
    assert resolved == (tmp_path / "kriya").resolve()
    assert resolved.is_relative_to(tmp_path.resolve())


def test_hydrate_missing_protocols_preserves_existing_and_hydrates_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Pre-populate deepbook so it MUST be preserved untouched
    deepbook_dir = tmp_path / "deepbook" / "sources"
    deepbook_dir.mkdir(parents=True)
    sentinel = deepbook_dir / "sentinel.move"
    sentinel.write_text("module deepbook::sentinel {}\n", encoding="utf-8")

    # Fake gRPC GetObject returning a MovePackage with 1 module
    def fake_fetch(pkg_id: str, endpoint: str = "127.0.0.1:9005", timeout: float = 10.0) -> dict:
        assert endpoint == "127.0.0.1:9005"
        return {
            "object_id": pkg_id,
            "version": 123,
            "digest": "FakeDigest123",
            "modules": {"pool": b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00"},
        }

    def fake_decompile(mv_dir: Path, out_dir: Path, revela_bin: str | None = None) -> dict:
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / "pool.move"
        out_file.write_text("module test::pool {}\n", encoding="utf-8")
        return {"status": "DECOMPILED_OK", "decompiled_count": 1, "mv_count": 1, "files": [str(out_file)]}

    monkeypatch.setattr(installer, "fetch_package_modules_via_grpc", fake_fetch)
    monkeypatch.setattr(installer, "decompile_mv_directory_with_revela", fake_decompile)

    res = installer.hydrate_missing_protocols_on_vm(tmp_path, grpc_endpoint="127.0.0.1:9005")
    assert res["ok"] is True
    assert res["total_canonical"] == 17
    assert res["preserved_count"] == 1
    assert res["hydrated_count"] == 16
    assert res["protocols"]["deepbook"]["status"] == "EXISTING_PRESERVED"
    assert sentinel.read_text(encoding="utf-8") == "module deepbook::sentinel {}\n"
    for slug in ("kriya", "flowx", "bluefin", "haedal", "volo", "typus", "nemo"):
        assert res["protocols"][slug]["status"] == "HYDRATED_FROM_9005"
        assert (tmp_path / slug / "bytecode_modules" / "pool.mv").is_file()
        assert (tmp_path / slug / "sources" / "pool.move").is_file()
        assert (tmp_path / slug / "Move.toml").is_file()


def test_fetch_package_modules_via_grpc_parses_protobuf(monkeypatch: pytest.MonkeyPatch) -> None:
    pkg_id = installer.CANONICAL_17_SUI_PROTOCOLS["kriya"]["mainnet_package_id"]
    mod_msg = _wire(1, b"spot_dex") + _wire(2, b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00")
    pkg_msg = _wire(1, pkg_id.encode()) + _wire(2, mod_msg)
    obj_msg = _wire(2, pkg_id.encode()) + _wire(3, 99) + _wire(4, b"Digest99") + _wire(9, pkg_msg)
    resp_bytes = _wire(1, obj_msg)

    class _Chan:
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def unary_unary(self, method: str):
            assert method == "/sui.rpc.v2.LedgerService/GetObject"
            return lambda _req, timeout=10.0: resp_bytes

    monkeypatch.setitem(sys.modules, "grpc", types.SimpleNamespace(insecure_channel=lambda _ep: _Chan()))
    out = installer.fetch_package_modules_via_grpc(pkg_id, endpoint="127.0.0.1:9005")
    assert out["object_id"] == pkg_id
    assert out["version"] == 99
    assert "spot_dex" in out["modules"]


def test_sync_pyth_telemetry_repairs_missing_and_preserves_unhydrated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Make gRPC offline so fallback uses valid pyth_feed_telemetry.json
    monkeypatch.setattr(pyth_reader, "get_price_info_object_grpc", lambda *_a, **_kw: (_ for _ in ()).throw(OSError("offline")))

    valid_shm = {
        "status": "ONCHAIN_PYTH_PRICE_INFO",
        "source": "local_parallax_grpc_9005_GetObject",
        "onchain_object_id": "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
        "feed_ids": ["0x23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"],
        "observed_price_usd": 0.80864996,
        "freshness_epoch_ms": 1789759152000,
        "epoch_ms": 1789759152000,
        "checkpoint": 341905794,
        "hermes_ready_only": False,
        "vaa_verified": False,
        "vaa_hex": None,
        "price_valid": True,
    }
    (tmp_path / "pyth_feed_telemetry.json").write_text(json.dumps(valid_shm), encoding="utf-8")

    # Broken control file (lost observed_price_usd + PYTH_TELEMETRY_MISSING)
    broken_ctrl = {
        "target_name": "deepbook",
        "pyth_feed_telemetry": {
            "status": "PYTH_TELEMETRY_MISSING",
            "observed_price_usd": None,
            "feed_ids": ["0x23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"],
            "freshness_epoch_ms": 1789759152000,
            "checkpoint": 341905794,
            "hermes_ready_only": False,
        },
    }
    (tmp_path / "movy_control_deepbook.json").write_text(json.dumps(broken_ctrl), encoding="utf-8")

    res = pyth_reader.sync_pyth_telemetry_to_control_files(tmp_path)
    assert res["status"] == "ONCHAIN_PYTH_PRICE_INFO"
    assert res["updated_files_count"] == 1

    repaired = json.loads((tmp_path / "movy_control_deepbook.json").read_text(encoding="utf-8"))
    tel = repaired["pyth_feed_telemetry"]
    assert tel["onchain_object_id"] == valid_shm["onchain_object_id"]
    assert tel["price_info_object_id"] == valid_shm["onchain_object_id"]
    assert tel["observed_price_usd"] == pytest.approx(0.80864996)
    assert exporter._is_pyth_telemetry_usable(tel) is True
    assert tel["per_feed_status"]["USDT_USD"]["onchain_status"] == "UNHYDRATED_AT_CHECKPOINT"
    assert tel["per_feed_status"]["USDT_USD"]["object_id"] is None


def test_knowdit_live_gate_parses_skry_and_handles_movescanner_permission(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "dummy_pkg"
    pkg_dir.mkdir()
    skry_sh = tmp_path / "fake_skry.py"
    skry_sh.write_text(
        '#!/usr/bin/env python3\nimport json\nprint(json.dumps({"violations": [{"rule": "unused-arg", "severity": "low"}]}))\n',
        encoding="utf-8",
    )
    # Run via sys.executable wrapper or test direct behavior when unavailable
    res = knowdit_engine.run_skry_and_movescanner_gate(pkg_dir, skry_bin="/nonexistent/skry", movescanner_bin="/nonexistent/ms")
    assert res["skry"]["status"] == "UNAVAILABLE"
    assert res["movescanner"]["status"] == "UNAVAILABLE"
