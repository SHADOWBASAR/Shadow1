"""PKG-152: package- and signature-matched PTB argument synthesis for command 0.

Covers the three command-0 failure modes fixed in
`scripts/ops/verify_e2_ptb_on_parallax_9005.py`:

* FunctionNotFound - producer calls must be bound to an on-chain package whose
  bytecode really contains `module::function` (never an assumed family package).
* ArityMismatch    - synthesized argument counts must follow the ABI signature of
  the exact on-chain package version being called (`published-at` binding).
* TypeMismatch     - address-qualified parameter types must bind objects of the
  exact defining package, not foreign packages with identical `module::Struct`.

No filter or oracle weakening: `validate_candidate_ptb_preflight` semantics stay
fail-closed and are asserted unchanged.
"""

from __future__ import annotations

from typing import Any

import pytest

from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier


def _pkg_id(byte_hex: str) -> str:
    return "0x" + byte_hex * 32


def _mv_bytecode(*function_names: str) -> bytes:
    """Synthetic .mv module bytecode carrying ASCII identifier table entries."""
    return b"".join(b"\x00" + name.encode("ascii") + b"\x00" for name in function_names)


def _fn_abi(
    *,
    module: str,
    function: str,
    params: str,
    returns: tuple[str, ...],
    published_at: str,
    module_addr: str,
) -> verifier.MoveFunctionAbi:
    parsed = verifier._parse_move_param_list(params)
    return verifier.MoveFunctionAbi(
        module_addr=module_addr,
        module_name=module,
        function_name=function,
        visibility="public",
        is_callable_from_ptb=True,
        is_test_only=False,
        type_params=(),
        params=parsed,
        explicit_ptb_params=verifier.strip_tx_context_params(parsed),
        return_types=returns,
        published_at=published_at,
    )


class _FakePackageGrpcClient:
    """Bounded GetObject double serving package readbacks with real .mv identifier tables."""

    def __init__(self, packages: dict[str, dict[str, bytes]]) -> None:
        self.endpoint = "127.0.0.1:9002"
        self._packages = {_pkg_id(key): mods for key, mods in packages.items()}
        self.get_object_ids: list[str] = []

    def get_object(self, object_id: str) -> dict[str, Any]:
        self.get_object_ids.append(object_id)
        norm = "0x" + verifier.decode_sui_address_32(object_id).hex()
        modules = self._packages.get(norm)
        if modules is None:
            return {"found": False, "object_id": norm}
        return {
            "found": True,
            "object_id": norm,
            "object_type": "package",
            "package_modules": dict(modules),
        }


def test_pkg152_producer_command0_binds_bytecode_verified_package_not_family_assumption() -> None:
    """Command 0 (producer) must call a package whose bytecode contains module::function.

    Regression: `_abi_functions_share_upgrade_family` used to shortcut the producer to
    the consumer package without bytecode verification, so SimulateTransaction failed
    with FunctionNotFound in command 0 whenever that package lacked the producer.
    """
    pkg_consumer = _pkg_id("cc")
    pkg_producer = _pkg_id("dd")
    consumer = _fn_abi(
        module="pool",
        function="repay_flash_swap",
        params="receipt: Receipt",
        returns=(),
        published_at=pkg_consumer,
        module_addr=pkg_consumer,
    )
    producer = _fn_abi(
        module="pool",
        function="flash_swap",
        params="clock: &0x2::clock::Clock",
        returns=("Receipt",),
        published_at=pkg_producer,
        module_addr=pkg_consumer,  # same local source family
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(consumer)
    abi_index.add_function(producer)
    client = _FakePackageGrpcClient(
        {
            "cc": {"pool": _mv_bytecode("repay_flash_swap")},  # lacks flash_swap
            "dd": {"pool": _mv_bytecode("flash_swap")},
        }
    )

    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg_consumer,
        target_fn=consumer,
        abi_index=abi_index,
        resolved_objects={},
        witness_bytes=b"\x01" * 32,
        patched_control=False,
        grpc_client=client,
        package_object_cache={},
    )

    assert len(commands) == 2
    cmd0 = commands[0]
    assert isinstance(cmd0, verifier.MoveCallCommand)
    assert cmd0.module == "pool" and cmd0.function == "flash_swap"
    assert cmd0.package_id == pkg_producer
    # The old family assumption bound command 0 to pkg_consumer -> FunctionNotFound.
    assert cmd0.package_id != pkg_consumer
    flow = meta["multistep_flow"]
    assert flow is not None
    assert flow["producer_package_id"] == pkg_producer
    assert flow["producer_package_resolution_source"].endswith("bytecode_verified")
    assert commands[1].package_id == pkg_consumer
    assert commands[1].arguments[0].kind == "result"


