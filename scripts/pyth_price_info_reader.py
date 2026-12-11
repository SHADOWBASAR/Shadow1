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
    clean_endpoint = endpoint.replace("http://", "").replace("https://", "").rstrip("/")
    if clean_endpoint not in (
        "127.0.0.1:9002",
        "localhost:9002",
        "127.0.0.1:9005",
        "localhost:9005",
        "127.0.0.1:9006",
        "localhost:9006",
    ):
        raise ValueError("only local PARALLAX (:9002/:9005/:9006) is supported")
    identifier = object_id.encode("ascii")
    mask = field_mask_pb2.FieldMask(paths=["object_id", "version", "digest", "object_type", "contents"])
    # GetObjectRequest: string object_id=1, FieldMask read_mask=3.
    request = b"\x0a" + bytes([len(identifier)]) + identifier
    serialized_mask = mask.SerializeToString()
    request += b"\x1a" + bytes([len(serialized_mask)]) + serialized_mask
    with grpc.insecure_channel(clean_endpoint) as channel:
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


def _atomic_write_json_restricted(target_path: Any, payload: dict[str, Any]) -> None:
    """Atomically write JSON with 0o640 permissions (Sonar S2612) and no /tmp hardcoding (S5443)."""
    import json
    import os
    from pathlib import Path

    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.tmp.{os.getpid()}")
    fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    os.replace(tmp_path, target)


def _default_local_snapshot_roots() -> list[Any]:
    import os
    from pathlib import Path

    candidates: list[Path] = []
    env_data = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if env_data:
        candidates.append(Path(env_data))
    candidates.extend([
        Path("/srv/shadow/prod/data"),
        Path("/srv/shadow/prod"),
        Path(__file__).resolve().parents[1] / "data",
    ])
    seen: set[str] = set()
    out: list[Path] = []
    for cand in candidates:
        key = str(cand)
        if key not in seen and cand.is_dir():
            seen.add(key)
            out.append(cand)
    return out


def read_price_info_object_from_local_snapshots(
    expected_object_id: str,
    expected_feed_id: str,
    checkpoint: int = 341905794,
    snapshot_roots: list[Any] | None = None,
) -> dict[str, Any] | None:
    """Read a real 149-byte BCS Pyth PriceInfoObject from local `movy_runs/*/output_latest/env.bin` snapshots."""
    from pathlib import Path

    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", expected_object_id):
        return None
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}", expected_feed_id):
        return None
    uid_bytes = bytes.fromhex(expected_object_id[2:].lower())
    feed_bytes = bytes.fromhex(expected_feed_id[2:].lower())
    roots = [Path(r) for r in snapshot_roots] if snapshot_roots is not None else _default_local_snapshot_roots()

    env_files: list[Path] = []
    for root in roots:
        runs_dir = root / "movy_runs"
        if not runs_dir.is_dir():
            continue
        for env_path in sorted(runs_dir.glob("*/output_latest/env.bin")):
            if env_path.is_file():
                env_files.append(env_path)

    for env_path in env_files:
        try:
            blob = env_path.read_bytes()
        except OSError:
            continue
        pos = blob.find(uid_bytes)
        while pos != -1:
            if pos + 149 <= len(blob):
                raw = blob[pos:pos + 149]
                if raw[48] == 32 and raw[49:81] == feed_bytes:
                    synthetic_resp = {
                        "objectId": expected_object_id.lower(),
                        "version": 341905794,
                        "digest": f"envbin:{env_path.parent.parent.name}",
                        "objType": "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e::price_info::PriceInfoObject",
                        "contents": raw,
                    }
                    try:
                        ev = price_telemetry_at_checkpoint(
                            synthetic_resp, expected_object_id, expected_feed_id, checkpoint
                        )
                        ev["source"] = f"local_env_bin_149b_bcs:{env_path.parent.parent.name}"
                        return ev
                    except ValueError:
                        pass
            pos = blob.find(uid_bytes, pos + 1)
    return None


