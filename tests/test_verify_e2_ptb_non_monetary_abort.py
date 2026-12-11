"""Unit tests for Phase 2A: verify_e2_ptb_on_parallax_9005 MoveAbort differential and read-only getter handling."""

import sqlite3
import struct
from pathlib import Path
from typing import Any

import pytest

import scripts.ops.verify_e2_ptb_on_parallax_9005 as verifier


def _create_single_candidate_fixture_db(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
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
    conn.execute(
        "INSERT INTO ipc_validation_queue VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            901,
            "JOB-DIFF-01",
            "PROP_DYN_SWITCHBOARD_RULE_636",
            "Switchboard",
            "rule",
            "assert_price_not_stale",
            "0x0688081e78440262a5841d707f99b88a7d01f933106f4e45689e3c6b963d48f6",
            341905794,
            "Movy",
            "fuzzer",
            "z3",
            "smt",
            66,
            1,
            "VERIFIED_E2",
            1,
            "ZERO_LOSS_PASS",
            "E2",
            0.0,
            0.934615,
            0,
        ),
    )
    conn.commit()
    conn.close()


class _MockClient(verifier.LocalParallaxGrpcClient):
    def __init__(self, endpoint: str, sim_result: dict[str, Any]) -> None:
        super().__init__(endpoint)
        self._sim_result = sim_result

    def get_service_info(self) -> dict[str, Any]:
        return {"chain": "mainnet", "epoch": 800, "checkpoint_height": 341905794}

    def get_object(self, object_id: str) -> dict[str, Any]:
        norm = "0x" + verifier.decode_sui_address_32(object_id).hex()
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
        res = dict(self._sim_result)
        res["duration_ms"] = 1.0
        return res


def test_extract_mutation_count_helper() -> None:
    """Test _extract_mutation_count handles list, tuple, int, missing, and None values safely."""
    assert verifier._extract_mutation_count({"mutated_objects": ["0x1", "0x2"]}) == 2
    assert verifier._extract_mutation_count({"mutated_objects": 3}) == 3
    assert verifier._extract_mutation_count({"mutated_objects": 0}) == 0
    assert verifier._extract_mutation_count({"mutated": ("0xa",)}) == 1
    assert verifier._extract_mutation_count({"mutated_objects_count": 5}) == 5
    assert verifier._extract_mutation_count({}) == 0
    assert verifier._extract_mutation_count({"mutated_objects": None}) == 0


def test_differential_move_abort_unpatched_fail_patched_success(tmp_path: Path) -> None:
    """Differential MoveAbort: unpatched :9002 fails/aborts while patched :9006 succeeds with distinct patched state."""
    db = tmp_path / "test_diff_abort.sqlite3"
    _create_single_candidate_fixture_db(db)

    cand_sim = {
        "grpc_ok": True,
        "grpc_error": None,
        "execution_status": "FAILURE",
        "abort_code": 1042,
        "error_description": "MoveAbort(rule, 1042)",
        "mutated_objects": 0,
        "balance_changes": [],
        "gas_used_mist": 1_000_000,
        "events_count": 0,
        "tx_digest": "UnpatchedAbortDigest",
    }
    ctrl_sim = {
        "grpc_ok": True,
        "grpc_error": None,
        "execution_status": "SUCCESS",
        "abort_code": None,
        "error_description": None,
        "mutated_objects": 1,
        "balance_changes": [],
        "gas_used_mist": 500_000,
        "events_count": 1,
        "tx_digest": "PatchedSuccessDigest",
    }

    client_unpatched = _MockClient("localhost:9002", cand_sim)
    client_patched = _MockClient("localhost:9006", ctrl_sim)

    report = verifier.verify_candidates_on_parallax(
        db_path=db,
        client=client_unpatched,
        patched_client=client_patched,
    )

    assert report["summary"]["total_simulated"] == 1
    assert report["summary"]["e2_eligible_count"] == 1
    assert report["summary"]["e3_eligible_count"] == 0

    rec = report["receipts"][0]
    assert rec["execution_status"] == "FAILURE"
    assert rec["abort_code"] == 1042
    assert rec["patched_control"]["execution_status"] == "SUCCESS"
    assert rec["patched_control"]["control_verified"] is True
    assert rec["patched_control"]["distinct_patched_state"] is True
    assert rec["e2_eligible"] is True
    assert rec["e2_classification"] == "E2_TECHNICAL_ABORT_DIFFERENTIAL"
    assert rec["e3_eligible"] is False
    assert rec["read_only_getter_non_exploit"] is False


def test_read_only_getter_zero_mutation_identical_status(tmp_path: Path) -> None:
    """Zero-mutation identical read-only getter is tagged read_only_getter_non_exploit = True and rejected as non-exploit."""
    db = tmp_path / "test_getter.sqlite3"
    _create_single_candidate_fixture_db(db)

    getter_sim = {
        "grpc_ok": True,
        "grpc_error": None,
        "execution_status": "SUCCESS",
        "abort_code": None,
        "error_description": None,
        "mutated_objects": 0,
        "balance_changes": [],
        "gas_used_mist": 300_000,
        "events_count": 0,
        "tx_digest": "GetterDigest",
    }

    client_unpatched = _MockClient("localhost:9002", getter_sim)
    client_patched = _MockClient("localhost:9006", getter_sim)

    report = verifier.verify_candidates_on_parallax(
        db_path=db,
        client=client_unpatched,
        patched_client=client_patched,
    )

    assert report["summary"]["total_simulated"] == 1
    assert report["summary"]["e2_eligible_count"] == 0

    rec = report["receipts"][0]
    assert rec["read_only_getter_non_exploit"] is True
    assert rec["mutated_objects_count"] == 0
    assert rec["e2_eligible"] is False
    assert rec["e2_classification"] == "READ_ONLY_GETTER_NON_EXPLOIT"
    assert rec["e3_eligible"] is False


def test_fail_closed_rejection_when_both_forks_fail_identically(tmp_path: Path) -> None:
    """Fail-closed rejection when both forks fail identically (both MoveAbort code 7)."""
    db = tmp_path / "test_both_fail.sqlite3"
    _create_single_candidate_fixture_db(db)

    fail_sim = {
        "grpc_ok": True,
        "grpc_error": None,
        "execution_status": "FAILURE",
        "abort_code": 7,
        "error_description": "MoveAbort(rule, 7)",
        "mutated_objects": 0,
        "balance_changes": [],
        "gas_used_mist": 1_000_000,
        "events_count": 0,
        "tx_digest": "BothFailDigest",
    }

    client_unpatched = _MockClient("localhost:9002", fail_sim)
    client_patched = _MockClient("localhost:9006", fail_sim)

    report = verifier.verify_candidates_on_parallax(
        db_path=db,
        client=client_unpatched,
        patched_client=client_patched,
    )

    assert report["summary"]["total_simulated"] == 1
    assert report["summary"]["e2_eligible_count"] == 0

    rec = report["receipts"][0]
    assert rec["e2_eligible"] is False
    assert rec["e2_classification"] == "FAIL_CLOSED_IDENTICAL_FAILURE"
    assert rec["e3_eligible"] is False
    assert rec["read_only_getter_non_exploit"] is False