def test_pkg152_consumer_args_follow_signature_published_at_resolved_package() -> None:
    """Consumer (command 0 in single-step PTBs) must use the ABI signature of the called package.

    Regression: argument synthesis used whatever `find_function` returned first; when the
    resolved on-chain package was a different upgrade version, SimulateTransaction failed
    with ArityMismatch/TypeMismatch in command 0.
    """
    pkg_old = _pkg_id("aa")
    pkg_resolved = _pkg_id("bb")
    swap_v1 = _fn_abi(
        module="pool",
        function="swap",
        params="amount: u64",
        returns=(),
        published_at=pkg_old,
        module_addr=pkg_old,
    )
    swap_v2 = _fn_abi(
        module="pool",
        function="swap",
        params="amount: u64, limit: u64, clock: &0x2::clock::Clock",
        returns=(),
        published_at=pkg_resolved,
        module_addr=pkg_resolved,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(swap_v1)
    abi_index.add_function(swap_v2)

    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg_resolved,
        target_fn=swap_v1,  # entry find_function returns first (index insertion order)
        abi_index=abi_index,
        resolved_objects={},
        witness_bytes=b"\x01" * 32,
        patched_control=False,
    )

    assert len(commands) == 1
    cmd0 = commands[0]
    assert isinstance(cmd0, verifier.MoveCallCommand)
    assert cmd0.package_id == pkg_resolved
    # v2 signature (published at the resolved package) has 3 explicit args, v1 only 1.
    assert len(cmd0.arguments) == 3
    assert meta["consumer_signature_source"] == "published_at_matches_resolved_package"
    assert meta["resolved_move_signature"] == swap_v2.format_signature()


def test_pkg152_producer_args_follow_signature_published_at_resolved_package() -> None:
    """Producer argument synthesis must follow the signature of the resolved producer package."""
    pkg_family = _pkg_id("cc")
    pkg_other_version = _pkg_id("ee")
    consumer = _fn_abi(
        module="pool",
        function="repay_flash_swap",
        params="receipt: Receipt",
        returns=(),
        published_at=pkg_family,
        module_addr=pkg_family,
    )
    producer_drift = _fn_abi(
        module="pool",
        function="flash_swap",
        params="clock: &0x2::clock::Clock, amount: u64",
        returns=("Receipt",),
        published_at=pkg_other_version,
        module_addr=pkg_family,
    )
    producer_current = _fn_abi(
        module="pool",
        function="flash_swap",
        params="clock: &0x2::clock::Clock",
        returns=("Receipt",),
        published_at=pkg_family,
        module_addr=pkg_family,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(consumer)
    abi_index.add_function(producer_drift)  # found first by find_producer_for_type
    abi_index.add_function(producer_current)
    client = _FakePackageGrpcClient(
        {"cc": {"pool": _mv_bytecode("repay_flash_swap", "flash_swap")}}
    )

    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg_family,
        target_fn=consumer,
        abi_index=abi_index,
        resolved_objects={},
        witness_bytes=b"\x01" * 32,
        patched_control=False,
        grpc_client=client,
        package_object_cache={},
    )

    assert len(commands) == 2
    cmd0 = commands[0]
    assert isinstance(cmd0, verifier.MoveCallCommand)
    assert cmd0.function == "flash_swap"
    assert cmd0.package_id == pkg_family
    # Current-version signature (published at the resolved package), not the drifted one.
    assert len(cmd0.arguments) == 1
    flow = meta["multistep_flow"]
    assert flow is not None
    assert flow["producer_signature_source"] == "published_at_matches_resolved_package"
    assert flow["producer"] == producer_current.format_signature()
    assert flow["producer_package_resolution_source"] == (
        "consumer_resolved_upgrade_family_bytecode_verified"
    )


