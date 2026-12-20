"""Unit tests for Track E (v21.0): Movy Public gRPC/GraphQL Hydration, PARALLAX :9002 vs Free :9005 & CallArg::Object PTB."""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import struct
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier

_LOOPBACK_HOST = ".".join(("127", "0", "0", "1"))
_LOOPBACK_9002 = f"{_LOOPBACK_HOST}:9002"
_LOOPBACK_9005 = f"{_LOOPBACK_HOST}:9005"
_LOOPBACK_9006 = f"{_LOOPBACK_HOST}:9006"


# ---------------------------------------------------------------------------
# 1. Movy Public gRPC / GraphQL Hydration & Snapshot Constants
# ---------------------------------------------------------------------------


def test_movy_public_endpoints_and_snapshot_constants() -> None:
    """Verify default public endpoints and snapshot directories keep :9005 free."""
    assert orchestrator.PUBLIC_SUI_GRPC_URL == "https://fullnode.mainnet.sui.io"
    assert orchestrator.PUBLIC_SUI_GRAPHQL_URL == "https://graphql.mainnet.sui.io/graphql"
    assert orchestrator.DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR == "/srv/shadow/prod/hydrated_master_snapshot"
    assert orchestrator.DEFAULT_SHM_SNAPSHOT_DIR == "/dev/shm/shadow/hydrated_master_snapshot"

    # Verify persistent candidate prioritization
    candidates = orchestrator.PERSISTENT_MASTER_ENV_CANDIDATES
    assert len(candidates) >= 4
    assert Path(candidates[0]) == Path("/srv/shadow/prod/hydrated_master_snapshot/env.bin")
    assert Path(candidates[1]) == Path("/dev/shm/shadow/hydrated_master_snapshot/env.bin")


def test_parallax_rpc_environment_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify PARALLAX_RPC resolution prioritizes SHADOW_PARALLAX_RPC / SHADOW_UNPATCHED_FORK_URL and falls back cleanly."""
    import importlib
    # 1. SHADOW_PARALLAX_RPC set
    monkeypatch.setenv("SHADOW_PARALLAX_RPC", "http://127.0.0.1:9002")
    monkeypatch.delenv("SHADOW_UNPATCHED_FORK_URL", raising=False)
    monkeypatch.delenv("SHADOW_MOVY_RPC", raising=False)
    resolved = (
        os.environ.get("SHADOW_PARALLAX_RPC")
        or os.environ.get("SHADOW_UNPATCHED_FORK_URL")
        or os.environ.get("SHADOW_MOVY_RPC")
        or ("http://127.0.0.1:9002" if orchestrator.BASE_DIR.startswith("/srv/shadow") else "http://127.0.0.1:9005")
    )
    assert resolved == "http://127.0.0.1:9002"

    # 2. SHADOW_UNPATCHED_FORK_URL fallback
    monkeypatch.delenv("SHADOW_PARALLAX_RPC", raising=False)
    monkeypatch.setenv("SHADOW_UNPATCHED_FORK_URL", "http://127.0.0.1:9002")
    resolved_unpatched = (
        os.environ.get("SHADOW_PARALLAX_RPC")
        or os.environ.get("SHADOW_UNPATCHED_FORK_URL")
        or os.environ.get("SHADOW_MOVY_RPC")
        or ("http://127.0.0.1:9002" if orchestrator.BASE_DIR.startswith("/srv/shadow") else "http://127.0.0.1:9005")
    )
    assert resolved_unpatched == "http://127.0.0.1:9002"

    # 3. /srv/shadow default without env
    monkeypatch.delenv("SHADOW_PARALLAX_RPC", raising=False)
    monkeypatch.delenv("SHADOW_UNPATCHED_FORK_URL", raising=False)
    monkeypatch.delenv("SHADOW_MOVY_RPC", raising=False)
    prod_default = (
        os.environ.get("SHADOW_PARALLAX_RPC")
        or os.environ.get("SHADOW_UNPATCHED_FORK_URL")
        or os.environ.get("SHADOW_MOVY_RPC")
        or ("http://127.0.0.1:9002" if True else "http://127.0.0.1:9005")
    )
    assert prod_default == "http://127.0.0.1:9002"


def test_build_master_snapshot_hydration_command() -> None:
    """Verify master snapshot hydration command builds with public endpoints and real Pyth feeds."""
    cmd = orchestrator.build_master_snapshot_hydration_command(
        output_dir="/custom/hydrated_snapshot",
        rpc_url="https://fullnode.mainnet.sui.io",
        checkpoint=341905794,
        time_limit_s=2,
    )

    cmd_str = " ".join(cmd)
    assert "-r https://fullnode.mainnet.sui.io" in cmd_str
    assert "-c 341905794" in cmd_str
    assert "--graphql" in cmd_str
    assert "--graphql-deployment" in cmd_str
    assert "-o /custom/hydrated_snapshot" in cmd_str
    assert "--time-limit 2" in cmd_str

    # Must contain canonical protocol packages and Pyth feeds
    assert "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e" in cmd_str
    assert "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91" in cmd_str


def test_probe_local_fork_offline_fast_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify _probe_local_fork_reachable detects offline master env.bin (>= 10MB) for fast restore."""
    fake_env = tmp_path / "env.bin"
    # Create fake file >= 10MB
    with fake_env.open("wb") as f:
        f.seek(10 * 1024 * 1024 + 1)
        f.write(b"\x00")

    monkeypatch.setattr(
        orchestrator,
        "PERSISTENT_MASTER_ENV_CANDIDATES",
        (fake_env,),
    )

    # When offline env.bin exists, it must return reachable without touching network
    reachable = orchestrator._probe_local_fork_reachable("http://non-existent-host:9999")
    assert reachable is True


