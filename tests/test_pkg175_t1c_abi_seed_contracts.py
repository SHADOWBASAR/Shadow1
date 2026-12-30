"""PKG-175 T1c: offline contracts for the Python ABI seed injector.

E1 UNIT/CONTRACT ONLY.  These tests execute the real Python functions against
JSON fixtures and tmp_path directories.  They are not a live Movy/VM2 execution
claim: E2 = 0, E3 = 0, full_loop_accepted = false.
"""

from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path
from typing import Any

import pytest


# A normal module import must not run main(); all injection destinations below
# are explicit tmp_path directories, never /srv or /dev/shm.
injector = importlib.import_module(
    "scripts.inject_kuzu_neo4j_smt_seeds_into_movy_corpus"
)

U64_MAX = (1 << 64) - 1
ADDRESS_MAX = (1 << 256) - 1


def _witness(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "grounded": True,
        "provenance": "BYTECODE_GROUNDED_SMT2",
        "target": "pyth::price_status::from_u64",
        "predicate": "PRICE_CONF_BOUND",
        "checkpoint": 341_905_794,
        "z3": {"status": "SAT", "model_sha256": "a" * 64},
        "cvc5": {"status": "UNSAT"},
        "witness_u64": [2, 14],
    }
    row.update(overrides)
    return row


def _witness_envelope(rows: list[Any], **overrides: Any) -> dict[str, Any]:
    envelope: dict[str, Any] = {
        "grounded_only": True,
        "historical_sat_counter": 999,
        "witnesses": rows,
    }
    envelope.update(overrides)
    return envelope


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _expected_witness_input(type_name: str, value: int) -> dict[str, Any]:
    """Independent oracle for the generator's explicit u64-to-ABI projection."""
    projected = value
    if type_name == "Bool":
        projected &= 1
    elif type_name in ("U8", "U16", "U32"):
        projected &= (1 << int(type_name[1:])) - 1
    return injector._abi_input(type_name, projected)


# ---------------------------------------------------------------------------
# ABI values: exact ranges and types, never a masked/default U64 fallback.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("type_name", "value", "expected"),
    [
        ("U8", 0, {"U8": 0}),
        ("U8", (1 << 8) - 1, {"U8": (1 << 8) - 1}),
        ("U16", 0, {"U16": 0}),
        ("U16", (1 << 16) - 1, {"U16": (1 << 16) - 1}),
        ("U32", 0, {"U32": 0}),
        ("U32", (1 << 32) - 1, {"U32": (1 << 32) - 1}),
        ("U64", 0, {"U64": 0}),
        ("U64", U64_MAX, {"U64": U64_MAX}),
        ("Bool", 0, {"Bool": False}),
        ("Bool", 1, {"Bool": True}),
        ("Address", 0, {"Address": "0x" + "0" * 64}),
        ("Address", 1, {"Address": "0x" + "0" * 63 + "1"}),
        ("Address", ADDRESS_MAX, {"Address": f"0x{ADDRESS_MAX:064x}"}),
    ],
)
def test_t1c_abi_input_accepts_exact_primitive_boundaries(
    type_name: str, value: int, expected: dict[str, Any]
) -> None:
    assert injector._abi_input(type_name, value) == expected


@pytest.mark.parametrize(
    ("type_name", "value"),
    [
        ("U8", -1),
        ("U8", 1 << 8),
        ("U16", -1),
        ("U16", 1 << 16),
        ("U32", -1),
        ("U32", 1 << 32),
        ("U64", -1),
        ("U64", 1 << 64),
        ("Bool", -1),
        ("Bool", 2),
        ("Address", -1),
        ("Address", 1 << 256),
    ],
)
def test_t1c_abi_input_rejects_out_of_range_values_without_wrapping(
    type_name: str, value: int
) -> None:
    with pytest.raises(ValueError, match="out of range"):
        injector._abi_input(type_name, value)


@pytest.mark.parametrize("value", [True, False, 1.0, "1", None])
def test_t1c_abi_input_rejects_non_integer_values_even_when_int_like(value: Any) -> None:
    with pytest.raises(TypeError, match="integer"):
        injector._abi_input("U64", value)


@pytest.mark.parametrize("type_name", ["U128", "U256", "Signer", "Object", "", None])
def test_t1c_abi_input_rejects_unsupported_types_instead_of_u64_fallback(
    type_name: Any,
) -> None:
    with pytest.raises(ValueError, match="primitive-only"):
        injector._abi_input(type_name, 1)


