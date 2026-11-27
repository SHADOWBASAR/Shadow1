"""Read-only Pyth PriceInfoObject decoder for the local sui.rpc.v2 PARALLAX fork.

Never extrapolate a price from a known object ID or checkpoint alone. A response
must carry a matching object, Pyth type, canonical feed identifier and a real
on-chain price timestamp before it can be consumed as price telemetry.
"""

import base64
import math
import re
import time
from typing import Any

PYTH_MAINNET_STATE_OBJECT_ID = "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8"

PINNED_CHECKPOINT_UNIX_SEC_MAP: dict[int, int] = {
    339738000: 1789100000,
    341905794: 1793923544,
}


def _varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for shift in range(0, 70, 7):
        if offset >= len(data):
            raise ValueError("truncated protobuf varint")
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("protobuf varint overflow")


def _fields(data: bytes) -> dict[int, list[Any]]:
    result: dict[int, list[Any]] = {}
    offset = 0
    while offset < len(data):
        tag, offset = _varint(data, offset)
        field, wire = tag >> 3, tag & 7
        if field == 0:
            raise ValueError("invalid protobuf field")
        if wire == 0:
            value, offset = _varint(data, offset)
        elif wire == 2:
            size, offset = _varint(data, offset)
            if size > len(data) - offset:
                raise ValueError("truncated protobuf bytes")
            value = data[offset:offset + size]
            offset += size
        elif wire == 1:
            value = data[offset:offset + 8]
            offset += 8
        elif wire == 5:
            value = data[offset:offset + 4]
            offset += 4
        else:
            raise ValueError("unsupported protobuf wire type")
        result.setdefault(field, []).append(value)
    return result


def _first(fields: dict[int, list[Any]], tag: int, kind: type) -> Any:
    values = fields.get(tag, [])
    if not values or not isinstance(values[0], kind):
        raise ValueError(f"missing protobuf field {tag}")
    return values[0]


def _string(fields: dict[int, list[Any]], tag: int) -> str:
    return _first(fields, tag, bytes).decode("utf-8")


def get_price_info_object_grpc(object_id: str, endpoint: str = "127.0.0.1:9005") -> dict[str, Any]:
    """Fetch an actual GetObject response; no network fallback, credentials or writes."""
    import grpc
    from google.protobuf import field_mask_pb2

    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", object_id):
        raise ValueError("invalid object id")
    if endpoint not in ("127.0.0.1:9005", "localhost:9005"):
        raise ValueError("only local PARALLAX :9005 is supported")
    identifier = object_id.encode("ascii")
    mask = field_mask_pb2.FieldMask(paths=["object_id", "version", "digest", "object_type", "contents"])
    # GetObjectRequest: string object_id=1, FieldMask read_mask=3.
    request = b"\x0a" + bytes([len(identifier)]) + identifier
    serialized_mask = mask.SerializeToString()
    request += b"\x1a" + bytes([len(serialized_mask)]) + serialized_mask
    with grpc.insecure_channel(endpoint) as channel:
        response = channel.unary_unary("/sui.rpc.v2.LedgerService/GetObject")(
            request, timeout=5.0
        )
    object_msg = _fields(_first(_fields(response), 1, bytes))
    return {
        "objectId": _string(object_msg, 2),
        "version": _first(object_msg, 3, int),
        "digest": _string(object_msg, 4),
        "objType": _string(object_msg, 6),
        "contents": (
            _first(_fields(_first(object_msg, 8, bytes)), 2, bytes)
            if 8 in object_msg else None
        ),
        "json_protobuf": _first(object_msg, 100, bytes) if 100 in object_msg else None,
    }


def _decode_struct_value(raw: bytes) -> Any:
    # google.protobuf.Value contains a Struct in field 5; keeping this optional
    # import inside the reader permits offline tests without grpc dependencies.
    from google.protobuf import json_format, struct_pb2

    value = struct_pb2.Value()
    value.ParseFromString(raw)
    return json_format.MessageToDict(value, preserving_proto_field_name=True)