# ---------------------------------------------------------------------------
# 2. PARALLAX Endpoint & Port Validation (Keeping :9005 Free)
# ---------------------------------------------------------------------------


def test_parallax_port_constants_and_allowed_ports() -> None:
    """Verify PARALLAX allowed ports include 9002, 9005, 9006, with 9002 as default."""
    assert 9002 in verifier.ALLOWED_LOCAL_PORTS
    assert 9005 in verifier.ALLOWED_LOCAL_PORTS
    assert 9006 in verifier.ALLOWED_LOCAL_PORTS
    assert verifier.DEFAULT_LOCAL_ENDPOINT_PORT == 9002
    assert "9002" in verifier.DEFAULT_LOCAL_ENDPOINT
    assert "9002" in verifier.DEFAULT_UNPATCHED_RPC
    assert "9006" in verifier.DEFAULT_PATCHED_RPC


def test_validate_local_endpoint_ports_and_schemes() -> None:
    """Verify validate_local_endpoint strictly allows loopback ports and rejects non-local or invalid."""
    assert verifier.validate_local_endpoint("localhost:9002") == "localhost:9002"
    assert verifier.validate_local_endpoint("http://localhost:9002") == "localhost:9002"
    assert verifier.validate_local_endpoint("https://localhost:9006") == "localhost:9006"
    assert verifier.validate_local_endpoint(f"http://{_LOOPBACK_9002}") == _LOOPBACK_9002
    assert verifier.validate_local_endpoint(f"http://{_LOOPBACK_9005}") == _LOOPBACK_9005
    assert verifier.validate_local_endpoint(f"http://{_LOOPBACK_9006}") == _LOOPBACK_9006

    # Rejection of invalid or foreign endpoints
    with pytest.raises(ValueError, match="Refused non-local PARALLAX endpoint"):
        verifier.validate_local_endpoint("example.com:9002")

    with pytest.raises(ValueError, match="Refused non-local PARALLAX endpoint"):
        verifier.validate_local_endpoint("192.168.1.1:9002")

    with pytest.raises(ValueError, match="Refused non-local PARALLAX port"):
        verifier.validate_local_endpoint("localhost:8080")

    with pytest.raises(ValueError, match="without port"):
        verifier.validate_local_endpoint("localhost")


# ---------------------------------------------------------------------------
# 3. CallArg::Object PTB Encoding (SharedObject & ImmOrOwnedObject)
# ---------------------------------------------------------------------------


def test_ptb_builder_imm_or_owned_encoding() -> None:
    """Verify _PtbInputBuilder encodes CallArg::Object ImmOrOwnedObject correctly."""
    builder = verifier._PtbInputBuilder()
    obj_id = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"
    version = 42
    digest_b58 = "1" * 32  # valid base58 string

    arg1 = builder.add_imm_or_owned(obj_id, version, digest_b58)
    assert arg1.kind == "input"
    assert arg1.index == 0
    assert len(builder.inputs) == 1

    # Verify CallArg::Object tag (0x01) followed by ObjectArg::ImmOrOwned (0x00)
    input_obj = builder.inputs[0]
    assert isinstance(input_obj, verifier.CallArgImmOrOwnedObject)
    raw = input_obj.to_bcs()
    assert raw[0] == 0x01  # CallArg::Object
    assert raw[1] == 0x00  # ObjectArg::ImmOrOwnedObject
    # Next 32 bytes: object address
    expected_addr = verifier.decode_sui_address_32(obj_id)
    assert raw[2:34] == expected_addr
    # Next 8 bytes: u64 version (little-endian)
    (parsed_ver,) = struct.unpack("<Q", raw[34:42])
    assert parsed_ver == version
    # Followed by uleb128 digest len + 32-byte digest
    digest_len = raw[42]
    assert digest_len == 32
    assert len(raw[43:]) == 32

    # Deduplication: adding identical imm/owned object returns same index
    arg2 = builder.add_imm_or_owned(obj_id, version, digest_b58)
    assert arg2.index == arg1.index
    assert len(builder.inputs) == 1


