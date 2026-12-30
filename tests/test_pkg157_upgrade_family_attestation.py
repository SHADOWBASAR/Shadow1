from __future__ import annotations

from typing import Any
import sqlite3

import pytest

from scripts.ops import seed_and_attest_parallax_control_9006 as attest
from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier

ORIGINAL = "0x" + "a1" * 32
PATCHED = "0x" + "b2" * 32
CAP = "0x" + "c3" * 32
CAP_TYPE = f"{verifier.SUI_FRAMEWORK_PACKAGE_ID}::package::UpgradeCap"


def _cap_bytes(package_id: str, package_version: int) -> bytes:
    return (
        bytes.fromhex(CAP[2:])
        + bytes.fromhex(package_id[2:])
        + package_version.to_bytes(8, "little")
        + b"\x00"
    )


class _UpgradeClient:
    def __init__(
        self,
        endpoint: str,
        package_id: str,
        package_version: int,
        cap_object_version: int,
        module: bytes,
        checkpoint: int = 341905794,
    ) -> None:
        self.endpoint = endpoint
        self.package_id = package_id
        self.package_version = package_version
        self.cap_object_version = cap_object_version
        self.module = module
        self.checkpoint = checkpoint

    def get_object(self, object_id: str) -> dict[str, Any]:
        if object_id == CAP:
            return {
                "found": True,
                "object_id": CAP,
                "object_type": CAP_TYPE,
                "version": self.cap_object_version,
                "contents": _cap_bytes(self.package_id, self.package_version),
            }
        if object_id == self.package_id:
            return {
                "found": True,
                "object_id": object_id,
                "object_type": "package",
                "version": self.package_version,
                "package_modules": {"control": self.module},
            }
        return {"found": False, "object_id": object_id}

    def get_service_info(self) -> dict[str, Any]:
        return {"checkpoint_height": self.checkpoint, "epoch": 1302}


def _pair(module_9002: bytes, module_9006: bytes) -> tuple[_UpgradeClient, _UpgradeClient]:
    return (
        _UpgradeClient("127.0.0.1:9002", ORIGINAL, 19, 100, module_9002),
        _UpgradeClient("127.0.0.1:9006", PATCHED, 20, 101, module_9006),
    )


def test_upgrade_family_attestation_binds_distinct_package_ids() -> None:
    unpatched, patched = _pair(
        verifier.MOVE_BYTECODE_MAGIC + b"\x06original",
        verifier.MOVE_BYTECODE_MAGIC + b"\x06patched",
    )
    proof = attest.attest_parallax_control_pair(
        unpatched,
        patched,
        target_pkg_id=ORIGINAL,
        patched_pkg_id=PATCHED,
        upgrade_cap_id=CAP,
    )
    assert proof["distinct_patched_state"] is True
    assert proof["upgrade_family_verified"] is True
    assert proof["target_pkg_id"] == ORIGINAL
    assert proof["patched_pkg_id"] == PATCHED
    assert proof["package_version_9002"] == 19
    assert proof["package_version_9006"] == 20
    assert proof["mainnet_transaction_count"] == 0


def test_upgrade_cap_can_resolve_patched_package_without_caller_metadata() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is True
    assert proof["patched_pkg_id"] == PATCHED


def test_distinct_package_without_upgrade_cap_is_rejected() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "UPGRADE_CAP_REQUIRED_FOR_DISTINCT_PACKAGE"


def test_upgrade_family_with_identical_bytecode_is_rejected() -> None:
    same = b"\xa1\x1c\xeb\x0bsame"
    unpatched, patched = _pair(same, same)
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "IDENTICAL_LIVE_DIGEST"


class _DigestOnlyClient(_UpgradeClient):
    def get_object(self, object_id: str) -> dict[str, Any]:
        obj = super().get_object(object_id)
        if object_id == self.package_id:
            obj["object_type"] = "package"
            obj["package_modules"] = {}
            obj["digest"] = "digest-" + self.endpoint
        return obj


def test_upgrade_family_rejects_digest_only_package_readback() -> None:
    unpatched = _DigestOnlyClient("127.0.0.1:9002", ORIGINAL, 19, 100, b"")
    patched = _DigestOnlyClient("127.0.0.1:9006", PATCHED, 20, 101, b"")
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "PACKAGE_BYTECODE_NOT_RETURNED"
    assert proof["package_bytecode_verified"] is False


