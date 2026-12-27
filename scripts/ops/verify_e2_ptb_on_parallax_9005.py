#!/usr/bin/env python3
"""Project SHADOW (PKG-59 / PKG-61): ABI-Guided Multi-Step BCS TransactionData::V1 & PARALLAX :9005 Verifier.

Reads VERIFIED_E2 candidates and grounded SAT SMT witnesses strictly read-only (?mode=ro)
from the SHADOW SQLite IPC bus, scans Move sources (`*.move` + `Move.toml`) with a linear
O(n) ABI parser, strips Move-VM-injected `&TxContext` / `&mut TxContext` parameters,
resolves real on-chain package IDs and shared-object versions via local HTTP/2 gRPC
(`sui.rpc.v2.LedgerService/GetObject` on local PARALLAX forks), maps non-public targets
to real `public`/`entry` callers or 2-step Producer->Consumer PTBs (`Result(0)` /
`NestedResult(0, k)`), simulates via `SimulateTransaction`, and emits honest JSON + `--debug`
diagnostics (0 mainnet transactions, 0 fabricated E3).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import ipaddress
import json
import math
import os
import sqlite3
import struct
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

# Strictly local PARALLAX fork ports only (0 mainnet RPCs, 0 hardcoded IPs per S1313).
ALLOWED_LOCAL_PORTS: frozenset[int] = frozenset({9002, 9005, 9006})
DEFAULT_LOCAL_ENDPOINT_HOST = "localhost"
DEFAULT_LOCAL_ENDPOINT_PORT = 9002
DEFAULT_LOCAL_ENDPOINT = f"{DEFAULT_LOCAL_ENDPOINT_HOST}:{DEFAULT_LOCAL_ENDPOINT_PORT}"
DEFAULT_UNPATCHED_RPC = os.environ.get(
    "SHADOW_UNPATCHED_RPC", f"http://{DEFAULT_LOCAL_ENDPOINT_HOST}:9002"
)
DEFAULT_PATCHED_RPC = os.environ.get(
    "SHADOW_PATCHED_RPC", f"http://{DEFAULT_LOCAL_ENDPOINT_HOST}:9006"
)

# Non-zero funded local-fork sender (never 0x0).
DEFAULT_LOCAL_FORK_FUNDED_SENDER = (
    "0x000000000000000000000000000000000000000000000000000000000000cafe"
)

# Canonical Sui system & protocol object / package IDs on Mainnet checkpoints.
SUI_FRAMEWORK_PACKAGE_ID = (
    "0x0000000000000000000000000000000000000000000000000000000000000002"
)
SUI_COIN_TYPE_TAG = "0x2::sui::SUI"
USDC_COIN_TYPE_TAG = (
    "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC"
)
DEFAULT_SPLIT_COIN_AMOUNT_MIST = 1_000
SUI_CLOCK_OBJECT_ID = (
    "0x0000000000000000000000000000000000000000000000000000000000000006"
)
SUI_SYSTEM_STATE_OBJECT_ID = (
    "0x0000000000000000000000000000000000000000000000000000000000000005"
)
PYTH_PACKAGE_ID = (
    "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e"
)
PYTH_PUBLISHED_PACKAGE_ID = (
    "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91"
)
PYTH_STATE_OBJECT_ID = (
    "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8"
)
PYTH_SUI_USD_PRICE_INFO_OBJECT_ID = (
    "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
)
SCALLOP_PROTOCOL_PACKAGE_ID = (
    "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"
)
SCALLOP_X_ORACLE_PACKAGE_ID = (
    "0xca441b44943c16be0e6e23c5a955bb971537ea3289ae8016fbf33fffe1fd210f"
)
SCALLOP_SUPRA_RULE_PACKAGE_ID = (
    "0x22ebd90555c6334525a1929f950f852777030037067169e5082a9b9566e2230f"
)
SCALLOP_SWITCHBOARD_RULE_PACKAGE_ID = (
    "0x0688081e78440262a5841d707f99b88a7d01f933106f4e45689e3c6b963d48f6"
)
CETUS_CLMM_PACKAGE_ID = (
    "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
)
CETUS_CLMM_UPGRADED_PACKAGE_ID = (
    "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084"
)
CETUS_GLOBAL_CONFIG_OBJECT_ID = (
    "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"
)

# Canonical 17-protocol + 4-oracle on-chain package registry (mainnet + upgraded IDs).
CANONICAL_17_PROTOCOL_REGISTRY: dict[str, dict[str, Any]] = {
    "deepbook": {
        "aliases": (
            "deepbook_v3",
            "deepbookv3",
            "ewma_config",
            "deepbook_core_account",
            "balance_manager",
            "order_info",
            "clob",
        ),
        "packages": (
            "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
        ),
        "shared_objects": ("0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",),
    },
    "navi_prime": {
        "aliases": ("navi", "navi_protocol", "navi_lending"),
        "packages": (
            "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5",
            "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
        ),
        "shared_objects": ("0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",),
    },
    "cetus_clmm": {
        "aliases": ("cetus", "pool"),
        "packages": (
            CETUS_CLMM_UPGRADED_PACKAGE_ID,
            CETUS_CLMM_PACKAGE_ID,
        ),
        "shared_objects": (CETUS_GLOBAL_CONFIG_OBJECT_ID,),
    },
    "kriya": {
        "aliases": ("krya", "kriya_dex", "kriya_clmm"),
        "packages": ("0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",),
        "shared_objects": (),
    },
    "turbos": {
        "aliases": ("turbos_clmm", "turbos_finance"),
        "packages": (
            "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
            "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
        ),
        "shared_objects": (),
    },
    "aftermath": {
        "aliases": ("aftermath_amm", "aftermath_finance"),
        "packages": ("0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",),
        "shared_objects": (),
    },
    "flowx": {
        "aliases": ("flowx_clmm", "flowx_dex"),
        "packages": ("0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",),
        "shared_objects": (),
    },
    "scallop_protocol": {
        "aliases": ("scallop", "scallop_lending"),
        "packages": (
            "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
            SCALLOP_PROTOCOL_PACKAGE_ID,
        ),
        "shared_objects": ("0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",),
    },
    "suilend": {
        "aliases": ("suilend_protocol",),
        "packages": ("0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",),
        "shared_objects": ("0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1",),
    },
    "bucket": {
        "aliases": ("bucket_protocol", "bucket_cdp"),
        "packages": ("0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",),
        "shared_objects": (),
    },
    "bluefin": {
        "aliases": ("bluefin_perps", "bluefin_dex"),
        "packages": ("0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267",),
        "shared_objects": (),
    },
    "haedal": {
        "aliases": ("haedal_lst", "hasui"),
        "packages": ("0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",),
        "shared_objects": (),
    },
    "volo": {
        "aliases": ("volo_lst", "vsui"),
        "packages": ("0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",),
        "shared_objects": (),
    },
    "typus": {
        "aliases": ("typus_dov", "typus_finance"),
        "packages": ("0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",),
        "shared_objects": (),
    },
    "nemo": {
        "aliases": ("nemo_yield", "nemo_protocol"),
        "packages": (
            "0x45fe3ef1ed2d9b444b8041a84e426242ad129483bf56000cdd514b8065967f4d",
            "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a",
        ),
        "shared_objects": ("0x6f8c395de3f250e08c01a25500c185d74cb182002d76750189c7e20a514befa8",),
    },
    "wormhole_bridge": {
        "aliases": ("wormhole", "wormhole_core", "wormhole_token_bridge"),
        "packages": (
            "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d",
            "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
        ),
        "shared_objects": ("0xaeab97f96cf9877fee2883315d459552b2b921edc16d7ceac6eab944dd88919c",),
    },
    "pyth": {
        "aliases": ("pyth_oracle", "price_info"),
        "packages": (
            PYTH_PUBLISHED_PACKAGE_ID,
            PYTH_PACKAGE_ID,
        ),
        "shared_objects": (PYTH_STATE_OBJECT_ID, PYTH_SUI_USD_PRICE_INFO_OBJECT_ID),
    },
    "supra": {
        "aliases": ("supra_rule", "supra_oracle"),
        "packages": (
            SCALLOP_SUPRA_RULE_PACKAGE_ID,
            SCALLOP_X_ORACLE_PACKAGE_ID,
        ),
        "shared_objects": (),
    },
    "switchboard": {
        "aliases": ("switchboard_rule", "switchboard_oracle"),
        "packages": (
            SCALLOP_SWITCHBOARD_RULE_PACKAGE_ID,
            SCALLOP_X_ORACLE_PACKAGE_ID,
        ),
        "shared_objects": (),
    },
    "x_oracle": {
        "aliases": ("sui_x_oracle", "sui_x_oracle_rules"),
        "packages": (
            SCALLOP_X_ORACLE_PACKAGE_ID,
            "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
        ),
        "shared_objects": ("0x93d5bf0936b71eb27255941e532fac33b5a5c7759e377b4923af0a1359ad494f",),
    },
}

_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_MAP = {ch: idx for idx, ch in enumerate(_BASE58_ALPHABET)}
_HEX_CHARS = frozenset("0123456789abcdefABCDEF")
_IDENT_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
_REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_REGISTRY_JSON_PATH = Path(
    os.environ.get(
        "SHADOW_LIVE_REGISTRY_JSON",
        str(_REPO_ROOT / "data" / "knowledge" / "sui_mainnet_live_registry.json"),
    )
)
_LIVE_REGISTRY_CACHE: list[dict[str, Any]] | None = None
_VM_MOVE_TARGETS_MOUNT = Path("/mnt/disks/shadow-data/move_targets")
_VM_MOVY_RUNS_MOUNT = Path("/mnt/disks/shadow-data/movy_runs")
_AZURE_MOVE_TARGETS_REF = Path("/srv/shadow/ref/move_targets")
_AZURE_MOVE_TARGETS_DATA = Path("/srv/shadow/prod/data/move_targets")
_AZURE_MOVY_RUNS_DIR = Path("/srv/shadow/prod/movy_runs")
_AZURE_IPC_DIR = Path("/srv/shadow/prod/movy_runs/shadow_ipc")
_AZURE_DATA_IPC_DIR = Path("/srv/shadow/prod/data/ipc")
PYTH_SUI_USD_FEED_ID = (
    "0x23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744"
)

DEFAULT_GAS_PRICE_MIST = 1_000
DEFAULT_GAS_BUDGET_MIST = 50_000_000
E3_MIN_NET_DELTA_USD = 100.0


# ---------------------------------------------------------------------------
# Path & Endpoint Validation (SonarQube S5443 / S1313 / S8786 clean)
# ---------------------------------------------------------------------------


def _is_valid_sui_hex(value: str) -> bool:
    """Linear O(n) check for a 1..64 char Sui hex string with optional 0x prefix."""
    cleaned = value.strip()
    if cleaned.startswith(("0x", "0X")):
        body = cleaned[2:]
    else:
        body = cleaned
    return 1 <= len(body) <= 64 and all(ch in _HEX_CHARS for ch in body)


def _is_zero_sui_address(value: str) -> bool:
    if not _is_valid_sui_hex(value):
        return True
    return decode_sui_address_32(value) == b"\x00" * 32


def validate_local_endpoint(endpoint: str) -> str:
    """Enforce strictly local loopback PARALLAX gRPC endpoints (0 mainnet RPCs, 0 hardcoded IPs)."""
    cleaned = endpoint.strip()
    for scheme in ("http://", "https://"):
        if cleaned.lower().startswith(scheme):
            cleaned = cleaned[len(scheme) :]
            break
    if "/" in cleaned:
        cleaned = cleaned.split("/", 1)[0]

    host = ""
    port_str = ""
    if cleaned.startswith("["):
        end_bracket = cleaned.find("]")
        if end_bracket == -1 or end_bracket + 2 > len(cleaned) or cleaned[end_bracket + 1] != ":":
            raise ValueError(f"Refused malformed PARALLAX endpoint '{endpoint}'")
        host = cleaned[1:end_bracket]
        port_str = cleaned[end_bracket + 2 :]
    else:
        if ":" not in cleaned:
            raise ValueError(f"Refused PARALLAX endpoint without port '{endpoint}'")
        host, port_str = cleaned.rsplit(":", 1)

    if not port_str.isdigit():
        raise ValueError(f"Refused PARALLAX endpoint with non-numeric port '{endpoint}'")
    port = int(port_str)
    if port not in ALLOWED_LOCAL_PORTS and not (9000 <= port <= 9099):
        raise ValueError(
            f"Refused non-local PARALLAX port '{port}' in '{endpoint}'. "
            f"Allowed ports: {sorted(ALLOWED_LOCAL_PORTS)}"
        )

    is_loopback = host.lower() == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise ValueError(
            f"Refused non-local PARALLAX endpoint '{endpoint}'. Only loopback hosts on ports "
            f"{sorted(ALLOWED_LOCAL_PORTS)} are allowed."
        )
    return cleaned


def resolve_default_endpoint() -> str:
    """Resolve local PARALLAX gRPC endpoint from environment or safe localhost default."""
    env_ep = (
        os.environ.get("SHADOW_UNPATCHED_RPC", "").strip()
        or os.environ.get("SHADOW_PARALLAX_GRPC_ENDPOINT", "").strip()
        or os.environ.get("SHADOW_PARALLAX_GRPC_URL", "").strip()
    )
    if env_ep:
        return validate_local_endpoint(env_ep)
    return DEFAULT_LOCAL_ENDPOINT


def validate_safe_path(raw_path: str | Path, *, must_exist: bool = False) -> Path:
    """Reject directory traversal and resolve path cleanly."""
    p = Path(raw_path)
    if ".." in p.parts:
        raise ValueError(f"Directory traversal ('..') rejected: {raw_path}")
    resolved = p.resolve()
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Path does not exist: {resolved}")
    return resolved


# ---------------------------------------------------------------------------
# Linear O(n) Move Source ABI Parser & Move.toml Resolver (Zero Backtracking Regex)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MoveParam:
    """Single Move function parameter with automatic TxContext classification."""

    name: str
    type_str: str
    is_mut_ref: bool
    is_ref: bool
    is_tx_context: bool


@dataclass(frozen=True)
class MoveFunctionAbi:
    """Parsed Move function signature, visibility, return types, and intra-module call targets."""

    module_addr: str
    module_name: str
    function_name: str
    visibility: str  # "public" | "public_entry" | "entry" | "public_package" | "public_friend" | "private"
    is_callable_from_ptb: bool
    is_test_only: bool
    type_params: tuple[str, ...]
    params: tuple[MoveParam, ...]
    explicit_ptb_params: tuple[MoveParam, ...]
    return_types: tuple[str, ...]
    called_functions: tuple[str, ...] = ()
    source_path: str = ""
    package_name: str = ""
    published_at: str = ""
    struct_module_map: tuple[tuple[str, str], ...] = ()
    struct_abilities: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # Defining address aliases captured from `use` declarations and Move.toml.
    # The legacy struct_module_map remains module-only for existing readers.
    struct_package_map: tuple[tuple[str, str], ...] = ()
    module_package_map: tuple[tuple[str, str], ...] = ()
    struct_name_map: tuple[tuple[str, str], ...] = ()
    address_aliases: tuple[tuple[str, str], ...] = ()
    # Appended for positional-constructor compatibility with older readers.
    module_name_map: tuple[tuple[str, str], ...] = ()

    @property
    def tx_context_stripped_count(self) -> int:
        return len(self.params) - len(self.explicit_ptb_params)

    def format_signature(self) -> str:
        vis_map = {
            "public": "public fun",
            "public_entry": "public entry fun",
            "entry": "entry fun",
            "public_package": "public(package) fun",
            "public_friend": "public(friend) fun",
            "private": "fun",
        }
        prefix = vis_map.get(self.visibility, "fun")
        tp = f"<{', '.join(self.type_params)}>" if self.type_params else ""
        ps = ", ".join(f"{p.name}: {p.type_str}" for p in self.params)
        ret = ""
        if len(self.return_types) == 1:
            ret = f": {self.return_types[0]}"
        elif len(self.return_types) > 1:
            ret = f": ({', '.join(self.return_types)})"
        return f"{prefix} {self.module_name}::{self.function_name}{tp}({ps}){ret}"


def is_tx_context_type(type_str: str) -> bool:
    """Return True when a Move parameter type is TxContext (injected by Sui Move VM, never a CallArg)."""
    cleaned = type_str.strip()
    while cleaned.startswith("&"):
        cleaned = cleaned[1:].strip()
    if cleaned.startswith("mut ") or cleaned.startswith("mut\t"):
        cleaned = cleaned[3:].strip()
    # Strip optional generic/whitespace tail
    base = cleaned.split("<", 1)[0].strip()
    if not base:
        return False
    segments = [seg.strip() for seg in base.split("::") if seg.strip()]
    if not segments:
        return False
    last = segments[-1]
    if last != "TxContext":
        return False
    if len(segments) == 1:
        return True
    if len(segments) == 2:
        return segments[0] == "tx_context"
    if len(segments) == 3:
        pkg = segments[0].lower()
        return segments[1] == "tx_context" and (
            pkg in ("sui", "0x2")
            or (_is_valid_sui_hex(pkg) and decode_sui_address_32(pkg) == decode_sui_address_32("0x2"))
        )
    return False


def strip_tx_context_params(params: Sequence[MoveParam]) -> tuple[MoveParam, ...]:
    """Strip Move-VM-injected `&TxContext` / `&mut TxContext` parameters from explicit PTB args."""
    return tuple(p for p in params if not p.is_tx_context and not is_tx_context_type(p.type_str))


def strip_tx_context_type_specs(param_types: Sequence[str]) -> list[str]:
    """Strip TxContext type strings from a sequence of Move parameter type specs."""
    return [t for t in param_types if not is_tx_context_type(t)]


def filter_explicit_ptb_arguments(
    param_types: Sequence[str], args: Sequence[PtbArgument]
) -> tuple[list[str], list[PtbArgument], int]:
    """Drop any argument aligned to a Move `&TxContext`/`&mut TxContext` parameter."""
    kept_types: list[str] = []
    kept_args: list[PtbArgument] = []
    stripped = 0
    for idx, ptype in enumerate(param_types):
        if is_tx_context_type(ptype):
            stripped += 1
            continue
        kept_types.append(ptype)
        if idx < len(args):
            kept_args.append(args[idx])
    if len(args) > len(param_types):
        kept_args.extend(args[len(param_types) :])
    return kept_types, kept_args, stripped


def _strip_move_comments_and_strings(source_text: str) -> str:
    """Single-pass linear O(n) stripper for Move //, /* */, and quoted literals."""
    n = len(source_text)
    out: list[str] = []
    i = 0
    while i < n:
        ch = source_text[i]
        nxt = source_text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and source_text[i] != "\n":
                i += 1
            out.append(" ")
            continue
        if ch == "/" and nxt == "*":
            depth = 1
            i += 2
            while i < n and depth > 0:
                if source_text[i] == "/" and i + 1 < n and source_text[i + 1] == "*":
                    depth += 1
                    i += 2
                elif source_text[i] == "*" and i + 1 < n and source_text[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    if source_text[i] == "\n":
                        out.append("\n")
                    i += 1
            out.append(" ")
            continue
        if ch == '"':
            out.append(" ")
            i += 1
            while i < n:
                if source_text[i] == "\\" and i + 1 < n:
                    i += 2
                elif source_text[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _split_top_level_balanced(text: str, delimiter: str = ",") -> list[str]:
    """Split text by delimiter outside nested <...>, (...), [...], {...}."""
    parts: list[str] = []
    angle = 0
    paren = 0
    bracket = 0
    brace = 0
    start = 0
    for idx, ch in enumerate(text):
        if ch == "<":
            angle += 1
        elif ch == ">":
            angle = max(0, angle - 1)
        elif ch == "(":
            paren += 1
        elif ch == ")":
            paren = max(0, paren - 1)
        elif ch == "[":
            bracket += 1
        elif ch == "]":
            bracket = max(0, bracket - 1)
        elif ch == "{":
            brace += 1
        elif ch == "}":
            brace = max(0, brace - 1)
        elif ch == delimiter and angle == 0 and paren == 0 and bracket == 0 and brace == 0:
            seg = text[start:idx].strip()
            if seg:
                parts.append(seg)
            start = idx + 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _find_matching_delim(text: str, open_idx: int, open_ch: str, close_ch: str) -> int:
    """Linearly find matching closing delimiter index, or -1 if unmatched."""
    depth = 0
    for idx in range(open_idx, len(text)):
        ch = text[idx]
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return idx
    return -1


def _parse_move_param_list(raw_params: str) -> tuple[MoveParam, ...]:
    """Parse Move parameter list `a: &mut Foo<T>, ctx: &mut TxContext` linearly."""
    params: list[MoveParam] = []
    for item in _split_top_level_balanced(raw_params, ","):
        colon_idx = item.find(":")
        if colon_idx == -1:
            continue
        pname = item[:colon_idx].strip()
        if pname.startswith("mut "):
            pname = pname[4:].strip()
        ptype = " ".join(item[colon_idx + 1 :].split())
        if not pname or not ptype:
            continue
        is_ref = ptype.startswith("&")
        after_amp = ptype[1:].strip() if is_ref else ptype
        is_mut_ref = is_ref and (after_amp.startswith("mut ") or after_amp == "mut")
        params.append(
            MoveParam(
                name=pname,
                type_str=ptype,
                is_mut_ref=is_mut_ref,
                is_ref=is_ref,
                is_tx_context=is_tx_context_type(ptype),
            )
        )
    return tuple(params)


def _parse_move_return_types(raw_ret: str) -> tuple[str, ...]:
    """Parse Move return type annotation (`Price` or `(Balance<A>, Balance<B>, Receipt)`)."""
    cleaned = " ".join(raw_ret.split()).strip()
    parsed: list[str] = []
    if cleaned:
        if cleaned.startswith("(") and cleaned.endswith(")"):
            inner = cleaned[1:-1].strip()
            if inner:
                parsed = [" ".join(p.split()) for p in _split_top_level_balanced(inner, ",")]
        else:
            parsed = [cleaned]
    return tuple(parsed)


def _extract_called_functions(body_text: str) -> tuple[str, ...]:
    """Linearly scan a Move function body for `foo(` or `mod::foo(` or `foo::<T>(` call sites."""
    calls: list[str] = []
    seen: set[str] = set()
    keywords = {
        "if",
        "while",
        "loop",
        "return",
        "abort",
        "assert",
        "vector",
        "let",
        "mut",
        "fun",
        "struct",
        "as",
        "else",
        "match",
    }
    n = len(body_text)
    i = 0
    while i < n:
        ch = body_text[i]
        if ch in _IDENT_CHARS and not ch.isdigit():
            start = i
            while i < n and body_text[i] in _IDENT_CHARS:
                i += 1
            ident = body_text[start:i]
            # Check optional ::sub_ident chain
            full = ident
            j = i
            while j + 1 < n and body_text[j] == ":" and body_text[j + 1] == ":":
                k = j + 2
                if k < n and body_text[k] == "<":
                    break
                if k < n and body_text[k] in _IDENT_CHARS and not body_text[k].isdigit():
                    s2 = k
                    while k < n and body_text[k] in _IDENT_CHARS:
                        k += 1
                    full = f"{full}::{body_text[s2:k]}"
                    j = k
                else:
                    break
            i = j
            # Skip whitespace and optional ::<...> or <...>
            k = i
            while k < n and body_text[k].isspace():
                k += 1
            if k + 2 < n and body_text[k : k + 3] == "::<":
                end_ang = _find_matching_delim(body_text, k + 2, "<", ">")
                if end_ang != -1:
                    k = end_ang + 1
                    while k < n and body_text[k].isspace():
                        k += 1
            elif k < n and body_text[k] == "<":
                end_ang = _find_matching_delim(body_text, k, "<", ">")
                if end_ang != -1:
                    k = end_ang + 1
                    while k < n and body_text[k].isspace():
                        k += 1
            if k < n and body_text[k] == "(":
                base_name = full.rsplit("::", 1)[-1]
                if base_name not in keywords and full not in seen:
                    seen.add(full)
                    calls.append(full)
                    if "::" in full and base_name not in seen:
                        seen.add(base_name)
                        calls.append(base_name)
        else:
            i += 1
    return tuple(calls)


def _tokenize_move_headers(clean_src: str) -> list[tuple[str, int, int]]:
    """Linear tokenizer yielding (token_text, start_idx, end_idx) for Move scanning."""
    tokens: list[tuple[str, int, int]] = []
    n = len(clean_src)
    i = 0
    while i < n:
        ch = clean_src[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "#" and i + 1 < n and clean_src[i + 1] == "[":
            end_b = _find_matching_delim(clean_src, i + 1, "[", "]")
            if end_b != -1:
                tokens.append((clean_src[i : end_b + 1], i, end_b + 1))
                i = end_b + 1
                continue
        if ch in _IDENT_CHARS:
            start = i
            while i < n and clean_src[i] in _IDENT_CHARS:
                i += 1
            tokens.append((clean_src[start:i], start, i))
            continue
        if ch == ":" and i + 1 < n and clean_src[i + 1] == ":":
            tokens.append(("::", i, i + 2))
            i += 2
            continue
        tokens.append((ch, i, i + 1))
        i += 1
    return tokens


def _classify_move_visibility(modifiers: Sequence[str]) -> tuple[str, bool]:
    """Map collected Move function modifiers to (visibility_label, is_callable_from_ptb)."""
    has_public = "public" in modifiers
    has_entry = "entry" in modifiers
    has_pkg = "public(package)" in modifiers
    has_friend = "public(friend)" in modifiers
    if has_pkg:
        return ("public_package", False)
    if has_friend:
        return ("public_friend", False)
    if has_public and has_entry:
        return ("public_entry", True)
    if has_public:
        return ("public", True)
    if has_entry:
        return ("entry", True)
    return ("private", False)


def _attr_is_test_only(attrs: Sequence[str]) -> bool:
    for a in attrs:
        compact = "".join(a.split()).lower()
        if "#[test]" in compact or "#[test_only]" in compact or "#[test(" in compact:
            return True
    return False


def parse_move_module_abi(
    source_text: str,
    *,
    source_path: str = "",
    package_name: str = "",
    published_at: str = "",
    address_aliases: Mapping[str, str] | None = None,
) -> list[MoveFunctionAbi]:
    """Linearly parse all Move functions in a `.move` file without backtracking regexes.

    Extracts visibility (`public`, `public entry`, `entry`, `public(package)`, `public(friend)`,
    `private`), generic type params, parameter types, TxContext-stripped PTB parameters,
    return types, and intra-module function calls.
    """
    clean = _strip_move_comments_and_strings(source_text)
    tokens = _tokenize_move_headers(clean)
    n = len(tokens)

    functions: list[MoveFunctionAbi] = []
    cur_mod_addr = ""
    cur_mod_name = ""
    cur_mod_test_only = False
    cur_struct_mods: dict[str, str] = {}
    cur_struct_packages: dict[str, str] = {}
    cur_module_packages: dict[str, str] = {}
    cur_module_names: dict[str, str] = {}
    cur_struct_names: dict[str, str] = {}
    normalized_address_aliases = {
        str(alias).strip(): str(address).strip()
        for alias, address in (address_aliases or {}).items()
        if str(alias).strip() and str(address).strip()
    }
    struct_abilities_by_module: dict[str, dict[str, tuple[str, ...]]] = {}
    brace_depth = 0
    module_brace_depth: int | None = None

    pending_attrs: list[str] = []
    pending_mods: list[str] = []

    idx = 0
    while idx < n:
        tok, start_pos, end_pos = tokens[idx]

        if tok.startswith("#["):
            pending_attrs.append(tok)
            idx += 1
            continue

        if tok == "{":
            brace_depth += 1
            pending_attrs.clear()
            pending_mods.clear()
            idx += 1
            continue

        if tok == "}":
            brace_depth = max(0, brace_depth - 1)
            if module_brace_depth is not None and brace_depth < module_brace_depth:
                cur_mod_addr = ""
                cur_mod_name = ""
                cur_mod_test_only = False
                cur_struct_mods = {}
                cur_struct_packages = {}
                cur_module_packages = {}
                cur_module_names = {}
                cur_struct_names = {}
                module_brace_depth = None
            pending_attrs.clear()
            pending_mods.clear()
            idx += 1
            continue

        if tok == ";":
            pending_attrs.clear()
            pending_mods.clear()
            idx += 1
            continue

        if tok == "module" and idx + 3 < n and tokens[idx + 2][0] == "::":
            cur_mod_addr = tokens[idx + 1][0]
            cur_mod_name = tokens[idx + 3][0]
            cur_mod_test_only = _attr_is_test_only(pending_attrs)
            cur_struct_mods = {}
            cur_struct_packages = {}
            cur_module_packages = {}
            cur_module_names = {}
            cur_struct_names = {}
            pending_attrs.clear()
            pending_mods.clear()
            idx += 4
            if idx < n and tokens[idx][0] == "{":
                brace_depth += 1
                module_brace_depth = brace_depth
                idx += 1
            elif idx < n and tokens[idx][0] == ";":
                module_brace_depth = None
                idx += 1
            continue

        in_module_top = (module_brace_depth is not None and brace_depth == module_brace_depth) or (
            module_brace_depth is None and brace_depth == 0 and bool(cur_mod_name)
        )
        if not in_module_top:
            pending_attrs.clear()
            pending_mods.clear()
            idx += 1
            continue

        if tok == "public":
            if idx + 3 < n and tokens[idx + 1][0] == "(" and tokens[idx + 3][0] == ")":
                scope = tokens[idx + 2][0].strip()
                pending_mods.append(f"public({scope})")
                idx += 4
            else:
                pending_mods.append("public")
                idx += 1
            continue

        if tok in ("entry", "native", "macro"):
            pending_mods.append(tok)
            idx += 1
            continue

        if tok == "fun" and idx + 1 < n:
            fn_name = tokens[idx + 1][0]
            fn_test_only = cur_mod_test_only or _attr_is_test_only(pending_attrs)
            visibility, callable_ptb = _classify_move_visibility(pending_mods)
            pending_attrs.clear()
            pending_mods.clear()

            # Scan signature directly in clean source starting after fn_name
            cursor = tokens[idx + 1][2]
            while cursor < len(clean) and clean[cursor].isspace():
                cursor += 1

            type_params: tuple[str, ...] = ()
            if cursor < len(clean) and clean[cursor] == "<":
                end_tp = _find_matching_delim(clean, cursor, "<", ">")
                if end_tp != -1:
                    raw_tp = clean[cursor + 1 : end_tp]
                    type_params = tuple(
                        p.split(":", 1)[0].strip()
                        for p in _split_top_level_balanced(raw_tp, ",")
                        if p.split(":", 1)[0].strip()
                    )
                    cursor = end_tp + 1
                    while cursor < len(clean) and clean[cursor].isspace():
                        cursor += 1

            params: tuple[MoveParam, ...] = ()
            if cursor < len(clean) and clean[cursor] == "(":
                end_p = _find_matching_delim(clean, cursor, "(", ")")
                if end_p != -1:
                    params = _parse_move_param_list(clean[cursor + 1 : end_p])
                    cursor = end_p + 1
                    while cursor < len(clean) and clean[cursor].isspace():
                        cursor += 1

            # Optional return type before `{` or `;`
            ret_types: tuple[str, ...] = ()
            if cursor < len(clean) and clean[cursor] == ":":
                ret_start = cursor + 1
                depth_p = 0
                depth_a = 0
                scan = ret_start
                while scan < len(clean):
                    c = clean[scan]
                    if c == "(":
                        depth_p += 1
                    elif c == ")":
                        depth_p = max(0, depth_p - 1)
                    elif c == "<":
                        depth_a += 1
                    elif c == ">":
                        depth_a = max(0, depth_a - 1)
                    elif c in ("{", ";") and depth_p == 0 and depth_a == 0:
                        break
                    scan += 1
                ret_types = _parse_move_return_types(clean[ret_start:scan])
                cursor = scan

            body_calls: tuple[str, ...] = ()
            skip_until = cursor
            if cursor < len(clean) and clean[cursor] == "{":
                end_body = _find_matching_delim(clean, cursor, "{", "}")
                if end_body != -1:
                    body_calls = _extract_called_functions(clean[cursor + 1 : end_body])
                    skip_until = end_body + 1
            elif cursor < len(clean) and clean[cursor] == ";":
                skip_until = cursor + 1

            explicit_params = strip_tx_context_params(params)
            functions.append(
                MoveFunctionAbi(
                    module_addr=cur_mod_addr,
                    module_name=cur_mod_name,
                    function_name=fn_name,
                    visibility=visibility,
                    is_callable_from_ptb=callable_ptb and not fn_test_only,
                    is_test_only=fn_test_only,
                    type_params=type_params,
                    params=params,
                    explicit_ptb_params=explicit_params,
                    return_types=ret_types,
                    called_functions=body_calls,
                    source_path=source_path,
                    package_name=package_name,
                    published_at=published_at,
                    struct_module_map=tuple(sorted(cur_struct_mods.items())),
                    struct_package_map=tuple(sorted(cur_struct_packages.items())),
                    module_package_map=tuple(sorted(cur_module_packages.items())),
                    module_name_map=tuple(sorted(cur_module_names.items())),
                    struct_name_map=tuple(sorted(cur_struct_names.items())),
                    address_aliases=tuple(sorted(normalized_address_aliases.items())),
                )
            )
            # Advance token index past function body
            while idx < n and tokens[idx][1] < skip_until:
                idx += 1
            continue

        # Track struct definitions and `use addr::mod::Struct` imports for module-exact matching
        if tok == "struct" and idx + 1 < n:
            s_name = tokens[idx + 1][0]
            if s_name and cur_mod_name and s_name[0].isupper():
                cur_struct_mods[s_name] = cur_mod_name
                cur_struct_names[s_name] = s_name
                abilities: list[str] = []
                angle_depth = 0
                in_has_clause = False
                for scan_idx in range(idx + 2, n):
                    scan_tok = tokens[scan_idx][0]
                    if scan_tok == "<":
                        angle_depth += 1
                    elif scan_tok == ">":
                        angle_depth = max(0, angle_depth - 1)
                    elif angle_depth == 0 and scan_tok in ("{", ";"):
                        break
                    elif angle_depth == 0 and scan_tok == "has":
                        in_has_clause = True
                    elif (
                        in_has_clause
                        and angle_depth == 0
                        and scan_tok in ("copy", "drop", "store", "key")
                    ):
                        abilities.append(scan_tok)
                struct_abilities_by_module.setdefault(cur_mod_name.lower(), {})[s_name] = tuple(
                    dict.fromkeys(abilities)
                )
            pending_attrs.clear()
            pending_mods.clear()
            idx += 1
            continue

        if tok == "use":
            # Parse `use pkg::mod`, `use pkg::mod::Struct` and grouped imports.
            # Keep the address alias alongside the legacy module-only map so type
            # unification can distinguish identical module::Struct names from
            # different defining packages.
            semi = idx + 1
            while semi < n and tokens[semi][0] != ";":
                semi += 1
            use_toks = [tokens[k][0] for k in range(idx + 1, semi)]
            if len(use_toks) >= 3 and use_toks[1] == "::" and "::" not in use_toks[2:]:
                imp_addr = use_toks[0]
                imp_mod = use_toks[2]
                alias = imp_mod
                if len(use_toks) >= 5 and use_toks[3] == "as":
                    alias = use_toks[4]
                if alias:
                    cur_module_packages[alias] = imp_addr
                    cur_module_names[alias] = imp_mod
            if len(use_toks) >= 5 and use_toks[1] == "::" and use_toks[3] == "::":
                imp_addr = use_toks[0]
                imp_mod = use_toks[2]
                if use_toks[4] == "{":
                    k = 5
                    while k < len(use_toks) and use_toks[k] != "}":
                        item_tok = use_toks[k]
                        if item_tok == ",":
                            k += 1
                            continue
                        if item_tok == "Self":
                            module_alias = imp_mod
                            consumed = 1
                            if k + 2 < len(use_toks) and use_toks[k + 1] == "as":
                                module_alias = use_toks[k + 2]
                                consumed = 3
                            cur_module_packages[module_alias] = imp_addr
                            cur_module_names[module_alias] = imp_mod
                            k += consumed
                            continue
                        if item_tok and item_tok[0].isupper():
                            struct_alias = item_tok
                            consumed = 1
                            if k + 2 < len(use_toks) and use_toks[k + 1] == "as":
                                struct_alias = use_toks[k + 2]
                                consumed = 3
                            cur_struct_mods[struct_alias] = imp_mod
                            cur_struct_packages[struct_alias] = imp_addr
                            cur_struct_names[struct_alias] = item_tok
                            k += consumed
                            continue
                        k += 1
                else:
                    original_sym = use_toks[4]
                    sym = original_sym
                    if len(use_toks) >= 7 and use_toks[5] == "as":
                        sym = use_toks[6]
                    if original_sym == "Self":
                        cur_module_packages[sym] = imp_addr
                        cur_module_names[sym] = imp_mod
                    elif sym and sym[0].isupper():
                        cur_struct_mods[sym] = imp_mod
                        cur_struct_packages[sym] = imp_addr
                        cur_struct_names[sym] = original_sym
            pending_attrs.clear()
            pending_mods.clear()
            idx = semi + 1 if semi < n else n
            continue

        # Any other declaration resets pending attrs/mods
        if tok in ("const", "friend", "enum"):
            pending_attrs.clear()
            pending_mods.clear()
        idx += 1

    return [
        replace(
            fn,
            struct_abilities=tuple(
                sorted(
                    (name, abilities)
                    for name, abilities in struct_abilities_by_module.get(
                        fn.module_name.lower(), {}
                    ).items()
                )
            ),
        )
        for fn in functions
    ]


def parse_move_toml_published_at(toml_path: Path) -> dict[str, Any]:
    """Linear line-by-line parser for Move.toml `[package]` and `[addresses]` (0 regexes)."""
    section = ""
    pkg_name = ""
    published_at = ""
    addresses: dict[str, str] = {}
    try:
        lines = toml_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {"package_name": "", "published_at": "", "addresses": {}}

    for raw_line in lines:
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        k = key.strip().strip('"').strip("'")
        v = val.strip().strip('"').strip("'")
        if section == "package":
            if k == "name":
                pkg_name = v
            elif k in ("published-at", "published_at") and _is_valid_sui_hex(v) and not _is_zero_sui_address(v):
                published_at = "0x" + decode_sui_address_32(v).hex()
        elif section == "addresses":
            if _is_valid_sui_hex(v) and not _is_zero_sui_address(v):
                addresses[k] = "0x" + decode_sui_address_32(v).hex()
    return {
        "package_name": pkg_name,
        "published_at": published_at,
        "addresses": addresses,
    }


@dataclass
class MoveAbiIndex:
    """In-memory index of scanned Move modules, functions, and Move.toml package addresses."""

    functions: list[MoveFunctionAbi] = field(default_factory=list)
    by_mod_fn: dict[tuple[str, str], list[MoveFunctionAbi]] = field(default_factory=dict)
    by_module: dict[str, list[MoveFunctionAbi]] = field(default_factory=dict)
    by_package: dict[str, list[MoveFunctionAbi]] = field(default_factory=dict)
    package_published_ids: dict[str, list[str]] = field(default_factory=dict)
    scanned_files_count: int = 0
    scanned_dirs: list[str] = field(default_factory=list)

    def add_function(self, fn: MoveFunctionAbi) -> None:
        self.functions.append(fn)
        self.by_mod_fn.setdefault((fn.module_name.lower(), fn.function_name.lower()), []).append(fn)
        self.by_module.setdefault(fn.module_name.lower(), []).append(fn)
        if fn.module_addr:
            self.by_package.setdefault(fn.module_addr.lower(), []).append(fn)
        if fn.package_name:
            self.by_package.setdefault(fn.package_name.lower(), []).append(fn)

    def add_package_id(self, alias: str, pkg_id: str) -> None:
        key = alias.strip().lower()
        if not key or not _is_valid_sui_hex(pkg_id) or _is_zero_sui_address(pkg_id):
            return
        norm = "0x" + decode_sui_address_32(pkg_id).hex()
        bucket = self.package_published_ids.setdefault(key, [])
        if norm not in bucket:
            bucket.append(norm)

    def find_function(
        self, protocol: str, module: str, function: str
    ) -> MoveFunctionAbi | None:
        mod_l = module.strip().lower()
        fn_l = function.strip().lower()
        matches = self.by_mod_fn.get((mod_l, fn_l), [])
        if not matches and fn_l:
            # Fuzzy-resolve when candidate module/function names differ slightly from Move source
            mod_pool = self.by_module.get(mod_l, [])
            if mod_pool:
                matches = [
                    m for m in mod_pool
                    if not m.is_test_only and (fn_l in m.function_name.lower() or m.function_name.lower() in fn_l)
                ]
            if not matches and protocol:
                proto_l = protocol.strip().lower()
                pkg_pool = self.by_package.get(proto_l, [])
                matches = [
                    m for m in pkg_pool
                    if not m.is_test_only and (
                        m.function_name.lower() == fn_l
                        or fn_l in m.function_name.lower()
                    )
                ]
        if not matches:
            return None
        proto_l = protocol.lower()
        non_test = [m for m in matches if not m.is_test_only]
        pool = non_test or matches
        if proto_l:
            exact_addrs = {proto_l, f"{proto_l}_rule", f"{proto_l}_protocol"}
            for m in pool:
                if m.module_addr.lower() in exact_addrs or m.package_name.lower() in exact_addrs:
                    return m
            for m in pool:
                hint = f"{m.package_name} {m.module_addr} {m.source_path}".lower()
                if proto_l in hint:
                    return m
        return pool[0]

    def find_public_caller_for(self, target_fn: MoveFunctionAbi) -> MoveFunctionAbi | None:
        """Find a real `public`/`entry` caller in the same module (or sibling package module)."""
        target_name = target_fn.function_name
        qual_name = f"{target_fn.module_name}::{target_name}"
        same_mod = [
            f
            for f in self.by_module.get(target_fn.module_name.lower(), [])
            if f.is_callable_from_ptb
            and not f.is_test_only
            and f.function_name != target_name
            and (
                not target_fn.module_addr
                or not f.module_addr
                or f.module_addr.lower() == target_fn.module_addr.lower()
            )
        ]
        # Prefer direct callers in the same module
        for f in same_mod:
            if target_name in f.called_functions or qual_name in f.called_functions:
                return f
        # Next check sibling modules in the same package (e.g. pyth::pyth calling pyth::price_info)
        pkg_key = (target_fn.module_addr or target_fn.package_name).lower()
        if pkg_key:
            pkg_fns = [
                f
                for f in self.by_package.get(pkg_key, [])
                if f.is_callable_from_ptb and not f.is_test_only
            ]
            for f in pkg_fns:
                if qual_name in f.called_functions or target_name in f.called_functions:
                    return f
        # Fallback: first non-test public/entry function in the same module
        return same_mod[0] if same_mod else None

    def find_producer_for_type(
        self,
        required_type: str,
        *,
        preferred_module: str = "",
        preferred_package: str = "",
        consumer_struct_map: Mapping[str, str] | None = None,
        exclude_module: str = "",
        exclude_function: str = "",
    ) -> tuple[MoveFunctionAbi, int | None] | None:
        """Find a `public`/`entry` producer returning module-exact `required_type` (directly or in a tuple).

        Enforces exact `module_name::StructName` matching so e.g. `clob_v2::Pool` is never
        chained into a consumer expecting `clob::Pool`. Returns `(producer_fn, tuple_sub_index_or_None)`.
        """
        effective_smap: dict[str, str] = (
            dict(consumer_struct_map) if consumer_struct_map is not None else {}
        )
        if not effective_smap and preferred_module:
            for mod_fn in self.by_module.get(preferred_module.lower(), []):
                if preferred_package and (
                    mod_fn.module_addr.lower() != preferred_package.lower()
                    and mod_fn.package_name.lower() != preferred_package.lower()
                ):
                    continue
                if mod_fn.struct_module_map:
                    effective_smap.update(mod_fn.struct_module_map)
                    break

        want_mod, want_base = _extract_qualified_struct_name(
            required_type,
            default_module=preferred_module,
            struct_module_map=effective_smap or None,
        )
        if not want_base:
            return None

        candidate_lists: list[list[MoveFunctionAbi]] = []
        if preferred_module:
            candidate_lists.append(self.by_module.get(preferred_module.lower(), []))
        if preferred_package:
            candidate_lists.append(self.by_package.get(preferred_package.lower(), []))
        candidate_lists.append(self.functions)

        visited: set[tuple[str, str, str]] = set()
        for bucket in candidate_lists:
            for fn in bucket:
                if not fn.is_callable_from_ptb or fn.is_test_only or not fn.return_types:
                    continue
                if (
                    exclude_function
                    and fn.function_name.lower() == exclude_function.lower()
                    and (not exclude_module or fn.module_name.lower() == exclude_module.lower())
                ):
                    continue
                sig_key = (fn.module_addr.lower(), fn.module_name.lower(), fn.function_name.lower())
                if sig_key in visited:
                    continue
                visited.add(sig_key)
                fn_smap = dict(fn.struct_module_map) if fn.struct_module_map else None
                if len(fn.return_types) == 1:
                    ret_mod, ret_base = _extract_qualified_struct_name(
                        fn.return_types[0],
                        default_module=fn.module_name,
                        struct_module_map=fn_smap,
                    )
                    if _struct_types_module_match(want_mod, want_base, ret_mod, ret_base):
                        result: list[Any] = [fn, None]
                        return tuple(result)  # type: ignore[return-value]
                else:
                    for sub_idx, rtype in enumerate(fn.return_types):
                        ret_mod, ret_base = _extract_qualified_struct_name(
                            rtype,
                            default_module=fn.module_name,
                            struct_module_map=fn_smap,
                        )
                        if _struct_types_module_match(want_mod, want_base, ret_mod, ret_base):
                            result_nested: list[Any] = [fn, sub_idx]
                            return tuple(result_nested)  # type: ignore[return-value]
        return None


def _extract_struct_base_name(type_str: str) -> str:
    """Extract normalized struct name without &, mut, module prefix, or generic args."""
    s = type_str.strip()
    while s.startswith("&"):
        s = s[1:].strip()
    if s.startswith("mut ") or s.startswith("mut\t"):
        s = s[3:].strip()
    head = s.split("<", 1)[0].strip()
    if "::" in head:
        head = head.rsplit("::", 1)[-1].strip()
    return head


def _extract_qualified_struct_name(
    type_str: str,
    *,
    default_module: str = "",
    struct_module_map: Mapping[str, str] | None = None,
) -> tuple[str, str]:
    """Extract `(module_name_lower, StructName)` for exact module::Struct matching."""
    s = type_str.strip()
    while s.startswith("&"):
        s = s[1:].strip()
    if s.startswith("mut ") or s.startswith("mut\t"):
        s = s[3:].strip()
    head = s.split("<", 1)[0].strip()
    if not head:
        return ("", "")
    parts = [p.strip() for p in head.split("::") if p.strip()]
    if len(parts) >= 2:
        return (parts[-2].lower(), parts[-1])
    struct_name = parts[0]
    if struct_module_map and struct_name in struct_module_map:
        return (struct_module_map[struct_name].lower(), struct_name)
    return (default_module.lower(), struct_name)


def _struct_types_module_match(
    want_mod: str, want_struct: str, got_mod: str, got_struct: str
) -> bool:
    """Return True only when both StructName and owning module_name match (when known)."""
    if not want_struct or want_struct != got_struct:
        return False
    if want_mod and got_mod:
        return want_mod.lower() == got_mod.lower()
    return True


def _is_primitive_or_vector_move_type(type_str: str) -> bool:
    s = type_str.strip()
    while s.startswith("&"):
        s = s[1:].strip()
    if s.startswith("mut "):
        s = s[4:].strip()
    low = s.lower()
    if low in _PRIMITIVE_TYPE_TAGS or low.startswith("vector<"):
        return True
    return False


def discover_default_move_targets_dirs() -> list[Path]:
    """Discover existing Move source directories without hardcoded temp or shared-memory defaults."""
    dirs: list[Path] = []
    env_dir = os.environ.get("SHADOW_MOVE_TARGETS_DIR", "").strip()
    if env_dir:
        for raw in env_dir.split(os.pathsep):
            p = Path(raw.strip())
            if raw.strip() and p.is_dir():
                dirs.append(p)
    candidates = [
        _AZURE_MOVE_TARGETS_REF,
        _AZURE_MOVE_TARGETS_DATA,
        _VM_MOVE_TARGETS_MOUNT,
        _REPO_ROOT / "move_targets",
        _REPO_ROOT / "external_frameworks" / "sui-lending-protocol" / "contracts" / "sui_x_oracle",
    ]
    for c in candidates:
        if c.is_dir() and c not in dirs:
            dirs.append(c)
    return dirs


def scan_move_targets_abi(move_targets_dirs: Sequence[Path] | None = None) -> MoveAbiIndex:
    """Scan Move.toml and sources/*.move under given directories into a MoveAbiIndex."""
    index = MoveAbiIndex()
    roots = list(move_targets_dirs) if move_targets_dirs is not None else discover_default_move_targets_dirs()
    skip_dirs = {".git", "build", "target", "node_modules", "__pycache__"}

    for root in roots:
        try:
            resolved_root = validate_safe_path(root)
        except ValueError:
            continue
        if not resolved_root.is_dir():
            continue
        index.scanned_dirs.append(str(resolved_root))

        # Cache Move.toml metadata by directory
        toml_cache: dict[Path, dict[str, Any]] = {}
        for dirpath_str, dirnames, filenames in os.walk(resolved_root):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            cur_dir = Path(dirpath_str)
            if "Move.toml" in filenames:
                meta = parse_move_toml_published_at(cur_dir / "Move.toml")
                toml_cache[cur_dir] = meta
                pkg_name = meta.get("package_name", "")
                pub_at = meta.get("published_at", "")
                if pkg_name and pub_at:
                    index.add_package_id(pkg_name, pub_at)
                if cur_dir.name and pub_at:
                    index.add_package_id(cur_dir.name, pub_at)
                for alias, addr in meta.get("addresses", {}).items():
                    index.add_package_id(alias, addr)
                    if pub_at:
                        index.add_package_id(alias, pub_at)

            for fname in filenames:
                if not fname.endswith(".move"):
                    continue
                fpath = cur_dir / fname
                # Walk up to nearest cached Move.toml within resolved_root
                pkg_meta: dict[str, Any] = {}
                probe = cur_dir
                while True:
                    if probe in toml_cache:
                        pkg_meta = toml_cache[probe]
                        break
                    if probe == resolved_root or probe.parent == probe:
                        break
                    probe = probe.parent
                try:
                    src = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                index.scanned_files_count += 1
                fns = parse_move_module_abi(
                    src,
                    source_path=str(fpath),
                    package_name=str(pkg_meta.get("package_name") or ""),
                    published_at=str(pkg_meta.get("published_at") or ""),
                    address_aliases=pkg_meta.get("addresses") or {},
                )
                for fn in fns:
                    index.add_function(fn)
    return index


# ---------------------------------------------------------------------------
# BCS Encoding Helpers (Matching rust_controller/src/parallax_fork.rs)
# ---------------------------------------------------------------------------


def encode_uleb128(value: int) -> bytes:
    """Encode an unsigned integer in BCS ULEB128 format."""
    if value < 0:
        raise ValueError(f"ULEB128 requires non-negative int, got {value}")
    out = bytearray()
    v = value
    while True:
        byte = v & 0x7F
        v >>= 7
        if v:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def decode_sui_address_32(addr: str) -> bytes:
    """Decode a Sui 0x-prefixed hex address into exact 32-byte big-endian form."""
    cleaned = addr.strip()
    if not _is_valid_sui_hex(cleaned):
        raise ValueError(f"Invalid Sui address/package hex: {addr!r}")
    hex_body = cleaned[2:] if cleaned.startswith(("0x", "0X")) else cleaned
    padded = hex_body.zfill(64)
    return bytes.fromhex(padded)


def decode_base58_digest_32(digest_b58: str) -> bytes:
    """Decode a Base58 Sui object digest into 32 bytes (or hex fallback)."""
    cleaned = digest_b58.strip()
    if not cleaned:
        return b"\x00" * 32
    if cleaned.startswith("0x") and len(cleaned) == 66:
        return bytes.fromhex(cleaned[2:])
    num = 0
    for ch in cleaned:
        if ch not in _BASE58_MAP:
            raise ValueError(f"Invalid Base58 character {ch!r} in digest {digest_b58!r}")
        num = num * 58 + _BASE58_MAP[ch]
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    leading_zeros = 0
    for ch in cleaned:
        if ch == "1":
            leading_zeros += 1
        else:
            break
    full = (b"\x00" * leading_zeros) + raw
    if len(full) > 32:
        raise ValueError(f"Decoded digest exceeds 32 bytes ({len(full)})")
    return full.rjust(32, b"\x00")


def _split_top_level_type_args(spec: str) -> list[str]:
    return _split_top_level_balanced(spec, ",")


_PRIMITIVE_TYPE_TAGS: dict[str, int] = {
    "bool": 0x00,
    "u8": 0x01,
    "u64": 0x02,
    "u128": 0x03,
    "address": 0x04,
    "signer": 0x05,
    "u16": 0x08,
    "u32": 0x09,
    "u256": 0x0A,
}


def encode_type_tag(spec: str) -> bytes:
    """Recursively BCS-encode a Sui Move TypeTag (primitive, vector<T>, or StructTag)."""
    s = spec.strip()
    if not s:
        raise ValueError("Empty TypeTag specification")
    low = s.lower()
    if low in _PRIMITIVE_TYPE_TAGS:
        return bytes([_PRIMITIVE_TYPE_TAGS[low]])
    if low.startswith("vector<") and s.endswith(">"):
        inner = s[7:-1].strip()
        return b"\x06" + encode_type_tag(inner)
    lt_idx = s.find("<")
    if lt_idx != -1:
        if not s.endswith(">"):
            raise ValueError(f"Unclosed generic TypeTag: {spec!r}")
        head = s[:lt_idx]
        generic_inner = s[lt_idx + 1 : -1]
        type_args = _split_top_level_type_args(generic_inner)
    else:
        head = s
        type_args = []
    if "::" not in head and not type_args and head.isidentifier():
        # Uninstantiated Move generic type parameter (e.g. T0, T1, CoinType);
        # substitute canonical 0x2::sui::SUI so batch BCS encoding does not abort.
        return encode_type_tag(SUI_COIN_TYPE_TAG)
    parts = [p.strip() for p in head.split("::")]
    if len(parts) != 3 or not parts[1] or not parts[2]:
        raise ValueError(f"Invalid StructTag format (expected addr::mod::Name): {spec!r}")
    if not _is_valid_move_ident(parts[1]) or not _is_valid_move_ident(parts[2]):
        raise ValueError(f"Invalid StructTag module/name identifier: {spec!r}")
    addr_bytes = decode_sui_address_32(parts[0])
    mod_bytes = parts[1].encode("utf-8")
    name_bytes = parts[2].encode("utf-8")
    out = bytearray([0x07])  # TypeTag::Struct
    out.extend(addr_bytes)
    out.extend(encode_uleb128(len(mod_bytes)))
    out.extend(mod_bytes)
    out.extend(encode_uleb128(len(name_bytes)))
    out.extend(name_bytes)
    out.extend(encode_uleb128(len(type_args)))
    for targ in type_args:
        out.extend(encode_type_tag(targ))
    return bytes(out)


class WitnessValidationError(ValueError):
    """Raised when solver output cannot be converted into typed, bounded PTB values."""


@dataclass(frozen=True)
class TypedWitnessValue:
    """One typed scalar extracted from an SMT model or an existing BCS scalar."""

    name: str
    move_type: str
    value: int | bool
    width: int | None = None


@dataclass(frozen=True)
class PreparedWitness:
    """SMT-free witness bytes plus optional strictly typed model values."""

    raw_bytes: bytes
    values: tuple[TypedWitnessValue, ...] = ()
    source: str = "binary_bcs"
    strict_typed: bool = False


_SMT_TEXT_MARKERS = (
    "define-fun",
    "declare-fun",
    "declare-const",
    "check-sat",
    "get-value",
    "set-logic",
)
_MOVE_UNSIGNED_WIDTHS = {"u8": 8, "u16": 16, "u32": 32, "u64": 64, "u128": 128, "u256": 256}


def _looks_like_smt_lib_text(text: str) -> bool:
    stripped = text.strip()
    low = stripped.lower()
    if any(marker in low for marker in _SMT_TEXT_MARKERS):
        return True
    first = low.split(None, 1)[0] if low else ""
    return first in {"sat", "unsat", "unknown"} and (
        len(low) == len(first) or "(" in stripped
    )


def _looks_like_smt_lib_bytes(raw: bytes) -> bool:
    low = bytes(raw).lower()
    if any(marker.encode("ascii") in low for marker in _SMT_TEXT_MARKERS):
        return True
    try:
        return _looks_like_smt_lib_text(bytes(raw).decode("utf-8"))
    except UnicodeDecodeError:
        return False


def _assert_no_smt_lib_bytes(raw: bytes) -> None:
    if not isinstance(raw, (bytes, bytearray)):
        raise WitnessValidationError("PTB Pure arguments must be bytes")
    if _looks_like_smt_lib_bytes(bytes(raw)):
        raise WitnessValidationError(
            "RAW_SMT_LIB_IN_PTB_PURE: parse typed model values instead of injecting solver stdout"
        )


def _smt_tokens(text: str) -> list[str]:
    """Tokenize the small SMT-LIB model subset without regex/backtracking."""
    tokens: list[str] = []
    cursor = 0
    while cursor < len(text):
        ch = text[cursor]
        if ch.isspace():
            cursor += 1
            continue
        if ch in "()":
            tokens.append(ch)
            cursor += 1
            continue
        end = cursor
        while end < len(text) and not text[end].isspace() and text[end] not in "()":
            end += 1
        tokens.append(text[cursor:end])
        cursor = end
    return tokens


def _parse_smt_atom(tokens: Sequence[str], index: int) -> tuple[int | bool, int | None, int]:
    """Parse a numeric/bool atom or `(_ bvN W)` and return value, width, next index."""
    if index >= len(tokens):
        raise WitnessValidationError("UNPARSED_SMT_MODEL: missing model value")
    token = tokens[index]
    if token == "(":
        if (
            index + 4 < len(tokens)
            and tokens[index + 1] == "_"
            and tokens[index + 2].lower().startswith("bv")
            and tokens[index + 2][2:].isdigit()
            and tokens[index + 3].isdigit()
            and tokens[index + 4] == ")"
        ):
            value = int(tokens[index + 2][2:])
            width = int(tokens[index + 3])
            if width <= 0 or value < 0 or value >= (1 << width):
                raise WitnessValidationError("UNPARSED_SMT_MODEL: invalid bitvector literal")
            return value, width, index + 5
        raise WitnessValidationError("UNPARSED_SMT_MODEL: unsupported compound model value")
    low = token.lower()
    if low in {"true", "false"}:
        return low == "true", None, index + 1
    try:
        if low.startswith("#x") and len(low) > 2 and all(c in _HEX_CHARS for c in low[2:]):
            return int(low[2:], 16), 4 * len(low[2:]), index + 1
        if low.startswith("0x") and len(low) > 2 and all(c in _HEX_CHARS for c in low[2:]):
            return int(low[2:], 16), 4 * len(low[2:]), index + 1
        if low.startswith("#b") and len(low) > 2 and all(c in "01" for c in low[2:]):
            return int(low[2:], 2), len(low[2:]), index + 1
        if token.isdigit():
            return int(token, 10), None, index + 1
    except ValueError as exc:
        raise WitnessValidationError("UNPARSED_SMT_MODEL: invalid numeric literal") from exc
    raise WitnessValidationError(f"UNPARSED_SMT_MODEL: unsupported value {token!r}")


def _move_type_for_width(width: int) -> str:
    for move_type, bits in _MOVE_UNSIGNED_WIDTHS.items():
        if bits == width:
            return move_type
    raise WitnessValidationError(f"UNPARSED_SMT_MODEL: unsupported bit width {width}")


def parse_typed_smt_witness_values(text: str) -> tuple[TypedWitnessValue, ...]:
    """Parse `define-fun` models (and simple get-value pairs) into bounded scalar values.

    Any malformed/unsupported `define-fun` rejects the complete model. No source text is
    retained in the returned values or in the canonical bytes produced later.
    """
    if not isinstance(text, str) or not _looks_like_smt_lib_text(text):
        raise WitnessValidationError("UNPARSED_SMT_MODEL: expected SMT-LIB solver output")
    if text.strip().lower().startswith("unsat"):
        raise WitnessValidationError("UNSAT_HAS_NO_WITNESS")
    tokens = _smt_tokens(text)
    values: list[TypedWitnessValue] = []
    define_count = 0
    cursor = 0
    while cursor < len(tokens):
        if tokens[cursor] == "(" and cursor + 1 < len(tokens) and tokens[cursor + 1] == "define-fun":
            define_count += 1
            if cursor + 6 >= len(tokens) or tokens[cursor + 3] != "(" or tokens[cursor + 4] != ")":
                raise WitnessValidationError("UNPARSED_SMT_MODEL: malformed define-fun")
            name = tokens[cursor + 2]
            pos = cursor + 5
            sort_token = tokens[pos]
            sort_width: int | None = None
            if sort_token == "(":
                if (
                    pos + 4 < len(tokens)
                    and tokens[pos + 1] == "_"
                    and tokens[pos + 2] == "BitVec"
                    and tokens[pos + 3].isdigit()
                    and tokens[pos + 4] == ")"
                ):
                    sort_width = int(tokens[pos + 3])
                    move_type = _move_type_for_width(sort_width)
                    pos += 5
                else:
                    raise WitnessValidationError("UNPARSED_SMT_MODEL: unsupported define-fun sort")
            else:
                move_type = sort_token.lower() if sort_token.lower() != "int" else "Int"
                if move_type not in {*_MOVE_UNSIGNED_WIDTHS, "Int", "bool", "address"}:
                    raise WitnessValidationError(
                        f"UNPARSED_SMT_MODEL: unsupported sort {sort_token!r}"
                    )
                pos += 1
            value, literal_width, pos = _parse_smt_atom(tokens, pos)
            if pos >= len(tokens) or tokens[pos] != ")":
                raise WitnessValidationError("UNPARSED_SMT_MODEL: unclosed define-fun")
            pos += 1
            if move_type == "bool":
                if not isinstance(value, bool):
                    raise WitnessValidationError("UNPARSED_SMT_MODEL: Bool requires true/false")
            else:
                if isinstance(value, bool):
                    raise WitnessValidationError("UNPARSED_SMT_MODEL: numeric sort requires a number")
                limit_bits = sort_width or (256 if move_type in {"Int", "address"} else _MOVE_UNSIGNED_WIDTHS[move_type])
                if value < 0 or value >= (1 << limit_bits):
                    raise WitnessValidationError("WITNESS_TYPE_RANGE: model value exceeds its declared sort")
                if literal_width is not None and sort_width is not None and literal_width > sort_width:
                    raise WitnessValidationError("WITNESS_TYPE_RANGE: literal wider than declared sort")
            values.append(TypedWitnessValue(name, move_type, value, sort_width or literal_width))
            cursor = pos
            continue
        cursor += 1

    if define_count == 0:
        # Z3 get-value often prints `((amount 7))` without define-fun/type declarations.
        reserved = {"_", "sat", "unsat", "unknown", "check-sat", "get-value", "set-logic", "assert"}
        cursor = 0
        while cursor + 3 < len(tokens):
            name = tokens[cursor + 1] if tokens[cursor] == "(" else ""
            if (
                name
                and name not in reserved
                and (name[0].isalpha() or name[0] == "_")
                and all(c.isalnum() or c in "_.-" for c in name)
            ):
                try:
                    value, width, next_pos = _parse_smt_atom(tokens, cursor + 2)
                except WitnessValidationError:
                    cursor += 1
                    continue
                if next_pos < len(tokens) and tokens[next_pos] == ")":
                    if isinstance(value, bool):
                        move_type = "bool"
                    elif width is not None:
                        move_type = _move_type_for_width(width)
                    else:
                        move_type = "Int"
                    if not isinstance(value, bool) and value >= (1 << 256):
                        raise WitnessValidationError("WITNESS_TYPE_RANGE: integer exceeds u256")
                    values.append(TypedWitnessValue(name, move_type, value, width))
                    cursor = next_pos + 1
                    continue
            cursor += 1
    if not values:
        raise WitnessValidationError("UNPARSED_SMT_MODEL: no typed scalar witness values found")
    return tuple(values)


def _binary_witness_values(raw: bytes) -> tuple[TypedWitnessValue, ...]:
    by_len = {1: "u8", 2: "u16", 4: "u32", 8: "u64", 16: "u128", 32: "u256"}
    move_type = by_len.get(len(raw))
    if move_type is None:
        return ()
    return (TypedWitnessValue("binary", move_type, int.from_bytes(raw, "little"), len(raw) * 8),)


def _canonical_typed_witness_bytes(values: Sequence[TypedWitnessValue]) -> bytes:
    out = bytearray()
    for item in values:
        if isinstance(item.value, bool):
            out.append(1 if item.value else 0)
            continue
        width = item.width or 256
        if item.move_type == "address":
            out.extend(int(item.value).to_bytes(32, "big"))
        else:
            out.extend(int(item.value).to_bytes(max(1, width // 8), "little"))
    return bytes(out)


def prepare_ptb_witness(raw: bytes | str | PreparedWitness | None) -> PreparedWitness:
    """Return SMT-free witness bytes; parse solver stdout into typed scalars or fail closed."""
    if isinstance(raw, PreparedWitness):
        _assert_no_smt_lib_bytes(raw.raw_bytes)
        return raw
    if raw is None:
        return PreparedWitness(struct.pack("<Q", 0), source="default_zero")
    if isinstance(raw, str):
        if _looks_like_smt_lib_text(raw):
            values = parse_typed_smt_witness_values(raw)
            return PreparedWitness(
                _canonical_typed_witness_bytes(values), values, source="smt_model_typed", strict_typed=True
            )
        cleaned = raw.strip()
        try:
            if cleaned.lower().startswith("0x"):
                body = cleaned[2:]
                if len(body) % 2 or not body or any(c not in _HEX_CHARS for c in body):
                    raise ValueError("invalid hex")
                raw_bytes = bytes.fromhex(body)
            elif cleaned.isdigit():
                value = int(cleaned)
                if value >= (1 << 256):
                    raise ValueError("integer exceeds u256")
                raw_bytes = value.to_bytes(32, "little")
            else:
                raise ValueError("not a typed scalar or SMT model")
        except ValueError as exc:
            raise WitnessValidationError(f"INVALID_WITNESS_ENCODING: {exc}") from exc
        return PreparedWitness(raw_bytes, _binary_witness_values(raw_bytes), source="text_scalar")
    if not isinstance(raw, (bytes, bytearray)):
        raise WitnessValidationError("INVALID_WITNESS_ENCODING: expected bytes, hex, integer text, or SMT model")
    raw_bytes = bytes(raw)
    if _looks_like_smt_lib_bytes(raw_bytes):
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WitnessValidationError("UNPARSED_SMT_MODEL: solver output is not UTF-8") from exc
        values = parse_typed_smt_witness_values(text)
        return PreparedWitness(
            _canonical_typed_witness_bytes(values), values, source="smt_model_typed", strict_typed=True
        )
    return PreparedWitness(raw_bytes, _binary_witness_values(raw_bytes), source="binary_bcs")


def _witness_raw_bytes(witness: bytes | PreparedWitness) -> bytes:
    return witness.raw_bytes if isinstance(witness, PreparedWitness) else prepare_ptb_witness(witness).raw_bytes


def _typed_witness_int(witness: PreparedWitness, move_type: str) -> int | bool:
    """Select a compatible typed model value and enforce the destination Move range."""
    target = move_type.lower()
    exact = [v for v in witness.values if v.move_type.lower() == target]
    generic: list[TypedWitnessValue] = []
    if target == "address":
        generic = [v for v in witness.values if v.move_type in {"Int", "u256"}]
    elif target == "bool":
        generic = [v for v in witness.values if v.move_type == "Int" and v.value in {0, 1}]
    elif target in _MOVE_UNSIGNED_WIDTHS:
        generic = [v for v in witness.values if v.move_type == "Int"]
    for item in (*exact, *generic):
        value = item.value
        if target == "bool":
            if isinstance(value, bool):
                return value
            if value in {0, 1}:
                return bool(value)
            continue
        if isinstance(value, bool):
            continue
        bits = 256 if target == "address" else _MOVE_UNSIGNED_WIDTHS[target]
        if 0 <= value < (1 << bits):
            return int(value)
    available = ",".join(v.move_type for v in witness.values)
    raise WitnessValidationError(
        f"WITNESS_TYPE_MISMATCH: no in-range {target} value in typed model ({available})"
    )


@dataclass(frozen=True)
class CallArgPure:
    raw_bytes: bytes

    def to_bcs(self) -> bytes:
        _assert_no_smt_lib_bytes(self.raw_bytes)
        return b"\x00" + encode_uleb128(len(self.raw_bytes)) + self.raw_bytes

    def describe(self) -> str:
        return f"Pure(len={len(self.raw_bytes)})"


@dataclass(frozen=True)
class CallArgSharedObject:
    object_id: str
    initial_shared_version: int
    mutable: bool = True

    def to_bcs(self) -> bytes:
        out = bytearray([0x01, 0x01])  # CallArg::Object -> ObjectArg::SharedObject
        out.extend(decode_sui_address_32(self.object_id))
        out.extend(struct.pack("<Q", int(self.initial_shared_version)))
        out.append(1 if self.mutable else 0)
        return bytes(out)

    def describe(self) -> str:
        mut_s = "true" if self.mutable else "false"
        return f"SharedObject({self.object_id}, init_ver={self.initial_shared_version}, mut={mut_s})"


@dataclass(frozen=True)
class CallArgImmOrOwnedObject:
    object_id: str
    version: int
    digest_b58: str

    def to_bcs(self) -> bytes:
        out = bytearray([0x01, 0x00])  # CallArg::Object -> ObjectArg::ImmOrOwnedObject
        out.extend(decode_sui_address_32(self.object_id))
        out.extend(struct.pack("<Q", int(self.version)))
        digest_bytes = decode_base58_digest_32(self.digest_b58)
        out.extend(encode_uleb128(len(digest_bytes)))
        out.extend(digest_bytes)
        return bytes(out)

    def describe(self) -> str:
        return f"ImmOrOwnedObject({self.object_id}, ver={self.version})"


CallArg = CallArgPure | CallArgSharedObject | CallArgImmOrOwnedObject


@dataclass(frozen=True)
class PtbArgument:
    kind: str  # "gas_coin" | "input" | "result" | "nested_result"
    index: int = 0
    sub_index: int = 0

    def to_bcs(self) -> bytes:
        if self.kind == "gas_coin":
            return b"\x00"
        if self.kind == "input":
            return b"\x01" + struct.pack("<H", self.index)
        if self.kind == "result":
            return b"\x02" + struct.pack("<H", self.index)
        if self.kind == "nested_result":
            return b"\x03" + struct.pack("<HH", self.index, self.sub_index)
        raise ValueError(f"Unsupported PtbArgument kind: {self.kind!r}")

    def describe(self) -> str:
        if self.kind == "gas_coin":
            return "GasCoin"
        if self.kind == "input":
            return f"Input({self.index})"
        if self.kind == "result":
            return f"Result({self.index})"
        if self.kind == "nested_result":
            return f"NestedResult({self.index}, {self.sub_index})"
        return self.kind


@dataclass(frozen=True)
class MoveCallCommand:
    package_id: str
    module: str
    function: str
    type_arguments: tuple[str, ...] = ()
    arguments: tuple[PtbArgument, ...] = ()

    def to_bcs(self) -> bytes:
        if not _is_valid_move_ident(self.module) or not _is_valid_move_ident(self.function):
            raise ValueError(
                f"Invalid MoveCall identifier: {self.module!r}::{self.function!r}"
            )
        out = bytearray([0x00])  # Command::MoveCall
        out.extend(decode_sui_address_32(self.package_id))
        mod_b = self.module.encode("utf-8")
        fn_b = self.function.encode("utf-8")
        out.extend(encode_uleb128(len(mod_b)))
        out.extend(mod_b)
        out.extend(encode_uleb128(len(fn_b)))
        out.extend(fn_b)
        out.extend(encode_uleb128(len(self.type_arguments)))
        for tag in self.type_arguments:
            out.extend(encode_type_tag(tag))
        out.extend(encode_uleb128(len(self.arguments)))
        for arg in self.arguments:
            out.extend(arg.to_bcs())
        return bytes(out)

    def to_debug_dict(self, cmd_index: int) -> dict[str, Any]:
        return {
            "index": cmd_index,
            "label": f"cmd[{cmd_index}]",
            "kind": "MoveCall",
            "package_id": self.package_id,
            "module": self.module,
            "function": self.function,
            "type_arguments": list(self.type_arguments),
            "arguments": [a.describe() for a in self.arguments],
        }


@dataclass(frozen=True)
class TransferObjectsCommand:
    """Sui PTB Command::TransferObjects (BCS enum variant 1)."""

    objects: tuple[PtbArgument, ...]
    address: PtbArgument

    def to_bcs(self) -> bytes:
        if not self.objects:
            raise ValueError("TransferObjects requires at least one object")
        out = bytearray([0x01])  # Command::TransferObjects
        out.extend(encode_uleb128(len(self.objects)))
        for obj in self.objects:
            out.extend(obj.to_bcs())
        out.extend(self.address.to_bcs())
        return bytes(out)

    def to_debug_dict(self, cmd_index: int) -> dict[str, Any]:
        objects = [obj.describe() for obj in self.objects]
        return {
            "index": cmd_index,
            "label": f"cmd[{cmd_index}]",
            "kind": "TransferObjects",
            "package_id": "",
            "module": "ptb",
            "function": "TransferObjects",
            "type_arguments": [],
            "objects": objects,
            "address": self.address.describe(),
            "arguments": [f"[{', '.join(objects)}]", self.address.describe()],
        }


@dataclass(frozen=True)
class SplitCoinsCommand:
    """Sui PTB Command::SplitCoins (BCS enum variant 2: coin: Argument, amounts: vector<Argument>)."""

    coin: PtbArgument
    amounts: tuple[PtbArgument, ...]

    def to_bcs(self) -> bytes:
        out = bytearray([0x02])  # Command::SplitCoins
        out.extend(self.coin.to_bcs())
        out.extend(encode_uleb128(len(self.amounts)))
        for amt in self.amounts:
            out.extend(amt.to_bcs())
        return bytes(out)

    def to_debug_dict(self, cmd_index: int) -> dict[str, Any]:
        amt_strs = [a.describe() for a in self.amounts]
        return {
            "index": cmd_index,
            "label": f"cmd[{cmd_index}]",
            "kind": "SplitCoins",
            "package_id": "",
            "module": "ptb",
            "function": "SplitCoins",
            "type_arguments": [],
            "coin": self.coin.describe(),
            "amounts": amt_strs,
            "arguments": [self.coin.describe(), f"[{', '.join(amt_strs)}]"],
        }


PtbCommand = MoveCallCommand | TransferObjectsCommand | SplitCoinsCommand


def validate_ptb_command_linkage(
    commands: Sequence[PtbCommand],
    inputs: Sequence[CallArg] = (),
    *,
    multistep_flow: Mapping[str, Any] | None = None,
) -> None:
    """Validate package IDs, identifiers and backwards-only PTB result linkage.

    A producer and consumer from one Move upgrade family must use the exact same
    resolved call package; original/published IDs must never be mixed accidentally.
    """
    for cmd_idx, command in enumerate(commands):
        if isinstance(command, MoveCallCommand):
            package_bytes = decode_sui_address_32(command.package_id)
            if package_bytes == b"\x00" * 32:
                raise ValueError("PACKAGE_LINKAGE_MISMATCH: zero MoveCall package ID")
            if not _is_valid_move_ident(command.module) or not _is_valid_move_ident(command.function):
                raise ValueError(
                    f"Invalid MoveCall identifier at command {cmd_idx}: "
                    f"{command.module!r}::{command.function!r}"
                )
            for type_arg in command.type_arguments:
                encode_type_tag(type_arg)
            arguments: Sequence[PtbArgument] = command.arguments
        elif isinstance(command, SplitCoinsCommand):
            arguments = (command.coin, *command.amounts)
        elif isinstance(command, TransferObjectsCommand):
            arguments = (*command.objects, command.address)
        else:
            raise ValueError(f"Unsupported PTB command at index {cmd_idx}")
        for arg in arguments:
            if arg.index < 0 or arg.sub_index < 0:
                raise ValueError(f"Negative PTB argument linkage at command {cmd_idx}")
            if arg.kind == "input":
                if arg.index >= len(inputs):
                    raise ValueError(f"Input({arg.index}) out of range at command {cmd_idx}")
            elif arg.kind in {"result", "nested_result"}:
                if arg.index >= cmd_idx:
                    raise ValueError(
                        f"COMMAND_LINKAGE_ERROR: {arg.describe()} at command {cmd_idx} "
                        "must reference an earlier command"
                    )
                producer = commands[arg.index]
                if arg.kind == "result" and not isinstance(producer, MoveCallCommand):
                    raise ValueError(
                        f"COMMAND_LINKAGE_ERROR: Result({arg.index}) requires a MoveCall producer"
                    )
            elif arg.kind != "gas_coin":
                raise ValueError(f"Unsupported PTB argument kind {arg.kind!r}")

    if multistep_flow and multistep_flow.get("same_package_family"):
        producer_idx = int(multistep_flow.get("producer_command_index", -1))
        consumer_idx = int(multistep_flow.get("consumer_command_index", -1))
        if not (0 <= producer_idx < consumer_idx < len(commands)):
            raise ValueError("PACKAGE_LINKAGE_MISMATCH: invalid producer/consumer command order")
        producer = commands[producer_idx]
        consumer = commands[consumer_idx]
        if not isinstance(producer, MoveCallCommand) or not isinstance(consumer, MoveCallCommand):
            raise ValueError("PACKAGE_LINKAGE_MISMATCH: linked commands must be MoveCalls")
        if decode_sui_address_32(producer.package_id) != decode_sui_address_32(consumer.package_id):
            # PKG-152: a family-linked producer may legitimately resolve to a different
            # on-chain upgrade version than the consumer when that package was itself
            # bytecode-verified to contain module::function (FunctionNotFound fix for
            # command 0). Unverified or mismatched family splits still fail closed.
            producer_verified = str(
                multistep_flow.get("producer_package_resolution_source") or ""
            ).endswith("bytecode_verified")
            if not producer_verified:
                raise ValueError(
                    "PACKAGE_LINKAGE_MISMATCH: one upgrade family uses different packages at "
                    f"commands {producer_idx} and {consumer_idx} without bytecode-verified "
                    "producer package resolution"
                )
        for command, key in (
            (producer, "producer_package_id"),
            (consumer, "consumer_package_id"),
        ):
            expected = str(multistep_flow.get(key) or "")
            if expected and decode_sui_address_32(expected) != decode_sui_address_32(command.package_id):
                raise ValueError(f"PACKAGE_LINKAGE_MISMATCH: stale {key}")


@dataclass(frozen=True)
class GasObjectRef:
    object_id: str
    version: int
    digest_b58: str

    def to_bcs(self) -> bytes:
        digest_bytes = decode_base58_digest_32(self.digest_b58)
        return (
            decode_sui_address_32(self.object_id)
            + struct.pack("<Q", int(self.version))
            + encode_uleb128(len(digest_bytes))
            + digest_bytes
        )


def build_unsigned_transaction_data_v1(
    *,
    inputs: Sequence[CallArg],
    commands: Sequence[PtbCommand],
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    gas_payment: Sequence[GasObjectRef] = (),
    gas_price: int = DEFAULT_GAS_PRICE_MIST,
    gas_budget: int = DEFAULT_GAS_BUDGET_MIST,
) -> bytes:
    """Deterministically serialize an unsigned Sui BCS TransactionData::V1 PTB."""
    if not commands:
        raise ValueError("PTB must contain at least one command")
    validate_ptb_command_linkage(commands, inputs)
    sender_bytes = decode_sui_address_32(sender)
    if sender_bytes == b"\x00" * 32:
        raise ValueError("Sender must be a non-zero funded local-fork address")

    out = bytearray([0x00, 0x00])  # TransactionData::V1, TransactionKind::ProgrammableTransaction
    out.extend(encode_uleb128(len(inputs)))
    for inp in inputs:
        out.extend(inp.to_bcs())
    out.extend(encode_uleb128(len(commands)))
    for cmd in commands:
        out.extend(cmd.to_bcs())

    # sender: SuiAddress
    out.extend(sender_bytes)
    # gas_data: GasData { payment: Vec<ObjectRef>, owner: SuiAddress, price: u64, budget: u64 }
    out.extend(encode_uleb128(len(gas_payment)))
    for ref in gas_payment:
        out.extend(ref.to_bcs())
    out.extend(sender_bytes)
    out.extend(struct.pack("<QQ", int(gas_price), int(gas_budget)))
    # expiration: TransactionExpiration::None
    out.append(0x00)
    return bytes(out)


def is_structural_transaction_data_v1(raw: bytes) -> bool:
    """Check minimum structural header and length for BCS TransactionData::V1."""
    return len(raw) >= 85 and raw[0] == 0x00 and raw[1] == 0x00


# ---------------------------------------------------------------------------
# Minimal Protobuf Wire Codec for sui.rpc.v2 (Zero Generated Stubs Required)
# ---------------------------------------------------------------------------


def _pb_varint_encode(value: int) -> bytes:
    if value < 0:
        value &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _pb_varint_decode(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for shift in range(0, 70, 7):
        if offset >= len(data):
            raise ValueError("truncated protobuf varint")
        b = data[offset]
        offset += 1
        value |= (b & 0x7F) << shift
        if b < 0x80:
            return value, offset
    raise ValueError("protobuf varint overflow")


def _pb_parse_fields(data: bytes) -> dict[int, list[Any]]:
    fields: dict[int, list[Any]] = {}
    offset = 0
    while offset < len(data):
        tag, offset = _pb_varint_decode(data, offset)
        field_num = tag >> 3
        wire_type = tag & 0x07
        if field_num == 0:
            raise ValueError("invalid protobuf field 0")
        if wire_type == 0:
            val, offset = _pb_varint_decode(data, offset)
        elif wire_type == 2:
            size, offset = _pb_varint_decode(data, offset)
            if size > len(data) - offset:
                raise ValueError("truncated protobuf length-delimited field")
            val = data[offset : offset + size]
            offset += size
        elif wire_type == 1:
            if offset + 8 > len(data):
                raise ValueError("truncated protobuf fixed64")
            val = data[offset : offset + 8]
            offset += 8
        elif wire_type == 5:
            if offset + 4 > len(data):
                raise ValueError("truncated protobuf fixed32")
            val = data[offset : offset + 4]
            offset += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire_type}")
        fields.setdefault(field_num, []).append(val)
    return fields


def _pb_field_varint(field_num: int, val: int) -> bytes:
    return _pb_varint_encode((field_num << 3) | 0) + _pb_varint_encode(val)


def _pb_field_bytes(field_num: int, payload: bytes) -> bytes:
    return _pb_varint_encode((field_num << 3) | 2) + _pb_varint_encode(len(payload)) + payload


def _pb_field_str(field_num: int, text: str) -> bytes:
    return _pb_field_bytes(field_num, text.encode("utf-8"))


def _pb_field_mask(paths: Sequence[str]) -> bytes:
    return b"".join(_pb_field_str(1, p) for p in paths)


def _pb_first_str(fields: Mapping[int, list[Any]], tag: int, default: str = "") -> str:
    vals = fields.get(tag)
    if vals and isinstance(vals[0], bytes):
        return vals[0].decode("utf-8", errors="replace")
    return default


def _pb_first_int(fields: Mapping[int, list[Any]], tag: int, default: int = 0) -> int:
    vals = fields.get(tag)
    if vals and isinstance(vals[0], int):
        return int(vals[0])
    return default


def _pb_first_bytes(fields: Mapping[int, list[Any]], tag: int) -> bytes | None:
    vals = fields.get(tag)
    if vals and isinstance(vals[0], bytes):
        return vals[0]
    return None


def _is_valid_move_ident(text: str) -> bool:
    """Linear O(n) check for a valid Move ASCII identifier."""
    if not text or text[0].isdigit():
        return False
    return all(ch in _IDENT_CHARS for ch in text)


def _extract_package_modules_from_proto(pkg_raw: bytes) -> dict[str, bytes]:
    """Extract `{module_name: mv_bytecode}` from `sui.rpc.v2.Package.modules` (tags 4/3/2)."""
    try:
        pkg_fields = _pb_parse_fields(pkg_raw)
    except ValueError:
        return {}
    modules: dict[str, bytes] = {}
    for candidate_tag in (4, 3, 2):
        entries = pkg_fields.get(candidate_tag, [])
        if not entries:
            continue
        parsed_any = False
        for mod_raw in entries:
            if not isinstance(mod_raw, bytes):
                continue
            try:
                mod_fields = _pb_parse_fields(mod_raw)
            except ValueError:
                continue
            mod_name = _pb_first_str(mod_fields, 1)
            mod_bytes = _pb_first_bytes(mod_fields, 2)
            if _is_valid_move_ident(mod_name) and mod_bytes is not None:
                modules[mod_name] = mod_bytes
                parsed_any = True
        if parsed_any:
            break
    return modules


def _extract_type_origin_table_from_proto(pkg_raw: bytes) -> list[dict[str, str]]:
    """Extract Move type-origin package IDs from sui.rpc.v2.Package.type_origin_table (tag 5)."""
    try:
        fields = _pb_parse_fields(pkg_raw)
    except ValueError:
        return []
    origins: list[dict[str, str]] = []
    for entry in fields.get(5, []):
        if not isinstance(entry, bytes):
            continue
        try:
            item = _pb_parse_fields(entry)
        except ValueError:
            continue
        package_id = _pb_first_str(item, 3)
        if package_id:
            origins.append({
                "module_name": _pb_first_str(item, 1),
                "struct_name": _pb_first_str(item, 2),
                "package_id": package_id,
            })
    return origins


def _mv_bytecode_contains_identifier(mv_bytes: bytes, ident: str) -> bool:
    """Check whether `ident` appears as a Move identifier in `.mv` bytecode (ULEB128 or ASCII boundary)."""
    if not mv_bytes or not ident:
        return False
    try:
        ident_bytes = ident.encode("ascii")
    except UnicodeEncodeError:
        return False
    # 1. Exact Move bytecode identifier table entry: ULEB128(len) + ASCII bytes
    uleb_prefixed = encode_uleb128(len(ident_bytes)) + ident_bytes
    if uleb_prefixed in mv_bytes:
        return True
    # 2. Bounded ASCII identifier scan (handles synthetic bytecode without ULEB128 prefix)
    ident_ascii = frozenset(b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
    start = 0
    ident_len = len(ident_bytes)
    total_len = len(mv_bytes)
    while True:
        pos = mv_bytes.find(ident_bytes, start)
        if pos == -1:
            return False
        before_ok = pos == 0 or mv_bytes[pos - 1] not in ident_ascii
        after_pos = pos + ident_len
        after_ok = after_pos >= total_len or mv_bytes[after_pos] not in ident_ascii
        if before_ok and after_ok:
            return True
        start = pos + 1


def package_bytecode_contains_module_and_fn(
    obj: Mapping[str, Any], module_name: str, function_name: str
) -> bool | None:
    """Inspect decoded GetObject `package_modules` for `(module_name, function_name)`.

    Returns:
      - `True` when `module_name` exists in `package_modules` and `function_name` appears in its `.mv` bytecode.
      - `False` when `package_modules` is populated (or `object_type == "package"` with modules inspected)
        and either the module or function identifier is absent.
      - `None` when bytecode metadata is unavailable (e.g. legacy mock without `package_modules`).
    """
    pkg_modules = obj.get("package_modules")
    if not isinstance(pkg_modules, Mapping) or not pkg_modules:
        if str(obj.get("object_type") or "").strip().lower() == "package" and isinstance(
            pkg_modules, Mapping
        ):
            return False
        return None
    mod_target = module_name.strip()
    fn_target = function_name.strip()
    if not mod_target:
        return None
    mv_bytes = pkg_modules.get(mod_target)
    if mv_bytes is None:
        mod_low = mod_target.lower()
        for k, v in pkg_modules.items():
            if str(k).lower() == mod_low:
                mv_bytes = v
                break
    if not isinstance(mv_bytes, (bytes, bytearray)):
        return False
    if not fn_target:
        return True
    return _mv_bytecode_contains_identifier(bytes(mv_bytes), fn_target)


def encode_get_object_request(object_id: str) -> bytes:
    """Encode sui.rpc.v2.GetObjectRequest including `package` for on-chain `.mv` module inspection."""
    mask = _pb_field_mask(
        [
            "object_id",
            "version",
            "digest",
            "owner",
            "object_type",
            "contents",
            "package",
            "balance",
        ]
    )
    return _pb_field_str(1, object_id) + _pb_field_bytes(3, mask)


def decode_get_object_response(raw: bytes) -> dict[str, Any]:
    """Decode sui.rpc.v2.GetObjectResponse into a structured dict (with Package.modules bytecode)."""
    top = _pb_parse_fields(raw)
    obj_raw = _pb_first_bytes(top, 1)
    if obj_raw is None:
        return {"found": False}
    obj = _pb_parse_fields(obj_raw)
    owner_msg = _pb_first_bytes(obj, 5)
    initial_shared_version = 0
    if owner_msg is not None:
        o_fields = _pb_parse_fields(owner_msg)
        initial_shared_version = _pb_first_int(o_fields, 3, 0)
    contents_msg = _pb_first_bytes(obj, 8)
    contents_bytes: bytes | None = None
    if contents_msg is not None:
        c_fields = _pb_parse_fields(contents_msg)
        contents_bytes = _pb_first_bytes(c_fields, 2)
    pkg_msg = _pb_first_bytes(obj, 9)
    package_modules: dict[str, bytes] = (
        _extract_package_modules_from_proto(pkg_msg) if pkg_msg is not None else {}
    )
    return {
        "found": True,
        "object_id": _pb_first_str(obj, 2),
        "version": _pb_first_int(obj, 3),
        "initial_shared_version": initial_shared_version,
        "digest": _pb_first_str(obj, 4),
        "object_type": _pb_first_str(obj, 6),
        "balance": _pb_first_int(obj, 101),
        "contents_len": len(contents_bytes) if contents_bytes is not None else 0,
        "contents": contents_bytes,
        "package_modules": package_modules,
        "package_module_names": sorted(package_modules.keys()),
        "type_origin_table": (
            _extract_type_origin_table_from_proto(pkg_msg)
            if pkg_msg is not None
            else []
        ),
    }


def decode_service_info_response(raw: bytes) -> dict[str, Any]:
    """Decode sui.rpc.v2.GetServiceInfoResponse."""
    f = _pb_parse_fields(raw)
    return {
        "chain_id": _pb_first_str(f, 1),
        "chain": _pb_first_str(f, 2),
        "epoch": _pb_first_int(f, 3),
        "checkpoint_height": _pb_first_int(f, 4),
        "lowest_available_checkpoint": _pb_first_int(f, 6),
        "server": _pb_first_str(f, 8),
    }


def encode_simulate_transaction_request(
    tx_bcs: bytes,
    *,
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    do_gas_selection: bool = False,
    checks_enabled: bool = True,
) -> bytes:
    """Encode wire-exact sui.rpc.v2.SimulateTransactionRequest."""
    if not is_structural_transaction_data_v1(tx_bcs):
        raise ValueError("Refused non-BCS TransactionData::V1 payload for SimulateTransaction")
    bcs_msg = _pb_field_str(1, "TransactionData") + _pb_field_bytes(2, tx_bcs)
    tx_msg = _pb_field_bytes(1, bcs_msg)
    if sender.strip():
        tx_msg += _pb_field_str(5, sender.strip())
    mask = _pb_field_mask([
        "transaction.effects",
        "transaction.events",
        "transaction.balance_changes",
        "command_outputs",
    ])
    req = _pb_field_bytes(1, tx_msg) + _pb_field_bytes(2, mask)
    req += _pb_field_varint(3, 0 if checks_enabled else 1)
    req += _pb_field_varint(4, 1 if do_gas_selection else 0)
    return req


def parse_abort_code(error_description: str | None) -> int | None:
    """Linear O(n) extractor for numeric Move abort code from ExecutionError (0 regexes)."""
    if not error_description:
        return None
    low = error_description.lower()
    for marker in ("abort_code", "abort"):
        pos = 0
        while True:
            idx = low.find(marker, pos)
            if idx == -1:
                break
            scan = idx + len(marker)
            while scan < len(low) and low[scan].isspace():
                scan += 1
            if scan < len(low) and low[scan] in ("=", ":"):
                scan += 1
                while scan < len(low) and low[scan].isspace():
                    scan += 1
                num_start = scan
                while scan < len(low) and low[scan].isdigit():
                    scan += 1
                if scan > num_start:
                    return int(low[num_start:scan])
            pos = idx + len(marker)

    ma_idx = low.find("moveabort(")
    if ma_idx != -1:
        end_paren = error_description.find(")", ma_idx)
        segment = error_description[ma_idx : end_paren if end_paren != -1 else len(error_description)]
        comma_idx = segment.rfind(",")
        if comma_idx != -1:
            tail = segment[comma_idx + 1 :].strip()
            digits = []
            for ch in tail:
                if ch.isdigit():
                    digits.append(ch)
                else:
                    break
            if digits:
                return int("".join(digits))
    return None


def decode_simulate_transaction_response(raw: bytes) -> dict[str, Any]:
    """Decode wire-exact sui.rpc.v2.SimulateTransactionResponse into structured fields."""
    top = _pb_parse_fields(raw)
    exec_tx_raw = _pb_first_bytes(top, 1)
    if exec_tx_raw is None:
        return {
            "execution_status": "UNKNOWN",
            "abort_code": None,
            "error_description": None,
            "error_command": None,
            "error_kind": None,
            "gas_used_mist": 0,
            "gas_computation_cost": 0,
            "gas_storage_cost": 0,
            "gas_storage_rebate": 0,
            "balance_changes": [],
            "events_count": 0,
            "tx_digest": "",
        }
    tx_f = _pb_parse_fields(exec_tx_raw)
    tx_digest = _pb_first_str(tx_f, 1)

    execution_status = "UNKNOWN"
    error_description: str | None = None
    error_command: int | None = None
    error_kind: int | None = None
    gas_comp = 0
    gas_stor = 0
    gas_reb = 0

    effects_raw = _pb_first_bytes(tx_f, 4)
    if effects_raw is not None:
        eff_f = _pb_parse_fields(effects_raw)
        status_raw = _pb_first_bytes(eff_f, 4)
        if status_raw is not None:
            st_f = _pb_parse_fields(status_raw)
            if _pb_first_int(st_f, 1, 0) == 1:
                execution_status = "SUCCESS"
            else:
                execution_status = "FAILURE"
                err_raw = _pb_first_bytes(st_f, 2)
                if err_raw is not None:
                    err_f = _pb_parse_fields(err_raw)
                    error_description = _pb_first_str(err_f, 1) or "Transaction execution failed"
                    if 2 in err_f:
                        error_command = _pb_first_int(err_f, 2)
                    if 3 in err_f:
                        error_kind = _pb_first_int(err_f, 3)
        gas_raw = _pb_first_bytes(eff_f, 6)
        if gas_raw is not None:
            gas_f = _pb_parse_fields(gas_raw)
            gas_comp = _pb_first_int(gas_f, 1)
            gas_stor = _pb_first_int(gas_f, 2)
            gas_reb = _pb_first_int(gas_f, 3)

    balance_changes: list[dict[str, Any]] = []
    for bc_raw in tx_f.get(8, []):
        if not isinstance(bc_raw, bytes):
            continue
        bc_f = _pb_parse_fields(bc_raw)
        balance_changes.append({
            "address": _pb_first_str(bc_f, 1),
            "coin_type": _pb_first_str(bc_f, 2),
            "amount": _pb_first_str(bc_f, 3),
        })

    events_count = 0
    events_raw = _pb_first_bytes(tx_f, 5)
    if events_raw is not None:
        ev_f = _pb_parse_fields(events_raw)
        events_count = len(ev_f.get(3, []))

    gas_used_mist = max(0, gas_comp + gas_stor - gas_reb)
    return {
        "execution_status": execution_status,
        "abort_code": parse_abort_code(error_description),
        "error_description": error_description,
        "error_command": error_command,
        "error_kind": error_kind,
        "gas_used_mist": gas_used_mist,
        "gas_computation_cost": gas_comp,
        "gas_storage_cost": gas_stor,
        "gas_storage_rebate": gas_reb,
        "balance_changes": balance_changes,
        "events_count": events_count,
        "tx_digest": tx_digest,
    }


# ---------------------------------------------------------------------------
# Real Balance-Change USD Valuation (149B BCS Pyth + Fail-Closed Coin Pricing)
# ---------------------------------------------------------------------------


def parse_pyth_bcs_149_price_usd(raw: bytes | None) -> float | None:
    """Parse 149-byte BCS Pyth PriceInfoObject into positive finite USD price."""
    if not raw or len(raw) != 149 or raw[48] != 32:
        return None
    arrival = int.from_bytes(raw[32:40], "little")
    attestation = int.from_bytes(raw[40:48], "little")
    price_negative = raw[81]
    magnitude = int.from_bytes(raw[82:90], "little")
    expo_negative = raw[98]
    exponent = int.from_bytes(raw[99:107], "little")
    timestamp = int.from_bytes(raw[107:115], "little")
    if (
        price_negative != 0
        or expo_negative not in (0, 1)
        or exponent > 24
        or magnitude <= 0
        or timestamp <= 0
        or arrival < timestamp
        or attestation < timestamp
    ):
        return None
    val = magnitude * (10.0 ** (-exponent if expo_negative == 1 else exponent))
    return val if math.isfinite(val) and val > 0.0 else None


def price_coin_type_usd(coin_type: str, sui_price_usd: float) -> tuple[int, float] | None:
    """Return (decimals, unit_price_usd) for known Sui coin types, else None (fail-closed)."""
    lc = coin_type.lower()
    if lc.endswith("::sui::sui"):
        return (9, sui_price_usd)
    if any(tok in lc for tok in ("::usdc::usdc", "::usdt::usdt", "::ausd::ausd", "::fdusd::fdusd")):
        return (6, 1.0)
    if "::buck::buck" in lc or "::vusd::vusd" in lc:
        return (9, 1.0)
    return None


def compute_sender_net_delta_usd(
    balance_changes: Sequence[Mapping[str, Any]],
    *,
    sender: str,
    sui_price_usd: float,
) -> float:
    """Compute sender net USD delta from SimulateTransaction balance_changes (fail-closed)."""
    sender_norm = decode_sui_address_32(sender).hex()
    net_usd = 0.0
    for bc in balance_changes:
        addr_raw = str(bc.get("address") or "").strip()
        if addr_raw:
            try:
                if decode_sui_address_32(addr_raw).hex() != sender_norm:
                    continue
            except ValueError:
                continue
        coin_type = str(bc.get("coin_type") or "")
        priced = price_coin_type_usd(coin_type, sui_price_usd)
        if priced is None:
            continue
        decimals, unit_px = priced
        try:
            amount_int = int(str(bc.get("amount") or "0"))
        except ValueError:
            continue
        delta = (amount_int / (10.0**decimals)) * unit_px
        if math.isfinite(delta):
            net_usd += delta
    return round(net_usd, 6) if math.isfinite(net_usd) else 0.0


# ---------------------------------------------------------------------------
# Local PARALLAX gRPC Client
# ---------------------------------------------------------------------------


def _grpc_error_fields(exc: Exception) -> dict[str, Any]:
    """Normalize RpcError/Deadline exceptions into bounded, non-raising diagnostics."""
    code_name = ""
    code_fn = getattr(exc, "code", None)
    if callable(code_fn):
        try:
            code = code_fn()
            raw_name = getattr(code, "name", str(code))
            code_name = str(raw_name).rsplit(".", 1)[-1].strip().upper()
        except Exception:
            code_name = ""
    details_fn = getattr(exc, "details", None)
    try:
        raw_details = details_fn() if callable(details_fn) else str(exc)
    except Exception:
        raw_details = str(exc)
    detail = " ".join(str(raw_details or exc).split())[:512]
    if not code_name and "DEADLINE_EXCEEDED" in detail.upper():
        code_name = "DEADLINE_EXCEEDED"
    label = code_name or type(exc).__name__
    return {
        "grpc_ok": False,
        "grpc_error": f"{label}: {detail}",
        "grpc_code": code_name or "UNKNOWN",
        "error_kind": code_name or type(exc).__name__,
        "error_description": detail,
    }


def _simulate_transaction_error(exc: Exception, *, duration_ms: float = 0.0) -> dict[str, Any]:
    parsed = {
        "execution_status": "GRPC_ERROR",
        "abort_code": parse_abort_code(str(exc)),
        "error_command": None,
        "gas_used_mist": 0,
        "gas_computation_cost": 0,
        "gas_storage_cost": 0,
        "gas_storage_rebate": 0,
        "balance_changes": [],
        "events_count": 0,
        "tx_digest": "",
        "duration_ms": round(float(duration_ms), 2),
    }
    parsed.update(_grpc_error_fields(exc))
    return parsed


class LocalParallaxGrpcClient:
    """Read-only/simulation HTTP/2 gRPC client restricted to local PARALLAX forks."""

    def __init__(self, endpoint: str | None = None, timeout_sec: float = 5.0) -> None:
        self.endpoint = validate_local_endpoint(endpoint or resolve_default_endpoint())
        timeout = float(timeout_sec)
        self.timeout_sec = timeout if math.isfinite(timeout) and timeout > 0 else 5.0

    def _unary(self, method: str, request_bytes: bytes) -> bytes:
        import grpc

        with grpc.insecure_channel(self.endpoint) as channel:
            return channel.unary_unary(method)(request_bytes, timeout=self.timeout_sec)

    def get_service_info(self) -> dict[str, Any]:
        try:
            raw = self._unary("/sui.rpc.v2.LedgerService/GetServiceInfo", b"")
            parsed = decode_service_info_response(raw)
            parsed["grpc_ok"] = True
            return parsed
        except Exception as exc:
            return _grpc_error_fields(exc)

    def get_object(self, object_id: str) -> dict[str, Any]:
        norm_id = "0x" + decode_sui_address_32(object_id).hex()
        try:
            raw = self._unary(
                "/sui.rpc.v2.LedgerService/GetObject",
                encode_get_object_request(norm_id),
            )
            return decode_get_object_response(raw)
        except Exception as exc:
            parsed = {
                "found": False,
                "object_id": norm_id,
            }
            parsed.update(_grpc_error_fields(exc))
            parsed["error"] = parsed["grpc_error"]
            return parsed

    def simulate_transaction(
        self,
        tx_bcs: bytes,
        *,
        sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
        do_gas_selection: bool = False,
    ) -> dict[str, Any]:
        req = encode_simulate_transaction_request(
            tx_bcs, sender=sender, do_gas_selection=do_gas_selection
        )
        t0 = time.perf_counter()
        try:
            raw = self._unary(
                "/sui.rpc.v2.TransactionExecutionService/SimulateTransaction",
                req,
            )
            parsed = decode_simulate_transaction_response(raw)
            parsed["grpc_ok"] = True
            parsed["grpc_error"] = None
        except Exception as exc:
            parsed = _simulate_transaction_error(
                exc, duration_ms=(time.perf_counter() - t0) * 1000.0
            )
        else:
            parsed["duration_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        return parsed


# ---------------------------------------------------------------------------
# Read-Only SQLite IPC Bus Loader
# ---------------------------------------------------------------------------


@dataclass
class E2Candidate:
    queue_ids: list[int]
    job_id: str
    property_id: str
    target_protocol: str
    target_module: str
    target_function: str
    package_digest: str
    checkpoint: int
    primary_tool: str
    secondary_tool: str
    bayes_confidence: float
    witness_bcs_hex: str | None = None
    witness_solver: str | None = None
    source: str = "ipc_validation_queue"
    job_ids: list[str] = field(default_factory=list)


_NOISE_MODULES_FOR_QUEUE: frozenset[str] = frozenset(
    {"string_tools", "math", "u64", "u128", "u256", "fixed_point"}
)


def _is_noise_queue_target(module: str, function: str) -> bool:
    mod_l = module.strip().lower()
    fn_l = function.strip().lower()
    return mod_l in _NOISE_MODULES_FOR_QUEUE or "string_tools" in mod_l or fn_l.endswith("_for_testing")


def _parse_job_ids_arg(raw: str) -> tuple[str, ...]:
    """Parse a comma-separated, case-sensitive exact job-ID filter."""
    parts = [part.strip() for part in str(raw or "").split(",")]
    if not parts or any(not part for part in parts):
        raise argparse.ArgumentTypeError("--job-ids requires non-empty comma-separated job IDs")
    return tuple(dict.fromkeys(parts))


def _candidate_job_ids(candidate: E2Candidate) -> list[str]:
    """Return every queue job represented by a possibly deduplicated candidate."""
    values = candidate.job_ids or [candidate.job_id]
    return list(dict.fromkeys(str(value) for value in values if str(value)))


def load_e2_candidates_readonly(
    db_path: Path,
    *,
    max_extra_sat_witnesses: int = 64,
    include_pending_e1: bool = True,
    max_queue_candidates: int = 128,
    job_ids: Sequence[str] | None = None,
) -> tuple[list[E2Candidate], dict[str, int]]:
    """Load unique VERIFIED_E2 + pending/untested E1 candidates + grounded SAT witnesses strictly read-only."""
    requested_job_ids = (
        None
        if job_ids is None
        else tuple(dict.fromkeys(str(value).strip() for value in job_ids if str(value).strip()))
    )
    queue_job_filter = ""
    queue_params: list[str] = []
    if requested_job_ids is not None:
        if requested_job_ids:
            placeholders = ",".join("?" for _ in requested_job_ids)
            queue_job_filter = f" AND job_id IN ({placeholders})"
            queue_params.extend(requested_job_ids)
        else:
            queue_job_filter = " AND 0"

    resolved = validate_safe_path(db_path, must_exist=True)
    uri = f"file:{resolved.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only = ON;")
        queue_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()
        }
        has_patched_control = "patched_control" in queue_cols
        has_evidence_tier = "evidence_tier" in queue_cols
        tier_or = "OR evidence_tier IN ('E2', 'E3')" if has_evidence_tier else ""
        tier_case = "WHEN status = 'VERIFIED_E2' OR evidence_tier IN ('E2', 'E3') THEN 0" if has_evidence_tier else "WHEN status = 'VERIFIED_E2' THEN 0"
        unproven_or = (
            "OR (status = 'UNPROVEN' AND COALESCE(patched_control, 'NOT_RUN') = 'NOT_RUN')"
            if has_patched_control
            else ""
        )
        if include_pending_e1:
            e2_rows = conn.execute(
                f"""
                SELECT queue_id, job_id, property_id, target_protocol, target_module,
                       target_function, package_digest, checkpoint, primary_tool,
                       secondary_tool, bayes_confidence, status
                FROM ipc_validation_queue
                WHERE (status IN ('PENDING', 'CLAIMED', 'VERIFIED_E2')
                   {tier_or}
                   {unproven_or})
                   {queue_job_filter}
                ORDER BY
                    CASE {tier_case}
                         WHEN status IN ('PENDING', 'CLAIMED') THEN 1
                         ELSE 2 END ASC,
                    queue_id ASC
                """,
                queue_params,
            ).fetchall()
        else:
            e2_rows = conn.execute(
                f"""
                SELECT queue_id, job_id, property_id, target_protocol, target_module,
                       target_function, package_digest, checkpoint, primary_tool,
                       secondary_tool, bayes_confidence, status
                FROM ipc_validation_queue
                WHERE (status = 'VERIFIED_E2' OR evidence_tier IN ('E2', 'E3'))
                  {queue_job_filter}
                ORDER BY queue_id ASC
                """,
                queue_params,
            ).fetchall()

        sat_rows = conn.execute(
            """
            SELECT witness_id, property_id, target_module, target_function,
                   package_digest, solver_family, witness_bcs
            FROM ipc_smt_witnesses
            WHERE sat_status = 'SAT'
              AND bytecode_grounded = 1
              AND non_vacuous_state = 'CONFIRMED_NON_VACUOUS'
            ORDER BY created_at_ms DESC
            """
        ).fetchall()
    finally:
        conn.close()

    sat_by_prop: dict[str, sqlite3.Row] = {}
    sat_by_fn: dict[tuple[str, str], sqlite3.Row] = {}
    for srow in sat_rows:
        sat_by_prop.setdefault(str(srow["property_id"]), srow)
        sat_by_fn.setdefault((str(srow["target_module"]), str(srow["target_function"])), srow)

    dedup: dict[tuple[str, str, str], E2Candidate] = {}
    for row in e2_rows:
        key = (
            str(row["package_digest"]),
            str(row["target_module"]),
            str(row["target_function"]),
        )
        if key in dedup:
            dedup[key].queue_ids.append(int(row["queue_id"]))
            row_job_id = str(row["job_id"])
            if row_job_id not in dedup[key].job_ids:
                dedup[key].job_ids.append(row_job_id)
            continue
        matched_sat = sat_by_prop.get(str(row["property_id"])) or sat_by_fn.get(
            (str(row["target_module"]), str(row["target_function"]))
        )
        witness_hex: str | None = None
        witness_solver: str | None = None
        if matched_sat is not None:
            witness_solver = str(matched_sat["solver_family"])
            wb = matched_sat["witness_bcs"]
            if isinstance(wb, (bytes, bytearray)) and wb:
                witness_hex = bytes(wb).hex()
        dedup[key] = E2Candidate(
            queue_ids=[int(row["queue_id"])],
            job_id=str(row["job_id"]),
            property_id=str(row["property_id"]),
            target_protocol=str(row["target_protocol"]),
            target_module=str(row["target_module"]),
            target_function=str(row["target_function"]),
            package_digest=str(row["package_digest"]),
            checkpoint=int(row["checkpoint"]),
            primary_tool=str(row["primary_tool"]),
            secondary_tool=str(row["secondary_tool"] or ""),
            bayes_confidence=float(row["bayes_confidence"]),
            witness_bcs_hex=witness_hex,
            witness_solver=witness_solver,
            source="ipc_validation_queue",
            job_ids=[str(row["job_id"])],
        )

    ordered_queue = sorted(
        dedup.values(),
        key=lambda c: (
            1 if _is_noise_queue_target(c.target_module, c.target_function) else 0,
            0 if c.witness_bcs_hex else 1,
            c.queue_ids[0] if c.queue_ids else 0,
        ),
    )
    # Explicit job IDs are a WAL work request, not a backlog sample.  Applying
    # the backlog cap here silently omits triggered IDs from processed_job_ids,
    # which the daemon must reject as INVALID_REPORT and retry.  Unfiltered
    # backlog scans remain bounded and report only candidates actually selected.
    if max_queue_candidates > 0 and requested_job_ids is None:
        ordered_queue = ordered_queue[:max_queue_candidates]
    candidates = list(ordered_queue)
    seen_targets = {(c.target_module, c.target_function) for c in candidates}
    added_sat = 0
    for srow in sat_rows:
        if added_sat >= max_extra_sat_witnesses:
            break
        if requested_job_ids is not None and str(srow["witness_id"]) not in requested_job_ids:
            continue
        pair = (str(srow["target_module"]), str(srow["target_function"]))
        if pair in seen_targets:
            continue
        seen_targets.add(pair)
        wb = srow["witness_bcs"]
        candidates.append(
            E2Candidate(
                queue_ids=[],
                job_id=str(srow["witness_id"]),
                property_id=str(srow["property_id"]),
                target_protocol=str(srow["target_module"]).split("::")[0],
                target_module=str(srow["target_module"]),
                target_function=str(srow["target_function"]),
                package_digest=str(srow["package_digest"]),
                checkpoint=341905794,
                primary_tool=str(srow["solver_family"]),
                secondary_tool="smt_grounded",
                bayes_confidence=0.0,
                witness_bcs_hex=bytes(wb).hex() if isinstance(wb, (bytes, bytearray)) and wb else None,
                witness_solver=str(srow["solver_family"]),
                source="ipc_smt_witnesses",
                job_ids=[str(srow["witness_id"])],
            )
        )
        added_sat += 1

    stats = {
        "raw_e2_rows": len(e2_rows),
        "unique_e2_candidates": len(dedup),
        "grounded_sat_witnesses_total": len(sat_rows),
        "extra_sat_witnesses_selected": added_sat,
    }
    return candidates, stats


# ---------------------------------------------------------------------------
# On-Chain Package-ID Resolution, ABI Multi-Step PTB Synthesis & TxContext Stripping
# ---------------------------------------------------------------------------


def _registry_packages_for_candidate(candidate: E2Candidate) -> list[str]:
    """Return ordered canonical on-chain package IDs for a candidate's protocol/module."""
    key = f"{candidate.target_protocol}::{candidate.target_module}::{candidate.target_function}".lower()
    out: list[str] = []
    for slug, info in CANONICAL_17_PROTOCOL_REGISTRY.items():
        tokens = (slug, *info.get("aliases", ()))
        if any(tok in key for tok in tokens):
            for pkg in info.get("packages", ()):
                norm = "0x" + decode_sui_address_32(pkg).hex()
                if norm not in out:
                    out.append(norm)
    if not out:
        out.append(SCALLOP_X_ORACLE_PACKAGE_ID)
    return out


def _resolve_package_id(candidate: E2Candidate) -> str:
    """Offline fallback package ID resolver (prefers valid 32B hex digest, else canonical registry)."""
    digest = candidate.package_digest.strip()
    if digest.startswith("0x") and _is_valid_sui_hex(digest) and not _is_zero_sui_address(digest):
        return "0x" + decode_sui_address_32(digest).hex()
    return _registry_packages_for_candidate(candidate)[0]


def _all_registry_packages() -> list[str]:
    """Return deduplicated list of all canonical on-chain package IDs across the 17-protocol registry."""
    out: list[str] = []
    for info in CANONICAL_17_PROTOCOL_REGISTRY.values():
        for pkg in info.get("packages", ()):
            norm = "0x" + decode_sui_address_32(pkg).hex()
            if norm not in out:
                out.append(norm)
    return out


def load_sui_mainnet_live_registry(path: Path | None = None) -> list[dict[str, Any]]:
    """Load canonical on-chain shared & owned objects from sui_mainnet_live_registry.json."""
    global _LIVE_REGISTRY_CACHE
    target = path or LIVE_REGISTRY_JSON_PATH
    if path is None and _LIVE_REGISTRY_CACHE is not None:
        return _LIVE_REGISTRY_CACHE
    if not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8", errors="replace"))
        objs = list(data.get("shared_objects", []))
        if path is None:
            _LIVE_REGISTRY_CACHE = objs
        return objs
    except (OSError, ValueError):
        return []


def find_live_registry_object(
    param_type_str: str,
    *,
    preferred_module: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    preferred_package_id: str = "",
    registry_path: Path | None = None,
) -> Mapping[str, Any] | None:
    """Find a live on-chain SharedObject or ImmOrOwnedObject from sui_mainnet_live_registry.json."""
    registry_objs = load_sui_mainnet_live_registry(registry_path)
    if not registry_objs:
        return None

    # 0. Direct match by object ID or exact type_tag (including generic args)
    raw_s = param_type_str.strip()
    clean_s = raw_s
    while clean_s.startswith("&"):
        clean_s = clean_s[1:].strip()
    if clean_s.startswith("mut ") or clean_s.startswith("mut\t"):
        clean_s = clean_s[3:].strip()

    def _norm_sui_tt(t: str) -> str:
        res = t.lower().replace(" ", "")
        return res.replace("0x0000000000000000000000000000000000000000000000000000000000000002::", "0x2::")

    norm_clean = _norm_sui_tt(clean_s)
    for entry in registry_objs:
        oid = str(entry.get("object_id") or "").strip().lower()
        if oid and (raw_s.lower() == oid or clean_s.lower() == oid):
            return entry
        tt = str(entry.get("type_tag") or "").strip()
        if tt and (clean_s.lower() == tt.lower() or norm_clean == _norm_sui_tt(tt)):
            return entry

    want_mod, want_struct = _extract_qualified_struct_name(
        param_type_str,
        default_module=preferred_module,
        struct_module_map=struct_module_map,
    )
    if not want_struct:
        return None
    # PKG-152: bind address-qualified parameter types to the exact defining package
    # of the registry type_tag so identical module::Struct names from other packages
    # cannot produce a TypeMismatch in command 0.
    want_defining_addr = _qualified_type_defining_addr(param_type_str)

    def _defining_addr_ok(type_tag: str) -> bool:
        if want_defining_addr is None:
            return True
        return _object_matches_package_id(
            {"object_type": type_tag}, "0x" + want_defining_addr.hex()
        )

    # 1. Exact module_name::StructName match with preferred package ID
    if preferred_package_id:
        for entry in registry_objs:
            tt = str(entry.get("type_tag") or "").strip()
            reg_mod, reg_struct = _extract_qualified_struct_name(tt)
            if _struct_types_module_match(want_mod, want_struct, reg_mod, reg_struct) and (
                _object_matches_package_id({"object_type": tt}, preferred_package_id)
            ) and _defining_addr_ok(tt):
                return entry

    # 2. Module + Struct match across registry
    for entry in registry_objs:
        tt = str(entry.get("type_tag") or "").strip()
        reg_mod, reg_struct = _extract_qualified_struct_name(tt)
        if _struct_types_module_match(want_mod, want_struct, reg_mod, reg_struct) and (
            _defining_addr_ok(tt)
        ):
            return entry

    # 3. Struct name match (if want_mod is empty or matches)
    for entry in registry_objs:
        tt = str(entry.get("type_tag") or "").strip()
        reg_mod, reg_struct = _extract_qualified_struct_name(tt)
        if reg_struct.lower() == want_struct.lower() and (
            not want_mod or want_mod.lower() == reg_mod.lower()
        ) and _defining_addr_ok(tt):
            return entry

    return None


def _all_registry_shared_objects() -> list[str]:
    """Return deduplicated list of canonical on-chain shared object IDs across the registry."""
    out: list[str] = []
    for info in CANONICAL_17_PROTOCOL_REGISTRY.values():
        for oid in info.get("shared_objects", ()):
            norm = "0x" + decode_sui_address_32(oid).hex()
            if norm not in out:
                out.append(norm)
    for reg_entry in load_sui_mainnet_live_registry():
        if bool(reg_entry.get("is_consensus_shared", True)):
            oid = str(reg_entry.get("object_id") or "").strip()
            if oid and _is_valid_sui_hex(oid):
                norm = "0x" + decode_sui_address_32(oid).hex()
                if norm not in out:
                    out.append(norm)
    return out


def _is_confirmed_non_package_object(obj: Mapping[str, Any]) -> bool:
    """Reject real GetObject readbacks for shared/owned objects masquerading as packages.

    Legacy test doubles without a `package_modules` key remain explicitly uninspected.
    """
    object_type = str(obj.get("object_type") or "").strip().lower()
    return bool(object_type and object_type != "package" and "package_modules" in obj)


def _abi_package_family_ids(fn: MoveFunctionAbi, abi_index: MoveAbiIndex | None) -> set[str]:
    """Return original and published package IDs belonging to one Move upgrade family."""
    ids: set[str] = set()

    def _add(raw: str) -> None:
        if raw and _is_valid_sui_hex(raw) and not _is_zero_sui_address(raw):
            ids.add("0x" + decode_sui_address_32(raw).hex())

    _add(fn.published_at)
    if abi_index is not None:
        for key in (fn.module_addr.lower(), fn.package_name.lower()):
            if key:
                for pkg_id in abi_index.package_published_ids.get(key, []):
                    _add(pkg_id)
    return ids


def _abi_functions_share_upgrade_family(
    left: MoveFunctionAbi, right: MoveFunctionAbi, abi_index: MoveAbiIndex | None
) -> bool:
    """Whether two ABI functions must use one resolved call package in a linked PTB."""
    if left.module_addr and left.module_addr.lower() == right.module_addr.lower():
        return True
    if left.package_name and left.package_name.lower() == right.package_name.lower():
        return True
    return bool(
        _abi_package_family_ids(left, abi_index) & _abi_package_family_ids(right, abi_index)
    )


def _normalized_sui_address(raw: str) -> str:
    """Normalize any valid Sui address string to canonical `0x` + 64 lowercase hex chars."""
    cleaned = str(raw or "").strip()
    if not _is_valid_sui_hex(cleaned) or _is_zero_sui_address(cleaned):
        return ""
    return "0x" + decode_sui_address_32(cleaned).hex()


def _qualified_type_defining_addr(type_str: str) -> bytes | None:
    """Defining package address of an address-qualified type `0x..::module::Struct`."""
    s = str(type_str or "").strip()
    while s.startswith("&"):
        s = s[1:].strip()
    if s.startswith("mut ") or s.startswith("mut\t"):
        s = s[3:].strip()
    head = s.split("<", 1)[0].strip()
    parts = [p.strip() for p in head.split("::") if p.strip()]
    if len(parts) < 3:
        return None
    addr = parts[0]
    if not _is_valid_sui_hex(addr) or _is_zero_sui_address(addr):
        return None
    return decode_sui_address_32(addr)


def _select_signature_matched_fn(
    abi_index: MoveAbiIndex | None,
    fn: MoveFunctionAbi,
    resolved_pkg_id: str,
) -> tuple[MoveFunctionAbi, str]:
    """Bind PTB argument synthesis to the ABI entry published at the resolved package.

    When the ABI index carries several scanned source versions of the same
    `module::function`, prefer the entry whose Move.toml `published-at` equals the
    package actually being called so the synthesized argument count and types match
    that exact on-chain signature (ArityMismatch/TypeMismatch prevention).
    """
    if abi_index is None:
        return fn, "no_abi_index"
    norm_pkg = _normalized_sui_address(resolved_pkg_id)
    if not norm_pkg:
        return fn, "unresolved_package"
    entries = abi_index.by_mod_fn.get((fn.module_name.lower(), fn.function_name.lower()), [])
    if len(entries) <= 1:
        return fn, "abi_index_single_entry"
    for entry in entries:
        if entry.is_test_only or not entry.is_callable_from_ptb:
            continue
        if _normalized_sui_address(entry.published_at) == norm_pkg:
            return entry, "published_at_matches_resolved_package"
    return fn, "abi_index_no_published_at_match"


def _fn_returns_struct_type(
    fn: MoveFunctionAbi, required_type: str, struct_module_map: Mapping[str, str] | None
) -> bool:
    """Whether `fn` returns the struct type a consumer parameter requires (module-exact)."""
    want_mod, want_struct = _extract_qualified_struct_name(
        required_type, struct_module_map=struct_module_map
    )
    if not want_struct:
        return False
    fn_smap = dict(fn.struct_module_map) if fn.struct_module_map else None
    for rtype in fn.return_types:
        ret_mod, ret_struct = _extract_qualified_struct_name(
            rtype, default_module=fn.module_name, struct_module_map=fn_smap
        )
        if _struct_types_module_match(want_mod, want_struct, ret_mod, ret_struct):
            return True
    return False


def resolve_onchain_package_id(
    candidate: E2Candidate,
    *,
    abi_index: MoveAbiIndex | None = None,
    abi_fn: MoveFunctionAbi | None = None,
    grpc_client: LocalParallaxGrpcClient | None = None,
    object_cache: dict[str, dict[str, Any]] | None = None,
    target_module: str | None = None,
    target_function: str | None = None,
) -> tuple[str, str]:
    """Resolve the true on-chain Move package ID via GetObject + Package.modules `.mv` bytecode inspection.

    Inspects `Package.modules` (`module_name` + `.mv` bytecode ASCII identifier match) on `:9005`
    so upgraded packages (e.g. DeepBook v3 `0x2c8d603b...` vs DeepBook v2 `0xdee9`, Pyth Base vs
    Pyth Upgrade) are selected accurately. Returns `(resolved_package_id, resolution_source)`.
    """
    eff_mod = (
        target_module
        or (abi_fn.module_name if abi_fn is not None else "")
        or candidate.target_module
    ).strip()
    eff_fn = (
        target_function
        or (abi_fn.function_name if abi_fn is not None else "")
        or candidate.target_function
    ).strip()

    candidates_ordered: list[tuple[str, str]] = []
    seen_ids: set[str] = set()

    def _add(raw_id: str, source: str) -> None:
        cleaned = raw_id.strip()
        if not cleaned or not _is_valid_sui_hex(cleaned) or _is_zero_sui_address(cleaned):
            return
        norm = "0x" + decode_sui_address_32(cleaned).hex()
        if norm not in seen_ids:
            seen_ids.add(norm)
            candidates_ordered.append((norm, source))

    # 1. Candidate digest (if valid on-chain package)
    if candidate.package_digest.strip().startswith("0x"):
        _add(candidate.package_digest, "candidate_digest_verified")
    # 2. Move.toml published-at from matched ABI function or ABI index
    if abi_fn is not None and abi_fn.published_at:
        _add(abi_fn.published_at, "move_toml_published_at")
    if abi_index is not None:
        for lookup in (
            candidate.target_protocol.lower(),
            eff_mod.lower(),
            candidate.target_module.lower(),
            f"{candidate.target_protocol.lower()}_rule",
        ):
            for pkg_id in abi_index.package_published_ids.get(lookup, []):
                _add(pkg_id, "move_toml_published_at")
    # 3. Canonical 17-protocol / 4-oracle registry (upgraded + mainnet)
    for idx_r, reg_pkg in enumerate(_registry_packages_for_candidate(candidate)):
        src_label = "registry_upgraded_verified" if idx_r == 0 else "registry_mainnet_verified"
        _add(reg_pkg, src_label)

    if not candidates_ordered:
        return SCALLOP_X_ORACLE_PACKAGE_ID, "registry_default"

    if grpc_client is None:
        return candidates_ordered[0][0], f"{candidates_ordered[0][1]}_offline"

    cache = object_cache if object_cache is not None else {}
    first_found_uninspected: tuple[str, str] | None = None
    first_found_mismatch: tuple[str, str] | None = None
    rejected_non_package: list[tuple[str, str]] = []
    saw_bytecode_inspection = False

    def _probe(pkg_id: str) -> dict[str, Any]:
        if pkg_id not in cache:
            cache[pkg_id] = grpc_client.get_object(pkg_id)
        return cache[pkg_id]

    for pkg_id, source in candidates_ordered:
        obj = _probe(pkg_id)
        if not obj.get("found"):
            continue
        if _is_confirmed_non_package_object(obj):
            rejected_non_package.append((pkg_id, source))
            continue
        bc_match = package_bytecode_contains_module_and_fn(obj, eff_mod, eff_fn)
        if bc_match is True:
            return pkg_id, f"{source}_bytecode_verified"
        if bc_match is False:
            saw_bytecode_inspection = True
            if first_found_mismatch is None:
                first_found_mismatch = (pkg_id, source)
            continue
        if first_found_uninspected is None:
            first_found_uninspected = (pkg_id, source)

    # Cross-registry bytecode scan when initial candidates did not contain (eff_mod, eff_fn)
    if saw_bytecode_inspection:
        for reg_pkg in _all_registry_packages():
            if reg_pkg in seen_ids:
                continue
            seen_ids.add(reg_pkg)
            obj = _probe(reg_pkg)
            if not obj.get("found"):
                continue
            if _is_confirmed_non_package_object(obj):
                rejected_non_package.append((reg_pkg, "registry_cross_scan"))
                continue
            if package_bytecode_contains_module_and_fn(obj, eff_mod, eff_fn) is True:
                return reg_pkg, "registry_cross_scan_bytecode_verified"

    if first_found_uninspected is not None:
        return first_found_uninspected[0], first_found_uninspected[1]
    if first_found_mismatch is not None:
        return first_found_mismatch[0], f"{first_found_mismatch[1]}_bytecode_mismatch"
    if rejected_non_package:
        pkg_id, source = rejected_non_package[0]
        return pkg_id, f"{source}_not_a_package"
    return candidates_ordered[0][0], f"{candidates_ordered[0][1]}_unverified"


# ---------------------------------------------------------------------------
# Hydrated SharedObject Loader (`movy_objects_*.json` + `:9005` GetObject)
# ---------------------------------------------------------------------------


def discover_ipc_dirs(db_path: Path | None = None, ipc_dir: Path | None = None) -> list[Path]:
    """Discover existing IPC & Movy-run directories, preferring persistent SSD (`SHADOW_IPC_DIR`/`SHADOW_IPC_ROOT`/`/srv/shadow/prod/ipc`)."""
    dirs: list[Path] = []
    raw_candidates: list[Path] = []
    if ipc_dir is not None:
        raw_candidates.append(ipc_dir)
    for env_key in ("SHADOW_IPC_DIR", "SHADOW_IPC_ROOT"):
        env_ipc = os.environ.get(env_key, "").strip()
        if env_ipc:
            raw_candidates.append(Path(env_ipc))
    env_movy_runs = os.environ.get("SHADOW_MOVY_RUNS_DIR", "").strip()
    if env_movy_runs:
        raw_candidates.append(Path(env_movy_runs))
    if db_path is not None:
        raw_candidates.append(db_path.parent)
        raw_candidates.append(db_path.parent / "shadow_ipc")
    raw_candidates.extend(
        [
            Path("/srv/shadow/prod/ipc"),
            _AZURE_IPC_DIR,
            _AZURE_DATA_IPC_DIR,
            _AZURE_MOVY_RUNS_DIR,
            _VM_MOVY_RUNS_MOUNT,
        ]
    )
    for cand in raw_candidates:
        try:
            resolved = validate_safe_path(cand)
        except ValueError:
            continue
        if resolved.is_dir() and resolved not in dirs:
            dirs.append(resolved)
    return dirs


def _extract_object_entries_from_movy_json(payload: Any) -> list[dict[str, Any]]:
    """Extract raw object records from `movy_objects_*.json` / `shared_objects_catalog.json`."""
    entries: list[dict[str, Any]] = []
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, Mapping):
                entries.append(dict(item))
    elif isinstance(payload, Mapping):
        for list_key in ("objects", "shared_objects", "catalog"):
            val = payload.get(list_key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, Mapping):
                        entries.append(dict(item))
                return entries
            if isinstance(val, Mapping):
                for key, item in val.items():
                    if isinstance(item, Mapping) and _is_valid_sui_hex(str(key)):
                        rec = dict(item)
                        rec.setdefault("object_id", str(key))
                        entries.append(rec)
                if entries:
                    return entries
        for key, val in payload.items():
            if isinstance(val, Mapping) and _is_valid_sui_hex(str(key)):
                rec = dict(val)
                rec.setdefault("object_id", str(key))
                entries.append(rec)
    return entries


def load_hydrated_shared_objects(
    ipc_dirs: Sequence[Path],
    *,
    grpc_client: LocalParallaxGrpcClient | None = None,
    object_cache: dict[str, dict[str, Any]] | None = None,
    extra_object_ids: Sequence[str] = (),
    include_live_registry: bool = False,
    registry_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Load real hydrated SharedObject IDs from `movy_objects_*.json` and verify via `:9005` GetObject."""
    raw_by_id: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []

    def _register(raw_id: str, meta: dict[str, Any]) -> None:
        cleaned = raw_id.strip()
        if not cleaned or not _is_valid_sui_hex(cleaned) or _is_zero_sui_address(cleaned):
            return
        norm = "0x" + decode_sui_address_32(cleaned).hex()
        if norm not in raw_by_id:
            raw_by_id[norm] = meta
            ordered_ids.append(norm)

    seen_json_files: set[Path] = set()
    for ipc_dir in ipc_dirs:
        if not ipc_dir.is_dir():
            continue
        matched_files = sorted(
            set(ipc_dir.glob("movy_objects*.json"))
            .union(ipc_dir.glob("*/movy_objects*.json"))
            .union(ipc_dir.glob("shared_objects_catalog*.json"))
            .union(ipc_dir.glob("*/shared_objects_catalog*.json"))
        )
        for json_file in matched_files:
            resolved_json = json_file.resolve()
            if resolved_json in seen_json_files or not json_file.is_file():
                continue
            seen_json_files.add(resolved_json)
            try:
                parsed = json.loads(json_file.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                continue
            for entry in _extract_object_entries_from_movy_json(parsed):
                oid = str(
                    entry.get("object_id") or entry.get("id") or entry.get("objectId") or ""
                ).strip()
                if not oid:
                    continue
                _register(
                    oid,
                    {
                        "object_type": str(
                            entry.get("object_type")
                            or entry.get("type")
                            or entry.get("objectType")
                            or ""
                        ).strip(),
                        "initial_shared_version": int(
                            entry.get("initial_shared_version")
                            or entry.get("shared_version")
                            or 0
                        ),
                        "source": json_file.name,
                    },
                )

    for extra_id in extra_object_ids:
        _register(
            extra_id,
            {"object_type": "", "initial_shared_version": 0, "source": "canonical_registry"},
        )

    if include_live_registry:
        for reg_entry in load_sui_mainnet_live_registry(registry_path):
            if bool(reg_entry.get("is_consensus_shared", True)):
                reg_oid = str(reg_entry.get("object_id") or "").strip()
                if reg_oid:
                    _register(
                        reg_oid,
                        {
                            "object_type": str(reg_entry.get("type_tag") or "").strip(),
                            "initial_shared_version": int(
                                reg_entry.get("initial_shared_version")
                                or reg_entry.get("version")
                                or 1
                            ),
                            "source": "sui_mainnet_live_registry",
                        },
                    )

    cache = object_cache if object_cache is not None else {}
    hydrated: list[dict[str, Any]] = []
    for norm_id in ordered_ids:
        local_meta = raw_by_id[norm_id]
        obj_type = str(local_meta.get("object_type") or "")
        init_ver = int(local_meta.get("initial_shared_version") or 0)
        source = str(local_meta.get("source") or "movy_objects")

        if grpc_client is not None:
            if norm_id not in cache:
                cache[norm_id] = grpc_client.get_object(norm_id)
            live = cache[norm_id]
            if not live.get("found"):
                if source != "sui_mainnet_live_registry" or init_ver <= 0 or not obj_type:
                    continue
            live_type = str(live.get("object_type") or "").strip()
            live_init = int(live.get("initial_shared_version") or 0)
            if live_type:
                obj_type = live_type
            if live_init > 0:
                init_ver = live_init

        if init_ver <= 0 or not obj_type or obj_type.lower() == "package":
            continue
        mod_name, struct_name = _extract_qualified_struct_name(obj_type)
        if not struct_name:
            continue
        hydrated.append(
            {
                "object_id": norm_id,
                "object_type": obj_type,
                "initial_shared_version": init_ver,
                "module_name": mod_name,
                "struct_name": struct_name,
                "source": source,
            }
        )
    return hydrated


def _object_matches_package_id(obj: Mapping[str, Any], preferred_package_id: str) -> bool:
    """Return True when `obj['object_type']` starts with the normalized `preferred_package_id`."""
    if not preferred_package_id or not _is_valid_sui_hex(preferred_package_id):
        return False
    obj_type = str(obj.get("object_type") or "").strip()
    if "::" not in obj_type:
        return False
    obj_pkg = obj_type.split("::", 1)[0].strip()
    if not _is_valid_sui_hex(obj_pkg):
        return False
    return decode_sui_address_32(obj_pkg) == decode_sui_address_32(preferred_package_id)


def find_hydrated_shared_object(
    hydrated_objects: Sequence[Mapping[str, Any]],
    param_type_str: str,
    *,
    preferred_module: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    preferred_package_id: str = "",
) -> Mapping[str, Any] | None:
    """Find a real hydrated SharedObject matching `param_type_str` by exact `module::Struct` or known singleton."""
    if not hydrated_objects:
        return None
    want_mod, want_struct = _extract_qualified_struct_name(
        param_type_str,
        default_module=preferred_module,
        struct_module_map=struct_module_map,
    )
    if not want_struct:
        return None
    # PKG-152: when the parameter type is address-qualified (0x..::module::Struct),
    # bind the object to that exact defining package so struct names from foreign
    # packages with identical module::Struct names cannot TypeMismatch in command 0.
    want_defining_addr = _qualified_type_defining_addr(param_type_str)

    def _defining_addr_ok(obj: Mapping[str, Any]) -> bool:
        return want_defining_addr is None or _object_matches_package_id(
            obj, "0x" + want_defining_addr.hex()
        )

    # 1. Exact module_name::StructName match (preferring same package ID first)
    if preferred_package_id:
        for obj in hydrated_objects:
            got_mod = str(obj.get("module_name") or "").lower()
            got_struct = str(obj.get("struct_name") or "")
            if _struct_types_module_match(want_mod, want_struct, got_mod, got_struct) and (
                _object_matches_package_id(obj, preferred_package_id)
            ) and _defining_addr_ok(obj) and _object_generics_match(obj, param_type_str):
                return obj
    for obj in hydrated_objects:
        got_mod = str(obj.get("module_name") or "").lower()
        got_struct = str(obj.get("struct_name") or "")
        if _struct_types_module_match(want_mod, want_struct, got_mod, got_struct) and (
            _defining_addr_ok(obj)
        ) and _object_generics_match(obj, param_type_str):
            return obj
    # 2. Fallback for well-known singleton/protocol shared objects imported without explicit `use`
    #    (never matches Pool across conflicting modules such as clob_v2::Pool vs clob::Pool!)
    safe_singletons = {
        "State",
        "PythState",
        "PriceInfoObject",
        "Market",
        "Version",
        "GuardianSet",
        "OracleHolder",
        "Aggregator",
        "GlobalConfig",
        "XOracle",
        "SupraRegistry",
        "SwitchboardRegistry",
        "LendingMarket",
        "BalanceManager",
        "EwmaState",
    }
    if want_struct in safe_singletons:
        if preferred_package_id:
            for obj in hydrated_objects:
                if str(obj.get("struct_name") or "") == want_struct and _object_matches_package_id(
                    obj, preferred_package_id
                ) and _defining_addr_ok(obj) and _object_generics_match(obj, param_type_str):
                    return obj
        for obj in hydrated_objects:
            if (
                str(obj.get("struct_name") or "") == want_struct
                and _defining_addr_ok(obj)
                and _object_generics_match(obj, param_type_str)
            ):
                return obj
    # 3. Same-package Pool fallback (e.g. helper module referencing `&mut Pool` of the same package)
    if want_struct == "Pool" and preferred_package_id:
        for obj in hydrated_objects:
            if str(obj.get("struct_name") or "") == "Pool" and _object_matches_package_id(
                obj, preferred_package_id
            ) and _defining_addr_ok(obj) and _object_generics_match(obj, param_type_str):
                return obj
    return None


class _PtbInputBuilder:
    """Deduplicating PTB CallArg builder (promotes shared-object mutability cleanly)."""

    def __init__(self) -> None:
        self.inputs: list[CallArg] = []
        self._shared_index: dict[str, int] = {}
        self._imm_or_owned_index: dict[str, int] = {}

    def add_shared(self, object_id: str, initial_shared_version: int, *, mutable: bool) -> PtbArgument:
        norm = "0x" + decode_sui_address_32(object_id).hex()
        if norm in self._shared_index:
            idx = self._shared_index[norm]
            existing = self.inputs[idx]
            if isinstance(existing, CallArgSharedObject) and mutable and not existing.mutable:
                self.inputs[idx] = CallArgSharedObject(
                    existing.object_id, existing.initial_shared_version, mutable=True
                )
            return PtbArgument("input", idx)
        idx = len(self.inputs)
        self.inputs.append(
            CallArgSharedObject(norm, max(1, int(initial_shared_version)), mutable=mutable)
        )
        self._shared_index[norm] = idx
        return PtbArgument("input", idx)

    def add_imm_or_owned(
        self, object_id: str, version: int, digest_b58: str
    ) -> PtbArgument:
        norm = "0x" + decode_sui_address_32(object_id).hex()
        if int(version) <= 0:
            raise ValueError("INVALID_OBJECT_VERSION: owned object version must be positive")
        digest_bytes = decode_base58_digest_32(str(digest_b58))
        if len(digest_bytes) != 32 or not any(digest_bytes):
            raise ValueError("INVALID_OBJECT_DIGEST: owned object digest is missing or zero")
        if norm in self._imm_or_owned_index:
            idx = self._imm_or_owned_index[norm]
            return PtbArgument("input", idx)
        idx = len(self.inputs)
        self.inputs.append(
            CallArgImmOrOwnedObject(norm, int(version), str(digest_b58))
        )
        self._imm_or_owned_index[norm] = idx
        return PtbArgument("input", idx)

    def add_pure(self, raw_bytes: bytes) -> PtbArgument:
        idx = len(self.inputs)
        self.inputs.append(CallArgPure(raw_bytes))
        return PtbArgument("input", idx)

    def snapshot(self) -> tuple[list[CallArg], dict[str, int], dict[str, int]]:
        return list(self.inputs), dict(self._shared_index), dict(self._imm_or_owned_index)

    def restore(
        self,
        snapshot: tuple[list[CallArg], dict[str, int], dict[str, int]],
    ) -> None:
        inputs, shared_index, imm_or_owned_index = snapshot
        self.inputs[:] = inputs
        self._shared_index = dict(shared_index)
        self._imm_or_owned_index = dict(imm_or_owned_index)


def _encode_pure_value_for_move_type(
    type_str: str, witness_bytes: bytes | PreparedWitness, *, patched_control: bool
) -> bytes:
    """Deterministically BCS-encode a Pure CallArg matching a Move primitive or vector type."""
    prepared = prepare_ptb_witness(witness_bytes)
    s = type_str.strip()
    while s.startswith("&"):
        s = s[1:].strip()
    if s.startswith("mut "):
        s = s[4:].strip()
    low = s.lower()
    seed = prepared.raw_bytes if (prepared.raw_bytes and not patched_control) else b"\x00" * 32
    seed_pad = (seed + b"\x00" * 32)[:32]

    if not patched_control and prepared.strict_typed:
        if low == "bool":
            return b"\x01" if _typed_witness_int(prepared, "bool") else b"\x00"
        if low in _MOVE_UNSIGNED_WIDTHS:
            width = _MOVE_UNSIGNED_WIDTHS[low]
            value = int(_typed_witness_int(prepared, low))
            return value.to_bytes(width // 8, "little")
        if low == "address":
            return int(_typed_witness_int(prepared, "address")).to_bytes(32, "big")
        if low == "vector<u8>":
            payload = prepared.raw_bytes[:32]
            return encode_uleb128(len(payload)) + payload
        if low.startswith("vector<"):
            return b"\x00"
        raise WitnessValidationError(f"WITNESS_TYPE_MISMATCH: unsupported Move Pure type {type_str!r}")

    if low == "bool":
        return b"\x00" if patched_control else bytes([seed_pad[0] & 1])
    if low == "u8":
        return b"\x01" if patched_control else seed_pad[:1]
    if low == "u16":
        return struct.pack("<H", 1) if patched_control else seed_pad[:2]
    if low == "u32":
        return struct.pack("<I", 1) if patched_control else seed_pad[:4]
    if low == "u64":
        return struct.pack("<Q", 1) if patched_control else seed_pad[:8]
    if low == "u128":
        return (b"\x01" + b"\x00" * 15) if patched_control else seed_pad[:16]
    if low == "u256":
        return (b"\x01" + b"\x00" * 31) if patched_control else seed_pad[:32]
    if low == "address":
        return decode_sui_address_32(DEFAULT_LOCAL_FORK_FUNDED_SENDER)
    if low == "vector<u8>":
        payload = b"" if patched_control else seed[:32]
        return encode_uleb128(len(payload)) + payload
    if low.startswith("vector<"):
        # Empty BCS vector (0 elements) is structurally valid for any vector<T> Pure/value arg
        return b"\x00"
    # Fallback BCS u64 scalar for legacy binary witnesses only.
    return struct.pack("<Q", 0 if patched_control else int.from_bytes(seed_pad[:8], "little"))


def _shared_ver(resolved_objects: Mapping[str, Mapping[str, Any]], label: str) -> int:
    info = resolved_objects.get(label, {})
    return max(1, int(info.get("initial_shared_version") or info.get("version") or 1))


def _object_generics_match(obj: Mapping[str, Any], expected_type: str) -> bool:
    """Require concrete generic arguments to agree when object metadata declares them.

    A bare ``Pool``/``Coin`` label is not evidence for ``Pool<X, Y>``/``Coin<T>``.
    This prevents a hydrated object with the right struct name but the wrong coin
    types from being silently reused in a synthesized PTB.
    """
    expected = expected_type.strip()
    while expected.startswith("&"):
        expected = expected[1:].strip()
    if expected.startswith("mut "):
        expected = expected[4:].strip()
    if "<" not in expected:
        return True
    expected_start = expected.find("<")
    expected_end = _find_matching_delim(expected, expected_start, "<", ">")
    if expected_end < 0:
        return False
    expected_args = _split_top_level_balanced(
        expected[expected_start + 1 : expected_end], ","
    )
    actual_values = [
        str(obj.get(key) or "").strip()
        for key in ("object_type", "type_tag", "struct_name")
        if str(obj.get(key) or "").strip()
    ]
    if not actual_values:
        return False

    def _norm(value: str) -> str:
        return "".join(value.split()).lower().replace(
            "0x0000000000000000000000000000000000000000000000000000000000000002::",
            "0x2::",
        )

    for actual in actual_values:
        start = actual.find("<")
        if start < 0:
            continue
        end = _find_matching_delim(actual, start, "<", ">")
        if end < 0:
            continue
        actual_args = _split_top_level_balanced(actual[start + 1 : end], ",")
        if len(actual_args) == len(expected_args) and all(
            _norm(left) == _norm(right)
            for left, right in zip(actual_args, expected_args)
        ):
            return True
    return False


def _resolved_object_type_match(
    obj: Mapping[str, Any],
    param_type: str,
    *,
    label: str = "",
    preferred_module: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    preferred_package_id: str = "",
) -> bool:
    """Match an explicitly supplied object without guessing its Move type."""
    want_mod, want_struct = _extract_qualified_struct_name(
        param_type,
        default_module=preferred_module,
        struct_module_map=struct_module_map,
    )
    if not want_struct:
        return False
    actual_type = str(obj.get("object_type") or obj.get("type_tag") or "").strip()
    if actual_type:
        got_mod, got_struct = _extract_qualified_struct_name(actual_type)
        if not _struct_types_module_match(want_mod, want_struct, got_mod, got_struct):
            return False
        defining_addr = _qualified_type_defining_addr(param_type)
        if defining_addr is not None and not _object_matches_package_id(
            obj, "0x" + defining_addr.hex()
        ):
            return False
        if preferred_package_id and not _object_matches_package_id(obj, preferred_package_id):
            actual_package = actual_type.split("::", 1)[0].strip()
            framework_object = (
                want_mod.lower() in {"coin", "balance", "clock", "suisystemstate"}
                and _is_valid_sui_hex(actual_package)
                and decode_sui_address_32(actual_package) == decode_sui_address_32("0x2")
            )
            if not framework_object:
                return False
    else:
        got_struct = str(obj.get("struct_name") or "").strip()
        got_mod = str(obj.get("module_name") or "").strip()
        if got_struct and not _struct_types_module_match(
            want_mod, want_struct, got_mod, got_struct
        ):
            return False
        if not got_struct and want_struct.lower() not in label.lower():
            return False
        if "<" in param_type:
            # Generic identity cannot be established from a label alone.
            return False
    return _object_generics_match(obj, param_type)


def _find_resolved_object_for_param(
    resolved_objects: Mapping[str, Mapping[str, Any]],
    param_type: str,
    *,
    preferred_module: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    preferred_package_id: str = "",
) -> tuple[str, Mapping[str, Any]] | None:
    for label, obj in resolved_objects.items():
        if not isinstance(obj, Mapping) or obj.get("found") is False:
            continue
        object_id = str(obj.get("object_id") or obj.get("id") or "").strip()
        if not _is_valid_sui_hex(object_id) or _is_zero_sui_address(object_id):
            continue
        if _resolved_object_type_match(
            obj,
            param_type,
            label=str(label),
            preferred_module=preferred_module,
            struct_module_map=struct_module_map,
            preferred_package_id=preferred_package_id,
        ):
            return str(label), obj
    return None


def _object_argument_from_metadata(
    builder: _PtbInputBuilder,
    obj: Mapping[str, Any],
    *,
    mutable: bool,
    grpc_client: LocalParallaxGrpcClient | None = None,
    object_cache: dict[str, dict[str, Any]] | None = None,
) -> PtbArgument:
    """Build a real ObjectArg, optionally refreshing version/digest from a local fork."""
    object_id = str(obj.get("object_id") or obj.get("id") or "").strip()
    norm = "0x" + decode_sui_address_32(object_id).hex()
    live: Mapping[str, Any] = obj
    if grpc_client is not None:
        cache = object_cache if object_cache is not None else {}
        if norm not in cache:
            cache[norm] = grpc_client.get_object(norm)
        live_readback = cache[norm]
        if not live_readback.get("found"):
            raise ValueError("ONCHAIN_OBJECT_NOT_FOUND")
        merged = dict(obj)
        merged.update(live_readback)
        live = merged
    initial_shared = int(live.get("initial_shared_version") or 0)
    explicitly_owned = live.get("is_consensus_shared") is False
    if initial_shared > 0 and not explicitly_owned:
        return builder.add_shared(norm, initial_shared, mutable=mutable)
    version = int(live.get("version") or 0)
    digest = str(live.get("digest") or "").strip()
    if version <= 0 or not digest:
        raise ValueError("INVALID_OBJECT_METADATA: owned version/digest required")
    return builder.add_imm_or_owned(norm, version, digest)


def _object_type_arguments_match(object_type_text: str, expected: Sequence[str]) -> bool:
    """Compare all generic arguments in order, including multiplicity."""
    start = object_type_text.find("<")
    end = object_type_text.rfind(">")
    if start < 0 or end <= start:
        return False
    actual = _split_top_level_balanced(object_type_text[start + 1 : end], ",")
    if len(actual) != len(expected):
        return False
    def norm(value: str) -> str:
        return "".join(value.split()).lower().replace(
            "0x0000000000000000000000000000000000000000000000000000000000000002::", "0x2::"
        )
    return all(norm(left) == norm(right) for left, right in zip(actual, expected))


def _find_cetus_pool_shared_object(
    resolved_objects: Mapping[str, Mapping[str, Any]],
    hydrated_shared_objects: Sequence[Mapping[str, Any]] = (),
    type_arguments: Sequence[str] = (),
    preferred_package_id: str = "",
) -> tuple[str, int] | None:
    """Find a live Cetus pool with matching package and coin type identity."""
    candidates = list(resolved_objects.items()) + [
        (f"hydrated_{idx}", obj) for idx, obj in enumerate(hydrated_shared_objects)
    ]
    for label, raw_info in candidates:
        if not isinstance(raw_info, Mapping) or raw_info.get("found") is False:
            continue
        if raw_info.get("is_consensus_shared") is False:
            continue
        object_id = str(raw_info.get("object_id") or raw_info.get("id") or "").strip()
        if not _is_valid_sui_hex(object_id) or _is_zero_sui_address(object_id):
            continue
        label_l = str(label).lower()
        type_text = " ".join(
            str(raw_info.get(key) or "")
            for key in ("type_tag", "object_type", "struct_name", "module_name")
        ).lower()
        label_match = "pool" in label_l and ("cetus" in label_l or "clmm" in label_l)
        type_match = "pool" in type_text and (
            "cetus" in type_text
            or "::pool::" in type_text
            or str(raw_info.get("struct_name") or "").lower() == "pool"
        )
        if not (label_match or type_match):
            continue
        if preferred_package_id:
            has_package_metadata = any(
                raw_info.get(key) for key in ("object_type", "type_tag", "package_id", "package", "module_name", "address")
            )
            if has_package_metadata and not _object_matches_package_id(raw_info, preferred_package_id):
                continue
            if not has_package_metadata and not label_match:
                continue
        if type_arguments:
            type_values = [
                str(raw_info.get(key) or "") for key in ("type_tag", "object_type", "struct_name")
            ]
            typed_values = [value for value in type_values if value.strip()]
            if typed_values and not any(
                _object_type_arguments_match(value, type_arguments) for value in typed_values
            ):
                continue
        version = max(
            1,
            int(raw_info.get("initial_shared_version") or raw_info.get("version") or 1),
        )
        return "0x" + decode_sui_address_32(object_id).hex(), version
    return None


def _expected_type_package_id(
    fn: MoveFunctionAbi,
    return_type: str,
    abi_index: MoveAbiIndex | None,
) -> str:
    """Resolve the defining package of a type, including imports and upgrades."""
    explicit = _qualified_type_defining_addr(return_type)
    if explicit is not None:
        return "0x" + explicit.hex()
    fn_smap = dict(fn.struct_module_map) if fn.struct_module_map else None
    module_name, _struct_name = _extract_qualified_struct_name(
        return_type, default_module=fn.module_name, struct_module_map=fn_smap
    )
    if abi_index is not None and module_name:
        for candidate in abi_index.by_module.get(module_name.lower(), []):
            origin = candidate.module_addr or candidate.published_at
            if origin:
                return origin
    return fn.module_addr or fn.published_at


def _return_type_abilities(
    fn: MoveFunctionAbi,
    return_type: str,
    abi_index: MoveAbiIndex | None,
) -> frozenset[str] | None:
    """Resolve declared abilities for a return struct from the scanned ABI metadata."""
    fn_smap = dict(fn.struct_module_map) if fn.struct_module_map else None
    resolved_return_type = return_type.strip()
    vector_depth = 0
    while resolved_return_type.lower().startswith("vector<"):
        vector_depth += 1
        resolved_return_type = _extract_generic_inner_type(resolved_return_type)
    module_name, struct_name = _extract_qualified_struct_name(
        resolved_return_type,
        default_module=fn.module_name,
        struct_module_map=fn_smap,
    )
    if not struct_name:
        return None
    candidates: list[MoveFunctionAbi] = [fn]
    if abi_index is not None:
        candidates.extend(abi_index.by_module.get(module_name.lower(), []))
        candidates.extend(abi_index.functions)
    seen: set[int] = set()
    for candidate in candidates:
        if id(candidate) in seen:
            continue
        seen.add(id(candidate))
        if module_name and candidate.module_name.lower() != module_name.lower():
            continue
        expected_package = _expected_type_package_id(fn, return_type, abi_index)
        candidate_package = candidate.module_addr or candidate.published_at
        if expected_package and (
            not candidate_package
            or _normalized_sui_address(candidate_package) != _normalized_sui_address(expected_package)
        ):
            continue
        raw_abilities = candidate.struct_abilities
        items = (
            raw_abilities.items()
            if isinstance(raw_abilities, Mapping)
            else raw_abilities
        )
        for name, abilities in items:
            if name == struct_name:
                resolved = frozenset(str(ability).lower() for ability in abilities)
                if vector_depth:
                    return frozenset(ability for ability in resolved if ability in {"drop", "store", "copy"})
                return resolved
    return None


def _return_type_has_drop(
    return_type: str, abilities: frozenset[str] | None
) -> bool:
    """Whether a return value is statically safe to leave unused."""
    cleaned = return_type.strip()
    while cleaned.startswith("&"):
        cleaned = cleaned[1:].strip()
    if cleaned.startswith("mut "):
        cleaned = cleaned[4:].strip()
    if cleaned.lower() in _PRIMITIVE_TYPE_TAGS:
        return True
    if cleaned.lower().startswith("vector<"):
        inner = _extract_generic_inner_type(cleaned)
        return _return_type_has_drop(inner, abilities)
    if "<" in cleaned:
        if abilities is None or "drop" not in abilities:
            return False
        inner = _extract_generic_inner_type(cleaned)
        # Conditional generic abilities require concrete drop arguments or
        # phantom metadata. Without that proof, stay fail-closed.
        return bool(inner) and _return_type_has_drop(inner, None)
    return abilities is not None and "drop" in abilities


def _return_type_is_hot_potato(return_type: str) -> bool:
    """Recognize non-transferable receipts, flash loans, hot potatoes and balances."""
    base = _extract_struct_base_name(return_type).replace("_", "").lower()
    return (
        base == "balance"
        or "receipt" in base
        or "hotpotato" in base
        or "flashloan" in base
    )


def _return_value_consumed(
    commands: Sequence[PtbCommand],
    producer_index: int,
    return_index: int,
    return_count: int,
) -> bool:
    """Check all later commands for a concrete `Result`/`NestedResult` consumer."""
    for command in commands[producer_index + 1 :]:
        if isinstance(command, MoveCallCommand):
            arguments = command.arguments
        elif isinstance(command, SplitCoinsCommand):
            arguments = (command.coin, *command.amounts)
        elif isinstance(command, TransferObjectsCommand):
            arguments = (*command.objects, command.address)
        else:
            arguments = ()
        for argument in arguments:
            if return_count == 1:
                if (
                    argument.kind == "result"
                    and argument.index == producer_index
                ) or (
                    argument.kind == "nested_result"
                    and argument.index == producer_index
                    and argument.sub_index == return_index
                ):
                    return True
            elif (
                argument.kind == "nested_result"
                and argument.index == producer_index
                and argument.sub_index == return_index
            ):
                return True
    return False


def _find_non_drop_return_consumer(
    fn: MoveFunctionAbi,
    return_type: str,
    abi_index: MoveAbiIndex | None,
) -> tuple[MoveFunctionAbi, tuple[str, ...]] | None:
    """Find a real one-argument consumer for a non-drop return value.

    The consumer must be present in the scanned ABI and accept the exact struct
    family. Generic arguments are inferred from the produced value (for example
    `HotPotatoVector<PriceInfo>` -> `destroy<PriceInfo>`), never defaulted to a
    coin type. If no such consumer exists, the caller must remain fail-closed.
    """
    if abi_index is None:
        return None
    fn_smap = dict(fn.struct_module_map) if fn.struct_module_map else None
    want_mod, want_struct = _extract_qualified_struct_name(
        return_type, default_module=fn.module_name, struct_module_map=fn_smap
    )
    if not want_struct:
        return None
    return_inner = _extract_generic_inner_type(return_type) if "<" in return_type else ""
    for candidate in abi_index.functions:
        if not candidate.is_callable_from_ptb or candidate.is_test_only:
            continue
        if candidate.return_types:
            continue
        if candidate.module_name == fn.module_name and candidate.function_name == fn.function_name:
            continue
        if len(candidate.explicit_ptb_params) != 1:
            continue
        param = candidate.explicit_ptb_params[0]
        if param.is_ref:
            continue
        expected_package = _expected_type_package_id(fn, return_type, abi_index)
        candidate_package = candidate.module_addr or candidate.published_at
        if expected_package and (
            not candidate_package
            or _normalized_sui_address(candidate_package) != _normalized_sui_address(expected_package)
        ):
            continue
        candidate_smap = dict(candidate.struct_module_map) if candidate.struct_module_map else None
        got_mod, got_struct = _extract_qualified_struct_name(
            param.type_str,
            default_module=candidate.module_name,
            struct_module_map=candidate_smap or fn_smap,
        )
        if not _struct_types_module_match(want_mod, want_struct, got_mod, got_struct):
            continue
        param_inner = _extract_generic_inner_type(param.type_str) if "<" in param.type_str else ""
        if bool(return_inner) != bool(param_inner):
            continue
        type_map: dict[str, str] = {}
        if return_inner and param_inner:
            if param_inner in candidate.type_params:
                type_map[param_inner] = return_inner
            elif param_inner != return_inner:
                continue
        package_id = candidate.published_at or candidate.module_addr
        if not package_id:
            continue
        defaults = _default_type_args_for_fn(candidate)
        type_args = tuple(type_map.get(name, defaults[idx]) for idx, name in enumerate(candidate.type_params))
        return candidate, type_args
    return None


def _handle_unconsumed_non_drop_returns(
    *,
    inputs: list[CallArg],
    commands: list[PtbCommand],
    command_index: int,
    fn: MoveFunctionAbi,
    abi_index: MoveAbiIndex | None,
    sender: str,
) -> list[dict[str, Any]]:
    """Transfer unconsumed assets and report non-transferable values for preflight skip."""
    if not fn.return_types or not (0 <= command_index < len(commands)):
        return []
    if not isinstance(commands[command_index], MoveCallCommand):
        return []

    transferable: list[PtbArgument] = []
    unconsumed: list[dict[str, Any]] = []
    return_count = len(fn.return_types)
    for return_index, return_type in enumerate(fn.return_types):
        if _return_value_consumed(commands, command_index, return_index, return_count):
            continue
        abilities = _return_type_abilities(fn, return_type, abi_index)
        if _return_type_has_drop(return_type, abilities):
            continue
        result_arg = (
            PtbArgument("result", command_index)
            if return_count == 1
            else PtbArgument("nested_result", command_index, return_index)
        )
        consumer = _find_non_drop_return_consumer(fn, return_type, abi_index)
        if consumer is not None:
            consumer_fn, consumer_type_args = consumer
            commands.append(
                MoveCallCommand(
                    package_id=consumer_fn.published_at or consumer_fn.module_addr,
                    module=consumer_fn.module_name,
                    function=consumer_fn.function_name,
                    type_arguments=consumer_type_args,
                    arguments=(result_arg,),
                )
            )
            continue
        base = _extract_struct_base_name(return_type)
        if base.lower() == "coin" or (
            abilities is not None
            and {"key", "store"}.issubset(abilities)
            and not _return_type_is_hot_potato(return_type)
        ):
            transferable.append(result_arg)
            continue
        unconsumed.append(
            {
                "reason": "unconsumed_non_drop_return",
                "function": f"{fn.module_name}::{fn.function_name}",
                "command_index": command_index,
                "return_index": return_index,
                "return_type": return_type,
                "struct_name": base,
                "abilities": sorted(abilities) if abilities is not None else None,
                "transferable": False,
            }
        )

    if transferable:
        address_index = len(inputs)
        inputs.append(CallArgPure(decode_sui_address_32(sender)))
        commands.append(
            TransferObjectsCommand(
                objects=tuple(transferable),
                address=PtbArgument("input", address_index),
            )
        )
    return unconsumed


def _extract_generic_inner_type(type_str: str) -> str:
    """Extract the first top-level generic type argument inside `<...>` linearly."""
    s = type_str.strip()
    while s.startswith("&"):
        s = s[1:].strip()
    if s.startswith("mut ") or s.startswith("mut\t"):
        s = s[3:].strip()
    lt_idx = s.find("<")
    if lt_idx == -1:
        return ""
    gt_idx = _find_matching_delim(s, lt_idx, "<", ">")
    if gt_idx == -1:
        return ""
    inner_parts = _split_top_level_balanced(s[lt_idx + 1 : gt_idx], ",")
    return inner_parts[0].strip() if inner_parts else ""


def _is_sui_type_tag(type_tag: str) -> bool:
    """Return True when a Move TypeTag refers to `0x2::sui::SUI`."""
    cleaned = type_tag.strip()
    if not cleaned:
        return False
    parts = [p.strip() for p in cleaned.split("::")]
    if len(parts) == 1:
        return parts[0] == "SUI"
    if len(parts) == 2:
        return parts[0].lower() == "sui" and parts[1] == "SUI"
    if len(parts) == 3:
        addr_part = parts[0].lower()
        is_pkg_2 = addr_part in ("sui", "0x2") or (
            _is_valid_sui_hex(addr_part)
            and decode_sui_address_32(addr_part) == decode_sui_address_32("0x2")
        )
        return is_pkg_2 and parts[1].lower() == "sui" and parts[2] == "SUI"
    return False


def _resolve_concrete_coin_type_tag(
    inner_raw: str, type_param_map: Mapping[str, str] | None = None
) -> str:
    """Resolve an inner `Coin<T>` / `Balance<T>` type into a concrete BCS-encodable TypeTag."""
    cleaned = inner_raw.strip()
    if type_param_map and cleaned in type_param_map:
        cleaned = type_param_map[cleaned].strip()
    if not cleaned or _is_sui_type_tag(cleaned):
        return SUI_COIN_TYPE_TAG
    parts = [p.strip() for p in cleaned.split("::")]
    if len(parts) == 3 and parts[1] and parts[2]:
        if _is_valid_sui_hex(parts[0]):
            return cleaned
        if parts[0].lower() == "sui":
            return f"0x2::{parts[1]}::{parts[2]}"
    if cleaned.upper() == "USDC" or cleaned.lower().endswith("::usdc::usdc"):
        return USDC_COIN_TYPE_TAG
    return USDC_COIN_TYPE_TAG


def _object_explicitly_missing(
    resolved_objects: Mapping[str, Mapping[str, Any]],
    param_type: str,
    *,
    preferred_module: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    preferred_package_id: str = "",
) -> bool:
    """Only an explicit not-found readback proves an object is absent.

    Missing hydration is uncertainty, not proof of absence; the fork simulation
    must decide that case and keeps the result UNPROVEN on execution failure.
    """
    want_mod, want_struct = _extract_qualified_struct_name(
        param_type,
        default_module=preferred_module,
        struct_module_map=struct_module_map,
    )
    if not want_struct:
        return False
    want_defining = _qualified_type_defining_addr(param_type)
    for obj in resolved_objects.values():
        if not isinstance(obj, Mapping) or obj.get("found") is not False:
            continue
        got_mod = str(obj.get("module_name") or "").lower()
        got_struct = str(obj.get("struct_name") or "")
        if not got_struct and obj.get("object_type"):
            got_mod, got_struct = _extract_qualified_struct_name(str(obj["object_type"]))
        if not _struct_types_module_match(want_mod, want_struct, got_mod, got_struct):
            continue
        if preferred_package_id and not _object_matches_package_id(obj, preferred_package_id):
            continue
        if want_defining is not None and not _object_matches_package_id(obj, "0x" + want_defining.hex()):
            continue
        return True
    return False


def _synthesize_arg_for_param(
    param: MoveParam,
    *,
    builder: _PtbInputBuilder,
    resolved_objects: Mapping[str, Mapping[str, Any]],
    witness_bytes: bytes,
    patched_control: bool,
    produced_by_cmd0: Mapping[tuple[str, str], PtbArgument] | None = None,
    hydrated_shared_objects: Sequence[Mapping[str, Any]] = (),
    owner_module: str = "",
    owner_function: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    commands: list[PtbCommand] | None = None,
    type_param_map: Mapping[str, str] | None = None,
    preferred_package_id: str = "",
    param_index: int = 0,
    missing_onchain_objects: list[dict[str, Any]] | None = None,
    grpc_client: LocalParallaxGrpcClient | None = None,
    object_cache: dict[str, dict[str, Any]] | None = None,
) -> PtbArgument:
    """Map one non-TxContext Move parameter to a real PTB Argument (SplitCoins, coin/balance::zero, SharedObject, or Pure)."""
    concrete_param_type = _substitute_type_params(param.type_str, type_param_map or {})
    want_mod, base = _extract_qualified_struct_name(
        concrete_param_type,
        default_module=owner_module,
        struct_module_map=struct_module_map,
    )
    base_l = base.lower()
    type_l = concrete_param_type.lower()

    def _explicit_object_arg() -> PtbArgument | None:
        match = _find_resolved_object_for_param(
            resolved_objects,
            concrete_param_type,
            preferred_module=owner_module,
            struct_module_map=struct_module_map,
            preferred_package_id=preferred_package_id,
        )
        if match is None:
            return None
        _label, obj = match
        try:
            return _object_argument_from_metadata(
                builder,
                obj,
                mutable=param.is_mut_ref,
                grpc_client=grpc_client,
                object_cache=object_cache,
            )
        except (TypeError, ValueError) as exc:
            if missing_onchain_objects is not None:
                missing_onchain_objects.append(
                    {
                        "reason": "invalid_onchain_object_metadata",
                        "function": f"{owner_module}::{owner_function}" if owner_function else owner_module,
                        "param_index": param_index,
                        "param_name": param.name,
                        "param_type": param.type_str,
                        "resolved_param_type": concrete_param_type,
                        "is_mut_ref": param.is_mut_ref,
                        "struct_name": base,
                        "proven_missing": True,
                        "detail": str(exc),
                    }
                )
            return builder.add_pure(
                _encode_pure_value_for_move_type(
                    "vector<u8>", witness_bytes, patched_control=patched_control
                )
            )

    if produced_by_cmd0:
        if (want_mod, base) in produced_by_cmd0:
            return produced_by_cmd0[(want_mod, base)]
        if not want_mod:
            for (_, p_struct), p_arg in produced_by_cmd0.items():
                if p_struct == base:
                    return p_arg

    if base_l == "clock":
        return builder.add_shared(
            SUI_CLOCK_OBJECT_ID, _shared_ver(resolved_objects, "clock_0x6"), mutable=False
        )
    if base_l == "suisystemstate":
        return builder.add_shared(
            SUI_SYSTEM_STATE_OBJECT_ID,
            _shared_ver(resolved_objects, "sui_system_0x5"),
            mutable=param.is_mut_ref,
        )

    concrete_coin_tag = _resolve_concrete_coin_type_tag(
        _extract_generic_inner_type(concrete_param_type), type_param_map
    )
    is_sui_coin = base_l == "coin" and _is_sui_type_tag(concrete_coin_tag)
    if base_l != "balance" and not is_sui_coin:
        explicit_arg = _explicit_object_arg()
        if explicit_arg is not None:
            return explicit_arg

    # Prefer real hydrated on-chain SharedObjects from movy_objects*.json / :9005 GetObject
    hydrated_match = find_hydrated_shared_object(
        hydrated_shared_objects,
        concrete_param_type,
        preferred_module=owner_module,
        struct_module_map=struct_module_map,
        preferred_package_id=preferred_package_id,
    )
    if hydrated_match is not None:
        return builder.add_shared(
            str(hydrated_match["object_id"]),
            int(hydrated_match["initial_shared_version"]),
            mutable=param.is_mut_ref,
        )

    if base_l in ("pythstate", "state") and "worm" not in type_l:
        return builder.add_shared(
            PYTH_STATE_OBJECT_ID,
            _shared_ver(resolved_objects, "pyth_state"),
            mutable=param.is_mut_ref,
        )
    if base_l == "priceinfoobject":
        return builder.add_shared(
            PYTH_SUI_USD_PRICE_INFO_OBJECT_ID,
            _shared_ver(resolved_objects, "pyth_sui_usd"),
            mutable=param.is_mut_ref,
        )
    if base_l == "globalconfig":
        return builder.add_shared(
            CETUS_GLOBAL_CONFIG_OBJECT_ID,
            _shared_ver(resolved_objects, "cetus_global_config"),
            mutable=param.is_mut_ref,
        )
    if base_l in ("coin", "balance"):
        coin_tag = concrete_coin_tag
        if base_l == "coin" and _is_sui_type_tag(coin_tag):
            if not param.is_ref and commands is not None:
                amt_mist = 0 if patched_control else DEFAULT_SPLIT_COIN_AMOUNT_MIST
                amt_arg = builder.add_pure(struct.pack("<Q", amt_mist))
                split_cmd_idx = len(commands)
                commands.append(
                    SplitCoinsCommand(coin=PtbArgument("gas_coin"), amounts=(amt_arg,))
                )
                return PtbArgument("nested_result", split_cmd_idx, 0)
            return PtbArgument("gas_coin")
        if not param.is_ref and commands is not None:
            zero_cmd_idx = len(commands)
            commands.append(
                MoveCallCommand(
                    package_id=SUI_FRAMEWORK_PACKAGE_ID,
                    module=base_l,
                    function="zero",
                    type_arguments=(coin_tag,),
                    arguments=(),
                )
            )
            return PtbArgument("result", zero_cmd_idx)
    if _is_primitive_or_vector_move_type(concrete_param_type):
        return builder.add_pure(
            _encode_pure_value_for_move_type(
                concrete_param_type, witness_bytes, patched_control=patched_control
            )
        )
    # Resolve live CallArg::Object (SharedObject / ImmOrOwnedObject) from sui_mainnet_live_registry.json
    reg_match = find_live_registry_object(
        concrete_param_type,
        preferred_module=owner_module,
        struct_module_map=struct_module_map,
        preferred_package_id=preferred_package_id,
    )
    if reg_match is not None:
        reg_oid = str(reg_match.get("object_id") or "").strip()
        is_shared = bool(reg_match.get("is_consensus_shared", True))
        init_ver = int(
            reg_match.get("initial_shared_version")
            or reg_match.get("version")
            or 1
        )
        ver = int(reg_match.get("version") or 1)
        digest = str(reg_match.get("digest") or "")
        # Refresh live initial_shared_version / version / digest from :9002 GetObject
        if grpc_client is not None and _is_valid_sui_hex(reg_oid):
            norm_reg = "0x" + decode_sui_address_32(reg_oid).hex()
            if object_cache is not None and norm_reg in object_cache:
                live = object_cache[norm_reg]
            else:
                live = grpc_client.get_object(norm_reg)
                if object_cache is not None:
                    object_cache[norm_reg] = live
            if live.get("found"):
                live_init = int(live.get("initial_shared_version") or 0)
                live_ver = int(live.get("version") or 0)
                live_digest = str(live.get("digest") or "")
                if live_init > 0:
                    init_ver = live_init
                    is_shared = True
                if live_ver > 0:
                    ver = live_ver
                if live_digest:
                    digest = live_digest
        try:
            if is_shared:
                if init_ver <= 0:
                    raise ValueError("INVALID_OBJECT_METADATA: shared initial version required")
                return builder.add_shared(reg_oid, init_ver, mutable=param.is_mut_ref)
            return builder.add_imm_or_owned(reg_oid, ver, digest)
        except (TypeError, ValueError) as exc:
            if missing_onchain_objects is not None:
                missing_onchain_objects.append(
                    {
                        "reason": "invalid_onchain_object_metadata",
                        "function": f"{owner_module}::{owner_function}" if owner_function else owner_module,
                        "param_index": param_index,
                        "param_name": param.name,
                        "param_type": param.type_str,
                        "resolved_param_type": concrete_param_type,
                        "is_mut_ref": param.is_mut_ref,
                        "struct_name": base,
                        "proven_missing": True,
                        "detail": str(exc),
                    }
                )
            return builder.add_pure(
                _encode_pure_value_for_move_type(
                    "vector<u8>", witness_bytes, patched_control=patched_control
                )
            )
    # Never pass CallArg::Pure for Move object/reference parameters (prevents InvalidUsageOfPureArg)
    if (param.is_ref or "::" in concrete_param_type or (base and base[0].isupper())) and missing_onchain_objects is not None:
        missing_onchain_objects.append(
            {
                "reason": "missing_onchain_object_for_param",
                "function": f"{owner_module}::{owner_function}" if owner_function else owner_module,
                "param_index": param_index,
                "param_name": param.name,
                "param_type": param.type_str,
                "is_mut_ref": param.is_mut_ref,
                "struct_name": base,
                "proven_missing": _object_explicitly_missing(
                    resolved_objects,
                    concrete_param_type,
                    preferred_module=owner_module,
                    struct_module_map=struct_module_map,
                    preferred_package_id=preferred_package_id,
                ),
            }
        )
    # Fallback: BCS pure bytes for non-object value scalars
    return builder.add_pure(
        _encode_pure_value_for_move_type("vector<u8>", witness_bytes, patched_control=patched_control)
    )


def _substitute_type_params(type_str: str, type_map: Mapping[str, str]) -> str:
    """Substitute every generic identifier with its concrete command type argument."""
    if not type_map:
        return type_str
    output: list[str] = []
    token: list[str] = []
    for char in type_str:
        if char.isalnum() or char == "_":
            token.append(char)
            continue
        if token:
            value = "".join(token)
            output.append(type_map.get(value, value))
            token.clear()
        output.append(char)
    if token:
        value = "".join(token)
        output.append(type_map.get(value, value))
    return "".join(output)


def _default_type_args_for_fn(fn_abi: MoveFunctionAbi) -> tuple[str, ...]:
    """Supply concrete Sui coin TypeTags matching a Move function's generic arity."""
    n_tp = len(fn_abi.type_params)
    if n_tp == 0:
        return ()
    defaults = (SUI_COIN_TYPE_TAG, USDC_COIN_TYPE_TAG)
    return tuple(defaults[i % len(defaults)] for i in range(n_tp))


def _infer_type_args_for_fn(
    fn_abi: MoveFunctionAbi,
    *,
    resolved_objects: Mapping[str, Mapping[str, Any]],
    hydrated_shared_objects: Sequence[Mapping[str, Any]],
) -> tuple[str, ...]:
    """Infer generic arguments from concrete object types before using defaults."""
    defaults = _default_type_args_for_fn(fn_abi)
    if not fn_abi.type_params:
        return defaults
    bindings: dict[str, str] = {}
    candidates = list(resolved_objects.values()) + list(hydrated_shared_objects)
    fn_context = _move_type_context(fn_abi)
    for param in fn_abi.explicit_ptb_params:
        if not fn_abi.type_params or "<" not in param.type_str:
            continue
        for obj in candidates:
            if not isinstance(obj, Mapping) or obj.get("found") is False:
                continue
            actual_type = str(obj.get("object_type") or obj.get("type_tag") or "").strip()
            if not actual_type:
                continue
            trial = dict(bindings)
            if _move_type_unify(
                param.type_str,
                actual_type,
                type_params=fn_abi.type_params,
                bindings=trial,
                **fn_context,
            ):
                bindings = trial
                break
    return tuple(
        bindings.get(name, defaults[idx]) for idx, name in enumerate(fn_abi.type_params)
    )


def _find_unresolvable_non_shared_param(
    fn_abi: MoveFunctionAbi,
    *,
    hydrated_shared_objects: Sequence[Mapping[str, Any]] = (),
    preferred_package_id: str = "",
    resolved_objects: Mapping[str, Mapping[str, Any]] | None = None,
    type_param_map: Mapping[str, str] | None = None,
) -> MoveParam | None:
    """Return the first non-TxContext parameter that requires an upstream MoveCall producer."""
    known_shared_or_coin = {
        "clock",
        "suisystemstate",
        "pythstate",
        "state",
        "priceinfoobject",
        "globalconfig",
        "coin",
    }
    fn_smap = dict(fn_abi.struct_module_map) if fn_abi.struct_module_map else None
    for p in fn_abi.explicit_ptb_params:
        concrete_type = _substitute_type_params(p.type_str, type_param_map or {})
        if _is_primitive_or_vector_move_type(concrete_type):
            continue
        base = _extract_struct_base_name(concrete_type).lower()
        if base in known_shared_or_coin:
            continue
        if base == "balance" and not p.is_ref:
            continue
        if _find_resolved_object_for_param(
            resolved_objects or {},
            concrete_type,
            preferred_module=fn_abi.module_name,
            struct_module_map=fn_smap,
            preferred_package_id=preferred_package_id,
        ) is not None:
            continue
        if (
            find_hydrated_shared_object(
                hydrated_shared_objects,
                concrete_type,
                preferred_module=fn_abi.module_name,
                struct_module_map=fn_smap,
                preferred_package_id=preferred_package_id,
            )
            is not None
        ):
            continue
        return p
    return None


def _strip_move_reference(type_str: str) -> str:
    cleaned = str(type_str or "").strip()
    while cleaned.startswith("&"):
        cleaned = cleaned[1:].strip()
    if cleaned.startswith("mut ") or cleaned.startswith("mut\t"):
        cleaned = cleaned[3:].strip()
    return cleaned


def _canonical_move_address(raw: str, address_aliases: Mapping[str, str] | None) -> str:
    """Resolve a Move address alias without conflating unresolved and concrete IDs."""
    def _normalized(value: str) -> str:
        normalized = "0x" + decode_sui_address_32(value).hex()
        if normalized == "0x" + "00" * 31 + "02":
            return "0x2"
        if normalized == "0x" + "00" * 31 + "01":
            return "0x1"
        return normalized

    value = str(raw or "").strip()
    if not value:
        return ""
    if _is_valid_sui_hex(value):
        return _normalized(value)
    aliases = {str(k).strip(): str(v).strip() for k, v in (address_aliases or {}).items()}
    builtin = {"sui": "0x2", "std": "0x1", "move_stdlib": "0x1"}
    seen: set[str] = set()
    current = value
    while current and current not in seen:
        key = current.strip()
        seen.add(key)
        if _is_valid_sui_hex(current):
            return _normalized(current)
        nxt = aliases.get(key) or builtin.get(key)
        if nxt is None:
            break
        current = str(nxt).strip()
    return "@" + value


def _move_type_context(
    fn: MoveFunctionAbi, *, default_package: str = ""
) -> dict[str, Any]:
    """Build the import/address context needed to canonicalize one ABI signature."""
    aliases = dict(fn.address_aliases)
    module_addr = _canonical_move_address(fn.module_addr, aliases)
    if default_package:
        package = default_package
    elif module_addr and not module_addr.startswith("@"):
        package = fn.module_addr
    elif (
        fn.module_addr
        and fn.published_at
        and fn.package_name
        and fn.module_addr.casefold() == fn.package_name.casefold()
    ):
        # Package metadata may use different casing from its conventional
        # module alias; this exception does not apply to explicit Move aliases.
        package = fn.published_at
    elif fn.module_addr:
        # Never replace an unresolved defining address with an upgraded
        # published-at package: those identities are intentionally distinct.
        package = fn.module_addr
    else:
        package = fn.published_at
    return {
        "default_module": fn.module_name,
        "default_package": package,
        "struct_module_map": dict(fn.struct_module_map),
        "struct_package_map": dict(fn.struct_package_map),
        "module_package_map": dict(fn.module_package_map),
        "module_name_map": dict(fn.module_name_map),
        "struct_name_map": dict(fn.struct_name_map),
        "address_aliases": aliases,
    }


def _canonical_move_head(
    type_str: str,
    *,
    default_module: str = "",
    default_package: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    struct_package_map: Mapping[str, str] | None = None,
    module_package_map: Mapping[str, str] | None = None,
    module_name_map: Mapping[str, str] | None = None,
    struct_name_map: Mapping[str, str] | None = None,
    address_aliases: Mapping[str, str] | None = None,
) -> str:
    """Return canonical ``address::module::Struct`` (or a primitive) for a type head."""
    cleaned = _strip_move_reference(type_str)
    head = cleaned.split("<", 1)[0].strip()
    if not head:
        return ""
    if head in _PRIMITIVE_TYPE_TAGS or head == "vector":
        return head
    parts = [part.strip() for part in head.split("::") if part.strip()]
    struct_packages = struct_package_map or {}
    module_packages = module_package_map or {}
    module_names = module_name_map or {}
    struct_modules = struct_module_map or {}
    framework_packages = {
        "balance": "0x2",
        "clock": "0x2",
        "coin": "0x2",
        "object": "0x2",
        "sui": "0x2",
        "tx_context": "0x2",
    }
    if len(parts) >= 3:
        raw_package, module, struct_name = parts[-3], parts[-2], parts[-1]
    elif len(parts) == 2:
        module_alias, struct_name = parts[0], parts[1]
        module = module_names.get(module_alias, module_alias)
        raw_package = module_packages.get(module_alias) or ""
        if not raw_package:
            raw_package = framework_packages.get(module) or ""
        if not raw_package and module == default_module:
            raw_package = default_package
    elif len(parts) == 1:
        alias = parts[0]
        struct_name = (struct_name_map or {}).get(alias, alias)
        module = struct_modules.get(alias, default_module)
        raw_package = (
            struct_packages.get(alias)
            or module_packages.get(module)
            or framework_packages.get(module)
            or default_package
        )
    else:
        return ""
    package = _canonical_move_address(raw_package, address_aliases) or "?"
    return f"{package}::{module}::{struct_name}"


def _canonical_move_type(type_str: str, **context: Any) -> str:
    """Canonicalize nested Move types, including imported coin/address aliases."""
    cleaned = _strip_move_reference(type_str)
    head = _canonical_move_head(cleaned, **context)
    if not head:
        return ""
    start = cleaned.find("<")
    if start < 0:
        return head
    end = _find_matching_delim(cleaned, start, "<", ">")
    if end < 0 or cleaned[end + 1 :].strip():
        return ""
    args = _split_top_level_balanced(cleaned[start + 1 : end], ",")
    canonical_args = [_canonical_move_type(arg, **context) for arg in args]
    if not canonical_args or any(not arg for arg in canonical_args):
        return ""
    return f"{head}<{', '.join(canonical_args)}>"


def _canonical_move_type_is_concrete(type_str: str) -> bool:
    return bool(type_str) and "?::" not in type_str and "@" not in type_str


def _move_type_unify(
    pattern: str,
    concrete: str,
    *,
    type_params: Sequence[str],
    bindings: dict[str, str],
    default_module: str,
    default_package: str = "",
    struct_module_map: Mapping[str, str] | None = None,
    struct_package_map: Mapping[str, str] | None = None,
    module_package_map: Mapping[str, str] | None = None,
    module_name_map: Mapping[str, str] | None = None,
    struct_name_map: Mapping[str, str] | None = None,
    address_aliases: Mapping[str, str] | None = None,
    concrete_context: Mapping[str, Any] | None = None,
) -> bool:
    """Unify Move types after resolving imports, aliases and defining package IDs."""
    p = _strip_move_reference(pattern)
    c = _strip_move_reference(concrete)
    pattern_context = {
        "default_module": default_module,
        "default_package": default_package,
        "struct_module_map": struct_module_map,
        "struct_package_map": struct_package_map,
        "module_package_map": module_package_map,
        "module_name_map": module_name_map,
        "struct_name_map": struct_name_map,
        "address_aliases": address_aliases,
    }
    c_context = dict(concrete_context or pattern_context)
    if p in type_params:
        bound = _canonical_move_type(c, **c_context)
        if not bound:
            return False
        previous = bindings.get(p)
        if previous is not None and previous != bound:
            return False
        bindings[p] = bound
        return True
    p_head = _canonical_move_head(p, **pattern_context)
    c_head = _canonical_move_head(c, **c_context)
    if not p_head or not c_head or p_head != c_head:
        return False
    p_start = p.find("<")
    c_start = c.find("<")
    if (p_start < 0) != (c_start < 0):
        return False
    if p_start < 0:
        return True
    p_end = _find_matching_delim(p, p_start, "<", ">")
    c_end = _find_matching_delim(c, c_start, "<", ">")
    if p_end < 0 or c_end < 0:
        return False
    p_args = _split_top_level_balanced(p[p_start + 1 : p_end], ",")
    c_args = _split_top_level_balanced(c[c_start + 1 : c_end], ",")
    if len(p_args) != len(c_args):
        return False
    for p_arg, c_arg in zip(p_args, c_args):
        if not _move_type_unify(
            p_arg,
            c_arg,
            type_params=type_params,
            bindings=bindings,
            concrete_context=c_context,
            **pattern_context,
        ):
            return False
    return True


def _result_argument(command_index: int, return_index: int, return_count: int) -> PtbArgument:
    return (
        PtbArgument("result", command_index)
        if return_count == 1
        else PtbArgument("nested_result", command_index, return_index)
    )


def _build_flash_loan_repay_command(
    *,
    pkg_id: str,
    object_package_id: str | None = None,
    producer_fn: MoveFunctionAbi,
    producer_command_index: int,
    producer_type_map: Mapping[str, str],
    target_fn: MoveFunctionAbi,
    target_command_index: int,
    target_type_map: Mapping[str, str],
    abi_index: MoveAbiIndex,
    builder: _PtbInputBuilder,
    commands: list[PtbCommand],
    resolved_objects: Mapping[str, Mapping[str, Any]],
    witness_bytes: bytes,
    patched_control: bool,
    hydrated_shared_objects: Sequence[Mapping[str, Any]],
    missing_onchain_objects: list[dict[str, Any]],
    grpc_client: LocalParallaxGrpcClient | None,
    package_object_cache: dict[str, dict[str, Any]] | None,
) -> tuple[MoveCallCommand, dict[str, Any]] | None:
    """Link ``flash_loan -> target -> repay`` only through real ABI signatures.

    The target must return a value accepted by the repay function and the flash
    loan receipt/hot-potato must still be available. No function name or result
    digest is fabricated when that contract is absent.
    """
    defining_pkg_id = object_package_id or pkg_id
    producer_name = producer_fn.function_name.lower()
    target_name = target_fn.function_name.lower()
    if "flash" not in producer_name or "repay" in target_name:
        return None
    producer_returns = tuple(
        _substitute_type_params(r, producer_type_map) for r in producer_fn.return_types
    )
    target_returns = tuple(
        _substitute_type_params(r, target_type_map) for r in target_fn.return_types
    )
    if not producer_returns or not target_returns:
        return None
    available: list[dict[str, Any]] = []
    for idx, return_type in enumerate(producer_returns):
        if not _return_value_consumed(
            commands, producer_command_index, idx, len(producer_returns)
        ):
            available.append(
                {
                    "arg": _result_argument(producer_command_index, idx, len(producer_returns)),
                    "type": return_type,
                    "source": "producer",
                    "return_index": idx,
                    "context": _move_type_context(producer_fn),
                }
            )
    for idx, return_type in enumerate(target_returns):
        available.append(
            {
                "arg": _result_argument(target_command_index, idx, len(target_returns)),
                "type": return_type,
                "source": "target",
                "return_index": idx,
                "context": _move_type_context(target_fn),
            }
        )
    if not any(
        item["source"] == "producer" and _return_type_is_hot_potato(str(item["type"]))
        for item in available
    ):
        return None

    for repay_fn in abi_index.functions:
        repay_name = repay_fn.function_name.lower()
        if (
            "repay" not in repay_name
            or not repay_fn.is_callable_from_ptb
            or repay_fn.is_test_only
            or repay_fn.return_types
            or not repay_fn.explicit_ptb_params
        ):
            continue
        if repay_fn.module_name == target_fn.module_name and repay_fn.function_name == target_fn.function_name:
            continue
        same_family = _abi_functions_share_upgrade_family(repay_fn, target_fn, abi_index)
        repay_pkg = pkg_id if same_family else (repay_fn.published_at or repay_fn.module_addr)
        if not repay_pkg:
            continue
        repay_pkg_source = "consumer_resolved_upgrade_family" if same_family else "repay_published_at"
        signature_source = "abi_index_default"
        resolved_repay_fn = repay_fn
        if grpc_client is not None:
            repay_candidate = E2Candidate(
                queue_ids=[], job_id="repay", property_id="repay",
                target_protocol=repay_fn.package_name or repay_fn.module_addr or repay_fn.module_name,
                target_module=repay_fn.module_name, target_function=repay_fn.function_name,
                package_digest=repay_pkg, checkpoint=0, primary_tool="abi", secondary_tool="",
                bayes_confidence=0.0,
            )
            try:
                repay_pkg, repay_pkg_source = resolve_onchain_package_id(
                    repay_candidate, abi_index=abi_index, abi_fn=repay_fn,
                    grpc_client=grpc_client, object_cache=package_object_cache,
                    target_module=repay_fn.module_name, target_function=repay_fn.function_name,
                )
            except (TypeError, ValueError):
                continue
            if repay_pkg_source.endswith("_bytecode_mismatch"):
                continue
        # Resolve the exact call package and ABI *before* unification. Parameter
        # positions and generic bindings from another published version are not
        # transferable to this signature.
        resolved_repay_fn, signature_source = _select_signature_matched_fn(
            abi_index, repay_fn, repay_pkg
        )
        if (
            resolved_repay_fn.function_name != repay_fn.function_name
            or not resolved_repay_fn.is_callable_from_ptb
            or resolved_repay_fn.is_test_only
            or resolved_repay_fn.return_types
            or not resolved_repay_fn.explicit_ptb_params
        ):
            continue

        bindings: dict[str, str] = {}
        selected: dict[int, int] = {}
        used_available: set[int] = set()
        repay_context = _move_type_context(resolved_repay_fn)
        for p_idx, param in enumerate(resolved_repay_fn.explicit_ptb_params):
            if param.is_ref:
                continue
            for avail_idx, item in enumerate(available):
                if avail_idx in used_available:
                    continue
                trial = dict(bindings)
                if _move_type_unify(
                    param.type_str,
                    str(item["type"]),
                    type_params=resolved_repay_fn.type_params,
                    bindings=trial,
                    concrete_context=item["context"],
                    **repay_context,
                ):
                    bindings = trial
                    selected[p_idx] = avail_idx
                    used_available.add(avail_idx)
                    break
        # A complete link consumes every target return and every still-live
        # producer receipt/hot potato. No generic may fall back to a coin default.
        target_available = {
            idx for idx, item in enumerate(available) if item["source"] == "target"
        }
        producer_hot_potatoes = {
            idx
            for idx, item in enumerate(available)
            if item["source"] == "producer"
            and _return_type_is_hot_potato(str(item["type"]))
        }
        if (
            not target_available.issubset(used_available)
            or not producer_hot_potatoes
            or not producer_hot_potatoes.issubset(used_available)
            or any(
                name not in bindings
                or not _canonical_move_type_is_concrete(bindings[name])
                for name in resolved_repay_fn.type_params
            )
        ):
            continue
        repay_type_args = tuple(bindings[name] for name in resolved_repay_fn.type_params)
        repay_type_map = dict(zip(resolved_repay_fn.type_params, repay_type_args))
        args: list[PtbArgument] = []
        builder_snapshot = builder.snapshot()
        commands_snapshot = list(commands)
        missing_snapshot = list(missing_onchain_objects)
        try:
            for p_idx, param in enumerate(resolved_repay_fn.explicit_ptb_params):
                if p_idx in selected:
                    args.append(available[selected[p_idx]]["arg"])
                    continue
                args.append(
                    _synthesize_arg_for_param(
                        param, builder=builder, resolved_objects=resolved_objects,
                        witness_bytes=witness_bytes, patched_control=patched_control,
                        hydrated_shared_objects=hydrated_shared_objects,
                        owner_module=resolved_repay_fn.module_name,
                        owner_function=resolved_repay_fn.function_name,
                        struct_module_map=(
                            dict(resolved_repay_fn.struct_module_map)
                            if resolved_repay_fn.struct_module_map else None
                        ),
                        commands=commands, type_param_map=repay_type_map,
                        preferred_package_id=(
                            defining_pkg_id if same_family else repay_pkg
                        ),
                        param_index=p_idx,
                        missing_onchain_objects=missing_onchain_objects,
                        grpc_client=grpc_client, object_cache=package_object_cache,
                    )
                )
            command = MoveCallCommand(
                package_id=repay_pkg, module=resolved_repay_fn.module_name,
                function=resolved_repay_fn.function_name, type_arguments=repay_type_args,
                arguments=tuple(args),
            )
            if len(missing_onchain_objects) != len(missing_snapshot):
                raise ValueError("INCOMPLETE_REPAY_OBJECT_RESOLUTION")
            validate_ptb_command_linkage([*commands, command], builder.inputs)
        except (TypeError, ValueError):
            builder.restore(builder_snapshot)
            commands[:] = commands_snapshot
            missing_onchain_objects[:] = missing_snapshot
            continue
        return command, {
            "repay": resolved_repay_fn.format_signature(),
            "repay_package_id": repay_pkg,
            "repay_package_resolution_source": repay_pkg_source,
            "repay_signature_source": signature_source,
            "repay_consumed_results": [
                available[idx]["arg"].describe() for idx in sorted(used_available)
            ],
            "repay_bindings": dict(sorted(bindings.items())),
        }
    return None


def _build_abi_guided_commands(
    *,
    pkg_id: str,
    object_package_id: str | None = None,
    target_fn: MoveFunctionAbi,
    abi_index: MoveAbiIndex,
    resolved_objects: Mapping[str, Mapping[str, Any]],
    witness_bytes: bytes,
    patched_control: bool,
    hydrated_shared_objects: Sequence[Mapping[str, Any]] = (),
    grpc_client: LocalParallaxGrpcClient | None = None,
    package_object_cache: dict[str, dict[str, Any]] | None = None,
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
) -> tuple[list[CallArg], list[PtbCommand], dict[str, Any]]:
    """Build 1-step or multi-step PTB commands (SplitCoins, coin/balance::zero, Producer->Consumer)."""
    defining_pkg_id = object_package_id or pkg_id
    resolved_fn = target_fn
    remapped_from: str | None = None
    if not target_fn.is_callable_from_ptb:
        pub_caller = abi_index.find_public_caller_for(target_fn)
        if pub_caller is not None:
            remapped_from = target_fn.format_signature()
            resolved_fn = pub_caller
    # PKG-152: bind argument synthesis to the ABI signature published at the exact
    # on-chain package version being called, so command-0 arity/types stay matched
    # when locally scanned sources drift from the resolved upgrade version.
    resolved_fn, consumer_signature_source = _select_signature_matched_fn(
        abi_index, resolved_fn, pkg_id
    )

    builder = _PtbInputBuilder()
    commands: list[PtbCommand] = []
    missing_onchain_objects: list[dict[str, Any]] = []
    tx_ctx_stripped = resolved_fn.tx_context_stripped_count
    multistep_flow: dict[str, Any] | None = None
    consumer_smap = dict(resolved_fn.struct_module_map) if resolved_fn.struct_module_map else None
    consumer_type_args = _infer_type_args_for_fn(
        resolved_fn,
        resolved_objects=resolved_objects,
        hydrated_shared_objects=hydrated_shared_objects,
    )
    consumer_type_map = dict(zip(resolved_fn.type_params, consumer_type_args))

    # Check if resolved_fn needs a produced argument (HotPotato / Receipt / PriceInfo / UpdateRequest)
    needed_param = _find_unresolvable_non_shared_param(
        resolved_fn,
        hydrated_shared_objects=hydrated_shared_objects,
        preferred_package_id=defining_pkg_id,
        resolved_objects=resolved_objects,
        type_param_map=consumer_type_map,
    )
    producer_match = (
        abi_index.find_producer_for_type(
            needed_param.type_str,
            preferred_module=resolved_fn.module_name,
            preferred_package=resolved_fn.module_addr or resolved_fn.package_name,
            consumer_struct_map=consumer_smap,
            exclude_module=resolved_fn.module_name,
            exclude_function=resolved_fn.function_name,
        )
        if needed_param is not None
        else None
    )
    flash_coin_producer = False
    if producer_match is None:
        # Coin<T> is normally served by SplitCoins/coin::zero. Prefer a real
        # flash-loan producer only when its ABI also returns a receipt/hot potato;
        # ordinary coin consumers retain the legacy gas/zero path.
        for candidate_param in resolved_fn.explicit_ptb_params:
            if candidate_param.is_ref or _extract_struct_base_name(candidate_param.type_str).lower() != "coin":
                continue
            candidate_match = abi_index.find_producer_for_type(
                candidate_param.type_str,
                preferred_module=resolved_fn.module_name,
                preferred_package=resolved_fn.module_addr or resolved_fn.package_name,
                consumer_struct_map=consumer_smap,
                exclude_module=resolved_fn.module_name,
                exclude_function=resolved_fn.function_name,
            )
            if candidate_match is None:
                continue
            candidate_producer, _candidate_sub_idx = candidate_match
            if (
                "flash" in candidate_producer.function_name.lower()
                and any(_return_type_is_hot_potato(r) for r in candidate_producer.return_types)
            ):
                needed_param = candidate_param
                producer_match = candidate_match
                flash_coin_producer = True
                break

    produced_map: dict[tuple[str, str], PtbArgument] = {}
    producer_command_index: int | None = None
    producer_fn_used: MoveFunctionAbi | None = None
    producer_type_map: dict[str, str] = {}
    producer_builder_snapshot = builder.snapshot()
    producer_commands_snapshot = list(commands)
    producer_missing_snapshot = list(missing_onchain_objects)
    producer_tx_ctx_snapshot = tx_ctx_stripped
    flash_loan_fallback_reason: str | None = None
    discarded_flash_diagnostics: list[dict[str, Any]] = []
    if producer_match is not None and needed_param is not None:
        prod_fn, sub_idx = producer_match
        if prod_fn.function_name != resolved_fn.function_name:
            prod_smap = dict(prod_fn.struct_module_map) if prod_fn.struct_module_map else None
            same_package_linkage = _abi_functions_share_upgrade_family(
                prod_fn, resolved_fn, abi_index
            )
            prod_pkg = pkg_id if same_package_linkage else (prod_fn.published_at or pkg_id)
            prod_pkg_source = (
                "consumer_resolved_upgrade_family"
                if same_package_linkage
                else "producer_published_at"
            )
            producer_signature_source = "abi_index_default"
            # PKG-152: always resolve/verify the producer call package on-chain so
            # command 0 is bound to a package whose bytecode really contains
            # module::function (FunctionNotFound prevention for producer calls).
            if grpc_client is not None:
                prod_cand = E2Candidate(
                    queue_ids=[],
                    job_id="producer",
                    property_id="producer",
                    target_protocol=prod_fn.package_name or prod_fn.module_addr or prod_fn.module_name,
                    target_module=prod_fn.module_name,
                    target_function=prod_fn.function_name,
                    package_digest=prod_pkg,
                    checkpoint=0,
                    primary_tool="abi",
                    secondary_tool="",
                    bayes_confidence=0.0,
                )
                prod_pkg, prod_pkg_source = resolve_onchain_package_id(
                    prod_cand,
                    abi_index=abi_index,
                    abi_fn=prod_fn,
                    grpc_client=grpc_client,
                    object_cache=package_object_cache,
                    target_module=prod_fn.module_name,
                    target_function=prod_fn.function_name,
                )
                same_pkg_verified = (
                    _normalized_sui_address(prod_pkg) == _normalized_sui_address(pkg_id)
                )
                if (
                    same_package_linkage
                    and same_pkg_verified
                    and prod_pkg_source.endswith("bytecode_verified")
                ):
                    prod_pkg_source = "consumer_resolved_upgrade_family_bytecode_verified"
                # PKG-152: bind producer argument synthesis to the ABI signature
                # published at the resolved producer package version so command-0
                # arity/types stay signature-matched across upgrades.
                sig_prod_fn, producer_signature_source = _select_signature_matched_fn(
                    abi_index, prod_fn, prod_pkg
                )
                if sig_prod_fn is not prod_fn:
                    if _fn_returns_struct_type(
                        sig_prod_fn, needed_param.type_str, consumer_smap
                    ):
                        prod_fn = sig_prod_fn
                    else:
                        producer_signature_source = "kept_producer_type_contract"
            # Foreign object types belong to the final on-chain-resolved ABI package,
            # not to a potentially newer published_at source annotation.
            prod_object_pkg = defining_pkg_id if same_package_linkage else prod_pkg
            tx_ctx_stripped += prod_fn.tx_context_stripped_count
            prod_smap = dict(prod_fn.struct_module_map) if prod_fn.struct_module_map else prod_smap
            prod_type_args = _infer_type_args_for_fn(
                prod_fn,
                resolved_objects=resolved_objects,
                hydrated_shared_objects=hydrated_shared_objects,
            )
            prod_type_map = dict(zip(prod_fn.type_params, prod_type_args))
            prod_args = tuple(
                _synthesize_arg_for_param(
                    p,
                    builder=builder,
                    resolved_objects=resolved_objects,
                    witness_bytes=witness_bytes,
                    patched_control=patched_control,
                    hydrated_shared_objects=hydrated_shared_objects,
                    owner_module=prod_fn.module_name,
                    owner_function=prod_fn.function_name,
                    struct_module_map=prod_smap,
                    commands=commands,
                    type_param_map=prod_type_map,
                    preferred_package_id=prod_object_pkg,
                    param_index=p_idx,
                    missing_onchain_objects=missing_onchain_objects,
                    grpc_client=grpc_client,
                    object_cache=package_object_cache,
                )
                for p_idx, p in enumerate(prod_fn.explicit_ptb_params)
            )
            prod_cmd_idx = len(commands)
            producer_command_index = prod_cmd_idx
            producer_fn_used = prod_fn
            producer_type_map = prod_type_map
            commands.append(
                MoveCallCommand(
                    package_id=prod_pkg,
                    module=prod_fn.module_name,
                    function=prod_fn.function_name,
                    type_arguments=prod_type_args,
                    arguments=prod_args,
                )
            )
            if len(prod_fn.return_types) == 1:
                ret_key = _extract_qualified_struct_name(
                    prod_fn.return_types[0],
                    default_module=prod_fn.module_name,
                    struct_module_map=prod_smap,
                )
                produced_map[ret_key] = PtbArgument("result", prod_cmd_idx)
            else:
                for r_idx, rtype in enumerate(prod_fn.return_types):
                    ret_key = _extract_qualified_struct_name(
                        rtype,
                        default_module=prod_fn.module_name,
                        struct_module_map=prod_smap,
                    )
                    produced_map[ret_key] = PtbArgument("nested_result", prod_cmd_idx, r_idx)
            multistep_flow = {
                "producer": prod_fn.format_signature(),
                "consumer": resolved_fn.format_signature(),
                "producer_command_index": prod_cmd_idx,
                "producer_package_id": prod_pkg,
                "producer_package_resolution_source": prod_pkg_source,
                "producer_signature_source": producer_signature_source,
                "same_package_family": same_package_linkage,
                "threaded_type": needed_param.type_str,
                "threaded_arg": (
                    f"NestedResult({prod_cmd_idx}, {sub_idx})"
                    if sub_idx is not None
                    else f"Result({prod_cmd_idx})"
                ),
            }

    consumer_type_map = dict(zip(resolved_fn.type_params, consumer_type_args))
    def _build_consumer_args() -> tuple[PtbArgument, ...]:
        return tuple(
            _synthesize_arg_for_param(
                p,
                builder=builder,
                resolved_objects=resolved_objects,
                witness_bytes=witness_bytes,
                patched_control=patched_control,
                produced_by_cmd0=produced_map,
                hydrated_shared_objects=hydrated_shared_objects,
                owner_module=resolved_fn.module_name,
                owner_function=resolved_fn.function_name,
                struct_module_map=consumer_smap,
                commands=commands,
                type_param_map=consumer_type_map,
                preferred_package_id=defining_pkg_id,
                param_index=p_idx,
                missing_onchain_objects=missing_onchain_objects,
                grpc_client=grpc_client,
                object_cache=package_object_cache,
            )
            for p_idx, p in enumerate(resolved_fn.explicit_ptb_params)
        )

    consumer_args = _build_consumer_args()
    commands.append(
        MoveCallCommand(
            package_id=pkg_id,
            module=resolved_fn.module_name,
            function=resolved_fn.function_name,
            type_arguments=consumer_type_args,
            arguments=consumer_args,
        )
    )
    target_command_index = len(commands) - 1
    repay_link: tuple[MoveCallCommand, dict[str, Any]] | None = None
    if producer_fn_used is not None and producer_command_index is not None:
        repay_link = _build_flash_loan_repay_command(
            pkg_id=pkg_id,
            object_package_id=defining_pkg_id,
            producer_fn=producer_fn_used,
            producer_command_index=producer_command_index,
            producer_type_map=producer_type_map,
            target_fn=resolved_fn,
            target_command_index=target_command_index,
            target_type_map=consumer_type_map,
            abi_index=abi_index,
            builder=builder,
            commands=commands,
            resolved_objects=resolved_objects,
            witness_bytes=witness_bytes,
            patched_control=patched_control,
            hydrated_shared_objects=hydrated_shared_objects,
            missing_onchain_objects=missing_onchain_objects,
            grpc_client=grpc_client,
            package_object_cache=package_object_cache,
        )
        if repay_link is not None:
            repay_command, repay_meta = repay_link
            commands.append(repay_command)
            if multistep_flow is not None:
                multistep_flow.update(repay_meta)
                multistep_flow["repay_command_index"] = len(commands) - 1
    if (
        flash_coin_producer
        and producer_fn_used is not None
        and repay_link is None
    ):
        # The flash producer was only an opportunistic alternative to the normal
        # Coin<T> path. Without a complete repay chain none of its inputs,
        # commands, missing-object diagnostics or hot-potato returns may leak
        # into the final PTB; rebuild the legacy SplitCoins consumer atomically.
        # Retain diagnostics for the discarded speculative attempt, but never
        # confuse them with unconsumed results in the actual Coin fallback PTB.
        for return_index, return_type in enumerate(producer_fn_used.return_types):
            specialized_type = _substitute_type_params(return_type, producer_type_map)
            if not _return_type_is_hot_potato(specialized_type):
                continue
            abilities = _return_type_abilities(
                producer_fn_used, specialized_type, abi_index
            )
            if _return_type_has_drop(specialized_type, abilities):
                continue
            discarded_flash_diagnostics.append(
                {
                    "reason": "discarded_unconsumed_non_drop_return",
                    "function": (
                        f"{producer_fn_used.module_name}::"
                        f"{producer_fn_used.function_name}"
                    ),
                    "command_index": producer_command_index,
                    "return_index": return_index,
                    "return_type": specialized_type,
                    "struct_name": _extract_struct_base_name(specialized_type),
                    "abilities": sorted(abilities) if abilities is not None else None,
                    "transferable": False,
                    "discarded_producer": True,
                }
            )
        builder.restore(producer_builder_snapshot)
        commands[:] = producer_commands_snapshot
        missing_onchain_objects[:] = producer_missing_snapshot
        tx_ctx_stripped = producer_tx_ctx_snapshot
        produced_map.clear()
        producer_command_index = None
        producer_fn_used = None
        producer_type_map = {}
        multistep_flow = None
        flash_loan_fallback_reason = "repay_chain_unresolved"
        consumer_args = _build_consumer_args()
        commands.append(
            MoveCallCommand(
                package_id=pkg_id,
                module=resolved_fn.module_name,
                function=resolved_fn.function_name,
                type_arguments=consumer_type_args,
                arguments=consumer_args,
            )
        )
        target_command_index = len(commands) - 1
    if multistep_flow is not None:
        multistep_flow["consumer_command_index"] = target_command_index
        multistep_flow["consumer_package_id"] = pkg_id
        validate_ptb_command_linkage(
            commands, builder.inputs, multistep_flow=multistep_flow
        )

    template = (
        f"abi_multistep_{resolved_fn.module_name}_{resolved_fn.function_name}"
        if len(commands) >= 2
        else f"abi_single_{resolved_fn.module_name}_{resolved_fn.function_name}"
    )
    specialized_return_fn = replace(
        resolved_fn,
        return_types=tuple(
            _substitute_type_params(return_type, consumer_type_map)
            for return_type in resolved_fn.return_types
        ),
    )
    unconsumed_non_drop_return: list[dict[str, Any]] = []
    if producer_fn_used is not None and producer_command_index is not None:
        specialized_producer_fn = replace(
            producer_fn_used,
            return_types=tuple(
                _substitute_type_params(return_type, producer_type_map)
                for return_type in producer_fn_used.return_types
            ),
        )
        unconsumed_non_drop_return.extend(
            _handle_unconsumed_non_drop_returns(
                inputs=builder.inputs,
                commands=commands,
                command_index=producer_command_index,
                fn=specialized_producer_fn,
                abi_index=abi_index,
                sender=sender,
            )
        )
    unconsumed_non_drop_return.extend(_handle_unconsumed_non_drop_returns(
        inputs=builder.inputs,
        commands=commands,
        command_index=target_command_index,
        fn=specialized_return_fn,
        abi_index=abi_index,
        sender=sender,
    ))

    plan_meta = {
        "abi_matched": True,
        "resolved_move_signature": resolved_fn.format_signature(),
        "consumer_signature_source": consumer_signature_source,
        "remapped_from_non_public": remapped_from,
        "tx_context_stripped_count": tx_ctx_stripped,
        "multistep_flow": multistep_flow,
        "missing_onchain_object_for_param": missing_onchain_objects,
        "unconsumed_non_drop_return": unconsumed_non_drop_return,
        "discarded_flash_loan_diagnostics": discarded_flash_diagnostics,
        "flash_loan_fallback_reason": flash_loan_fallback_reason,
        "command_count": len(commands),
        "template": template,
    }
    return builder.inputs, commands, plan_meta


def _build_builtin_multistep_fallback(
    candidate: E2Candidate,
    *,
    pkg_id: str,
    object_package_id: str | None = None,
    resolved_objects: Mapping[str, Mapping[str, Any]],
    witness_bytes: bytes,
    patched_control: bool,
    hydrated_shared_objects: Sequence[Mapping[str, Any]] = (),
) -> tuple[list[CallArg], list[MoveCallCommand], dict[str, Any]]:
    """Deterministic fallback templates when Move sources are absent locally, preserving 2-step PTB & TxContext stripping."""
    defining_pkg_id = object_package_id or pkg_id
    clock_ver = _shared_ver(resolved_objects, "clock_0x6")
    pyth_state_ver = _shared_ver(resolved_objects, "pyth_state")
    pyth_sui_ver = _shared_ver(resolved_objects, "pyth_sui_usd")
    cetus_cfg_ver = _shared_ver(resolved_objects, "cetus_global_config")
    key = f"{candidate.target_protocol}::{candidate.target_module}::{candidate.target_function}".lower()
    builder = _PtbInputBuilder()

    target_module_l = candidate.target_module.strip().lower()
    target_function_l = candidate.target_function.strip().lower()
    if target_module_l == "pool" and target_function_l in {
        "flash_swap",
        "repay_flash_swap",
    }:
        # 2-step Cetus flash_swap -> repay_flash_swap using NestedResult(0, 0..2).
        # Never route unrelated Cetus modules (acl/config/clock_ms) into this template.
        missing_onchain_objects: list[dict[str, Any]] = []
        pool_object = _find_cetus_pool_shared_object(
            resolved_objects,
            hydrated_shared_objects,
            type_arguments=(
                "0x2::sui::SUI",
                "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC",
            ),
            preferred_package_id=defining_pkg_id,
        )
        if pool_object is None:
            missing_onchain_objects.append(
                {
                    "reason": "missing_onchain_object_for_param",
                    "function": "pool::flash_swap",
                    "param_index": 1,
                    "param_name": "pool",
                    "param_type": "&mut Pool<A, B>",
                    "is_mut_ref": True,
                    "struct_name": "Pool",
                    "proven_missing": _object_explicitly_missing(
                        resolved_objects,
                        "&mut Pool<A, B>",
                        preferred_module="pool",
                        preferred_package_id=defining_pkg_id,
                    ),
                }
            )
            # Structural sentinel only: preflight rejects the missing object before
            # either transaction can reach SimulateTransaction.
            pool_arg = builder.add_shared("0x0", 1, mutable=True)
        else:
            pool_arg = builder.add_shared(pool_object[0], pool_object[1], mutable=True)
        cfg_arg = builder.add_shared(CETUS_GLOBAL_CONFIG_OBJECT_ID, cetus_cfg_ver, mutable=False)
        clk_arg = builder.add_shared(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False)
        a2b_arg = builder.add_pure(b"\x01")
        by_amt_arg = builder.add_pure(b"\x01")
        amt_arg = builder.add_pure(
            struct.pack("<Q", 0 if patched_control else max(1, int.from_bytes((_witness_raw_bytes(witness_bytes) + b"\x00" * 8)[:8], "little") % 1000))
        )
        sqrt_arg = builder.add_pure((b"\x01" + b"\x00" * 15))
        targs = (
            "0x2::sui::SUI",
            "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC",
        )
        cmd0 = MoveCallCommand(
            package_id=pkg_id,
            module="pool",
            function="flash_swap",
            type_arguments=targs,
            arguments=(cfg_arg, pool_arg, a2b_arg, by_amt_arg, amt_arg, sqrt_arg, clk_arg),
        )
        cmd1 = MoveCallCommand(
            package_id=pkg_id,
            module="pool",
            function="repay_flash_swap",
            type_arguments=targs,
            arguments=(
                cfg_arg,
                pool_arg,
                PtbArgument("nested_result", 0, 0),
                PtbArgument("nested_result", 0, 1),
                PtbArgument("nested_result", 0, 2),
            ),
        )
        return builder.inputs, [cmd0, cmd1], {
            "abi_matched": False,
            "resolved_move_signature": "public fun pool::flash_swap -> public fun pool::repay_flash_swap",
            "remapped_from_non_public": None,
            "tx_context_stripped_count": 0,
            "multistep_flow": {
                "producer": "pool::flash_swap",
                "consumer": "pool::repay_flash_swap",
                "threaded_arg": "NestedResult(0, 0..2)",
            },
            "missing_onchain_object_for_param": missing_onchain_objects,
            "command_count": 2,
            "template": "cetus_multistep_flash_swap_repay",
        }

    if "pyth" in key and "update_single_price_feed" in key:
        state_arg = builder.add_shared(PYTH_STATE_OBJECT_ID, pyth_state_ver, mutable=False)
        info_arg = builder.add_shared(PYTH_SUI_USD_PRICE_INFO_OBJECT_ID, pyth_sui_ver, mutable=True)
        clk_arg = builder.add_shared(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False)
        vaas_arg = builder.add_pure(b"\x00")
        cmd0 = MoveCallCommand(
            package_id=pkg_id,
            module="pyth",
            function="create_price_infos_hot_potato",
            type_arguments=(),
            arguments=(state_arg, vaas_arg, clk_arg),
        )
        cmd1 = MoveCallCommand(
            package_id=pkg_id,
            module="pyth",
            function="update_single_price_feed",
            type_arguments=(),
            arguments=(state_arg, PtbArgument("result", 0), info_arg, PtbArgument("gas_coin"), clk_arg),
        )
        return builder.inputs, [cmd0, cmd1], {
            "abi_matched": False,
            "resolved_move_signature": "public fun pyth::create_price_infos_hot_potato -> public fun pyth::update_single_price_feed",
            "remapped_from_non_public": None,
            "tx_context_stripped_count": 0,
            "multistep_flow": {
                "producer": "pyth::create_price_infos_hot_potato",
                "consumer": "pyth::update_single_price_feed",
                "threaded_arg": "Result(0)",
            },
            "command_count": 2,
            "template": "pyth_multistep_hot_potato_update",
        }

    if "pyth" in key and ("create_price_feeds" in key or "new_price_info_object" in key):
        # ctx: &mut TxContext stripped (3 explicit args: pyth_state, verified_vaas, clock)
        state_arg = builder.add_shared(PYTH_STATE_OBJECT_ID, pyth_state_ver, mutable=True)
        vaas_arg = builder.add_pure(b"\x00")
        clk_arg = builder.add_shared(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False)
        cmd0 = MoveCallCommand(
            package_id=pkg_id,
            module="pyth",
            function="create_price_feeds",
            type_arguments=(),
            arguments=(state_arg, vaas_arg, clk_arg),
        )
        return builder.inputs, [cmd0], {
            "abi_matched": False,
            "resolved_move_signature": "public fun pyth::create_price_feeds(pyth_state: &mut PythState, verified_vaas: vector<VAA>, clock: &Clock, ctx: &mut TxContext)",
            "remapped_from_non_public": (
                "public(friend) fun price_info::new_price_info_object"
                if "new_price_info_object" in key
                else None
            ),
            "tx_context_stripped_count": 1,
            "multistep_flow": None,
            "command_count": 1,
            "template": "pyth_create_price_feeds_txctx_stripped",
        }

    if "switchboard" in key and "assert_price_not_stale" in key:
        clk_arg = builder.add_shared(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False)
        wit_arg = builder.add_pure(struct.pack("<Q", 0) if patched_control else (_witness_raw_bytes(witness_bytes) + b"\x00" * 8)[:8])
        cmd0 = MoveCallCommand(
            package_id=pkg_id,
            module="rule",
            function="set_price",
            type_arguments=("0x2::sui::SUI",),
            arguments=(wit_arg, clk_arg),
        )
        return builder.inputs, [cmd0], {
            "abi_matched": False,
            "resolved_move_signature": "public fun rule::set_price<CoinType>(...) [caller of private assert_price_not_stale]",
            "remapped_from_non_public": "fun rule::assert_price_not_stale(updated_time: u64, clock: &Clock)",
            "tx_context_stripped_count": 0,
            "multistep_flow": None,
            "command_count": 1,
            "template": "switchboard_rule_set_price_public_caller",
        }

    if "supra" in key and "set_price" in key:
        clk_arg = builder.add_shared(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False)
        wit_arg = builder.add_pure(struct.pack("<Q", 1) if patched_control else (_witness_raw_bytes(witness_bytes) + b"\x00" * 8)[:8])
        cmd0 = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "rule",
            function=candidate.target_function or "set_price",
            type_arguments=("0x2::sui::SUI",),
            arguments=(clk_arg, wit_arg),
        )
        return builder.inputs, [cmd0], {
            "abi_matched": False,
            "resolved_move_signature": "public fun rule::set_price<CoinType>(...)",
            "remapped_from_non_public": None,
            "tx_context_stripped_count": 0,
            "multistep_flow": None,
            "command_count": 1,
            "template": "supra_rule_set_price",
        }

    clk_arg = builder.add_shared(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False)
    args_list: list[PtbArgument] = [clk_arg]
    if not patched_control:
        args_list.append(builder.add_pure((_witness_raw_bytes(witness_bytes) + b"\x00" * 8)[:32]))
    cmd0 = MoveCallCommand(
        package_id=pkg_id,
        module=candidate.target_module,
        function=candidate.target_function,
        type_arguments=(),
        arguments=tuple(args_list),
    )
    return builder.inputs, [cmd0], {
        "abi_matched": False,
        "resolved_move_signature": f"fun {candidate.target_module}::{candidate.target_function}(...)",
        "remapped_from_non_public": None,
        "tx_context_stripped_count": 0,
        "multistep_flow": None,
        "command_count": 1,
        "template": "generic_move_call",
    }


def _build_control_object_view(
    resolved_objects: Mapping[str, Mapping[str, Any]],
    hydrated_shared_objects: Sequence[Mapping[str, Any]],
    package_object_cache: Mapping[str, Mapping[str, Any]] | None,
    patched_grpc_client: LocalParallaxGrpcClient | None,
    control_pkg_id: str = "",
    *,
    control_cache: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], list[Mapping[str, Any]]]:
    """Resolve control metadata once per run, failing before PTB serialization on bad reads."""
    if patched_grpc_client is None:
        return (
            dict(resolved_objects),
            dict(package_object_cache or {}) if control_cache is None else control_cache,
            list(hydrated_shared_objects),
        )
    control_resolved: dict[str, dict[str, Any]] = {}
    cache = control_cache if control_cache is not None else {}
    probe_ids = default_onchain_probe_ids()

    def _read(norm_oid: str, original: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if norm_oid in cache:
            return cache[norm_oid]
        live = patched_grpc_client.get_object(norm_oid)
        if not live.get("found"):
            # Never replace valid original metadata with a fabricated version=1.
            if original is None or original.get("found", True):
                raise ValueError("CONTROL_OBJECT_READ_FAILED:" + norm_oid)
            live = dict(original)
        cache[norm_oid] = live
        return live

    for label, original in resolved_objects.items():
        oid = str(original.get("object_id") or probe_ids.get(label) or "")
        if _is_valid_sui_hex(oid):
            norm_oid = "0x" + decode_sui_address_32(oid).hex()
            control_resolved[label] = _read(norm_oid, original)
        else:
            control_resolved[label] = dict(original)
    if _is_valid_sui_hex(control_pkg_id):
        norm_pkg = "0x" + decode_sui_address_32(control_pkg_id).hex()
        _read(norm_pkg)
    # Hydrated objects are refreshed lazily only when an argument actually uses
    # them; unused registry entries must not block the whole verification run.
    return control_resolved, cache, list(hydrated_shared_objects)


def _resolve_upgrade_package_for_control(
    upgrade_cap_id: str,
    patched_grpc_client: LocalParallaxGrpcClient | None,
    control_cache: dict[str, dict[str, Any]],
) -> str:
    """Resolve an UpgradeCap once per run and fail before either PTB is serialized."""
    if patched_grpc_client is None or not _is_valid_sui_hex(upgrade_cap_id):
        raise ValueError("CONTROL_UPGRADE_CAP_READ_FAILED:" + str(upgrade_cap_id))
    norm_cap = "0x" + decode_sui_address_32(upgrade_cap_id).hex()
    cap_obj = control_cache.get(norm_cap)
    if cap_obj is None:
        cap_obj = patched_grpc_client.get_object(norm_cap)
    binding = _decode_upgrade_cap_binding(cap_obj, norm_cap)
    if not binding.get("valid") or not binding.get("package_id"):
        # A transient NOT_FOUND/TIMEOUT must not poison later candidates.
        control_cache.pop(norm_cap, None)
        raise ValueError("CONTROL_UPGRADE_CAP_READ_FAILED:" + norm_cap)
    control_cache[norm_cap] = cap_obj
    return str(binding["package_id"])


class ControlObjectReferenceError(ValueError):
    """The control PTB would reference metadata from the wrong fork."""


def _validate_control_object_references(
    inputs: Sequence[Any],
    patched_grpc_client: LocalParallaxGrpcClient | None,
    *,
    strict: bool,
    object_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Bind every control object reference to the fork that will simulate it."""
    if patched_grpc_client is None:
        return {"ok": True, "checked_count": 0, "skipped_count": 0, "mode": "offline"}
    cache = object_cache if object_cache is not None else {}
    required = bool(strict or isinstance(patched_grpc_client, LocalParallaxGrpcClient))
    checked = 0
    skipped = 0
    for arg in inputs:
        is_owned = isinstance(arg, CallArgImmOrOwnedObject)
        is_shared = isinstance(arg, CallArgSharedObject)
        if not (is_owned or is_shared):
            continue
        norm_oid = "0x" + decode_sui_address_32(arg.object_id).hex()
        if _is_zero_sui_address(norm_oid):
            raise ControlObjectReferenceError(
                "CONTROL_MISSING_ONCHAIN_OBJECT_FOR_PARAM:" + norm_oid
            )
        live = cache.get(norm_oid)
        if live is None:
            live = patched_grpc_client.get_object(norm_oid)
            if live.get("found"):
                cache[norm_oid] = live
        if not live.get("found"):
            if required:
                raise ControlObjectReferenceError("CONTROL_OBJECT_READ_FAILED:" + norm_oid)
            skipped += 1
            continue
        if is_owned:
            live_version = live.get("version")
            live_digest = str(live.get("digest") or "")
            if live_version is None or not live_digest:
                if required:
                    raise ControlObjectReferenceError("CONTROL_OBJECT_METADATA_MISMATCH:" + norm_oid)
                skipped += 1
                continue
            if int(live_version) != int(arg.version) or live_digest != str(arg.digest_b58):
                raise ControlObjectReferenceError("CONTROL_OBJECT_METADATA_MISMATCH:" + norm_oid)
        else:
            live_initial = int(live.get("initial_shared_version") or 0)
            if live_initial <= 0:
                if required:
                    raise ControlObjectReferenceError("CONTROL_OBJECT_METADATA_MISMATCH:" + norm_oid)
                skipped += 1
                continue
            if live_initial != int(arg.initial_shared_version):
                raise ControlObjectReferenceError("CONTROL_OBJECT_METADATA_MISMATCH:" + norm_oid)
        checked += 1
    return {"ok": True, "checked_count": checked, "skipped_count": skipped, "mode": "live"}


def build_candidate_and_control_ptbs(
    candidate: E2Candidate,
    *,
    resolved_objects: Mapping[str, Mapping[str, Any]],
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    abi_index: MoveAbiIndex | None = None,
    grpc_client: LocalParallaxGrpcClient | None = None,
    package_object_cache: dict[str, dict[str, Any]] | None = None,
    hydrated_shared_objects: Sequence[Mapping[str, Any]] = (),
    patched_pkg_id: str | None = None,
    upgrade_cap_id: str | None = None,
    patched_grpc_client: LocalParallaxGrpcClient | None = None,
    control_object_view: tuple[
        dict[str, dict[str, Any]],
        dict[str, dict[str, Any]],
        list[Mapping[str, Any]],
    ] | None = None,
    control_reference_cache: dict[str, dict[str, Any]] | None = None,
) -> tuple[bytes, bytes, dict[str, Any]]:
    """Build (candidate_tx_bcs, patched_control_tx_bcs, build_meta) with ABI & Multi-Step PTB support."""
    abi_fn = (
        abi_index.find_function(
            candidate.target_protocol, candidate.target_module, candidate.target_function
        )
        if abi_index is not None
        else None
    )
    effective_fn = abi_fn
    if abi_fn is not None and not abi_fn.is_callable_from_ptb and abi_index is not None:
        pub_caller = abi_index.find_public_caller_for(abi_fn)
        if pub_caller is not None:
            effective_fn = pub_caller

    pkg_id, pkg_source = resolve_onchain_package_id(
        candidate,
        abi_index=abi_index,
        abi_fn=effective_fn,
        grpc_client=grpc_client,
        object_cache=package_object_cache,
        target_module=effective_fn.module_name if effective_fn is not None else candidate.target_module,
        target_function=(
            effective_fn.function_name if effective_fn is not None else candidate.target_function
        ),
    )
    control_pkg_id = pkg_id
    control_cache_for_cap = control_object_view[1] if control_object_view is not None else {}
    if patched_pkg_id:
        if not _is_valid_sui_hex(patched_pkg_id):
            raise ValueError("INVALID_PATCHED_PACKAGE_ID")
        control_pkg_id = "0x" + decode_sui_address_32(patched_pkg_id).hex()
    elif upgrade_cap_id:
        control_pkg_id = _resolve_upgrade_package_for_control(
            upgrade_cap_id,
            patched_grpc_client,
            control_cache_for_cap,
        )

    try:
        witness_hex = str(candidate.witness_bcs_hex or "").strip()
        if witness_hex.lower().startswith("0x"):
            witness_hex = witness_hex[2:]
        raw_witness = bytes.fromhex(witness_hex) if witness_hex else None
    except ValueError as exc:
        raise WitnessValidationError("INVALID_WITNESS_ENCODING: witness_bcs_hex is not valid hex") from exc
    witness_bytes = prepare_ptb_witness(raw_witness)
    upgrade_control = bool(patched_pkg_id or upgrade_cap_id)
    if not upgrade_control:
        # Legacy Same-ID behavior: use the original client and metadata.
        control_grpc_client = grpc_client
        control_resolved_objects = dict(resolved_objects)
        control_package_object_cache = package_object_cache
        control_hydrated_shared_objects = hydrated_shared_objects
    else:
        control_grpc_client = patched_grpc_client or grpc_client
        if control_object_view is None:
            control_object_view = _build_control_object_view(
                resolved_objects,
                hydrated_shared_objects,
                package_object_cache,
                patched_grpc_client,
                control_pkg_id,
                control_cache=control_cache_for_cap,
            )
        elif patched_grpc_client is not None and _is_valid_sui_hex(control_pkg_id):
            # Add only the candidate-specific package to the run-wide cache.
            _build_control_object_view(
                {},
                (),
                control_object_view[1],
                patched_grpc_client,
                control_pkg_id,
                control_cache=control_object_view[1],
            )
        (
            control_resolved_objects,
            control_package_object_cache,
            control_hydrated_shared_objects,
        ) = control_object_view

    if abi_fn is not None and abi_index is not None:
        cand_inputs, cand_cmds, cand_plan = _build_abi_guided_commands(
            pkg_id=pkg_id,
            target_fn=abi_fn,
            abi_index=abi_index,
            resolved_objects=resolved_objects,
            witness_bytes=witness_bytes,
            patched_control=False,
            hydrated_shared_objects=hydrated_shared_objects,
            grpc_client=grpc_client,
            package_object_cache=package_object_cache,
            sender=sender,
        )
        ctrl_inputs, ctrl_cmds, ctrl_plan = _build_abi_guided_commands(
            pkg_id=control_pkg_id,
            object_package_id=pkg_id,
            target_fn=abi_fn,
            abi_index=abi_index,
            resolved_objects=control_resolved_objects,
            witness_bytes=witness_bytes,
            patched_control=True,
            hydrated_shared_objects=control_hydrated_shared_objects,
            grpc_client=control_grpc_client,
            package_object_cache=control_package_object_cache,
            sender=sender,
        )
    else:
        cand_inputs, cand_cmds, cand_plan = _build_builtin_multistep_fallback(
            candidate,
            pkg_id=pkg_id,
            resolved_objects=resolved_objects,
            witness_bytes=witness_bytes,
            patched_control=False,
            hydrated_shared_objects=hydrated_shared_objects,
        )
        ctrl_inputs, ctrl_cmds, ctrl_plan = _build_builtin_multistep_fallback(
            candidate,
            pkg_id=control_pkg_id,
            object_package_id=pkg_id,
            resolved_objects=control_resolved_objects,
            witness_bytes=witness_bytes,
            patched_control=True,
            hydrated_shared_objects=control_hydrated_shared_objects,
        )

    control_reference_check = _validate_control_object_references(
        ctrl_inputs,
        patched_grpc_client,
        strict=upgrade_control,
        object_cache=(
            control_package_object_cache
            if upgrade_control
            else control_reference_cache
        ),
    )
    cand_bcs = build_unsigned_transaction_data_v1(
        inputs=cand_inputs, commands=cand_cmds, sender=sender
    )
    ctrl_bcs = build_unsigned_transaction_data_v1(
        inputs=ctrl_inputs, commands=ctrl_cmds, sender=sender
    )
    meta = {
        "template": cand_plan["template"],
        "resolved_package_id": pkg_id,
        "published_package_id": pkg_id,
        "patched_control_package_id": control_pkg_id,
        "patched_control_package_ids": [
            getattr(command, "package_id", None) for command in ctrl_cmds
        ],
        "package_resolution_source": pkg_source,
        "abi_matched": cand_plan["abi_matched"],
        "resolved_move_signature": cand_plan["resolved_move_signature"],
        "remapped_from_non_public": cand_plan["remapped_from_non_public"],
        "tx_context_stripped_count": cand_plan["tx_context_stripped_count"],
        "multistep_flow": cand_plan["multistep_flow"],
        "missing_onchain_object_for_param": cand_plan.get("missing_onchain_object_for_param", []),
        "control_missing_onchain_object_for_param": ctrl_plan.get("missing_onchain_object_for_param", []),
        "control_unconsumed_non_drop_return": ctrl_plan.get("unconsumed_non_drop_return", []),
        "control_multistep_flow": ctrl_plan.get("multistep_flow"),
        "control_commands": [c.to_debug_dict(i) for i, c in enumerate(ctrl_cmds)],
        "control_object_reference_check": control_reference_check,
        "unconsumed_non_drop_return": cand_plan.get("unconsumed_non_drop_return", []),
        "command_count": len(cand_cmds),
        "commands": [c.to_debug_dict(i) for i, c in enumerate(cand_cmds)],
        "call_args": [
            {"index": i, "formatted": arg.describe()} for i, arg in enumerate(cand_inputs)
        ],
        "candidate_bcs_len": len(cand_bcs),
        "candidate_bcs_sha256": hashlib.sha256(cand_bcs).hexdigest(),
        "patched_control_bcs_len": len(ctrl_bcs),
        "patched_control_bcs_sha256": hashlib.sha256(ctrl_bcs).hexdigest(),
        "witness_source": witness_bytes.source,
        "witness_canonical_sha256": hashlib.sha256(witness_bytes.raw_bytes).hexdigest(),
        "witness_typed_values": [
            {
                "name": item.name,
                "move_type": item.move_type,
                "value": str(item.value),
                "width": item.width,
            }
            for item in witness_bytes.values
        ],
    }
    return cand_bcs, ctrl_bcs, meta


def build_debug_trace_entry(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Extract structured --debug diagnostic payload for a single simulated candidate."""
    ptb_build = receipt.get("ptb_build", {})
    return {
        "target": receipt.get("target", ""),
        "resolved_move_signature": ptb_build.get("resolved_move_signature", ""),
        "remapped_from_non_public": ptb_build.get("remapped_from_non_public"),
        "published_package_id": ptb_build.get("published_package_id", ""),
        "package_resolution_source": ptb_build.get("package_resolution_source", ""),
        "tx_context_stripped_count": ptb_build.get("tx_context_stripped_count", 0),
        "missing_onchain_object_for_param": ptb_build.get("missing_onchain_object_for_param", []),
        "unconsumed_non_drop_return": ptb_build.get("unconsumed_non_drop_return", []),
        "commands": ptb_build.get("commands", []),
        "call_args": ptb_build.get("call_args", []),
        "execution_status": receipt.get("execution_status"),
        "abort_code": receipt.get("abort_code"),
        "error_description": receipt.get("error_description"),
        "gas_used_mist": receipt.get("gas_used_mist", 0),
    }


def format_debug_receipt(receipt: Mapping[str, Any]) -> str:
    """Format a single receipt's --debug diagnostics cleanly for stderr inspection."""
    dbg = build_debug_trace_entry(receipt)
    lines = [
        f"[DEBUG] target={dbg['target']}",
        f"  resolved_move_signature: {dbg['resolved_move_signature']}",
        f"  published_package_id: {dbg['published_package_id']} ({dbg['package_resolution_source']})",
        f"  tx_context_stripped_count: {dbg['tx_context_stripped_count']}",
    ]
    if dbg["remapped_from_non_public"]:
        lines.append(f"  remapped_from_non_public: {dbg['remapped_from_non_public']}")
    for missing in dbg.get("missing_onchain_object_for_param", []):
        lines.append(
            f"  missing_onchain_object_for_param: param[{missing.get('param_index')}] "
            f"{missing.get('param_name')} ({missing.get('param_type')})"
        )
    for unconsumed in dbg.get("unconsumed_non_drop_return", []):
        lines.append(
            f"  unconsumed_non_drop_return: cmd[{unconsumed.get('command_index')}] "
            f"return[{unconsumed.get('return_index')}] ({unconsumed.get('return_type')})"
        )
    for arg in dbg["call_args"]:
        lines.append(f"  input[{arg['index']}]: {arg['formatted']}")
    for cmd in dbg["commands"]:
        if cmd.get("kind") == "SplitCoins":
            cargs = ", ".join(cmd["arguments"])
            lines.append(f"  {cmd['label']}: SplitCoins({cargs})")
        elif cmd.get("kind") == "TransferObjects":
            cargs = ", ".join(cmd["arguments"])
            lines.append(f"  {cmd['label']}: TransferObjects({cargs})")
        else:
            targs = f"<{', '.join(cmd['type_arguments'])}>" if cmd["type_arguments"] else ""
            cargs = ", ".join(cmd["arguments"])
            lines.append(
                f"  {cmd['label']}: {cmd['package_id']}::{cmd['module']}::{cmd['function']}{targs}({cargs})"
            )
    lines.append(
        f"  result: execution_status={dbg['execution_status']} "
        f"abort_code={dbg['abort_code']} gas_used_mist={dbg['gas_used_mist']}"
    )
    if dbg["error_description"]:
        lines.append(f"  error_description: {dbg['error_description']}")
    return "\n".join(lines)


def _extract_mutation_count(sim: Mapping[str, Any]) -> int:
    """Safely extract count of mutated objects from simulation result."""
    mut = sim.get("mutated_objects")
    if mut is None:
        mut = sim.get("mutated")
    if mut is None:
        mut = sim.get("mutated_objects_count")
    if isinstance(mut, (list, tuple, set)):
        return len(mut)
    if isinstance(mut, int):
        return max(0, mut)
    return 0


# ---------------------------------------------------------------------------
# End-to-End Verification Runner
# ---------------------------------------------------------------------------


def default_onchain_probe_ids() -> dict[str, str]:
    """Return verified live checkpoint 341905794 object/package IDs (excluding stale/missing rule IDs)."""
    return {
        "clock_0x6": SUI_CLOCK_OBJECT_ID,
        "sui_system_0x5": SUI_SYSTEM_STATE_OBJECT_ID,
        "pyth_package": PYTH_PACKAGE_ID,
        "pyth_published_package": PYTH_PUBLISHED_PACKAGE_ID,
        "pyth_state": PYTH_STATE_OBJECT_ID,
        "pyth_sui_usd": PYTH_SUI_USD_PRICE_INFO_OBJECT_ID,
        "scallop_protocol_pkg": SCALLOP_PROTOCOL_PACKAGE_ID,
        "scallop_x_oracle_pkg": SCALLOP_X_ORACLE_PACKAGE_ID,
        "cetus_global_config": CETUS_GLOBAL_CONFIG_OBJECT_ID,
    }


def validate_candidate_ptb_preflight(
    candidate: E2Candidate,
    *,
    abi_fn: MoveFunctionAbi | None,
    resolved_pkg_id: str,
    pkg_source: str,
    build_meta: Mapping[str, Any],
    grpc_client: LocalParallaxGrpcClient | None = None,
    object_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Preflight check before SimulateTransaction so FunctionNotFound & InvalidUsageOfPureArg skip cleanly."""
    if pkg_source.endswith("_bytecode_mismatch") and build_meta.get("abi_matched", True):
        return {
            "ok": False,
            "skip_reason": "FUNCTION_NOT_FOUND_IN_PACKAGE_BYTECODE",
            "detail": f"{candidate.target_module}::{candidate.target_function} not found in {resolved_pkg_id}",
        }
    if pkg_source.endswith("_not_a_package"):
        return {
            "ok": False,
            "skip_reason": "RESOLVED_OBJECT_IS_NOT_PACKAGE",
            "detail": f"GetObject readback for {resolved_pkg_id} is a shared/owned object, not a Move package",
        }
    unconsumed = build_meta.get("unconsumed_non_drop_return") or []
    if isinstance(unconsumed, Mapping):
        unconsumed = [unconsumed]
    if unconsumed:
        first = unconsumed[0]
        return {
            "ok": False,
            "skip_reason": "UNCONSUMED_NON_DROP_RETURN",
            "detail": (
                f"{len(unconsumed)} unconsumed non-drop return value(s); "
                f"first={first.get('return_type', 'unknown')} at "
                f"command {first.get('command_index', '?')}"
            ),
        }
    if (
        grpc_client is not None
        and resolved_pkg_id.strip()
        and not build_meta.get("remapped_from_non_public")
        and not pkg_source.endswith("_bytecode_verified")
    ):
        target_module = abi_fn.module_name if abi_fn is not None else candidate.target_module
        target_function = (
            abi_fn.function_name if abi_fn is not None else candidate.target_function
        )
        cache = object_cache if object_cache is not None else {}
        cache_key = resolved_pkg_id.strip()
        try:
            if cache_key not in cache:
                cache[cache_key] = grpc_client.get_object(cache_key)
            package_obj = cache[cache_key]
            bytecode_match = (
                package_bytecode_contains_module_and_fn(
                    package_obj, target_module, target_function
                )
                if package_obj.get("found")
                else None
            )
        except Exception:
            # Transport/readback uncertainty is not proof that the function is absent.
            bytecode_match = None
        if bytecode_match is False:
            return {
                "ok": False,
                "skip_reason": "FUNCTION_NOT_FOUND_IN_PACKAGE_BYTECODE",
                "detail": f"{target_module}::{target_function} not found in {resolved_pkg_id}",
            }
    missing_objs = build_meta.get("missing_onchain_object_for_param") or []
    unresolved_obj_refs = [
        m for m in missing_objs
        if bool(m.get("proven_missing", True))
        and (
            bool(m.get("is_mut_ref"))
            or "::" in str(m.get("param_type", ""))
            or any(
                tok in str(m.get("struct_name", "")).lower()
                for tok in ("cap", "admin", "witness", "pool", "market", "version", "obligation", "vault", "priceinfo")
            )
        )
    ]
    if unresolved_obj_refs:
        return {
            "ok": False,
            "skip_reason": "MISSING_ONCHAIN_OBJECT_FOR_PARAM",
            "detail": f"missing {len(unresolved_obj_refs)} required on-chain object/capability parameter(s)",
        }
    if abi_fn is not None and not abi_fn.is_callable_from_ptb and not build_meta.get("remapped_from_non_public"):
        return {
            "ok": False,
            "skip_reason": "NON_CALLABLE_VISIBILITY_WITHOUT_PUBLIC_CALLER",
            "detail": f"{abi_fn.visibility} {abi_fn.module_name}::{abi_fn.function_name}",
        }
    return {"ok": True, "skip_reason": None, "detail": ""}


def _map_patched_control_check_value(
    ctrl_class: str,
    *,
    patched_zero_loss: bool = False,
    is_error: bool = False,
) -> str:
    """Map PTB control classification to SQLite CHECK constraint: ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')."""
    cls = str(ctrl_class or "").strip().upper()
    if cls in ("NOT_RUN", "ZERO_LOSS_PASS", "REPRODUCED_FP", "ERROR"):
        return cls
    if is_error or cls in ("CONTROL_ERROR", "CONTROL_TRANSPORT_ERROR", "CANDIDATE_GRPC_ERROR"):
        return "ERROR"
    if cls in ("ZERO_LOSS_PASS", "PATCHED_ABORT") or patched_zero_loss:
        return "ZERO_LOSS_PASS"
    if cls == "UNPROVEN_NO_DISTINCT_STATE":
        return "NOT_RUN"
    if cls in (
        "CONTROL_FAILED_LOSS_DETECTED",
        "FAIL_CLOSED_IDENTICAL_FAILURE",
        "READ_ONLY_GETTER_NON_EXPLOIT",
        "REJECTED_NON_DIFFERENTIAL",
    ):
        return "REPRODUCED_FP"
    return "ERROR"


def _writeback_queue_outcomes(
    db_path: Path,
    receipts: Sequence[Mapping[str, Any]],
    skipped_preflight: Sequence[Mapping[str, Any]],
) -> int:
    """Persist honest `:9002/:9006` simulation outcomes back to `ipc_validation_queue` when writable."""
    resolved = validate_safe_path(db_path, must_exist=True)
    conn = sqlite3.connect(str(resolved), timeout=10.0)
    updated = 0
    try:
        cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()}
        has_patched_col = "patched_control" in cols
        has_patched_exec_col = "patched_control_executed" in cols
        has_tier_col = "evidence_tier" in cols
        has_delta_col = "net_delta_usd" in cols

        for rec in receipts:
            qids = [int(q) for q in (rec.get("queue_ids") or []) if int(q) > 0]
            if not qids:
                continue
            e2_ok = bool(rec.get("e2_eligible"))
            e3_ok = bool(rec.get("e3_eligible"))
            patched_ctrl = rec.get("patched_control") or {}
            ctrl_class = str(patched_ctrl.get("control_classification") or "ERROR")
            patched_zero_loss = bool(patched_ctrl.get("patched_zero_loss", False))
            mapped_patched = _map_patched_control_check_value(
                ctrl_class,
                patched_zero_loss=patched_zero_loss,
            )
            delta_usd = float(rec.get("net_delta_usd") or 0.0)

            for qid in qids:
                row_meta = None
                status_tier = conn.execute(
                    "SELECT status, evidence_tier FROM ipc_validation_queue WHERE queue_id = ?",
                    (qid,),
                ).fetchone()
                current_status = str(status_tier[0]) if status_tier is not None else "PENDING"
                current_tier = str(status_tier[1]) if status_tier is not None else "E1"
                if has_tier_col:
                    row_meta = conn.execute(
                        "SELECT secondary_tool, secondary_family, primary_family, "
                        "COALESCE(witness_families_mask, 0), COALESCE(non_vacuous_verified, 0), "
                        "COALESCE(bayes_confidence, 0.0) "
                        "FROM ipc_validation_queue WHERE queue_id = ?",
                        (qid,),
                    ).fetchone()

                can_promote_e2 = False
                if e2_ok and mapped_patched == "ZERO_LOSS_PASS":
                    if row_meta is None:
                        can_promote_e2 = True
                    else:
                        sec_tool, sec_fam, prim_fam, wf_mask, non_vac, bayes = row_meta
                        can_promote_e2 = bool(
                            sec_tool is not None
                            and sec_fam is not None
                            and str(prim_fam) != str(sec_fam)
                            and int(wf_mask) > 0
                            and (int(wf_mask) & (int(wf_mask) - 1)) != 0
                            and int(non_vac) == 1
                            and float(bayes) >= 0.9346
                        )

                if mapped_patched == "NOT_RUN" and current_tier == "E2" and current_status == "VERIFIED_E2":
                    continue
                if mapped_patched == "NOT_RUN":
                    new_status = current_status
                    new_tier = current_tier
                elif e2_ok and not can_promote_e2:
                    # Keep PENDING so rust_controller/2nd-witness gate can pair independent witness without violating CHECK
                    new_status = "PENDING"
                    new_tier = "E1"
                elif can_promote_e2:
                    new_status = "VERIFIED_E2"
                    new_tier = "E2"
                else:
                    new_status = "UNPROVEN"
                    new_tier = "NONE"

                sets = ["status = ?"]
                params: list[Any] = [new_status]
                if has_patched_exec_col:
                    sets.append("patched_control_executed = ?")
                    params.append(1 if mapped_patched in ("ZERO_LOSS_PASS", "REPRODUCED_FP") else 0)
                if has_patched_col:
                    sets.append("patched_control = ?")
                    params.append(mapped_patched)
                if has_tier_col:
                    sets.append("evidence_tier = ?")
                    params.append(new_tier)
                if has_delta_col:
                    sets.append("net_delta_usd = ?")
                    params.append(delta_usd)
                params.append(qid)
                conn.execute(
                    f"UPDATE ipc_validation_queue SET {', '.join(sets)} WHERE queue_id = ?",
                    params,
                )
                updated += 1

        for sk in skipped_preflight:
            if sk.get("retryable"):
                # Transient fork/read failures must remain eligible for the next run.
                continue
            qids = [int(q) for q in (sk.get("queue_ids") or []) if int(q) > 0]
            for qid in qids:
                sets = ["status = 'UNPROVEN'"]
                if has_patched_col:
                    sets.append("patched_control = 'ERROR'")
                if has_tier_col:
                    sets.append("evidence_tier = 'NONE'")
                conn.execute(
                    f"UPDATE ipc_validation_queue SET {', '.join(sets)} WHERE queue_id = ?",
                    (qid,),
                )
                updated += 1
        conn.commit()
    finally:
        conn.close()
    return updated


MOVE_BYTECODE_MAGIC = b"\xa1\x1c\xeb\x0b"


def _compute_live_object_digest_and_magic(obj: Mapping[str, Any]) -> tuple[str | None, bool, bool]:
    """Hash live GetObject Move bytecode (sorted `package_modules`) or raw `contents`.

    Returns `(sha256_hex_or_none, magic_0xa11ceb0b_ok, is_package)`.
    """
    if not obj or not obj.get("found"):
        return None, False, False
    pkg_mods = obj.get("package_modules")
    if isinstance(pkg_mods, Mapping) and pkg_mods:
        hasher = hashlib.sha256()
        magic_ok = True
        for name in sorted(pkg_mods.keys()):
            mod_bytes = pkg_mods[name]
            if not isinstance(mod_bytes, (bytes, bytearray)):
                magic_ok = False
                continue
            b = bytes(mod_bytes)
            if b[:4] != MOVE_BYTECODE_MAGIC:
                magic_ok = False
            name_b = str(name).encode("utf-8")
            hasher.update(len(name_b).to_bytes(4, "little"))
            hasher.update(name_b)
            hasher.update(len(b).to_bytes(4, "little"))
            hasher.update(b)
        return hasher.hexdigest(), magic_ok, True
    contents = obj.get("contents")
    if isinstance(contents, (bytes, bytearray)) and len(contents) > 0:
        return hashlib.sha256(bytes(contents)).hexdigest(), False, False
    obj_digest = str(obj.get("digest") or "").strip()
    if obj_digest:
        return hashlib.sha256(obj_digest.encode("utf-8")).hexdigest(), False, False
    return None, False, False


def _live_fork_version_guard(unpatched_client: Any, patched_client: Any) -> dict[str, Any]:
    """Require both live forks to describe the same checkpoint and epoch."""
    try:
        info2 = unpatched_client.get_service_info()
    except Exception as exc:
        info2 = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        info6 = patched_client.get_service_info()
    except Exception as exc:
        info6 = {"error": f"{type(exc).__name__}: {exc}"}

    def _checkpoint(info: Mapping[str, Any]) -> int | None:
        value = info.get("checkpoint_height")
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value > 0 else None
        if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
            parsed = int(value.strip(), 10)
            return parsed if parsed > 0 else None
        return None

    checkpoint2 = _checkpoint(info2)
    checkpoint6 = _checkpoint(info6)
    epoch2 = info2.get("epoch")
    epoch6 = info6.get("epoch")
    checkpoint_match = checkpoint2 is not None and checkpoint2 == checkpoint6
    epoch_match = epoch2 == epoch6 if epoch2 is not None and epoch6 is not None else True
    compatible = bool(checkpoint_match and epoch_match)
    return {
        "compatible": compatible,
        "checkpoint_match": bool(checkpoint_match),
        "epoch_match": bool(epoch_match),
        "checkpoint_9002": checkpoint2,
        "checkpoint_9006": checkpoint6,
        "epoch_9002": epoch2,
        "epoch_9006": epoch6,
        "reason": "FORK_VERSION_CHECKED" if compatible else "CHECKPOINT_MISMATCH_OR_MISSING" if not checkpoint_match else "EPOCH_MISMATCH",
    }


def _candidate_patched_state_allowed(attestation: Mapping[str, Any], fork_guard: Mapping[str, Any]) -> bool:
    """E2/E3 gate: never inherit a standalone local-checkpoint exception."""
    return bool(attestation.get("distinct_patched_state") and fork_guard.get("compatible"))


def _package_family_contains(package_obj: Mapping[str, Any], target_pkg_id: str) -> bool:
    """Return whether target_pkg_id is an origin of package_obj's Move types."""
    try:
        normalized_target = "0x" + decode_sui_address_32(target_pkg_id).hex()
    except Exception:
        return False
    for entry in package_obj.get("type_origin_table") or []:
        candidate = str(entry.get("package_id") or "")
        try:
            if "0x" + decode_sui_address_32(candidate).hex() == normalized_target:
                return True
        except Exception:
            continue
    return False


def _decode_upgrade_cap_binding(obj: Mapping[str, Any], cap_id: str) -> dict[str, Any]:
    """Decode the BCS UpgradeCap payload without trusting caller-supplied metadata."""
    result: dict[str, Any] = {
        "valid": False,
        "cap_id": cap_id,
        "package_id": None,
        "package_version": None,
        "object_version": obj.get("version"),
        "reason": "UPGRADE_CAP_NOT_FOUND",
    }
    if not obj.get("found"):
        return result
    raw_type = str(obj.get("object_type") or "")
    type_parts = raw_type.split("::")
    normalized_type = ""
    if len(type_parts) == 3 and type_parts[1] == "package" and type_parts[2] == "UpgradeCap":
        try:
            normalized_type = f"0x{decode_sui_address_32(type_parts[0]).hex()}::package::UpgradeCap"
        except Exception:
            normalized_type = ""
    expected_type = f"{SUI_FRAMEWORK_PACKAGE_ID}::package::UpgradeCap"
    if normalized_type != expected_type:
        result["reason"] = "INVALID_UPGRADE_CAP_TYPE"
        return result
    raw = obj.get("contents")
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 73:
        result["reason"] = "INVALID_UPGRADE_CAP_BCS"
        return result
    raw = bytes(raw)
    embedded_cap = "0x" + raw[:32].hex()
    package_id = "0x" + raw[32:64].hex()
    package_version = int.from_bytes(raw[64:72], "little")
    if embedded_cap != cap_id or not _is_valid_sui_hex(package_id) or package_version < 1:
        result["reason"] = "UPGRADE_CAP_BINDING_DECODE_MISMATCH"
        return result
    result.update({
        "valid": True,
        "package_id": package_id,
        "package_version": package_version,
        "reason": "UPGRADE_CAP_BINDING_OK",
    })
    return result


def verify_live_patched_control_digest(
    unpatched_client: Any,
    patched_client: Any,
    target_pkg_id: str,
    expected_patch_digest: str | None = None,
    patched_pkg_id: str | None = None,
    upgrade_cap_id: str | None = None,
    allow_local_checkpoint_advance: bool = False,
    max_local_checkpoint_delta: int = 16,
) -> dict[str, Any]:
    """Fail-closed live digest attestation, including a real Sui upgrade family.

    The legacy same-package comparison is unchanged. When an upgrade produces a
    new package ID, the same UpgradeCap must bind the old and new package IDs on
    the respective forks and both package and object versions must increase.
    """
    ep_9002 = getattr(unpatched_client, "endpoint", None)
    ep_9006 = getattr(patched_client, "endpoint", None)
    norm_target = ""
    norm_patched = ""
    norm_cap = ""
    if _is_valid_sui_hex(target_pkg_id):
        norm_target = "0x" + decode_sui_address_32(target_pkg_id).hex()
    if patched_pkg_id and _is_valid_sui_hex(patched_pkg_id):
        norm_patched = "0x" + decode_sui_address_32(patched_pkg_id).hex()
    if upgrade_cap_id and _is_valid_sui_hex(upgrade_cap_id):
        norm_cap = "0x" + decode_sui_address_32(upgrade_cap_id).hex()
    result: dict[str, Any] = {
        "endpoint_9002": ep_9002,
        "endpoint_9006": ep_9006,
        "target_pkg_id": norm_target or str(target_pkg_id or ""),
        "patched_pkg_id": norm_patched or norm_target,
        "upgrade_cap_id": norm_cap or None,
        "upgrade_family_verified": False,
        "upgrade_family_origin_verified": False,
        "package_version_9002": None,
        "package_version_9006": None,
        "cap_version_9002": None,
        "cap_version_9006": None,
        "version_guard": None,
        "package_bytecode_verified": False,
        "digest_9002": None,
        "digest_9006": None,
        "magic_0xa11ceb0b_ok": False,
        "distinct_patched_state": False,
        "reason": "UNPROVEN_NO_DISTINCT_STATE",
    }
    if not ep_9002 or not ep_9006 or ep_9002 == ep_9006:
        result["reason"] = "SAME_OR_MISSING_ENDPOINT"
        return result
    if not norm_target:
        result["reason"] = "INVALID_TARGET_PACKAGE_ID"
        return result
    if patched_pkg_id and not norm_patched:
        result["reason"] = "INVALID_PATCHED_PACKAGE_ID"
        return result
    if upgrade_cap_id and not norm_cap:
        result["reason"] = "INVALID_UPGRADE_CAP_ID"
        return result
    if norm_patched and norm_patched != norm_target and not norm_cap:
        result["reason"] = "UPGRADE_CAP_REQUIRED_FOR_DISTINCT_PACKAGE"
        return result
    version_guard = _live_fork_version_guard(unpatched_client, patched_client)
    result["version_guard"] = version_guard
    checkpoint2 = version_guard.get("checkpoint_9002")
    checkpoint6 = version_guard.get("checkpoint_9006")
    checkpoint_delta = (
        int(checkpoint6) - int(checkpoint2)
        if checkpoint2 is not None and checkpoint6 is not None
        else None
    )
    version_guard["checkpoint_delta"] = checkpoint_delta
    version_guard["local_checkpoint_advance_verified"] = False
    if not version_guard["compatible"]:
        allowed_advance = bool(
            allow_local_checkpoint_advance
            and norm_cap
            and version_guard.get("epoch_match")
            and checkpoint_delta is not None
            and 0 < checkpoint_delta <= max(0, int(max_local_checkpoint_delta))
        )
        if not allowed_advance:
            result["reason"] = version_guard["reason"]
            return result

    if norm_cap:
        cap2 = _decode_upgrade_cap_binding(unpatched_client.get_object(norm_cap), norm_cap)
        cap6 = _decode_upgrade_cap_binding(patched_client.get_object(norm_cap), norm_cap)
        result["cap_version_9002"] = cap2.get("object_version")
        result["cap_version_9006"] = cap6.get("object_version")
        result["package_version_9002"] = cap2.get("package_version")
        result["package_version_9006"] = cap6.get("package_version")
        if not cap2.get("valid") or not cap6.get("valid"):
            result["reason"] = "UPGRADE_CAP_READBACK_FAILED"
            return result
        if cap2.get("package_id") != norm_target:
            origin2 = unpatched_client.get_object(str(cap2.get("package_id") or ""))
            origin6 = patched_client.get_object(str(cap6.get("package_id") or ""))
            if not (
                _package_family_contains(origin2, norm_target)
                and _package_family_contains(origin6, norm_target)
            ):
                result["reason"] = "UNPATCHED_UPGRADE_CAP_PACKAGE_MISMATCH"
                return result
        result["upgrade_family_origin_verified"] = True
        if not norm_patched:
            norm_patched = str(cap6.get("package_id") or "")
            result["patched_pkg_id"] = norm_patched
        if cap6.get("package_id") != norm_patched:
            result["reason"] = "PATCHED_UPGRADE_CAP_PACKAGE_MISMATCH"
            return result
        if norm_patched == norm_target:
            result["reason"] = "UPGRADE_FAMILY_NOT_DIVERGENT"
            return result
        try:
            versions_increase = (
                int(cap6.get("package_version")) > int(cap2.get("package_version"))
                and int(cap6.get("object_version")) > int(cap2.get("object_version"))
            )
        except (TypeError, ValueError):
            versions_increase = False
        if not versions_increase:
            result["reason"] = "UPGRADE_FAMILY_VERSION_NOT_INCREASING"
            return result
        result["upgrade_family_verified"] = True
        if not version_guard["compatible"]:
            version_guard["compatible"] = True
            version_guard["reason"] = "LOCAL_UPGRADE_CHECKPOINT_ADVANCE_VERIFIED"
            version_guard["local_checkpoint_advance_verified"] = True

    if not norm_patched:
        norm_patched = norm_target
        result["patched_pkg_id"] = norm_patched

    o2 = unpatched_client.get_object(norm_target)
    o6 = patched_client.get_object(norm_patched)
    d2, magic_ok_2, is_pkg_2 = _compute_live_object_digest_and_magic(o2)
    d6, magic_ok_6, is_pkg_6 = _compute_live_object_digest_and_magic(o6)
    result["digest_9002"] = d2
    result["digest_9006"] = d6
    package_readback = bool(
        norm_cap
        or is_pkg_2
        or is_pkg_6
        or str(o2.get("object_type") or "") == "package"
        or str(o6.get("object_type") or "") == "package"
    )
    result["magic_0xa11ceb0b_ok"] = bool(magic_ok_6 and (not package_readback or magic_ok_2))

    if d2 is None or d6 is None:
        result["reason"] = "UNPATCHED_OBJECT_NOT_FOUND" if d2 is None else "PATCHED_OBJECT_NOT_FOUND"
        return result
    if package_readback:
        if not (is_pkg_2 and is_pkg_6):
            result["reason"] = "PACKAGE_BYTECODE_NOT_RETURNED"
            return result
        if not (magic_ok_2 and magic_ok_6):
            result["reason"] = "INVALID_MOVE_MAGIC_0xA11CEB0B"
            return result
        result["package_bytecode_verified"] = True
    if d2 == d6:
        result["reason"] = "IDENTICAL_LIVE_DIGEST"
        return result
    if expected_patch_digest:
        exp_norm = str(expected_patch_digest).strip().lower().removeprefix("0x")
        if d6.lower() != exp_norm:
            result["reason"] = "PATCH_DIGEST_MISMATCH"
            return result

    result["distinct_patched_state"] = True
    result["reason"] = (
        "LIVE_GRPC_UPGRADE_FAMILY_DIVERGENT"
        if result["upgrade_family_verified"]
        else "LIVE_GRPC_DIGEST_DIVERGENT"
    )
    return result


def verify_candidates_on_parallax(
    *,
    db_path: Path,
    endpoint: str | None = None,
    unpatched_rpc: str | None = None,
    patched_rpc: str | None = None,
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    max_extra_sat: int = 64,
    include_pending_e1: bool = True,
    max_queue_candidates: int = 128,
    job_ids: Sequence[str] | None = None,
    readonly: bool = True,
    client: LocalParallaxGrpcClient | None = None,
    patched_client: LocalParallaxGrpcClient | None = None,
    move_targets_dirs: Sequence[Path] | None = None,
    abi_index: MoveAbiIndex | None = None,
    ipc_dir: Path | None = None,
    debug: bool = False,
    expected_patch_digest: str | None = None,
    patched_pkg_id: str | None = None,
    upgrade_cap_id: str | None = None,
) -> dict[str, Any]:
    """Run E1/E2 + SAT witness verification against local PARALLAX forks."""
    raw_unpatched = unpatched_rpc or endpoint or resolve_default_endpoint()
    valid_endpoint = validate_local_endpoint(raw_unpatched)
    grpc_client = client or LocalParallaxGrpcClient(valid_endpoint)

    # A different PTB sent to the same fork is not a patched negative control.
    # Reject before reading candidates, simulating transactions, or writing outcomes.
    if patched_client is not None:
        patched_endpoint = getattr(patched_client, "endpoint", None)
        if patched_endpoint is None:
            raise ValueError("Patched control requires a distinct fork endpoint")
    elif patched_rpc is not None:
        patched_endpoint = patched_rpc
    elif client is not None:
        patched_endpoint = getattr(client, "endpoint", None)
        if patched_endpoint is None:
            raise ValueError("Patched control requires a distinct fork endpoint")
    else:
        patched_endpoint = os.environ.get("SHADOW_PATCHED_RPC", DEFAULT_PATCHED_RPC)
    unpatched_endpoint = getattr(grpc_client, "endpoint", valid_endpoint)
    unpatched_port = int(validate_local_endpoint(unpatched_endpoint).rsplit(":", 1)[1])
    patched_port = int(validate_local_endpoint(patched_endpoint).rsplit(":", 1)[1])
    if unpatched_port == patched_port:
        raise ValueError("Patched control requires a distinct fork endpoint")

    if patched_client is not None:
        effective_patched_client = patched_client
    elif patched_rpc is not None:
        effective_patched_client = LocalParallaxGrpcClient(validate_local_endpoint(patched_rpc))
    elif client is not None:
        effective_patched_client = client
    else:
        raw_patched = os.environ.get("SHADOW_PATCHED_RPC", DEFAULT_PATCHED_RPC)
        effective_patched_client = LocalParallaxGrpcClient(validate_local_endpoint(raw_patched))

    # E2/E3 never accepts a checkpoint mismatch, even when a standalone local
    # upgrade attestation explicitly permits a bounded checkpoint advance.
    candidate_fork_guard = _live_fork_version_guard(grpc_client, effective_patched_client)

    candidates, db_stats = load_e2_candidates_readonly(
        db_path,
        max_extra_sat_witnesses=max_extra_sat,
        include_pending_e1=include_pending_e1,
        max_queue_candidates=max_queue_candidates,
        job_ids=job_ids,
    )
    effective_abi = abi_index if abi_index is not None else scan_move_targets_abi(move_targets_dirs)

    try:
        service_info = grpc_client.get_service_info()
    except Exception as exc:
        service_info = {"error": f"{type(exc).__name__}: {exc}"}

    probe_ids = default_onchain_probe_ids()
    resolved_objects: dict[str, dict[str, Any]] = {}
    package_object_cache: dict[str, dict[str, Any]] = {}
    for label, oid in probe_ids.items():
        obj = grpc_client.get_object(oid)
        resolved_objects[label] = obj
        norm_oid = "0x" + decode_sui_address_32(oid).hex()
        package_object_cache[norm_oid] = obj

    ipc_dirs = discover_ipc_dirs(db_path=db_path, ipc_dir=ipc_dir)
    hydrated_shared_objects = load_hydrated_shared_objects(
        ipc_dirs,
        grpc_client=grpc_client,
        object_cache=package_object_cache,
        extra_object_ids=_all_registry_shared_objects(),
        include_live_registry=True,
    )

    pyth_sui_raw = resolved_objects["pyth_sui_usd"].get("contents")
    live_sui_usd = parse_pyth_bcs_149_price_usd(
        pyth_sui_raw if isinstance(pyth_sui_raw, bytes) else None
    )
    sui_price_source = "live_149b_pyth_9005" if live_sui_usd is not None else "fallback_2.15_usd"
    if live_sui_usd is None:
        try:
            from scripts.pyth_price_info_reader import (
                CANONICAL_PYTH_FEEDS,
                read_price_info_object_from_local_snapshots,
            )

            sui_feed = (CANONICAL_PYTH_FEEDS.get("SUI_USD") or {}).get("feed_id") or PYTH_SUI_USD_FEED_ID
            snap_roots = [p.parent for p in ipc_dirs if p.name == "movy_runs"] or None
            snap = read_price_info_object_from_local_snapshots(
                expected_object_id=PYTH_SUI_USD_PRICE_INFO_OBJECT_ID,
                expected_feed_id=sui_feed,
                snapshot_roots=snap_roots,
            )
            if isinstance(snap, dict) and snap.get("observed_price_usd"):
                live_sui_usd = float(snap["observed_price_usd"])
                sui_price_source = "local_env_bin_149b_pyth"
        except Exception:
            pass
    sui_price_usd = live_sui_usd if live_sui_usd is not None else 2.15

    shared_control_object_view = None
    shared_control_object_error: str | None = None
    if patched_pkg_id or upgrade_cap_id:
        # Build the common patched-fork view once per verification run.
        try:
            shared_control_object_view = _build_control_object_view(
                resolved_objects,
                hydrated_shared_objects,
                package_object_cache,
                effective_patched_client,
                "",
            )
        except ValueError as exc:
            shared_control_object_error = str(exc)

    receipts: list[dict[str, Any]] = []
    skipped_preflight: list[dict[str, Any]] = []
    patch_attestation_cache: dict[str, dict[str, Any]] = {}
    control_reference_cache: dict[str, dict[str, Any]] = {}
    for cand in candidates:
        if shared_control_object_error is not None:
            skipped_preflight.append(
                {
                    "queue_ids": list(cand.queue_ids),
                    "job_id": cand.job_id,
                    "processed_job_ids": _candidate_job_ids(cand),
                    "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                    "skip_reason": "CONTROL_OBJECT_READ_FAILED",
                    "detail": shared_control_object_error,
                    "retryable": True,
                }
            )
            continue
        try:
            cand_bcs, ctrl_bcs, build_meta = build_candidate_and_control_ptbs(
                cand,
                resolved_objects=resolved_objects,
                sender=sender,
                abi_index=effective_abi,
                grpc_client=grpc_client,
                package_object_cache=package_object_cache,
                hydrated_shared_objects=hydrated_shared_objects,
                patched_pkg_id=patched_pkg_id,
                upgrade_cap_id=upgrade_cap_id,
                patched_grpc_client=effective_patched_client,
                control_object_view=shared_control_object_view,
                control_reference_cache=control_reference_cache,
            )
        except ControlObjectReferenceError as exc:
            skipped_preflight.append(
                {
                    "queue_ids": list(cand.queue_ids),
                    "job_id": cand.job_id,
                    "processed_job_ids": _candidate_job_ids(cand),
                    "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                    "skip_reason": (
                        "CONTROL_OBJECT_METADATA_MISMATCH"
                        if "METADATA_MISMATCH" in str(exc)
                        else "CONTROL_MISSING_ONCHAIN_OBJECT_FOR_PARAM"
                        if "MISSING_ONCHAIN_OBJECT_FOR_PARAM" in str(exc)
                        else "CONTROL_OBJECT_READ_FAILED"
                    ),
                    "detail": str(exc),
                    "retryable": (
                        "READ_FAILED" in str(exc)
                        and "MISSING_ONCHAIN_OBJECT_FOR_PARAM" not in str(exc)
                    ),
                }
            )
            continue
        except WitnessValidationError as exc:
            skipped_preflight.append(
                {
                    "queue_ids": list(cand.queue_ids),
                    "job_id": cand.job_id,
                    "processed_job_ids": _candidate_job_ids(cand),
                    "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                    "skip_reason": "INVALID_TYPED_WITNESS",
                    "detail": str(exc),
                }
            )
            continue
        except Exception as exc:
            skipped_preflight.append(
                {
                    "queue_ids": list(cand.queue_ids),
                    "job_id": cand.job_id,
                    "processed_job_ids": _candidate_job_ids(cand),
                    "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                    "skip_reason": (
                        "CONTROL_OBJECT_READ_FAILED"
                        if str(exc).startswith("CONTROL_OBJECT_READ_FAILED")
                        else "PTB_BUILD_VALIDATION_ERROR"
                    ),
                    "detail": f"{type(exc).__name__}: {exc}",
                    "retryable": str(exc).startswith("CONTROL_OBJECT_READ_FAILED"),
                }
            )
            continue
        abi_fn = (
            effective_abi.find_function(
                cand.target_protocol, cand.target_module, cand.target_function
            )
            if effective_abi is not None
            else None
        )
        preflight = validate_candidate_ptb_preflight(
            cand,
            abi_fn=abi_fn,
            resolved_pkg_id=str(build_meta.get("resolved_package_id") or ""),
            pkg_source=str(build_meta.get("package_resolution_source") or ""),
            build_meta=build_meta,
            grpc_client=grpc_client,
            object_cache=package_object_cache,
        )
        if not preflight["ok"]:
            skipped_preflight.append(
                {
                    "queue_ids": list(cand.queue_ids),
                    "job_id": cand.job_id,
                    "processed_job_ids": _candidate_job_ids(cand),
                    "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                    "skip_reason": preflight["skip_reason"],
                    "detail": preflight["detail"],
                }
            )
            continue

        control_pkg_for_candidate = str(build_meta.get("patched_control_package_id") or "")
        original_pkg_for_candidate = str(build_meta.get("resolved_package_id") or "")
        control_missing = list(build_meta.get("control_missing_onchain_object_for_param") or [])
        if control_missing and control_pkg_for_candidate != original_pkg_for_candidate:
            skipped_preflight.append(
                {
                    "queue_ids": list(cand.queue_ids),
                    "job_id": cand.job_id,
                    "processed_job_ids": _candidate_job_ids(cand),
                    "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                    "skip_reason": "CONTROL_MISSING_ONCHAIN_OBJECT_FOR_PARAM",
                    "detail": json.dumps(control_missing[:4], default=str),
                }
            )
            continue
        if control_pkg_for_candidate != original_pkg_for_candidate:
            control_build_meta = dict(build_meta)
            control_build_meta.update({
                "resolved_package_id": control_pkg_for_candidate,
                "package_resolution_source": "patched_upgrade_family",
                "missing_onchain_object_for_param": control_missing,
                "unconsumed_non_drop_return": list(build_meta.get("control_unconsumed_non_drop_return") or []),
                "multistep_flow": build_meta.get("control_multistep_flow"),
                "commands": list(build_meta.get("control_commands") or []),
            })
            control_preflight = validate_candidate_ptb_preflight(
                cand,
                abi_fn=abi_fn,
                resolved_pkg_id=control_pkg_for_candidate,
                pkg_source="patched_upgrade_family",
                build_meta=control_build_meta,
                grpc_client=effective_patched_client,
                object_cache=(
                    shared_control_object_view[1]
                    if shared_control_object_view is not None
                    else {}
                ),
            )
            if not control_preflight["ok"]:
                skipped_preflight.append(
                    {
                        "queue_ids": list(cand.queue_ids),
                        "job_id": cand.job_id,
                        "processed_job_ids": _candidate_job_ids(cand),
                        "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
                        "skip_reason": "CONTROL_" + str(control_preflight["skip_reason"]),
                        "detail": control_preflight["detail"],
                    }
                )
                continue
        try:
            sim_cand = grpc_client.simulate_transaction(cand_bcs, sender=sender)
        except Exception as exc:
            sim_cand = _simulate_transaction_error(exc)
        try:
            sim_ctrl = effective_patched_client.simulate_transaction(ctrl_bcs, sender=sender)
        except Exception as exc:
            sim_ctrl = _simulate_transaction_error(exc)

        cand_endpoint = getattr(grpc_client, "endpoint", None)
        ctrl_endpoint = getattr(effective_patched_client, "endpoint", None)
        distinct_endpoint = bool(cand_endpoint and ctrl_endpoint and cand_endpoint != ctrl_endpoint)
        distinct_ptb = cand_bcs != ctrl_bcs
        # Real fail-closed runtime attestation via live gRPC GetObject bytecode digest
        # comparison between :9002 (unpatched) and :9006 (patched control).
        target_pkg_for_attest = str(
            build_meta.get("resolved_package_id") or cand.package_digest or ""
        ).strip()
        patched_pkg_for_attest = str(
            build_meta.get("patched_control_package_id") or patched_pkg_id or ""
        ).strip()
        attestation_key = f"{target_pkg_for_attest}|{patched_pkg_for_attest}|{upgrade_cap_id or ''}"
        if attestation_key not in patch_attestation_cache:
            patch_attestation_cache[attestation_key] = verify_live_patched_control_digest(
                grpc_client,
                effective_patched_client,
                target_pkg_for_attest,
                expected_patch_digest=expected_patch_digest,
                patched_pkg_id=patched_pkg_for_attest,
                upgrade_cap_id=upgrade_cap_id,
            )
        patch_attestation = patch_attestation_cache[attestation_key]
        if not candidate_fork_guard["compatible"]:
            patch_attestation = dict(patch_attestation)
            patch_attestation["distinct_patched_state"] = False
            patch_attestation["e2_gate_reason"] = candidate_fork_guard["reason"]
        distinct_patched_state = _candidate_patched_state_allowed(
            patch_attestation, candidate_fork_guard
        )

        cand_grpc_ok = bool(sim_cand.get("grpc_ok", False))
        cand_status = sim_cand.get("execution_status")
        cand_success = cand_grpc_ok and cand_status == "SUCCESS"

        ctrl_grpc_ok = bool(sim_ctrl.get("grpc_ok", False))
        ctrl_status = sim_ctrl.get("execution_status")
        ctrl_is_transport_error = not ctrl_grpc_ok or ctrl_status in {
            "GRPC_ERROR",
            "TRANSPORT_ERROR",
            "TIMEOUT",
            "CONNECTION_ERROR",
        }

        net_delta_usd = compute_sender_net_delta_usd(
            sim_cand["balance_changes"], sender=sender, sui_price_usd=sui_price_usd
        )
        ctrl_net_delta_usd = compute_sender_net_delta_usd(
            sim_ctrl["balance_changes"], sender=sender, sui_price_usd=sui_price_usd
        )

        if ctrl_is_transport_error:
            patched_control_clean = False
            patched_zero_loss = False
            ctrl_classification = "CONTROL_ERROR"
        elif not distinct_patched_state:
            patched_control_clean = False
            patched_zero_loss = False
            ctrl_classification = "UNPROVEN_NO_DISTINCT_STATE"
        else:
            patched_control_clean = True
            patched_zero_loss = ctrl_net_delta_usd <= 0.0 and ctrl_grpc_ok
            if ctrl_status != "SUCCESS":
                ctrl_classification = "PATCHED_ABORT"
            elif patched_zero_loss:
                ctrl_classification = "ZERO_LOSS_PASS"
            else:
                ctrl_classification = "CONTROL_FAILED_LOSS_DETECTED"

        cand_mutation_count = _extract_mutation_count(sim_cand)
        ctrl_mutation_count = _extract_mutation_count(sim_ctrl)

        is_differential_abort = bool(
            cand_grpc_ok
            and ctrl_grpc_ok
            and not ctrl_is_transport_error
            and distinct_patched_state
            and (cand_status != "SUCCESS" or sim_cand.get("abort_code") is not None)
            and ctrl_status == "SUCCESS"
        )

        both_failed_identically = bool(
            cand_grpc_ok
            and ctrl_grpc_ok
            and not ctrl_is_transport_error
            and cand_status != "SUCCESS"
            and ctrl_status != "SUCCESS"
            and cand_status == ctrl_status
            and sim_cand.get("abort_code") == sim_ctrl.get("abort_code")
        )

        is_identical_status = bool(
            cand_grpc_ok
            and ctrl_grpc_ok
            and not ctrl_is_transport_error
            and cand_status == ctrl_status
        )

        read_only_getter_non_exploit = bool(
            cand_mutation_count == 0
            and ctrl_mutation_count == 0
            and is_identical_status
            and not is_differential_abort
            and not both_failed_identically
            and net_delta_usd == ctrl_net_delta_usd
        )

        classic_e2 = bool(
            cand_success
            and patched_control_clean
            and not ctrl_is_transport_error
            and (
                patched_zero_loss
                or ctrl_status != "SUCCESS"
                or net_delta_usd != ctrl_net_delta_usd
            )
            and not read_only_getter_non_exploit
        )

        if read_only_getter_non_exploit:
            e2_eligible = False
            e3_eligible = False
            e2_classification = "READ_ONLY_GETTER_NON_EXPLOIT"
        elif is_differential_abort:
            e2_eligible = True
            e3_eligible = False
            e2_classification = "E2_TECHNICAL_ABORT_DIFFERENTIAL"
        elif both_failed_identically:
            e2_eligible = False
            e3_eligible = False
            e2_classification = "FAIL_CLOSED_IDENTICAL_FAILURE"
        elif ctrl_is_transport_error:
            e2_eligible = False
            e3_eligible = False
            e2_classification = "CONTROL_TRANSPORT_ERROR"
        elif not distinct_patched_state:
            e2_eligible = False
            e3_eligible = False
            e2_classification = "UNPROVEN_NO_DISTINCT_STATE"
        elif not cand_grpc_ok:
            e2_eligible = False
            e3_eligible = False
            e2_classification = "CANDIDATE_GRPC_ERROR"
        elif classic_e2:
            e2_eligible = True
            if net_delta_usd > E3_MIN_NET_DELTA_USD and patched_zero_loss:
                e3_eligible = True
                e2_classification = "E3_ECONOMIC_EXPLOIT"
            else:
                e3_eligible = False
                e2_classification = "E2_ECONOMIC_OR_STATE_DIFFERENTIAL"
        else:
            e2_eligible = False
            e3_eligible = False
            e2_classification = "CONTROL_FAILED_LOSS_DETECTED" if not patched_zero_loss else "REJECTED_NON_DIFFERENTIAL"

        rec: dict[str, Any] = {
            "queue_ids": cand.queue_ids,
            "job_id": cand.job_id,
            "processed_job_ids": _candidate_job_ids(cand),
            "source": cand.source,
            "property_id": cand.property_id,
            "target": f"{cand.target_protocol}::{cand.target_module}::{cand.target_function}",
            "checkpoint": cand.checkpoint,
            "package_digest": cand.package_digest,
            "ptb_build": build_meta,
            "bcs_tx_v1_b64": base64.b64encode(cand_bcs).decode("ascii"),
            "patched_control_tx_bcs_b64": base64.b64encode(ctrl_bcs).decode("ascii"),
            "execution_status": sim_cand["execution_status"],
            "abort_code": sim_cand["abort_code"],
            "error_description": sim_cand["error_description"],
            "gas_used_mist": sim_cand["gas_used_mist"],
            "balance_changes": sim_cand["balance_changes"],
            "net_delta_usd": net_delta_usd,
            "mutated_objects": sim_cand.get("mutated_objects") if sim_cand.get("mutated_objects") is not None else cand_mutation_count,
            "mutated_objects_count": cand_mutation_count,
            "read_only_getter_non_exploit": read_only_getter_non_exploit,
            "e2_classification": e2_classification,
            "patched_control": {
                "execution_status": "CONTROL_ERROR" if ctrl_is_transport_error else sim_ctrl["execution_status"],
                "control_classification": ctrl_classification,
                "control_verified": patched_control_clean and not ctrl_is_transport_error,
                "distinct_patched_state": distinct_patched_state,
                "attestation": patch_attestation,
                "abort_code": sim_ctrl["abort_code"],
                "error_description": sim_ctrl["error_description"],
                "gas_used_mist": sim_ctrl["gas_used_mist"],
                "net_delta_usd": ctrl_net_delta_usd,
                "patched_zero_loss": patched_zero_loss,
            },
            "e2_eligible": e2_eligible,
            "e3_eligible": e3_eligible,
        }
        if debug:
            rec["debug_trace"] = build_debug_trace_entry(rec)
        receipts.append(rec)

    db_rows_updated = 0
    if not readonly:
        db_rows_updated = _writeback_queue_outcomes(db_path, receipts, skipped_preflight)

    objects_summary = {
        k: {key: val for key, val in v.items() if key not in ("contents", "package_modules")}
        for k, v in resolved_objects.items()
    }
    retryable_job_ids = list(dict.fromkeys(
        job_id
        for skipped in skipped_preflight
        if skipped.get("retryable")
        for job_id in (skipped.get("processed_job_ids") or [])
    ))
    retryable_job_id_set = set(retryable_job_ids)
    processed_job_ids = [
        job_id
        for candidate in candidates
        for job_id in _candidate_job_ids(candidate)
        if job_id not in retryable_job_id_set
    ]
    return {
        "schema_version": "pkg64.parallax_e2_abi_verification.v3",
        "endpoint": valid_endpoint,
        "unpatched_rpc": valid_endpoint,
        "patched_rpc": getattr(effective_patched_client, "endpoint", None),
        "candidate_fork_guard": candidate_fork_guard,
        "control_object_view_error": shared_control_object_error,
        "sender": sender,
        "debug_enabled": debug,
        "readonly": readonly,
        "db_rows_updated": db_rows_updated,
        "processed_job_ids": list(dict.fromkeys(processed_job_ids)),
        "retryable_job_ids": retryable_job_ids,
        "abi_scan": {
            "scanned_dirs": effective_abi.scanned_dirs,
            "scanned_files_count": effective_abi.scanned_files_count,
            "indexed_functions_count": len(effective_abi.functions),
        },
        "hydrated_shared_objects_count": len(hydrated_shared_objects),
        "sui_price_usd": sui_price_usd,
        "sui_price_source": sui_price_source,
        "service_info": service_info,
        "db_stats": db_stats,
        "onchain_objects": objects_summary,
        "skipped_preflight": skipped_preflight,
        "receipts": receipts,
        "summary": {
            "total_simulated": len(receipts),
            "skipped_preflight_count": len(skipped_preflight),
            "retryable_preflight_count": sum(1 for skipped in skipped_preflight if skipped.get("retryable")),
            "execution_success_count": sum(1 for r in receipts if r["execution_status"] == "SUCCESS"),
            "distinct_patched_state_count": sum(
                1 for r in receipts if (r.get("patched_control") or {}).get("distinct_patched_state")
            ),
            "e2_eligible_count": sum(1 for r in receipts if r.get("e2_eligible")),
            "e3_eligible_count": sum(1 for r in receipts if r["e3_eligible"]),
        },
    }


def _resolve_default_db_path() -> Path:
    env_db = os.environ.get("SHADOW_IPC_DB", "").strip()
    if env_db:
        return Path(env_db)
    return Path.cwd() / "data" / "memory" / "shadow_ipc_bus.sqlite3"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PKG-61: ABI-guided multi-step BCS TransactionData::V1 PTB verifier on local PARALLAX forks."
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=_resolve_default_db_path(),
        help="Path to shadow_ipc_bus.sqlite3 (opened strictly read-only with ?mode=ro).",
    )
    parser.add_argument(
        "--endpoint",
        type=str,
        default=None,
        help="Local PARALLAX gRPC endpoint (legacy override for unpatched RPC).",
    )
    parser.add_argument(
        "--unpatched-rpc",
        type=str,
        default=DEFAULT_UNPATCHED_RPC,
        help="Local unpatched PARALLAX RPC endpoint for candidate simulation (default: localhost:9002).",
    )
    parser.add_argument(
        "--patched-rpc",
        type=str,
        default=DEFAULT_PATCHED_RPC,
        help="Local patched PARALLAX RPC endpoint for control simulation (default: localhost:9006).",
    )
    parser.add_argument(
        "--patched-package-id",
        default=os.environ.get("SHADOW_PATCHED_PACKAGE_ID"),
        help="Optional upgraded package ID for the patched fork.",
    )
    parser.add_argument(
        "--upgrade-cap-id",
        default=os.environ.get("SHADOW_PATCHED_UPGRADE_CAP_ID"),
        help="UpgradeCap binding for an upgraded patched package.",
    )
    parser.add_argument(
        "--sender",
        type=str,
        default=DEFAULT_LOCAL_FORK_FUNDED_SENDER,
        help="Funded local-fork sender address (non-zero).",
    )
    parser.add_argument(
        "--max-extra-sat",
        type=int,
        default=64,
        help="Maximum additional grounded SAT witnesses from ipc_smt_witnesses to simulate (default: 64).",
    )
    parser.add_argument(
        "--max-queue-candidates",
        type=int,
        default=128,
        help="Maximum deduplicated ipc_validation_queue candidates to evaluate (default: 128).",
    )
    parser.add_argument(
        "--job-ids",
        type=_parse_job_ids_arg,
        default=None,
        metavar="J1,J2,...",
        help="Only process exact, case-sensitive queue job IDs (comma-separated).",
    )
    parser.add_argument(
        "--include-pending-e1",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Include PENDING/CLAIMED/UNPROVEN+NOT_RUN E1 queue rows (default: True).",
    )
    parser.add_argument(
        "--readonly",
        action="store_true",
        default=False,
        help="Open DB strictly read-only without writing back verified/unproven statuses.",
    )
    parser.add_argument(
        "--move-targets-dir",
        type=Path,
        action="append",
        default=None,
        help="Optional Move targets directory containing <proto>/sources/*.move and Move.toml (repeatable).",
    )
    parser.add_argument(
        "--ipc-dir",
        type=Path,
        default=None,
        help="Optional IPC directory containing movy_objects_*.json hydrated SharedObject mappings.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Emit structured per-candidate ABI signature, PTB commands, CallArg types, and VM execution diagnostics.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional output path for JSON receipt report.",
    )
    args = parser.parse_args(argv)

    effective_unpatched = args.endpoint if args.endpoint is not None else args.unpatched_rpc
    result = verify_candidates_on_parallax(
        db_path=args.db_path,
        endpoint=effective_unpatched,
        unpatched_rpc=effective_unpatched,
        patched_rpc=args.patched_rpc,
        sender=args.sender,
        max_extra_sat=args.max_extra_sat,
        include_pending_e1=bool(args.include_pending_e1),
        max_queue_candidates=args.max_queue_candidates,
        job_ids=args.job_ids,
        readonly=bool(args.readonly),
        move_targets_dirs=args.move_targets_dir,
        ipc_dir=args.ipc_dir,
        debug=bool(args.debug),
        patched_pkg_id=args.patched_package_id,
        upgrade_cap_id=args.upgrade_cap_id,
    )
    if args.debug:
        for receipt in result["receipts"]:
            print(format_debug_receipt(receipt), file=sys.stderr)
    rendered = json.dumps(result, indent=2)
    if args.json_out is not None:
        out_path = validate_safe_path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
