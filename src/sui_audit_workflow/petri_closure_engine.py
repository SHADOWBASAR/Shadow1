#!/usr/bin/env python3
"""PKG163 Algebra-A: production Petri QF_LIA and P-invariant closure.

The encoding follows the executable contract in
tests/test_pkg162_petri_closure_contract.py. It counts object instances,
checks capabilities by presence (never consumption), and returns concrete,
step-indexed firing sequences. A solution is an E1 candidate only: object
identity, economic value semantics and execution evidence remain downstream
gates. Queue publication is additive and idempotent into the existing IPC
validation bus; no chain transaction or service activation is performed.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

try:
    import z3 as _z3
except ImportError:  # pragma: no cover - runtime dependent
    _z3 = None

Z3_AVAILABLE = _z3 is not None
REQUIRED_FN_FIELDS = (
    "name", "entry_public", "effects", "required_caps", "hot_potato_types",
)
QUEUE_RESULT_TABLE = "ipc_petri_closure_results"


def _strict_int(value: Any, name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError("bad_" + name)
    return int(value)


def _validate_fn(fn: Any) -> None:
    if not isinstance(fn, dict):
        raise ValueError("fn_not_dict")
    for field in REQUIRED_FN_FIELDS:
        if field not in fn:
            raise ValueError("missing_field:" + field)
    if not isinstance(fn["name"], str) or not fn["name"]:
        raise ValueError("bad_name")
    if not isinstance(fn["entry_public"], bool):
        raise ValueError("bad_entry_public")
    if not isinstance(fn["effects"], list):
        raise ValueError("bad_effects")
    for effect in fn["effects"]:
        if not isinstance(effect, dict) or set(effect) != {"type", "delta"}:
            raise ValueError("bad_effect_schema")
        if not isinstance(effect["type"], str) or not effect["type"]:
            raise ValueError("bad_effect_type")
        _strict_int(effect["delta"], "effect_delta", minimum=-(2**63))
        if effect["delta"] == 0:
            raise ValueError("bad_effect_delta")
    if not isinstance(fn["required_caps"], list) or not all(
        isinstance(cap, str) and cap for cap in fn["required_caps"]
    ):
        raise ValueError("bad_required_caps")
    if not isinstance(fn["hot_potato_types"], list) or not all(
        isinstance(hot, str) and hot for hot in fn["hot_potato_types"]
    ):
        raise ValueError("bad_hot_potato_types")


def validate_functions(functions: Any) -> None:
    if not isinstance(functions, list) or not functions:
        raise ValueError("bad_fns")
    for fn in functions:
        _validate_fn(fn)
    names = [fn["name"] for fn in functions]
    if len(set(names)) != len(names):
        raise ValueError("duplicate_fn_name")


def _pre_post_multisets(fn: Mapping[str, Any]) -> tuple[dict[str, int], dict[str, int]]:
    pre: dict[str, int] = {}
    post: dict[str, int] = {}
    for effect in fn["effects"]:
        if effect["delta"] < 0:
            pre[effect["type"]] = pre.get(effect["type"], 0) - int(effect["delta"])
        else:
            post[effect["type"]] = post.get(effect["type"], 0) + int(effect["delta"])
    return pre, post


def _initial_marking(initial_marking: Optional[Mapping[str, Any]]) -> dict[str, int]:
    if initial_marking is not None and not isinstance(initial_marking, Mapping):
        raise ValueError("bad_initial_marking")
    marking: dict[str, int] = {}
    for key, value in (initial_marking or {}).items():
        if not isinstance(key, str) or not key:
            raise ValueError("bad_initial_marking")
        marking[key] = _strict_int(value, "initial_marking")
    return marking


def fire_sequence(
    functions: list[dict[str, Any]],
    sequence: Sequence[str],
    initial_marking: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Replay each concrete firing against the current marking, fail-closed."""
    validate_functions(functions)
    if isinstance(sequence, (str, bytes)) or not isinstance(sequence, Sequence):
        raise ValueError("bad_sequence")
    by_name = {fn["name"]: fn for fn in functions}
    marking = _initial_marking(initial_marking)
    trace: list[str] = []
    for name in sequence:
        if name not in by_name:
            raise ValueError("unknown_fn:" + str(name))
        fn = by_name[name]
        if not fn["entry_public"]:
            return {"firable": False, "marking": marking, "trace": trace}
        pre, post = _pre_post_multisets(fn)
        enabled = all(marking.get(place, 0) >= count for place, count in pre.items())
        enabled = enabled and all(marking.get(cap, 0) >= 1 for cap in fn["required_caps"])
        if not enabled:
            return {"firable": False, "marking": marking, "trace": trace}
        for place, count in pre.items():
            marking[place] = marking.get(place, 0) - count
        for place, count in post.items():
            marking[place] = marking.get(place, 0) + count
        trace.append(name)
    return {"firable": True, "marking": marking, "trace": trace}