def test_direct_proof_rejects_checkpoint_mismatch() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    patched.checkpoint += 1
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "CHECKPOINT_MISMATCH_OR_MISSING"
    assert proof["version_guard"]["compatible"] is False


def test_upgrade_family_rejects_cap_package_mismatch() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    original_cap = unpatched.get_object(CAP)
    patched.get_object = lambda object_id: original_cap if object_id == CAP else _UpgradeClient.get_object(patched, object_id)
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "PATCHED_UPGRADE_CAP_PACKAGE_MISMATCH"


def test_upgrade_family_rejects_non_increasing_versions() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    patched.package_version = 19
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "UPGRADE_FAMILY_VERSION_NOT_INCREASING"


def test_same_id_attestation_remains_backward_compatible() -> None:
    unpatched = _UpgradeClient("127.0.0.1:9002", ORIGINAL, 19, 100, b"\xa1\x1c\xeb\x0bold")
    patched = _UpgradeClient("127.0.0.1:9006", ORIGINAL, 19, 100, b"\xa1\x1c\xeb\x0bnew")
    proof = verifier.verify_live_patched_control_digest(unpatched, patched, ORIGINAL)
    assert proof["distinct_patched_state"] is True
    assert proof["upgrade_family_verified"] is False


def test_bounded_local_checkpoint_advance_requires_explicit_mode_and_cap() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    patched.checkpoint += 2
    proof = verifier.verify_live_patched_control_digest(
        unpatched,
        patched,
        ORIGINAL,
        patched_pkg_id=PATCHED,
        upgrade_cap_id=CAP,
        allow_local_checkpoint_advance=True,
        max_local_checkpoint_delta=16,
    )
    assert proof["distinct_patched_state"] is True
    assert proof["version_guard"]["reason"] == "LOCAL_UPGRADE_CHECKPOINT_ADVANCE_VERIFIED"
    assert proof["version_guard"]["checkpoint_delta"] == 2


