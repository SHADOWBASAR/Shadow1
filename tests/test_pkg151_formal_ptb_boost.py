"""PKG-151 Track 2: typed SMT witnesses, safe PTB linkage and parallel solver races."""

from __future__ import annotations

import concurrent.futures
import json
import sqlite3
import struct
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from scripts import real_dual_solver_smt_racer as racer
from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier


def _candidate(
    *,
    module: str = "math",
    function: str = "use_values",
    package_id: str,
    witness: bytes | None = None,
) -> verifier.E2Candidate:
    return verifier.E2Candidate(
        queue_ids=[151],
        job_id="PKG151-T2",
        property_id="PROP_PKG151_T2",
        target_protocol="Pkg151",
        target_module=module,
        target_function=function,
        package_digest=package_id,
        checkpoint=341905794,
        primary_tool="z3",
        secondary_tool="cvc5",
        bayes_confidence=0.0,
        witness_bcs_hex=witness.hex() if witness is not None else None,
        witness_solver="z3" if witness is not None else None,
    )


def _move_package(tmp_path: Path, source: str, published_at: str) -> verifier.MoveAbiIndex:
    sources = tmp_path / "sources"
    sources.mkdir(parents=True)
    (tmp_path / "Move.toml").write_text(
        f'[package]\nname = "Pkg151"\npublished-at = "{published_at}"\n',
        encoding="utf-8",
    )
    (sources / "target.move").write_text(source, encoding="utf-8")
    return verifier.scan_move_targets_abi([tmp_path])


