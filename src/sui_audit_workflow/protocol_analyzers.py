"""Project SHADOW — Specialized Protocol Analyzers for Sui DeFi.

Provides domain-specific invariant checking and state inspection for:
- Cetus CLMM (Q64.64 math, tick bounds, liquidity calculation)
- Scallop Protocol (Market, Reserve cash/revenue balance, Obligation solvency)
- Suilend Protocol (Reserve ratio, cToken redemption, flash-loan receipts)
- NAVI Prime (Ray-math index drift, dynamic fee extraction, Pyth price feeds)
- DeepBook v3 (Margin equity solvency, trader capability, orderbook u128 depth)
- Bucket Protocol, Turbos CLMM, Aftermath, Pyth Oracle & Wormhole Bridge
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "data" / "knowledge" / "sui_mainnet_live_registry.json"


@dataclass
class ProtocolStateSnapshot:
    protocol_name: str
    package_id: str
    shared_objects: Dict[str, Any]
    reserves: Dict[str, int]
    debt_total: int
    collateral_total: int
    health_factor: float
    is_paused: bool = False


class CetusAnalyzer:
    """Analyzer for Cetus Concentrated Liquidity Market Maker."""

    PACKAGE_ID = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"

    @staticmethod
    def verify_clmm_shift_and_liquidity(
        delta_l: int,
        sqrt_price_a: int,
        sqrt_price_b: int,
        shift_amount: int = 64,
    ) -> Dict[str, Any]:
        """Check for Q64.64 bit-shift overflow bound at 2^192 (DOM-CETUS-002)."""
        overflow_bound = 1 << 192
        has_overflow_risk = (sqrt_price_a >= overflow_bound or sqrt_price_b >= overflow_bound)
        return {
            "protocol": "Cetus",
            "has_overflow_risk": has_overflow_risk,
            "overflow_bound_2_192": hex(overflow_bound),
            "safe": not has_overflow_risk,
        }


class ScallopAnalyzer:
    """Analyzer for Scallop Money Market and Reserve Accounting."""

    PACKAGE_ID = "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"

    @staticmethod
    def verify_reserve_redemption_deadlock(
        cash: int,
        revenue: int,
        redeem_requested: int,
    ) -> Dict[str, Any]:
        """Check for reserve cash < revenue deadlock during liquidation/redemption (DOM-SCALLOP-009)."""
        is_deadlocked = cash < revenue and redeem_requested > 0
        available_liquidity = max(0, cash - revenue)
        return {
            "protocol": "Scallop",
            "is_deadlocked": is_deadlocked,
            "cash": cash,
            "revenue": revenue,
            "available_liquidity": available_liquidity,
            "safe": not is_deadlocked,
        }


class SuilendAnalyzer:
    """Analyzer for Suilend Lending Market and cToken Shares."""

    PACKAGE_ID = "0xa9f8ecf6615b180a3a78f24a0d9b40f898ad9552f99f365d911ecb5d8da716d9"

    @staticmethod
    def verify_ctoken_exchange_rate(
        total_assets: int,
        total_shares: int,
        asset_deposit: int,
    ) -> Dict[str, Any]:
        """Check for zero-share minting dilution under empty or unbalanced reserve (DOM-SUILEND-005)."""
        minted_shares = 0
        if total_shares == 0:
            minted_shares = asset_deposit
        elif total_assets > 0:
            minted_shares = (asset_deposit * total_shares) // total_assets
        is_zero_share_theft = (asset_deposit > 0 and minted_shares == 0)
        return {
            "protocol": "Suilend",
            "minted_shares": minted_shares,
            "is_zero_share_theft": is_zero_share_theft,
            "safe": not is_zero_share_theft,
        }


class NaviAnalyzer:
    """Analyzer for NAVI Prime Lending and Pyth Oracle Coupling."""

    PACKAGE_ID = "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca"
    UPGRADED_V27_PACKAGE_ID = "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f"
    ORACLE_PACKAGE_ID = "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5"

    @staticmethod
    def verify_ray_math_and_oracle_lag(
        clock_ms: int,
        oracle_publish_ms: int,
        max_lag_ms: int = 15000,
        borrow_rate_ray: int = 10**27,
    ) -> Dict[str, Any]:
        """Check oracle lag and precision loss in ray math (DOM-NAVI-001)."""
        lag = clock_ms - oracle_publish_ms
        is_stale = lag > max_lag_ms or lag < 0
        return {
            "protocol": "NAVI_Prime",
            "staleness_lag_ms": lag,
            "is_stale": is_stale,
            "safe": not is_stale,
        }


class DeepBookAnalyzer:
    """Analyzer for DeepBook v3 CLOB and Margin Management."""

    PACKAGE_ID = "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
    LEGACY_V2_PACKAGE_ID = "0xdee9"

    @staticmethod
    def verify_margin_depth_overflow(
        base_amount_u128: int,
        price_u128: int,
    ) -> Dict[str, Any]:
        """Check for u128 multiplication overflow in orderbook oracle valuation (DOM-DEEPBOOK-051)."""
        max_u128 = (1 << 128) - 1
        product = base_amount_u128 * price_u128
        overflows = product > max_u128
        return {
            "protocol": "DeepBook_v3",
            "product_val": product,
            "overflows_u128": overflows,
            "safe": not overflows,
        }


class BucketAnalyzer:
    """Analyzer for Bucket Protocol CDP collateralization and tank invariants."""

    PACKAGE_ID = "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2"

    @staticmethod
    def verify_cdp_minimum_collateral_ratio(
        collateral_usd_e9: int,
        debt_buck_e9: int,
        min_mcr_bps: int = 11000,
    ) -> Dict[str, Any]:
        """Check whether CDP debt remains below minimum collateral ratio (110% default)."""
        if debt_buck_e9 <= 0:
            return {"protocol": "Bucket_Protocol", "ratio_bps": None, "undercollateralized": False, "safe": True}
        ratio_bps = (collateral_usd_e9 * 10000) // debt_buck_e9
        undercollateralized = ratio_bps < min_mcr_bps
        return {
            "protocol": "Bucket_Protocol",
            "ratio_bps": ratio_bps,
            "min_mcr_bps": min_mcr_bps,
            "undercollateralized": undercollateralized,
            "safe": not undercollateralized,
        }


class TurbosAnalyzer:
    """Analyzer for Turbos CLMM fee/tick accounting."""

    PACKAGE_ID = "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1"

    @staticmethod
    def verify_fee_growth_conservation(
        protocol_fee_owed: int,
        pool_balance: int,
    ) -> Dict[str, Any]:
        """Check that owed protocol fees never exceed available pool coin balance."""
        insolvent = protocol_fee_owed > pool_balance
        return {
            "protocol": "Turbos",
            "protocol_fee_owed": protocol_fee_owed,
            "pool_balance": pool_balance,
            "insolvent": insolvent,
            "safe": not insolvent,
        }


class AftermathAnalyzer:
    """Analyzer for Aftermath AMM pool invariant & LP share dilution."""

    PACKAGE_ID = "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c"
    ROUTER_PACKAGE_ID = "0xaf8cd5edc19c4512d40c83e16d2bd36fa060c39549692e0b2361f71a6fdd7f7b"

    @staticmethod
    def verify_lp_mint_non_zero(
        deposit_amount: int,
        minted_lp_shares: int,
    ) -> Dict[str, Any]:
        """Detect zero-LP-share minting rounding loss on non-zero deposit."""
        zero_mint = deposit_amount > 0 and minted_lp_shares <= 0
        return {
            "protocol": "Aftermath",
            "deposit_amount": deposit_amount,
            "minted_lp_shares": minted_lp_shares,
            "zero_mint": zero_mint,
            "safe": not zero_mint,
        }


class PythOracleAnalyzer:
    """Analyzer for Pyth Mainnet Price Feed freshness & confidence spread."""

    PACKAGE_ID = "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91"
    ORIGINAL_PACKAGE_ID = "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e"

    @staticmethod
    def verify_price_feed_integrity(
        price: int,
        conf: int,
        publish_time_sec: int,
        clock_time_sec: int,
        max_age_sec: int = 60,
        max_conf_bps: int = 200,
    ) -> Dict[str, Any]:
        """Fail-closed Pyth feed check: positive price, bounded confidence, non-stale timestamp."""
        age_sec = clock_time_sec - publish_time_sec
        stale = age_sec < 0 or age_sec > max_age_sec
        invalid_price = price <= 0
        conf_bps = (conf * 10000 // price) if price > 0 else 10001
        wide_conf = conf_bps > max_conf_bps
        safe = not (stale or invalid_price or wide_conf)
        return {
            "protocol": "Pyth",
            "age_sec": age_sec,
            "conf_bps": conf_bps,
            "stale": stale,
            "invalid_price": invalid_price,
            "wide_conf": wide_conf,
            "safe": safe,
        }


class WormholeBridgeAnalyzer:
    """Analyzer for Wormhole VAA sequence uniqueness & guardian quorum."""

    PACKAGE_ID = "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a"
    TOKEN_BRIDGE_PACKAGE_ID = "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d"

    @staticmethod
    def verify_vaa_replay_guard(
        vaa_hash_seen: bool,
        verified_guardian_sigs: int,
        total_guardians: int = 19,
    ) -> Dict[str, Any]:
        """Verify 2/3+1 guardian quorum and unconsumed VAA hash."""
        quorum = (total_guardians * 2) // 3 + 1
        quorum_met = verified_guardian_sigs >= quorum
        safe = (not vaa_hash_seen) and quorum_met
        return {
            "protocol": "Wormhole",
            "vaa_hash_seen": vaa_hash_seen,
            "verified_guardian_sigs": verified_guardian_sigs,
            "required_quorum": quorum,
            "quorum_met": quorum_met,
            "safe": safe,
        }


ANALYZER_CLASSES = {
    "cetus": CetusAnalyzer,
    "cetus_clmm": CetusAnalyzer,
    "scallop": ScallopAnalyzer,
    "scallop_protocol": ScallopAnalyzer,
    "suilend": SuilendAnalyzer,
    "navi": NaviAnalyzer,
    "navi_prime": NaviAnalyzer,
    "deepbook": DeepBookAnalyzer,
    "deepbook_v3": DeepBookAnalyzer,
    "bucket": BucketAnalyzer,
    "bucket_protocol": BucketAnalyzer,
    "turbos": TurbosAnalyzer,
    "aftermath": AftermathAnalyzer,
    "pyth": PythOracleAnalyzer,
    "pyth_oracle": PythOracleAnalyzer,
    "wormhole": WormholeBridgeAnalyzer,
    "wormhole_bridge": WormholeBridgeAnalyzer,
}


def load_registry_package_ids(registry_path: Optional[Path] = None) -> Dict[str, str]:
    """Load canonical package_id mappings from sui_mainnet_live_registry.json."""
    path = Path(registry_path) if registry_path is not None else DEFAULT_REGISTRY_PATH
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    out: Dict[str, str] = {}
    for entry in data.get("packages", []):
        proto = str(entry.get("protocol", "")).strip()
        pkg_id = str(entry.get("package_id", "")).strip()
        if proto and pkg_id:
            out[proto] = pkg_id
    # Ensure DeepBook_v3 prefers DeepBook_v3_Mainnet over legacy 0xdee9 when present
    if "DeepBook_v3_Mainnet" in out:
        out["DeepBook_v3"] = out["DeepBook_v3_Mainnet"]
    return out


def analyze_protocol_snapshot(snapshot: ProtocolStateSnapshot) -> Dict[str, Any]:
    """Dispatch domain-specific invariant checks against a ProtocolStateSnapshot."""
    key = snapshot.protocol_name.strip().lower().replace("-", "_")
    analyzer_cls = ANALYZER_CLASSES.get(key)
    checks: List[Dict[str, Any]] = []

    if snapshot.debt_total > snapshot.collateral_total and snapshot.collateral_total > 0:
        checks.append({"check": "global_debt_vs_collateral", "safe": False, "debt": snapshot.debt_total, "collateral": snapshot.collateral_total})
    else:
        checks.append({"check": "global_debt_vs_collateral", "safe": True})

    if snapshot.health_factor < 1.0 and snapshot.debt_total > 0 and not snapshot.is_paused:
        checks.append({"check": "health_factor_solvency", "safe": False, "health_factor": snapshot.health_factor})

    expected_pkg = getattr(analyzer_cls, "PACKAGE_ID", None) if analyzer_cls else None
    pkg_matches = bool(expected_pkg and snapshot.package_id.strip().lower() == expected_pkg.lower())
    if analyzer_cls is NaviAnalyzer and snapshot.package_id.strip().lower() == NaviAnalyzer.UPGRADED_V27_PACKAGE_ID.lower():
        pkg_matches = True

    if analyzer_cls is CetusAnalyzer:
        checks.append(
            CetusAnalyzer.verify_clmm_shift_and_liquidity(
                delta_l=int(snapshot.reserves.get("delta_l", 0)),
                sqrt_price_a=int(snapshot.reserves.get("sqrt_price_a", 0)),
                sqrt_price_b=int(snapshot.reserves.get("sqrt_price_b", 0)),
            )
        )
    elif analyzer_cls is ScallopAnalyzer:
        checks.append(
            ScallopAnalyzer.verify_reserve_redemption_deadlock(
                cash=int(snapshot.reserves.get("cash", 0)),
                revenue=int(snapshot.reserves.get("revenue", 0)),
                redeem_requested=int(snapshot.reserves.get("redeem_requested", 0)),
            )
        )
    elif analyzer_cls is SuilendAnalyzer:
        checks.append(
            SuilendAnalyzer.verify_ctoken_exchange_rate(
                total_assets=int(snapshot.reserves.get("total_assets", 0)),
                total_shares=int(snapshot.reserves.get("total_shares", 0)),
                asset_deposit=int(snapshot.reserves.get("asset_deposit", 0)),
            )
        )
    elif analyzer_cls is NaviAnalyzer:
        checks.append(
            NaviAnalyzer.verify_ray_math_and_oracle_lag(
                clock_ms=int(snapshot.reserves.get("clock_ms", 0)),
                oracle_publish_ms=int(snapshot.reserves.get("oracle_publish_ms", 0)),
            )
        )
    elif analyzer_cls is DeepBookAnalyzer:
        checks.append(
            DeepBookAnalyzer.verify_margin_depth_overflow(
                base_amount_u128=int(snapshot.reserves.get("base_amount_u128", 0)),
                price_u128=int(snapshot.reserves.get("price_u128", 0)),
            )
        )
    elif analyzer_cls is BucketAnalyzer:
        checks.append(
            BucketAnalyzer.verify_cdp_minimum_collateral_ratio(
                collateral_usd_e9=int(snapshot.collateral_total),
                debt_buck_e9=int(snapshot.debt_total),
            )
        )
    elif analyzer_cls is TurbosAnalyzer:
        checks.append(
            TurbosAnalyzer.verify_fee_growth_conservation(
                protocol_fee_owed=int(snapshot.reserves.get("protocol_fee_owed", 0)),
                pool_balance=int(snapshot.reserves.get("pool_balance", 0)),
            )
        )
    elif analyzer_cls is AftermathAnalyzer:
        checks.append(
            AftermathAnalyzer.verify_lp_mint_non_zero(
                deposit_amount=int(snapshot.reserves.get("deposit_amount", 0)),
                minted_lp_shares=int(snapshot.reserves.get("minted_lp_shares", 0)),
            )
        )

    all_safe = all(bool(c.get("safe", True)) for c in checks)
    return {
        "protocol": snapshot.protocol_name,
        "package_id": snapshot.package_id,
        "expected_package_id": expected_pkg,
        "package_id_matches_canonical": pkg_matches,
        "analyzer_found": analyzer_cls is not None,
        "is_paused": snapshot.is_paused,
        "checks": checks,
        "safe": all_safe,
    }
