"""PKG-162 Modul A: Petri-Closure Design- & Testvertrag (Referenz-Implementierung).
DESIGN ONLY - kein Produktivmodul, keine Produktiv-Writes, keine Aktivierung vor Gate-B gruen.
Claim: Coordinator 29.12. (Design+Testvertrag in disjunkten Dateien). E2=0/E3=0/full_loop_accepted=false.
Vertrag: docs/reports/2026-12-29-pkg162-petri-closure-design.md"""
import itertools
import pytest

REQUIRED_FN_FIELDS = ("name", "entry_public", "effects", "required_caps", "hot_potato_types")


def _validate_fn(fn):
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
    for eff in fn["effects"]:
        if not isinstance(eff, dict) or set(eff) != {"type", "delta"}:
            raise ValueError("bad_effect_schema")
        if not isinstance(eff["type"], str) or not eff["type"]:
            raise ValueError("bad_effect_type")
        if isinstance(eff["delta"], bool) or not isinstance(eff["delta"], int) or eff["delta"] == 0:
            raise ValueError("bad_effect_delta")
    if not isinstance(fn["required_caps"], list) or not all(isinstance(c, str) for c in fn["required_caps"]):
        raise ValueError("bad_required_caps")
    if not isinstance(fn["hot_potato_types"], list) or not all(isinstance(h, str) for h in fn["hot_potato_types"]):
        raise ValueError("bad_hot_potato_types")


def _validate_fns(fns):
    if not isinstance(fns, list) or not fns:
        raise ValueError("bad_fns")
    for fn in fns:
        _validate_fn(fn)
    names = [fn["name"] for fn in fns]
    if len(set(names)) != len(names):
        raise ValueError("duplicate_fn_name")


def _net(fns, calls):
    net = {}
    for fn in fns:
        n = calls.get(fn["name"], 0)
        for eff in fn["effects"]:
            net[eff["type"]] = net.get(eff["type"], 0) + eff["delta"] * n
    return net


def hot_potato_prefilter(fns, calls):
    """Verdict: ("valid", net) oder ("invalid_hot_potato_balance", detail). Fail-closed bei unbekannten Inputs."""
    _validate_fns(fns)
    if not isinstance(calls, dict):
        raise ValueError("bad_calls")
    by_name = {fn["name"]: fn for fn in fns}
    for name, n in calls.items():
        if name not in by_name:
            raise ValueError("unknown_fn:" + str(name))
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError("bad_call_count")
    hot = set()
    for fn in fns:
        hot.update(fn["hot_potato_types"])
    net = _net(fns, calls)
    for h in sorted(hot):
        if net.get(h, 0) != 0:
            return ("invalid_hot_potato_balance", {"type": h, "delta": net[h]})
    return ("valid", net)


def attack_paths(fns, target_type, attacker_caps, max_u=3, limit=5):
    """Minimale Angriffspfade C*u >= e_target unter Cap- und Hot-Potato-Beschraenkungen. Fail-closed."""
    _validate_fns(fns)
    if not isinstance(target_type, str) or not target_type:
        raise ValueError("bad_target_type")
    if not isinstance(attacker_caps, (list, tuple, set)) or not all(isinstance(c, str) for c in attacker_caps):
        raise ValueError("bad_attacker_caps")
    hot = set()
    for fn in fns:
        hot.update(fn["hot_potato_types"])
    attacker_caps = set(attacker_caps)
    usable = [fn for fn in fns if fn["entry_public"] and set(fn["required_caps"]) <= attacker_caps]
    solutions = []
    for combo in itertools.product(range(max_u + 1), repeat=len(usable)):
        if sum(combo) == 0:
            continue
        calls = {fn["name"]: n for fn, n in zip(usable, combo) if n > 0}
        net = _net(fns, calls)
        if net.get(target_type, 0) < 1:
            continue
        ok = True
        for t, v in net.items():
            if t in hot and v != 0:
                ok = False
                break
            if t not in hot and t not in attacker_caps and v < 0:
                ok = False
                break
        if ok:
            solutions.append({"calls": calls, "net_target": net.get(target_type, 0), "total_calls": sum(combo)})
    solutions.sort(key=lambda s: (s["total_calls"], tuple(sorted(s["calls"]))))
    return solutions[:limit]


def _vault_fns(with_cap=False):
    withdraw = {
        "name": "vault::withdraw",
        "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}],
        "required_caps": ["AdminCap"] if with_cap else [],
        "hot_potato_types": [],
    }
    return [withdraw]


def _flash_fns(repay_consumes_coin=True):
    borrow = {
        "name": "flash::borrow",
        "entry_public": True,
        "effects": [{"type": "Coin", "delta": 1}, {"type": "Receipt", "delta": 1}],
        "required_caps": [],
        "hot_potato_types": ["Receipt"],
    }
    repay_effects = [{"type": "Receipt", "delta": -1}]
    if repay_consumes_coin:
        repay_effects.append({"type": "Coin", "delta": -1})
    repay = {
        "name": "flash::repay",
        "entry_public": True,
        "effects": repay_effects,
        "required_caps": [],
        "hot_potato_types": ["Receipt"],
    }
    return [borrow, repay]


def test_unguarded_withdraw_yields_attack_path():
    paths = attack_paths(_vault_fns(with_cap=False), "Asset", attacker_caps=[])
    assert paths and paths[0]["calls"] == {"vault::withdraw": 1}
    assert paths[0]["net_target"] >= 1


def test_guarded_withdraw_no_path_without_cap():
    paths = attack_paths(_vault_fns(with_cap=True), "Asset", attacker_caps=[])
    assert paths == []
    paths_with_cap = attack_paths(_vault_fns(with_cap=True), "Asset", attacker_caps=["AdminCap"])
    assert paths_with_cap and paths_with_cap[0]["calls"] == {"vault::withdraw": 1}


def test_prefilter_rejects_unbalanced_hot_potato():
    verdict, detail = hot_potato_prefilter(_flash_fns(), {"flash::borrow": 1})
    assert verdict == "invalid_hot_potato_balance"
    assert detail["type"] == "Receipt" and detail["delta"] == 1


def test_prefilter_accepts_balanced_hot_potato():
    verdict, net = hot_potato_prefilter(_flash_fns(), {"flash::borrow": 1, "flash::repay": 1})
    assert verdict == "valid"
    assert net.get("Coin", 0) == 0 and net.get("Receipt", 0) == 0


