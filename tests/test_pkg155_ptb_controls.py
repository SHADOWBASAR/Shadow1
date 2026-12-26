"""PKG-155 focused local PTB object-argument and patched-control contracts.

All fixtures are synthetic and local. No test sends a transaction or reads a
project database; live-looking clients below only model the existing read-only
GetObject/GetServiceInfo interface.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from scripts.ops import seed_and_attest_parallax_control_9006 as attest
from scripts.ops import stage_patched_control_package as stager
from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier


PACKAGE_ID = "0x" + "a1" * 32
POOL_ID = "0x" + "b2" * 32
MARKET_ID = "0x" + "c3" * 32
OBLIGATION_ID = "0x" + "d4" * 32
OBJECT_DIGEST = "0x" + "5e" * 32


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
):
    params = tuple(params)
    return verifier.MoveFunctionAbi(
        module_addr=PACKAGE_ID,
        module_name=module,
        function_name=function,
        visibility="public",
        is_callable_from_ptb=True,
        is_test_only=False,
        type_params=tuple(type_params),
        params=params,
        explicit_ptb_params=params,
        return_types=tuple(returns),
        published_at=PACKAGE_ID,
        struct_module_map=tuple(struct_map),
        struct_abilities=tuple(abilities),
    )


def _index(*functions):
    index = verifier.MoveAbiIndex()
    for function in functions:
        index.add_function(function)
    return index


def _shared(object_id: str, object_type: str, version: int) -> dict[str, Any]:
    return {
        "found": True,
        "object_id": object_id,
        "object_type": object_type,
        "initial_shared_version": version,
        "is_consensus_shared": True,
    }


def test_pool_market_obligation_and_coin_use_real_object_args() -> None:
    struct_map = (("Pool", "pool"), ("Market", "market"), ("Obligation", "obligation"), ("Coin", "coin"))
    target = _fn(
        "pool",
        "use_assets",
        params=(
            _param("pool", "&mut Pool<X, Y>", ref=True, mut=True),
            _param("market", "&mut Market", ref=True, mut=True),
            _param("obligation", "&mut Obligation", ref=True, mut=True),
            _param("coin", "Coin<X>"),
        ),
        type_params=("X", "Y"),
        struct_map=struct_map,
    )
    pool_type = f"{PACKAGE_ID}::pool::Pool<{verifier.SUI_COIN_TYPE_TAG},{verifier.USDC_COIN_TYPE_TAG}>"
    objects = {
        "cetus_pool": _shared(POOL_ID, pool_type, 41),
        "scallop_market": _shared(MARKET_ID, f"{PACKAGE_ID}::market::Market", 42),
        "scallop_obligation": {
            "found": True,
            "object_id": OBLIGATION_ID,
            "object_type": f"{PACKAGE_ID}::obligation::Obligation",
            "version": 43,
            "digest": OBJECT_DIGEST,
            "is_consensus_shared": False,
        },
    }

    inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID,
        target_fn=target,
        abi_index=_index(target),
        resolved_objects=objects,
        witness_bytes=b"\x01" * 8,
        patched_control=False,
    )

    assert isinstance(commands[0], verifier.SplitCoinsCommand)
    assert commands[0].coin.kind == "gas_coin"
    assert isinstance(commands[1], verifier.MoveCallCommand)
    assert commands[1].arguments[0].kind == "input"
    assert isinstance(inputs[0], verifier.CallArgSharedObject)
    assert inputs[0].object_id == POOL_ID and inputs[0].initial_shared_version == 41
    assert isinstance(inputs[1], verifier.CallArgSharedObject)
    assert inputs[1].object_id == MARKET_ID and inputs[1].initial_shared_version == 42
    assert isinstance(inputs[2], verifier.CallArgImmOrOwnedObject)
    assert inputs[2].object_id == OBLIGATION_ID
    assert inputs[2].version == 43 and inputs[2].digest_b58 == OBJECT_DIGEST
    assert meta["missing_onchain_object_for_param"] == []
    # The owned object is serialized with its real digest, not an empty/zero digest.
    serialized = verifier.build_unsigned_transaction_data_v1(inputs=inputs, commands=commands)
    assert bytes.fromhex(OBJECT_DIGEST[2:]) in serialized
    assert inputs[2].to_bcs().endswith(bytes.fromhex(OBJECT_DIGEST[2:]))


def _flash_loan_functions(include_repay: bool = True):
    struct_map = (("Pool", "pool"), ("Coin", "coin"), ("Receipt", "flash_loan"))
    producer = _fn(
        "flash_loan",
        "flash_loan",
        params=(_param("pool", "&mut Pool<T>", ref=True, mut=True), _param("amount", "u64")),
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
    return producer, target, (repay if include_repay else None)


def test_owned_non_sui_coin_keeps_framework_package_and_real_digest() -> None:
    coin_type = "0x2::usdc::USDC"
    target = _fn(
        "swap",
        "use_coin",
        params=(_param("coin", f"Coin<{coin_type}>"),),
        struct_map=(("Coin", "coin"),),
    )
    coin_id = "0x" + "e5" * 32
    objects = {
        "usdc_coin": {
            "found": True,
            "object_id": coin_id,
            "object_type": f"0x2::coin::Coin<{coin_type}>",
            "version": 9,
            "digest": OBJECT_DIGEST,
            "is_consensus_shared": False,
        }
    }
    inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID, target_fn=target, abi_index=_index(target),
        resolved_objects=objects, witness_bytes=b"\x01", patched_control=False,
    )
    assert isinstance(inputs[0], verifier.CallArgImmOrOwnedObject)
    assert inputs[0].object_id == coin_id and inputs[0].digest_b58 == OBJECT_DIGEST
    assert isinstance(commands[0], verifier.MoveCallCommand)
    assert commands[0].arguments[0] == verifier.PtbArgument("input", 0)
    assert meta["missing_onchain_object_for_param"] == []


def _flash_objects() -> dict[str, Any]:
    return {
        "pool": _shared(
            POOL_ID,
            f"{PACKAGE_ID}::pool::Pool<{verifier.SUI_COIN_TYPE_TAG}>",
            77,
        )
    }


def test_flash_loan_target_repay_consumes_coin_and_receipt_results() -> None:
    producer, target, repay = _flash_loan_functions()
    assert repay is not None
    inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID,
        target_fn=target,
        abi_index=_index(producer, target, repay),
        resolved_objects=_flash_objects(),
        witness_bytes=b"\x07" * 8,
        patched_control=False,
    )

    calls = [command for command in commands if isinstance(command, verifier.MoveCallCommand)]
    assert [call.function for call in calls] == ["flash_loan", "target", "repay"]
    assert calls[1].arguments == (verifier.PtbArgument("nested_result", 0, 0),)
    assert calls[2].arguments[1] == verifier.PtbArgument("result", 1)
    assert calls[2].arguments[2] == verifier.PtbArgument("nested_result", 0, 1)
    assert calls[2].type_arguments == (verifier.SUI_COIN_TYPE_TAG,)
    assert meta["unconsumed_non_drop_return"] == []
    assert not any(isinstance(command, verifier.TransferObjectsCommand) for command in commands)
    assert meta["multistep_flow"]["repay_command_index"] == 2
    assert verifier.is_structural_transaction_data_v1(
        verifier.build_unsigned_transaction_data_v1(inputs=inputs, commands=commands)
    )


def test_missing_abi_repay_uses_atomic_split_coin_fallback_and_passes_preflight() -> None:
    producer, target, _ = _flash_loan_functions(include_repay=False)
    inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID,
        target_fn=target,
        abi_index=_index(producer, target),
        resolved_objects=_flash_objects(),
        witness_bytes=b"\x07" * 8,
        patched_control=False,
    )
    # Without repay the speculative flash-loan chain is not executable. The
    # builder must discard it atomically and use the ordinary SUI Coin path,
    # rather than misclassifying the discarded Receipt as a final PTB result.
    assert [type(command) for command in commands] == [
        verifier.SplitCoinsCommand,
        verifier.MoveCallCommand,
        verifier.TransferObjectsCommand,
    ]
    assert commands[0].coin == verifier.PtbArgument("gas_coin")
    assert commands[1].function == "target"
    assert commands[1].arguments == (verifier.PtbArgument("nested_result", 0, 0),)
    assert meta["multistep_flow"] is None
    assert meta["flash_loan_fallback_reason"] == "repay_chain_unresolved"
    assert meta["unconsumed_non_drop_return"] == []
    discarded = meta["discarded_flash_loan_diagnostics"]
    assert len(discarded) == 1
    assert discarded[0]["return_type"].startswith("Receipt")
    assert discarded[0]["reason"] == "discarded_unconsumed_non_drop_return"
    assert discarded[0]["discarded_producer"] is True
    assert verifier.is_structural_transaction_data_v1(
        verifier.build_unsigned_transaction_data_v1(inputs=inputs, commands=commands)
    )
    candidate = verifier.E2Candidate(
        queue_ids=[155], job_id="PKG155", property_id="PROP155",
        target_protocol="synthetic", target_module="swap", target_function="target",
        package_digest=PACKAGE_ID, checkpoint=1, primary_tool="abi", secondary_tool="",
        bayes_confidence=0.0,
    )
    result = verifier.validate_candidate_ptb_preflight(
        candidate, abi_fn=target, resolved_pkg_id=PACKAGE_ID,
        pkg_source="candidate_digest_verified_bytecode_verified", build_meta=meta,
    )
    assert result["ok"] is True
    assert result["skip_reason"] is None


def test_split_coin_fallback_never_hides_unconsumed_target_hot_potato() -> None:
    producer, target, _ = _flash_loan_functions(include_repay=False)
    target = replace(target, return_types=("Receipt<T>",))
    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID,
        target_fn=target,
        abi_index=_index(producer, target),
        resolved_objects=_flash_objects(),
        witness_bytes=b"\x07" * 8,
        patched_control=False,
    )
    assert isinstance(commands[0], verifier.SplitCoinsCommand)
    assert meta["flash_loan_fallback_reason"] == "repay_chain_unresolved"
    assert any(
        item["function"] == "swap::target" and item["return_type"].startswith("Receipt")
        for item in meta["unconsumed_non_drop_return"]
    )
    candidate = verifier.E2Candidate(
        queue_ids=[155], job_id="PKG155", property_id="PROP155",
        target_protocol="synthetic", target_module="swap", target_function="target",
        package_digest=PACKAGE_ID, checkpoint=1, primary_tool="abi", secondary_tool="",
        bayes_confidence=0.0,
    )
    result = verifier.validate_candidate_ptb_preflight(
        candidate, abi_fn=target, resolved_pkg_id=PACKAGE_ID,
        pkg_source="candidate_digest_verified_bytecode_verified", build_meta=meta,
    )
    assert result["ok"] is False
    assert result["skip_reason"] == "UNCONSUMED_NON_DROP_RETURN"


def test_invalid_owned_digest_and_typed_witness_fail_closed() -> None:
    target = _fn(
        "obligation",
        "use",
        params=(_param("obligation", "&mut Obligation", ref=True, mut=True),),
        struct_map=(("Obligation", "obligation"),),
    )
    objects = {
        "obligation": {
            "found": True,
            "object_id": OBLIGATION_ID,
            "object_type": f"{PACKAGE_ID}::obligation::Obligation",
            "version": 4,
            "digest": "",
            "is_consensus_shared": False,
        }
    }
    _inputs, _commands, meta = verifier._build_abi_guided_commands(
        pkg_id=PACKAGE_ID, target_fn=target, abi_index=_index(target),
        resolved_objects=objects, witness_bytes=b"\x01", patched_control=False,
    )
    assert meta["missing_onchain_object_for_param"][0]["reason"] == "invalid_onchain_object_metadata"

    typed_bool = verifier.prepare_ptb_witness("sat\n((define-fun flag () Bool true))")
    with pytest.raises(verifier.WitnessValidationError, match="WITNESS_TYPE_MISMATCH"):
        verifier._encode_pure_value_for_move_type("u64", typed_bool, patched_control=False)


def test_required_control_manifests_have_real_source_diffs(tmp_path: Path) -> None:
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

    report = stager.stage_patched_control_batch(
        original_paths=originals, patched_paths=patched, data_root=tmp_path / "data"
    )
    assert report["all_required_staged"] is True
    assert report["mainnet_transaction_count"] == 0
    for target in stager.REQUIRED_CONTROL_TARGETS:
        manifest_path = tmp_path / "data" / "patched_controls" / target / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["distinct_from_unpatched"] is True
        assert manifest["source_or_bytecode_diff_verified"] is True
        assert manifest["diff_evidence"]["source_changed"] is True
        assert manifest["original_package_digest"] != manifest["patched_package_digest"]


def test_metadata_only_control_is_not_marked_distinct(tmp_path: Path) -> None:
    original = tmp_path / "original"
    patched = tmp_path / "patched"
    original.mkdir()
    patched.mkdir()
    source = "module cetus_clmm::control { public fun value(): u64 { 1 } }\n"
    (original / "control.move").write_text(source, encoding="utf-8")
    (patched / "control.move").write_text(source, encoding="utf-8")
    (original / "Move.toml").write_text("[package]\nname = \"before\"\n", encoding="utf-8")
    (patched / "Move.toml").write_text("[package]\nname = \"after\"\n", encoding="utf-8")
    with pytest.raises(ValueError, match="fail_closed_no_source_or_bytecode_diff"):
        stager.stage_patched_control_manifest(
            target="cetus_clmm", original_path=original, patched_path=patched,
            data_root=tmp_path / "data",
        )


class _AttestationClient:
    def __init__(self, endpoint: str, module: bytes, checkpoint: int, epoch: int = 7):
        self.endpoint = endpoint
        self._module = module
        self._checkpoint = checkpoint
        self._epoch = epoch

    def get_object(self, object_id: str) -> dict[str, Any]:
        return {
            "found": True,
            "object_id": object_id,
            "object_type": "package",
            "package_modules": {"control": self._module},
        }

    def get_service_info(self) -> dict[str, Any]:
        return {"checkpoint_height": self._checkpoint, "epoch": self._epoch}


def test_live_control_attestation_requires_matching_versions() -> None:
    original = verifier.MOVE_BYTECODE_MAGIC + b"\x06original"
    patched = verifier.MOVE_BYTECODE_MAGIC + b"\x06patched"
    unpatched = _AttestationClient("127.0.0.1:9002", original, 100)
    patched_same = _AttestationClient("127.0.0.1:9006", patched, 100)
    proven = attest.attest_parallax_control_pair(
        unpatched, patched_same, target_pkg_id=PACKAGE_ID
    )
    assert proven["distinct_patched_state"] is True
    assert proven["version_guard"]["compatible"] is True
    assert proven["mainnet_transaction_count"] == 0

    patched_other_checkpoint = _AttestationClient("127.0.0.1:9006", patched, 101)
    blocked = attest.attest_parallax_control_pair(
        unpatched, patched_other_checkpoint, target_pkg_id=PACKAGE_ID
    )
    assert blocked["distinct_patched_state"] is False
    assert blocked["status"] == "UNPROVEN_VERSION_MISMATCH"
    assert blocked["version_guard"]["reason"] == "CHECKPOINT_MISMATCH_OR_MISSING"


def test_read_only_getter_is_not_promoted_to_e2() -> None:
    assert verifier._map_patched_control_check_value(
        "READ_ONLY_GETTER_NON_EXPLOIT"
    ) == "REPRODUCED_FP"
    assert verifier._map_patched_control_check_value(
        "READ_ONLY_GETTER_NON_EXPLOIT"
    ) != "ZERO_LOSS_PASS"
