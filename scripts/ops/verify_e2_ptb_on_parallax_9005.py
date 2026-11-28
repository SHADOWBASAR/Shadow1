#!/usr/bin/env python3
"""Project SHADOW (PKG-59): Deterministic BCS TransactionData::V1 & Local PARALLAX :9005 Verifier.

Reads VERIFIED_E2 candidates and grounded SAT SMT witnesses strictly read-only (?mode=ro)
from the SHADOW SQLite IPC bus, resolves real on-chain object versions/digests via local
HTTP/2 gRPC (`sui.rpc.v2.LedgerService/GetObject` on 127.0.0.1:9005), constructs unsigned
BCS `TransactionData::V1` (`ProgrammableTransaction`) payloads plus coupled patched negative
controls, executes `sui.rpc.v2.TransactionExecutionService/SimulateTransaction` against the
local PARALLAX fork, and emits honest JSON receipts (0 mainnet transactions, 0 fabricated E3).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import sqlite3
import struct
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

# Strictly local PARALLAX fork endpoints only (0 mainnet RPCs).
ALLOWED_LOCAL_ENDPOINTS: frozenset[str] = frozenset({
    "127.0.0.1:9005",
    "localhost:9005",
    "127.0.0.1:9002",
    "localhost:9002",
})

# Non-zero funded local-fork sender (never 0x0).
DEFAULT_LOCAL_FORK_FUNDED_SENDER = (
    "0x000000000000000000000000000000000000000000000000000000000000cafe"
)

# Canonical Sui system & protocol object / package IDs on Mainnet checkpoints.
SUI_CLOCK_OBJECT_ID = (
    "0x0000000000000000000000000000000000000000000000000000000000000006"
)
SUI_SYSTEM_STATE_OBJECT_ID = (
    "0x0000000000000000000000000000000000000000000000000000000000000005"
)
PYTH_PACKAGE_ID = (
    "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e"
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

_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_MAP = {ch: idx for idx, ch in enumerate(_BASE58_ALPHABET)}
_HEX_RE = re.compile(r"^(?:0x)?[0-9a-fA-F]{1,64}$")
_MOVE_ABORT_RE = re.compile(
    r"(?:abort(?:_code)?\s*[=:]\s*|MoveAbort\([^)]*,\s*)(\d+)", re.IGNORECASE
)

DEFAULT_GAS_PRICE_MIST = 1_000
DEFAULT_GAS_BUDGET_MIST = 50_000_000
E3_MIN_NET_DELTA_USD = 100.0


# ---------------------------------------------------------------------------
# Path & Endpoint Validation (SonarQube S5443 / S8707)
# ---------------------------------------------------------------------------


def validate_local_endpoint(endpoint: str) -> str:
    """Enforce strictly local PARALLAX gRPC endpoints (0 mainnet RPCs)."""
    cleaned = endpoint.strip()
    if cleaned not in ALLOWED_LOCAL_ENDPOINTS:
        raise ValueError(
            f"Refused non-local PARALLAX endpoint '{cleaned}'. "
            f"Allowed: {sorted(ALLOWED_LOCAL_ENDPOINTS)}"
        )
    return cleaned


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
    if not _HEX_RE.fullmatch(cleaned):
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
    args: list[str] = []
    depth = 0
    start = 0
    for idx, ch in enumerate(spec):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            part = spec[start:idx].strip()
            if part:
                args.append(part)
            start = idx + 1
    tail = spec[start:].strip()
    if tail:
        args.append(tail)
    return args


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
    parts = [p.strip() for p in head.split("::")]
    if len(parts) != 3 or not parts[1] or not parts[2]:
        raise ValueError(f"Invalid StructTag format (expected addr::mod::Name): {spec!r}")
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


@dataclass(frozen=True)
class CallArgPure:
    raw_bytes: bytes

    def to_bcs(self) -> bytes:
        return b"\x00" + encode_uleb128(len(self.raw_bytes)) + self.raw_bytes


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


@dataclass(frozen=True)
class MoveCallCommand:
    package_id: str
    module: str
    function: str
    type_arguments: tuple[str, ...] = ()
    arguments: tuple[PtbArgument, ...] = ()

    def to_bcs(self) -> bytes:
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
    inputs: Sequence[CallArgPure | CallArgSharedObject | CallArgImmOrOwnedObject],
    commands: Sequence[MoveCallCommand],
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    gas_payment: Sequence[GasObjectRef] = (),
    gas_price: int = DEFAULT_GAS_PRICE_MIST,
    gas_budget: int = DEFAULT_GAS_BUDGET_MIST,
) -> bytes:
    """Deterministically serialize an unsigned Sui BCS TransactionData::V1 PTB."""
    if not commands:
        raise ValueError("PTB must contain at least one command")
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
    # google.protobuf.FieldMask: repeated string paths = 1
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


def encode_get_object_request(object_id: str) -> bytes:
    """Encode sui.rpc.v2.GetObjectRequest."""
    mask = _pb_field_mask(
        ["object_id", "version", "digest", "owner", "object_type", "contents", "balance"]
    )
    return _pb_field_str(1, object_id) + _pb_field_bytes(3, mask)


def decode_get_object_response(raw: bytes) -> dict[str, Any]:
    """Decode sui.rpc.v2.GetObjectResponse into a structured dict."""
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
    """Extract numeric Move abort code from an ExecutionError description if present."""
    if not error_description:
        return None
    m = _MOVE_ABORT_RE.search(error_description)
    if m:
        return int(m.group(1))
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


class LocalParallaxGrpcClient:
    """Read-only/simulation HTTP/2 gRPC client restricted to local PARALLAX forks."""

    def __init__(self, endpoint: str = "127.0.0.1:9005", timeout_sec: float = 5.0) -> None:
        self.endpoint = validate_local_endpoint(endpoint)
        self.timeout_sec = float(timeout_sec)

    def _unary(self, method: str, request_bytes: bytes) -> bytes:
        import grpc

        with grpc.insecure_channel(self.endpoint) as channel:
            return channel.unary_unary(method)(request_bytes, timeout=self.timeout_sec)

    def get_service_info(self) -> dict[str, Any]:
        raw = self._unary("/sui.rpc.v2.LedgerService/GetServiceInfo", b"")
        return decode_service_info_response(raw)

    def get_object(self, object_id: str) -> dict[str, Any]:
        norm_id = "0x" + decode_sui_address_32(object_id).hex()
        try:
            raw = self._unary(
                "/sui.rpc.v2.LedgerService/GetObject",
                encode_get_object_request(norm_id),
            )
            return decode_get_object_response(raw)
        except Exception as exc:
            return {
                "found": False,
                "object_id": norm_id,
                "error": f"{type(exc).__name__}: {exc}",
            }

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
            parsed = {
                "grpc_ok": False,
                "grpc_error": f"{type(exc).__name__}: {exc}",
                "execution_status": "GRPC_ERROR",
                "abort_code": parse_abort_code(str(exc)),
                "error_description": str(exc),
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


def load_e2_candidates_readonly(
    db_path: Path, *, max_extra_sat_witnesses: int = 3
) -> tuple[list[E2Candidate], dict[str, int]]:
    """Load unique VERIFIED_E2 candidates + grounded SAT witnesses strictly read-only."""
    resolved = validate_safe_path(db_path, must_exist=True)
    uri = f"file:{resolved.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only = ON;")
        e2_rows = conn.execute(
            """
            SELECT queue_id, job_id, property_id, target_protocol, target_module,
                   target_function, package_digest, checkpoint, primary_tool,
                   secondary_tool, bayes_confidence
            FROM ipc_validation_queue
            WHERE status = 'VERIFIED_E2' OR evidence_tier IN ('E2', 'E3')
            ORDER BY queue_id ASC
            """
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

    dedup: dict[tuple[str, str, str, str, int], E2Candidate] = {}
    for row in e2_rows:
        key = (
            str(row["target_protocol"]),
            str(row["target_module"]),
            str(row["target_function"]),
            str(row["property_id"]),
            int(row["checkpoint"]),
        )
        if key in dedup:
            dedup[key].queue_ids.append(int(row["queue_id"]))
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
        )

    candidates = list(dedup.values())
    seen_targets = {(c.target_module, c.target_function) for c in candidates}
    added_sat = 0
    for srow in sat_rows:
        if added_sat >= max_extra_sat_witnesses:
            break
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
# Candidate-Specific PTB + Patched-Control Construction
# ---------------------------------------------------------------------------


def _resolve_package_id(candidate: E2Candidate) -> str:
    """Resolve a 32-byte Sui package ID from candidate metadata or canonical registry."""
    digest = candidate.package_digest.strip()
    if digest.startswith("0x") and _HEX_RE.fullmatch(digest):
        return "0x" + decode_sui_address_32(digest).hex()
    key = f"{candidate.target_protocol}::{candidate.target_module}::{candidate.target_function}".lower()
    if "supra" in key:
        return SCALLOP_SUPRA_RULE_PACKAGE_ID
    if "switchboard" in key:
        return SCALLOP_SWITCHBOARD_RULE_PACKAGE_ID
    if "pyth" in key:
        return PYTH_PACKAGE_ID
    if "scallop" in key:
        return SCALLOP_PROTOCOL_PACKAGE_ID
    return SCALLOP_X_ORACLE_PACKAGE_ID


def build_candidate_and_control_ptbs(
    candidate: E2Candidate,
    *,
    resolved_objects: Mapping[str, Mapping[str, Any]],
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
) -> tuple[bytes, bytes, dict[str, Any]]:
    """Build (candidate_tx_bcs, patched_control_tx_bcs, build_meta) deterministically."""
    pkg_id = _resolve_package_id(candidate)
    clock_info = resolved_objects.get("clock_0x6", {})
    clock_ver = int(clock_info.get("initial_shared_version") or 1)
    pyth_state_info = resolved_objects.get("pyth_state", {})
    pyth_state_ver = int(
        pyth_state_info.get("initial_shared_version") or pyth_state_info.get("version") or 1
    )
    pyth_sui_info = resolved_objects.get("pyth_sui_usd", {})
    pyth_sui_ver = int(
        pyth_sui_info.get("initial_shared_version") or pyth_sui_info.get("version") or 1
    )

    witness_bytes = (
        bytes.fromhex(candidate.witness_bcs_hex)
        if candidate.witness_bcs_hex
        else struct.pack("<Q", 0)
    )
    key = f"{candidate.target_protocol}::{candidate.target_module}::{candidate.target_function}".lower()

    if "supra" in key and "set_price" in key:
        # Supra::rule::set_price(&mut XOraclePriceUpdateRequest<CoinType>, &SupraOracleHolder, &SupraRegistry, &Clock)
        inputs = [
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
            CallArgPure(witness_bytes[:32]),
        ]
        cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "rule",
            function=candidate.target_function or "set_price",
            type_arguments=("0x2::sui::SUI",),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1)),
        )
        ctrl_inputs = [
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
            CallArgPure(struct.pack("<Q", 1)),
        ]
        ctrl_cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "rule",
            function=candidate.target_function or "set_price",
            type_arguments=("0x2::sui::SUI",),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1)),
        )
        template = "supra_rule_set_price"
    elif "switchboard" in key and "assert_price_not_stale" in key:
        inputs = [
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
            CallArgPure(witness_bytes[:32]),
        ]
        cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "rule",
            function=candidate.target_function or "assert_price_not_stale",
            type_arguments=(),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1)),
        )
        ctrl_inputs = [
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
            CallArgPure(struct.pack("<Q", 0)),
        ]
        ctrl_cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "rule",
            function=candidate.target_function or "assert_price_not_stale",
            type_arguments=(),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1)),
        )
        template = "switchboard_rule_assert_price_not_stale"
    elif "pyth" in key and "new_price_info_object" in key:
        inputs = [
            CallArgSharedObject(PYTH_STATE_OBJECT_ID, pyth_state_ver, mutable=False),
            CallArgSharedObject(PYTH_SUI_USD_PRICE_INFO_OBJECT_ID, pyth_sui_ver, mutable=False),
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
        ]
        cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "price_info",
            function=candidate.target_function or "new_price_info_object",
            type_arguments=(),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1), PtbArgument("input", 2)),
        )
        ctrl_inputs = [
            CallArgSharedObject(PYTH_STATE_OBJECT_ID, pyth_state_ver, mutable=False),
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
        ]
        ctrl_cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module or "price_info",
            function=candidate.target_function or "new_price_info_object",
            type_arguments=(),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1)),
        )
        template = "pyth_new_price_info_object"
    else:
        inputs = [
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
            CallArgPure(witness_bytes[:32]),
        ]
        cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module,
            function=candidate.target_function,
            type_arguments=(),
            arguments=(PtbArgument("input", 0), PtbArgument("input", 1)),
        )
        ctrl_inputs = [
            CallArgSharedObject(SUI_CLOCK_OBJECT_ID, clock_ver, mutable=False),
        ]
        ctrl_cmd = MoveCallCommand(
            package_id=pkg_id,
            module=candidate.target_module,
            function=candidate.target_function,
            type_arguments=(),
            arguments=(PtbArgument("input", 0),),
        )
        template = "generic_move_call"

    cand_bcs = build_unsigned_transaction_data_v1(
        inputs=inputs, commands=[cmd], sender=sender
    )
    ctrl_bcs = build_unsigned_transaction_data_v1(
        inputs=ctrl_inputs, commands=[ctrl_cmd], sender=sender
    )
    meta = {
        "template": template,
        "resolved_package_id": pkg_id,
        "candidate_bcs_len": len(cand_bcs),
        "candidate_bcs_sha256": hashlib.sha256(cand_bcs).hexdigest(),
        "patched_control_bcs_len": len(ctrl_bcs),
        "patched_control_bcs_sha256": hashlib.sha256(ctrl_bcs).hexdigest(),
    }
    return cand_bcs, ctrl_bcs, meta


# ---------------------------------------------------------------------------
# End-to-End Verification Runner
# ---------------------------------------------------------------------------


def verify_candidates_on_parallax(
    *,
    db_path: Path,
    endpoint: str = "127.0.0.1:9005",
    sender: str = DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    max_extra_sat: int = 3,
    client: LocalParallaxGrpcClient | None = None,
) -> dict[str, Any]:
    """Run read-only E2 + SAT witness verification against local PARALLAX :9005."""
    valid_endpoint = validate_local_endpoint(endpoint)
    grpc_client = client or LocalParallaxGrpcClient(valid_endpoint)

    candidates, db_stats = load_e2_candidates_readonly(
        db_path, max_extra_sat_witnesses=max_extra_sat
    )

    try:
        service_info = grpc_client.get_service_info()
    except Exception as exc:
        service_info = {"error": f"{type(exc).__name__}: {exc}"}

    probe_ids = {
        "clock_0x6": SUI_CLOCK_OBJECT_ID,
        "sui_system_0x5": SUI_SYSTEM_STATE_OBJECT_ID,
        "pyth_package": PYTH_PACKAGE_ID,
        "pyth_state": PYTH_STATE_OBJECT_ID,
        "pyth_sui_usd": PYTH_SUI_USD_PRICE_INFO_OBJECT_ID,
        "scallop_protocol_pkg": SCALLOP_PROTOCOL_PACKAGE_ID,
        "scallop_supra_rule_pkg": SCALLOP_SUPRA_RULE_PACKAGE_ID,
        "scallop_switchboard_rule_pkg": SCALLOP_SWITCHBOARD_RULE_PACKAGE_ID,
    }
    resolved_objects: dict[str, dict[str, Any]] = {}
    for label, oid in probe_ids.items():
        obj = grpc_client.get_object(oid)
        resolved_objects[label] = obj

    pyth_sui_raw = resolved_objects["pyth_sui_usd"].get("contents")
    live_sui_usd = parse_pyth_bcs_149_price_usd(
        pyth_sui_raw if isinstance(pyth_sui_raw, bytes) else None
    )
    sui_price_source = "live_149b_pyth_9005" if live_sui_usd is not None else "fallback_2.15_usd"
    sui_price_usd = live_sui_usd if live_sui_usd is not None else 2.15

    receipts: list[dict[str, Any]] = []
    for cand in candidates:
        cand_bcs, ctrl_bcs, build_meta = build_candidate_and_control_ptbs(
            cand, resolved_objects=resolved_objects, sender=sender
        )
        sim_cand = grpc_client.simulate_transaction(cand_bcs, sender=sender)
        sim_ctrl = grpc_client.simulate_transaction(ctrl_bcs, sender=sender)

        net_delta_usd = compute_sender_net_delta_usd(
            sim_cand["balance_changes"], sender=sender, sui_price_usd=sui_price_usd
        )
        ctrl_net_delta_usd = compute_sender_net_delta_usd(
            sim_ctrl["balance_changes"], sender=sender, sui_price_usd=sui_price_usd
        )
        patched_zero_loss = ctrl_net_delta_usd <= 0.0 and sim_ctrl["grpc_ok"]
        e3_eligible = bool(
            sim_cand["grpc_ok"]
            and sim_cand["execution_status"] == "SUCCESS"
            and net_delta_usd > E3_MIN_NET_DELTA_USD
            and patched_zero_loss
        )

        receipts.append({
            "queue_ids": cand.queue_ids,
            "job_id": cand.job_id,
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
            "patched_control": {
                "execution_status": sim_ctrl["execution_status"],
                "abort_code": sim_ctrl["abort_code"],
                "error_description": sim_ctrl["error_description"],
                "gas_used_mist": sim_ctrl["gas_used_mist"],
                "net_delta_usd": ctrl_net_delta_usd,
                "patched_zero_loss": patched_zero_loss,
            },
            "e3_eligible": e3_eligible,
        })

    # Strip raw bytes before JSON serialization.
    objects_summary = {
        k: {key: val for key, val in v.items() if key != "contents"}
        for k, v in resolved_objects.items()
    }
    return {
        "schema_version": "pkg59.parallax_e2_verification.v1",
        "endpoint": valid_endpoint,
        "sender": sender,
        "sui_price_usd": sui_price_usd,
        "sui_price_source": sui_price_source,
        "service_info": service_info,
        "db_stats": db_stats,
        "onchain_objects": objects_summary,
        "receipts": receipts,
        "summary": {
            "total_simulated": len(receipts),
            "execution_success_count": sum(1 for r in receipts if r["execution_status"] == "SUCCESS"),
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
        description="PKG-59: Construct BCS TransactionData::V1 PTBs and simulate E2 candidates on local PARALLAX :9005."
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
        default="127.0.0.1:9005",
        help="Local PARALLAX gRPC endpoint (127.0.0.1:9005 or 127.0.0.1:9002 only).",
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
        default=3,
        help="Maximum additional grounded SAT witnesses from ipc_smt_witnesses to simulate.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional output path for JSON receipt report.",
    )
    args = parser.parse_args(argv)

    result = verify_candidates_on_parallax(
        db_path=args.db_path,
        endpoint=args.endpoint,
        sender=args.sender,
        max_extra_sat=args.max_extra_sat,
    )
    rendered = json.dumps(result, indent=2)
    if args.json_out is not None:
        out_path = validate_safe_path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