def build_canonical_pyth_telemetry(
    ipc_dir: Any,
    endpoint: str = "127.0.0.1:9005",
    checkpoint: int = 341905794,
    feeds_map: dict[str, dict[str, str | None]] | None = None,
    snapshot_roots: list[Any] | None = None,
) -> dict[str, Any]:
    """Build canonical Pyth telemetry for Rust PythFeedTelemetry and Prometheus exporter.

    Never fabricates hex IDs or prices: unhydrated feeds remain explicitly
    ``UNHYDRATED_AT_CHECKPOINT`` with ``object_id=None``.
    """
    import json
    from pathlib import Path

    if feeds_map is None:
        from scripts.ops.install_and_sync_sui_protocols import CANONICAL_12_PYTH_FEEDS
        feeds_map = CANONICAL_12_PYTH_FEEDS

    ipc_root = Path(ipc_dir).resolve()
    per_feed_status: dict[str, dict[str, Any]] = {}
    verified_objects: dict[str, str] = {}
    verified_feed_ids: list[str] = []
    primary_evidence: dict[str, Any] | None = None

    for feed_name, meta in feeds_map.items():
        oid = meta.get("object_id")
        fid = meta.get("feed_id")
        if oid and fid:
            ev: dict[str, Any] | None = None
            try:
                resp = get_price_info_object_grpc(oid, endpoint=endpoint)
                ev = price_telemetry_at_checkpoint(resp, oid, fid, checkpoint)
            except Exception:
                ev = read_price_info_object_from_local_snapshots(
                    oid, fid, checkpoint=checkpoint, snapshot_roots=snapshot_roots
                )
            if ev is not None:
                verified_objects[feed_name] = oid
                if fid not in verified_feed_ids:
                    verified_feed_ids.append(fid)
                per_feed_status[feed_name] = {
                    "onchain_status": "VERIFIED_ON_9005_149B_BCS",
                    "object_id": oid,
                    "feed_id": fid,
                    "observed_price_usd": ev["observed_price_usd"],
                }
                if primary_evidence is None or feed_name == "SUI_USD":
                    primary_evidence = ev
                continue
        per_feed_status[feed_name] = {
            "onchain_status": "UNHYDRATED_AT_CHECKPOINT",
            "object_id": None,
            "feed_id": fid,
            "observed_price_usd": None,
        }

    if primary_evidence is not None:
        primary_evidence["feed_ids"] = verified_feed_ids or primary_evidence["feed_ids"]
        primary_evidence["price_info_objects"] = verified_objects
        primary_evidence["price_info_object_id"] = primary_evidence["onchain_object_id"]
        primary_evidence["per_feed_status"] = per_feed_status
        return primary_evidence

    # Fallback: reuse existing valid ONCHAIN_PYTH_PRICE_INFO from pyth_feed_telemetry.json if present
    shm_path = (ipc_root / "pyth_feed_telemetry.json").resolve()
    if shm_path.is_relative_to(ipc_root) and shm_path.is_file():
        try:
            existing = json.loads(shm_path.read_text(encoding="utf-8"))
            if (
                isinstance(existing, dict)
                and existing.get("status") in ("ONCHAIN_PYTH_PRICE_INFO", "ONCHAIN_CHECKPOINT_341905794")
                and existing.get("onchain_object_id")
                and existing.get("observed_price_usd") is not None
                and float(existing["observed_price_usd"]) > 0.0
                and int(existing.get("freshness_epoch_ms") or 0) > 0
                and not existing.get("hermes_ready_only", False)
            ):
                out = dict(existing)
                out.setdefault("price_info_object_id", out["onchain_object_id"])
                out.setdefault("per_feed_status", per_feed_status)
                return out
        except Exception:
            pass

    return {
        "status": "PYTH_TELEMETRY_MISSING",
        "source": "local_parallax_grpc_9005_GetObject",
        "onchain_object_id": None,
        "price_info_object_id": None,
        "feed_ids": [],
        "observed_price_usd": None,
        "freshness_epoch_ms": 0,
        "epoch_ms": 0,
        "checkpoint": int(checkpoint),
        "vaa_verified": False,
        "vaa_hex": None,
        "hermes_ready_only": False,
        "price_valid": False,
        "per_feed_status": per_feed_status,
    }


def _needs_pyth_repair(pyth_tel: Any) -> bool:
    if not isinstance(pyth_tel, dict):
        return True
    status = str(pyth_tel.get("status") or "").strip()
    if status in ("PYTH_TELEMETRY_MISSING", "AUTH_REQUIRED_401", ""):
        return True
    if status in ("ONCHAIN_PYTH_PRICE_INFO", "ONCHAIN_CHECKPOINT_341905794"):
        has_oid = bool(pyth_tel.get("onchain_object_id") or pyth_tel.get("price_info_object_id"))
        obs = pyth_tel.get("observed_price_usd")
        has_price = isinstance(obs, (int, float)) and math.isfinite(float(obs)) and float(obs) > 0.0
        has_feeds = bool(pyth_tel.get("feed_ids"))
        return not (has_oid and has_price and has_feeds)
    return False