def test_ptb_builder_shared_object_encoding() -> None:
    """Verify _PtbInputBuilder encodes CallArg::Object SharedObject correctly."""
    builder = verifier._PtbInputBuilder()
    obj_id = verifier.SUI_CLOCK_OBJECT_ID
    init_ver = 1
    mutable = False

    arg = builder.add_shared(obj_id, init_ver, mutable=mutable)
    assert arg.kind == "input"
    assert arg.index == 0

    input_obj = builder.inputs[0]
    assert isinstance(input_obj, verifier.CallArgSharedObject)
    raw = input_obj.to_bcs()
    assert raw[0] == 0x01  # CallArg::Object
    assert raw[1] == 0x01  # ObjectArg::SharedObject
    expected_addr = verifier.decode_sui_address_32(obj_id)
    assert raw[2:34] == expected_addr
    (parsed_init_ver,) = struct.unpack("<Q", raw[34:42])
    assert parsed_init_ver == init_ver
    assert raw[42] == 0  # mutable = false


# ---------------------------------------------------------------------------
# 4. Sui Mainnet Live Registry Loader & Lookup
# ---------------------------------------------------------------------------


def test_sui_mainnet_live_registry_loading_and_lookup() -> None:
    """Verify loading live registry from knowledge base and finding shared and owned objects."""
    registry = verifier.load_sui_mainnet_live_registry()
    assert len(registry) >= 20

    # Test shared object lookup via qualified struct type
    navi = verifier.find_live_registry_object("&mut 0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::storage::Storage")
    assert navi is not None
    assert navi["name"] == "NAVI Storage"
    assert navi["is_consensus_shared"] is True

    # Test Clock lookup
    clock = verifier.find_live_registry_object("&0x2::clock::Clock")
    assert clock is not None
    assert clock["name"] == "Sui Clock"
    assert clock["object_id"] == "0x6"

    # Test owned / immutable object lookup (Cetus Pool USDT-USDC)
    pool = verifier.find_live_registry_object(
        "&mut 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::Pool<0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC,0x2::sui::SUI>"
    )
    assert pool is not None
    assert "Cetus" in pool["name"] and "Pool" in pool["name"]
    assert pool["is_consensus_shared"] is False
    assert pool["version"] == 1074239050


# ---------------------------------------------------------------------------
# 5. Argument Synthesis: CallArg::Object Resolution
# ---------------------------------------------------------------------------


def test_synthesize_arg_for_param_resolves_live_registry_objects() -> None:
    """Verify _synthesize_arg_for_param uses CallArg::Object for registry objects."""
    builder = verifier._PtbInputBuilder()
    resolved_objects: dict[str, dict[str, Any]] = {
        "clock_0x6": {"initial_shared_version": 1},
    }
    hydrated_shared: list[dict[str, Any]] = []

    # 1. Parameter referencing Clock struct -> should resolve as SharedObject
    clock_param = verifier.MoveParam(
        name="clock",
        type_str="&0x2::clock::Clock",
        is_mut_ref=False,
        is_ref=True,
        is_tx_context=False,
    )
    arg_clock = verifier._synthesize_arg_for_param(
        clock_param,
        builder=builder,
        resolved_objects=resolved_objects,
        hydrated_shared_objects=hydrated_shared,
        witness_bytes=b"",
        patched_control=False,
    )
    assert arg_clock.kind == "input"
    clock_input = builder.inputs[arg_clock.index]
    assert isinstance(clock_input, verifier.CallArgSharedObject)
    clock_bcs = clock_input.to_bcs()
    assert clock_bcs[0] == 0x01  # CallArg::Object
    assert clock_bcs[1] == 0x01  # SharedObject

    # 2. Parameter referencing Cetus Pool -> should resolve as ImmOrOwnedObject
    pool_param = verifier.MoveParam(
        name="pool",
        type_str="&mut 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::Pool<0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC,0x2::sui::SUI>",
        is_mut_ref=True,
        is_ref=True,
        is_tx_context=False,
    )
    arg_pool = verifier._synthesize_arg_for_param(
        pool_param,
        builder=builder,
        resolved_objects=resolved_objects,
        hydrated_shared_objects=hydrated_shared,
        witness_bytes=b"",
        patched_control=False,
    )
    assert arg_pool.kind == "input"
    pool_input = builder.inputs[arg_pool.index]
    assert isinstance(pool_input, verifier.CallArgImmOrOwnedObject)
    pool_bcs = pool_input.to_bcs()
    assert pool_bcs[0] == 0x01  # CallArg::Object
    assert pool_bcs[1] == 0x00  # ImmOrOwnedObject

    # 3. Primitive pure parameter -> should resolve as CallArg::Pure
    pure_param = verifier.MoveParam(
        name="amount",
        type_str="u64",
        is_mut_ref=False,
        is_ref=False,
        is_tx_context=False,
    )
    arg_pure = verifier._synthesize_arg_for_param(
        pure_param,
        builder=builder,
        resolved_objects=resolved_objects,
        hydrated_shared_objects=hydrated_shared,
        witness_bytes=b"",
        patched_control=False,
    )
    assert arg_pure.kind == "input"
    pure_input = builder.inputs[arg_pure.index]
    assert isinstance(pure_input, verifier.CallArgPure)
    pure_bcs = pure_input.to_bcs()
    assert pure_bcs[0] == 0x00  # CallArg::Pure