def test_local_checkpoint_advance_beyond_limit_is_rejected() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    patched.checkpoint += 17
    proof = verifier.verify_live_patched_control_digest(
        unpatched,
        patched,
        ORIGINAL,
        patched_pkg_id=PATCHED,
        upgrade_cap_id=CAP,
        allow_local_checkpoint_advance=True,
        max_local_checkpoint_delta=16,
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "CHECKPOINT_MISMATCH_OR_MISSING"


def test_epoch_mismatch_is_rejected_even_with_local_advance_mode() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    patched.get_service_info = lambda: {"checkpoint_height": patched.checkpoint, "epoch": 1303}
    proof = verifier.verify_live_patched_control_digest(
        unpatched,
        patched,
        ORIGINAL,
        patched_pkg_id=PATCHED,
        upgrade_cap_id=CAP,
        allow_local_checkpoint_advance=True,
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "EPOCH_MISMATCH"


def test_candidate_gate_never_accepts_checkpoint_exception() -> None:
    attestation = {"distinct_patched_state": True}
    assert verifier._candidate_patched_state_allowed(
        attestation, {"compatible": False, "reason": "CHECKPOINT_MISMATCH_OR_MISSING"}
    ) is False
    assert verifier._candidate_patched_state_allowed(
        attestation, {"compatible": True, "reason": "FORK_VERSION_CHECKED"}
    ) is True


def test_short_sui_upgrade_cap_type_is_normalized() -> None:
    unpatched, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    for client in (unpatched, patched):
        original_get = client.get_object
        def get_with_short_type(object_id: str, get=original_get) -> dict[str, Any]:
            obj = get(object_id)
            if object_id == CAP:
                obj["object_type"] = "0x2::package::UpgradeCap"
            return obj
        client.get_object = get_with_short_type
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is True


def _candidate_for_builder() -> verifier.E2Candidate:
    return verifier.E2Candidate(
        queue_ids=[], job_id="job", property_id="property", target_protocol="proto",
        target_module="module", target_function="function", package_digest=ORIGINAL,
        checkpoint=1, primary_tool="test", secondary_tool="", bayes_confidence=0.0,
    )


def _capture_builder_packages(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    calls: list[tuple[str, bool]] = []
    plan = {
        "template": "test", "abi_matched": False, "resolved_move_signature": "fun module::function()",
        "remapped_from_non_public": None, "tx_context_stripped_count": 0,
        "multistep_flow": None, "missing_onchain_object_for_param": [],
        "unconsumed_non_drop_return": [],
    }
    monkeypatch.setattr(verifier, "resolve_onchain_package_id", lambda *args, **kwargs: (ORIGINAL, "test"))
    def fake_fallback(candidate, *, pkg_id, patched_control, **kwargs):
        calls.append((pkg_id, patched_control))
        return [], [], dict(plan)
    monkeypatch.setattr(verifier, "_build_builtin_multistep_fallback", fake_fallback)
    monkeypatch.setattr(verifier, "build_unsigned_transaction_data_v1", lambda **kwargs: b"tx")
    return calls


def test_control_ptb_uses_explicit_patched_package(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _capture_builder_packages(monkeypatch)
    _, _, meta = verifier.build_candidate_and_control_ptbs(
        _candidate_for_builder(), resolved_objects={}, patched_pkg_id=PATCHED
    )
    assert calls == [(ORIGINAL, False), (PATCHED, True)]
    assert meta["patched_control_package_id"] == PATCHED


def test_control_ptb_resolves_patched_package_from_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _capture_builder_packages(monkeypatch)
    _, patched = _pair(b"\xa1\x1c\xeb\x0bold", b"\xa1\x1c\xeb\x0bnew")
    _, _, meta = verifier.build_candidate_and_control_ptbs(
        _candidate_for_builder(), resolved_objects={}, upgrade_cap_id=CAP,
        patched_grpc_client=patched,
    )
    assert calls == [(ORIGINAL, False), (PATCHED, True)]
    assert meta["patched_control_package_id"] == PATCHED


def test_control_pool_keeps_defining_package_while_calls_use_upgrade() -> None:
    candidate = verifier.E2Candidate(
        queue_ids=[], job_id="job", property_id="property", target_protocol="cetus_clmm",
        target_module="pool", target_function="flash_swap", package_digest=ORIGINAL,
        checkpoint=1, primary_tool="test", secondary_tool="", bayes_confidence=0.0,
    )
    pool_id = "0x" + "d4" * 32
    usdc = "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC"
    hydrated = [{
        "object_id": pool_id,
        "object_type": f"{ORIGINAL}::pool::Pool<0x2::sui::SUI, {usdc}>",
        "initial_shared_version": 7,
    }]
    _, commands, plan = verifier._build_builtin_multistep_fallback(
        candidate,
        pkg_id=PATCHED,
        object_package_id=ORIGINAL,
        resolved_objects={},
        witness_bytes=b"",
        patched_control=True,
        hydrated_shared_objects=hydrated,
    )
    assert plan["missing_onchain_object_for_param"] == []
    assert [command.package_id for command in commands] == [PATCHED, PATCHED]


def test_abi_control_pool_uses_original_defining_id_and_shared_arg() -> None:
    pool_id = "0x" + "d4" * 32
    usdc = "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC"
    target = verifier.MoveFunctionAbi(
        module_addr=ORIGINAL,
        module_name="pool",
        function_name="use_pool",
        visibility="public",
        is_callable_from_ptb=True,
        is_test_only=False,
        type_params=("X", "Y"),
        params=(verifier.MoveParam("pool", "&mut Pool<X, Y>", True, True, False),),
        explicit_ptb_params=(verifier.MoveParam("pool", "&mut Pool<X, Y>", True, True, False),),
        return_types=(),
        published_at=ORIGINAL,
        struct_module_map=(("Pool", "pool"),),
        struct_abilities=(),
    )
    index = verifier.MoveAbiIndex()
    index.add_function(target)
    objects = {
        "cetus_pool": {
            "found": True,
            "object_id": pool_id,
            "object_type": f"{ORIGINAL}::pool::Pool<0x2::sui::SUI,{usdc}>",
            "initial_shared_version": 7,
            "is_consensus_shared": True,
        }
    }
    inputs, commands, plan = verifier._build_abi_guided_commands(
        pkg_id=PATCHED,
        object_package_id=ORIGINAL,
        target_fn=target,
        abi_index=index,
        resolved_objects=objects,
        witness_bytes=b"\x01" * 8,
        patched_control=True,
    )
    assert plan["missing_onchain_object_for_param"] == []
    assert isinstance(inputs[0], verifier.CallArgSharedObject)
    assert inputs[0].object_id == pool_id
    assert commands[-1].package_id == PATCHED


def test_abi_control_missing_object_is_explicitly_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verifier, "find_live_registry_object", lambda *args, **kwargs: None)
    target = verifier.MoveFunctionAbi(
        module_addr=ORIGINAL, module_name="pool", function_name="use_pool",
        visibility="public", is_callable_from_ptb=True, is_test_only=False,
        type_params=("X", "Y"),
        params=(verifier.MoveParam("pool", "&mut Pool<X, Y>", True, True, False),),
        explicit_ptb_params=(verifier.MoveParam("pool", "&mut Pool<X, Y>", True, True, False),),
        return_types=(), published_at=ORIGINAL, struct_module_map=(("Pool", "pool"),),
        struct_abilities=(),
    )
    index = verifier.MoveAbiIndex()
    index.add_function(target)
    _, _, plan = verifier._build_abi_guided_commands(
        pkg_id=PATCHED, object_package_id=ORIGINAL, target_fn=target, abi_index=index,
        resolved_objects={}, witness_bytes=b"\x01" * 8, patched_control=True,
    )
    assert plan["missing_onchain_object_for_param"]


class _MapReadClient:
    def __init__(self, objects: dict[str, dict[str, Any]]) -> None:
        self.endpoint = "127.0.0.1:9006"
        self.objects = objects
        self.calls: list[str] = []

    def get_object(self, object_id: str) -> dict[str, Any]:
        self.calls.append(object_id)
        return dict(self.objects.get(object_id, {"found": False, "object_id": object_id}))


def test_control_object_view_reuses_run_cache_and_deduplicates_reads() -> None:
    original = {"found": True, "object_id": ORIGINAL, "version": 7}
    patched = {"found": True, "object_id": PATCHED, "version": 8}
    client = _MapReadClient({ORIGINAL: original, PATCHED: patched})
    resolved = {"a": original, "b": original}
    hydrated = [{"object_id": ORIGINAL}, {"object_id": ORIGINAL}]
    _, cache, _ = verifier._build_control_object_view(
        resolved, hydrated, {}, client, PATCHED
    )
    assert client.calls == [ORIGINAL, PATCHED]
    verifier._build_control_object_view(
        resolved, hydrated, {}, client, PATCHED, control_cache=cache
    )
    assert client.calls == [ORIGINAL, PATCHED]


def test_control_object_view_rejects_failed_read_before_serialization() -> None:
    original = {"found": True, "object_id": ORIGINAL, "version": 100}
    client = _MapReadClient({})
    with pytest.raises(ValueError, match="CONTROL_OBJECT_READ_FAILED"):
        verifier._build_control_object_view(
            {"pyth_state": original}, (), {}, client, ""
        )


def test_cap_only_read_failure_prevents_both_serializations(monkeypatch: pytest.MonkeyPatch) -> None:
    _capture_builder_packages(monkeypatch)
    serializations: list[str] = []
    monkeypatch.setattr(
        verifier,
        "build_unsigned_transaction_data_v1",
        lambda **kwargs: serializations.append("tx") or b"tx",
    )
    with pytest.raises(ValueError, match="CONTROL_UPGRADE_CAP_READ_FAILED"):
        verifier.build_candidate_and_control_ptbs(
            _candidate_for_builder(),
            resolved_objects={},
            upgrade_cap_id=CAP,
            patched_grpc_client=_MapReadClient({}),
        )
    assert serializations == []


def test_cap_only_resolution_reuses_shared_run_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    _capture_builder_packages(monkeypatch)
    cap_obj = _UpgradeClient("127.0.0.1:9006", PATCHED, 20, 101, b"").get_object(CAP)
    package_obj = {"found": True, "object_id": PATCHED, "object_type": "package", "package_modules": {"m": b"bytecode"}}
    client = _MapReadClient({CAP: cap_obj, PATCHED: package_obj})
    view = verifier._build_control_object_view({}, (), {}, client, "")
    for _ in range(2):
        verifier.build_candidate_and_control_ptbs(
            _candidate_for_builder(),
            resolved_objects={},
            upgrade_cap_id=CAP,
            patched_grpc_client=client,
            control_object_view=view,
        )
    assert client.calls.count(CAP) == 1
    assert client.calls.count(PATCHED) == 1


def test_failed_cap_read_does_not_poison_later_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    _capture_builder_packages(monkeypatch)
    cap_obj = _UpgradeClient("127.0.0.1:9006", PATCHED, 20, 101, b"").get_object(CAP)
    package_obj = {"found": True, "object_id": PATCHED, "object_type": "package", "package_modules": {"m": b"bytecode"}}
    client = _MapReadClient({CAP: cap_obj, PATCHED: package_obj})
    original_get = client.get_object
    state = {"fail": True}
    def transient_get(object_id: str) -> dict[str, Any]:
        if object_id == CAP and state["fail"]:
            state["fail"] = False
            client.calls.append(object_id)
            return {"found": False, "object_id": object_id, "error": "TIMEOUT"}
        return original_get(object_id)
    client.get_object = transient_get
    view = verifier._build_control_object_view({}, (), {}, client, "")
    with pytest.raises(ValueError, match="CONTROL_UPGRADE_CAP_READ_FAILED"):
        verifier.build_candidate_and_control_ptbs(
            _candidate_for_builder(), resolved_objects={}, upgrade_cap_id=CAP,
            patched_grpc_client=client, control_object_view=view,
        )
    _, _, meta = verifier.build_candidate_and_control_ptbs(
        _candidate_for_builder(), resolved_objects={}, upgrade_cap_id=CAP,
        patched_grpc_client=client, control_object_view=view,
    )
    assert meta["patched_control_package_id"] == PATCHED
    assert client.calls.count(CAP) == 2


def test_same_id_owned_object_metadata_mismatch_is_rejected() -> None:
    arg = verifier.CallArgImmOrOwnedObject(ORIGINAL, 10, "digest-A")
    client = _MapReadClient({
        ORIGINAL: {"found": True, "object_id": ORIGINAL, "version": 11, "digest": "digest-B"}
    })
    with pytest.raises(verifier.ControlObjectReferenceError, match="CONTROL_OBJECT_METADATA_MISMATCH"):
        verifier._validate_control_object_references(
            [arg], client, strict=False, object_cache={}
        )


def test_same_id_owned_object_metadata_match_is_accepted() -> None:
    arg = verifier.CallArgImmOrOwnedObject(ORIGINAL, 10, "digest-A")
    client = _MapReadClient({
        ORIGINAL: {"found": True, "object_id": ORIGINAL, "version": 10, "digest": "digest-A"}
    })
    result = verifier._validate_control_object_references(
        [arg], client, strict=False, object_cache={}
    )
    assert result["ok"] is True and result["checked_count"] == 1


def test_hydrated_objects_are_not_read_eagerly() -> None:
    client = _MapReadClient({})
    verifier._build_control_object_view(
        {}, ({"object_id": ORIGINAL, "found": True},), {}, client, ""
    )
    assert client.calls == []


def test_foreign_producer_and_repay_use_resolved_object_package(monkeypatch: pytest.MonkeyPatch) -> None:
    q1 = ORIGINAL
    q2 = PATCHED
    pool_id = "0x" + "d4" * 32
    struct_map = (("Pool", "pool"), ("Coin", "coin"), ("Receipt", "flash_loan"))
    def fn(module: str, name: str, package: str, params=(), returns=()) -> verifier.MoveFunctionAbi:
        return verifier.MoveFunctionAbi(
            module_addr=package, module_name=module, function_name=name,
            visibility="public", is_callable_from_ptb=True, is_test_only=False,
            type_params=("T",), params=tuple(params), explicit_ptb_params=tuple(params),
            return_types=tuple(returns), published_at=package,
            struct_module_map=struct_map,
            struct_abilities=(("Receipt", ()),),
        )
    producer = fn(
        "flash_loan", "flash_loan", q2,
        params=(
            verifier.MoveParam("pool", "&mut Pool<T>", True, True, False),
            verifier.MoveParam("amount", "u64", False, False, False),
        ),
        returns=("Coin<T>", "Receipt<T>"),
    )
    target = fn(
        "swap", "target", q1,
        params=(
            verifier.MoveParam("coin", "Coin<T>", False, False, False),
            verifier.MoveParam("receipt", "Receipt<T>", False, False, False),
        ),
        returns=("Coin<T>",),
    )
    repay = fn(
        "flash_loan", "repay", q2,
        params=(
            verifier.MoveParam("pool", "&mut Pool<T>", True, True, False),
            verifier.MoveParam("coin", "Coin<T>", False, False, False),
            verifier.MoveParam("receipt", "Receipt<T>", False, False, False),
        ),
    )
    index = verifier.MoveAbiIndex()
    for item in (producer, target, repay):
        index.add_function(item)
    objects = {
        "pool": {
            "found": True, "object_id": pool_id,
            "object_type": f"{q1}::pool::Pool<{verifier.SUI_COIN_TYPE_TAG}>",
            "initial_shared_version": 77, "is_consensus_shared": True,
        }
    }
    monkeypatch.setattr(
        verifier, "resolve_onchain_package_id", lambda *args, **kwargs: (q1, "resolved_test")
    )
    seen: list[tuple[str, str]] = []
    original_synth = verifier._synthesize_arg_for_param
    def capture(param, **kwargs):
        seen.append((str(kwargs.get("owner_module")), str(kwargs.get("preferred_package_id"))))
        return original_synth(param, **kwargs)
    monkeypatch.setattr(verifier, "_synthesize_arg_for_param", capture)
    _, commands, plan = verifier._build_abi_guided_commands(
        pkg_id=q1,
        target_fn=target,
        abi_index=index,
        resolved_objects=objects,
        witness_bytes=b"\x07" * 8,
        patched_control=True,
        grpc_client=_MapReadClient({pool_id: objects["pool"]}),
        package_object_cache={},
    )
    assert plan["missing_onchain_object_for_param"] == []
    move_calls = [c for c in commands if isinstance(c, verifier.MoveCallCommand)]
    assert move_calls and move_calls[0].function == "flash_loan"
    foreign_ids = [pkg for module, pkg in seen if module == "flash_loan"]
    assert foreign_ids and all(pkg == q1 for pkg in foreign_ids)


def test_foreign_repay_uses_resolved_object_package(monkeypatch: pytest.MonkeyPatch) -> None:
    q1 = ORIGINAL
    q2 = PATCHED
    pool_id = "0x" + "d4" * 32
    struct_map = (("Pool", "pool"), ("Coin", "coin"), ("Receipt", "flash_loan"))
    def fn(module: str, name: str, package: str, params=(), returns=()) -> verifier.MoveFunctionAbi:
        return verifier.MoveFunctionAbi(
            module_addr=package, module_name=module, function_name=name,
            visibility="public", is_callable_from_ptb=True, is_test_only=False,
            type_params=("T",), params=tuple(params), explicit_ptb_params=tuple(params),
            return_types=tuple(returns), published_at=package,
            struct_module_map=struct_map, struct_abilities=(("Receipt", ()),),
        )
    producer = fn("flash_loan", "flash_loan", q2, returns=("Coin<T>", "Receipt<T>"))
    target = fn("swap", "target", q1, returns=("Coin<T>",))
    repay = fn(
        "flash_loan", "repay", q2,
        params=(
            verifier.MoveParam("pool", "&mut Pool<T>", True, True, False),
            verifier.MoveParam("coin", "Coin<T>", False, False, False),
            verifier.MoveParam("receipt", "Receipt<T>", False, False, False),
        ),
    )
    index = verifier.MoveAbiIndex()
    for item in (producer, target, repay):
        index.add_function(item)
    objects = {
        "pool": {
            "found": True, "object_id": pool_id,
            "object_type": f"{q1}::pool::Pool<{verifier.SUI_COIN_TYPE_TAG}>",
            "initial_shared_version": 77, "is_consensus_shared": True,
        }
    }
    monkeypatch.setattr(verifier, "resolve_onchain_package_id", lambda *args, **kwargs: (q1, "resolved_test"))
    seen: list[str] = []
    original_synth = verifier._synthesize_arg_for_param
    def capture(param, **kwargs):
        seen.append(str(kwargs.get("preferred_package_id")))
        return original_synth(param, **kwargs)
    monkeypatch.setattr(verifier, "_synthesize_arg_for_param", capture)
    commands = [
        verifier.MoveCallCommand(package_id=q1, module="flash_loan", function="flash_loan"),
        verifier.MoveCallCommand(
            package_id=q1,
            module="swap",
            function="target",
            arguments=(
                verifier.PtbArgument("nested_result", 0, 0),
            ),
        ),
    ]
    result = verifier._build_flash_loan_repay_command(
        pkg_id=q1,
        object_package_id=q1,
        producer_fn=producer,
        producer_command_index=0,
        producer_type_map={"T": verifier.SUI_COIN_TYPE_TAG},
        target_fn=target,
        target_command_index=1,
        target_type_map={"T": verifier.SUI_COIN_TYPE_TAG},
        abi_index=index,
        builder=verifier._PtbInputBuilder(),
        commands=commands,
        resolved_objects=objects,
        witness_bytes=b"\x07" * 8,
        patched_control=True,
        hydrated_shared_objects=(),
        missing_onchain_objects=[],
        grpc_client=_MapReadClient({pool_id: objects["pool"]}),
        package_object_cache={},
    )
    assert result is not None
    assert result[0].package_id == q1
    assert seen and all(pkg == q1 for pkg in seen)


def test_retryable_control_read_failure_preserves_queue_for_next_run(tmp_path) -> None:
    db = tmp_path / "queue.sqlite3"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE ipc_validation_queue ("
        "queue_id INTEGER PRIMARY KEY, status TEXT, evidence_tier TEXT, "
        "patched_control TEXT, patched_control_executed INTEGER, net_delta_usd REAL, "
        "secondary_tool TEXT, secondary_family TEXT, primary_family TEXT, "
        "witness_families_mask INTEGER, non_vacuous_verified INTEGER, bayes_confidence REAL)"
    )
    conn.execute(
        "INSERT INTO ipc_validation_queue VALUES (1, 'PENDING', 'E1', 'NOT_RUN', 0, 0.0, 'z3', 'smt', 'movy', 1, 1, 0.99)"
    )
    conn.commit()
    conn.close()
    skipped = [{"queue_ids": [1], "skip_reason": "CONTROL_OBJECT_READ_FAILED", "retryable": True}]
    assert verifier._writeback_queue_outcomes(db, [], skipped) == 0
    conn = sqlite3.connect(db)
    row = conn.execute("SELECT status, evidence_tier, patched_control FROM ipc_validation_queue WHERE queue_id=1").fetchone()
    assert row == ("PENDING", "E1", "NOT_RUN")
    skipped[0]["retryable"] = False
    assert verifier._writeback_queue_outcomes(db, [], skipped) == 1
    row = conn.execute("SELECT status, evidence_tier, patched_control FROM ipc_validation_queue WHERE queue_id=1").fetchone()
    conn.close()
    assert row == ("UNPROVEN", "NONE", "ERROR")


class _AncestorClient(_UpgradeClient):
    def __init__(self, *args, cap_package_id: str, origin_ids: list[str], **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.cap_package_id = cap_package_id
        self.origin_ids = origin_ids

    def get_object(self, object_id: str) -> dict[str, Any]:
        if object_id == CAP:
            obj = super().get_object(object_id)
            obj["contents"] = _cap_bytes(self.cap_package_id, self.package_version)
            return obj
        obj = super().get_object(object_id)
        if object_id == self.cap_package_id:
            obj["type_origin_table"] = [
                {"package_id": oid} for oid in self.origin_ids
            ]
        return obj


def test_upgrade_family_accepts_origin_package_from_type_origin_table() -> None:
    cap_package = "0x" + "d4" * 32
    unpatched = _AncestorClient(
        "127.0.0.1:9002", ORIGINAL, 19, 100, b"\xa1\x1c\xeb\x0bold",
        cap_package_id=cap_package, origin_ids=[ORIGINAL],
    )
    patched = _AncestorClient(
        "127.0.0.1:9006", PATCHED, 20, 101, b"\xa1\x1c\xeb\x0bnew",
        cap_package_id=PATCHED, origin_ids=[ORIGINAL],
    )
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is True
    assert proof["upgrade_family_origin_verified"] is True


def test_upgrade_family_rejects_missing_type_origin_link() -> None:
    cap_package = "0x" + "d4" * 32
    unpatched = _AncestorClient(
        "127.0.0.1:9002", ORIGINAL, 19, 100, b"\xa1\x1c\xeb\x0bold",
        cap_package_id=cap_package, origin_ids=[],
    )
    patched = _AncestorClient(
        "127.0.0.1:9006", PATCHED, 20, 101, b"\xa1\x1c\xeb\x0bnew",
        cap_package_id=PATCHED, origin_ids=[ORIGINAL],
    )
    proof = verifier.verify_live_patched_control_digest(
        unpatched, patched, ORIGINAL, patched_pkg_id=PATCHED, upgrade_cap_id=CAP
    )
    assert proof["distinct_patched_state"] is False
    assert proof["reason"] == "UNPATCHED_UPGRADE_CAP_PACKAGE_MISMATCH"
