"""Offline E1 contracts for VM2->VM1 measured-source replication.

All writes use tmp_path.  The fake SSH runner checks argv/hash/timeout behavior
only; it is NOT a live VM, E2 or E3 execution claim.  No test touches priors,
production source files, systemd state or the existing evidence transport.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import subprocess
from pathlib import Path, PurePosixPath

import pytest


sync = importlib.import_module("scripts.ops.sync_measured_input_sources")
REPO = Path(__file__).resolve().parents[1]


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_ledger(path: Path, rows: list[dict]) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = b"".join((json.dumps(row) + "\n").encode("utf-8") for row in rows)
    path.write_bytes(data)
    return data


def _read_ledger(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _witness(witness_id: str, solver: str) -> dict:
    return {
        "witness_id": witness_id,
        "property_id": "vault::withdraw::checked_amount",
        "target_module": "vault",
        "target_function": "withdraw",
        "package_digest": "a" * 64,
        "formula_sha256": "b" * 64,
        "source_sha256": "c" * 64,
        "bytecode_grounded": 1,
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        "solver_family": solver,
        "sat_status": "SAT",
        "witness_bcs": [2, 14],
        "rlimit_units": 0,
        "duration_ms": 3,
    }


def _decision(decision_id: str, tx_digest: str) -> dict:
    return {
        "decision_id": decision_id,
        "decision": "FALSE_POSITIVE_NOT_REPRODUCIBLE_ON_MOVE_VM",
        "families": ["z3", "cvc5"],
        "tx_digest": tx_digest,
    }


def _real_shaped_merge_fixture(tmp_path: Path) -> tuple[Path, Path, Path, Path, bytes]:
    staged = tmp_path / "staged-vm2"
    memory = tmp_path / "local-memory"
    ipc = tmp_path / "local-ipc"
    local_ledger = memory / "verified_findings_ledger.jsonl"
    local_rows = [
        {
            "canonical_finding_key": "local-z3",
            "evidence_tier": "E1_UNVERIFIED_CLAIM",
            "frameworks": ["z3"],
            "detector": "SMT_RACE_Z3",
            "timestamp": 100.0,
        },
        {
            "canonical_finding_key": "shared-key",
            "evidence_tier": "E1_UNVERIFIED_CLAIM",
            "frameworks": ["z3"],
            "local_only": "must-survive",
            "timestamp": 101.0,
        },
    ]
    original_ledger = _write_ledger(local_ledger, local_rows)
    remote_rows = [
        {
            "canonical_finding_key": "shared-key",
            "evidence_tier": "E2_TECHNICAL",
            "frameworks": ["z3", "cvc5"],
            "remote_only": "must-not-replace-local",
        },
        {
            "canonical_finding_key": "remote-cvc5",
            "evidence_tier": "E2_TECHNICAL",
            "run_id": "offline-real-shaped-fixture",
            "frameworks": ["z3", "cvc5"],
            "detector": "SMT_RACE_CVC5",
            "timestamp": 102.0,
        },
        {
            "canonical_finding_key": "remote-cvc5",
            "evidence_tier": "E3_VERIFIED",
            "frameworks": ["z3", "cvc5"],
            "note": "duplicate key must not promote the first appended row",
        },
        {"evidence_tier": "E1_UNVERIFIED_CLAIM", "frameworks": ["cvc5"]},
    ]
    _write_ledger(staged / "data/memory/verified_findings_ledger.jsonl", remote_rows)
    _write_json(
        ipc / "solver_witnesses.json",
        {"grounded_only": True, "historical_sat_counter": 1, "witnesses": [_witness("w-z3", "z3")]},
    )
    _write_json(
        staged / "ipc/solver_witnesses.json",
        {
            "grounded_only": True,
            "historical_sat_counter": 999,
            "witnesses": [
                dict(_witness("w-z3", "remote-must-not-overwrite")),
                _witness("w-cvc5", "cvc5"),
            ],
        },
    )
    _write_json(
        ipc / "grounded_false_positive_decisions.json",
        {
            "schema_version": "pkg165-grounded-false-positive-decisions-v1",
            "decisions": [_decision("d-local", "A" * 44)],
        },
    )
    _write_json(
        staged / "ipc/grounded_false_positive_decisions.json",
        {
            "schema_version": "pkg165-grounded-false-positive-decisions-v1",
            "decisions": [
                dict(_decision("d-local", "B" * 44)),
                _decision("d-remote", "C" * 44),
            ],
        },
    )
    return staged, memory, ipc, local_ledger, original_ledger


def test_real_shaped_additive_merge_and_idempotent_replay(tmp_path: Path) -> None:
    staged, memory, ipc, local_ledger, original_ledger = _real_shaped_merge_fixture(tmp_path)
    manifest = ipc / "receipt.json"
    first = sync.merge_staged_sources(
        staged_root=staged,
        memory_dir=memory,
        ipc_dir=ipc,
        manifest_path=manifest,
    )
    assert first["status"] == "SUCCESS"
    assert first["E2"] == 0 and first["E3"] == 0
    assert first["full_loop_accepted"] is False
    assert first["local_priors_modified"] is False
    assert first["counts"]["verified_findings_ledger"] == {
        "records_before": 2,
        "records_after": 3,
        "records_appended": 1,
    }
    ledger_bytes = local_ledger.read_bytes()
    assert ledger_bytes.startswith(original_ledger)
    rows = {row["canonical_finding_key"]: row for row in _read_ledger(local_ledger)}
    assert rows["shared-key"]["evidence_tier"] == "E1_UNVERIFIED_CLAIM"
    assert rows["shared-key"]["local_only"] == "must-survive"
    assert "remote_only" not in rows["shared-key"]
    assert rows["remote-cvc5"]["evidence_tier"] == "E2_TECHNICAL"
    assert first["sources"]["verified_findings_ledger"]["duplicate_canonical_finding_keys"] == 2
    assert first["sources"]["verified_findings_ledger"]["remote_records_missing_canonical_finding_key"] == 1

    witnesses = json.loads((ipc / "solver_witnesses.json").read_text(encoding="utf-8"))
    assert witnesses["historical_sat_counter"] == 1
    assert [row["witness_id"] for row in witnesses["witnesses"]] == ["w-z3", "w-cvc5"]
    assert witnesses["witnesses"][0]["solver_family"] == "z3"
    decisions = json.loads((ipc / "grounded_false_positive_decisions.json").read_text(encoding="utf-8"))
    assert [row["decision_id"] for row in decisions["decisions"]] == ["d-local", "d-remote"]
    assert decisions["decisions"][0]["tx_digest"] == "A" * 44

    for name, local_path in (
        ("verified_findings_ledger", local_ledger),
        ("solver_witnesses", ipc / "solver_witnesses.json"),
        ("grounded_false_positive_decisions", ipc / "grounded_false_positive_decisions.json"),
    ):
        report = first["sources"][name]
        assert report["local_sha256_readback"] == hashlib.sha256(local_path.read_bytes()).hexdigest()
        assert report["source_sha256_before"] == report["source_sha256_after"]
        assert report["transferred_sha256"] == report["source_sha256_before"]
    assert not (memory / "leontief_atlas_priors.json").exists()
    assert not (ipc / "unified_math_prob_inputs.json").exists()

    hashes_before_replay = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (local_ledger, ipc / "solver_witnesses.json", ipc / "grounded_false_positive_decisions.json")
    }
    second = sync.merge_staged_sources(
        staged_root=staged,
        memory_dir=memory,
        ipc_dir=ipc,
        manifest_path=manifest,
    )
    assert second["counts"]["verified_findings_ledger"]["records_appended"] == 0
    assert second["counts"]["solver_witnesses"]["records_appended"] == 0
    assert second["counts"]["grounded_false_positive_decisions"]["records_appended"] == 0
    for path, digest in hashes_before_replay.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest


def test_missing_required_source_fails_before_any_local_write(tmp_path: Path) -> None:
    staged = tmp_path / "staged"
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    local_ledger = memory / "verified_findings_ledger.jsonl"
    original = _write_ledger(local_ledger, [{"canonical_finding_key": "local", "evidence_tier": "E1"}])
    _write_ledger(staged / "data/memory/verified_findings_ledger.jsonl", [{"canonical_finding_key": "remote"}])
    with pytest.raises(FileNotFoundError, match="solver_witnesses"):
        sync.merge_staged_sources(
            staged_root=staged,
            memory_dir=memory,
            ipc_dir=ipc,
            manifest_path=ipc / "must-not-exist.json",
        )
    assert local_ledger.read_bytes() == original
    assert not (ipc / "must-not-exist.json").exists()
    assert not (ipc / "solver_witnesses.json").exists()


def test_existing_measured_reader_uses_merged_families_without_prior_replacement(tmp_path: Path) -> None:
    staged, memory, ipc, _local_ledger, _original_ledger = _real_shaped_merge_fixture(tmp_path)
    priors_path = memory / "leontief_atlas_priors.json"
    _write_json(
        priors_path,
        {
            "schema_version": 1,
            "snapshot_sha256": "d" * 64,
            "checkpoint_seq": 341905794,
            "generation_id": "offline-merged-source-fixture",
            "priors": {"sui::vault::withdraw": 0.42},
        },
    )
    priors_before = priors_path.read_bytes()
    sync.merge_staged_sources(
        staged_root=staged,
        memory_dir=memory,
        ipc_dir=ipc,
        manifest_path=ipc / "receipt.json",
    )
    from research.quality_atlas.unified_math_measured_inputs import publish_unified_math_measured_inputs

    published = publish_unified_math_measured_inputs(ipc_dir=ipc, memory_dir=memory)
    assert published["status"] == "PUBLISHED"
    assert published["ledger_entries"] == 3
    artifact = json.loads((ipc / "unified_math_prob_inputs.json").read_text(encoding="utf-8"))
    measured = artifact["provenance"]["measured"]
    assert {measured["family_a"], measured["family_b"]} == {"z3", "cvc5"}
    assert measured["verified_entries"] == 1
    assert priors_path.read_bytes() == priors_before


def test_optional_decisions_absent_and_new_local_hashes(tmp_path: Path) -> None:
    staged = tmp_path / "staged"
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    _write_ledger(
        staged / "data/memory/verified_findings_ledger.jsonl",
        [{"canonical_finding_key": "remote", "evidence_tier": "E1_UNVERIFIED_CLAIM"}],
    )
    _write_json(staged / "ipc/solver_witnesses.json", {"grounded_only": True, "witnesses": [_witness("w1", "cvc5")]})
    result = sync.merge_staged_sources(
        staged_root=staged,
        memory_dir=memory,
        ipc_dir=ipc,
        manifest_path=ipc / "receipt.json",
    )
    assert result["sources"]["verified_findings_ledger"]["local_sha256_before"] is None
    assert result["sources"]["solver_witnesses"]["local_sha256_before"] is None
    assert result["sources"]["solver_witnesses"]["status"] == "ADDED"
    assert result["sources"]["solver_witnesses"]["records_appended"] == 1
    assert result["sources"]["grounded_false_positive_decisions"]["status"] == "SOURCE_ABSENT"
    assert not (ipc / "grounded_false_positive_decisions.json").exists()


def _ssh_runner(payload: bytes, calls: list, *, after_sha256: str | None = None):
    digest = hashlib.sha256(payload).hexdigest()
    probe_count = 0

    def run(command, **kwargs):
        nonlocal probe_count
        calls.append((command, kwargs))
        if kwargs["stdout"] is subprocess.PIPE:
            probe_count += 1
            observed = digest if probe_count == 1 or after_sha256 is None else after_sha256
            body = json.dumps({"exists": True, "size": len(payload), "sha256": observed}).encode("utf-8")
            return subprocess.CompletedProcess(command, 0, stdout=body, stderr=b"")
        kwargs["stdout"].write(payload)
        return subprocess.CompletedProcess(command, 0, stdout=None, stderr=b"")

    return run


def test_ssh_command_hash_readback_and_timeout_contract(tmp_path: Path) -> None:
    key = tmp_path / "fixture-key"
    key.write_text("not-a-credential-test-fixture", encoding="utf-8")
    payload = b'{"grounded_only":true,"witnesses":[]}\n'
    calls: list = []
    observation = sync.fetch_remote_source(
        sync.SOURCE_SPECS[1],
        remote_root=PurePosixPath("/srv/shadow/prod"),
        staged_root=tmp_path / "staged",
        ssh_key=key,
        connect_timeout=7,
        timeout=9,
        max_source_bytes=4096,
        runner=_ssh_runner(payload, calls),
    )
    assert len(calls) == 3  # remote before, bounded transfer, remote after
    assert observation["source_sha256_before"] == observation["source_sha256_after"]
    assert observation["transferred_sha256"] == hashlib.sha256(payload).hexdigest()
    for command, kwargs in calls:
        assert isinstance(command, list)
        assert command[0] == "/usr/bin/ssh"
        assert command[-3] == "--"
        assert command[-2] == sync.VM2_PRIVATE_DESTINATION
        assert "BatchMode=yes" in command and "IdentitiesOnly=yes" in command
        assert "ConnectTimeout=7" in command
        assert str(key) in command
        assert kwargs["shell"] is False
        assert kwargs["timeout"] == 9
        assert kwargs["stdin"] is subprocess.DEVNULL


def test_remote_after_hash_mismatch_is_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync.shutil, "which", lambda _name: "ssh-fixture")
    key = tmp_path / "fixture-key"
    key.write_text("fixture", encoding="utf-8")
    calls: list = []
    with pytest.raises(RuntimeError, match="remote_source_changed_during_transfer"):
        sync.fetch_remote_source(
            sync.SOURCE_SPECS[0],
            remote_root=PurePosixPath("/srv/shadow/prod"),
            staged_root=tmp_path / "staged",
            ssh_key=key,
            runner=_ssh_runner(b"{}", calls, after_sha256="0" * 64),
        )
    assert len(calls) == 3


def test_vm1_only_units_are_independent_of_evidence_transport() -> None:
    service_name = "shadow-vm1-measured-input-source-sync.service"
    timer_name = "shadow-vm1-measured-input-source-sync.timer"
    config = json.loads((REPO / "config/environments.json").read_text(encoding="utf-8"))
    roles = config["ersin5_canonical_root_deploy_2026_12_31"]["role_units"]
    assert service_name in roles["vm1"] and timer_name in roles["vm1"]
    assert service_name not in roles["vm2"] and timer_name not in roles["vm2"]
    unit_dir = REPO / "scripts/monitoring/systemd"
    service = (unit_dir / service_name).read_text(encoding="utf-8")
    timer = (unit_dir / timer_name).read_text(encoding="utf-8")
    assert "Type=oneshot" in service
    assert "scripts/ops/sync_measured_input_sources.py" in service
    assert "/home/azureuser/.ssh/shadow_cross_node_ed25519" in service
    assert "shadow-vm1-cross-node-evidence-transport" not in service
    assert "sync_jetson_leontief_cross_node.py" not in service
    assert "OnUnitInactiveSec=60s" in timer


def test_production_run_rejects_noncanonical_layout_before_any_write(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="canonical_vm1_layout_required"):
        sync.run_replication(
            memory_dir=tmp_path / "other-memory",
            ipc_dir=tmp_path / "other-ipc",
            ssh_key=tmp_path / "not-used",
        )
    assert not (tmp_path / "other-ipc").exists()


def test_atomic_write_rejects_traversal_and_remote_argv_rejects_unapproved_input(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsafe_local_output_path"):
        sync._atomic_write_bytes(tmp_path / "../escape.json", b"{}")
    with pytest.raises(ValueError, match="remote_program_not_allowlisted"):
        sync._remote_command_line([
            "/usr/bin/python3", "-c", "print(1)",
            "/srv/shadow/prod/data/memory/verified_findings_ledger.jsonl", "16",
        ])
    with pytest.raises(ValueError, match="unsafe_remote_source_path"):
        sync._remote_command_line([
            "/usr/bin/python3", "-c", sync._REMOTE_TRANSFER,
            "/etc/passwd", "16",
        ])


def test_atomic_write_canonical_containment_positive_and_outside_negative(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "receipt.json"
    sync._atomic_write_bytes(target, b"{}\n")
    assert target.read_bytes() == b"{}\n"

    outside = Path(os.path.abspath(os.sep)) / f"{tmp_path.name}-outside-allowlist.json"
    with pytest.raises(ValueError, match="local_output_outside_allowlist"):
        sync._atomic_write_bytes(outside, b"must-not-be-written")
    assert not outside.exists()


def _valid_remote_transfer_argv() -> list[str]:
    return [
        "/usr/bin/python3", "-c", sync._REMOTE_TRANSFER,
        "/srv/shadow/prod/ipc/solver_witnesses.json", "4096",
    ]


def _forbid_ssh_process(*_args, **_kwargs):
    pytest.fail("rejected SSH input must not reach the process runner")


@pytest.mark.parametrize("bad", [0, 61, -1, True, 1.5, "15"])
def test_ssh_connect_timeout_is_bounded_before_process(tmp_path: Path, bad: object) -> None:
    with pytest.raises(ValueError, match="ssh_connect_timeout_out_of_bounds"):
        sync._run_ssh(
            _valid_remote_transfer_argv(),
            ssh_key=tmp_path / "fixture-key",
            connect_timeout=bad,
            timeout=9,
            runner=_forbid_ssh_process,
        )


@pytest.mark.parametrize("bad", [0, 4, 301, -1, True, 1.5, "9"])
def test_ssh_process_timeout_is_bounded_before_process(tmp_path: Path, bad: object) -> None:
    with pytest.raises(ValueError, match="ssh_timeout_out_of_bounds"):
        sync._run_ssh(
            _valid_remote_transfer_argv(),
            ssh_key=tmp_path / "fixture-key",
            connect_timeout=7,
            timeout=bad,
            runner=_forbid_ssh_process,
        )
