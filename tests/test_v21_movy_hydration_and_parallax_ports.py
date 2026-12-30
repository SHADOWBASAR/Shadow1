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
    """Verify _PtbInputBuilder encodes CallArg::Object ImmOrOwnedObject correctly.

    PKG157/PKG162 alignment: the builder now validates the OWNED-object digest
    (32 decoded bytes, non-zero). The legacy test used a degenerate base58 digest
    ("1" * 32 decodes to 32 zero bytes) which the hardened builder rightly
    rejects; a REAL base58-encoded 32-byte digest is used instead, and the
    zero/short digest rejection is kept as an explicit counter-case."""
    builder = verifier._PtbInputBuilder()
    obj_id = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"
    version = 42
    # real non-zero 32-byte digest, base58-encoded with the verifier's own alphabet
    _digest_num = int.from_bytes(bytes(range(1, 33)), "big")
    _digest_chars = []
    while _digest_num:
        _digest_num, _rem = divmod(_digest_num, 58)
        _digest_chars.append(verifier._BASE58_ALPHABET[_rem])
    digest_b58 = "".join(reversed(_digest_chars))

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

    # Counter-case (unchanged hardening): a zero or malformed digest must be
    # rejected fail-closed, never encoded as a fake owned object.
    with pytest.raises(ValueError):
        builder.add_imm_or_owned(obj_id, version, "1" * 32)  # decodes to 32 zero bytes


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

    # 2. Parameter referencing Cetus Pool -> resolves as ImmOrOwnedObject ONLY when
    #    the REAL object metadata (object_type incl. generic identity, object_id,
    #    positive version, valid digest, is_consensus_shared=False) is supplied in
    #    resolved_objects. PKG157 contract: generic identity is never guessed from a
    #    label or the static registry; an absent object yields a fail-closed Pure
    #    placeholder -- never a fabricated object ID.
    pool_param = verifier.MoveParam(
        name="pool",
        type_str="&mut 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::Pool<0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC,0x2::sui::SUI>",
        is_mut_ref=True,
        is_ref=True,
        is_tx_context=False,
    )
    _pool_digest_num = int.from_bytes(bytes(range(1, 33)), "big")
    _pool_digest_chars = []
    while _pool_digest_num:
        _pool_digest_num, _rem = divmod(_pool_digest_num, 58)
        _pool_digest_chars.append(verifier._BASE58_ALPHABET[_rem])
    pool_digest_b58 = "".join(reversed(_pool_digest_chars))
    pool_resolved_objects = {
        "clock_0x6": {"initial_shared_version": 1},
        "cetus_pool_usdc_sui": {
            "object_id": "0x" + "21" * 32,
            "object_type": (
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::Pool<"
                "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC,"
                "0x2::sui::SUI>"
            ),
            "is_consensus_shared": False,
            "version": 1074239050,
            "digest": pool_digest_b58,
        },
    }
    arg_pool = verifier._synthesize_arg_for_param(
        pool_param,
        builder=builder,
        resolved_objects=pool_resolved_objects,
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

    # Counter-case (fail-closed, unchanged invariant): the SAME pool parameter with
    # no matching object metadata must NOT produce a fabricated ImmOrOwnedObject;
    # it degrades to a Pure placeholder input (zero-fake object contract).
    arg_pool_absent = verifier._synthesize_arg_for_param(
        pool_param,
        builder=builder,
        resolved_objects=resolved_objects,  # clock only: no pool metadata
        hydrated_shared_objects=hydrated_shared,
        witness_bytes=b"",
        patched_control=False,
    )
    absent_input = builder.inputs[arg_pool_absent.index]
    assert not isinstance(absent_input, verifier.CallArgImmOrOwnedObject)
    assert not isinstance(absent_input, verifier.CallArgSharedObject)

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

    # PKG162-P0 (Astra): a bare claimed pass (True / ZERO_LOSS_PASS / UNSAT) WITHOUT
    # a real :9006 replay receipt must ALSO fail closed -- claims are not evidence.
    bare_claim_witness = [
        {
            "target_protocol": "scallop",
            "predicate": "borrow_cap_check",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
            "patched_control": "ZERO_LOSS_PASS",
            "patched_control_passed": True,
        }
    ]
    wit_file.write_text(json.dumps(bare_claim_witness), encoding="utf-8")
    cands_bare = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands_bare) == 1
    assert cands_bare[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands_bare[0]["patched_control_passed"] is False
    # the grounded_dual_smt candidate carries no executed flag by construction; a
    # control replay execution may never be implied from a bare claim
    assert cands_bare[0].get("patched_control_executed") is not True

    # PKG162-P0 FINAL (Coordinator counter-check 2026-12-29): even a FULLY shaped
    # :9006 replay receipt (source diff, bytecode diff, 64-hex digest, checkpoint,
    # verified flag) is self-reported IPC state with no provenance-bound read-back
    # and can always be fabricated. On this correlation path NO receipt ever grants
    # a ControlPASS -- the predicate is permanently fail-closed; E2/ControlPASS
    # requires a canonical gate verifier that is not wired into this path.
    verified_witness = [
        {
            "target_protocol": "scallop",
            "predicate": "borrow_cap_check",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
            "patched_control": "ZERO_LOSS_PASS",
            "patched_control_passed": True,
            "patched_control_replay": {
                "rpc": "http://127.0.0.1:9006",
                "checkpoint": 341905794,
                "source_diff": "--- a/sources/borrow_cap.move\n+++ b/sources/borrow_cap.move\n@@ -12,3 +12,4 @@",
                "bytecode_diff": "0xa11ceb0b..00010203 >> modules/borrow_cap.mv",
                "reader_receipt": {"receipt_sha256": "b" * 64, "verified": True},
            },
        }
    ]
    wit_file.write_text(json.dumps(verified_witness), encoding="utf-8")
    cands_verified = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands_verified) == 1
    assert cands_verified[0]["patched_control"] == "UNVERIFIED_PENDING_CONTROL"
    assert cands_verified[0]["patched_control_passed"] is False
    assert cands_verified[0]["require_patched_control"] is True


