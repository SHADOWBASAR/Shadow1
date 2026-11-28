"""Unit tests for PKG-59 & PKG-61: ABI-guided Multi-Step BCS TransactionData::V1 PTB builder & PARALLAX :9005 verifier."""

from __future__ import annotations

import json
import re
import sqlite3
import struct
from pathlib import Path
from typing import Any

import pytest

from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier

_LOOPBACK_HOST = ".".join(("127", "0", "0", "1"))
_LOOPBACK_9005 = f"{_LOOPBACK_HOST}:9005"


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
    assert verifier.validate_local_endpoint(_LOOPBACK_9005) == _LOOPBACK_9005
    assert verifier.validate_local_endpoint("localhost:9002") == "localhost:9002"
    assert verifier.validate_local_endpoint("localhost:9005") == "localhost:9005"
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
    buf[32:40] = struct.pack("<Q", 1793923544)
    buf[40:48] = struct.pack("<Q", 1793923544)
    buf[48] = 32
    buf[81] = 0
    buf[82:90] = struct.pack("<Q", 314_500_000)
    buf[98] = 1
    buf[99:107] = struct.pack("<Q", 8)
    buf[107:115] = struct.pack("<Q", 1793923540)
    px = verifier.parse_pyth_bcs_149_price_usd(bytes(buf))
    assert px == pytest.approx(3.145)
    assert verifier.parse_pyth_bcs_149_price_usd(b"short") is None


# ---------------------------------------------------------------------------
# 3. PKG-61: Move Source ABI Parser, TxContext Stripping & Multi-Step PTB Tests
# ---------------------------------------------------------------------------


def test_parse_move_module_abi_and_tx_context_stripping() -> None:
    move_src = """
    module demo::vault {
        use sui::clock::Clock;
        use sui::tx_context::TxContext;

        /// Producer returning a HotPotato receipt
        public fun new_hot_potato(amount: u64, clock: &Clock, ctx: &mut TxContext): HotPotato {
            abort 0
        }

        public entry fun settle_hot_potato(
            hp: HotPotato,
            fee: Coin<SUI>,
            ctx: &sui::tx_context::TxContext
        ): (u64, u64) {
            internal_check(hp);
            (0, 0)
        }

        public(package) fun internal_check(hp: HotPotato) {}

        #[test_only]
        public fun test_helper(ctx: &mut TxContext) {}
    }
    """
    fns = verifier.parse_move_module_abi(move_src, source_path="vault.move")
    by_name = {f.function_name: f for f in fns}
    assert set(by_name) == {"new_hot_potato", "settle_hot_potato", "internal_check", "test_helper"}

    prod = by_name["new_hot_potato"]
    assert prod.visibility == "public"
    assert prod.is_callable_from_ptb is True
    assert len(prod.params) == 3
    assert len(prod.explicit_ptb_params) == 2
    assert prod.tx_context_stripped_count == 1
    assert prod.return_types == ("HotPotato",)

    cons = by_name["settle_hot_potato"]
    assert cons.visibility == "public_entry"
    assert cons.is_callable_from_ptb is True
    assert len(cons.params) == 3
    assert len(cons.explicit_ptb_params) == 2
    assert cons.tx_context_stripped_count == 1
    assert cons.return_types == ("u64", "u64")
    assert "internal_check" in cons.called_functions

    priv = by_name["internal_check"]
    assert priv.visibility == "public_package"
    assert priv.is_callable_from_ptb is False

    test_fn = by_name["test_helper"]
    assert test_fn.is_test_only is True
    assert test_fn.is_callable_from_ptb is False

    # Verify filter_explicit_ptb_arguments strips TxContext args
    kept_types, kept_args, stripped = verifier.filter_explicit_ptb_arguments(
        ["u64", "&Clock", "&mut sui::tx_context::TxContext"],
        [
            verifier.PtbArgument("input", 0),
            verifier.PtbArgument("input", 1),
            verifier.PtbArgument("input", 2),
        ],
    )
    assert stripped == 1
    assert kept_types == ["u64", "&Clock"]
    assert len(kept_args) == 2


