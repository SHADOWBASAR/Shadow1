"""PKG-152 Track 1 regression tests for PTB signatures and non-drop returns."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier


PACKAGE_ID = "0x" + "11" * 32
POOL_ID = "0x" + "22" * 32


def _candidate(
    *,
    module: str = "pool",
    function: str = "flash_swap",
    protocol: str = "cetus_clmm",
) -> verifier.E2Candidate:
    return verifier.E2Candidate(
        queue_ids=[152],
        job_id="PKG152-TRACK1",
        property_id="PROP_PKG152_TRACK1",
        target_protocol=protocol,
        target_module=module,
        target_function=function,
        package_digest=PACKAGE_ID,
        checkpoint=341905794,
        primary_tool="Movy",
        secondary_tool="z3",
        bayes_confidence=0.0,
    )


def _fallback(
    candidate: verifier.E2Candidate,
    resolved_objects: dict[str, dict[str, Any]] | None = None,
):
    return verifier._build_builtin_multistep_fallback(
        candidate,
        pkg_id=PACKAGE_ID,
        resolved_objects=resolved_objects or {},
        witness_bytes=verifier.prepare_ptb_witness(b"\x01" * 8),
        patched_control=False,
    )


def _mv_bytecode(*identifiers: str) -> bytes:
    raw = bytearray(b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00")
    for identifier in identifiers:
        encoded = identifier.encode("ascii")
        raw.extend(verifier.encode_uleb128(len(encoded)))
        raw.extend(encoded)
    return bytes(raw)


class _PackageClient:
    def __init__(self, package_object: dict[str, Any]) -> None:
        self.package_object = package_object
        self.calls: list[str] = []

    def get_object(self, object_id: str) -> dict[str, Any]:
        self.calls.append(object_id)
        return self.package_object


def _package_object(*identifiers: str) -> dict[str, Any]:
    return {
        "found": True,
        "object_id": PACKAGE_ID,
        "object_type": "package",
        "package_modules": {"pool": _mv_bytecode(*identifiers)},
        "package_module_names": ["pool"],
    }


def _abi_for_return(tmp_path: Path, return_type: str, declaration: str = ""):
    sources = tmp_path / "sources"
    sources.mkdir(parents=True)
    (tmp_path / "Move.toml").write_text(
        f'[package]\nname = "Pkg152"\npublished-at = "{PACKAGE_ID}"\n',
        encoding="utf-8",
    )
    (sources / "assets.move").write_text(
        f"""
        module pkg152::assets {{
            {declaration}
            public entry fun make(ctx: &mut TxContext): {return_type} {{
                abort 0
            }}
        }}
        """,
        encoding="utf-8",
    )
    return verifier.scan_move_targets_abi([tmp_path])


def _build_return_ptb(tmp_path: Path, return_type: str, declaration: str = ""):
    abi_index = _abi_for_return(tmp_path, return_type, declaration)
    candidate = _candidate(module="assets", function="make", protocol="Pkg152")
    cand_bcs, _, meta = verifier.build_candidate_and_control_ptbs(
        candidate,
        resolved_objects={},
        abi_index=abi_index,
    )
    return abi_index, candidate, cand_bcs, meta


@pytest.mark.parametrize(
    ("module", "function"),
    [("acl", "has_role"), ("config", "get_config"), ("pool", "clock_ms")],
)
def test_cetus_fallback_does_not_capture_unrelated_functions(
    module: str, function: str
) -> None:
    _, _, plan = _fallback(_candidate(module=module, function=function))
    assert plan["template"] != "cetus_multistep_flash_swap_repay"


def test_cetus_fallback_has_pool_argument_and_fail_closed_missing_metadata() -> None:
    _, commands, missing_plan = _fallback(_candidate())
    assert len(commands) == 2
    assert len(commands[0].arguments) == 7
    assert len(commands[1].arguments) == 5
    assert "pool" in missing_plan["missing_onchain_object_for_param"][0]["struct_name"].lower()

    _, resolved_commands, resolved_plan = _fallback(
        _candidate(),
        {
            "cetus_pool": {
                "found": True,
                "object_id": POOL_ID,
                "initial_shared_version": 77,
            }
        },
    )
    assert not resolved_plan["missing_onchain_object_for_param"]
    pool_arg = resolved_commands[0].arguments[1]
    assert pool_arg.kind == "input"
    # The resolved shared object is used by both flash_swap and repay_flash_swap.
    assert resolved_commands[1].arguments[1] == pool_arg


def test_preflight_bytecode_mismatch_skips_even_without_abi() -> None:
    result = verifier.validate_candidate_ptb_preflight(
        _candidate(),
        abi_fn=None,
        resolved_pkg_id=PACKAGE_ID,
        pkg_source="registry_upgraded_verified_bytecode_mismatch",
        build_meta={},
    )
    assert result["ok"] is False
    assert result["skip_reason"] == "FUNCTION_NOT_FOUND_IN_PACKAGE_BYTECODE"


def test_preflight_live_bytecode_absence_skips_and_valid_upgrade_passes() -> None:
    missing_client = _PackageClient(_package_object("pool", "other_function"))
    missing = verifier.validate_candidate_ptb_preflight(
        _candidate(),
        abi_fn=None,
        resolved_pkg_id=PACKAGE_ID,
        pkg_source="candidate_digest_verified",
        build_meta={},
        grpc_client=missing_client,  # type: ignore[arg-type]
    )
    assert missing["ok"] is False
    assert missing["skip_reason"] == "FUNCTION_NOT_FOUND_IN_PACKAGE_BYTECODE"
    assert missing_client.calls == [PACKAGE_ID]

    valid_client = _PackageClient(_package_object("pool", "flash_swap"))
    valid = verifier.validate_candidate_ptb_preflight(
        _candidate(),
        abi_fn=None,
        resolved_pkg_id=PACKAGE_ID,
        pkg_source="registry_upgraded_verified",
        build_meta={},
        grpc_client=valid_client,  # type: ignore[arg-type]
    )
    assert valid["ok"] is True
    assert valid_client.calls == [PACKAGE_ID]


def test_coin_return_is_transferred_with_nested_results(tmp_path: Path) -> None:
    coin_type = "0x2::coin::Coin<0x2::sui::SUI>"
    _, _, cand_bcs, meta = _build_return_ptb(
        tmp_path, f"({coin_type}, {coin_type})"
    )
    assert verifier.is_structural_transaction_data_v1(cand_bcs)
    assert meta["command_count"] == 2
    transfer = meta["commands"][-1]
    assert transfer["kind"] == "TransferObjects"
    assert transfer["objects"] == ["NestedResult(0, 0)", "NestedResult(0, 1)"]
    assert not meta["unconsumed_non_drop_return"]


def test_key_store_return_is_transferred(tmp_path: Path) -> None:
    _, _, _, meta = _build_return_ptb(
        tmp_path,
        "Asset",
        "struct Asset has key, store { id: UID }",
    )
    assert meta["commands"][-1]["kind"] == "TransferObjects"
    assert meta["commands"][-1]["objects"] == ["Result(0)"]
    assert not meta["unconsumed_non_drop_return"]


def test_unconsumed_receipt_is_recorded_and_skipped_before_simulation(tmp_path: Path) -> None:
    abi_index, candidate, _, meta = _build_return_ptb(
        tmp_path,
        "Receipt",
        "struct Receipt has store { value: u64 }",
    )
    assert meta["command_count"] == 1
    assert meta["unconsumed_non_drop_return"][0]["return_type"] == "Receipt"
    abi_fn = abi_index.find_function("Pkg152", "assets", "make")
    result = verifier.validate_candidate_ptb_preflight(
        candidate,
        abi_fn=abi_fn,
        resolved_pkg_id=meta["resolved_package_id"],
        pkg_source=meta["package_resolution_source"],
        build_meta=meta,
    )
    assert result["ok"] is False
    assert result["skip_reason"] == "UNCONSUMED_NON_DROP_RETURN"


def test_consumed_return_does_not_get_a_transfer(tmp_path: Path) -> None:
    abi_index = _abi_for_return(tmp_path, "0x2::coin::Coin<0x2::sui::SUI>")
    fn = abi_index.find_function("Pkg152", "assets", "make")
    assert fn is not None
    commands = [
        verifier.MoveCallCommand(PACKAGE_ID, "assets", "make"),
        verifier.MoveCallCommand(
            PACKAGE_ID,
            "assets",
            "consume",
            arguments=(verifier.PtbArgument("result", 0),),
        ),
    ]
    inputs: list[verifier.CallArg] = []
    unconsumed = verifier._handle_unconsumed_non_drop_returns(
        inputs=inputs,
        commands=commands,
        command_index=0,
        fn=fn,
        abi_index=abi_index,
        sender=verifier.DEFAULT_LOCAL_FORK_FUNDED_SENDER,
    )
    assert unconsumed == []
    assert len(commands) == 2
    assert inputs == []