def test_pkg152_address_qualified_param_binds_defining_package_hydrated_object() -> None:
    """Address-qualified struct params must never bind foreign same-named objects.

    Regression: `find_hydrated_shared_object` matched by module::Struct alone, so a
    foreign package object with an identical name produced TypeMismatch in command 0.
    """
    pkg_defining = _pkg_id("aa")
    pkg_foreign = _pkg_id("bb")
    wrong = {
        "object_id": "0x" + "01" * 32,
        "object_type": f"{pkg_foreign}::pool::Pool",
        "initial_shared_version": 5,
        "module_name": "pool",
        "struct_name": "Pool",
    }
    right = {
        "object_id": "0x" + "02" * 32,
        "object_type": f"{pkg_defining}::pool::Pool",
        "initial_shared_version": 7,
        "module_name": "pool",
        "struct_name": "Pool",
    }
    builder = verifier._PtbInputBuilder()
    param = verifier.MoveParam(
        name="pool",
        type_str=f"&mut {pkg_defining}::pool::Pool",
        is_ref=True,
        is_mut_ref=True,
        is_tx_context=False,
    )
    arg = verifier._synthesize_arg_for_param(
        param,
        builder=builder,
        resolved_objects={},
        witness_bytes=b"\x01" * 32,
        patched_control=False,
        hydrated_shared_objects=[wrong, right],  # foreign object listed first
    )
    shared = builder.inputs[arg.index]
    assert isinstance(shared, verifier.CallArgSharedObject)
    assert shared.object_id == right["object_id"]
    assert shared.initial_shared_version == 7