def test_hot_potato_evasion_missing_coin_repay_is_attack():
    paths = attack_paths(_flash_fns(repay_consumes_coin=False), "Coin", attacker_caps=[])
    assert paths and paths[0]["calls"] == {"flash::borrow": 1, "flash::repay": 1}
    assert paths[0]["net_target"] >= 1


def _pre_post_multisets(fn):
    """PKG-162 Petri v3 (Astra-Finalreview 29.12.): explicit PRE/POST multisets."""
    pre, post = {}, {}
    for eff in fn["effects"]:
        if eff["delta"] < 0:
            pre[eff["type"]] = pre.get(eff["type"], 0) + (-eff["delta"])
        else:
            post[eff["type"]] = post.get(eff["type"], 0) + eff["delta"]
    return pre, post


def fire_sequence_v3(fns, calls, initial_marking):
    """PKG-162 Petri v3 (Astra-Finalreview 29.12.): SOUND stepwise firing.

    Each call is an INDIVIDUAL firing step (the multiset is expanded); a step
    is enabled only if its full PRE-multiset (consumed object counts) AND all
    required caps are present in the CURRENT marking. Caps are presence-checked,
    never consumed. Cap creation counts only AFTER the producing step actually
    fired — no upfront endowment (fixes the v2 phantom-cap unsoundness), and
    per-step booking fixes the v2 multiplicity bug (one check, n bookings).
    Greedy first-fit ordering: the reference is deliberately simple and may
    miss exotic orderings; production uses step-indexed QF_LIA instead
    (design doc section 9) — never this greedy reference as a proof.
    The model counts OBJECT INSTANCES only; Coin VALUE/amount semantics live
    in the economic replay gate (Gate C/D), never here."""
    _validate_fns(fns)
    if not isinstance(calls, dict) or not calls:
        return {"firable": False, "marking": dict(initial_marking or {}), "trace": []}
    by_name = {fn["name"]: fn for fn in fns}
    queue = []
    for name, n in calls.items():
        if name not in by_name:
            raise ValueError("unknown_fn:" + str(name))
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError("bad_call_count")
        queue.extend([name] * n)
    marking = {}
    for key, value in (initial_marking or {}).items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("bad_initial_marking")
        marking[str(key)] = int(value)
    trace = []
    while queue:
        progressed = False
        for idx, name in enumerate(queue):
            fn = by_name[name]
            pre, post = _pre_post_multisets(fn)
            if all(marking.get(t, 0) >= c for t, c in pre.items()) and all(
                marking.get(c, 0) >= 1 for c in fn["required_caps"]
            ):
                for t, c in pre.items():
                    marking[t] = marking.get(t, 0) - c
                for t, c in post.items():
                    marking[t] = marking.get(t, 0) + c
                trace.append(name)
                queue.pop(idx)
                progressed = True
                break
        if not progressed:
            return {"firable": False, "marking": marking, "trace": trace}
    return {"firable": True, "marking": marking, "trace": trace}


def attack_paths_v3(fns, target_type, initial_marking=None, *, max_u=2, max_search_steps=400, limit=3):
    """PKG-162 Petri v3 solver: stepwise-firable paths plus an EXPLICIT verdict.

    Verdicts: SOLUTION_FOUND / BOUNDED_NO_SOLUTION (enumeration completed
    within max_u — a bound-relative statement, never an absolute
    non-existence proof) / UNKNOWN_SEARCH_BUDGET_EXHAUSTED (the search was
    cut off — NEVER report NO_SOLUTION in that case; Astra-Finalreview)."""
    _validate_fns(fns)
    if not isinstance(target_type, str) or not target_type:
        raise ValueError("bad_target_type")
    hot = set()
    for fn in fns:
        hot.update(fn["hot_potato_types"])
    usable = [fn for fn in fns if fn["entry_public"]]
    solutions = []
    searched = 0
    exhausted = True
    for combo in itertools.product(range(max_u + 1), repeat=len(usable)):
        if sum(combo) == 0:
            continue
        searched += 1
        if searched > max_search_steps:
            exhausted = False
            break
        calls = {fn["name"]: n for fn, n in zip(usable, combo) if n > 0}
        net = _net(fns, calls)
        if net.get(target_type, 0) < 1:
            continue
        if any(net.get(h, 0) != 0 for h in hot):
            continue
        result = fire_sequence_v3(fns, calls, initial_marking or {})
        if not result["firable"]:
            continue
        if result["marking"].get(target_type, 0) < 1:
            continue
        solutions.append({
            "calls": calls,
            "net_target": result["marking"][target_type],
            "total_calls": sum(combo),
        })
    if solutions:
        solutions.sort(key=lambda s: (s["total_calls"], tuple(sorted(s["calls"]))))
        return {"verdict": "SOLUTION_FOUND", "paths": solutions[:limit], "searched": searched}
    if exhausted:
        return {"verdict": "BOUNDED_NO_SOLUTION", "searched": searched, "bound": max_u, "paths": []}
    return {"verdict": "UNKNOWN_SEARCH_BUDGET_EXHAUSTED", "searched": searched, "paths": []}


def effective_attacker_caps(fns, attacker_caps):
    """Astra-Finalreview: caps producible by usable public entry functions extend the
    attacker's effective cap set (cap creation breaks naive cap security)."""
    _validate_fns(fns)
    caps = set(attacker_caps)
    changed = True
    while changed:
        changed = False
        for fn in fns:
            if not fn["entry_public"] or not set(fn["required_caps"]) <= caps:
                continue
            for eff in fn["effects"]:
                if eff["delta"] > 0 and eff["type"].endswith("Cap") and eff["type"] not in caps:
                    caps.add(eff["type"])
                    changed = True
    return caps


def is_firable_sequence(fns, calls, attacker_endowment):
    """Astra-Finalreview: aggregated balance >= 0 is NOT firiability. A multiset is
    firable iff SOME ordering covers every consumed type from the endowment plus
    prior productions (greedy reference check)."""
    _validate_fns(fns)
    if not isinstance(calls, dict) or not calls:
        return False
    by_name = {fn["name"]: fn for fn in fns}
    remaining = dict(calls)
    available = dict(attacker_endowment) if isinstance(attacker_endowment, dict) else {}
    guard = 0
    while remaining:
        guard += 1
        if guard > 10000:
            return False
        progressed = False
        for name in list(remaining.keys()):
            fn = by_name[name]
            covered = all(
                available.get(eff["type"], 0) + eff["delta"] >= 0
                for eff in fn["effects"]
                if eff["delta"] < 0
            )
            if covered:
                for eff in fn["effects"]:
                    available[eff["type"]] = available.get(eff["type"], 0) + eff["delta"] * remaining[name]
                del remaining[name]
                progressed = True
        if not progressed:
            return False
    return True