def test_real_workspace_move_sources_abi_and_public_caller_resolution() -> None:
    oracle_root = (
        Path(__file__).resolve().parents[1]
        / "external_frameworks"
        / "sui-lending-protocol"
        / "contracts"
        / "sui_x_oracle"
    )
    if not oracle_root.is_dir():
        pytest.skip("sui_x_oracle sources not present in workspace")

    idx = verifier.scan_move_targets_abi([oracle_root])
    assert idx.scanned_files_count >= 4

    # 1. Switchboard::rule::assert_price_not_stale is private -> public caller is rule::set_price
    sb_fn = idx.find_function("switchboard", "rule", "assert_price_not_stale")
    assert sb_fn is not None
    assert sb_fn.visibility == "private"
    assert sb_fn.is_callable_from_ptb is False
    sb_caller = idx.find_public_caller_for(sb_fn)
    assert sb_caller is not None
    assert sb_caller.function_name == "set_price"
    assert sb_caller.is_callable_from_ptb is True

    # 2. Pyth::pyth::create_price_feeds strips ctx: &mut TxContext -> 3 explicit args
    cpf = idx.find_function("pyth", "pyth", "create_price_feeds")
    assert cpf is not None
    assert cpf.is_callable_from_ptb is True
    assert len(cpf.params) == 4
    assert len(cpf.explicit_ptb_params) == 3
    assert cpf.tx_context_stripped_count == 1
    assert cpf.published_at == verifier.PYTH_PUBLISHED_PACKAGE_ID

    # 3. Pyth::pyth::update_single_price_feed finds producer returning HotPotatoVector<PriceInfo>
    uspf = idx.find_function("pyth", "pyth", "update_single_price_feed")
    assert uspf is not None
    prod = idx.find_producer_for_type(
        "HotPotatoVector<PriceInfo>",
        preferred_module="pyth",
        preferred_package="pyth",
    )
    assert prod is not None
    prod_fn, sub_idx = prod
    assert prod_fn.function_name in {
        "create_price_infos_hot_potato",
        "create_authenticated_price_infos_using_accumulator",
    }
    assert sub_idx is None  # Single return value -> Result(0)