def test_pkg152_registry_lookup_respects_defining_package_for_qualified_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Registry lookups must bind address-qualified types to their defining package."""
    pkg_defining = _pkg_id("aa")
    pkg_foreign = _pkg_id("bb")
    entries = [
        {
            "name": "Foreign Pool",
            "object_id": "0x" + "11" * 32,
            "type_tag": f"{pkg_foreign}::pool::Pool<0x2::sui::SUI>",
            "is_consensus_shared": True,
            "initial_shared_version": 3,
        },
        {
            "name": "Sui Clock",
            "object_id": "0x6",
            "type_tag": "0x2::clock::Clock",
            "is_consensus_shared": True,
            "initial_shared_version": 1,
        },
        {
            "name": "Defining Pool",
            "object_id": "0x" + "22" * 32,
            "type_tag": f"{pkg_defining}::pool::Pool<0x2::sui::SUI>",
            "is_consensus_shared": True,
            "initial_shared_version": 9,
        },
    ]
    monkeypatch.setattr(
        verifier, "load_sui_mainnet_live_registry", lambda path=None: entries
    )

    hit = verifier.find_live_registry_object(f"&mut {pkg_defining}::pool::Pool")
    assert hit is not None
    assert hit["object_id"] == "0x" + "22" * 32

    clock = verifier.find_live_registry_object("&0x2::clock::Clock")
    assert clock is not None
    assert clock["object_id"] == "0x6"


def test_pkg152_linkage_validator_only_allows_bytecode_verified_family_splits() -> None:
    """Family-linked producer/consumer may split packages only when bytecode-verified."""
    pkg_consumer = _pkg_id("cc")
    pkg_producer = _pkg_id("dd")
    cmd_prod = verifier.MoveCallCommand(
        package_id=pkg_producer, module="pool", function="flash_swap"
    )
    cmd_cons = verifier.MoveCallCommand(
        package_id=pkg_consumer,
        module="pool",
        function="repay_flash_swap",
        arguments=(verifier.PtbArgument("result", 0),),
    )
    flow = {
        "same_package_family": True,
        "producer_command_index": 0,
        "consumer_command_index": 1,
        "producer_package_id": pkg_producer,
        "consumer_package_id": pkg_consumer,
        "producer_package_resolution_source": "move_toml_published_at_bytecode_verified",
    }
    verifier.validate_ptb_command_linkage([cmd_prod, cmd_cons], (), multistep_flow=flow)

    unverified = dict(flow, producer_package_resolution_source="producer_published_at")
    with pytest.raises(ValueError, match="PACKAGE_LINKAGE_MISMATCH"):
        verifier.validate_ptb_command_linkage(
            [cmd_prod, cmd_cons], (), multistep_flow=unverified
        )


def test_pkg152_preflight_still_fails_closed_no_filter_or_oracle_weakening() -> None:
    """PKG-152 must not weaken skip filters: bytecode-mismatch packages still fail closed."""
    pkg_id = _pkg_id("cc")
    candidate = verifier.E2Candidate(
        queue_ids=[1],
        job_id="job-1",
        property_id="prop-1",
        target_protocol="deepbook",
        target_module="pool",
        target_function="missing_fn",
        package_digest=pkg_id,
        checkpoint=0,
        primary_tool="abi",
        secondary_tool="",
        bayes_confidence=0.0,
    )
    abi_fn = _fn_abi(
        module="pool",
        function="missing_fn",
        params="a: u64",
        returns=(),
        published_at=pkg_id,
        module_addr=pkg_id,
    )
    blocked = verifier.validate_candidate_ptb_preflight(
        candidate,
        abi_fn=abi_fn,
        resolved_pkg_id=pkg_id,
        pkg_source="candidate_digest_verified_bytecode_mismatch",
        build_meta={"missing_onchain_object_for_param": []},
    )
    assert blocked["ok"] is False
    assert blocked["skip_reason"] == "FUNCTION_NOT_FOUND_IN_PACKAGE_BYTECODE"

    allowed = verifier.validate_candidate_ptb_preflight(
        candidate,
        abi_fn=abi_fn,
        resolved_pkg_id=pkg_id,
        pkg_source="candidate_digest_verified_bytecode_verified",
        build_meta={
            "missing_onchain_object_for_param": [],
            "remapped_from_non_public": None,
        },
    )
    assert allowed["ok"] is True


def test_pkg152_candidate_and_control_ptbs_keep_identical_command_shape() -> None:
    """Patched-control PTB must keep the exact package/signature binding of the candidate."""
    pkg_family = _pkg_id("cc")
    consumer = _fn_abi(
        module="pool",
        function="repay_flash_swap",
        params="receipt: Receipt, amount: u64",
        returns=(),
        published_at=pkg_family,
        module_addr=pkg_family,
    )
    producer = _fn_abi(
        module="pool",
        function="flash_swap",
        params="clock: &0x2::clock::Clock",
        returns=("Receipt",),
        published_at=pkg_family,
        module_addr=pkg_family,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(consumer)
    abi_index.add_function(producer)
    client = _FakePackageGrpcClient(
        {"cc": {"pool": _mv_bytecode("repay_flash_swap", "flash_swap")}}
    )
    object_cache: dict[str, dict[str, Any]] = {}

    def _build(patched_control: bool):
        return verifier._build_abi_guided_commands(
            pkg_id=pkg_family,
            target_fn=consumer,
            abi_index=abi_index,
            resolved_objects={},
            witness_bytes=b"\x01" * 32,
            patched_control=patched_control,
            grpc_client=client,
            package_object_cache=object_cache,
        )

    cand_inputs, cand_cmds, cand_meta = _build(False)
    ctrl_inputs, ctrl_cmds, ctrl_meta = _build(True)

    def _shape(cmds):
        return [
            (c.package_id, c.module, c.function, tuple(a.describe() for a in c.arguments))
            for c in cmds
        ]

    assert _shape(cand_cmds) == _shape(ctrl_cmds)
    assert cand_meta["consumer_signature_source"] == ctrl_meta["consumer_signature_source"]
    # Identical command shape, but patched-control pure bytes must differ (witness seed).
    cand_bcs = [arg.to_bcs() for arg in cand_inputs]
    ctrl_bcs = [arg.to_bcs() for arg in ctrl_inputs]
    assert cand_bcs != ctrl_bcs


def test_pkg152_hot_potato_return_uses_real_destroy_consumer_with_inferred_type() -> None:
    """A produced HotPotatoVector is closed by its ABI consumer, not skipped or faked."""
    pkg = _pkg_id("aa")
    struct_map = (("HotPotatoVector", "hot_potato_vector"),)
    target = verifier.MoveFunctionAbi(
        module_addr=pkg,
        module_name="pyth",
        function_name="update_single_price_feed",
        visibility="public",
        is_callable_from_ptb=True,
        is_test_only=False,
        type_params=(),
        params=(),
        explicit_ptb_params=(),
        return_types=("HotPotatoVector<PriceInfo>",),
        published_at=pkg,
        struct_module_map=struct_map,
    )
    destroy = verifier.MoveFunctionAbi(
        module_addr=pkg,
        module_name="hot_potato_vector",
        function_name="destroy",
        visibility="public",
        is_callable_from_ptb=True,
        is_test_only=False,
        type_params=("T",),
        params=(verifier.MoveParam("value", "HotPotatoVector<T>", False, False, False),),
        explicit_ptb_params=(verifier.MoveParam("value", "HotPotatoVector<T>", False, False, False),),
        return_types=(),
        published_at=pkg,
        struct_module_map=struct_map,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    abi_index.add_function(destroy)

    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg,
        target_fn=target,
        abi_index=abi_index,
        resolved_objects={},
        witness_bytes=b"\x01" * 32,
        patched_control=False,
    )

    assert meta["unconsumed_non_drop_return"] == []
    cleanup = commands[-1]
    assert isinstance(cleanup, verifier.MoveCallCommand)
    assert cleanup.module == "hot_potato_vector" and cleanup.function == "destroy"
    assert cleanup.type_arguments == ("PriceInfo",)
    assert cleanup.arguments[0].kind == "result" and cleanup.arguments[0].index == 0


def test_pkg152_only_explicit_not_found_object_skips_preflight() -> None:
    """Unknown hydration goes to simulation; explicit not-found remains fail-closed."""
    pkg = _pkg_id("dd")
    candidate = verifier.E2Candidate(
        queue_ids=[1], job_id="job-obj", property_id="prop-obj",
        target_protocol="cetus", target_module="pool", target_function="flash_swap",
        package_digest=pkg, checkpoint=0, primary_tool="abi", secondary_tool="",
        bayes_confidence=0.0,
    )
    missing = {
        "reason": "missing_onchain_object_for_param", "param_index": 1,
        "param_name": "pool", "param_type": "&mut Pool<A, B>",
        "is_mut_ref": True, "struct_name": "Pool",
    }
    unknown = verifier.validate_candidate_ptb_preflight(
        candidate, abi_fn=None, resolved_pkg_id=pkg,
        pkg_source="candidate_digest_verified_bytecode_verified",
        build_meta={"missing_onchain_object_for_param": [dict(missing, proven_missing=False)]},
    )
    assert unknown["ok"] is True
    proven = verifier.validate_candidate_ptb_preflight(
        candidate, abi_fn=None, resolved_pkg_id=pkg,
        pkg_source="candidate_digest_verified_bytecode_verified",
        build_meta={"missing_onchain_object_for_param": [dict(missing, proven_missing=True)]},
    )
    assert proven["ok"] is False
    assert proven["skip_reason"] == "MISSING_ONCHAIN_OBJECT_FOR_PARAM"


def test_pkg152_cetus_pool_uses_hydrated_object_and_matching_coin_types() -> None:
    pkg = _pkg_id("aa")
    pool = {
        "object_id": "0x" + "ab" * 32,
        "object_type": f"{pkg}::pool::Pool<{verifier.SUI_COIN_TYPE_TAG},{verifier.USDC_COIN_TYPE_TAG}>",
        "initial_shared_version": 9,
    }
    assert verifier._find_cetus_pool_shared_object(
        {}, [pool], (verifier.SUI_COIN_TYPE_TAG, verifier.USDC_COIN_TYPE_TAG)
    ) == (pool["object_id"], 9)
    assert verifier._find_cetus_pool_shared_object(
        {}, [pool], (verifier.SUI_COIN_TYPE_TAG, verifier.SUI_COIN_TYPE_TAG)
    ) is None


def test_pkg152_consumer_infers_all_producer_type_arguments_before_destroy() -> None:
    pkg = _pkg_id("bb")
    target = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=("A", "B"), params=(), explicit_ptb_params=(),
        return_types=("Receipt<B>",), published_at=pkg,
        struct_module_map=(("Receipt", "types"),),
    )
    destroy = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="destroy",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=("T",),
        params=(verifier.MoveParam("value", "Receipt<T>", False, False, False),),
        explicit_ptb_params=(verifier.MoveParam("value", "Receipt<T>", False, False, False),),
        return_types=(), published_at=pkg,
        struct_module_map=(("Receipt", "types"),),
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    abi_index.add_function(destroy)
    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=target, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert meta["unconsumed_non_drop_return"] == []
    assert commands[-1].type_arguments == (verifier.USDC_COIN_TYPE_TAG,)


def test_pkg152_reference_consumer_is_not_accepted_as_value_destructor() -> None:
    pkg = _pkg_id("cc")
    target = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("Receipt",), published_at=pkg,
    )
    inspect = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="inspect",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(),
        params=(verifier.MoveParam("value", "&Receipt", False, True, False),),
        explicit_ptb_params=(verifier.MoveParam("value", "&Receipt", False, True, False),),
        return_types=(), published_at=pkg,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    abi_index.add_function(inspect)
    _inputs, _commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=target, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert len(meta["unconsumed_non_drop_return"]) == 1


def test_pkg152_nested_vector_drop_is_recursive() -> None:
    pkg = _pkg_id("dd")
    target = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("vector<vector<u8>>",), published_at=pkg,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    _inputs, _commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=target, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert meta["unconsumed_non_drop_return"] == []


def test_pkg152_abilities_and_consumer_require_defining_package_identity() -> None:
    pkg_a = _pkg_id("aa")
    pkg_b = _pkg_id("bb")
    target = verifier.MoveFunctionAbi(
        module_addr=pkg_a, module_name="types", function_name="make",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=(f"{pkg_a}::types::Info",), published_at=pkg_a,
        struct_abilities=(("Info", ()),),
    )
    foreign = verifier.MoveFunctionAbi(
        module_addr=pkg_b, module_name="types", function_name="destroy",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(),
        params=(verifier.MoveParam("value", "Info", False, False, False),),
        explicit_ptb_params=(verifier.MoveParam("value", "Info", False, False, False),),
        return_types=(), published_at=pkg_b,
        struct_abilities=(("Info", ("drop",)),),
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    abi_index.add_function(foreign)
    assert verifier._return_type_abilities(target, f"{pkg_a}::types::Info", abi_index) == frozenset()
    assert verifier._find_non_drop_return_consumer(target, f"{pkg_a}::types::Info", abi_index) is None


def test_pkg152_builtin_fallback_mismatch_is_checked_on_actual_call() -> None:
    pkg = _pkg_id("ee")
    candidate = verifier.E2Candidate(
        queue_ids=[1], job_id="job-fallback", property_id="prop-fallback",
        target_protocol="pyth", target_module="price_info", target_function="new_price_info_object",
        package_digest=pkg, checkpoint=0, primary_tool="abi", secondary_tool="",
        bayes_confidence=0.0,
    )
    allowed = verifier.validate_candidate_ptb_preflight(
        candidate, abi_fn=None, resolved_pkg_id=pkg,
        pkg_source="candidate_digest_verified_bytecode_mismatch",
        build_meta={"abi_matched": False, "missing_onchain_object_for_param": []},
    )
    assert allowed["ok"] is True
    blocked = verifier.validate_candidate_ptb_preflight(
        candidate, abi_fn=None, resolved_pkg_id=pkg,
        pkg_source="candidate_digest_verified_bytecode_mismatch",
        build_meta={"abi_matched": True, "missing_onchain_object_for_param": []},
    )
    assert blocked["ok"] is False


def test_pkg152_vector_does_not_inherit_key_but_single_asset_transfers() -> None:
    pkg = _pkg_id("aa")
    vector_fn = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make_vector",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("vector<Asset>",), published_at=pkg,
        struct_abilities=(("Asset", ("key", "store")),),
    )
    single_fn = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make_asset",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("Asset",), published_at=pkg,
        struct_abilities=(("Asset", ("key", "store")),),
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(vector_fn)
    abi_index.add_function(single_fn)
    _inputs, _commands, vector_meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=vector_fn, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert len(vector_meta["unconsumed_non_drop_return"]) == 1
    _inputs, single_commands, single_meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=single_fn, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert single_meta["unconsumed_non_drop_return"] == []
    assert any(isinstance(command, verifier.TransferObjectsCommand) for command in single_commands)


def test_pkg152_imported_balance_consumer_uses_type_origin() -> None:
    pkg = _pkg_id("aa")
    target = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="app", function_name="make_balance",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("Balance<SUI>",), published_at=pkg,
        struct_module_map=(("Balance", "balance"),),
    )
    destroy = verifier.MoveFunctionAbi(
        module_addr="0x2", module_name="balance", function_name="destroy_zero",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(),
        params=(verifier.MoveParam("value", "Balance<SUI>", False, False, False),),
        explicit_ptb_params=(verifier.MoveParam("value", "Balance<SUI>", False, False, False),),
        return_types=(), published_at="0x2",
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    abi_index.add_function(destroy)
    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=target, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert meta["unconsumed_non_drop_return"] == []
    assert commands[-1].function == "destroy_zero" and commands[-1].package_id == "0x2"


def test_pkg152_upgrade_preserves_original_type_identity() -> None:
    origin = _pkg_id("aa")
    upgraded = _pkg_id("bb")
    target = verifier.MoveFunctionAbi(
        module_addr=origin, module_name="types", function_name="make",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=(f"{origin}::types::Receipt",), published_at=upgraded,
    )
    destroy = verifier.MoveFunctionAbi(
        module_addr=origin, module_name="types", function_name="destroy",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(),
        params=(verifier.MoveParam("value", "Receipt", False, False, False),),
        explicit_ptb_params=(verifier.MoveParam("value", "Receipt", False, False, False),),
        return_types=(), published_at=upgraded,
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(target)
    abi_index.add_function(destroy)
    _inputs, commands, meta = verifier._build_abi_guided_commands(
        pkg_id=upgraded, target_fn=target, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert meta["unconsumed_non_drop_return"] == []
    assert commands[-1].package_id == upgraded


def test_pkg152_pool_fields_are_checked_separately_and_protocol_is_enforced() -> None:
    cetus = _pkg_id("aa")
    other = _pkg_id("bb")
    type_text = f"{cetus}::pool::Pool<{verifier.SUI_COIN_TYPE_TAG},{verifier.USDC_COIN_TYPE_TAG}>"
    pool = {
        "object_id": "0x" + "ab" * 32, "type_tag": type_text, "object_type": type_text,
        "initial_shared_version": 11,
    }
    assert verifier._find_cetus_pool_shared_object(
        {}, [pool], (verifier.SUI_COIN_TYPE_TAG, verifier.USDC_COIN_TYPE_TAG), cetus
    ) == (pool["object_id"], 11)
    foreign = dict(pool, object_type=type_text.replace(cetus, other), type_tag=type_text.replace(cetus, other))
    assert verifier._find_cetus_pool_shared_object(
        {}, [foreign], (verifier.SUI_COIN_TYPE_TAG, verifier.USDC_COIN_TYPE_TAG), cetus
    ) is None


def test_pkg152_generic_drop_requires_concrete_drop_arguments() -> None:
    pkg = _pkg_id("cc")
    generic = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make_wrapper",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("Wrapper<Receipt>",), published_at=pkg,
        struct_abilities=(("Wrapper", ("drop",)),),
    )
    concrete = verifier.MoveFunctionAbi(
        module_addr=pkg, module_name="types", function_name="make_u8_wrapper",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=(), params=(), explicit_ptb_params=(),
        return_types=("Wrapper<u8>",), published_at=pkg,
        struct_abilities=(("Wrapper", ("drop",)),),
    )
    abi_index = verifier.MoveAbiIndex()
    abi_index.add_function(generic)
    abi_index.add_function(concrete)
    _inputs, _commands, generic_meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=generic, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert len(generic_meta["unconsumed_non_drop_return"]) == 1
    _inputs, _commands, concrete_meta = verifier._build_abi_guided_commands(
        pkg_id=pkg, target_fn=concrete, abi_index=abi_index,
        resolved_objects={}, witness_bytes=b"\x01" * 32, patched_control=False,
    )
    assert concrete_meta["unconsumed_non_drop_return"] == []