def test_t1c_loaded_targets_declare_the_primitive_only_fast_path() -> None:
    """The implemented fast path is primitive-only, not object-ABI multi-hop."""
    assert injector.LOADED_PTB_TARGETS
    assert len({spec["target"] for spec in injector.LOADED_PTB_TARGETS}) == len(
        injector.LOADED_PTB_TARGETS
    )
    supported = {"U8", "U16", "U32", "U64", "Bool", "Address"}
    for spec in injector.LOADED_PTB_TARGETS:
        assert spec["args"], spec["target"]
        assert all(type_name in supported for type_name in spec["args"]), spec


def test_t1c_object_abi_multi_hop_fails_closed_and_emits_no_fallback_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicit negative object-ABI contract; deliberately NOT xfail.

    Object-ABI multi-hop is not implemented by this primitive fast path.  A
    struct argument must raise and must not become a fabricated U64 object seed.
    """
    object_spec = {
        "target": "object_abi_not_implemented",
        "pkg": "0x" + "1" * 64,
        "module": "pool",
        "function": "swap",
        "args": [
            {
                "Struct": {
                    "address": "0x" + "1" * 64,
                    "module": "pool",
                    "name": "Pool",
                    "tys": [],
                }
            }
        ],
    }
    monkeypatch.setattr(injector, "LOADED_PTB_TARGETS", [object_spec])
    with pytest.raises(ValueError, match="primitive-only"):
        injector.generate_multi_hop_ptb_seeds([_witness()])


# ---------------------------------------------------------------------------
# Grounded witness admission: envelope, provenance, checkpoint, SAT and u64.
# ---------------------------------------------------------------------------
def test_t1c_witness_loader_accepts_grounded_sat_and_u64_boundaries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    z3_sat = _witness(witness_u64=[0, U64_MAX])
    cvc5_sat = _witness(
        predicate="CVC5_SAT_IS_SUFFICIENT",
        z3={"status": "UNSAT"},
        cvc5={"status": "SAT"},
        witness_u64=[1],
    )
    path = tmp_path / "solver_witnesses.json"
    _write_json(path, _witness_envelope([z3_sat, cvc5_sat]))
    monkeypatch.setattr(injector, "SOLVER_WITNESSES_SHM", str(path))
    assert injector.load_solver_witnesses() == [z3_sat, cvc5_sat]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"grounded_only": False, "witnesses": [_witness()]},
        {"witnesses": [_witness()]},
        {"grounded_only": True, "witnesses": {}},
        {"grounded_only": True, "witnesses": [None, "historical-counter"]},
    ],
    ids=[
        "null",
        "top-level-list",
        "missing-envelope-fields",
        "grounded-only-false",
        "grounded-only-missing",
        "witnesses-not-list",
        "non-dict-rows",
    ],
)
def test_t1c_witness_loader_rejects_invalid_envelopes(
    payload: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "solver_witnesses.json"
    _write_json(path, payload)
    monkeypatch.setattr(injector, "SOLVER_WITNESSES_SHM", str(path))
    assert injector.load_solver_witnesses() == []


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"grounded": False}, id="not-grounded"),
        pytest.param({"provenance": "UNGROUNDED_GUESS"}, id="wrong-provenance"),
        pytest.param({"target": " "}, id="blank-target"),
        pytest.param({"predicate": ""}, id="blank-predicate"),
        pytest.param({"checkpoint": 0}, id="checkpoint-zero"),
        pytest.param({"checkpoint": -1}, id="checkpoint-negative"),
        pytest.param({"checkpoint": True}, id="checkpoint-bool"),
        pytest.param({"checkpoint": 1.5}, id="checkpoint-float"),
        pytest.param(
            {"z3": {"status": "UNSAT"}, "cvc5": {"status": "UNSAT"}},
            id="no-sat-solver",
        ),
        pytest.param({"z3": "SAT"}, id="malformed-z3-and-cvc5-unsat"),
        pytest.param({"witness_u64": []}, id="empty-witness"),
        pytest.param({"witness_u64": None}, id="missing-witness-values"),
        pytest.param({"witness_u64": [-1]}, id="negative-u64"),
        pytest.param({"witness_u64": [1 << 64]}, id="u64-overflow"),
        pytest.param({"witness_u64": [True]}, id="bool-is-not-u64"),
        pytest.param({"witness_u64": [1.0]}, id="float-is-not-u64"),
        pytest.param({"witness_u64": ["1"]}, id="string-is-not-u64"),
    ],
)
def test_t1c_invalid_witnesses_generate_no_seeds(
    overrides: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _witness(**overrides)
    path = tmp_path / "solver_witnesses.json"
    _write_json(path, _witness_envelope([row]))
    monkeypatch.setattr(injector, "SOLVER_WITNESSES_SHM", str(path))

    assert injector.load_solver_witnesses() == []
    # Direct callers get the same fail-closed behavior: no [2, 14] fallback.
    assert injector.generate_multi_hop_ptb_seeds([row]) == []


def test_t1c_mixed_witness_list_filters_invalid_rows_without_default_values() -> None:
    invalid = _witness(predicate="INVALID", witness_u64=[-1])
    valid = _witness(predicate="VALID", witness_u64=[2, 14])
    seeds = injector.generate_multi_hop_ptb_seeds([invalid, valid])
    assert len(seeds) == len(injector.LOADED_PTB_TARGETS)
    assert {seed["magic_number_pool"]["predicate"] for seed in seeds} == {"VALID"}
    assert all(
        seed["magic_number_pool"]["smt_witness_u64"] == [2, 14] for seed in seeds
    )


def test_t1c_missing_malformed_and_empty_witnesses_are_explicitly_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "solver_witnesses.json"
    monkeypatch.setattr(injector, "SOLVER_WITNESSES_SHM", str(path))
    assert injector.load_solver_witnesses() == []

    path.write_text("{not-json", encoding="utf-8")
    assert injector.load_solver_witnesses() == []
    assert injector.generate_multi_hop_ptb_seeds([]) == []

    result = injector.inject_seeds_into_directories(
        [],
        movy_runs_dir=str(tmp_path / "movy_runs"),
        ipc_seeds_dir=str(tmp_path / "ipc"),
        fuzz_out_dir=str(tmp_path / "fuzz"),
    )
    assert result["total_seeds_generated"] == 0
    assert result["total_files_written"] == 0
    assert result["success"] is True
    assert result["write_error_count"] == 0
    assert _read_json(tmp_path / "movy_runs" / "ptb_seeds_all.json") == []
    assert list((tmp_path / "ipc").glob("ptb_*.json")) == []
    assert not (tmp_path / "fuzz" / "queue").exists()


# ---------------------------------------------------------------------------
# Exact seed schema and call/Input/Result binding for every loaded target.
# ---------------------------------------------------------------------------
def test_t1c_seed_schema_and_exact_call_binding_for_every_loaded_target() -> None:
    values = [2, 14, 255]
    witness = _witness(witness_u64=values)
    seeds = injector.generate_multi_hop_ptb_seeds([witness])
    assert len(seeds) == len(injector.LOADED_PTB_TARGETS)
    # Same input, same order, IDs, values and counts.
    assert injector.generate_multi_hop_ptb_seeds([copy.deepcopy(witness)]) == seeds

    required_keys = {
        "seed_id",
        "target",
        "triplet",
        "defect_class",
        "sequence",
        "outcome",
        "magic_number_pool",
        "flash",
        "display",
    }
    for index, (spec, seed) in enumerate(zip(injector.LOADED_PTB_TARGETS, seeds), 1):
        assert set(seed) == required_keys
        assert seed["seed_id"] == f"ptb_{spec['target']}_{index}"
        assert seed["target"] == spec["target"]
        assert seed["triplet"] == "ABI_TYPED_x_SMT_x_PTB"
        assert seed["defect_class"] == "SMT_WITNESS_x_ABI_TYPED"
        assert seed["flash"] is None
        assert seed["outcome"] == {
            "events_verdict": "Ok",
            "events": [],
            "allowed_success": True,
            "findings": ["SMT_WITNESS_PRICE_CONF_BOUND"],
        }
        assert seed["magic_number_pool"] == {
            "smt_witness_u64": values,
            "predicate": "PRICE_CONF_BOUND",
            "generator": "inject_kuzu_neo4j_smt_seeds_v3_abi_typed",
        }

        sequence = seed["sequence"]
        assert set(sequence) == {"inputs", "commands"}
        assert sequence["inputs"] == [
            _expected_witness_input(type_name, values[i % len(values)])
            for i, type_name in enumerate(spec["args"])
        ]
        expected_commands = [
            {
                "Call": {
                    "module_id": injector.DEADBEEF_PKG,
                    "module_name": "context",
                    "function": "create_context",
                    "type_arguments": [],
                    "arguments": [],
                }
            },
            {
                "Call": {
                    "module_id": spec["pkg"],
                    "module_name": spec["module"],
                    "function": spec["function"],
                    "type_arguments": [],
                    "arguments": [
                        {"Input": input_index}
                        for input_index in range(len(spec["args"]))
                    ],
                }
            },
            {
                "Call": {
                    "module_id": injector.DEADBEEF_PKG,
                    "module_name": "context",
                    "function": "destroy_context",
                    "type_arguments": [],
                    "arguments": [{"Result": 0}],
                }
            },
        ]
        assert sequence["commands"] == expected_commands
        # Every emitted input remains JSON-schema representable and primitive.
        assert json.loads(json.dumps(seed)) == seed


def test_t1c_generation_projects_u64_boundary_explicitly_without_dropping_targets() -> None:
    seeds = injector.generate_multi_hop_ptb_seeds([_witness(witness_u64=[U64_MAX])])
    assert len(seeds) == len(injector.LOADED_PTB_TARGETS)
    for spec, seed in zip(injector.LOADED_PTB_TARGETS, seeds):
        assert seed["sequence"]["inputs"] == [
            _expected_witness_input(type_name, U64_MAX) for type_name in spec["args"]
        ]


# ---------------------------------------------------------------------------
# Real filesystem injection/readback, isolated to tmp_path; explicit errors.
# ---------------------------------------------------------------------------
def test_t1c_injection_queue_corpus_ipc_fuzz_readback_is_deterministic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeds = injector.generate_multi_hop_ptb_seeds([_witness()])
    movy_runs = tmp_path / "movy_runs"
    ipc = tmp_path / "ipc_seeds"
    fuzz = tmp_path / "fuzz_out"
    unused_defaults = [
        tmp_path / "must_not_use_default_runs",
        tmp_path / "must_not_use_default_ipc",
        tmp_path / "must_not_use_env_fuzz",
    ]
    monkeypatch.setattr(injector, "MOVY_RUNS_DIR", str(unused_defaults[0]))
    monkeypatch.setattr(injector, "IPC_SEEDS_DIR", str(unused_defaults[1]))
    monkeypatch.setenv("SHADOW_MOVY_FUZZ_OUT_DIR", str(unused_defaults[2]))

    kwargs = {
        "movy_runs_dir": str(movy_runs),
        "ipc_seeds_dir": str(ipc),
        "fuzz_out_dir": str(fuzz),
    }
    result = injector.inject_seeds_into_directories(seeds, **kwargs)
    assert result["success"] is True
    assert result["write_error_count"] == 0
    assert result["write_errors"] == []
    assert result["total_seeds_generated"] == len(seeds)
    assert result["total_files_written"] == 2 * len(seeds)
    assert sum(result["injected_by_target"].values()) == 2 * len(seeds)
    assert result["fuzz_out_dir"] == str(fuzz)

    expected_seed_names = sorted(f"{seed['seed_id']}.json" for seed in seeds)
    for spec in injector.LOADED_PTB_TARGETS:
        target = spec["target"]
        seed = next(item for item in seeds if item["target"] == target)
        assert result["injected_by_target"][target] == 2
        for lane in ("queue", "corpus"):
            directory = movy_runs / target / "output_latest" / lane
            assert sorted(path.name for path in directory.glob("*.json")) == [
                f"{seed['seed_id']}.json"
            ]
            assert _read_json(directory / f"{seed['seed_id']}.json") == seed
        assert _read_json(movy_runs / target / "ptb_seeds.json") == [seed]
        assert _read_json(ipc / f"ptb_seeds_{target}.json") == [seed]

    assert sorted(path.name for path in ipc.glob("ptb_*.json")) == sorted(
        [f"{seed['seed_id']}.json" for seed in seeds]
        + [f"ptb_seeds_{spec['target']}.json" for spec in injector.LOADED_PTB_TARGETS]
    )
    assert sorted(path.name for path in (fuzz / "queue").glob("*.json")) == expected_seed_names
    for seed in seeds:
        filename = f"{seed['seed_id']}.json"
        assert _read_json(ipc / filename) == seed
        assert _read_json(fuzz / "queue" / filename) == seed
    assert _read_json(movy_runs / "ptb_seeds_all.json") == seeds
    assert len(result["ptb_files_created"]) == len(injector.LOADED_PTB_TARGETS) + 1

    # Re-injection overwrites the same deterministic files: no count/name drift.
    before = {
        str(path.relative_to(tmp_path)): path.read_bytes()
        for path in tmp_path.rglob("*.json")
    }
    repeated = injector.inject_seeds_into_directories(seeds, **kwargs)
    after = {
        str(path.relative_to(tmp_path)): path.read_bytes()
        for path in tmp_path.rglob("*.json")
    }
    assert repeated["total_files_written"] == result["total_files_written"]
    assert repeated["injected_by_target"] == result["injected_by_target"]
    assert after == before
    assert all(not path.exists() for path in unused_defaults)
    for path in (movy_runs, ipc, fuzz):
        assert path.resolve().is_relative_to(tmp_path.resolve())


def test_t1c_injection_write_failure_is_reported_not_silent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    seed = injector.generate_multi_hop_ptb_seeds([_witness()])[0]
    blocked_runs = tmp_path / "movy_runs_is_a_file"
    blocked_runs.write_text("blocks directory creation", encoding="utf-8")

    result = injector.inject_seeds_into_directories(
        [seed],
        movy_runs_dir=str(blocked_runs),
        ipc_seeds_dir=str(tmp_path / "ipc"),
        fuzz_out_dir=str(tmp_path / "fuzz"),
    )
    assert result["success"] is False
    assert result["total_files_written"] == 0
    assert result["write_error_count"] >= 4  # queue, corpus, target PTB, global PTB
    assert result["write_errors"]
    assert all(entry["error"] and entry["path"] for entry in result["write_errors"])
    assert result["ptb_files_created"] == []
    assert "Error writing" in capsys.readouterr().out


def test_t1c_fuzz_output_accepts_the_real_vm_output_latest_contract() -> None:
    root = Path("/srv/shadow/prod/movy_runs/cetus_clmm/output_latest")
    candidate = root / "queue" / "seed.json"
    assert injector._resolve_fuzz_output_path(
        candidate, allowed_root=root
    ) == candidate.resolve(strict=False)


@pytest.mark.parametrize(
    "candidate",
    ["/etc/shadow-movy-seed.json", "/srv/shadow-movy-seed.json"],
)
def test_t1c_fuzz_output_rejects_etc_and_srv_outside_allowed_root(
    candidate: str, tmp_path: Path
) -> None:
    allowed_root = tmp_path / "canonical_fuzz_output"
    with pytest.raises(ValueError, match="outside allowed root"):
        injector._resolve_fuzz_output_path(candidate, allowed_root=allowed_root)
    assert not allowed_root.exists()


def test_t1c_fuzz_output_uses_canonical_env_root_when_argument_is_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seed = injector.generate_multi_hop_ptb_seeds([_witness()])[0]
    fuzz = tmp_path / "env_canonical_fuzz"
    monkeypatch.setenv("SHADOW_MOVY_FUZZ_OUT_DIR", str(fuzz))

    result = injector.inject_seeds_into_directories(
        [seed],
        movy_runs_dir=str(tmp_path / "movy_runs"),
        ipc_seeds_dir=str(tmp_path / "ipc"),
    )

    assert result["success"] is True
    assert result["fuzz_out_dir"] == str(fuzz.resolve())
    assert _read_json(fuzz / "queue" / f"{seed['seed_id']}.json") == seed


def test_t1c_fuzz_output_symlink_escape_fails_before_any_write(
    tmp_path: Path,
) -> None:
    seed = injector.generate_multi_hop_ptb_seeds([_witness()])[0]
    fuzz = tmp_path / "fuzz"
    outside = tmp_path / "outside"
    runs = tmp_path / "movy_runs"
    ipc = tmp_path / "ipc"
    fuzz.mkdir()
    outside.mkdir()
    try:
        (fuzz / "queue").symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlinks are unavailable on this host: {exc}")

    with pytest.raises(ValueError, match="outside allowed root"):
        injector.inject_seeds_into_directories(
            [seed],
            movy_runs_dir=str(runs),
            ipc_seeds_dir=str(ipc),
            fuzz_out_dir=str(fuzz),
        )

    assert list(outside.iterdir()) == []
    assert not runs.exists()
    assert not ipc.exists()