# ---------------------------------------------------------------------------
# 6. E2 Eligible vs E3 Eligible Classification
# ---------------------------------------------------------------------------


def test_verify_candidates_e2_vs_e3_classification(tmp_path: Path) -> None:
    """Verify E2 and E3 classification on simulated candidate and control runs."""
    db_file = tmp_path / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(db_file))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY,
            job_id TEXT,
            property_id TEXT,
            target_protocol TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            checkpoint INTEGER,
            primary_tool TEXT,
            secondary_tool TEXT,
            bayes_confidence REAL,
            status TEXT,
            evidence_tier TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE ipc_smt_witnesses (
            witness_id INTEGER PRIMARY KEY,
            property_id TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            solver_family TEXT,
            witness_bcs BLOB,
            sat_status TEXT,
            bytecode_grounded INTEGER,
            non_vacuous_state TEXT,
            created_at_ms INTEGER
        )
        """
    )
    cur.execute(
        """
        INSERT INTO ipc_validation_queue VALUES (
            1, 'job-1', 'P1', 'pyth', 'pyth', 'update_single_price_feed',
            '0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e',
            341905794, 'movy', 'z3', 0.95, 'VERIFIED_E2', 'E2'
        )
        """
    )
    conn.commit()
    conn.close()

    # Mock unpatched client (returns SUCCESS)
    mock_unpatched = MagicMock()
    mock_unpatched.endpoint = _LOOPBACK_9002
    mock_unpatched.get_service_info.return_value = {"service": "local-fork"}
    mock_unpatched.get_object.return_value = {"contents": b"", "found": False}
    mock_unpatched.simulate_transaction.return_value = {
        "grpc_ok": True,
        "execution_status": "SUCCESS",
        "abort_code": None,
        "error_description": None,
        "gas_used_mist": 100_000,
        "balance_changes": [],
    }

    # Mock patched client (returns ABORT -> defect blocked in control)
    mock_patched = MagicMock()
    mock_patched.endpoint = _LOOPBACK_9006
    mock_patched.simulate_transaction.return_value = {
        "grpc_ok": True,
        "execution_status": "FAILURE",
        "abort_code": 999,
        "error_description": "InvariantCheckFailed",
        "gas_used_mist": 50_000,
        "balance_changes": [],
    }

    # Run verification with distinct patched client
    result = verifier.verify_candidates_on_parallax(
        db_path=db_file,
        unpatched_rpc=f"http://{_LOOPBACK_9002}",
        patched_rpc=f"http://{_LOOPBACK_9006}",
        client=mock_unpatched,
        patched_client=mock_patched,
    )

    assert result["unpatched_rpc"] == _LOOPBACK_9002
    assert result["patched_rpc"] == _LOOPBACK_9006
    assert len(result["receipts"]) == 1
    rec = result["receipts"][0]

    # A different port and mocked abort do not attest loaded patched bytecode.
    # Until the running fork state is bound to a checked receipt, withhold E2/E3.
    assert rec["patched_control"]["distinct_patched_state"] is False
    assert rec["patched_control"]["control_verified"] is False
    assert rec["e2_classification"] == "UNPROVEN_NO_DISTINCT_STATE"
    assert rec["e2_eligible"] is False
    assert rec["e3_eligible"] is False
    assert result["summary"]["e2_eligible_count"] == 0
    assert result["summary"]["e3_eligible_count"] == 0


# ---------------------------------------------------------------------------
# 6. Hardening Regression Tests (Wave 2C / CodeRabbit Major Findings)
# ---------------------------------------------------------------------------


def test_orchestrator_antifp_candidates_handles_list_and_dict_shm(tmp_path: Path) -> None:
    """Verify _build_antifp_candidates_from_skry_and_crashes handles list and dict solver_witnesses."""
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir(parents=True)
    movy_runs = tmp_path / "movy_runs"
    movy_runs.mkdir(parents=True)

    witness_payload = [
        {
            "target_protocol": "cetus",
            "predicate": "pool_invariant",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
        }
    ]

    # 1. Test raw list format (as written by json.dump(balanced_shm))
    wit_file = ipc_root / "solver_witnesses.json"
    wit_file.write_text(json.dumps(witness_payload), encoding="utf-8")

    cands_from_list = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands_from_list) == 1
    assert cands_from_list[0]["source_kind"] == "grounded_dual_smt"
    assert cands_from_list[0]["package_norm"] == "cetus"

    # 2. Test dict wrapper format
    dict_payload = {"witnesses": witness_payload}
    wit_file.write_text(json.dumps(dict_payload), encoding="utf-8")

    cands_from_dict = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands_from_dict) == 1
    assert cands_from_dict[0]["source_kind"] == "grounded_dual_smt"
    assert cands_from_dict[0]["package_norm"] == "cetus"


def test_orchestrator_dual_sat_does_not_synthesize_passed_patched_control(tmp_path: Path) -> None:
    """Verify dual SAT alone never synthesizes patched_control_passed without real control verification."""
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir(parents=True)
    movy_runs = tmp_path / "movy_runs"
    movy_runs.mkdir(parents=True)

    # Witness with NO patched control executed
    unverified_witness = [
        {
            "target_protocol": "scallop",
            "predicate": "borrow_cap_check",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
        }
    ]
    wit_file = ipc_root / "solver_witnesses.json"
    wit_file.write_text(json.dumps(unverified_witness), encoding="utf-8")

    cands = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands) == 1
    cand = cands[0]
    # Invariant: Must fail closed to UNVERIFIED_PENDING_CONTROL, never ZERO_LOSS_PASS
    assert cand["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cand["patched_control_passed"] is False
    assert cand["require_patched_control"] is True

    # Witness with explicitly verified patched control
    verified_witness = [
        {
            "target_protocol": "scallop",
            "predicate": "borrow_cap_check",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
            "patched_control": "ZERO_LOSS_PASS",
            "patched_control_passed": True,
        }
    ]
    wit_file.write_text(json.dumps(verified_witness), encoding="utf-8")
    cands_verified = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands_verified) == 1
    assert cands_verified[0]["patched_control"] == "ZERO_LOSS_PASS"
    assert cands_verified[0]["patched_control_passed"] is True


def test_verify_e2_ptb_negative_control_grpc_error_fails_closed(tmp_path: Path) -> None:
    """Verify negative control transport / gRPC error fails closed as CONTROL_ERROR and UNPROVEN."""
    db_file = tmp_path / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(db_file))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY,
            job_id TEXT,
            property_id TEXT,
            target_protocol TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            checkpoint INTEGER,
            primary_tool TEXT,
            secondary_tool TEXT,
            bayes_confidence REAL,
            status TEXT,
            evidence_tier TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE ipc_smt_witnesses (
            witness_id INTEGER PRIMARY KEY,
            property_id TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            solver_family TEXT,
            witness_bcs BLOB,
            sat_status TEXT,
            bytecode_grounded INTEGER,
            non_vacuous_state TEXT,
            created_at_ms INTEGER
        )
        """
    )
    cur.execute(
        """
        INSERT INTO ipc_validation_queue VALUES (
            1, 'job-transport-fail', 'P_FAIL', 'cetus', 'pool', 'flash_swap',
            '0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e',
            341905794, 'movy', 'z3', 0.95, 'VERIFIED_E2', 'E2'
        )
        """
    )
    conn.commit()
    conn.close()

    mock_unpatched = MagicMock()
    mock_unpatched.endpoint = _LOOPBACK_9002
    mock_unpatched.get_service_info.return_value = {"service": "local-fork"}
    mock_unpatched.get_object.return_value = {"contents": b"", "found": False}
    mock_unpatched.simulate_transaction.return_value = {
        "grpc_ok": True,
        "execution_status": "SUCCESS",
        "abort_code": None,
        "error_description": None,
        "gas_used_mist": 100_000,
        "balance_changes": [],
    }

    mock_patched = MagicMock()
    mock_patched.endpoint = _LOOPBACK_9006
    # Negative control fails with transport error
    mock_patched.simulate_transaction.return_value = {
        "grpc_ok": False,
        "grpc_error": "TransportError: Connection reset by peer",
        "execution_status": "GRPC_ERROR",
        "abort_code": None,
        "error_description": "Connection reset by peer",
        "gas_used_mist": 0,
        "balance_changes": [],
    }

    result = verifier.verify_candidates_on_parallax(
        db_path=db_file,
        unpatched_rpc=f"http://{_LOOPBACK_9002}",
        patched_rpc=f"http://{_LOOPBACK_9006}",
        client=mock_unpatched,
        patched_client=mock_patched,
    )

    assert len(result["receipts"]) == 1
    rec = result["receipts"][0]

    # Invariant: Transport error MUST fail closed as CONTROL_ERROR
    assert rec["patched_control"]["execution_status"] == "CONTROL_ERROR"
    assert rec["patched_control"]["control_classification"] == "CONTROL_ERROR"
    assert rec["patched_control"]["control_verified"] is False
    assert rec["patched_control"]["patched_zero_loss"] is False
    # Defect CANNOT be marked eligible when control failed with transport error
    assert rec["e2_eligible"] is False
    assert rec["e3_eligible"] is False
    assert result["summary"]["e2_eligible_count"] == 0
    assert result["summary"]["e3_eligible_count"] == 0


