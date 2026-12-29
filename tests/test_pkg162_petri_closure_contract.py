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


def test_unknown_schema_fail_closed():
    bad = {"name": "x", "entry_public": True, "effects": [], "required_caps": [], "hot_potato_types": []}
    bad["effects"] = [{"type": "Asset"}]
    with pytest.raises(ValueError):
        attack_paths([bad], "Asset", attacker_caps=[])
    with pytest.raises(ValueError):
        hot_potato_prefilter([bad], {"x": 1})
    with pytest.raises(ValueError):
        hot_potato_prefilter(_vault_fns(), {"unknown::fn": 1})
