"""PKG174 measured-input -> validation queue -> verifier control contracts.

All stores and child processes are isolated synthetic E1 fixtures.  They never
establish production evidence: E2=0, E3=0 and full_loop_accepted=false for the
native task result.  No service, project database, graph or chain is touched.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import scripts.leontief_ucb_loop as loop  # noqa: E402
import scripts.real_dual_solver_smt_racer as racer  # noqa: E402
from src.sui_audit_workflow.scheduler import (  # noqa: E402
    CANONICAL_GATE_B_THRESHOLD,
    compute_two_witness_posterior,
    evaluate_control_validation_decision,
    evaluate_patched_control_attestation,
)

CHECKPOINT = 341_905_794
PACKAGE = "0x" + "1" * 64
SOURCE_SHA256 = "a" * 64
PATCH_SHA256 = "d" * 64


def _write_json(path: Path, document: dict) -> str:
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def _bus(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        assert connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
        connection.executescript("""
        CREATE TABLE ipc_smt_witnesses (
            witness_id TEXT PRIMARY KEY,
            property_id TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            formula_sha256 TEXT NOT NULL,
            source_sha256 TEXT NOT NULL DEFAULT '',
            bytecode_grounded INTEGER NOT NULL CHECK (bytecode_grounded IN (0,1)),
            non_vacuous_state TEXT NOT NULL CHECK (non_vacuous_state IN ('CONFIRMED_NON_VACUOUS','VACUOUS','UNCHECKED')),
            solver_family TEXT NOT NULL CHECK (solver_family IN ('z3','cvc5')),
            sat_status TEXT NOT NULL CHECK (sat_status IN ('SAT','UNSAT','UNKNOWN','TIMEOUT','ERROR')),
            witness_bcs BLOB,
            rlimit_units INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            created_at_ms INTEGER NOT NULL
        ) STRICT;
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL UNIQUE,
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
            witness_families_mask INTEGER NOT NULL DEFAULT 0,
            non_vacuous_verified INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
            bcs_tx_v1 BLOB,
            type_tags_bcs BLOB,
            patched_control_tx_bcs BLOB,
            status TEXT NOT NULL CHECK (status IN ('PENDING','CLAIMED','VERIFIED_E2','VERIFIED_E3','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
            patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
            patched_control TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK (patched_control IN ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')),
            evidence_tier TEXT NOT NULL DEFAULT 'E1' CHECK (evidence_tier IN ('E1','E2','E3','NONE')),
            net_delta_usd REAL NOT NULL DEFAULT 0.0,
            patched_profit_usd REAL,
            bayes_confidence REAL NOT NULL DEFAULT 0.0,
            verifier_signoff INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
            claimed_by TEXT,
            lease_until_ms INTEGER,
            created_at_ms INTEGER NOT NULL,
            updated_at_ms INTEGER NOT NULL,
            CHECK (status NOT IN ('UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE') OR evidence_tier = 'NONE'),
            CHECK (status != 'FALSIFIED' OR (patched_control_executed = 1 AND patched_control = 'REPRODUCED_FP')),
            CHECK (status != 'VERIFIED_E2' OR evidence_tier = 'E2'),
            CHECK (status != 'VERIFIED_E3' OR evidence_tier = 'E3'),
            CHECK (evidence_tier != 'E2' OR (
                status = 'VERIFIED_E2'
                AND secondary_tool IS NOT NULL
                AND secondary_family IS NOT NULL
                AND primary_family != secondary_family
                AND witness_families_mask > 0
                AND (witness_families_mask & (witness_families_mask - 1)) != 0
                AND non_vacuous_verified = 1
                AND patched_control_executed = 1
                AND patched_control = 'ZERO_LOSS_PASS'
                AND bayes_confidence >= 0.9346
            )),
            CHECK (evidence_tier != 'E3' OR (
                status = 'VERIFIED_E3'
                AND secondary_tool IS NOT NULL
                AND secondary_family IS NOT NULL
                AND primary_family != secondary_family
                AND witness_families_mask > 0
                AND (witness_families_mask & (witness_families_mask - 1)) != 0
                AND non_vacuous_verified = 1
                AND patched_control_executed = 1
                AND patched_control = 'ZERO_LOSS_PASS'
                AND bayes_confidence >= 0.9346
                AND net_delta_usd > 100.0
                AND verifier_signoff = 1
            ))
        ) STRICT;
        """)
        connection.commit()
    finally:
        connection.close()


def _petri_document() -> dict:
    coin = "0x" + "2" * 64 + "::coin::Coin"
    return {
        "schema_version": "pkg163-petri-closure-input-v1",
        "signature_sets": [{
            "signature_id": "pkg174-explicit-fixture",
            "package_digest": PACKAGE,
            "checkpoint": CHECKPOINT,
            "target_protocol": "fixture",
            "target_module": "vault",
            "target_function": "withdraw",
            "target_type": coin,
            "functions": [{
                "name": "withdraw",
                "entry_public": True,
                "effects": [{"type": coin, "delta": 1}],
                "required_caps": [],
                "hot_potato_types": [],
            }],
            "steps": 1,
            "timeout_ms": 2000,
        }],
    }


def _synthetic_unit_non_vacuity_proof(witness: dict) -> dict:
    """Build an explicitly synthetic unit binding, never a production proof."""
    model_bcs = b"\x01"
    return {
        "schema_version": "pkg174-non-vacuity-v1",
        "proof_type": "ANTECEDENT_REACHABILITY_MODEL",
        "status": "CONFIRMED_NON_VACUOUS",
        "model_bcs": "0x" + model_bcs.hex(),
        "model_sha256": hashlib.sha256(model_bcs).hexdigest(),
        "run_id": witness["run_id"],
        "formula_sha256": witness["formula_sha256"],
        "source_sha256": witness["source_sha256"],
        "mv_sha256": witness["mv_sha256"],
        "package_digest": witness["package_digest"],
        "checkpoint_seq": witness["checkpoint"],
    }


def _fixture(tmp_path: Path, *, include_petri: bool = True) -> dict:
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir(parents=True)
    memory.mkdir(parents=True)
    bus = ipc / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    mv = tmp_path / "vault.mv"
    mv.write_bytes(b"\xa1\x1c\xeb\x0bpkg174-fixture")
    mv_sha256 = hashlib.sha256(mv.read_bytes()).hexdigest()
    formula = tmp_path / "vault.smt2"
    formula.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=fixture module=vault function=withdraw "
        "archetype=PKG174_FIXTURE\n"
        f";; package_digest={PACKAGE}\n"
        f";; package_source_sha256={SOURCE_SHA256}\n"
        f";; mv_sha256={mv_sha256}\n"
        f";; mv_path={mv}\n"
        "(set-logic QF_BV)\n"
        "(declare-const amount (_ BitVec 64))\n"
        "(assert (bvugt amount #x0000000000000000))\n"
        "(check-sat)\n"
        "(get-value (amount))\n",
        encoding="utf-8",
    )
    formula_sha256 = hashlib.sha256(formula.read_bytes()).hexdigest()
    witness = {
        "run_id": "run-pkg174-fixture",
        "grounded": True,
        "provenance": "BYTECODE_GROUNDED_SMT2",
        "target": "fixture",
        "target_protocol": "fixture",
        "target_module": "vault",
        "target_function": "withdraw",
        "package_digest": PACKAGE,
        "checkpoint": CHECKPOINT,
        "predicate": "PKG174_FIXTURE",
        "smt2_file": str(formula),
        "formula_sha256": formula_sha256,
        "source_sha256": SOURCE_SHA256,
        "mv_sha256": mv_sha256,
        "mv_path": str(mv),
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        "evidence_solver_families": ["cvc5", "z3"],
        "cvc5": {"status": "SAT", "elapsed_ms": 2.0},
        "z3": {"status": "SAT", "elapsed_ms": 1.0},
        "witness_hex": ["#x0000000000000001"],
    }
    # This explicitly synthetic proof only exercises the unit-test binding
    # contract; it makes no claim about production antecedent reachability.
    witness["non_vacuity_proof"] = _synthetic_unit_non_vacuity_proof(witness)
    witness_document = {
        "grounded_only": True,
        "grounded_sat_count": 1,
        "witnesses": [witness],
    }
    witnesses_path = ipc / "solver_witnesses.json"
    witnesses_sha256 = _write_json(witnesses_path, witness_document)
    sources = {
        "solver_witnesses": {
            "path": str(witnesses_path),
            "sha256": witnesses_sha256,
            "witnesses": 1,
        }
    }
    petri_path = ipc / "petri_closure_signatures.json"
    if include_petri:
        petri_sha256 = _write_json(petri_path, _petri_document())
        sources["petri_closure_signatures"] = {
            "path": str(petri_path),
            "sha256": petri_sha256,
        }
    measured = {
        "schema_version": racer.MEASURED_INPUT_SCHEMA,
        "provenance": {"sources": sources},
    }
    measured_path = ipc / "unified_math_prob_inputs.json"
    _write_json(measured_path, measured)
    return {
        "ipc": ipc,
        "memory": memory,
        "bus": bus,
        "mv": mv,
        "formula": formula,
        "witness": witness,
        "witness_document": witness_document,
        "witnesses_path": witnesses_path,
        "measured": measured,
        "measured_path": measured_path,
        "petri_path": petri_path,
    }


def _rewrite_witness(fixture: dict, mutate) -> None:
    document = copy.deepcopy(fixture["witness_document"])
    mutate(document["witnesses"][0])
    digest = _write_json(fixture["witnesses_path"], document)
    measured = copy.deepcopy(fixture["measured"])
    measured["provenance"]["sources"]["solver_witnesses"]["sha256"] = digest
    _write_json(fixture["measured_path"], measured)
    fixture["witness_document"] = document
    fixture["measured"] = measured


def _mixed_case_witness(fixture: dict) -> dict:
    formula = fixture["formula"]
    formula.write_text(
        formula.read_text(encoding="utf-8")
        .replace("module=vault", "module=Vault")
        .replace("function=withdraw", "function=WithDraw"),
        encoding="utf-8",
    )
    witness = copy.deepcopy(fixture["witness"])
    witness["target_module"] = "Vault"
    witness["target_function"] = "WithDraw"
    witness["package_digest"] = PACKAGE.upper()
    witness["source_sha256"] = SOURCE_SHA256.upper()
    witness["mv_sha256"] = str(witness["mv_sha256"]).upper()
    witness["formula_sha256"] = hashlib.sha256(formula.read_bytes()).hexdigest()
    witness["non_vacuity_proof"]["formula_sha256"] = witness["formula_sha256"]
    return witness


def _fake_verifier(path: Path) -> None:
    path.write_text(
        """from __future__ import annotations
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--db-path', required=True)
parser.add_argument('--ipc-dir', required=True)
parser.add_argument('--json-out', required=True)
parser.add_argument('--job-ids', required=True)
args = parser.parse_args()
job_ids = [value.strip() for value in args.job_ids.split(',') if value.strip()]
connection = sqlite3.connect(args.db_path)
connection.row_factory = sqlite3.Row
receipts = []
try:
    for job_id in job_ids:
        row = connection.execute(
            'SELECT * FROM ipc_validation_queue WHERE job_id = ?', (job_id,)
        ).fetchone()
        if row is None:
            continue
        checkpoint = int(row['checkpoint'])
        receipts.append({
            'job_id': job_id,
            'processed_job_ids': [job_id],
            'target': f\"{row['target_protocol']}::{row['target_module']}::{row['target_function']}\",
            'package_digest': row['package_digest'],
            'checkpoint': checkpoint,
            'execution_status': 'SKIPPED_PREFLIGHT',
            'net_delta_usd': 0.0,
            'patched_control': {
                'control_verified': False,
                'patched_zero_loss': False,
                'distinct_patched_state': False,
                'attestation': {
                    'e2_gate_eligible': False,
                    'compiled_patch': None,
                    'version_guard': {'checkpoint_match': False},
                },
            },
            'e2_eligible': False,
            'e3_eligible': False,
        })
finally:
    connection.close()
processed = [row['job_id'] for row in receipts]
checkpoint = receipts[0]['checkpoint'] if receipts else 0
payload = {
    'schema_version': 'pkg64.parallax_e2_abi_verification.v3',
    'readonly': True,
    'db_rows_updated': 0,
    'synthetic_fixture': True,
    'candidate_fork_guard': {
        'compatible': True,
        'checkpoint_match': True,
        'checkpoint_9002': checkpoint,
        'checkpoint_9006': checkpoint,
    },
    'receipts': receipts,
    'processed_job_ids': processed,
    'summary': {
        'total_simulated': 0,
        'skipped_preflight_count': len(processed),
        'execution_success_count': 0,
        'distinct_patched_state_count': 0,
        'e2_eligible_count': 0,
        'e3_eligible_count': 0,
    },
}
out = Path(args.json_out)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(payload), encoding='utf-8')
sys.exit(int(os.environ.get('PKG174_VERIFIER_EXIT', '0')))
""",
        encoding="utf-8",
    )


def _queue_row(bus: Path, job_id: str) -> dict:
    connection = sqlite3.connect(bus)
    connection.row_factory = sqlite3.Row
    try:
        row = connection.execute(
            "SELECT * FROM ipc_validation_queue WHERE job_id = ?", (job_id,)
        ).fetchone()
        return dict(row) if row is not None else {}
    finally:
        connection.close()


def _control_row_counts(bus: Path) -> dict:
    connection = sqlite3.connect(bus)
    try:
        return {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "ipc_validation_queue",
                "ipc_smt_witnesses",
                "ipc_control_validation_bindings",
            )
        }
    finally:
        connection.close()


def _durable_ack_count(ipc: Path) -> int:
    state = ipc / "durable_outbox" / "daemon_validation_queue_state.sqlite3"
    if not state.is_file():
        return 0
    connection = sqlite3.connect(state)
    try:
        return connection.execute("SELECT COUNT(*) FROM daemon_inbox_ack").fetchone()[0]
    finally:
        connection.close()


def test_measured_input_queue_petri_verifier_reader_and_dedup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture(tmp_path)
    verifier = tmp_path / "verifier_fixture.py"
    _fake_verifier(verifier)
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_SCRIPT", str(verifier))
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_TIMEOUT_SECS", "10")

    result = loop._run_control_validation_once(
        ipc_dir=fixture["ipc"], memory_dir=fixture["memory"]
    )

    assert result["status"] == "CONTROL_VALIDATION_OK"
    assert result["exit_code"] == 0
    assert result["petri_closure_status"] == "SOLUTIONS_READY"
    assert result["petri_input_provenance"]["status"] == "BOUND"
    measured_job = result["measured_writer"]["new_job_ids"][0]
    assert result["measured_writer"]["bound_job_ids"] == [measured_job]
    assert measured_job.startswith("MEASURED-SMT-")
    assert measured_job in result["validation_queue_new_job_ids"]
    assert len(result["validation_queue_new_job_ids"]) == 2  # measured + Petri
    assert result["ptb_verifier_status"] == "COMPLETED"
    assert result["ptb_verifier_exit_code"] == 0
    assert result["ack"]["acked"] == 2
    assert result["measured_writer"]["witness_rows_written"] == 2
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False
    row = _queue_row(fixture["bus"], measured_job)
    assert row["status"] == "PENDING"
    assert row["evidence_tier"] == "E1"
    assert row["primary_family"] == "smt"
    assert row["secondary_family"] is None
    assert row["witness_families_mask"] == 1
    assert row["non_vacuous_verified"] == 1
    assert row["patched_control_executed"] == 0
    assert row["bayes_confidence"] == 0.0
    assert result["reader_decisions"][0]["next_decision"] == "ACK_PROCESSING_ONLY_NO_PROMOTION"
    assert "independent_witness_families_missing" in result["reader_decisions"][0]["reasons"]
    status = json.loads((fixture["ipc"] / "control_validation_status.json").read_text())
    assert status["validation_queue_new_job_ids"] == result["validation_queue_new_job_ids"]
    counts = _control_row_counts(fixture["bus"])
    ack_count = _durable_ack_count(fixture["ipc"])

    repeated = loop._run_control_validation_once(
        ipc_dir=fixture["ipc"], memory_dir=fixture["memory"]
    )
    assert repeated["status"] == "CONTROL_VALIDATION_OK"
    assert repeated["exit_code"] == 0
    assert repeated["measured_writer"]["status"] == "DEDUPED"
    assert repeated["measured_writer"]["new_job_ids"] == []
    assert repeated["measured_writer"]["bound_job_ids"] == [measured_job]
    assert repeated["validation_queue_new_job_ids"] == []
    assert repeated["ptb_verifier_status"] is None
    assert repeated["control_bindings_valid"] is True
    assert repeated["reader_decisions"][0]["processing_confirmed"] is True
    assert repeated["ack"]["acked"] == 0
    assert _control_row_counts(fixture["bus"]) == counts
    assert _durable_ack_count(fixture["ipc"]) == ack_count
    assert repeated["E2"] == 0 and repeated["E3"] == 0


def test_verifier_error_retries_deduped_bound_job_without_duplicate_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture(tmp_path)
    verifier = tmp_path / "verifier_fixture.py"
    _fake_verifier(verifier)
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_SCRIPT", str(verifier))
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_TIMEOUT_SECS", "10")
    monkeypatch.setenv("PKG174_VERIFIER_EXIT", "23")

    first = loop._run_control_validation_once(
        ipc_dir=fixture["ipc"], memory_dir=fixture["memory"]
    )
    assert first["status"] == "CONTROL_VALIDATION_INCOMPLETE"
    assert first["exit_code"] == 2
    assert first["ptb_verifier_status"] == "ERROR"
    assert first["ptb_verifier_exit_code"] == 23
    measured_job = first["measured_writer"]["bound_job_ids"][0]
    assert first["measured_writer"]["new_job_ids"] == [measured_job]
    counts = _control_row_counts(fixture["bus"])
    assert counts == {
        "ipc_validation_queue": 2,
        "ipc_smt_witnesses": 2,
        "ipc_control_validation_bindings": 1,
    }
    ack_count = _durable_ack_count(fixture["ipc"])

    monkeypatch.setenv("PKG174_VERIFIER_EXIT", "0")
    second = loop._run_control_validation_once(
        ipc_dir=fixture["ipc"], memory_dir=fixture["memory"]
    )
    assert second["status"] == "CONTROL_VALIDATION_OK"
    assert second["exit_code"] == 0
    assert second["measured_writer"]["status"] == "DEDUPED"
    assert second["measured_writer"]["new_job_ids"] == []
    assert second["measured_writer"]["bound_job_ids"] == [measured_job]
    assert second["measured_writer"]["deduped"] == 1
    assert second["measured_writer"]["witness_rows_written"] == 0
    assert second["measured_writer"]["reward"] == 0.0
    assert second["ptb_verifier_status"] == "COMPLETED"
    assert second["ptb_verifier_exit_code"] == 0
    assert second["ptb_verifier"]["job_ids"] == [measured_job]
    assert second["control_bindings_valid"] is True
    assert _control_row_counts(fixture["bus"]) == counts
    assert _durable_ack_count(fixture["ipc"]) == ack_count
    assert _queue_row(fixture["bus"], measured_job)["net_delta_usd"] == 0.0
    assert second["E2"] == 0 and second["E3"] == 0
    assert second["full_loop_accepted"] is False


def test_mixed_case_target_identity_and_digest_normalization(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    witness = _mixed_case_witness(fixture)
    prepared = racer._prepare_measured_witness(
        witness,
        measured_input_sha256="b" * 64,
        witnesses_sha256="c" * 64,
    )
    assert prepared["binding"]["target_module"] == "Vault"
    assert prepared["binding"]["target_function"] == "WithDraw"
    assert prepared["queue"]["target_module"] == "Vault"
    assert prepared["queue"]["target_function"] == "WithDraw"
    assert prepared["binding"]["package_digest"] == PACKAGE[2:]
    assert prepared["binding"]["source_sha256"] == SOURCE_SHA256


@pytest.mark.parametrize(
    ("field", "mismatched_value", "expected_reason"),
    (
        ("target_module", "vault", "formula_header_module_mismatch"),
        ("target_function", "withdraw", "formula_header_function_mismatch"),
    ),
)
def test_target_identity_case_mismatch_is_fail_closed(
    tmp_path: Path, field: str, mismatched_value: str, expected_reason: str
) -> None:
    fixture = _fixture(tmp_path)
    witness = _mixed_case_witness(fixture)
    witness[field] = mismatched_value
    with pytest.raises(ValueError, match=expected_reason):
        racer._prepare_measured_witness(
            witness,
            measured_input_sha256="b" * 64,
            witnesses_sha256="c" * 64,
        )


def test_formula_hash_mismatch_and_non_vacuity_negative_are_fail_closed(
    tmp_path: Path,
) -> None:
    fixture = _fixture(tmp_path)
    original = fixture["formula"].read_bytes()
    fixture["formula"].write_bytes(original + b"\n;; tampered after measurement\n")
    rejected = racer.publish_measured_input_validation_witnesses(
        fixture["measured_path"], fixture["bus"]
    )
    assert rejected["status"] == "NO_ELIGIBLE_WITNESS"
    assert rejected["new_job_ids"] == []
    assert rejected["rejected"][0]["reason"] == "formula_sha256_mismatch"
    assert _queue_row(fixture["bus"], "absent") == {}

    fixture["formula"].write_bytes(original)
    for state in ("UNCHECKED", "VACUOUS"):
        _rewrite_witness(
            fixture,
            lambda row, value=state: row.__setitem__("non_vacuous_state", value),
        )
        negative = racer.publish_measured_input_validation_witnesses(
            fixture["measured_path"], fixture["bus"]
        )
        assert negative["status"] == "NO_ELIGIBLE_WITNESS"
        assert negative["rejected"][0]["reason"] == "non_vacuity_not_confirmed"


def test_missing_non_vacuity_proof_is_fail_closed(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    _rewrite_witness(fixture, lambda row: row.pop("non_vacuity_proof"))

    result = racer.publish_measured_input_validation_witnesses(
        fixture["measured_path"], fixture["bus"]
    )

    assert result["status"] == "NO_ELIGIBLE_WITNESS"
    assert result["new_job_ids"] == []
    assert result["rejected"][0]["reason"] == "non_vacuity_proof_missing"
    assert _queue_row(fixture["bus"], "absent") == {}


def test_non_vacuity_proof_model_digest_mismatch_is_fail_closed(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    _rewrite_witness(
        fixture,
        lambda row: row["non_vacuity_proof"].__setitem__("model_sha256", "0" * 64),
    )

    result = racer.publish_measured_input_validation_witnesses(
        fixture["measured_path"], fixture["bus"]
    )

    assert result["status"] == "NO_ELIGIBLE_WITNESS"
    assert result["new_job_ids"] == []
    assert result["rejected"][0]["reason"] == "non_vacuity_proof_model_sha256_mismatch"
    assert _queue_row(fixture["bus"], "absent") == {}


def test_missing_run_or_immutable_identity_never_writes(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    for field in ("run_id", "package_digest", "source_sha256", "mv_sha256"):
        _rewrite_witness(fixture, lambda row, name=field: row.__setitem__(name, None))
        result = racer.publish_measured_input_validation_witnesses(
            fixture["measured_path"], fixture["bus"]
        )
        assert result["status"] == "NO_ELIGIBLE_WITNESS"
        assert result["new_job_ids"] == []
    connection = sqlite3.connect(fixture["bus"])
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM ipc_validation_queue"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM ipc_smt_witnesses"
        ).fetchone()[0] == 0
    finally:
        connection.close()


def test_racer_formula_hash_binds_exact_solver_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = tmp_path / "grounded"
    queue.mkdir()
    formula = queue / "derived.smt2"
    formula.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=fixture module=vault function=withdraw "
        "archetype=DERIVED_IDENTITY\n"
        "(set-logic QF_BV)\n"
        "(declare-const amount (_ BitVec 64))\n"
        "(check-sat)\n"
        "(get-value (amount))\n",
        encoding="utf-8",
    )
    original_sha256 = hashlib.sha256(formula.read_bytes()).hexdigest()
    consumed = []

    def fake_race(path: str):
        consumed.append((path, hashlib.sha256(Path(path).read_bytes()).hexdigest()))
        result = {
            "status": "SAT",
            "elapsed_ms": 1.0,
            "raw_output": "sat\n(model\n  (define-fun amount () (_ BitVec 64) #x0000000000000001)\n)\n",
            "witness_hex": ["#x0000000000000001"],
            "witness_int": [],
        }
        return dict(result, solver="cvc5"), dict(result, solver="z3")

    monkeypatch.setattr(racer, "race_smt2", fake_race)
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    metrics = {"recent_races": [], "recent_witness_races": []}
    result = racer.run_grounded_race_cycle(
        metrics,
        {},
        grounded_queue_dir=str(queue),
        shm_dir=str(ipc),
        smt_dir=str(tmp_path / "empty"),
        metrics_path=str(ipc / "metrics.json"),
        shm_witness_path=str(ipc / "solver_witnesses.json"),
        movy_runs_dir=str(tmp_path / "runs"),
        workers=1,
        include_bitwuzla=False,
    )
    assert result["raced"] == 1
    entry = metrics["recent_races"][0]
    raced_path = Path(entry["smt2_file"])
    assert raced_path.parent == ipc / "race_formulas"
    assert hashlib.sha256(raced_path.read_bytes()).hexdigest() == entry["formula_sha256"]
    assert entry["source_formula_sha256"] == original_sha256
    assert entry["source_smt2_file"] == str(formula)
    assert entry["run_id"] == metrics["last_run_id"]
    assert entry["independent_witness_families"] == ["smt"]
    assert entry["non_vacuous_state"] == "UNCHECKED"
    assert consumed and all(digest == entry["formula_sha256"] for _, digest in consumed)


def test_racer_uses_formula_snapshot_after_solver_deletes_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = tmp_path / "grounded"
    queue.mkdir()
    formula = queue / "fallback.smt2"
    formula.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=fixture module=vault function=withdraw "
        "archetype=POST_SOLVER_SNAPSHOT\n"
        ";; vacuous_requires=explicit_fixture_marker\n"
        "(set-logic QF_BV)\n"
        "(declare-const amount (_ BitVec 64))\n"
        "(check-sat)\n"
        "(get-value (amount))\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(racer, "inject_nonzero_smt_guards", lambda text: text)

    def fake_race(path: str):
        assert Path(path) == formula
        formula.unlink()
        result = {
            "status": "SAT",
            "elapsed_ms": 1.0,
            "raw_output": "sat\n(model\n  (define-fun amount () (_ BitVec 64) #x0000000000000001)\n)\n",
            "witness_hex": ["#x0000000000000001"],
            "witness_int": [],
        }
        return dict(result, solver="cvc5"), dict(result, solver="z3")

    monkeypatch.setattr(racer, "race_smt2", fake_race)
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    metrics = {"recent_races": [], "recent_witness_races": []}
    result = racer.run_grounded_race_cycle(
        metrics,
        {},
        grounded_queue_dir=str(queue),
        shm_dir=str(ipc),
        smt_dir=str(tmp_path / "empty"),
        metrics_path=str(ipc / "metrics.json"),
        shm_witness_path=str(ipc / "solver_witnesses.json"),
        movy_runs_dir=str(tmp_path / "runs"),
        workers=1,
        include_bitwuzla=False,
    )

    assert result["raced"] == 1
    assert result["witnesses_written"] == 1
    assert not formula.exists()
    assert metrics["recent_races"][0]["non_vacuous_state"] == "VACUOUS"
    persisted_metrics = json.loads((ipc / "metrics.json").read_text(encoding="utf-8"))
    assert persisted_metrics["total_races"] == 1
    witness_payload = json.loads((ipc / "solver_witnesses.json").read_text(encoding="utf-8"))
    assert len(witness_payload["witnesses"]) == 1
    assert witness_payload["witnesses"][0]["source_smt2_file"] == str(formula)


def test_racer_formula_read_skip_does_not_abort_remaining_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = tmp_path / "grounded"
    queue.mkdir()

    def write_formula(name: str, archetype: str) -> Path:
        formula = queue / name
        formula.write_text(
            ";; [BYTECODE_GROUNDED_SMT2] target=fixture module=vault function=withdraw "
            f"archetype={archetype}\n"
            "(set-logic QF_BV)\n"
            "(declare-const amount (_ BitVec 64))\n"
            "(check-sat)\n"
            "(get-value (amount))\n",
            encoding="utf-8",
        )
        return formula

    deleted = write_formula("deleted.smt2", "DELETED_AFTER_PARSE")
    solved = write_formula("solved.smt2", "SOLVED_AFTER_PEER_DELETE")
    real_parse = racer.parse_grounded_smt_details

    def delete_after_parse(path: str):
        details = real_parse(path)
        if Path(path) == deleted:
            deleted.unlink()
        return details

    consumed = []

    def fake_race(path: str):
        assert Path(path) != deleted
        consumed.append(path)
        result = {
            "status": "SAT",
            "elapsed_ms": 1.0,
            "raw_output": "sat\n(model\n  (define-fun amount () (_ BitVec 64) #x0000000000000001)\n)\n",
            "witness_hex": ["#x0000000000000001"],
            "witness_int": [],
        }
        return dict(result, solver="cvc5"), dict(result, solver="z3")

    monkeypatch.setattr(racer, "parse_grounded_smt_details", delete_after_parse)
    monkeypatch.setattr(racer, "race_smt2", fake_race)
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    metrics = {"recent_races": [], "recent_witness_races": []}
    result = racer.run_grounded_race_cycle(
        metrics,
        {},
        grounded_queue_dir=str(queue),
        shm_dir=str(ipc),
        smt_dir=str(tmp_path / "empty"),
        metrics_path=str(ipc / "metrics.json"),
        shm_witness_path=str(ipc / "solver_witnesses.json"),
        movy_runs_dir=str(tmp_path / "runs"),
        workers=2,
        include_bitwuzla=False,
    )

    assert result["raced"] == 1
    assert result["skipped"] == 1
    assert result["sat_added"] == 1
    assert result["witnesses_written"] == 1
    assert len(consumed) == 1
    assert metrics["formula_read_skipped"] == 1
    assert metrics["total_races"] == 1
    assert len(metrics["recent_races"]) == 1
    assert len(metrics["recent_witness_races"]) == 1
    skips = metrics["formula_read_skipped_details"]
    assert len(skips) == 1
    assert skips[0]["path"] == str(deleted)
    assert "FileNotFoundError" in skips[0]["error"]
    entry = metrics["recent_races"][0]
    assert entry["source_smt2_file"] == str(solved)
    assert entry["non_vacuous_state"] == "UNCHECKED"

    persisted_metrics = json.loads((ipc / "metrics.json").read_text(encoding="utf-8"))
    assert persisted_metrics["formula_read_skipped"] == 1
    assert persisted_metrics["total_races"] == 1
    witness_payload = json.loads((ipc / "solver_witnesses.json").read_text(encoding="utf-8"))
    assert len(witness_payload["witnesses"]) == 1
    assert witness_payload["witnesses"][0]["source_smt2_file"] == str(solved)


def _decision_fixture() -> tuple[dict, dict, dict, dict]:
    job_id = "MEASURED-SMT-fixture"
    binding = {
        "job_id": job_id,
        "run_id": "run-fixture",
        "target_protocol": "fixture",
        "target_module": "vault",
        "target_function": "withdraw",
        "package_digest": PACKAGE,
        "checkpoint_seq": CHECKPOINT,
        "formula_sha256": "1" * 64,
        "source_sha256": "2" * 64,
        "mv_sha256": "3" * 64,
    }
    binding["independent_witnesses"] = [
        {
            "job_id": job_id,
            "run_id": "run-fixture",
            "family": family,
            "formula_sha256": binding["formula_sha256"],
            "source_sha256": binding["source_sha256"],
            "mv_sha256": binding["mv_sha256"],
            "package_digest": PACKAGE,
            "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        }
        for family in ("smt", "semantics")
    ]
    queue = {
        **binding,
        "checkpoint": CHECKPOINT,
        "primary_family": "smt",
        "secondary_family": "semantics",
        "witness_families_mask": 3,
        "non_vacuous_verified": 1,
        "bayes_confidence": compute_two_witness_posterior(),
        "patched_control_executed": 1,
        "patched_control": "ZERO_LOSS_PASS",
        "verifier_signoff": 0,
    }
    attestation = {
        "e2_gate_eligible": True,
        "target_pkg_id": PACKAGE,
        "checkpoint_9006": CHECKPOINT,
        "compiled_patch": {"expected_patch_digest": PATCH_SHA256},
        "version_guard": {"checkpoint_match": True},
    }
    report = {
        "processed_job_ids": [job_id],
        "candidate_fork_guard": {
            "compatible": True,
            "checkpoint_match": True,
            "checkpoint_9002": CHECKPOINT,
            "checkpoint_9006": CHECKPOINT,
        },
    }
    receipt = {
        "job_id": job_id,
        "target": "fixture::vault::withdraw",
        "package_digest": PACKAGE,
        "checkpoint": CHECKPOINT,
        "e2_eligible": True,
        "e3_eligible": False,
        "net_delta_usd": 0.0,
        "patched_control": {
            "control_verified": True,
            "patched_zero_loss": True,
            "distinct_patched_state": True,
            "attestation": attestation,
        },
    }
    return binding, queue, report, receipt


def test_decision_requires_disjoint_witnesses_probability_and_real_control() -> None:
    binding, queue, report, receipt = _decision_fixture()
    assert queue["bayes_confidence"] >= CANONICAL_GATE_B_THRESHOLD
    assert evaluate_patched_control_attestation(
        receipt["patched_control"]["attestation"], PACKAGE, CHECKPOINT
    ) == (True, "ok")
    eligible = evaluate_control_validation_decision(
        binding=binding, queue_row=queue, verifier_report=report, verifier_receipt=receipt
    )
    assert eligible["E2"] == 1  # pure synthetic gate fixture, not task evidence
    assert eligible["E3"] == 0
    assert eligible["full_loop_accepted"] is False

    mutations = (
        ("independent_witness_families_missing", lambda b, q, p, r: q.__setitem__("secondary_family", "smt")),
        ("non_vacuity_not_verified", lambda b, q, p, r: q.__setitem__("non_vacuous_verified", 0)),
        ("p_bounty_below_threshold", lambda b, q, p, r: q.__setitem__("bayes_confidence", 0.0)),
        ("verifier_checkpoint_pair_mismatch", lambda b, q, p, r: p["candidate_fork_guard"].__setitem__("checkpoint_9006", CHECKPOINT + 1)),
        ("run_id_missing", lambda b, q, p, r: b.__setitem__("run_id", "")),
    )
    for expected, mutate in mutations:
        values = [copy.deepcopy(value) for value in (binding, queue, report, receipt)]
        mutate(*values)
        decision = evaluate_control_validation_decision(
            binding=values[0], queue_row=values[1], verifier_report=values[2], verifier_receipt=values[3]
        )
        assert decision["E2"] == 0 and decision["E3"] == 0
        assert expected in decision["reasons"]
        assert decision["full_loop_accepted"] is False

    calibration = copy.deepcopy(receipt)
    calibration["patched_control"]["attestation"] = {
        "e2_gate_eligible": False,
        "compiled_patch": None,
        "version_guard": {"checkpoint_match": False},
    }
    decision = evaluate_control_validation_decision(
        binding=binding, queue_row=queue, verifier_report=report, verifier_receipt=calibration
    )
    assert decision["E2"] == 0
    assert "e2_gate_eligible_false" in decision["reasons"]


def test_one_shot_missing_petri_input_stays_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _fixture(tmp_path, include_petri=False)
    verifier = tmp_path / "verifier_fixture.py"
    _fake_verifier(verifier)
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_SCRIPT", str(verifier))
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_TIMEOUT_SECS", "10")
    monkeypatch.setenv("PKG174_VERIFIER_EXIT", "0")
    result = loop._run_control_validation_once(
        ipc_dir=fixture["ipc"], memory_dir=fixture["memory"]
    )
    assert result["status"] == "CONTROL_VALIDATION_INCOMPLETE"
    assert result["exit_code"] == 2
    assert result["petri_closure_status"] == "MISSING_INPUT"
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False


def test_one_shot_petri_hash_mismatch_never_uses_default_or_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.ops import shadow_multi_graph_feedback_daemon as daemon

    fixture = _fixture(tmp_path)
    declared_path = tmp_path / "declared_petri_with_hash_mismatch.json"
    _write_json(declared_path, _petri_document())
    measured = copy.deepcopy(fixture["measured"])
    measured["provenance"]["sources"]["petri_closure_signatures"] = {
        "path": str(declared_path),
        "sha256": "0" * 64,
    }
    _write_json(fixture["measured_path"], measured)
    # Both fallback locations contain a valid-looking document.  Neither may
    # be inspected or consumed when the measured source binding is invalid.
    assert fixture["petri_path"].is_file()
    monkeypatch.setenv("SHADOW_PETRI_CLOSURE_SIGNATURES", str(fixture["petri_path"]))

    daemon_calls = []

    def forbidden_daemon_call(*args, **kwargs):
        daemon_calls.append((args, kwargs))
        raise AssertionError("unbound Petri input reached the daemon")

    monkeypatch.setattr(daemon, "_run_petri_closure_queue_step", forbidden_daemon_call)
    verifier = tmp_path / "verifier_fixture.py"
    _fake_verifier(verifier)
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_SCRIPT", str(verifier))
    monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_TIMEOUT_SECS", "10")
    monkeypatch.setenv("PKG174_VERIFIER_EXIT", "0")

    result = loop._run_control_validation_once(
        ipc_dir=fixture["ipc"], memory_dir=fixture["memory"]
    )

    assert daemon_calls == []
    assert result["status"] == "CONTROL_VALIDATION_INCOMPLETE"
    assert result["exit_code"] == 2
    assert result["petri_closure_status"] == "MISSING_INPUT"
    assert result["petri_closure"]["enqueued"] == 0
    assert result["petri_closure"]["new_job_ids"] == []
    assert result["petri_closure"]["ptb_enqueue_count"] == 0
    assert result["petri_closure"]["provenance"]["status"] == "MISSING_INPUT"
    assert "sha256" in result["petri_closure"]["error"]
    assert not any(
        str(job_id).startswith("PETRI-")
        for job_id in result["validation_queue_new_job_ids"]
    )
    connection = sqlite3.connect(fixture["bus"])
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM ipc_validation_queue WHERE job_id LIKE 'PETRI-%'"
        ).fetchone()[0] == 0
    finally:
        connection.close()


def test_main_exit_zero_two_and_real_verifier_exit_passthrough(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    verifier = tmp_path / "verifier_fixture.py"
    _fake_verifier(verifier)

    def configure(fixture: dict) -> None:
        monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_ONCE", "1")
        monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_IPC_DIR", str(fixture["ipc"]))
        monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_MEMORY_DIR", str(fixture["memory"]))
        monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_SCRIPT", str(verifier))
        monkeypatch.setenv("SHADOW_CONTROL_VALIDATION_VERIFIER_TIMEOUT_SECS", "10")

    success = _fixture(tmp_path / "success")
    configure(success)
    monkeypatch.setenv("PKG174_VERIFIER_EXIT", "0")
    assert loop.main() == 0
    success_payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert success_payload["status"] == "CONTROL_VALIDATION_OK"
    assert success_payload["ptb_verifier_exit_code"] == 0

    failure = _fixture(tmp_path / "failure")
    configure(failure)
    monkeypatch.setenv("PKG174_VERIFIER_EXIT", "23")
    assert loop.main() == 2
    failure_payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert failure_payload["status"] == "CONTROL_VALIDATION_INCOMPLETE"
    assert failure_payload["ptb_verifier_status"] == "ERROR"
    assert failure_payload["ptb_verifier_exit_code"] == 23
    assert failure_payload["exit_code"] == 2
    assert failure_payload["E2"] == 0 and failure_payload["E3"] == 0
    assert failure_payload["full_loop_accepted"] is False