def attack_paths_v2(fns, target_type, attacker_caps, attacker_endowment=None, max_u=3, limit=5):
    """Astra-Finalreview: firing-sequence semantics + effective caps + explicit
    BOUNDED_NO_SOLUTION verdict. v1 (aggregate) stays a necessary-condition reference."""
    _validate_fns(fns)
    if not isinstance(target_type, str) or not target_type:
        raise ValueError("bad_target_type")
    caps = effective_attacker_caps(fns, attacker_caps)
    endowment = dict(attacker_endowment or {})
    for cap in caps:
        endowment.setdefault(cap, 1)
    hot = set()
    for fn in fns:
        hot.update(fn["hot_potato_types"])
    usable = [fn for fn in fns if fn["entry_public"] and set(fn["required_caps"]) <= caps]
    solutions = []
    searched = 0
    for combo in itertools.product(range(max_u + 1), repeat=len(usable)):
        if sum(combo) == 0:
            continue
        searched += 1
        calls = {fn["name"]: n for fn, n in zip(usable, combo) if n > 0}
        net = _net(fns, calls)
        if net.get(target_type, 0) < 1:
            continue
        if any(net.get(h, 0) != 0 for h in hot):
            continue
        if not is_firable_sequence(fns, calls, endowment):
            continue
        solutions.append({"calls": calls, "net_target": net.get(target_type, 0), "total_calls": sum(combo)})
    solutions.sort(key=lambda s: (s["total_calls"], tuple(sorted(s["calls"]))))
    if solutions:
        return {"verdict": "SOLUTION_FOUND", "paths": solutions[:limit]}
    return {"verdict": "BOUNDED_NO_SOLUTION", "searched": searched, "bound": max_u, "paths": []}


def conserved_combinations(fns, max_types=4):
    """Astra-Finalreview: P-Invarianten y with y^T*C = 0 (small exact search).
    Conservation needs external flows modeled as own columns, else it breaks."""
    _validate_fns(fns)
    types = sorted({e["type"] for fn in fns for e in fn["effects"]})
    if not types or len(types) > max_types:
        return []
    results = []
    for y in itertools.product(range(3), repeat=len(types)):
        if sum(y) == 0:
            continue
        if all(
            sum(y[types.index(e["type"])] * e["delta"] for e in fn["effects"]) == 0
            for fn in fns
        ):
            results.append({types[i]: y[i] for i in range(len(types)) if y[i]})
    return results


def hot_potato_balance_pass_only(fns, calls):
    """Astra-Finalreview BALANCE_PASS_ONLY: balance is necessary, NOT sufficient —
    it does not prove the receipt returns to the right instance/identity."""
    verdict, _ = hot_potato_prefilter(fns, calls)
    return verdict == "valid"


def _swap_fns(with_faucet=True):
    swap = {
        "name": "dex::swap",
        "entry_public": True,
        "effects": [{"type": "Coin", "delta": -1}, {"type": "Coin", "delta": 1}, {"type": "Asset", "delta": 1}],
        "required_caps": [],
        "hot_potato_types": [],
    }
    fns = [swap]
    if with_faucet:
        fns.append({
            "name": "dex::faucet",
            "entry_public": True,
            "effects": [{"type": "Coin", "delta": 1}],
            "required_caps": [],
            "hot_potato_types": [],
        })
    return fns


def test_pkg162_petri_unfunded_swap_rejected_by_firing_sequence():
    # Aggregate (v1) wrongly claims {swap:1} reaches Asset; the firing sequence
    # correctly rejects it: Coin must exist BEFORE the swap fires.
    fns = _swap_fns(with_faucet=False)
    v1 = attack_paths(fns, "Asset", attacker_caps=[])
    assert v1 and v1[0]["calls"] == {"dex::swap": 1}
    assert not is_firable_sequence(fns, {"dex::swap": 1}, {})
    v2 = attack_paths_v2(fns, "Asset", attacker_caps=[])
    assert v2["verdict"] == "BOUNDED_NO_SOLUTION"


def test_pkg162_petri_funded_swap_firable_via_faucet():
    fns = _swap_fns(with_faucet=True)
    v2 = attack_paths_v2(fns, "Asset", attacker_caps=[])
    assert v2["verdict"] == "SOLUTION_FOUND"
    assert v2["paths"][0]["calls"] == {"dex::faucet": 1, "dex::swap": 1}


def test_pkg162_petri_cap_creation_breaks_naive_cap_security():
    init_cap = {
        "name": "vault::init_cap",
        "entry_public": True,
        "effects": [{"type": "AdminCap", "delta": 1}],
        "required_caps": [],
        "hot_potato_types": [],
    }
    fns = _vault_fns(with_cap=True) + [init_cap]
    # v1 (naive required_caps) says no path; effective caps prove otherwise.
    assert attack_paths(fns, "Asset", attacker_caps=[]) == []
    assert "AdminCap" in effective_attacker_caps(fns, [])
    v2 = attack_paths_v2(fns, "Asset", attacker_caps=[])
    assert v2["verdict"] == "SOLUTION_FOUND"


def test_pkg162_petri_bounded_no_solution_is_explicit():
    # Usable function exists (unguarded withdraw) but the requested target type
    # is unreachable: the search space was actually explored, and the explicit
    # BOUNDED_NO_SOLUTION verdict distinguishes that from silent emptiness.
    v2 = attack_paths_v2(_vault_fns(with_cap=False), "UnreachableType", attacker_caps=[])
    assert v2["verdict"] == "BOUNDED_NO_SOLUTION"
    assert v2["searched"] >= 1 and v2["bound"] == 3 and v2["paths"] == []
    # Zero usable functions is also an explicit bounded verdict, never a crash.
    v2b = attack_paths_v2(_vault_fns(with_cap=True), "Asset", attacker_caps=[])
    assert v2b["verdict"] == "BOUNDED_NO_SOLUTION" and v2b["paths"] == []