def _zsum(values: Sequence[Any]) -> Any:
    return _z3.Sum(values) if values else _z3.IntVal(0)


def z3_qflia_attack_sequence(
    fns: list[dict[str, Any]],
    target_type: str,
    initial_marking: Optional[Mapping[str, Any]] = None,
    *,
    steps: int = 4,
    timeout_ms: int = 2000,
    target_min: int = 1,
    max_firings: Optional[int] = None,
    require_hot_potato_closed: bool = True,
    blocked_firing_vectors: Optional[Sequence[Sequence[int]]] = None,
    max_firings_per_transition: Optional[int] = None,
) -> dict[str, Any]:
    """Solve the contract's step-indexed QF_LIA encoding with real Z3.

    ``blocked_firing_vectors`` (PKG165-T5) optionally lists per-transition
    firing-count vectors that must NOT be repeated, so bounded solution
    enumeration can ask for a genuinely distinct attack path; it never
    weakens any other constraint. Each vector entry is the total firing
    count of ``usable[index]`` (int >= 0, length == len(usable)).
    """
    validate_functions(fns)
    if not isinstance(target_type, str) or not target_type:
        raise ValueError("bad_target_type")
    _strict_int(steps, "steps", minimum=1)
    if steps > 50:
        raise ValueError("bad_steps")
    _strict_int(timeout_ms, "timeout_ms", minimum=1)
    _strict_int(target_min, "target_min", minimum=1)
    if max_firings is not None:
        _strict_int(max_firings, "max_firings", minimum=1)
    if max_firings_per_transition is not None:
        _strict_int(max_firings_per_transition, "max_firings_per_transition", minimum=1)
    if not isinstance(require_hot_potato_closed, bool):
        raise ValueError("bad_require_hot_potato_closed")
    init = _initial_marking(initial_marking)
    if not Z3_AVAILABLE:
        raise RuntimeError("z3_unavailable_fail_closed")

    usable = [fn for fn in fns if fn["entry_public"]]
    blocked_vectors: list[list[int]] = []
    if blocked_firing_vectors is not None:
        if isinstance(blocked_firing_vectors, (str, bytes)) or not isinstance(
            blocked_firing_vectors, Sequence
        ):
            raise ValueError("bad_blocked_firing_vectors")
        for vector in blocked_firing_vectors:
            if isinstance(vector, (str, bytes)) or not isinstance(vector, Sequence):
                raise ValueError("bad_blocked_firing_vector")
            if len(vector) != len(usable):
                raise ValueError("blocked_firing_vector_length_mismatch")
            counts: list[int] = []
            for value in vector:
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError("bad_blocked_firing_count")
                counts.append(int(value))
            blocked_vectors.append(counts)
    pre_post = {fn["name"]: _pre_post_multisets(fn) for fn in usable}
    hot = {hot for fn in fns for hot in fn["hot_potato_types"]}
    places = {target_type} | set(init) | hot
    for fn in usable:
        pre, post = pre_post[fn["name"]]
        places |= set(pre) | set(post) | set(fn["required_caps"])

    solver = _z3.Solver()
    solver.set("timeout", timeout_ms)
    x: dict[tuple[int, int], Any] = {}
    for step in range(steps):
        for index, _fn in enumerate(usable):
            var = _z3.Int("x_(%d,%d)" % (index, step))
            x[(index, step)] = var
            solver.add(var >= 0, var <= 1)
        solver.add(_zsum([x[(index, step)] for index in range(len(usable))]) <= 1)

    markings: dict[tuple[str, int], Any] = {}
    for place in sorted(places):
        for step in range(steps + 1):
            var = _z3.Int("m_(%s,%d)" % (place, step))
            markings[(place, step)] = var
            solver.add(var >= 0)
        solver.add(markings[(place, 0)] == init.get(place, 0))

    for step in range(steps):
        for place in sorted(places):
            solver.add(
                markings[(place, step + 1)]
                == markings[(place, step)]
                + _zsum([
                    x[(index, step)]
                    * (
                        pre_post[fn["name"]][1].get(place, 0)
                        - pre_post[fn["name"]][0].get(place, 0)
                    )
                    for index, fn in enumerate(usable)
                ])
            )
        for index, fn in enumerate(usable):
            pre, _post = pre_post[fn["name"]]
            for place, count in pre.items():
                solver.add(_z3.Implies(x[(index, step)] == 1, markings[(place, step)] >= count))
            for cap in fn["required_caps"]:
                solver.add(_z3.Implies(x[(index, step)] == 1, markings[(cap, step)] >= 1))

    solver.add(_zsum(list(x.values())) >= 1)
    if max_firings is not None:
        solver.add(_zsum(list(x.values())) <= max_firings)
    # PKG165 CodeRabbit major 2: max_u is a PER-TRANSITION firing cap (the
    # reference attack_paths_v3 semantics), not merely a total budget: a
    # single transition firing more than the cap must be UNSAT even when
    # the TOTAL firings stay within max_firings.
    if max_firings_per_transition is not None:
        for index in range(len(usable)):
            solver.add(
                _zsum([x[(index, step)] for step in range(steps)])
                <= int(max_firings_per_transition)
            )
    for vector in blocked_vectors:
        # PKG165-T5: block exactly this per-transition firing-count vector;
        # at least one transition count must differ (OR of disequalities).
        if len(usable) == 0:
            continue
        solver.add(_z3.Or([
            _zsum([x[(index, step)] for step in range(steps)]) != int(vector[index])
            for index in range(len(usable))
        ]))
    solver.add(markings[(target_type, steps)] >= target_min)
    if require_hot_potato_closed:
        for hot_type in sorted(hot):
            solver.add(markings[(hot_type, steps)] == 0)

    outcome = solver.check()
    if outcome == _z3.sat:
        model = solver.model()
        sequence: list[str] = []
        for step in range(steps):
            for index, fn in enumerate(usable):
                if model.eval(x[(index, step)], model_completion=True).as_long() == 1:
                    sequence.append(fn["name"])
        final = {
            place: model.eval(markings[(place, steps)], model_completion=True).as_long()
            for place in sorted(places)
        }
        replay = fire_sequence(fns, sequence, init)
        replay_final = {place: replay["marking"].get(place, 0) for place in places}
        if not replay["firable"] or replay_final != final:
            raise RuntimeError("z3_model_replay_mismatch_fail_closed")
        if final.get(target_type, 0) < target_min:
            raise RuntimeError("z3_model_target_mismatch_fail_closed")
        if require_hot_potato_closed and any(final.get(hot_type, 0) != 0 for hot_type in hot):
            raise RuntimeError("z3_model_hot_potato_mismatch_fail_closed")
        return {
            "verdict": "SOLUTION_FOUND",
            "sequence": sequence,
            "final_marking": final,
            "steps": steps,
            "solver": "z3_qf_lia",
            "replay_verified": True,
        }
    if outcome == _z3.unsat:
        return {
            "verdict": "BOUNDED_NO_SOLUTION",
            "steps": steps,
            "paths": [],
            "solver": "z3_qf_lia",
        }
    return {
        "verdict": "UNKNOWN_TIMEOUT_OR_BUDGET",
        "steps": steps,
        "solver": "z3_qf_lia",
        "reason": str(solver.reason_unknown()),
    }