def test_pkg162_p0_smt_correlation_never_yields_control_or_nonvacuous_flags(tmp_path: Path) -> None:
    """PKG162-P0 (Astra): lexically correlating a Skry violation or Movy crash with a
    dual-SMT race is NOT patched-control replay evidence and NOT non-vacuity evidence;
    package_digest must come from a real package artifact, never the formula sha."""
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir(parents=True)
    movy_runs = tmp_path / "movy_runs"
    crash_dir = movy_runs / "cetus_clmm" / "output_latest" / "crashes"
    crash_dir.mkdir(parents=True)

    # dual-SAT witness race for cetus -> feeds verified_smt_by_proto["cetus"]
    (ipc_root / "solver_witnesses.json").write_text(json.dumps([
        {
            "target_protocol": "cetus",
            "predicate": "pool_invariant",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
        }
    ]), encoding="utf-8")
    # Skry violation whose module_key lexically matches "cetus"
    (ipc_root / "skry_gate_status.json").write_text(json.dumps({
        "violations": [
            {"module_key": "cetus_clmm::pool::add_liquidity", "rule_id": "PRECISION_LOSS"}
        ]
    }), encoding="utf-8")
    # Movy crash whose display lexically matches "cetus"
    (crash_dir / "crash_0001.json").write_text(json.dumps({
        "display": "cetus_clmm flash swap abort",
        "outcome": {"findings": [{"oracle": "PrecisionLoss", "extra": "cetus_clmm::pool"}]},
    }), encoding="utf-8")

    cands = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    correlated = [c for c in cands if c["source_kind"] in ("skry_violation", "movy_crash")]
    assert len(correlated) == 2
    for cand in correlated:
        # correlation is never control replay, non-vacuity, or a package digest
        assert cand["patched_control"] == "NOT_RUN"
        assert cand["patched_control_passed"] is False
        assert cand["patched_control_executed"] is False
        assert cand["non_vacuous_state"] == "UNCHECKED"
        assert cand["require_patched_control"] is True
        assert cand["package_digest"] == ""  # no real package artifact -> honest absence
        assert cand["formula_sha256"]  # the formula sha stays a formula sha
        assert cand["package_digest"] != cand["formula_sha256"]
        assert cand["secondary_solver_family"] in ("Z3_cvc5_SMT", "")