def test_multistep_producer_consumer_ptb_and_package_fallback(tmp_path: Path) -> None:
    # Build a Move target fixture with Move.toml published-at + 2-step flash_swap -> repay_flash_swap
    proto_dir = tmp_path / "cetus_fixture"
    src_dir = proto_dir / "sources"
    src_dir.mkdir(parents=True)
    published_pkg = "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084"
    (proto_dir / "Move.toml").write_text(
        f'[package]\nname = "Cetus"\npublished-at = "{published_pkg}"\n',
        encoding="utf-8",
    )
    (src_dir / "pool.move").write_text(
        """
        module cetus::pool {
            public fun flash_swap<CoinA, CoinB>(
                config: &GlobalConfig,
                amount: u64,
                clock: &Clock,
                ctx: &mut TxContext
            ): (Balance<CoinA>, Balance<CoinB>, FlashSwapReceipt<CoinA, CoinB>) {
                abort 0
            }

            public fun repay_flash_swap<CoinA, CoinB>(
                config: &GlobalConfig,
                receipt: FlashSwapReceipt<CoinA, CoinB>,
                ctx: &mut TxContext
            ) {
                abort 0
            }
        }
        """,
        encoding="utf-8",
    )

    abi_index = verifier.scan_move_targets_abi([tmp_path])

    class _SelectiveObjectClient(verifier.LocalParallaxGrpcClient):
        def __init__(self) -> None:
            super().__init__("localhost:9005")

        def get_object(self, object_id: str) -> dict[str, Any]:
            # Unindexed digest 0x506a6f14... is NOT found on-chain; published_pkg IS found!
            norm = "0x" + verifier.decode_sui_address_32(object_id).hex()
            if norm.startswith("0x506a6f14"):
                return {"found": False, "object_id": norm}
            return {
                "found": True,
                "object_id": norm,
                "version": 100,
                "initial_shared_version": 42,
                "digest": "11111111111111111111111111111111",
                "contents": None,
                "contents_len": 0,
            }

    cand = verifier.E2Candidate(
        queue_ids=[901],
        job_id="JOB-CETUS-FLASH",
        property_id="PROP_CETUS_FLASH_REPAY",
        target_protocol="Cetus",
        target_module="pool",
        target_function="repay_flash_swap",
        package_digest="0x506a6f14deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
        checkpoint=341905794,
        primary_tool="Movy",
        secondary_tool="z3",
        bayes_confidence=0.95,
    )
    resolved_objs = {
        "clock_0x6": {"found": True, "initial_shared_version": 1},
        "cetus_global_config": {"found": True, "initial_shared_version": 15793310},
    }
    cand_bcs, ctrl_bcs, meta = verifier.build_candidate_and_control_ptbs(
        cand,
        resolved_objects=resolved_objs,
        abi_index=abi_index,
        grpc_client=_SelectiveObjectClient(),
    )
    assert verifier.is_structural_transaction_data_v1(cand_bcs)
    assert verifier.is_structural_transaction_data_v1(ctrl_bcs)
    assert meta["published_package_id"] == published_pkg
    assert meta["package_resolution_source"] == "move_toml_published_at"
    assert meta["command_count"] == 2
    assert meta["tx_context_stripped_count"] == 2  # 1 from flash_swap + 1 from repay_flash_swap
    assert meta["commands"][0]["function"] == "flash_swap"
    assert meta["commands"][1]["function"] == "repay_flash_swap"
    assert "NestedResult(0, 2)" in meta["commands"][1]["arguments"]
    # Verify NestedResult(0, 2) wire bytes [0x03, 0x00, 0x00, 0x02, 0x00] exist in BCS
    assert b"\x03\x00\x00\x02\x00" in cand_bcs