def attack_paths_v3(
    fns: list[dict[str, Any]],
    target_type: str,
    initial_marking: Optional[Mapping[str, Any]] = None,
    *,
    max_u: Optional[int] = None,
    steps: Optional[int] = None,
    timeout_ms: int = 2000,
    target_min: int = 1,
    max_firings: Optional[int] = None,
    limit: int = 3,
    require_hot_potato_closed: bool = True,
) -> dict[str, Any]:
    """PKG165-T5: complete bounded Petri v3 attack-path search (production).

    Closes the Astra-Finalreview counterexample (initial X=1; A: X->Y;
    B: X->X+Z; C: Y+Z->T): the deliberately simple greedy first-fit
    reference in the contract test file may report BOUNDED_NO_SOLUTION for
    a firable sequence ({B:1, A:1, C:1} reaches T=1) because a wrong firing
    ORDER (A before B) consumes the only X. This production search uses the
    COMPLETE step-indexed Z3 QF_LIA encoding instead -- every ordering
    within the bound is explored, never a greedy commitment -- so the
    counterexample correctly yields SOLUTION_FOUND with a concrete,
    replay-verified sequence.

    ``max_u`` bounds the firing count PER usable public transition (the
    reference semantics); ``steps``/``max_firings`` keep their solver
    meanings. Up to ``limit`` distinct firing-count vectors are enumerated
    via solver blocking; each path carries {calls, net_target,
    total_calls, sequence, replay_verified}. Verdicts stay bound-relative
    and honest: SOLUTION_FOUND / BOUNDED_NO_SOLUTION (proven within the
    bound) / UNKNOWN_TIMEOUT_OR_BUDGET (never NO_SOLUTION on budget
    exhaustion). No reward, pull or evidence is ever fabricated here.
    """
    validate_functions(fns)
    if not isinstance(target_type, str) or not target_type:
        raise ValueError("bad_target_type")
    if max_u is not None:
        _strict_int(max_u, "max_u", minimum=1)
    if steps is not None:
        _strict_int(steps, "steps", minimum=1)
        if steps > 50:
            raise ValueError("bad_steps")
    _strict_int(timeout_ms, "timeout_ms", minimum=1)
    _strict_int(target_min, "target_min", minimum=1)
    if max_firings is not None:
        _strict_int(max_firings, "max_firings", minimum=1)
    _strict_int(limit, "limit", minimum=1)
    if limit > 64:
        raise ValueError("bad_limit")
    if not isinstance(require_hot_potato_closed, bool):
        raise ValueError("bad_require_hot_potato_closed")
    if not Z3_AVAILABLE:
        raise RuntimeError("z3_unavailable_fail_closed")

    usable = [fn for fn in fns if fn["entry_public"]]
    effective_max_firings = max_firings
    if max_u is not None:
        per_transition_total = max_u * len(usable)
        effective_max_firings = (
            min(effective_max_firings, per_transition_total)
            if effective_max_firings is not None
            else per_transition_total
        )
    effective_steps = steps
    if effective_steps is None:
        if effective_max_firings is not None:
            effective_steps = min(effective_max_firings, 50)
        else:
            effective_steps = 4

    def _vector_of(sequence: Sequence[str]) -> list[int]:
        counts = [0] * len(usable)
        by_name = {fn["name"]: index for index, fn in enumerate(usable)}
        for name in sequence:
            counts[by_name[name]] += 1
        return counts

    blocked: list[list[int]] = []
    paths: list[dict[str, Any]] = []
    first: Optional[dict[str, Any]] = None
    enumeration_status = "complete"
    while True:
        result = z3_qflia_attack_sequence(
            fns,
            target_type,
            initial_marking,
            steps=effective_steps,
            timeout_ms=timeout_ms,
            target_min=target_min,
            max_firings=effective_max_firings,
            require_hot_potato_closed=require_hot_potato_closed,
            blocked_firing_vectors=blocked or None,
            max_firings_per_transition=max_u,
        )
        if first is None:
            first = result
        if result["verdict"] != "SOLUTION_FOUND":
            if blocked and result["verdict"] == "UNKNOWN_TIMEOUT_OR_BUDGET":
                enumeration_status = "budget_exhausted"
            break
        calls: dict[str, int] = {}
        for name in result["sequence"]:
            calls[name] = calls.get(name, 0) + 1
        net_target = int(result["final_marking"].get(target_type, 0))
        paths.append({
            "calls": calls,
            "net_target": net_target,
            "total_calls": int(len(result["sequence"])),
            "sequence": list(result["sequence"]),
            "replay_verified": bool(result.get("replay_verified", False)),
        })
        blocked.append(_vector_of(result["sequence"]))
        if len(paths) >= limit:
            enumeration_status = "limit_reached"
            break

    assert first is not None
    paths.sort(key=lambda item: (item["total_calls"], tuple(sorted(item["calls"]))))
    return {
        "verdict": first["verdict"],
        "paths": paths,
        "sequence": first.get("sequence", []),
        "final_marking": first.get("final_marking"),
        "steps": first["steps"],
        "solver": first["solver"],
        "replay_verified": bool(first.get("replay_verified", False)),
        "bound": {
            "max_u": int(max_u) if max_u is not None else None,
            "max_firings": int(effective_max_firings) if effective_max_firings is not None else None,
            "steps": int(effective_steps),
        },
        "paths_found": len(paths),
        "enumeration_status": enumeration_status,
        "reason": first.get("reason"),
    }


