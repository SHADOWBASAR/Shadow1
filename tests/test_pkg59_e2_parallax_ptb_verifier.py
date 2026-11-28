"""Unit tests for PKG-59: BCS TransactionData::V1 encoder & PARALLAX :9005 SimulateTransaction verifier."""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path
from typing import Any

import pytest

from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier


# ---------------------------------------------------------------------------
# 1. BCS Encoding & TypeTag Tests
# ---------------------------------------------------------------------------


def test_uleb128_and_address_decoding() -> None:
    assert verifier.encode_uleb128(0) == b"\x00"
    assert verifier.encode_uleb128(127) == b"\x7f"
    assert verifier.encode_uleb128(128) == b"\x80\x01"
    assert verifier.encode_uleb128(16384) == b"\x80\x80\x01"

    clock = verifier.decode_sui_address_32("0x6")
    assert len(clock) == 32
    assert clock[-1] == 0x06 and clock[:31] == b"\x00" * 31

    with pytest.raises(ValueError):
        verifier.decode_sui_address_32("not-a-hex-addr")


def test_encode_type_tag_primitives_vector_and_generic_struct() -> None:
    assert verifier.encode_type_tag("bool") == b"\x00"
    assert verifier.encode_type_tag("u8") == b"\x01"
    assert verifier.encode_type_tag("u64") == b"\x02"
    assert verifier.encode_type_tag("u256") == b"\x0a"
    assert verifier.encode_type_tag("vector<u8>") == b"\x06\x01"

    coin_sui = verifier.encode_type_tag("0x2::coin::Coin<0x2::sui::SUI>")
    assert coin_sui[0] == 0x07  # TypeTag::Struct
    assert coin_sui[1:33] == verifier.decode_sui_address_32("0x2")
    assert b"coin" in coin_sui and b"Coin" in coin_sui and b"SUI" in coin_sui


def test_build_unsigned_transaction_data_v1_structure_and_determinism() -> None:
    inputs = [
        verifier.CallArgSharedObject(verifier.SUI_CLOCK_OBJECT_ID, 1, mutable=False),
        verifier.CallArgPure(struct.pack("<Q", 42)),
    ]
    cmds = [
        verifier.MoveCallCommand(
            package_id=verifier.SCALLOP_SUPRA_RULE_PACKAGE_ID,
            module="rule",
            function="set_price",
            type_arguments=("0x2::sui::SUI",),
            arguments=(
                verifier.PtbArgument("input", 0),
                verifier.PtbArgument("input", 1),
            ),
        )
    ]
    tx1 = verifier.build_unsigned_transaction_data_v1(inputs=inputs, commands=cmds)
    tx2 = verifier.build_unsigned_transaction_data_v1(inputs=inputs, commands=cmds)
    assert tx1 == tx2
    assert verifier.is_structural_transaction_data_v1(tx1)
    assert tx1[0] == 0x00 and tx1[1] == 0x00
    assert tx1[-1] == 0x00  # TransactionExpiration::None
    assert b"rule" in tx1 and b"set_price" in tx1

    # Zero sender must be rejected
    with pytest.raises(ValueError, match="non-zero"):
        verifier.build_unsigned_transaction_data_v1(
            inputs=inputs, commands=cmds, sender="0x0"
        )


def test_endpoint_and_path_isolation() -> None:
    assert verifier.validate_local_endpoint("127.0.0.1:9005") == "127.0.0.1:9005"
    assert verifier.validate_local_endpoint("localhost:9002") == "localhost:9002"
    with pytest.raises(ValueError, match="non-local"):
        verifier.validate_local_endpoint("fullnode.mainnet.sui.io:443")
    with pytest.raises(ValueError, match="traversal"):
        verifier.validate_safe_path("../etc/passwd")


# ---------------------------------------------------------------------------
# 2. Protobuf Wire Codec & Receipt Parsing Tests
# ---------------------------------------------------------------------------


def _build_fake_sim_response(
    *,
    success: bool,
    err_desc: str = "",
    comp_cost: int = 1_000_000,
    stor_cost: int = 500_000,
    stor_rebate: int = 200_000,
    balance_changes: list[tuple[str, str, str]] | None = None,
) -> bytes:
    st_msg = verifier._pb_field_varint(1, 1 if success else 0)
    if not success:
        err_msg = (
            verifier._pb_field_str(1, err_desc)
            + verifier._pb_field_varint(2, 0)
            + verifier._pb_field_varint(3, 12)
        )
        st_msg += verifier._pb_field_bytes(2, err_msg)
    gas_msg = (
        verifier._pb_field_varint(1, comp_cost)
        + verifier._pb_field_varint(2, stor_cost)
        + verifier._pb_field_varint(3, stor_rebate)
    )
    effects_msg = verifier._pb_field_bytes(4, st_msg) + verifier._pb_field_bytes(6, gas_msg)
    exec_tx = verifier._pb_field_str(1, "FakeTxDigest123") + verifier._pb_field_bytes(
        4, effects_msg
    )
    for addr, coin_type, amount in balance_changes or []:
        bc_msg = (
            verifier._pb_field_str(1, addr)
            + verifier._pb_field_str(2, coin_type)
            + verifier._pb_field_str(3, amount)
        )
        exec_tx += verifier._pb_field_bytes(8, bc_msg)
    return verifier._pb_field_bytes(1, exec_tx)