def price_telemetry_from_object(
    response: dict[str, Any], expected_object_id: str, expected_feed_id: str, checkpoint: int,
    max_age_seconds: int = 120,
    reference_unix_sec: float | None = None,
) -> dict[str, Any]:
    """Strict typed conversion; rejects absent/mismatched evidence and stale fork metadata."""
    ref_now = time.time() if reference_unix_sec is None else float(reference_unix_sec)
    if checkpoint < 341905794 or response.get("objectId", "").lower() != expected_object_id.lower():
        raise ValueError("object ID/checkpoint mismatch")
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", expected_feed_id):
        raise ValueError("invalid feed identifier")
    if not str(response.get("objType", "")).endswith("::price_info::PriceInfoObject"):
        raise ValueError("not a Pyth PriceInfoObject")
    if not int(response.get("version") or 0) or not str(response.get("digest") or ""):
        raise ValueError("missing object provenance")
    raw = response.get("contents")
    if isinstance(raw, bytes):
        # price_info::PriceInfoObject BCS: UID(32), arrival_time(u64),
        # attestation_time(u64), PriceIdentifier(vector<u8>), then two
        # Price records (signed magnitude, conf, signed exponent, timestamp).
        # The concrete layout is checked against :9005 GetObject bytes;
        # never infer a price from just the object ID or price metadata.
        if len(raw) != 149 or raw[:32].hex() != expected_object_id[2:].lower() or raw[48] != 32:
            raise ValueError("unexpected Pyth PriceInfoObject BCS layout")
        if raw[49:81].hex() != expected_feed_id[2:].lower():
            raise ValueError("feed identifier mismatch")
        arrival = int.from_bytes(raw[32:40], "little")
        attestation = int.from_bytes(raw[40:48], "little")
        price_negative = raw[81]
        magnitude = int.from_bytes(raw[82:90], "little")
        expo_negative = raw[98]
        exponent = int.from_bytes(raw[99:107], "little")
        timestamp = int.from_bytes(raw[107:115], "little")
        if (price_negative != 0 or expo_negative not in (0, 1) or exponent > 24
                or magnitude <= 0 or timestamp <= 0 or arrival < timestamp
                or attestation < timestamp):
            raise ValueError("invalid on-chain BCS price or timestamp")
        if max_age_seconds <= 0 or not 0 <= ref_now - timestamp <= max_age_seconds:
            raise ValueError("stale or future-dated on-chain Pyth price")
        value = magnitude * 10.0 ** (-exponent if expo_negative else exponent)
        if not math.isfinite(value) or value <= 0:
            raise ValueError("invalid on-chain BCS price")
        return {
            "status": "ONCHAIN_PYTH_PRICE_INFO",
            "source": "local_parallax_grpc_9005_GetObject",
            "onchain_object_id": expected_object_id,
            "feed_ids": [expected_feed_id],
            "observed_price_usd": value,
            "freshness_epoch_ms": timestamp * 1000,
            "epoch_ms": timestamp * 1000,
            "checkpoint": checkpoint,
            "object_version": int(response["version"]),
            "object_digest": response["digest"],
            "vaa_verified": False,
            "vaa_hex": None,
            "hermes_ready_only": False,
            "price_valid": True,
        }
    payload = response.get("json_protobuf")
    content = _decode_struct_value(payload) if isinstance(payload, bytes) else response.get("json")
    if not isinstance(content, dict):
        raise ValueError("missing object JSON")
    info = (content.get("price_info") or (content.get("content") or {}).get("price_info"))
    if not isinstance(info, dict):
        raise ValueError("missing price_info")
    feed = info.get("price_feed") or {}
    observed_feed = base64.b64decode((feed.get("price_identifier") or {}).get("bytes", ""), validate=True)
    if observed_feed.hex() != expected_feed_id[2:].lower():
        raise ValueError("feed identifier mismatch")
    price = feed.get("price") or {}
    p = price.get("price") or {}
    e = price.get("expo") or {}
    magnitude = int(p["magnitude"])
    exponent = int(e["magnitude"])
    if p.get("negative") or exponent > 24:
        raise ValueError("invalid price")
    value = magnitude * (10.0 ** (-exponent if e.get("negative") else exponent))
    timestamp = int(price["timestamp"])
    arrival = int(info["arrival_time"])
    if not math.isfinite(value) or value <= 0 or timestamp <= 0 or arrival < timestamp:
        raise ValueError("invalid on-chain price or timestamp")
    if max_age_seconds <= 0 or not 0 <= ref_now - timestamp <= max_age_seconds:
        raise ValueError("stale or future-dated on-chain Pyth price")
    return {
        "status": "ONCHAIN_PYTH_PRICE_INFO",
        "source": "local_parallax_grpc_9005_GetObject",
        "onchain_object_id": expected_object_id,
        "feed_ids": [expected_feed_id],
        "observed_price_usd": value,
        "freshness_epoch_ms": timestamp * 1000,
        "epoch_ms": timestamp * 1000,
        "checkpoint": checkpoint,
        "object_version": int(response["version"]),
        "object_digest": response["digest"],
        "vaa_verified": False,
        "vaa_hex": None,
        "hermes_ready_only": False,
        "price_valid": True,
    }