def _extra_columns(extra_columns: Any) -> list[dict[str, Any]]:
    columns: list[dict[str, Any]] = []
    for column in extra_columns or ():
        if not isinstance(column, dict) or not isinstance(column.get("name"), str) or not column["name"]:
            raise ValueError("bad_extra_column")
        if not isinstance(column.get("effects"), list) or not column["effects"]:
            raise ValueError("bad_extra_column_effects")
        for effect in column["effects"]:
            if not isinstance(effect, dict) or set(effect) != {"type", "delta"}:
                raise ValueError("bad_extra_column_effect_schema")
            if not isinstance(effect["type"], str) or not effect["type"]:
                raise ValueError("bad_extra_column_effect_type")
            _strict_int(effect["delta"], "extra_column_effect_delta", minimum=-(2**63))
            if effect["delta"] == 0:
                raise ValueError("bad_extra_column_effect_delta")
        columns.append({"name": column["name"], "effects": column["effects"]})
    return columns


def p_invariant_analysis(
    fns: list[dict[str, Any]],
    extra_columns: Any = (),
    *,
    max_types: int = 6,
    max_weight: int = 2,
) -> dict[str, Any]:
    """Bounded exact search for y >= 0, y != 0 with y^T C <= 0."""
    validate_functions(fns)
    _strict_int(max_types, "max_types", minimum=1)
    _strict_int(max_weight, "max_weight", minimum=1)
    columns = [{"name": fn["name"], "effects": fn["effects"]} for fn in fns]
    columns.extend(_extra_columns(extra_columns))
    types = sorted({effect["type"] for column in columns for effect in column["effects"]})
    if not types:
        raise ValueError("bad_invariant_columns")
    if len(types) > max_types:
        return {
            "verdict": "UNKNOWN_INVARIANT_BOUND_EXCEEDED",
            "complete": False,
            "invariants": [],
            "type_count": len(types),
            "max_types": max_types,
            "max_weight": max_weight,
        }
    results: list[dict[str, int]] = []
    type_index = {name: index for index, name in enumerate(types)}
    searched = 0
    for weights in itertools.product(range(max_weight + 1), repeat=len(types)):
        if sum(weights) == 0:
            continue
        searched += 1
        if all(
            sum(weights[type_index[effect["type"]]] * effect["delta"] for effect in column["effects"]) <= 0
            for column in columns
        ):
            results.append({types[index]: weight for index, weight in enumerate(weights) if weight})
    return {
        "verdict": "BOUNDED_SEARCH_COMPLETE",
        "complete": True,
        "invariants": results,
        "searched": searched,
        "type_count": len(types),
        "max_types": max_types,
        "max_weight": max_weight,
    }