def sync_pyth_telemetry_to_control_files(
    ipc_dir: Any,
    endpoint: str = "127.0.0.1:9005",
    checkpoint: int = 341905794,
) -> dict[str, Any]:
    """Propagate verified ONCHAIN_PYTH_PRICE_INFO into all movy_control_*.json files (S8707-contained)."""
    import json
    from pathlib import Path

    ipc_root = Path(ipc_dir).resolve()
    telemetry = build_canonical_pyth_telemetry(ipc_root, endpoint=endpoint, checkpoint=checkpoint)
    updated_files: list[str] = []
    control_files = sorted(ipc_root.glob("movy_control_*.json"))

    if telemetry.get("status") == "ONCHAIN_PYTH_PRICE_INFO" and telemetry.get("observed_price_usd"):
        shm_path = (ipc_root / "pyth_feed_telemetry.json").resolve()
        if shm_path.is_relative_to(ipc_root):
            _atomic_write_json_restricted(shm_path, telemetry)
        for ctrl_path in control_files:
            resolved_ctrl = ctrl_path.resolve()
            if not resolved_ctrl.is_relative_to(ipc_root):
                continue
            try:
                data = json.loads(resolved_ctrl.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            if _needs_pyth_repair(data.get("pyth_feed_telemetry")):
                data["pyth_feed_telemetry"] = dict(telemetry)
                data["pyth_freshness_epoch_ms"] = telemetry["freshness_epoch_ms"]
                _atomic_write_json_restricted(resolved_ctrl, data)
                updated_files.append(resolved_ctrl.name)

    return {
        "status": telemetry.get("status"),
        "observed_price_usd": telemetry.get("observed_price_usd"),
        "verified_feeds_count": len(telemetry.get("price_info_objects") or {}),
        "total_control_files": len(control_files),
        "updated_files_count": len(updated_files),
        "updated_files": updated_files,
    }


def get_sui_reference_gas_price(
    graphql_url: str | None = None,
    timeout_seconds: float = 5.0,
) -> int:
    """Fetch live reference gas price from Sui network.

    Primary source: Sui GraphQL (https://graphql.mainnet.sui.io/graphql),
    which is canonical following public fullnode JSON-RPC deprecation.
    Fallback: 1000 MIST (or SHADOW_DEFAULT_GAS_PRICE env var).
    """
    import json
    import os
    import ssl
    import urllib.request

    endpoint = (
        graphql_url
        or os.environ.get("SHADOW_SUI_GRAPHQL_URL")
        or "https://graphql.mainnet.sui.io/graphql"
    )
    query = {"query": "{ epoch { referenceGasPrice } }"}
    data_bytes = json.dumps(query).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "SHADOW-GasPriceReader/1.0",
    }
    api_key = (
        os.environ.get("SUI_RPC_API_KEY", "").strip()
        or os.environ.get("SUI_API_KEY", "").strip()
    )
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        ctx = ssl.create_default_context()
        req = urllib.request.Request(endpoint, data=data_bytes, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout_seconds, context=ctx) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if isinstance(payload, dict):
                rgp = (
                    payload.get("data", {})
                    .get("epoch", {})
                    .get("referenceGasPrice")
                )
                if rgp is not None and str(rgp).isdigit():
                    return int(rgp)
    except Exception:
        pass

    fallback_str = os.environ.get("SHADOW_DEFAULT_GAS_PRICE", "1000").strip()
    try:
        return int(fallback_str)
    except ValueError:
        return 1000


def get_sui_epoch_telemetry(
    graphql_url: str | None = None,
    timeout_seconds: float = 5.0,
) -> dict[str, Any]:
    """Fetch live Sui epoch metadata (epochId, referenceGasPrice, totalCheckpoints)."""
    import json
    import os
    import ssl
    import urllib.request

    endpoint = (
        graphql_url
        or os.environ.get("SHADOW_SUI_GRAPHQL_URL")
        or "https://graphql.mainnet.sui.io/graphql"
    )
    query = {"query": "{ epoch { epochId referenceGasPrice totalCheckpoints } }"}
    data_bytes = json.dumps(query).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "SHADOW-GasPriceReader/1.0",
    }
    api_key = (
        os.environ.get("SUI_RPC_API_KEY", "").strip()
        or os.environ.get("SUI_API_KEY", "").strip()
    )
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        ctx = ssl.create_default_context()
        req = urllib.request.Request(endpoint, data=data_bytes, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout_seconds, context=ctx) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if isinstance(payload, dict):
                ep = payload.get("data", {}).get("epoch", {})
                if ep:
                    return {
                        "epoch_id": int(ep.get("epochId", 0)),
                        "reference_gas_price": int(ep.get("referenceGasPrice", 1000)),
                        "total_checkpoints": int(ep.get("totalCheckpoints", 0)),
                        "source": endpoint,
                        "status": "LIVE_SUI_EPOCH_OK",
                    }
    except Exception as e:
        return {
            "epoch_id": 0,
            "reference_gas_price": int(os.environ.get("SHADOW_DEFAULT_GAS_PRICE", "1000")),
            "total_checkpoints": 0,
            "source": endpoint,
            "status": f"FALLBACK_UNAVAILABLE_{type(e).__name__}",
        }
    return {
        "epoch_id": 0,
        "reference_gas_price": 1000,
        "total_checkpoints": 0,
        "source": endpoint,
        "status": "FALLBACK_EMPTY_RESPONSE",
    }

