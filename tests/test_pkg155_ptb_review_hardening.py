"""PKG-155 CodeRabbit review hardening with synthetic local fixtures only."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping

import pytest

from scripts.ops import seed_and_attest_parallax_control_9006 as attest
from scripts.ops import stage_patched_control_package as stager
from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier


PACKAGE_ID = "0x" + "a1" * 32
OTHER_PACKAGE_ID = "0x" + "b2" * 32
OLD_PACKAGE_ID = "0x" + "c3" * 32
POOL_ID = "0x" + "d4" * 32
SUI = verifier.SUI_COIN_TYPE_TAG
USDC = verifier.USDC_COIN_TYPE_TAG


def _param(name: str, type_str: str, *, ref: bool = False, mut: bool = False):
    return verifier.MoveParam(name, type_str, mut, ref, False)


def _fn(
    module: str,
    function: str,
    *,
    params=(),
    returns=(),
    type_params=(),
    struct_map=(),
    abilities=(),
    module_addr: str = PACKAGE_ID,
    published_at: str = PACKAGE_ID,
):
    params = tuple(params)
    return verifier.MoveFunctionAbi(
        module_addr=module_addr,
        module_name=module,
        function_name=function,
        visibility="public",
        is_callable_from_ptb=True,
        is_test_only=False,
        type_params=tuple(type_params),
        params=params,
        explicit_ptb_params=params,
        return_types=tuple(returns),
        package_name="pkg155_review",
        published_at=published_at,
        struct_module_map=tuple(struct_map),
        struct_abilities=tuple(abilities),
    )


def _index(*functions):
    index = verifier.MoveAbiIndex()
    for function in functions:
        index.add_function(function)
    return index


def _flash_functions():
    struct_map = (("Pool", "pool"), ("Coin", "coin"), ("Receipt", "flash_loan"))
    producer = _fn(
        "flash_loan",
        "flash_loan",
        params=(
            _param("pool", "&mut Pool<T>", ref=True, mut=True),
            _param("amount", "u64"),
        ),
        returns=("Coin<T>", "Receipt<T>"),
        type_params=("T",),
        struct_map=struct_map,
        abilities=(("Receipt", ()),),
    )
    target = _fn(
        "swap",
        "target",
        params=(_param("coin", "Coin<T>"),),
        returns=("Coin<T>",),
        type_params=("T",),
        struct_map=struct_map,
    )
    repay = _fn(
        "flash_loan",
        "repay",
        params=(
            _param("pool", "&mut Pool<T>", ref=True, mut=True),
            _param("coin", "Coin<T>"),
            _param("receipt", "Receipt<T>"),
        ),
        type_params=("T",),
        struct_map=struct_map,
    )
    return producer, target, repay


def _flash_objects():
    return {
        "pool": {
            "found": True,
            "object_id": POOL_ID,
            "object_type": f"{PACKAGE_ID}::pool::Pool<{SUI}>",
            "initial_shared_version": 77,
            "is_consensus_shared": True,
        }
    }


def _build(target, index):
    return verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID,
        target_fn=target,
        abi_index=index,
        resolved_objects=_flash_objects(),
        witness_bytes=b"\x07" * 8,
        patched_control=False,
    )


def test_move_types_resolve_imports_aliases_and_defining_packages(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    sources.mkdir()
    (tmp_path / "Move.toml").write_text(
        "[package]\n"
        'name = "Pkg155Review"\n'
        f'published-at = "{PACKAGE_ID}"\n'
        "[addresses]\n"
        f'fixture = "{PACKAGE_ID}"\n'
        f'other = "{OTHER_PACKAGE_ID}"\n'
        f'USD = "{PACKAGE_ID}"\n'
        f'Usd = "{OTHER_PACKAGE_ID}"\n'
        'sui = "0x2"\n',
        encoding="utf-8",
    )
    (sources / "pool.move").write_text(
        "module fixture::pool {\n"
        "    use 0x2::sui::SUI;\n"
        "    use 0x2::coin::{Self, Coin};\n"
        "    use other::pool as ext_pool;\n"
        "    use other::pool::{Self as grouped_pool, Pool as GroupedPool};\n"
        "    use other::coins::{USD, Usd};\n"
        "    use other::pool::Pool as ExternalPool;\n"
        "    struct Pool<phantom T> has key { id: UID }\n"
        "    public entry fun use_pool("
        "pool: &mut ExternalPool<SUI>, coin: Coin<SUI>) { abort 0 }\n"
        "}\n",
        encoding="utf-8",
    )
    index = verifier.scan_move_targets_abi([tmp_path])
    fn = index.find_function("Pkg155Review", "pool", "use_pool")
    assert fn is not None
    context = verifier._move_type_context(fn)

    for pattern, concrete in (
        ("Pool<SUI>", f"{PACKAGE_ID}::pool::Pool<0x2::sui::SUI>"),
        ("ExternalPool<SUI>", f"{OTHER_PACKAGE_ID}::pool::Pool<0x2::sui::SUI>"),
        ("ext_pool::Pool<SUI>", f"{OTHER_PACKAGE_ID}::pool::Pool<0x2::sui::SUI>"),
        ("grouped_pool::Pool<SUI>", f"{OTHER_PACKAGE_ID}::pool::Pool<0x2::sui::SUI>"),
        ("GroupedPool<SUI>", f"{OTHER_PACKAGE_ID}::pool::Pool<0x2::sui::SUI>"),
        ("Coin<SUI>", "0x2::coin::Coin<0x2::sui::SUI>"),
        ("USD", f"{OTHER_PACKAGE_ID}::coins::USD"),
        ("Usd", f"{OTHER_PACKAGE_ID}::coins::Usd"),
    ):
        assert verifier._move_type_unify(
            pattern,
            concrete,
            type_params=(),
            bindings={},
            **context,
        )

    assert not verifier._move_type_unify(
        f"{PACKAGE_ID}::pool::Pool<SUI>",
        f"{OTHER_PACKAGE_ID}::pool::Pool<0x2::sui::SUI>",
        type_params=(),
        bindings={},
        **context,
    )
    bindings: dict[str, str] = {}
    assert verifier._move_type_unify(
        "Pool<T>",
        f"{PACKAGE_ID}::pool::Pool<0x2::sui::SUI>",
        type_params=("T",),
        bindings=bindings,
        **context,
    )
    assert bindings["T"] == SUI
    padded_sui = "0x" + "00" * 31 + "02"
    assert verifier._move_type_unify(
        "Pool<SUI>",
        f"{PACKAGE_ID}::pool::Pool<{padded_sui}::sui::SUI>",
        type_params=(),
        bindings={},
        **context,
    )
    address_aliases = dict(fn.address_aliases)
    assert verifier._canonical_move_address("USD", address_aliases) == PACKAGE_ID
    assert verifier._canonical_move_address("Usd", address_aliases) == OTHER_PACKAGE_ID
    assert not verifier._move_type_unify(
        "USD",
        f"{OTHER_PACKAGE_ID}::coins::Usd",
        type_params=(),
        bindings={},
        **context,
    )
    unresolved_defining = _fn(
        "pool",
        "strict",
        module_addr="unresolved_defining",
        published_at=PACKAGE_ID,
        struct_map=(("Pool", "pool"),),
    )
    assert not verifier._move_type_unify(
        "Pool",
        f"{PACKAGE_ID}::pool::Pool",
        type_params=(),
        bindings={},
        **verifier._move_type_context(unresolved_defining),
    )
    assert not verifier._move_type_unify(
        "Pool<T>",
        f"{PACKAGE_ID}::pool::Pool<{OTHER_PACKAGE_ID}::sui::SUI>",
        type_params=("T",),
        bindings=bindings,
        **context,
    )


def _mv_fixture(path: Path, *identifiers: str) -> bytes:
    raw = bytearray(b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00")
    for identifier in identifiers:
        encoded = identifier.encode("ascii")
        raw.extend(verifier.encode_uleb128(len(encoded)))
        raw.extend(encoded)
    path.write_bytes(raw)
    return bytes(raw)


class _PackageClient:
    def __init__(self, packages: dict[str, dict[str, bytes]]) -> None:
        self.endpoint = "127.0.0.1:9005"
        self._packages = {
            "0x" + verifier.decode_sui_address_32(package).hex(): modules
            for package, modules in packages.items()
        }

    def get_object(self, object_id: str) -> dict[str, Any]:
        normalized = "0x" + verifier.decode_sui_address_32(object_id).hex()
        if normalized == POOL_ID:
            return dict(_flash_objects()["pool"])
        modules = self._packages.get(normalized)
        if modules is None:
            return {"found": False, "object_id": normalized}
        return {
            "found": True,
            "object_id": normalized,
            "object_type": "package",
            "package_modules": dict(modules),
        }


def test_repay_unification_uses_resolved_signature_and_swapped_order(tmp_path: Path) -> None:
    producer, target, _ = _flash_functions()
    struct_map = (("Pool", "pool"), ("Coin", "coin"), ("Receipt", "flash_loan"))
    old_repay = _fn(
        "flash_loan",
        "repay",
        params=(
            _param("coin", "Coin<T>"),
            _param("receipt", "Receipt<T>"),
            _param("pool", "&mut Pool<T>", ref=True, mut=True),
        ),
        type_params=("T",),
        struct_map=struct_map,
        published_at=OLD_PACKAGE_ID,
    )
    resolved_repay = _fn(
        "flash_loan",
        "repay",
        params=(
            _param("receipt", "Receipt<T>"),
            _param("coin", "Coin<T>"),
            _param("pool", "&mut Pool<T>", ref=True, mut=True),
        ),
        type_params=("T",),
        struct_map=struct_map,
        published_at=PACKAGE_ID,
    )
    client = _PackageClient(
        {
            PACKAGE_ID: {
                "flash_loan": _mv_fixture(
                    tmp_path / "flash_loan.mv", "flash_loan", "repay"
                ),
                "swap": _mv_fixture(tmp_path / "swap.mv", "target"),
            }
        }
    )
    inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID,
        target_fn=target,
        abi_index=_index(producer, target, old_repay, resolved_repay),
        resolved_objects=_flash_objects(),
        witness_bytes=b"\x07" * 8,
        patched_control=False,
        grpc_client=client,  # type: ignore[arg-type]
        package_object_cache={},
    )

    calls = [command for command in commands if isinstance(command, verifier.MoveCallCommand)]
    assert [call.function for call in calls] == ["flash_loan", "target", "repay"]
    repay = calls[2]
    assert repay.arguments[0] == verifier.PtbArgument("nested_result", 0, 1)
    assert repay.arguments[1] == verifier.PtbArgument("result", 1)
    assert repay.arguments[2].kind == "input"
    assert isinstance(inputs[repay.arguments[2].index], verifier.CallArgSharedObject)
    flow = meta["multistep_flow"]
    assert flow["repay"] == resolved_repay.format_signature()
    assert flow["repay_signature_source"] == "published_at_matches_resolved_package"
    assert flow["repay_bindings"] == {"T": SUI}
    assert meta["unconsumed_non_drop_return"] == []


def test_unresolved_repay_discards_flash_attempt_and_restores_splitcoins(
    tmp_path: Path,
) -> None:
    producer, target, _ = _flash_functions()
    # A repay ABI exists, but its concrete USDC parameter cannot consume the
    # target's SUI result. The speculative flash attempt must be rolled back.
    mismatched_repay = _fn(
        "flash_loan",
        "repay",
        params=(
            _param("pool", "&mut Pool<T>", ref=True, mut=True),
            _param("coin", f"Coin<{USDC}>"),
            _param("receipt", "Receipt<T>"),
        ),
        type_params=("T",),
        struct_map=(("Pool", "pool"), ("Coin", "coin"), ("Receipt", "flash_loan")),
    )
    (tmp_path / "fixture.json").write_text(
        json.dumps({"case": "unresolved_repay", "expected": "SplitCoins"}),
        encoding="utf-8",
    )
    inputs, commands, meta = _build(target, _index(producer, target, mismatched_repay))

    assert isinstance(commands[0], verifier.SplitCoinsCommand)
    assert isinstance(commands[1], verifier.MoveCallCommand)
    assert commands[1].function == "target"
    assert commands[1].arguments == (verifier.PtbArgument("nested_result", 0, 0),)
    assert not any(
        isinstance(command, verifier.MoveCallCommand)
        and command.function in {"flash_loan", "repay"}
        for command in commands
    )
    assert not any(
        isinstance(call_arg, verifier.CallArgSharedObject)
        and call_arg.object_id == POOL_ID
        for call_arg in inputs
    )
    assert meta["multistep_flow"] is None
    assert meta["flash_loan_fallback_reason"] == "repay_chain_unresolved"
    assert meta["unconsumed_non_drop_return"] == []
    assert meta["discarded_flash_loan_diagnostics"][0]["discarded_producer"] is True


def test_missing_repay_fallback_keeps_diagnostic_out_of_executable_ptb(
    tmp_path: Path,
) -> None:
    producer, target, _ = _flash_functions()
    (tmp_path / "fixture.json").write_text(
        json.dumps({"case": "missing_repay", "expected": "SplitCoins"}),
        encoding="utf-8",
    )
    inputs, commands, meta = _build(target, _index(producer, target))
    assert isinstance(commands[0], verifier.SplitCoinsCommand)
    assert isinstance(commands[1], verifier.MoveCallCommand)
    assert not any(
        isinstance(call_arg, verifier.CallArgSharedObject)
        and call_arg.object_id == POOL_ID
        for call_arg in inputs
    )
    assert meta["unconsumed_non_drop_return"] == []
    discarded = meta["discarded_flash_loan_diagnostics"]
    assert discarded[0]["discarded_producer"] is True
    assert discarded[0]["return_type"].startswith("Receipt")
    assert verifier.is_structural_transaction_data_v1(
        verifier.build_unsigned_transaction_data_v1(inputs=inputs, commands=commands)
    )
    candidate = verifier.E2Candidate(
        queue_ids=[1], job_id="J-FALLBACK", property_id="P-FALLBACK",
        target_protocol="fixture", target_module="swap", target_function="target",
        package_digest=PACKAGE_ID, checkpoint=7, primary_tool="abi",
        secondary_tool="", bayes_confidence=0.0,
    )
    preflight = verifier.validate_candidate_ptb_preflight(
        candidate,
        abi_fn=target,
        resolved_pkg_id=PACKAGE_ID,
        pkg_source="candidate_digest_verified_bytecode_verified",
        build_meta=meta,
    )
    assert preflight["ok"] is True


def _control_pairs(tmp_path: Path):
    originals: dict[str, Path] = {}
    patched: dict[str, Path] = {}
    for target in stager.REQUIRED_CONTROL_TARGETS:
        original = tmp_path / target / "original"
        control = tmp_path / target / "patched"
        original.mkdir(parents=True)
        control.mkdir(parents=True)
        (original / "control.move").write_text(
            f"module {target}::control {{ public fun value(): u64 {{ 1 }} }}\n",
            encoding="utf-8",
        )
        (control / "control.move").write_text(
            f"module {target}::control {{ public fun value(): u64 {{ 2 }} }}\n",
            encoding="utf-8",
        )
        originals[target] = original
        patched[target] = control
    return originals, patched


def test_blocked_batch_invalidates_stale_positive_manifest(tmp_path: Path) -> None:
    originals, patched = _control_pairs(tmp_path)
    data_root = tmp_path / "data"
    first = stager.stage_patched_control_batch(
        original_paths=originals, patched_paths=patched, data_root=data_root
    )
    assert first["status"] == "staged_and_verified"
    target = "cetus_clmm"
    manifest_path = data_root / "patched_controls" / target / "manifest.json"
    stale_positive = manifest_path.read_text(encoding="utf-8")
    assert '"distinct_from_unpatched": true' in stale_positive

    (patched[target] / "control.move").write_text(
        (originals[target] / "control.move").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    blocked = stager.stage_patched_control_batch(
        original_paths=originals, patched_paths=patched, data_root=data_root
    )
    assert blocked["status"] == "blocked"
    assert blocked["all_required_staged"] is False
    assert blocked["targets"][target]["manifest_invalidated"] is True
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "blocked"
    assert manifest["distinct_from_unpatched"] is False
    assert "patched_package_digest" not in manifest
    assert "original_package_digest" not in manifest
    assert manifest_path.read_text(encoding="utf-8") != stale_positive

    verified_target = "scallop_protocol"
    verified_manifest = json.loads(
        (data_root / "patched_controls" / verified_target / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert verified_manifest["artifact_identity"] == (
        blocked["targets"][verified_target]["artifact_identity"]
    )
    assert verified_manifest["patched_package_digest"] == (
        stager.compute_artifact_tree_sha256(patched[verified_target])
    )


def test_batch_rejects_tampered_artifact_identity_without_dummy_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    originals, patched = _control_pairs(tmp_path)
    data_root = tmp_path / "data"
    real_stage = stager.stage_patched_control_manifest

    def _tamper(**kwargs):
        result = real_stage(**kwargs)
        if kwargs["target"] == "suilend":
            path = Path(str(result["manifest_path"]))
            document = json.loads(path.read_text(encoding="utf-8"))
            document["patched_package_digest"] = "0x" + "ab" * 32
            path.write_text(json.dumps(document), encoding="utf-8")
        return result

    monkeypatch.setattr(stager, "stage_patched_control_manifest", _tamper)
    report = stager.stage_patched_control_batch(
        original_paths=originals, patched_paths=patched, data_root=data_root
    )
    assert report["status"] == "blocked"
    assert report["targets"]["suilend"]["status"] == "blocked"
    manifest = json.loads(
        (data_root / "patched_controls" / "suilend" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["status"] == "blocked"
    assert manifest["distinct_from_unpatched"] is False
    assert not any(key.endswith("package_digest") for key in manifest)


def _job_fixture_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        """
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
            secondary_tool TEXT,
            bayes_confidence REAL NOT NULL,
            status TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE ipc_smt_witnesses (
            witness_id TEXT PRIMARY KEY,
            property_id TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            solver_family TEXT NOT NULL,
            witness_bcs BLOB,
            sat_status TEXT,
            bytecode_grounded INTEGER,
            non_vacuous_state TEXT,
            created_at_ms INTEGER
        )
        """
    )
    rows = [
        (1, "J1", "P1", "fixture", "pool", "swap", PACKAGE_ID, 7, "Movy", "z3", 0.5, "PENDING"),
        (2, "J2", "P2", "fixture", "pool", "swap", PACKAGE_ID, 7, "Skry", "cvc5", 0.5, "PENDING"),
        (3, "J3", "P3", "fixture", "pool", "other", OTHER_PACKAGE_ID, 7, "Movy", "z3", 0.5, "PENDING"),
    ]
    conn.executemany("INSERT INTO ipc_validation_queue VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.execute(
        "INSERT INTO ipc_smt_witnesses VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("W1", "PW", "sat", "unrelated", PACKAGE_ID, "z3", b"\x01", "SAT", 1, "CONFIRMED_NON_VACUOUS", 1),
    )
    conn.commit()
    conn.close()


def test_job_ids_filter_is_exact_and_preserves_deduplicated_jobs(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.sqlite3"
    _job_fixture_db(db_path)
    candidates, stats = verifier.load_e2_candidates_readonly(
        db_path, job_ids=("J1", "J2"), max_extra_sat_witnesses=64
    )
    assert len(candidates) == 1
    assert candidates[0].queue_ids == [1, 2]
    assert verifier._candidate_job_ids(candidates[0]) == ["J1", "J2"]
    assert stats["raw_e2_rows"] == 2
    assert stats["extra_sat_witnesses_selected"] == 0

    case_sensitive, _ = verifier.load_e2_candidates_readonly(
        db_path, job_ids=("j1",), max_extra_sat_witnesses=64
    )
    assert case_sensitive == []


def test_job_ids_cli_passes_parsed_exact_filter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    captured: dict[str, Any] = {}

    def _fake_verify(**kwargs):
        captured.update(kwargs)
        return {"receipts": [], "processed_job_ids": list(kwargs["job_ids"])}

    monkeypatch.setattr(verifier, "verify_candidates_on_parallax", _fake_verify)
    assert verifier.main([
        "--db-path", str(tmp_path / "unused.sqlite3"),
        "--job-ids", "J1, J2,J1",
        "--readonly",
    ]) == 0
    assert captured["job_ids"] == ("J1", "J2")
    assert json.loads(capsys.readouterr().out)["processed_job_ids"] == ["J1", "J2"]


class _ReceiptClient:
    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint

    def get_service_info(self) -> dict[str, Any]:
        return {"checkpoint_height": "7", "epoch": 1}

    def get_object(self, object_id: str) -> dict[str, Any]:
        return {"found": False, "object_id": object_id, "contents": None}

    def simulate_transaction(self, _tx_bcs: bytes, *, sender: str) -> dict[str, Any]:
        return {
            "grpc_ok": True,
            "execution_status": "FAILURE",
            "abort_code": 1,
            "error_description": "synthetic",
            "gas_used_mist": 0,
            "balance_changes": [],
            "mutated_objects": [],
        }


def test_report_processed_job_ids_cover_deduplicated_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "jobs.sqlite3"
    _job_fixture_db(db_path)
    monkeypatch.setattr(
        verifier, "default_onchain_probe_ids",
        lambda: {"pyth_sui_usd": verifier.PYTH_SUI_USD_PRICE_INFO_OBJECT_ID},
    )
    monkeypatch.setattr(verifier, "discover_ipc_dirs", lambda **kwargs: [tmp_path])
    monkeypatch.setattr(verifier, "load_hydrated_shared_objects", lambda *args, **kwargs: [])
    monkeypatch.setattr(verifier, "parse_pyth_bcs_149_price_usd", lambda raw: 2.15)
    monkeypatch.setattr(
        verifier, "build_candidate_and_control_ptbs",
        lambda candidate, **kwargs: (
            b"candidate", b"control",
            {"resolved_package_id": PACKAGE_ID, "package_resolution_source": "synthetic"},
        ),
    )
    monkeypatch.setattr(
        verifier, "validate_candidate_ptb_preflight", lambda *args, **kwargs: {"ok": True}
    )
    monkeypatch.setattr(
        verifier, "verify_live_patched_control_digest",
        lambda *args, **kwargs: {"distinct_patched_state": False, "reason": "synthetic"},
    )
    report = verifier.verify_candidates_on_parallax(
        db_path=db_path,
        client=_ReceiptClient("localhost:9002"),
        patched_client=_ReceiptClient("localhost:9006"),
        abi_index=_index(),
        job_ids=("J1", "J2"),
        readonly=True,
    )
    assert report["processed_job_ids"] == ["J1", "J2"]
    assert len(report["receipts"]) == 1
    assert report["receipts"][0]["processed_job_ids"] == ["J1", "J2"]
    assert report["receipts"][0]["queue_ids"] == [1, 2]


def test_explicit_trigger_ids_cover_preflight_skips_but_backlog_stays_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "jobs.sqlite3"
    _job_fixture_db(db_path)
    monkeypatch.setattr(
        verifier, "default_onchain_probe_ids",
        lambda: {"pyth_sui_usd": verifier.PYTH_SUI_USD_PRICE_INFO_OBJECT_ID},
    )
    monkeypatch.setattr(verifier, "discover_ipc_dirs", lambda **kwargs: [tmp_path])
    monkeypatch.setattr(verifier, "load_hydrated_shared_objects", lambda *args, **kwargs: [])
    monkeypatch.setattr(verifier, "parse_pyth_bcs_149_price_usd", lambda raw: 2.15)
    monkeypatch.setattr(
        verifier, "build_candidate_and_control_ptbs",
        lambda candidate, **kwargs: (
            b"candidate", b"control",
            {"resolved_package_id": PACKAGE_ID, "package_resolution_source": "synthetic"},
        ),
    )
    monkeypatch.setattr(
        verifier, "validate_candidate_ptb_preflight",
        lambda *args, **kwargs: {
            "ok": False,
            "skip_reason": "SYNTHETIC_PREFLIGHT_SKIP",
            "detail": "processed without simulation or evidence promotion",
        },
    )

    explicit = verifier.verify_candidates_on_parallax(
        db_path=db_path,
        client=_ReceiptClient("localhost:9002"),
        patched_client=_ReceiptClient("localhost:9006"),
        abi_index=_index(),
        job_ids=("J1", "J2", "J3"),
        max_queue_candidates=1,
        max_extra_sat=0,
        readonly=True,
    )

    assert explicit["processed_job_ids"] == ["J1", "J2", "J3"]
    assert explicit["receipts"] == []
    assert explicit["summary"]["total_simulated"] == 0
    assert explicit["summary"]["skipped_preflight_count"] == 2
    assert explicit["summary"]["execution_success_count"] == 0
    assert explicit["summary"]["e2_eligible_count"] == 0
    assert explicit["summary"]["e3_eligible_count"] == 0
    assert [skip["processed_job_ids"] for skip in explicit["skipped_preflight"]] == [
        ["J1", "J2"], ["J3"],
    ]

    backlog = verifier.verify_candidates_on_parallax(
        db_path=db_path,
        client=_ReceiptClient("localhost:9002"),
        patched_client=_ReceiptClient("localhost:9006"),
        abi_index=_index(),
        job_ids=None,
        max_queue_candidates=1,
        max_extra_sat=0,
        readonly=True,
    )

    assert backlog["processed_job_ids"] == ["J1", "J2"]
    assert "J3" not in backlog["processed_job_ids"]
    assert backlog["receipts"] == []
    assert backlog["summary"]["skipped_preflight_count"] == 1
    assert backlog["summary"]["execution_success_count"] == 0
    assert backlog["summary"]["e2_eligible_count"] == 0
    assert backlog["summary"]["e3_eligible_count"] == 0


class _VersionClient:
    def __init__(self, endpoint: str, module: bytes, checkpoint: Any) -> None:
        self.endpoint = endpoint
        self._module = module
        self._checkpoint = checkpoint

    def get_object(self, object_id: str) -> dict[str, Any]:
        return {
            "found": True,
            "object_id": object_id,
            "object_type": "package",
            "package_modules": {"control": self._module},
        }

    def get_service_info(self) -> dict[str, Any]:
        return {"checkpoint_height": self._checkpoint, "epoch": 7}


def test_checkpoint_guard_accepts_decimal_strings_and_rejects_non_decimal() -> None:
    original = verifier.MOVE_BYTECODE_MAGIC + b"\x06original"
    patched = verifier.MOVE_BYTECODE_MAGIC + b"\x06patched"
    report = attest.attest_parallax_control_pair(
        _VersionClient("localhost:9002", original, "0007"),
        _VersionClient("localhost:9006", patched, 7),
        target_pkg_id=PACKAGE_ID,
    )
    assert report["version_guard"]["compatible"] is True
    assert report["checkpoint_9002"] == 7
    assert report["checkpoint_9006"] == 7
    assert report["distinct_patched_state"] is True
    invalid = attest._fork_version_guard(
        {"checkpoint_height": "7.0"}, {"checkpoint_height": "7"}
    )
    assert invalid["compatible"] is False
    assert invalid["checkpoint_9002"] is None


def test_manifest_write_oserror_quarantines_stale_positive_consumer_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    originals, patched = _control_pairs(tmp_path)
    data_root = tmp_path / "data"
    first = stager.stage_patched_control_batch(
        original_paths=originals, patched_paths=patched, data_root=data_root
    )
    assert first["status"] == "staged_and_verified"

    def _fail_write(_path: Path, _manifest: Mapping[str, Any]) -> None:
        raise OSError("synthetic manifest write failure")

    monkeypatch.setattr(stager, "_write_control_manifest", _fail_write)
    blocked = stager.stage_patched_control_batch(
        original_paths=originals, patched_paths=patched, data_root=data_root
    )
    assert blocked["status"] == "blocked"
    assert blocked["consumer_fail_closed"] is True
    target = blocked["targets"]["cetus_clmm"]
    assert target["manifest_invalidated"] is True
    assert target["manifest_invalidation_mode"] == "quarantined_stale_manifest"
    assert "OSError" in target["manifest_invalidation_error"]
    manifest_path = data_root / "patched_controls" / "cetus_clmm" / "manifest.json"
    assert not manifest_path.exists()
    quarantine = Path(target["stale_manifest_quarantine_path"])
    assert quarantine.is_file()
    assert json.loads(quarantine.read_text(encoding="utf-8"))["distinct_from_unpatched"] is True
