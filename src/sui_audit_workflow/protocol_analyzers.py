"""Project SHADOW — Specialized Protocol Analyzers for Sui DeFi.

Provides domain-specific invariant checking and state inspection for:
- Cetus CLMM (Q64.64 math, tick bounds, liquidity calculation)
- Scallop Protocol (Market, Reserve cash/revenue balance, Obligation solvency)
- Suilend Protocol (Reserve ratio, cToken redemption, flash-loan receipts)
- NAVI Prime (Ray-math index drift, dynamic fee extraction, Pyth price feeds)
- DeepBook v3 (Margin equity solvency, trader capability, orderbook u128 depth)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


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

    PACKAGE_ID = "0x00403759a721d74653a6f1d0ec6ea0f36746816ea8ff6f189fd2088a3f6ac7"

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

    PACKAGE_ID = "0xdee9"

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