def _mv_bytecode(*identifiers: str) -> bytes:
    raw = bytearray(b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00")
    for identifier in identifiers:
        encoded = identifier.encode("ascii")
        raw.extend(verifier.encode_uleb128(len(encoded)))
        raw.extend(encoded)
    return bytes(raw)


def _package_object(package_id: str, module: str, function: str) -> dict[str, Any]:
    return {
        "found": True,
        "object_id": package_id,
        "object_type": "package",
        "package_modules": {module: _mv_bytecode(module, function)},
        "package_module_names": [module],
    }


def test_raw_smt_model_becomes_typed_bcs_and_never_leaks(tmp_path: Path) -> None:
    package_id = "0x" + "11" * 32
    address_int = int("cafe", 16)
    wide_int = 1 << 192
    raw_model = (
        "sat\n(\n"
        "(define-fun amount () Int 1000)\n"
        f"(define-fun wide () (_ BitVec 256) #x{wide_int:064x})\n"
        f"(define-fun recipient () Address 0x{address_int:064x})\n"
        "(define-fun flag () Bool true)\n"
        ")"
    ).encode("utf-8")
    abi_index = _move_package(
        tmp_path,
        """
        module pkg151::math {
            public entry fun use_values(
                amount: u64,
                wide: u256,
                recipient: address,
                flag: bool,
                ctx: &mut TxContext
            ) { abort 0 }
        }
        """,
        package_id,
    )

    cand_bcs, control_bcs, meta = verifier.build_candidate_and_control_ptbs(
        _candidate(package_id=package_id, witness=raw_model),
        resolved_objects={},
        abi_index=abi_index,
    )

    assert verifier.is_structural_transaction_data_v1(cand_bcs)
    assert verifier.is_structural_transaction_data_v1(control_bcs)
    assert b"sat\n" not in cand_bcs
    assert b"define-fun" not in cand_bcs
    assert struct.pack("<Q", 1000) in cand_bcs
    assert wide_int.to_bytes(32, "little") in cand_bcs
    assert address_int.to_bytes(32, "big") in cand_bcs
    assert meta["witness_source"] == "smt_model_typed"
    assert {row["move_type"] for row in meta["witness_typed_values"]} >= {
        "Int",
        "u256",
        "address",
        "bool",
    }

    prepared = verifier.prepare_ptb_witness(raw_model)
    assert verifier._encode_pure_value_for_move_type(
        "u64", prepared, patched_control=False
    ) == struct.pack("<Q", 1000)
    assert verifier._encode_pure_value_for_move_type(
        "u256", prepared, patched_control=False
    ) == wide_int.to_bytes(32, "little")
    assert verifier._encode_pure_value_for_move_type(
        "address", prepared, patched_control=False
    ) == address_int.to_bytes(32, "big")


def test_binary_scalars_and_unparsed_smt_fail_closed() -> None:
    u64_value = (1 << 63) + 5
    u256_value = (1 << 200) + 17
    u64_witness = verifier.prepare_ptb_witness(struct.pack("<Q", u64_value))
    u256_witness = verifier.prepare_ptb_witness(u256_value.to_bytes(32, "little"))
    assert verifier._encode_pure_value_for_move_type(
        "u64", u64_witness, patched_control=False
    ) == struct.pack("<Q", u64_value)
    assert verifier._encode_pure_value_for_move_type(
        "u256", u256_witness, patched_control=False
    ) == u256_value.to_bytes(32, "little")

    raw = b"sat\n((define-fun amount () Int 7))"
    with pytest.raises(verifier.WitnessValidationError, match="RAW_SMT_LIB_IN_PTB_PURE"):
        verifier.CallArgPure(raw).to_bcs()
    with pytest.raises(verifier.WitnessValidationError, match="UNPARSED_SMT_MODEL"):
        verifier.prepare_ptb_witness(b"sat\n((define-fun broken () Int nope))")
    with pytest.raises(verifier.WitnessValidationError, match="unsupported sort"):
        verifier.prepare_ptb_witness(b'sat\n((define-fun text () String "x"))')


def test_non_package_readback_is_rejected_and_real_upgrade_is_selected(tmp_path: Path) -> None:
    version_object_id = "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7"
    original_package = verifier.SCALLOP_PROTOCOL_PACKAGE_ID
    published_package = "0xde5c09ad171544aa3724dc67216668c80e754860f419136a68d78504eb2e2805"
    abi_index = _move_package(
        tmp_path,
        """
        module protocol::borrow {
            public entry fun borrow_entry<T>(amount: u64, ctx: &mut TxContext) { abort 0 }
        }
        """,
        published_package,
    )
    abi_fn = abi_index.find_function("Scallop", "borrow", "borrow_entry")
    assert abi_fn is not None
    candidate = _candidate(
        module="borrow", function="borrow_entry", package_id=version_object_id
    )

    class _Client:
        def get_object(self, object_id: str) -> dict[str, Any]:
            if object_id == version_object_id:
                return {
                    "found": True,
                    "object_id": object_id,
                    "object_type": f"{original_package}::version::Version",
                    "package_modules": {},
                }
            if object_id == published_package:
                return _package_object(object_id, "borrow", "borrow_entry")
            return {"found": False, "object_id": object_id}

    resolved, source = verifier.resolve_onchain_package_id(
        candidate,
        abi_index=abi_index,
        abi_fn=abi_fn,
        grpc_client=_Client(),  # type: ignore[arg-type]
    )
    assert resolved == published_package
    assert source.endswith("_bytecode_verified")
    assert resolved != version_object_id

    class _OnlyObjects:
        def get_object(self, object_id: str) -> dict[str, Any]:
            return {
                "found": True,
                "object_id": object_id,
                "object_type": f"{original_package}::version::Version",
                "package_modules": {},
            }

    rejected, rejected_source = verifier.resolve_onchain_package_id(
        candidate, grpc_client=_OnlyObjects()  # type: ignore[arg-type]
    )
    assert rejected_source.endswith("_not_a_package")
    preflight = verifier.validate_candidate_ptb_preflight(
        candidate,
        abi_fn=None,
        resolved_pkg_id=rejected,
        pkg_source=rejected_source,
        build_meta={},
    )
    assert preflight["ok"] is False
    assert preflight["skip_reason"] == "RESOLVED_OBJECT_IS_NOT_PACKAGE"


def test_multistep_upgrade_family_uses_one_package_and_validates_linkage(tmp_path: Path) -> None:
    original_package = "0x" + "11" * 32
    stale_published_package = "0x" + "22" * 32
    abi_index = _move_package(
        tmp_path,
        """
        module protocol::flash_loan {
            public fun borrow_flash_loan<T>(
                market: &mut protocol::market::Market,
                amount: u64,
                ctx: &mut TxContext
            ): (sui::coin::Coin<T>, protocol::reserve::FlashLoan<T>) { abort 0 }

            public fun repay_flash_loan<T>(
                market: &mut protocol::market::Market,
                coin: sui::coin::Coin<T>,
                loan: protocol::reserve::FlashLoan<T>,
                ctx: &mut TxContext
            ) { abort 0 }
        }
        """,
        stale_published_package,
    )
    market_id = "0x" + "aa" * 32
    hydrated = [
        {
            "object_id": market_id,
            "initial_shared_version": 7,
            "type_tag": f"{original_package}::market::Market",
            "object_type": f"{original_package}::market::Market",
            "struct_name": "Market",
            "module_name": "market",
            "package_id": original_package,
        }
    ]
    _, _, meta = verifier.build_candidate_and_control_ptbs(
        _candidate(
            module="flash_loan",
            function="repay_flash_loan",
            package_id=original_package,
        ),
        resolved_objects={},
        abi_index=abi_index,
        hydrated_shared_objects=hydrated,
    )

    assert meta["command_count"] == 2
    assert meta["multistep_flow"]["same_package_family"] is True
    assert [cmd["package_id"] for cmd in meta["commands"]] == [
        original_package,
        original_package,
    ]
    assert stale_published_package not in {
        cmd["package_id"] for cmd in meta["commands"]
    }

    commands = [
        verifier.MoveCallCommand(stale_published_package, "flash_loan", "borrow_flash_loan"),
        verifier.MoveCallCommand(original_package, "flash_loan", "repay_flash_loan"),
    ]
    with pytest.raises(ValueError, match="PACKAGE_LINKAGE_MISMATCH"):
        verifier.validate_ptb_command_linkage(
            commands,
            multistep_flow={
                "same_package_family": True,
                "producer_command_index": 0,
                "consumer_command_index": 1,
            },
        )


def test_grpc_deadline_exceeded_is_clean_per_call_diagnostic(monkeypatch: pytest.MonkeyPatch) -> None:
    class _DeadlineExceeded(Exception):
        def code(self) -> str:
            return "StatusCode.DEADLINE_EXCEEDED"

        def details(self) -> str:
            return "deadline exceeded"

    client = verifier.LocalParallaxGrpcClient("localhost:9002", timeout_sec=0.01)

    def _raise_deadline(*args: Any, **kwargs: Any) -> bytes:
        raise _DeadlineExceeded()

    monkeypatch.setattr(client, "_unary", _raise_deadline)
    tx_bcs = verifier.build_unsigned_transaction_data_v1(
        inputs=[],
        commands=[
            verifier.MoveCallCommand(
                verifier.SUI_FRAMEWORK_PACKAGE_ID,
                "coin",
                "zero",
                type_arguments=(verifier.SUI_COIN_TYPE_TAG,),
            )
        ],
    )
    simulated = client.simulate_transaction(tx_bcs)
    assert simulated["grpc_ok"] is False
    assert simulated["execution_status"] == "GRPC_ERROR"
    assert simulated["grpc_code"] == "DEADLINE_EXCEEDED"
    assert simulated["error_kind"] == "DEADLINE_EXCEEDED"
    assert simulated["balance_changes"] == []
    assert simulated["duration_ms"] >= 0

    obj = client.get_object(verifier.SUI_CLOCK_OBJECT_ID)
    assert obj["found"] is False
    assert obj["grpc_code"] == "DEADLINE_EXCEEDED"
    info = client.get_service_info()
    assert info["grpc_ok"] is False
    assert info["grpc_code"] == "DEADLINE_EXCEEDED"


def test_formal_worker_configuration_defaults_and_safe_minimum() -> None:
    assert racer.resolve_formal_workers({"SHADOW_FORMAL_WORKERS": "3"}) == 3
    assert racer.resolve_formal_workers({"SHADOW_FORMAL_WORKERS": "0"}) == 1
    assert racer.resolve_formal_workers({"SHADOW_FORMAL_WORKERS": "invalid"}) == 1
    assert racer.resolve_formal_workers({"SHADOW_HOST_PROFILE": "vm1"}) == 2
    assert racer.resolve_formal_workers({"SHADOW_HOST_PROFILE": "vm2"}) == 4
    assert racer.resolve_formal_workers({}, data_root="/srv/shadow/prod") == 4


def test_parallel_formula_pool_preserves_deterministic_result_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue_dir = tmp_path / "grounded"
    shm_dir = tmp_path / "shm"
    legacy_dir = tmp_path / "legacy"
    runs_dir = tmp_path / "runs"
    for directory in (queue_dir, shm_dir, legacy_dir, runs_dir):
        directory.mkdir(parents=True)
    for name in ("a.smt2", "b.smt2"):
        (queue_dir / name).write_text(
            ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=math function=checked\n"
            "(set-logic QF_BV)\n(check-sat)\n",
            encoding="utf-8",
        )

    grounded, _ = racer.discover_grounded_smt_files(
        grounded_queue_dir=str(queue_dir), shm_dir=str(shm_dir), smt_dir=str(legacy_dir)
    )
    expected_items = racer._select_prioritized_grounded_batch(grounded, {}, 1000.0, str(queue_dir))
    expected_order = [Path(item[0]).name for item in expected_items]
    assert len(expected_order) == 2

    barrier = threading.Barrier(2)
    lock = threading.Lock()
    active = 0
    max_active = 0
    witness = "#x" + f"{1000:064x}"

    def _fake_race(path: str) -> tuple[dict[str, Any], dict[str, Any]]:
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        try:
            barrier.wait(timeout=3)
            if Path(path).name == "a.smt2":
                time.sleep(0.05)
            result = {
                "status": "SAT",
                "elapsed_ms": 1.0,
                "returncode": 0,
                "witness_hex": [witness],
                "witness_int": [],
                "raw_output": f"sat\n((x {witness}))",
            }
            return dict(result, solver="cvc5-test"), dict(result, solver="z3-test")
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(racer, "race_smt2", _fake_race)
    metrics = racer._empty_grounded_metrics("cvc5-test", "z3-test")
    result = racer.run_grounded_race_cycle(
        metrics,
        {},
        grounded_queue_dir=str(queue_dir),
        shm_dir=str(shm_dir),
        smt_dir=str(legacy_dir),
        metrics_path=str(runs_dir / "metrics.json"),
        shm_witness_path=str(shm_dir / "witnesses.json"),
        movy_runs_dir=str(runs_dir),
        now_ts=1000.0,
        workers=2,
    )

    assert result["raced"] == 2
    assert result["workers"] == 2
    assert max_active == 2
    recorded_order = [Path(row["seed_path"]).name for row in metrics["recent_races"]]
    assert recorded_order == expected_order
    saved_metrics = json.loads((runs_dir / "metrics.json").read_text(encoding="utf-8"))
    assert saved_metrics["formal_workers"] == 2


def test_concurrent_sqlite_writes_are_deterministic_and_wal_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE ipc_cross_protocol_ptb_seeds (
            seed_sha256 TEXT PRIMARY KEY,
            protocols_csv TEXT NOT NULL,
            checkpoint INTEGER NOT NULL,
            bcs_tx_v1 BLOB NOT NULL,
            executed_on_fork INTEGER NOT NULL DEFAULT 0,
            created_at_ms INTEGER NOT NULL
        ) STRICT
        """
    )
    conn.commit()
    conn.close()

    real_connect = sqlite3.connect
    connect_timeouts: list[float] = []

    def _recording_connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connect_timeouts.append(float(kwargs.get("timeout", 0.0)))
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(racer.sqlite3, "connect", _recording_connect)
    transmuter = racer.Z3SeedFeedbackTransmuter(checkpoint=341905794)
    model = {"amount_u64": 1000, "wide_u256": f"#x{(1 << 192):064x}"}

    expected = transmuter.transmute_sat_model_to_movy_seeds(
        model,
        "cetus_clmm",
        tmp_path,
        sqlite_db_path=db_path,
    )
    bcs_bytes = Path(expected["bcs_path"]).read_bytes()

    def _write_seed(_: int) -> bool:
        return transmuter._write_sqlite_ptb_seed(
            db_path,
            seed_sha256=expected["seed_sha256"],
            protocols_csv="cetus_clmm",
            checkpoint=341905794,
            bcs_bytes=bcs_bytes,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_write_seed, range(8)))

    assert all(results)
    assert connect_timeouts and all(timeout >= 5.0 for timeout in connect_timeouts)

    check = real_connect(db_path)
    rows = check.execute(
        "SELECT seed_sha256, bcs_tx_v1 FROM ipc_cross_protocol_ptb_seeds"
    ).fetchall()
    journal_mode = check.execute("PRAGMA journal_mode").fetchone()[0]
    check.close()
    assert len(rows) == 1
    assert rows[0][0] == expected["seed_sha256"]
    assert bytes(rows[0][1]) == bcs_bytes
    assert str(journal_mode).lower() == "wal"