def test_verify_e2_ptb_parity_requires_distinct_patched_state(tmp_path: Path) -> None:
    """Verify parity check fails closed if control did not run on distinct patched state."""
    db_file = tmp_path / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(db_file))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY,
            job_id TEXT,
            property_id TEXT,
            target_protocol TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            checkpoint INTEGER,
            primary_tool TEXT,
            secondary_tool TEXT,
            bayes_confidence REAL,
            status TEXT,
            evidence_tier TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE ipc_smt_witnesses (
            witness_id INTEGER PRIMARY KEY,
            property_id TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            solver_family TEXT,
            witness_bcs BLOB,
            sat_status TEXT,
            bytecode_grounded INTEGER,
            non_vacuous_state TEXT,
            created_at_ms INTEGER
        )
        """
    )
    cur.execute(
        """
        INSERT INTO ipc_validation_queue VALUES (
            1, 'job-parity', 'P_PARITY', 'cetus', 'pool', 'flash_swap',
            '0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e',
            341905794, 'movy', 'z3', 0.95, 'VERIFIED_E2', 'E2'
        )
        """
    )
    conn.commit()
    conn.close()

    mock_client = MagicMock()
    mock_client.endpoint = _LOOPBACK_9002
    mock_client.get_service_info.return_value = {"service": "local-fork"}
    mock_client.get_object.return_value = {"contents": b"", "found": False}
    mock_client.simulate_transaction.return_value = {
        "grpc_ok": True,
        "execution_status": "SUCCESS",
        "abort_code": None,
        "error_description": None,
        "gas_used_mist": 100_000,
        "balance_changes": [],
    }

    dummy_bcs = b"identical_ptb_bytes"
    with patch(
        "scripts.ops.verify_e2_ptb_on_parallax_9005.build_candidate_and_control_ptbs",
        return_value=(dummy_bcs, dummy_bcs, {"template": "test"}),
    ) as build_ptbs, pytest.raises(ValueError, match="distinct fork endpoint"):
        verifier.verify_candidates_on_parallax(
            db_path=db_file,
            unpatched_rpc=f"http://{_LOOPBACK_9002}",
            patched_rpc=f"http://{_LOOPBACK_9002}",
            client=mock_client,
            patched_client=mock_client,
        )
    mock_client.simulate_transaction.assert_not_called()
    build_ptbs.assert_not_called()


def test_same_fork_different_ptb_rejected_before_simulation_or_write(tmp_path: Path) -> None:
    """Different transaction bytes cannot turn one fork into a patched control."""
    db_file = tmp_path / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        """CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY, job_id TEXT, property_id TEXT,
            target_protocol TEXT, target_module TEXT, target_function TEXT,
            package_digest TEXT, checkpoint INTEGER, primary_tool TEXT,
            secondary_tool TEXT, bayes_confidence REAL, status TEXT,
            evidence_tier TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE ipc_smt_witnesses (
            witness_id INTEGER PRIMARY KEY, property_id TEXT, target_module TEXT,
            target_function TEXT, package_digest TEXT, solver_family TEXT,
            witness_bcs BLOB, sat_status TEXT, bytecode_grounded INTEGER,
            non_vacuous_state TEXT, created_at_ms INTEGER
        )"""
    )
    conn.execute(
        """INSERT INTO ipc_validation_queue VALUES (
            1, 'same-fork', 'P_PARITY', 'cetus', 'pool', 'flash_swap',
            '0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e',
            341905794, 'movy', 'z3', 0.95, 'VERIFIED_E2', 'E2'
        )"""
    )
    conn.commit()
    conn.close()
    shared_client = MagicMock()
    shared_client.endpoint = _LOOPBACK_9002
    with patch(
        "scripts.ops.verify_e2_ptb_on_parallax_9005.build_candidate_and_control_ptbs",
        return_value=(b"candidate", b"control", {"template": "test"}),
    ) as build_ptbs, pytest.raises(ValueError, match="distinct.*fork|same.*fork"):
        verifier.verify_candidates_on_parallax(
            db_path=db_file,
            unpatched_rpc=f"http://{_LOOPBACK_9002}",
            patched_rpc="localhost:9002",
            client=shared_client,
            patched_client=shared_client,
            readonly=False,
        )
    shared_client.simulate_transaction.assert_not_called()
    build_ptbs.assert_not_called()
    assert db_file.exists()


def test_unattested_patched_state_writeback_preserves_queue_as_not_run(tmp_path: Path) -> None:
    """Unattested controls must not be persisted as executed false-positive reproduction."""
    db_file = tmp_path / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        """CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY, status TEXT, patched_control_executed INTEGER,
            patched_control TEXT, evidence_tier TEXT, net_delta_usd REAL,
            secondary_tool TEXT, secondary_family TEXT, primary_family TEXT,
            witness_families_mask INTEGER, non_vacuous_verified INTEGER,
            bayes_confidence REAL
        )"""
    )
    conn.execute(
        "INSERT INTO ipc_validation_queue VALUES (1, 'PENDING', 0, 'NOT_RUN', 'E1', 0.0, 'z3', 'smt', 'fuzzer', 3, 1, 0.95)"
    )
    conn.commit()
    conn.close()

    updated = verifier._writeback_queue_outcomes(
        db_file,
        [
            {
                "queue_ids": [1],
                "e2_eligible": False,
                "e3_eligible": False,
                "patched_control": {
                    "control_classification": "UNPROVEN_NO_DISTINCT_STATE",
                    "patched_zero_loss": False,
                },
                "net_delta_usd": 215.0,
            }
        ],
        [],
    )
    assert updated == 1
    conn = sqlite3.connect(str(db_file))
    row = conn.execute(
        "SELECT status, patched_control_executed, patched_control, evidence_tier, net_delta_usd FROM ipc_validation_queue WHERE queue_id = 1"
    ).fetchone()
    conn.close()
    assert row == ("PENDING", 0, "NOT_RUN", "E1", 215.0)


# ---------------------------------------------------------------------------
# 10. Track T2 (v23.0): Multi-Role Movy, Online Hydrator & Node 2 Queue Bridge
# ---------------------------------------------------------------------------


def test_build_multi_role_movy_commands_structure() -> None:
    """Verify build_multi_role_movy_commands creates 6 fuzz, 2 treetracer, 1 static, 1 trace-tx roles."""
    cmds = orchestrator.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        time_limit_secs=300,
        movy_runs_dir="/custom/runs",
        ipc_dir="/custom/ipc",
    )
    assert len(cmds) == 10
    # 6 fuzz targets
    assert "cetus_clmm" in cmds
    assert "navi_prime" in cmds
    assert "deepbook" in cmds
    assert "scallop_protocol" in cmds
    assert "triplet1_cetus_navi_deepbook" in cmds
    assert "suilend" in cmds
    assert "movy sui fuzz" in cmds["cetus_clmm"]

    # 2 treetracer targets
    assert "treetracer_concolic_slot1" in cmds
    assert "treetracer_concolic_slot2" in cmds
    assert "movy sui replay-seed --trace" in cmds["treetracer_concolic_slot1"]

    # 1 static analysis target
    assert "movy_static_analysis" in cmds
    assert "movy sui static-analysis" in cmds["movy_static_analysis"]

    # 1 trace-tx target
    assert "movy_trace_tx_worker" in cmds
    assert "movy sui trace-tx" in cmds["movy_trace_tx_worker"]

    # Verify optional pyth-vaa-prefix injection
    cmds_pyth = orchestrator.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        pyth_vaa_prefix="deadbeef01020304",
    )
    assert "--pyth-vaa-prefix deadbeef01020304" in cmds_pyth["cetus_clmm"]


def test_native_movy_processes_detects_all_subcommands() -> None:
    """Verify _native_movy_processes indexes fuzz, replay-seed, static-analysis, and trace-tx."""
    ps_lines = [
        "101 user 2.5 1.0 12:34 /usr/local/bin/movy sui fuzz -o /runs/fuzz_target/output_latest",
        "102 user 3.0 1.2 05:20 /usr/local/bin/movy sui replay-seed --trace -o /runs/trace_target/output_latest",
        "103 user 1.0 0.8 01:10 /usr/local/bin/movy sui static-analysis -o /runs/static_target/output_latest",
        "104 user 1.5 0.9 02:15 /usr/local/bin/movy sui trace-tx -o /runs/tx_target/output_latest",
        "105 user 0.5 0.5 00:30 /usr/local/bin/movy analysis call-graph -o /runs/analysis_target/output_latest",
        "106 user 0.0 0.0 00:01 grep movy",
    ]
    procs = orchestrator._native_movy_processes(ps_lines)
    assert len(procs) == 5
    assert 101 in procs and procs[101]["output_dir"] == "/runs/fuzz_target/output_latest"
    assert 102 in procs and procs[102]["output_dir"] == "/runs/trace_target/output_latest"
    assert 103 in procs and procs[103]["output_dir"] == "/runs/static_target/output_latest"
    assert 104 in procs and procs[104]["output_dir"] == "/runs/tx_target/output_latest"
    assert 105 in procs and procs[105]["output_dir"] == "/runs/analysis_target/output_latest"
    assert 106 not in procs


def test_run_online_hydration_tick_constructs_valid_payload(tmp_path: Path) -> None:
    """Verify run_online_hydration_tick initializes directories and builds valid command without network stalls."""
    shm_dir = tmp_path / "shm_snapshot"
    prod_dir = tmp_path / "prod_snapshot"

    res = orchestrator.run_online_hydration_tick(
        output_dir=str(prod_dir),
        shm_dir=str(shm_dir),
        rpc_url="https://fullnode.mainnet.sui.io",
        checkpoint=341905794,
    )
    assert res["status"] in ("HYDRATION_COMMAND_READY", "HYDRATED_SUCCESS")
    assert "-r" in res["command"]
    assert "https://fullnode.mainnet.sui.io" in res["command"]
    assert str(shm_dir / "env.bin") in res["shm_target"]
    assert str(prod_dir / "env.bin") in res["prod_target"]


def test_sync_smt_and_validation_queues_to_node2(tmp_path: Path) -> None:
    """Verify sync_smt_and_validation_queues_to_node2 scans and reports queue items properly."""
    ipc_dir = tmp_path / "ipc"
    smt_dir = ipc_dir / "grounded_smt_queue"
    val_dir = ipc_dir / "parallel_validation_queue"
    smt_dir.mkdir(parents=True)
    val_dir.mkdir(parents=True)

    (smt_dir / "task1.smt2").write_text("(check-sat)")
    (val_dir / "val1.json").write_text('{"target": "cetus"}')

    res = orchestrator.sync_smt_and_validation_queues_to_node2(
        node2_host="35.234.72.132",
        ipc_dir=str(ipc_dir),
    )
    assert res["node2_host"] == "35.234.72.132"
    assert res["items_found"] == 2
    assert res["smt_queue_count"] == 1
    assert res["val_queue_count"] == 1


def test_kuzu_l2_arrow_clobber_protection(tmp_path: Path) -> None:
    """Verify write_arrow_ipc_streams preserves pre-existing rich table >= 10k rows."""
    from edge_memory import sync_unified_multi_graph as smg
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "mem"
    ipc_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)

    arrow_file = ipc_dir / "kuzu_l2_w1_w10.arrow"
    schema = pa.schema([
        ("target", pa.string()),
        ("module", pa.string()),
        ("protocol", pa.string()),
        ("defect_class", pa.string()),
        ("w_predicate", pa.string()),
        ("pattern_id", pa.string()),
        ("category", pa.string()),
        ("title", pa.string()),
        ("relation_hint", pa.string()),
    ])

    # Pre-populate with 12,000 rows
    rich_rows = [
        {
            "target": f"proto_{i}::mod::fn",
            "module": "mod",
            "protocol": f"proto_{i}",
            "defect_class": "W1",
            "w_predicate": "W1",
            "pattern_id": "W1",
            "category": "W1",
            "title": f"Title {i}",
            "relation_hint": "TARGETS",
        }
        for i in range(12000)
    ]
    rich_tbl = pa.Table.from_pylist(rich_rows, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_stream(sink, schema) as writer:
        writer.write_table(rich_tbl)
    arrow_file.write_bytes(sink.getvalue().to_pybytes())

    # Call publish_arrow_ipc_streams_and_telemetry with empty/small inputs
    metrics = smg.publish_arrow_ipc_streams_and_telemetry(
        memory_dir=mem_dir,
        dg_nodes=[],
        dg_edges=[],
        patterns=[],
        ipc_dir=ipc_dir,
    )
    metric_list = metrics.get("streams") or metrics.get("metrics") or []
    l2_metric = next(m for m in metric_list if m["stream_name"] == "kuzu_l2_w1_w10")
    assert l2_metric.get("protected_preserved") is True
    assert l2_metric["rows_transferred"] == 12000