def p_invariants_le(
    fns: list[dict[str, Any]],
    extra_columns: Any = (),
    max_types: int = 6,
    max_weight: int = 2,
) -> list[dict[str, int]]:
    """Compatibility form of the executable PKG162 reference contract."""
    return p_invariant_analysis(
        fns, extra_columns, max_types=max_types, max_weight=max_weight
    )["invariants"]


def _qualified_type(name: Any, field: str) -> str:
    if not isinstance(name, str) or not name or "::" not in name or not name.split("::", 1)[0]:
        raise ValueError(field + "_must_be_package_qualified")
    return name


def analyze_signature_set(signature_set: Mapping[str, Any]) -> dict[str, Any]:
    """Analyze one digest/checkpoint-bound signature set without inventing inputs."""
    if not isinstance(signature_set, Mapping):
        raise ValueError("bad_signature_set")
    required = (
        "signature_id", "package_digest", "checkpoint", "target_protocol",
        "target_module", "target_function", "target_type", "functions",
    )
    for field in required:
        if field not in signature_set:
            raise ValueError("missing_signature_field:" + field)
    for field in ("signature_id", "package_digest", "target_protocol", "target_module", "target_function"):
        if not isinstance(signature_set[field], str) or not signature_set[field].strip():
            raise ValueError("bad_" + field)
    _strict_int(signature_set["checkpoint"], "checkpoint", minimum=1)
    functions = signature_set["functions"]
    validate_functions(functions)
    target_type = _qualified_type(signature_set["target_type"], "target_type")
    for fn in functions:
        for effect in fn["effects"]:
            _qualified_type(effect["type"], "effect_type")
        for cap in fn["required_caps"]:
            _qualified_type(cap, "required_cap")
        for hot in fn["hot_potato_types"]:
            _qualified_type(hot, "hot_potato_type")
    initial = _initial_marking(signature_set.get("initial_marking"))
    for place in initial:
        _qualified_type(place, "initial_marking_type")
    for column in _extra_columns(signature_set.get("extra_columns", ())):
        for effect in column["effects"]:
            _qualified_type(effect["type"], "extra_column_effect_type")

    # PKG165-T5: the production attack-path search (complete step-indexed
    # Z3 QF_LIA, never greedy) is the live solver entry for every queued
    # signature set; it fixes the attack_paths_v3 counterexample and is
    # called live via the daemon/bridge Petri queue step.
    solver = attack_paths_v3(
        functions,
        target_type,
        initial,
        max_u=signature_set.get("max_u"),
        steps=signature_set.get("steps"),
        timeout_ms=signature_set.get("timeout_ms", 2000),
        target_min=signature_set.get("target_min", 1),
        max_firings=signature_set.get("max_firings"),
        limit=signature_set.get("attack_path_limit", 3),
        require_hot_potato_closed=signature_set.get("require_hot_potato_closed", True),
    )
    invariants = p_invariant_analysis(
        functions,
        signature_set.get("extra_columns", ()),
        max_types=signature_set.get("invariant_max_types", 6),
        max_weight=signature_set.get("invariant_max_weight", 2),
    )
    verdict = solver["verdict"]
    next_decision = {
        "SOLUTION_FOUND": "RUN_CANONICAL_PTB_VERIFIER",
        "BOUNDED_NO_SOLUTION": "NO_QUEUE_CANDIDATE_WITHIN_BOUND",
        "UNKNOWN_TIMEOUT_OR_BUDGET": "RECONCILE_SOLVER_BUDGET_NO_QUEUE_CANDIDATE",
    }[verdict]
    return {
        "schema_version": "pkg163-petri-closure-e1-v1",
        "signature_id": signature_set["signature_id"],
        "package_digest": signature_set["package_digest"],
        "checkpoint": int(signature_set["checkpoint"]),
        "target_protocol": signature_set["target_protocol"],
        "target_module": signature_set["target_module"],
        "target_function": signature_set["target_function"],
        "target_type": target_type,
        "verdict": verdict,
        "sequence": solver.get("sequence", []),
        "final_marking": solver.get("final_marking"),
        "steps": solver["steps"],
        "solver": solver["solver"],
        "replay_verified": solver.get("replay_verified", False),
        "attack_paths": solver.get("paths", []),
        "attack_paths_bound": solver.get("bound"),
        "attack_paths_enumeration": solver.get("enumeration_status"),
        "p_invariants": invariants,
        "hot_potato_semantics": "BALANCE_PASS_ONLY_OBJECT_IDENTITY_UNPROVEN",
        "object_identity_proven": False,
        "economic_value_semantics": "downstream_replay_gate_only",
        "evidence_tier": "E1",
        "next_decision": next_decision,
        "mainnet_tx_count": 0,
    }