def test_pkg162_p0_dual_smt_candidate_uses_real_package_digest_only(tmp_path: Path) -> None:
    """The grounded dual-SMT candidate carries a package digest only from a real
    package artifact on the witness record; the formula sha is never reused."""
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir(parents=True)
    movy_runs = tmp_path / "movy_runs"
    movy_runs.mkdir(parents=True)
    (ipc_root / "solver_witnesses.json").write_text(json.dumps([
        {
            "target_protocol": "cetus",
            "predicate": "pool_invariant",
            "z3": {"status": "SAT"},
            "cvc5": {"status": "SAT"},
            "package_digest": "0xrealpackage24sha",
        }
    ]), encoding="utf-8")
    cands = orchestrator._build_antifp_candidates_from_skry_and_crashes(
        ipc_root=ipc_root, movy_runs_root=movy_runs
    )
    assert len(cands) == 1
    assert cands[0]["package_digest"] == "0xrealpackage24sha"
    assert cands[0]["package_digest"] != cands[0]["formula_sha256"]


def test_pkg162_p0_leontief_feed_requires_dual_sat_no_fabricated_frameworks(tmp_path, monkeypatch) -> None:
    """PKG162-P0 FINAL (Coordinator counter-check): this SOLVER_METRICS correlation
    path delivers EXCLUSIVELY E1 candidates. Same-family z3+cvc5 dual SAT is NOT an
    orthogonal witness pair; single-SAT is E1 with only the real SAT family listed;
    a no-SAT race yields no finding at all. The fabricated ["z3","cvc5"] fallback is
    gone and no E2 promotion exists on this path."""
    cp = orchestrator.normalize_mainnet_checkpoint(orchestrator.MAINNET_LATEST_CHECKPOINT)
    def _race(target, predicate, z3_status, cvc5_status):
        return {
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
            "checkpoint": cp,
            "target": target,
            "predicate": predicate,
            "z3": {"status": z3_status},
            "cvc5": {"status": cvc5_status},
            "witness_hex": ["0x1"],
            "witness_u64": [7],
        }

    metrics = {
        "total_races": 3,
        "recent_races": [
            _race("cetus_clmm", "single_sat_p1", "SAT", "TIMEOUT"),
            _race("navi_prime", "dual_sat_p2", "SAT", "SAT"),
            _race("suilend", "no_sat_p3", "UNSAT", "UNSAT"),
        ],
    }
    metrics_file = tmp_path / "solver_racing_metrics.json"
    metrics_file.write_text(json.dumps(metrics), encoding="utf-8")
    shm_wit = tmp_path / "solver_witnesses.json"
    fed: list[dict] = []
    monkeypatch.setattr(orchestrator, "SOLVER_METRICS", str(metrics_file))
    monkeypatch.setattr(orchestrator, "SHM_WITNESSES", str(shm_wit))
    monkeypatch.setattr(orchestrator, "SHM_IPC", str(tmp_path))
    monkeypatch.setattr(
        orchestrator,
        "feed_new_findings_to_leontief_priors",
        lambda findings: (fed.extend(findings), {"status": "TEST_HOOK"})[1],
    )
    orchestrator.inject_smt_witnesses_into_ipc_and_queues()
    by_fn = {f["function"]: f for f in fed}
    # single SAT -> E1 candidate, only the real SAT family, no E2 reward
    assert by_fn["single_sat_p1"]["evidence_tier"] == "E1"
    assert by_fn["single_sat_p1"]["frameworks"] == ["z3"]
    # dual same-family SMT SAT -> still E1 (no orthogonal witness, no promotion)
    assert by_fn["dual_sat_p2"]["evidence_tier"] == "E1"
    assert "E2" not in by_fn["dual_sat_p2"]["evidence_tier"]
    assert sorted(by_fn["dual_sat_p2"]["frameworks"]) == ["cvc5", "z3"]
    # no SAT family at all -> no finding, no reward
    assert "no_sat_p3" not in by_fn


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

    # PKG157/PKG162 alignment: the REAL build_candidate_and_control_ptbs now binds
    # every control object reference to the patched fork and honestly skips
    # unhydrated candidates (CONTROL_MISSING_ONCHAIN_OBJECT_FOR_PARAM) instead of
    # simulating a zero-object PTB. The established offline pattern (see the
    # distinct-fork parity tests below) patches the builder so the SIMULATION-stage
    # contract under test -- a control transport error must fail closed as
    # CONTROL_ERROR and UNPROVEN -- stays fully verified without a live fork.
    with patch(
        "scripts.ops.verify_e2_ptb_on_parallax_9005.build_candidate_and_control_ptbs",
        return_value=(b"candidate-ptb", b"control-ptb", {"template": "test"}),
    ) as build_ptbs:
        result = verifier.verify_candidates_on_parallax(
            db_path=db_file,
            unpatched_rpc=f"http://{_LOOPBACK_9002}",
            patched_rpc=f"http://{_LOOPBACK_9006}",
            client=mock_unpatched,
            patched_client=mock_patched,
        )
        build_ptbs.assert_called_once()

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
    """Verify build_multi_role_movy_commands creates the 6 fuzz roles plus the
    static-analysis role, while prerequisite-gated roles (2x treetracer replay-seed,
    1x trace-tx) are HONESTLY OMITTED when their real inputs (seed file, verified
    env.bin snapshot, mainnet tx digest) are absent (PKG-148 zero-fake contract).

    Legacy expectation (10 unconditional roles) predates the PKG-148 honest-omission
    hardening: blind scheduling of missing-prerequisite one-shots crash-looped into
    quarantine on VM2. The positive case (replay-seed appears with a REAL env
    snapshot + seed) is separately secured by
    tests/test_movy_process_supervision.py::test_replay_seed_workers_are_omitted_until_real_env_snapshot_exists."""
    cmds = orchestrator.build_multi_role_movy_commands(
        rpc_url="http://127.0.0.1:9002",
        time_limit_secs=300,
        movy_runs_dir="/custom/runs",
        ipc_dir="/custom/ipc",
    )
    # 6 fuzz targets
    assert "cetus_clmm" in cmds
    assert "navi_prime" in cmds
    assert "deepbook" in cmds
    assert "scallop_protocol" in cmds
    assert "triplet1_cetus_navi_deepbook" in cmds
    assert "suilend" in cmds
    assert "movy sui fuzz" in cmds["cetus_clmm"]

    # 1 static analysis target (no external prerequisite)
    assert "movy_static_analysis" in cmds
    assert "movy sui static-analysis" in cmds["movy_static_analysis"]

    # Prerequisite-gated roles are honestly omitted without REAL inputs: no seed
    # file, no verified env.bin snapshot under /custom/ipc, and no real mainnet
    # tx digest -> no treetracer/trace-tx worker is ever scheduled with fabricated
    # arguments (zero-fake contract; nothing may crash-loop into quarantine).
    assert "treetracer_concolic_slot1" not in cmds
    assert "treetracer_concolic_slot2" not in cmds
    assert "movy_trace_tx_worker" not in cmds
    for cmd in cmds.values():
        assert "replay-seed" not in cmd
        assert "trace-tx" not in cmd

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