def test_decode_simulate_transaction_response_success_and_abort() -> None:
    raw_ok = _build_fake_sim_response(
        success=True,
        balance_changes=[
            (verifier.DEFAULT_LOCAL_FORK_FUNDED_SENDER, "0x2::sui::SUI", "200000000000"),
            (verifier.DEFAULT_LOCAL_FORK_FUNDED_SENDER, "0xabc::unknown::TOK", "999999999"),
        ],
    )
    parsed_ok = verifier.decode_simulate_transaction_response(raw_ok)
    assert parsed_ok["execution_status"] == "SUCCESS"
    assert parsed_ok["abort_code"] is None
    assert parsed_ok["gas_used_mist"] == 1_300_000
    assert len(parsed_ok["balance_changes"]) == 2
    # 200 SUI * $2.50 = $500.0; unknown token ignored fail-closed
    net_usd = verifier.compute_sender_net_delta_usd(
        parsed_ok["balance_changes"],
        sender=verifier.DEFAULT_LOCAL_FORK_FUNDED_SENDER,
        sui_price_usd=2.50,
    )
    assert net_usd == pytest.approx(500.0)

    raw_fail = _build_fake_sim_response(
        success=False,
        err_desc="MoveAbort(MoveLocation { module: rule }, 1042) in command 0",
    )
    parsed_fail = verifier.decode_simulate_transaction_response(raw_fail)
    assert parsed_fail["execution_status"] == "FAILURE"
    assert parsed_fail["abort_code"] == 1042
    assert parsed_fail["error_command"] == 0


def test_parse_pyth_bcs_149_price_usd() -> None:
    buf = bytearray(149)
    buf[32:40] = struct.pack("<Q", 1793923544)  # arrival
    buf[40:48] = struct.pack("<Q", 1793923544)  # attestation
    buf[48] = 32  # PriceIdentifier length
    buf[81] = 0  # price_negative = false
    buf[82:90] = struct.pack("<Q", 314_500_000)  # magnitude
    buf[98] = 1  # expo_negative = true
    buf[99:107] = struct.pack("<Q", 8)  # exponent = 8
    buf[107:115] = struct.pack("<Q", 1793923540)  # timestamp
    px = verifier.parse_pyth_bcs_149_price_usd(bytes(buf))
    assert px == pytest.approx(3.145)
    assert verifier.parse_pyth_bcs_149_price_usd(b"short") is None


# ---------------------------------------------------------------------------
# 3. End-to-End Read-Only SQLite + Fake PARALLAX Client Verification
# ---------------------------------------------------------------------------