def load_petri_closure_document(path: Path | str) -> dict[str, Any]:
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict):
        raise ValueError("petri closure input must be a JSON object")
    if document.get("schema_version") != "pkg163-petri-closure-input-v1":
        raise ValueError("unsupported_petri_closure_schema")
    sets = document.get("signature_sets")
    if not isinstance(sets, list) or not sets:
        raise ValueError("signature_sets_must_be_non_empty")
    return document


def _job_id(analysis: Mapping[str, Any]) -> str:
    identity = json.dumps(
        {
            "signature_id": analysis["signature_id"],
            "package_digest": analysis["package_digest"],
            "checkpoint": analysis["checkpoint"],
            "target_type": analysis["target_type"],
            "sequence": analysis["sequence"],
            "final_marking": analysis["final_marking"],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return "PETRI-" + hashlib.sha256(identity).hexdigest()[:24]


def publish_petri_closure_document(
    document: Mapping[str, Any],
    bus_path: Path | str,
    *,
    source: str,
) -> dict[str, Any]:
    """Analyze all sets, then atomically publish E1 candidates and payloads."""
    if not isinstance(document, Mapping) or document.get("schema_version") != "pkg163-petri-closure-input-v1":
        raise ValueError("unsupported_petri_closure_schema")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("bad_source")
    sets = document.get("signature_sets")
    if not isinstance(sets, list) or not sets:
        raise ValueError("signature_sets_must_be_non_empty")
    analyses = [analyze_signature_set(item) for item in sets]
    candidates = [item for item in analyses if item["verdict"] == "SOLUTION_FOUND"]
    result: dict[str, Any] = {
        "status": "SOLUTIONS_READY" if candidates else "NO_QUEUE_CANDIDATE",
        "source": source,
        "analyzed": len(analyses),
        "candidate_count": len(candidates),
        "enqueued": 0,
        "deduped": 0,
        "job_ids": [],
        "analyses": analyses,
        "evidence_tier": "E1",
        "productive_activation": False,
        "mainnet_tx_count": 0,
    }
    if not candidates:
        return result

    bus = Path(bus_path)
    if not bus.is_file():
        raise FileNotFoundError("ipc validation bus is required; refusing to synthesize one")
    now_ms = int(time.time() * 1000)
    connection = sqlite3.connect(str(bus), timeout=20.0)
    try:
        connection.execute("PRAGMA busy_timeout=20000")
        columns = {
            str(row[1]) for row in connection.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()
        }
        required = {"job_id", "primary_tool", "status", "evidence_tier"}
        if not required.issubset(columns):
            raise ValueError("ipc_validation_queue lacks the Petri producer contract")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS ipc_petri_closure_results (
                job_id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                package_digest TEXT NOT NULL,
                checkpoint INTEGER NOT NULL,
                verdict TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at_ms INTEGER NOT NULL
            )"""
        )
        for analysis in candidates:
            job_id = _job_id(analysis)
            payload = json.dumps(analysis, sort_keys=True, separators=(",", ":"), allow_nan=False)
            values: dict[str, Any] = {
                "job_id": job_id,
                "property_id": "PETRI_QFLIA_P_INVARIANT_E1",
                "target_protocol": analysis["target_protocol"],
                "target_module": analysis["target_module"],
                "target_function": analysis["target_function"],
                "package_digest": analysis["package_digest"],
                "checkpoint": analysis["checkpoint"],
                "primary_tool": "Triple-SMT",
                "primary_family": "smt",
                "secondary_tool": "Petri-P-Invariants",
                "secondary_family": "static_algebra",
                "status": "PENDING",
                "evidence_tier": "E1",
                "bayes_confidence": 0.0,
                "created_at_ms": now_ms,
                "updated_at_ms": now_ms,
                "payload": payload,
            }
            insert_columns = [name for name in values if name in columns]
            placeholders = ",".join("?" for _ in insert_columns)
            cursor = connection.execute(
                "INSERT OR IGNORE INTO ipc_validation_queue ("
                + ",".join(insert_columns)
                + ") VALUES (" + placeholders + ")",
                tuple(values[name] for name in insert_columns),
            )
            if cursor.rowcount > 0:
                result["enqueued"] += 1
                result["job_ids"].append(job_id)
            else:
                result["deduped"] += 1
            connection.execute(
                """INSERT OR IGNORE INTO ipc_petri_closure_results
                   (job_id, source, package_digest, checkpoint, verdict, payload, created_at_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    job_id, source, analysis["package_digest"], analysis["checkpoint"],
                    analysis["verdict"], payload, now_ms,
                ),
            )
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
    return result


def read_petri_closure_next_decisions(
    bus_path: Path | str,
    job_ids: Optional[Sequence[str]] = None,
) -> list[dict[str, Any]]:
    """Read committed writer payloads and expose the existing consumer decision."""
    bus = Path(bus_path)
    if not bus.is_file():
        return []
    uri = bus.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=2.0)
    try:
        connection.execute("PRAGMA query_only=ON")
        ids = list(job_ids) if job_ids is not None else None
        if ids is not None and not ids:
            return []
        where = ""
        params: list[Any] = []
        if ids is not None:
            where = "WHERE r.job_id IN (" + ",".join("?" for _ in ids) + ")"
            params.extend(ids)
        rows = connection.execute(
            """SELECT r.job_id, r.payload, q.status, q.primary_tool, q.evidence_tier
               FROM ipc_petri_closure_results r
               JOIN ipc_validation_queue q ON q.job_id = r.job_id """
            + where + " ORDER BY r.job_id",
            tuple(params),
        ).fetchall()
        decisions = []
        for job_id, payload, status, primary_tool, evidence_tier in rows:
            analysis = json.loads(payload)
            decisions.append({
                "job_id": job_id,
                "status": status,
                "primary_tool": primary_tool,
                "evidence_tier": evidence_tier,
                "verdict": analysis["verdict"],
                "sequence": analysis["sequence"],
                "next_decision": (
                    "RUN_CANONICAL_PTB_VERIFIER"
                    if status == "PENDING" and evidence_tier == "E1"
                    else "NO_NEW_DECISION"
                ),
                "object_identity_proven": False,
                "mainnet_tx_count": 0,
            })
        return decisions
    finally:
        connection.close()