def test_pkg162_petri_p_invariant_conservation():
    mint = {
        "name": "pool::mint", "entry_public": True,
        "effects": [{"type": "Asset", "delta": -1}, {"type": "Share", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    redeem = {
        "name": "pool::redeem", "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}, {"type": "Share", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    conserved = conserved_combinations([mint, redeem])
    assert {"Asset": 1, "Share": 1} in conserved
    # An unbalanced external deposit (no own column) breaks every Asset-invariant.
    deposit = dict(mint)
    deposit["name"] = "pool::external_deposit"
    deposit["effects"] = [{"type": "Asset", "delta": 1}]
    assert conserved_combinations([mint, redeem, deposit]) == []


def test_pkg162_petri_hot_potato_balance_pass_only_semantics():
    fns = _flash_fns()
    assert hot_potato_balance_pass_only(fns, {"flash::borrow": 1, "flash::repay": 1})
    assert not hot_potato_balance_pass_only(fns, {"flash::borrow": 1})


def _burn_swap_fns():
    burn = {
        "name": "vault::burn", "entry_public": True,
        "effects": [{"type": "Coin", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    swap = {
        "name": "dex::swap", "entry_public": True,
        "effects": [{"type": "Coin", "delta": -1}, {"type": "Coin", "delta": 1}, {"type": "Asset", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    return [burn, swap]


def test_pkg162_petri_v3_one_coin_two_consumptions_rejected_stepwise():
    # Astra-Finalreview counterexample: two burn calls with only ONE Coin.
    # v2 booked the multiplicity after a single-instance check (unsound);
    # v3 fires stepwise and must reject the second burn.
    fns = _burn_swap_fns()
    result = fire_sequence_v3(fns, {"vault::burn": 2}, {"Coin": 1})
    assert result["firable"] is False
    assert result["marking"].get("Coin", 0) == 0  # first burn fired, second blocked


def test_pkg162_petri_v3_swap_refire_with_single_coin_allowed():
    # A swap that returns its Coin per call stays refirable with ONE Coin:
    # each step consumes and re-produces it (correct stepwise semantics).
    fns = _burn_swap_fns()
    result = fire_sequence_v3(fns, {"dex::swap": 3}, {"Coin": 1})
    assert result["firable"] is True
    assert result["marking"]["Asset"] == 3 and result["marking"]["Coin"] == 1


def test_pkg162_petri_v3_phantom_cap_rejected():
    # init_cap consumes a Fee the attacker never holds: the AdminCap is
    # THEORETICALLY producible by the type graph but NOT in any real sequence.
    # v2 granted it upfront (unsound); v3 must keep the withdraw unfirable.
    init_cap = {
        "name": "vault::init_cap", "entry_public": True,
        "effects": [{"type": "Fee", "delta": -1}, {"type": "AdminCap", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    fns = _vault_fns(with_cap=True) + [init_cap]
    v3 = attack_paths_v3(fns, "Asset", {})
    assert v3["verdict"] == "BOUNDED_NO_SOLUTION"
    assert not fire_sequence_v3(fns, {"vault::init_cap": 1}, {})["firable"]


def test_pkg162_petri_v3_real_cap_sequence_is_an_attack():
    # Without the Fee gate the cap IS producible as a real step and the
    # guarded withdraw becomes reachable — found only through the sequence.
    init_cap = {
        "name": "vault::init_cap", "entry_public": True,
        "effects": [{"type": "AdminCap", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    fns = _vault_fns(with_cap=True) + [init_cap]
    v3 = attack_paths_v3(fns, "Asset", {})
    assert v3["verdict"] == "SOLUTION_FOUND"
    assert v3["paths"][0]["calls"] == {"vault::init_cap": 1, "vault::withdraw": 1}


def test_pkg162_petri_v3_unreachable_cycle_bounded_no_solution():
    mint = {
        "name": "pool::mint", "entry_public": True,
        "effects": [{"type": "Asset", "delta": -1}, {"type": "Share", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    redeem = {
        "name": "pool::redeem", "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}, {"type": "Share", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    v3 = attack_paths_v3([mint, redeem], "Coin", {"Asset": 5})
    assert v3["verdict"] == "BOUNDED_NO_SOLUTION"
    assert v3["searched"] >= 1


def test_pkg162_petri_v3_timeout_is_unknown_never_no_solution():
    # No-solution fixture (unreachable cycle) so the enumeration keeps going
    # until the budget cuts it off: the verdict must be UNKNOWN, never a
    # NO_SOLUTION claim. A solution found before the budget is, of course,
    # a valid SOLUTION_FOUND.
    mint = {
        "name": "pool::mint", "entry_public": True,
        "effects": [{"type": "Asset", "delta": -1}, {"type": "Share", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    redeem = {
        "name": "pool::redeem", "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}, {"type": "Share", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    v3 = attack_paths_v3([mint, redeem], "Coin", {"Asset": 5}, max_u=2, max_search_steps=1)
    assert v3["verdict"] == "UNKNOWN_SEARCH_BUDGET_EXHAUSTED"
    assert "NO_SOLUTION" not in v3["verdict"]


def test_pkg162_petri_v3_fully_qualified_types_are_distinct():
    faucet_b = {
        "name": "bridge::faucet", "entry_public": True,
        "effects": [{"type": "0xb::coin::Coin", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    fns = [faucet_b]
    assert attack_paths_v3(fns, "0xa::coin::Coin", {})["verdict"] == "BOUNDED_NO_SOLUTION"
    assert attack_paths_v3(fns, "0xb::coin::Coin", {})["verdict"] == "SOLUTION_FOUND"


def test_pkg162_petri_v3_instance_counts_only_no_value_semantics():
    # CoinValue != ObjectCount: the type-level solver reasons about INSTANCE
    # COUNTS only; any VALUE/amount judgement belongs to the economic replay
    # gate (Gate C/D) and must never appear in a Petri path.
    fns = _burn_swap_fns()
    v3 = attack_paths_v3(fns, "Asset", {"Coin": 1})
    assert v3["verdict"] == "SOLUTION_FOUND"
    path = v3["paths"][0]
    assert set(path.keys()) == {"calls", "net_target", "total_calls"}
    assert "value" not in path and "amount" not in path


def test_unknown_schema_fail_closed():
    bad = {"name": "x", "entry_public": True, "effects": [], "required_caps": [], "hot_potato_types": []}
    bad["effects"] = [{"type": "Asset"}]
    with pytest.raises(ValueError):
        attack_paths([bad], "Asset", attacker_caps=[])
    with pytest.raises(ValueError):
        hot_potato_prefilter([bad], {"x": 1})
    with pytest.raises(ValueError):
        hot_potato_prefilter(_vault_fns(), {"unknown::fn": 1})


# ---------------------------------------------------------------------------
# PKG-162 Modul B (29.12., Coordinator-Dispatch pkg162-petri-qflia-reservoir):
# isolierter echter Z3-QF_LIA-Referenzsolver (schrittindiziert) + getrennte
# P-Invarianten y^T C <= 0 mit Reservoir-Platz/-Zeile fuer externe Fluesse.
# DESIGN ONLY - kein Produktivmodul, kein Produktiv-Claim, kein Commit/Deploy.
# ---------------------------------------------------------------------------

Z3_IMPORT_ERROR = None
try:
    import z3 as _z3
    Z3_AVAILABLE = True
    Z3_VERSION = _z3.get_version_string()
except Exception as _exc:  # pragma: no cover - ehrlicher Guard, kein Fake-Verdict
    _z3 = None
    Z3_AVAILABLE = False
    Z3_VERSION = None
    Z3_IMPORT_ERROR = repr(_exc)

Z3_VM2_EVIDENCE = {
    "vm2": "azureuser@135.222.208.253 (shadow-vm2, eastus)",
    "command": "pytest tests/test_pkg162_petri_closure_contract.py -k z3_qflia",
    "note": (
        "Bei lokal fehlendem echten z3 werden ALLE z3-Tests ehrlich SKIP "
        "markiert; der Referenzlauf ist auf VM2 nachzuweisen und wird NIE "
        "durch ein Fake-Verdict ersetzt (fail-closed)."
    ),
}

requires_z3 = pytest.mark.skipif(
    not Z3_AVAILABLE,
    reason="echtes z3 lokal nicht verfuegbar (%s); VM2-Referenznachweis: %s" % (
        Z3_IMPORT_ERROR or "import fehlgeschlagen", Z3_VM2_EVIDENCE["command"]
    ),
)


def _zsum(vals):
    return _z3.Sum(vals) if vals else _z3.IntVal(0)


def z3_qflia_attack_sequence(fns, target_type, initial_marking=None, *, steps=4,
                             timeout_ms=2000, target_min=1, max_firings=None,
                             require_hot_potato_closed=True):
    """Isolierter echter Z3-QF_LIA-Referenzsolver (Design-/Testvertrag, KEIN Produktivmodul).

    Schrittindizierte Encodierung (Design-Doc §10):
      x_(f,t) in {0,1}  : Transition f feuert in Schritt t; SUM_f x_(f,t) <= 1
                          (maximal EIN Transitionsschritt pro Schritt).
      M_(p,t) >= 0      : Markierung (Instanzenzaehler) von Platz/Typ p nach t
                          Schritten, strikt nichtnegativ.
      M_(p,t+1) = M_(p,t) + SUM_f x_(f,t) * (POST_f(p) - PRE_f(p))
                          mit VOLLSTAENDIGEN PRE/POST-Multimengen je Funktion.
      x_(f,t) -> M_(p,t) >= PRE_f(p)   fuer jeden PRE-Eintrag (Aktivierung).
      x_(f,t) -> M_(c,t) >= 1          fuer jedes required_cap: Cap-PRAESENZ,
                          Caps werden NIE konsumiert (keine PRE-Buchung).
      Ziel: M_(target,steps) >= target_min ; mindestens ein Feuerschritt.
      Hot-Potato: M_(h,steps) = 0 fuer alle h in H (Receipts muessen am Ende
      geschlossen sein) - Instanzidentitaet bleibt separat (Gate, §8.5).
    Verdicts: SOLUTION_FOUND (mit KONKRETER Sequenz + Endmarkierung),
    BOUNDED_NO_SOLUTION (innerhalb 'steps' bewiesen, bound-relativ),
    UNKNOWN_TIMEOUT_OR_BUDGET (Timeout/Budget -> UNKNOWN, NIE NO_SOLUTION).
    Vollqualifizierte Typnamen sind gewoehnliche Strings und damit DISTINCT.
    Fail-closed: ungueltige Schemata/Parameter -> ValueError, kein Verdict.
    """
    _validate_fns(fns)
    if not isinstance(target_type, str) or not target_type:
        raise ValueError("bad_target_type")
    if isinstance(steps, bool) or not isinstance(steps, int) or not (1 <= steps <= 50):
        raise ValueError("bad_steps")
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or timeout_ms <= 0:
        raise ValueError("bad_timeout_ms")
    if isinstance(target_min, bool) or not isinstance(target_min, int) or target_min < 1:
        raise ValueError("bad_target_min")
    if max_firings is not None and (isinstance(max_firings, bool) or not isinstance(max_firings, int) or max_firings < 1):
        raise ValueError("bad_max_firings")
    init = {}
    for key, value in (initial_marking or {}).items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("bad_initial_marking")
        init[str(key)] = int(value)
    if not Z3_AVAILABLE:
        # Fail-closed: ohne echten Solver wird NIE ein Verdict erfunden.
        raise RuntimeError("z3_unavailable_fail_closed")
    usable = [fn for fn in fns if fn["entry_public"]]
    pre_post = {fn["name"]: _pre_post_multisets(fn) for fn in usable}
    hot = set()
    for fn in fns:
        hot.update(fn["hot_potato_types"])
    places = {target_type} | set(init) | hot
    for fn in usable:
        pre, post = pre_post[fn["name"]]
        places |= set(pre) | set(post) | set(fn["required_caps"])

    s = _z3.Solver()
    s.set("timeout", timeout_ms)
    x = {}
    for t in range(steps):
        for i, fn in enumerate(usable):
            v = _z3.Int("x_(%d,%d)" % (i, t))
            x[(i, t)] = v
            s.add(v >= 0, v <= 1)
        s.add(_zsum([x[(i, t)] for i in range(len(usable))]) <= 1)  # max 1 Transition/Schritt
    m = {}
    for p in sorted(places):
        for t in range(steps + 1):
            v = _z3.Int("m_(%s,%d)" % (p, t))
            m[(p, t)] = v
            s.add(v >= 0)  # Markierungen nichtnegativ
        s.add(m[(p, 0)] == init.get(p, 0))
    for t in range(steps):
        for p in sorted(places):
            s.add(m[(p, t + 1)] == m[(p, t)] + _zsum([
                x[(i, t)] * (pre_post[fn["name"]][1].get(p, 0) - pre_post[fn["name"]][0].get(p, 0))
                for i, fn in enumerate(usable)
            ]))
        for i, fn in enumerate(usable):
            pre, _post = pre_post[fn["name"]]
            for p, cnt in pre.items():
                s.add(_z3.Implies(x[(i, t)] == 1, m[(p, t)] >= cnt))
            for cap in fn["required_caps"]:
                s.add(_z3.Implies(x[(i, t)] == 1, m[(cap, t)] >= 1))  # Cap-Praesenz
    s.add(_zsum([x[(i, t)] for (i, t) in x]) >= 1)  # echte Sequenz, kein Leerlauf-SAT
    if max_firings is not None:
        # Optionale Firing-Obergrenze (Gegenstueck zu v3 max_u): erzwingt
        # minimale/kurze Sequenzen fuer konkrete Angriffspfad-Vorschlaege.
        s.add(_zsum([x[(i, t)] for (i, t) in x]) <= max_firings)
    s.add(m[(target_type, steps)] >= target_min)
    if require_hot_potato_closed:
        for h in sorted(hot):
            s.add(m[(h, steps)] == 0)
    res = s.check()
    if res == _z3.sat:
        model = s.model()
        sequence = []
        for t in range(steps):
            for i, fn in enumerate(usable):
                if model.eval(x[(i, t)], model_completion=True).as_long() == 1:
                    sequence.append(fn["name"])
        final = {
            p: model.eval(m[(p, steps)], model_completion=True).as_long()
            for p in sorted(places)
        }
        return {
            "verdict": "SOLUTION_FOUND",
            "sequence": sequence,
            "final_marking": final,
            "steps": steps,
        }
    if res == _z3.unsat:
        return {"verdict": "BOUNDED_NO_SOLUTION", "steps": steps, "paths": []}
    return {"verdict": "UNKNOWN_TIMEOUT_OR_BUDGET", "steps": steps}


def p_invariants_le(fns, extra_columns=(), max_types=6, max_weight=2):
    """P-Invarianten GETRENNT von conserved_combinations: y >= 0, y != 0 mit
    y^T C <= 0 komponentenweise ueber ALLE Spalten (interne Transitionen plus
    explizit modellierte externe Fluesse als eigene Spalten).

    Semantik (Design-Doc §11): y^T C <= 0 erlaubt monotonen VERLUST
    (y^T M kann nur sinken), verbietet aber UNTERLEGTE ERZEUGUNG
    (y^T M kann nie steigen). Exakte Erhaltung y^T C = 0 bleibt
    conserved_combinations vorbehalten. Ein RESERVOIR-Platz/-Zeile mit
    GEGENBUCHUNG externer Fluesse (Spalte: Reservoir -1, Asset +1) haelt
    die Invariante: externe Einzahlungen buchen gegen den Reservoir-Bestand,
    nackte externe Zufluesse ohne Gegenbuchung brechen jede Invariante.
    Bounded exact search (max_types/max_weight) - ehrlicher Bound, kein
    Nichtexistenzbeweis darüber hinaus. Fail-closed bei ungueltigen Schemata.
    """
    _validate_fns(fns)
    columns = [{"name": fn["name"], "effects": fn["effects"]} for fn in fns]
    for col in extra_columns or ():
        if not isinstance(col, dict) or not isinstance(col.get("name"), str) or not col["name"]:
            raise ValueError("bad_extra_column")
        if not isinstance(col.get("effects"), list) or not col["effects"]:
            raise ValueError("bad_extra_column_effects")
        for eff in col["effects"]:
            if not isinstance(eff, dict) or set(eff) != {"type", "delta"}:
                raise ValueError("bad_extra_column_effect_schema")
            if not isinstance(eff["type"], str) or not eff["type"]:
                raise ValueError("bad_extra_column_effect_type")
            if isinstance(eff["delta"], bool) or not isinstance(eff["delta"], int) or eff["delta"] == 0:
                raise ValueError("bad_extra_column_effect_delta")
        columns.append({"name": col["name"], "effects": col["effects"]})
    types = sorted({e["type"] for col in columns for e in col["effects"]})
    if not types or len(types) > max_types:
        return []
    results = []
    for y in itertools.product(range(max_weight + 1), repeat=len(types)):
        if sum(y) == 0:
            continue
        if all(
            sum(y[types.index(e["type"])] * e["delta"] for e in col["effects"]) <= 0
            for col in columns
        ):
            results.append({types[i]: y[i] for i in range(len(types)) if y[i]})
    return results


def _z3_chain_fns():
    """Kette T0 -> T1 -> T2 -> T3 (drei Transitionen) fuer Schritt-Bound-Tests."""
    fns = []
    for i in range(3):
        fns.append({
            "name": "chain::step%d" % i,
            "entry_public": True,
            "effects": [{"type": "T%d" % i, "delta": -1}, {"type": "T%d" % (i + 1), "delta": 1}],
            "required_caps": [],
            "hot_potato_types": [],
        })
    return fns


def _z3_hard_fns():
    """Fee-gebremste Kette mit Rueckwaerts-Deko: fuer jeden Schritt beweisbar
    UNSAT (Fee fehlt immer), aber teuer genug, dass ein 1-ms-Budget in
    UNKNOWN muenendet - Timeout muss UNKNOWN liefern, nie NO_SOLUTION."""
    fns = []
    for i in range(5):
        fns.append({
            "name": "hard::fwd%d" % i,
            "entry_public": True,
            "effects": [{"type": "T%d" % i, "delta": -1}, {"type": "T%d" % (i + 1), "delta": 1}],
            "required_caps": [],
            "hot_potato_types": [],
        })
        fns.append({
            "name": "hard::rev%d" % i,
            "entry_public": True,
            "effects": [{"type": "T%d" % (i + 1), "delta": -1}, {"type": "T%d" % i, "delta": 1}],
            "required_caps": [],
            "hot_potato_types": [],
        })
    fns.append({
        "name": "hard::extract",
        "entry_public": True,
        "effects": [{"type": "T5", "delta": -1}, {"type": "Fee", "delta": -1}, {"type": "Loot", "delta": 1}],
        "required_caps": [],
        "hot_potato_types": [],
    })
    return fns


def test_pkg162_z3_guard_is_honest():
    # Der Guard dokumentiert Verfuegbarkeit + VM2-Referenznachweis ehrlich;
    # ohne echtes z3 gibt es NUR Skip, nie ein Fake-Verdict.
    assert isinstance(Z3_AVAILABLE, bool)
    if Z3_AVAILABLE:
        assert Z3_VERSION and _z3 is not None
        assert Z3_IMPORT_ERROR is None
    else:
        assert Z3_IMPORT_ERROR and _z3 is None
    assert "135.222.208.253" in Z3_VM2_EVIDENCE["vm2"]
    assert "z3" in Z3_VM2_EVIDENCE["command"]
    assert "SKIP" in Z3_VM2_EVIDENCE["note"]


@requires_z3
def test_pkg162_z3_qflia_unguarded_withdraw_concrete_sequence():
    res = z3_qflia_attack_sequence(_vault_fns(with_cap=False), "Asset", {}, steps=2, timeout_ms=5000, max_firings=1)
    assert res["verdict"] == "SOLUTION_FOUND"
    assert res["sequence"] == ["vault::withdraw"]
    assert res["final_marking"]["Asset"] >= 1


@requires_z3
def test_pkg162_z3_qflia_phantom_cap_and_real_cap_sequence():
    # Phantom-Cap: init_cap braucht eine Fee, die der Angreifer nie haelt ->
    # AdminCap bleibt Phantom, guarded withdraw unfeuerbar (bound-relativ).
    init_cap = {
        "name": "vault::init_cap", "entry_public": True,
        "effects": [{"type": "Fee", "delta": -1}, {"type": "AdminCap", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    fns = _vault_fns(with_cap=True) + [init_cap]
    res = z3_qflia_attack_sequence(fns, "Asset", {}, steps=4, timeout_ms=5000)
    assert res["verdict"] == "BOUNDED_NO_SOLUTION"
    # Reale Sequenz MIT Fee-Ausstattung: Cap zaehlt erst nach dem echten Schritt.
    res2 = z3_qflia_attack_sequence(fns, "Asset", {"Fee": 1}, steps=4, timeout_ms=5000, max_firings=2)
    assert res2["verdict"] == "SOLUTION_FOUND"
    assert res2["sequence"] == ["vault::init_cap", "vault::withdraw"]
    assert res2["final_marking"]["AdminCap"] == 1
    assert res2["final_marking"]["Fee"] == 0


@requires_z3
def test_pkg162_z3_qflia_one_coin_two_burns():
    burn = {
        "name": "vault::burn", "entry_public": True,
        "effects": [{"type": "Coin", "delta": -1}, {"type": "Ash", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    # Ein Coin reicht fuer EINEN Burn (konkrete Sequenz der Laenge 1) ...
    res = z3_qflia_attack_sequence([burn], "Ash", {"Coin": 1}, steps=4, timeout_ms=5000)
    assert res["verdict"] == "SOLUTION_FOUND"
    assert res["sequence"] == ["vault::burn"]
    assert res["final_marking"]["Ash"] == 1 and res["final_marking"]["Coin"] == 0
    # ... aber NICHT fuer zwei Burns (Ash >= 2): Schrittindizierung + nichtnegative
    # Markierungen lassen den zweiten Burn nie feuern -> bound-relativ UNSAT.
    res2 = z3_qflia_attack_sequence([burn], "Ash", {"Coin": 1}, steps=4, timeout_ms=5000, target_min=2)
    assert res2["verdict"] == "BOUNDED_NO_SOLUTION"


@requires_z3
def test_pkg162_z3_qflia_cap_presence_never_consumed():
    swap = {
        "name": "dex::swap", "entry_public": True,
        "effects": [{"type": "Coin", "delta": -1}, {"type": "Coin", "delta": 1}, {"type": "Asset", "delta": 1}],
        "required_caps": ["TradeCap"], "hot_potato_types": [],
    }
    # Drei Swaps mit EINEM TradeCap: Cap ist Praesenz-Bedingung, nie Konsum -
    # es bleibt in der Endmarkierung erhalten.
    res = z3_qflia_attack_sequence([swap], "Asset", {"Coin": 1, "TradeCap": 1}, steps=6,
                                   timeout_ms=5000, target_min=3)
    assert res["verdict"] == "SOLUTION_FOUND"
    assert len(res["sequence"]) == 3
    assert res["final_marking"]["TradeCap"] == 1
    assert res["final_marking"]["Coin"] == 1
    assert res["final_marking"]["Asset"] == 3
    # Ohne Cap in der Anfangsmarkierung ist der Swap nie aktiviert.
    res2 = z3_qflia_attack_sequence([swap], "Asset", {"Coin": 1}, steps=4, timeout_ms=5000)
    assert res2["verdict"] == "BOUNDED_NO_SOLUTION"


@requires_z3
def test_pkg162_z3_qflia_hot_potato_closed_and_evasion():
    # Evasion (echter Bug-Fall): repay verbraucht NUR Receipt -> Receipt am
    # Ende geschlossen (M_(h,steps)=0), Coin bleibt extrahierbar.
    fns = _flash_fns(repay_consumes_coin=False)
    res = z3_qflia_attack_sequence(fns, "Coin", {}, steps=4, timeout_ms=5000)
    assert res["verdict"] == "SOLUTION_FOUND"
    assert res["sequence"] == ["flash::borrow", "flash::repay"]
    assert res["final_marking"]["Coin"] == 1
    assert res["final_marking"]["Receipt"] == 0
    # Balancierte Variante (repay verbraucht Coin + Receipt): kein Coin-Angriff.
    res2 = z3_qflia_attack_sequence(_flash_fns(repay_consumes_coin=True), "Coin", {}, steps=4, timeout_ms=5000)
    assert res2["verdict"] == "BOUNDED_NO_SOLUTION"


@requires_z3
def test_pkg162_z3_qflia_unreachable_cycle_bounded_no_solution():
    mint = {
        "name": "pool::mint", "entry_public": True,
        "effects": [{"type": "Asset", "delta": -1}, {"type": "Share", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    redeem = {
        "name": "pool::redeem", "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}, {"type": "Share", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    res = z3_qflia_attack_sequence([mint, redeem], "Coin", {"Asset": 5}, steps=5, timeout_ms=5000)
    assert res["verdict"] == "BOUNDED_NO_SOLUTION"


@requires_z3
def test_pkg162_z3_qflia_timeout_is_unknown_never_no_solution():
    # Hartes, fuer jeden Schritt UNSAT-Netz (Fee fehlt immer) mit 1-ms-Budget:
    # Z3 bricht ab -> UNKNOWN_TIMEOUT_OR_BUDGET, NIE ein NO_SOLUTION-Verdict.
    res = z3_qflia_attack_sequence(
        _z3_hard_fns(), "Loot", {"T0": 3}, steps=12, timeout_ms=1
    )
    assert res["verdict"] == "UNKNOWN_TIMEOUT_OR_BUDGET"
    assert "NO_SOLUTION" not in res["verdict"]
    # Mit echtem Budget bleibt die Aussage bound-relativ ehrlich (UNSAT bewiesen).
    res2 = z3_qflia_attack_sequence(
        _z3_hard_fns(), "Loot", {"T0": 3}, steps=6, timeout_ms=20000
    )
    assert res2["verdict"] == "BOUNDED_NO_SOLUTION"


@requires_z3
def test_pkg162_z3_qflia_sequence_cross_validated_by_v3_replay():
    fns = _swap_fns(with_faucet=True)
    res = z3_qflia_attack_sequence(fns, "Asset", {}, steps=4, timeout_ms=5000)
    assert res["verdict"] == "SOLUTION_FOUND"
    # Konkrete Sequenz, hoechstens 1 Transition pro Schritt (Laenge <= steps).
    assert 1 <= len(res["sequence"]) <= res["steps"]
    calls = {}
    for name in res["sequence"]:
        calls[name] = calls.get(name, 0) + 1
    replay = fire_sequence_v3(fns, calls, {})
    assert replay["firable"] is True
    assert replay["marking"]["Asset"] == res["final_marking"]["Asset"]


@requires_z3
def test_pkg162_z3_qflia_fully_qualified_types_distinct():
    faucet_b = {
        "name": "bridge::faucet", "entry_public": True,
        "effects": [{"type": "0xb::coin::Coin", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    res = z3_qflia_attack_sequence([faucet_b], "0xa::coin::Coin", {}, steps=2, timeout_ms=5000)
    assert res["verdict"] == "BOUNDED_NO_SOLUTION"
    res2 = z3_qflia_attack_sequence([faucet_b], "0xb::coin::Coin", {}, steps=2, timeout_ms=5000)
    assert res2["verdict"] == "SOLUTION_FOUND"
    assert res2["final_marking"]["0xb::coin::Coin"] == 1


@requires_z3
def test_pkg162_z3_qflia_step_bound_is_relative_not_absolute():
    # Kette T0->T1->T2->T3 braucht VIER Plaetze und DREI Feuerschritte: mit
    # steps=2 ist BOUNDED_NO_SOLUTION nur eine bound-relative Aussage; steps=3
    # findet die konkrete Sequenz aller drei Transitionen.
    res = z3_qflia_attack_sequence(_z3_chain_fns(), "T3", {"T0": 1}, steps=2, timeout_ms=5000)
    assert res["verdict"] == "BOUNDED_NO_SOLUTION"
    res2 = z3_qflia_attack_sequence(_z3_chain_fns(), "T3", {"T0": 1}, steps=3, timeout_ms=5000)
    assert res2["verdict"] == "SOLUTION_FOUND"
    assert res2["sequence"] == ["chain::step0", "chain::step1", "chain::step2"]


@requires_z3
def test_pkg162_z3_qflia_fail_closed_on_bad_inputs():
    with pytest.raises(ValueError):
        z3_qflia_attack_sequence([{"bad": "schema"}], "Asset", {}, steps=2)
    with pytest.raises(ValueError):
        z3_qflia_attack_sequence(_vault_fns(), "Asset", {}, steps=0)
    with pytest.raises(ValueError):
        z3_qflia_attack_sequence(_vault_fns(), "Asset", {}, steps=2, timeout_ms=0)
    with pytest.raises(ValueError):
        z3_qflia_attack_sequence(_vault_fns(), "Asset", {"Coin": -1}, steps=2)


def test_pkg162_p_invariants_le_conservation_separate_from_exact():
    mint = {
        "name": "pool::mint", "entry_public": True,
        "effects": [{"type": "Asset", "delta": -1}, {"type": "Share", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    redeem = {
        "name": "pool::redeem", "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}, {"type": "Share", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    # Erhaltung qualifiziert auch unter y^T C <= 0 (0 <= 0); die EXAKTE
    # Erhaltung y^T C = 0 bleibt conserved_combinations vorbehalten (getrennt).
    assert {"Asset": 1, "Share": 1} in p_invariants_le([mint, redeem])
    assert {"Asset": 1, "Share": 1} in conserved_combinations([mint, redeem])


def test_pkg162_p_invariants_le_allows_monotone_loss():
    burn = {
        "name": "vault::burn", "entry_public": True,
        "effects": [{"type": "Coin", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    # Erlaubter Verlust: y = {Coin: 1} mit y^T C = -1 <= 0 - die gewichtete
    # Markierung kann nur sinken, nie steigen.
    assert {"Coin": 1} in p_invariants_le([burn])


def test_pkg162_p_invariants_le_forbids_unbacked_creation():
    faucet = {
        "name": "vault::faucet", "entry_public": True,
        "effects": [{"type": "Coin", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    # Unterlegte Erzeugung (Coin aus dem Nichts): KEINE Invariante mit
    # Coin-Gewicht > 0 existiert - y^T M waere unbegrenzt steigerbar.
    assert p_invariants_le([faucet]) == []


def test_pkg162_p_invariants_le_reservoir_counterbooks_external_flows():
    mint = {
        "name": "pool::mint", "entry_public": True,
        "effects": [{"type": "Asset", "delta": -1}, {"type": "Share", "delta": 1}],
        "required_caps": [], "hot_potato_types": [],
    }
    redeem = {
        "name": "pool::redeem", "entry_public": True,
        "effects": [{"type": "Asset", "delta": 1}, {"type": "Share", "delta": -1}],
        "required_caps": [], "hot_potato_types": [],
    }
    # Externer Deposit ALS EIGENE SPALTE mit Reservoir-Gegenbuchung:
    # Reservoir -1 / Asset +1 haelt die Invariante {Asset, Share, Reservoir}.
    ext_counterbooked = {
        "name": "external::deposit",
        "effects": [{"type": "Reservoir", "delta": -1}, {"type": "Asset", "delta": 1}],
    }
    invs = p_invariants_le([mint, redeem], extra_columns=[ext_counterbooked])
    assert {"Asset": 1, "Share": 1, "Reservoir": 1} in invs
    # Nackter externer Zufluss OHNE Gegenbuchung bricht JEDE Asset-Invariante.
    ext_naked = {
        "name": "external::deposit",
        "effects": [{"type": "Asset", "delta": 1}],
    }
    assert p_invariants_le([mint, redeem], extra_columns=[ext_naked]) == []
    # Fail-closed auch fuer externe Spalten-Schemata.
    with pytest.raises(ValueError):
        p_invariants_le([mint], extra_columns=[{"name": "x", "effects": [{"type": "Asset"}]}])
