"""ERSIN5-PYTH-CONTROL-COMPATIBILITY focused regression tests.

Real VM1 control documents (for example /srv/shadow/prod/ipc/
movy_control_suilend.json, checkpoint 341905794) can report
PYTH_TELEMETRY_MISSING when Hermes telemetry is absent: zero feeds and no
verified VAA. The bridge must map that status conservatively to the
SQLite/Rust-contract value UNAVAILABLE, never to a verified state, while
every unknown status stays fail-closed.

Real VM1 documents can also report on-chain price evidence as
ONCHAIN_PYTH_PRICE_INFO / ONCHAIN_CHECKPOINT_341905794. Those statuses map
to VERIFIED_149B only when every Rust guard holds (checkpoint >= 341905794,
non-empty feeds, freshness > 0, onchain_object_id or price_info_object_id,
finite positive observed_price_usd, hermes_ready_only false); any missing
guard downgrades the row to UNAVAILABLE instead.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402

REAL_PACKAGE_DIGEST = "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf"
REAL_CHECKPOINT = 341905794


def _real_suilend_payload() -> dict[str, Any]:
    """Mirror the real VM1 movy_control_suilend.json status shape."""
    return {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "suilend",
        "package_digest": REAL_PACKAGE_DIGEST,
        "checkpoint": REAL_CHECKPOINT,
        "privilege_functions": [],
        "include_modules": [],
        "include_functions": [],
        "pyth_feed_status": "PYTH_TELEMETRY_MISSING",
        "pyth_feed_ids": [],
        "pyth_freshness_epoch_ms": 0,
        "pyth_vaa_verified": False,
        "pyth_feed_telemetry": {
            "status": "PYTH_TELEMETRY_MISSING",
            "freshness_epoch_ms": 0,
            "vaa_verified": False,
        },
        "updated_at_ms": 1_000,
    }


def _write_control(ipc_dir: Path, payload: dict[str, Any]) -> Path:
    ipc_dir.mkdir(parents=True, exist_ok=True)
    path = ipc_dir / "movy_control_suilend.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _control_row(bus_path: Path) -> Optional[dict[str, Any]]:
    uri = bus_path.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        cur = con.execute(
            """SELECT checkpoint, package_digest, pyth_status,
                      pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count
                 FROM ipc_movy_control WHERE target_name = 'suilend'"""
        )
        columns = [d[0] for d in cur.description]
        row = cur.fetchone()
        return dict(zip(columns, row)) if row is not None else None
    finally:
        con.close()


def test_real_vm1_pyth_telemetry_missing_maps_only_to_unavailable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = _real_suilend_payload()
    path = tmp_path / "movy_control_suilend.json"

    parsed = bridge.control_from_document(path, payload)
    assert parsed["pyth_status"] == "UNAVAILABLE"
    assert parsed["pyth_status"] != "VERIFIED_149B"
    assert parsed["pyth_vaa_verified"] == 0
    assert parsed["pyth_feed_count"] == 0
    assert parsed["checkpoint"] == REAL_CHECKPOINT
    assert parsed["package_digest"] == REAL_PACKAGE_DIGEST

    ipc_dir = tmp_path / "ipc"
    _write_control(ipc_dir, payload)
    bus_path = ipc_dir / bridge.BUS_FILENAME
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    published = json.loads(capsys.readouterr().out)
    assert published["status"] == "PUBLISHED"
    row = _control_row(bus_path)
    assert row is not None
    assert row["pyth_status"] == "UNAVAILABLE"
    assert row["pyth_vaa_verified"] == 0
    assert row["pyth_feed_count"] == 0
    assert row["checkpoint"] == REAL_CHECKPOINT
    assert row["package_digest"] == REAL_PACKAGE_DIGEST


def test_unknown_pyth_status_stays_fail_closed(tmp_path: Path) -> None:
    payload = _real_suilend_payload()
    payload["pyth_feed_status"] = "PYTH_HYPOTHETICAL_FUTURE_STATE"
    payload["pyth_feed_telemetry"]["status"] = "PYTH_HYPOTHETICAL_FUTURE_STATE"
    path = tmp_path / "movy_control_suilend.json"

    with pytest.raises(ValueError, match="invalid pyth status"):
        bridge.control_from_document(path, payload)

    only_telemetry = _real_suilend_payload()
    del only_telemetry["pyth_feed_status"]
    only_telemetry["pyth_feed_telemetry"]["status"] = "PYTH_HYPOTHETICAL_FUTURE_STATE"
    with pytest.raises(ValueError, match="invalid pyth status"):
        bridge.control_from_document(path, only_telemetry)

    onchain_like = _real_onchain_payload()
    onchain_like["pyth_feed_status"] = "ONCHAIN_PRICE_INFO_MISSING"
    onchain_like["pyth_feed_telemetry"]["status"] = "ONCHAIN_PRICE_INFO_MISSING"
    with pytest.raises(ValueError, match="invalid pyth status"):
        bridge.control_from_document(path, onchain_like)


ONCHAIN_STATUSES = ("ONCHAIN_PYTH_PRICE_INFO", "ONCHAIN_CHECKPOINT_341905794")
ONCHAIN_PRICE_INFO_OBJECT_ID = "0x" + "9f" * 32
ONCHAIN_OBJECT_ID = "0x" + "cd" * 32


def _real_onchain_payload(*, status: str = "ONCHAIN_PYTH_PRICE_INFO") -> dict[str, Any]:
    """Mirror the real VM1 on-chain price-info document shape (12 feeds)."""
    feed_ids = [f"0xonchainfeed{i:02d}" for i in range(1, 13)]
    return {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "suilend",
        "package_digest": REAL_PACKAGE_DIGEST,
        "checkpoint": REAL_CHECKPOINT,
        "privilege_functions": [],
        "include_modules": [],
        "include_functions": [],
        "pyth_feed_status": status,
        "pyth_feed_ids": feed_ids,
        "pyth_freshness_epoch_ms": 1_000,
        "pyth_vaa_verified": False,
        "observed_price_usd": 1.0,
        "price_info_object_id": ONCHAIN_PRICE_INFO_OBJECT_ID,
        "hermes_ready_only": False,
        "pyth_feed_telemetry": {
            "status": status,
            "freshness_epoch_ms": 1_000,
            "vaa_verified": False,
            "feed_ids": list(feed_ids),
        },
        "updated_at_ms": 1_000,
    }


def test_real_vm1_onchain_price_info_maps_to_verified_149b(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "movy_control_suilend.json"
    for status in ONCHAIN_STATUSES:
        payload = _real_onchain_payload(status=status)
        parsed = bridge.control_from_document(path, payload)
        assert parsed["pyth_status"] == "VERIFIED_149B"
        assert parsed["pyth_vaa_verified"] == 0
        assert parsed["pyth_feed_count"] == 12
        assert parsed["checkpoint"] == REAL_CHECKPOINT
        assert parsed["package_digest"] == REAL_PACKAGE_DIGEST

    # The alternative onchain_object_id evidence field is equally sufficient.
    with_onchain_id = _real_onchain_payload()
    del with_onchain_id["price_info_object_id"]
    with_onchain_id["onchain_object_id"] = ONCHAIN_OBJECT_ID
    parsed = bridge.control_from_document(path, with_onchain_id)
    assert parsed["pyth_status"] == "VERIFIED_149B"

    ipc_dir = tmp_path / "ipc"
    _write_control(ipc_dir, _real_onchain_payload())
    bus_path = ipc_dir / bridge.BUS_FILENAME
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    published = json.loads(capsys.readouterr().out)
    assert published["status"] == "PUBLISHED"
    row = _control_row(bus_path)
    assert row is not None
    assert row["pyth_status"] == "VERIFIED_149B"
    assert row["pyth_vaa_verified"] == 0
    assert row["pyth_feed_count"] == 12
    assert row["checkpoint"] == REAL_CHECKPOINT
    assert row["package_digest"] == REAL_PACKAGE_DIGEST


def test_onchain_metadata_only_or_missing_guards_map_to_unavailable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "movy_control_suilend.json"

    # Metadata only: the object id is present but no observed price exists.
    metadata_only = _real_onchain_payload()
    del metadata_only["observed_price_usd"]
    parsed = bridge.control_from_document(path, metadata_only)
    assert parsed["pyth_status"] == "UNAVAILABLE"
    assert parsed["pyth_status"] != "VERIFIED_149B"
    assert parsed["pyth_feed_count"] == 12

    broken_payloads = {
        "checkpoint_too_old": {"checkpoint": REAL_CHECKPOINT - 1},
        "no_feeds": {"pyth_feed_ids": []},
        "zero_freshness": {"pyth_freshness_epoch_ms": 0},
        "no_object_id": None,
        "zero_price": {"observed_price_usd": 0},
        "negative_price": {"observed_price_usd": -1.0},
        "non_finite_price": {"observed_price_usd": float("nan")},
        "hermes_ready_only_true": {"hermes_ready_only": True},
        "hermes_ready_only_missing": None,
    }
    for label, mutation in broken_payloads.items():
        payload = _real_onchain_payload()
        if label == "no_object_id":
            del payload["price_info_object_id"]
        elif label == "hermes_ready_only_missing":
            del payload["hermes_ready_only"]
        else:
            payload.update(mutation)
        parsed = bridge.control_from_document(path, payload)
        assert parsed["pyth_status"] == "UNAVAILABLE", label
        assert parsed["pyth_status"] != "VERIFIED_149B", label

    # The metadata-only document still publishes as an UNAVAILABLE row.
    ipc_dir = tmp_path / "ipc"
    _write_control(ipc_dir, metadata_only)
    bus_path = ipc_dir / bridge.BUS_FILENAME
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    published = json.loads(capsys.readouterr().out)
    assert published["status"] == "PUBLISHED"
    row = _control_row(bus_path)
    assert row is not None
    assert row["pyth_status"] == "UNAVAILABLE"
    assert row["pyth_vaa_verified"] == 0
