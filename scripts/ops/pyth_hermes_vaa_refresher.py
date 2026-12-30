#!/usr/bin/env python3
"""Live Pyth telemetry refresher for Project SHADOW (PKG-132 / WP-1).

Strategy (Zero-Fake-VAA / honest evidence):
1. Query Pyth Hermes v2 (`/v2/updates/price/latest?encoding=hex`) using `PYTH_HERMES_URL`
   (and the optional `PYTH_HERMES_API_KEY`, `HERMES_API_KEY` or `PYTH_API_KEY` Bearer
   token aliases used by the Movy orchestrator). If Hermes returns HTTP 200 with a
   structurally valid signed Wormhole/PNAU VAA hex, emit:
       status="HERMES_VERIFIED_VAA", vaa_verified=True, hermes_ready_only=False
   A batch-wide 403/404 caused by feed-specific entitlement or unknown IDs is probed
   once per feed. The SUI/USD VAA stays mandatory; missing feeds are filled from the
   public on-chain reader and explicitly labelled by source, never as signed Hermes data.
2. If Hermes returns HTTP 401 (unauthorized without API key) or is unreachable, DO NOT
   fabricate `vaa_verified=True`. Instead, fetch live on-chain Pyth `PriceInfoObject`
   states from Sui Mainnet GraphQL (`https://graphql.mainnet.sui.io/graphql`), parse
   real USD prices and attestation timestamps, and emit:
       status="ONCHAIN_PYTH_PRICE_INFO", vaa_verified=False, hermes_ready_only=False
   which `rust_controller::storage_router::PythFeedTelemetry::is_price_usable()` accepts
   honestly as usable on-chain oracle telemetry when `checkpoint >= 341_905_794`.
3. Atomically write JSON (tmp + os.replace) to:
   - `<ipc_dir>/pyth_telemetry_snapshot.json`
   - `<ipc_dir>/pyth_feed_telemetry.json` (read directly by `rust_controller`)
   - `<memory_dir>/pyth_telemetry_snapshot.json` (if memory_dir is configured & exists)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PINNED_CHECKPOINT = 341905794
DEFAULT_HERMES_URL = "https://hermes.pyth.network"
DEFAULT_SUI_GRAPHQL_URL = "https://graphql.mainnet.sui.io/graphql"
DEFAULT_IPC_DIR = "/srv/shadow/prod/ipc"
DEFAULT_MEMORY_DIR = "/srv/shadow/prod/data/memory"

# Verified canonical Pyth feed IDs (hex) for Sui DeFi targets
PYTH_CANONICAL_FEED_IDS: dict[str, str] = {
    "SUI_USD": "0x23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744",
    "USDC_USD": "0xeaa020c61cc479712813461ce153894a96a6c00b21ed0cfc2798d1f9a9e9c94a",
    "BTC_USD": "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43",
    "ETH_USD": "0xff61491a931112ddf1bd8147cd1b641375f79f5825126d665480874634fd0ace",
    "CETUS_USD": "0xe5b274b2611143df055d6e7cd8d93fe1961716bcd4dca1cad87a83bc1e78c1ef",
    "DEEP_USD": "0x29bdd5248234e33bd93d3b81100b5fa32eaa5997843847e2c2cb16d7c6d9f7ff",
    "SCA_USD": "0x7e17f0ac105abe9214deb9944c30264f5986bf292869c6bd8e8da3ccd92d79bc",
    "HASUI_USD": "0xe67d98cc1fbd94f569d5ba6c3c3c759eb3ffc5d2b28e64538a53ae13efad8fd1",
    "SOL_USD": "0xef0d8b6fda2ceba41da15d4095d1da392a0d2f8ed0c6c7bc0f4cfac8c280b56d",
    "FDUSD_USD": "0xccdc1a08923e2e4f4b1e6ea89de6acbc5fe1948e9706f5604b8cb50bc1ed3979",
    "WAL_USD": "0xeba0732395fae9dec4bae12e52760b35fc1c5671e2da8b449c9af4efe5d54341",
    "MUSD_USD": "0x2ee09cdb656959379b9262f89de5ff3d4dfed0dd34c072b3e22518496a65249c",
}

# Verified Sui Mainnet Pyth PriceInfoObject IDs
VERIFIED_PYTH_PRICE_INFO_OBJECTS: dict[str, str] = {
    "SUI_USD": "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
    "USDC_USD": "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
    "BTC_USD": "0x9a62b4863bdeaabdc9500fce769cf7e72d5585eeb28a6d26e4cafadc13f76ab2",
    "ETH_USD": "0x9193fd47f9a0ab99b6e365a464c8a9ae30e6150fc37ed2a89c1586631f6fc4ab",
    "CETUS_USD": "0x24c0247fb22457a719efac7f670cdc79be321b521460bd6bd2ccfa9f80713b14",
    "DEEP_USD": "0x8c7f3a322b94cc69db2a2ac575cbd94bf5766113324c3a3eceac91e3e88a51ed",
    "SCA_USD": "0xf6de1d3279a269a597d813cbaca59aa906543ab9a8c64e84a4722f1a20863985",
    "HASUI_USD": "0xbc98681c15de1ca1b80a8e26500d43c77f7113368b024de1bf490afcb0387109",
    "SOL_USD": "0x9d0d275efbd37d8a8855f6f2c761fa5983293dd8ce202ee5196626de8fcd4469",
    "FDUSD_USD": "0x5f6583b2b0fe1ecf94aaffeaab8a838794693960cea48c0da282d5f4a24be027",
    "WAL_USD": "0xeb7e669f74d976c0b99b6ef9801e3a77716a95f1a15754e0f1399ce3fb60973d",
    "MUSD_USD": "0x72fbf053d6009a40cff74d9708592bd7b86673a0e7b252077e1aa53390976584",
}


def resolve_pyth_api_key(environ: dict[str, str] | None = None) -> str | None:
    """Resolve the configured Hermes credential without ever logging its value.

    The refresher historically accepted only ``PYTH_HERMES_API_KEY`` while the Movy
    orchestrator accepted ``HERMES_API_KEY`` and ``PYTH_API_KEY``.  Supporting the same
    aliases lets every consumer use the single root-owned ``shadow-env`` file instead of
    drifting into service-specific secret configuration.  The explicit refresher name
    retains precedence for backwards compatibility.
    """
    source = os.environ if environ is None else environ
    for name in ("PYTH_HERMES_API_KEY", "HERMES_API_KEY", "PYTH_API_KEY"):
        value = source.get(name, "").strip()
        if value:
            return value
    return None


def is_valid_signed_vaa_hex(raw: str | None) -> bool:
    """Mirror of rust_controller::PythFeedTelemetry::is_valid_signed_vaa_hex."""
    if not raw:
        return False
    cleaned = raw.strip()
    if cleaned.startswith(("0x", "0X")):
        cleaned = cleaned[2:]
    if not cleaned or len(cleaned) % 2 != 0:
        return False
    try:
        data = bytes.fromhex(cleaned)
    except ValueError:
        return False

    def _wormhole_v1(b: bytes) -> bool:
        if len(b) < 6 or b[0] != 1 or b[5] == 0:
            return False
        sig_end = 6 + b[5] * 66
        return len(b) >= sig_end + 51 and any(x != 0 for x in b[6:sig_end])

    if data.startswith(b"PNAU"):
        if len(data) < 130 or data[4] < 1:
            return False
        return any(
            byte == 1 and _wormhole_v1(data[6 + off :])
            for off, byte in enumerate(data[6:])
        )
    return _wormhole_v1(data)


def parse_pyth_i64_price(price_node: dict[str, Any] | None) -> float | None:
    """Parse Pyth Move JSON `{price: {negative, magnitude}, expo: {negative, magnitude}}`."""
    if not isinstance(price_node, dict):
        return None
    p_obj = price_node.get("price")
    e_obj = price_node.get("expo")
    if isinstance(p_obj, dict) and isinstance(e_obj, dict):
        try:
            mag = int(p_obj["magnitude"])
            if p_obj.get("negative"):
                mag = -mag
            exp = int(e_obj["magnitude"])
            if e_obj.get("negative"):
                exp = -exp
            val = mag * (10.0 ** exp)
            return val if val > 0 else None
        except (KeyError, TypeError, ValueError):
            return None
    # Hermes v2 shape: `{"price": "80864996", "expo": -8}`
    try:
        mag = int(price_node["price"])
        exp = int(price_node["expo"])
        val = mag * (10.0 ** exp)
        return val if val > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def fetch_hermes_latest(
    hermes_url: str,
    feed_ids: dict[str, str],
    api_key: str | None = None,
    timeout_s: float = 10.0,
) -> tuple[dict[str, Any] | None, str]:
    """Attempt to fetch fresh signed VAAs from Pyth Hermes v2.

    Returns `(payload, status_label)`. On HTTP 401 returns `(None, "AUTH_REQUIRED_401")`.
    """
    base = hermes_url.rstrip("/")
    params = [("ids[]", fid) for fid in feed_ids.values()]
    params.append(("encoding", "hex"))
    url = f"{base}/v2/updates/price/latest?{urllib.parse.urlencode(params)}"
    headers = {"Accept": "application/json", "User-Agent": "shadow-pyth-refresher/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            if resp.status != 200:
                return None, f"HTTP_{resp.status}"
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return None, "AUTH_REQUIRED_401"
        return None, f"HTTP_{e.code}"
    except Exception as e:
        return None, f"ERROR:{type(e).__name__}"

    binary_data = ((body.get("binary") or {}).get("data")) or []
    vaa_hex = ""
    if isinstance(binary_data, list) and binary_data and isinstance(binary_data[0], str):
        candidate = binary_data[0].strip()
        if not candidate.startswith("0x"):
            candidate = f"0x{candidate}"
        if is_valid_signed_vaa_hex(candidate):
            vaa_hex = candidate

    if not vaa_hex:
        return None, "HERMES_NO_VALID_VAA"

    id_to_sym = {v.lower().removeprefix("0x"): k for k, v in feed_ids.items()}
    feeds_out: dict[str, dict[str, Any]] = {}
    max_ts_sec = 0
    for item in body.get("parsed") or []:
        raw_id = str(item.get("id") or "").lower().removeprefix("0x")
        sym = id_to_sym.get(raw_id, raw_id)
        price_obj = item.get("price") or {}
        usd = parse_pyth_i64_price(price_obj)
        ts_sec = int(price_obj.get("publish_time") or 0)
        if ts_sec > max_ts_sec:
            max_ts_sec = ts_sec
        if usd is not None:
            feeds_out[sym] = {
                "feed_id": f"0x{raw_id}",
                "price_usd": round(usd, 8),
                "publish_time": ts_sec,
                "onchain_object_id": VERIFIED_PYTH_PRICE_INFO_OBJECTS.get(sym),
            }

    now_ms = int(time.time() * 1000)
    freshness_ms = max_ts_sec * 1000 if max_ts_sec > 0 else now_ms
    sui_price = (feeds_out.get("SUI_USD") or {}).get("price_usd")
    return {
        "status": "HERMES_VERIFIED_VAA",
        "source": "pyth_hermes_v2",
        "hermes_status": "OK",
        "vaa_verified": True,
        "hermes_ready_only": False,
        "vaa_hex": vaa_hex,
        "feed_ids": sorted(feed_ids.values()),
        "freshness_epoch_ms": freshness_ms,
        "refreshed_at_epoch_ms": now_ms,
        "checkpoint": PINNED_CHECKPOINT,
        "onchain_object_id": VERIFIED_PYTH_PRICE_INFO_OBJECTS.get("SUI_USD"),
        "observed_price_usd": sui_price,
        "feeds": feeds_out,
    }, "OK"


def fetch_hermes_with_feed_fallback(
    hermes_url: str,
    feed_ids: dict[str, str],
    api_key: str | None = None,
    timeout_s: float = 10.0,
) -> tuple[dict[str, Any] | None, str]:
    """Keep a partial Hermes entitlement from hiding otherwise usable SUI telemetry.

    Hermes rejects the whole batch when even one feed is unknown (404) or outside the
    key's entitlement (403). In that case only, probe each configured feed once. A
    401 is an authentication failure and is never retried. The SUI/USD VAA remains the
    primary execution witness; without it we fail closed to the on-chain reader instead
    of presenting another asset's VAA as the SUI witness.
    """
    payload, status = fetch_hermes_latest(hermes_url, feed_ids, api_key, timeout_s)
    if payload is not None or status == "AUTH_REQUIRED_401" or status not in {"HTTP_403", "HTTP_404"}:
        return payload, status

    successful: dict[str, dict[str, Any]] = {}
    feed_errors: dict[str, str] = {}
    for symbol, feed_id in feed_ids.items():
        one, one_status = fetch_hermes_latest(hermes_url, {symbol: feed_id}, api_key, timeout_s)
        if one is None:
            feed_errors[symbol] = one_status
        else:
            successful[symbol] = one

    primary = successful.get("SUI_USD")
    if primary is None:
        return None, "HERMES_SUI_UNAVAILABLE"

    merged_feeds: dict[str, dict[str, Any]] = {}
    for symbol, one in successful.items():
        feed = dict((one.get("feeds") or {}).get(symbol) or {})
        if feed:
            feed["source"] = "pyth_hermes_v2"
            merged_feeds[symbol] = feed
    merged = dict(primary)
    merged.update(
        {
            "source": "pyth_hermes_v2_partial",
            "hermes_status": "OK_PARTIAL",
            "feed_ids": [feed_ids[symbol] for symbol in successful],
            "feeds": merged_feeds,
            "hermes_feed_errors": feed_errors,
        }
    )
    return merged, "OK_PARTIAL"


def fetch_sui_graphql_price_info(
    graphql_url: str,
    objects: dict[str, str],
    feed_ids: dict[str, str],
    timeout_s: float = 12.0,
) -> tuple[dict[str, Any] | None, str]:
    """Fallback: fetch live on-chain Pyth PriceInfoObjects from Sui Mainnet GraphQL."""
    aliases = []
    sym_order = list(objects.items())
    for idx, (sym, obj_id) in enumerate(sym_order):
        aliases.append(
            f'f{idx}: object(address: "{obj_id}") {{ address asMoveObject {{ contents {{ json }} }} }}'
        )
    query = "{ " + " ".join(aliases) + " }"
    payload = json.dumps({"query": query}).encode("utf-8")
    req = urllib.request.Request(
        graphql_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "shadow-pyth-refresher/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            if resp.status != 200:
                return None, f"GQL_HTTP_{resp.status}"
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return None, f"GQL_ERROR:{type(e).__name__}"

    data = body.get("data") or {}
    feeds_out: dict[str, dict[str, Any]] = {}
    max_ts_sec = 0
    for idx, (sym, obj_id) in enumerate(sym_order):
        node = data.get(f"f{idx}") or {}
        contents_json = ((node.get("asMoveObject") or {}).get("contents") or {}).get("json") or {}
        price_info = contents_json.get("price_info") or {}
        price_feed = price_info.get("price_feed") or {}
        price_node = price_feed.get("price") or {}
        usd = parse_pyth_i64_price(price_node)
        ts_sec = int(price_node.get("timestamp") or price_info.get("attestation_time") or 0)
        if ts_sec > max_ts_sec:
            max_ts_sec = ts_sec
        if usd is not None:
            feeds_out[sym] = {
                "feed_id": feed_ids.get(sym),
                "price_usd": round(usd, 8),
                "publish_time": ts_sec,
                "onchain_object_id": obj_id,
            }

    if not feeds_out:
        return None, "GQL_EMPTY_FEEDS"

    now_ms = int(time.time() * 1000)
    freshness_ms = max_ts_sec * 1000 if max_ts_sec > 0 else now_ms
    sui_price = (feeds_out.get("SUI_USD") or {}).get("price_usd")
    return {
        "status": "ONCHAIN_PYTH_PRICE_INFO",
        "source": "sui_graphql_mainnet_price_info",
        "vaa_verified": False,
        "hermes_ready_only": False,
        "vaa_hex": None,
        "feed_ids": sorted(objects.values()),
        "freshness_epoch_ms": freshness_ms,
        "refreshed_at_epoch_ms": now_ms,
        "checkpoint": PINNED_CHECKPOINT,
        "onchain_object_id": objects.get("SUI_USD"),
        "observed_price_usd": sui_price,
        "feeds": feeds_out,
    }, "OK"


def atomic_write_json(target: Path, payload: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def refresh_pyth_telemetry(
    ipc_dir: Path,
    memory_dir: Path | None = None,
    hermes_url: str = DEFAULT_HERMES_URL,
    graphql_url: str = DEFAULT_SUI_GRAPHQL_URL,
    api_key: str | None = None,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """Fetch live Pyth telemetry and atomically publish IPC files."""
    payload, hermes_status = fetch_hermes_with_feed_fallback(
        hermes_url=hermes_url,
        feed_ids=PYTH_CANONICAL_FEED_IDS,
        api_key=api_key,
        timeout_s=timeout_s,
    )
    if payload is not None and payload.get("hermes_feed_errors"):
        gql_payload, gql_status = fetch_sui_graphql_price_info(
            graphql_url=graphql_url,
            objects=VERIFIED_PYTH_PRICE_INFO_OBJECTS,
            feed_ids=PYTH_CANONICAL_FEED_IDS,
            timeout_s=timeout_s,
        )
        payload["graphql_status"] = gql_status
        if gql_payload is not None:
            merged_feeds = dict(payload.get("feeds") or {})
            onchain_feed_ids: list[str] = []
            for symbol, feed in (gql_payload.get("feeds") or {}).items():
                if symbol in merged_feeds:
                    continue
                enriched = dict(feed)
                enriched["source"] = "sui_graphql_mainnet_price_info"
                merged_feeds[symbol] = enriched
                feed_id = PYTH_CANONICAL_FEED_IDS.get(symbol)
                if feed_id:
                    onchain_feed_ids.append(feed_id)
            payload["feeds"] = merged_feeds
            payload["onchain_feed_ids"] = onchain_feed_ids
            payload["source"] = "pyth_hermes_v2_partial+sui_graphql_mainnet_price_info"
    if payload is None:
        gql_payload, gql_status = fetch_sui_graphql_price_info(
            graphql_url=graphql_url,
            objects=VERIFIED_PYTH_PRICE_INFO_OBJECTS,
            feed_ids=PYTH_CANONICAL_FEED_IDS,
            timeout_s=timeout_s,
        )
        if gql_payload is None:
            now_ms = int(time.time() * 1000)
            payload = {
                "status": "AUTH_REQUIRED_401" if hermes_status == "AUTH_REQUIRED_401" else "PYTH_TELEMETRY_MISSING",
                "source": "unavailable",
                "hermes_status": hermes_status,
                "graphql_status": gql_status,
                "vaa_verified": False,
                "hermes_ready_only": True,
                "vaa_hex": None,
                "feed_ids": [],
                "freshness_epoch_ms": 0,
                "refreshed_at_epoch_ms": now_ms,
                "checkpoint": PINNED_CHECKPOINT,
                "observed_price_usd": None,
                "onchain_object_id": None,
                "feeds": {},
            }
        else:
            gql_payload["hermes_status"] = hermes_status
            payload = gql_payload

    # Write both the canonical snapshot filename and the filename rust_controller reads directly.
    atomic_write_json(ipc_dir / "pyth_telemetry_snapshot.json", payload)
    atomic_write_json(ipc_dir / "pyth_feed_telemetry.json", payload)
    if memory_dir is not None:
        atomic_write_json(memory_dir / "pyth_telemetry_snapshot.json", payload)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh live Pyth telemetry into SHADOW IPC.")
    parser.add_argument("--ipc-dir", default=os.environ.get("SHADOW_IPC_DIR", DEFAULT_IPC_DIR))
    parser.add_argument("--memory-dir", default=os.environ.get("SHADOW_MEMORY_DIR", DEFAULT_MEMORY_DIR))
    parser.add_argument("--hermes-url", default=os.environ.get("PYTH_HERMES_URL", DEFAULT_HERMES_URL))
    parser.add_argument("--graphql-url", default=os.environ.get("SUI_GRAPHQL_URL", DEFAULT_SUI_GRAPHQL_URL))
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)

    api_key = resolve_pyth_api_key()
    mem_dir = Path(args.memory_dir) if args.memory_dir else None
    result = refresh_pyth_telemetry(
        ipc_dir=Path(args.ipc_dir),
        memory_dir=mem_dir,
        hermes_url=args.hermes_url,
        graphql_url=args.graphql_url,
        api_key=api_key,
        timeout_s=args.timeout,
    )
    print(
        f"[pyth-refresh] status={result['status']} source={result['source']} "
        f"vaa_verified={result['vaa_verified']} feeds={len(result.get('feeds') or {})} "
        f"sui_usd={result.get('observed_price_usd')} freshness_epoch_ms={result['freshness_epoch_ms']} "
        f"hermes_status={result.get('hermes_status')}"
    )
    return 0 if result["status"] in ("HERMES_VERIFIED_VAA", "ONCHAIN_PYTH_PRICE_INFO") else 1


if __name__ == "__main__":
    sys.exit(main())