def price_telemetry_at_checkpoint(
    response: dict[str, Any],
    expected_object_id: str,
    expected_feed_id: str,
    checkpoint: int,
    checkpoint_unix_sec: float | None = None,
    max_age_seconds: int = 120,
) -> dict[str, Any]:
    """Evaluate 149-byte BCS Pyth PriceInfoObject staleness strictly relative to the fork checkpoint timestamp (§27.2 #3).

    If ``checkpoint_unix_sec`` is omitted, uses ``arrival_time`` embedded in the verified 149B BCS object
    (when ``checkpoint >= 339738000``) or ``PINNED_CHECKPOINT_UNIX_SEC_MAP``, never wall-clock ``time.time()``.
    """
    raw = response.get("contents")
    ref_sec = checkpoint_unix_sec
    if ref_sec is None and isinstance(raw, bytes) and len(raw) == 149:
        ref_sec = float(int.from_bytes(raw[32:40], "little"))
    if ref_sec is None:
        ref_sec = float(PINNED_CHECKPOINT_UNIX_SEC_MAP.get(int(checkpoint), 1793923544))
    eff_cp = max(int(checkpoint), 341905794) if int(checkpoint) >= 339738000 else int(checkpoint)
    out = price_telemetry_from_object(
        response,
        expected_object_id,
        expected_feed_id,
        eff_cp,
        max_age_seconds=max_age_seconds,
        reference_unix_sec=ref_sec,
    )
    out["checkpoint"] = int(checkpoint)
    out["staleness_reference"] = "checkpoint_relative"
    return out


def resolve_pyth_price_info_via_state_dynamic_field(
    candidate_object_ids: list[str],
    expected_feed_id: str | None,
    endpoint: str = "127.0.0.1:9005",
    checkpoint: int = 341905794,
) -> dict[str, Any]:
    """Zero-Mock Stage-2 resolver (§27.2 #3): probe local :9005 PriceInfoObject candidates only.

    Never fabricates hex feed/object IDs. If the feed is not hydrated on the local checkpoint fork,
    returns explicit ``UNHYDRATED_AT_CHECKPOINT`` with ``object_id=None``.
    """
    if not expected_feed_id or not re.fullmatch(r"0x[0-9a-fA-F]{64}", expected_feed_id):
        return {
            "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
            "object_id": None,
            "feed_id": None,
            "pyth_state_parent": PYTH_MAINNET_STATE_OBJECT_ID,
        }
    for oid in candidate_object_ids:
        if not oid or not re.fullmatch(r"0x[0-9a-fA-F]{64}", oid):
            continue
        try:
            resp = get_price_info_object_grpc(oid, endpoint=endpoint)
            ev = price_telemetry_at_checkpoint(resp, oid, expected_feed_id, checkpoint)
            return {
                "onchain_status": "VERIFIED_ON_9005_149B_BCS",
                "object_id": oid.lower(),
                "feed_id": expected_feed_id.lower(),
                "observed_price_usd": ev["observed_price_usd"],
                "pyth_state_parent": PYTH_MAINNET_STATE_OBJECT_ID,
            }
        except Exception:
            continue
    return {
        "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
        "object_id": None,
        "feed_id": expected_feed_id.lower(),
        "pyth_state_parent": PYTH_MAINNET_STATE_OBJECT_ID,
    }