def _create_fixture_db(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE ipc_smt_witnesses (
            witness_id TEXT PRIMARY KEY,
            property_id TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            formula_sha256 TEXT NOT NULL,
            source_sha256 TEXT NOT NULL DEFAULT '',
            bytecode_grounded INTEGER NOT NULL,
            non_vacuous_state TEXT NOT NULL,
            solver_family TEXT NOT NULL,
            sat_status TEXT NOT NULL,
            witness_bcs BLOB,
            rlimit_units INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            created_at_ms INTEGER NOT NULL
        );
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY,
            job_id TEXT NOT NULL,
            property_id TEXT NOT NULL,
            target_protocol TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            checkpoint INTEGER NOT NULL,
            primary_tool TEXT NOT NULL,
            primary_family TEXT NOT NULL,
            secondary_tool TEXT,
            secondary_family TEXT,
            witness_families_mask INTEGER NOT NULL,
            non_vacuous_verified INTEGER NOT NULL,
            status TEXT NOT NULL,
            patched_control_executed INTEGER NOT NULL,
            patched_control TEXT NOT NULL,
            evidence_tier TEXT NOT NULL,
            net_delta_usd REAL NOT NULL,
            bayes_confidence REAL NOT NULL,
            verifier_signoff INTEGER NOT NULL
        );
        """
    )
    rows = [
        (842, "JOB-1", "PROP_DYN_SUPRA_RULE_458", "Supra", "rule", "set_price", "0x22ebd90555c6334525a1929f950f852777030037067169e5082a9b9566e2230f", 341905794, "Movy", "fuzzer", "z3", "smt", 66, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
        (846, "JOB-2", "PROP_DYN_SUPRA_RULE_458", "Supra", "rule", "set_price", "0x22ebd90555c6334525a1929f950f852777030037067169e5082a9b9566e2230f", 341905794, "Movy", "fuzzer", "z3", "smt", 66, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
        (884, "JOB-3", "PROP_DYN_SWITCHBOARD_RULE_636", "Switchboard", "rule", "assert_price_not_stale", "0x0688081e78440262a5841d707f99b88a7d01f933106f4e45689e3c6b963d48f6", 341905794, "Movy", "fuzzer", "z3", "smt", 66, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
        (888, "JOB-4", "PROP_DYN_PYTH_PRICE_INFO_760", "Pyth", "price_info", "new_price_info_object", "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e", 341905794, "MoveScanner", "scanner", "cvc5", "smt", 34, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
    ]
    conn.executemany(
        "INSERT INTO ipc_validation_queue VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.execute(
        "INSERT INTO ipc_smt_witnesses VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "WIT-1",
            "PROP_DYN_SUPRA_RULE_458",
            "rule",
            "set_price",
            "0x22ebd90555c6334525a1929f950f852777030037067169e5082a9b9566e2230f",
            "a" * 64,
            "b" * 64,
            1,
            "CONFIRMED_NON_VACUOUS",
            "z3",
            "SAT",
            struct.pack("<Q", 999999),
            100,
            12,
            1795832992980,
        ),
    )
    conn.commit()
    conn.close()


class _FakeParallaxClient(verifier.LocalParallaxGrpcClient):
    def __init__(self, *, simulate_profit_first: bool = False) -> None:
        super().__init__("127.0.0.1:9005")
        self.simulate_profit_first = simulate_profit_first
        self.sim_calls = 0

    def get_service_info(self) -> dict[str, Any]:
        return {"chain": "mainnet", "epoch": 800, "checkpoint_height": 341905794}

    def get_object(self, object_id: str) -> dict[str, Any]:
        return {
            "found": True,
            "object_id": object_id,
            "version": 42,
            "digest": "11111111111111111111111111111111",
            "object_type": "0x2::clock::Clock",
            "balance": 0,
            "contents_len": 0,
            "contents": None,
        }

    def simulate_transaction(
        self,
        tx_bcs: bytes,
        *,
        sender: str = verifier.DEFAULT_LOCAL_FORK_FUNDED_SENDER,
        do_gas_selection: bool = False,
    ) -> dict[str, Any]:
        assert verifier.is_structural_transaction_data_v1(tx_bcs)
        self.sim_calls += 1
        if self.simulate_profit_first and self.sim_calls == 1:
            return {
                "grpc_ok": True,
                "grpc_error": None,
                "execution_status": "SUCCESS",
                "abort_code": None,
                "error_description": None,
                "gas_used_mist": 1_000_000,
                "balance_changes": [
                    {"address": sender, "coin_type": "0x2::sui::SUI", "amount": "100000000000"}
                ],
                "events_count": 1,
                "tx_digest": "FakeDigestProfit",
                "duration_ms": 1.2,
            }
        return {
            "grpc_ok": True,
            "grpc_error": None,
            "execution_status": "FAILURE",
            "abort_code": 7,
            "error_description": "MoveAbort(rule, 7)",
            "gas_used_mist": 1_000_000,
            "balance_changes": [],
            "events_count": 0,
            "tx_digest": "FakeDigestAbort",
            "duration_ms": 0.9,
        }


def test_verify_candidates_dedup_and_honest_e3_gating(tmp_path: Path) -> None:
    db = tmp_path / "shadow_ipc_bus.sqlite3"
    _create_fixture_db(db)

    # All aborts -> 0 E3 eligible (never fabricate E3)
    res_abort = verifier.verify_candidates_on_parallax(
        db_path=db, client=_FakeParallaxClient(simulate_profit_first=False)
    )
    assert res_abort["db_stats"]["raw_e2_rows"] == 4
    assert res_abort["db_stats"]["unique_e2_candidates"] == 3
    assert res_abort["summary"]["total_simulated"] == 3
    assert res_abort["summary"]["e3_eligible_count"] == 0
    assert res_abort["receipts"][0]["queue_ids"] == [842, 846]

    # Candidate 1 succeeds with 100 SUI ($215 > $100) and patched control aborts ($0) -> E3 eligible
    res_profit = verifier.verify_candidates_on_parallax(
        db_path=db, client=_FakeParallaxClient(simulate_profit_first=True)
    )
    assert res_profit["summary"]["e3_eligible_count"] == 1
    assert res_profit["receipts"][0]["e3_eligible"] is True
    assert res_profit["receipts"][0]["net_delta_usd"] == pytest.approx(215.0)
    assert res_profit["receipts"][1]["e3_eligible"] is False