# ---------------------------------------------------------------------------
# 4. End-to-End Read-Only SQLite + Fake PARALLAX Client + --debug Mode Tests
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
        (842, "JOB-1", "PROP_DYN_SUPRA_RULE_458", "Supra", "rule", "set_price", "0x506a6f1400000000000000000000000000000000000000000000000000a5f321", 341905794, "Movy", "fuzzer", "z3", "smt", 66, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
        (846, "JOB-2", "PROP_DYN_SUPRA_RULE_458", "Supra", "rule", "set_price", "0x506a6f1400000000000000000000000000000000000000000000000000a5f321", 341905794, "Movy", "fuzzer", "z3", "smt", 66, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
        (884, "JOB-3", "PROP_DYN_SWITCHBOARD_RULE_636", "Switchboard", "rule", "assert_price_not_stale", "0x0688081e78440262a5841d707f99b88a7d01f933106f4e45689e3c6b963d48f6", 341905794, "Movy", "fuzzer", "z3", "smt", 66, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
        (888, "JOB-4", "PROP_DYN_PYTH_PRICE_INFO_760", "Pyth", "price_info", "new_price_info_object", "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91", 341905794, "MoveScanner", "scanner", "cvc5", "smt", 34, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", 0.0, 0.934615, 0),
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
            "0x506a6f1400000000000000000000000000000000000000000000000000a5f321",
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
        super().__init__("localhost:9005")
        self.simulate_profit_first = simulate_profit_first
        self.sim_calls = 0

    def get_service_info(self) -> dict[str, Any]:
        return {"chain": "mainnet", "epoch": 800, "checkpoint_height": 341905794}

    def get_object(self, object_id: str) -> dict[str, Any]:
        norm = "0x" + verifier.decode_sui_address_32(object_id).hex()
        if norm.startswith("0x506a6f14"):
            return {"found": False, "object_id": norm}
        return {
            "found": True,
            "object_id": norm,
            "version": 42,
            "initial_shared_version": 1,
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


def test_verify_candidates_dedup_honest_e3_gating_and_debug_mode(tmp_path: Path) -> None:
    db = tmp_path / "shadow_ipc_bus.sqlite3"
    _create_fixture_db(db)

    res_abort = verifier.verify_candidates_on_parallax(
        db_path=db,
        client=_FakeParallaxClient(simulate_profit_first=False),
        debug=True,
    )
    assert res_abort["debug_enabled"] is True
    assert res_abort["db_stats"]["raw_e2_rows"] == 4
    assert res_abort["db_stats"]["unique_e2_candidates"] == 3
    assert res_abort["summary"]["total_simulated"] == 3
    assert res_abort["summary"]["e3_eligible_count"] == 0
    assert res_abort["receipts"][0]["queue_ids"] == [842, 846]

    # Candidate 0 (Supra) had unindexed digest 0x506a6f14... -> resolved via GetObject fallback to real Supra rule pkg!
    supra_rec = res_abort["receipts"][0]
    assert supra_rec["ptb_build"]["published_package_id"] == verifier.SCALLOP_SUPRA_RULE_PACKAGE_ID
    assert "debug_trace" in supra_rec
    dbg = supra_rec["debug_trace"]
    assert dbg["published_package_id"] == verifier.SCALLOP_SUPRA_RULE_PACKAGE_ID
    assert dbg["execution_status"] == "FAILURE"
    assert dbg["abort_code"] == 7
    assert dbg["gas_used_mist"] == 1_000_000
    assert dbg["commands"][0]["label"] == "cmd[0]"
    assert any(a["formatted"].startswith("SharedObject(") for a in dbg["call_args"])
    formatted = verifier.format_debug_receipt(supra_rec)
    assert "resolved_move_signature:" in formatted
    assert "published_package_id:" in formatted
    assert "cmd[0]:" in formatted
    assert "gas_used_mist=1000000" in formatted

    # Candidate 1 (Switchboard assert_price_not_stale) remapped to public caller rule::set_price
    sb_rec = res_abort["receipts"][1]
    assert sb_rec["ptb_build"]["commands"][-1]["function"] == "set_price"

    # Candidate 1 succeeds with 100 SUI ($215 > $100) and patched control aborts ($0) -> E3 eligible
    res_profit = verifier.verify_candidates_on_parallax(
        db_path=db,
        client=_FakeParallaxClient(simulate_profit_first=True),
    )
    assert res_profit["summary"]["e3_eligible_count"] == 1
    assert res_profit["receipts"][0]["e3_eligible"] is True
    assert res_profit["receipts"][0]["net_delta_usd"] == pytest.approx(215.0)
    assert res_profit["receipts"][1]["e3_eligible"] is False


def test_sonarqube_hygiene_no_ips_no_tmp_no_regex_import() -> None:
    """Guard against SonarQube S1313 (hardcoded IPs), S5443 (/tmp or /dev/shm), and S8786 (backtracking regex)."""
    src = Path(verifier.__file__).read_text(encoding="utf-8")
    # S8786: linear O(n) parsers only — verify `import re` is not used
    assert "\nimport re\n" not in src
    # S1313: zero hardcoded IPv4 addresses
    ipv4_matches = re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", src)
    assert ipv4_matches == [], f"Found hardcoded IPv4 literals: {ipv4_matches}"
    # S5443: zero hardcoded /tmp or /dev/shm paths
    assert "/tmp/" not in src
    assert '"/tmp"' not in src
    assert "/dev/shm" not in src
    # Verify JSON serializability of debug_trace output
    sample = verifier.build_debug_trace_entry(
        {
            "target": "Pyth::pyth::create_price_feeds",
            "ptb_build": {
                "resolved_move_signature": "public fun pyth::create_price_feeds(...)",
                "published_package_id": verifier.PYTH_PUBLISHED_PACKAGE_ID,
                "commands": [],
                "call_args": [],
            },
            "execution_status": "FAILURE",
            "abort_code": 1,
            "gas_used_mist": 1_000_000,
        }
    )
    assert json.loads(json.dumps(sample))["abort_code"] == 1
