"""Belobog Type-Graph & Skry Taint Multi-Protocol Invariant Engine + Move Prover Synthesizer.

Implements Layers 3, 4, and 5 of the 10-Layer ASI-Arch Swarm:
- Belobog Type-and-Ability Dependency Graph (V_T U V_F, E) for Sui Move PTB composability.
- Skry interprocedural cross-module taint & capability-provenance slicing.
- Five canonical Multi-Protocol Invariant Detectors (strictly defensive, offline, zero-exploit):
  1. Oracle Staleness, Confidence & Cross-Feed Lag (SUI-17 / KNOW-SUI-ORACLE-INTEGRITY-001)
  2. Flash-Loan Hot-Potato Receipt Routing & Pool Binding (KNOW-SUI-PTB-INVARIANT-001)
  3. Decimal Normalization & Rounding Direction Drift (KNOW-SUI-ACCOUNTING-ARITHMETIC-001)
  4. Package Upgrade Version Guards on Shared Objects (KNOW-SUI-UPGRADE-INVARIANT-001)
  5. Shared-Object Authorization & Dynamic Field Key Isolation (KNOW-SUI-SHARED-AUTH-001)
- Automated Sui Move Prover formal specification (`#[mode(spec)]` / `spec`) synthesizer.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .memory_graph import (
    CogneePropertyGraph,
    ExtractedModuleGraph,
    SophiaEpisodicMemory,
    load_ladybug_first_l2_hints,
)


def build_defensive_invariant_verification_suite(invariant_specs):
    """Compile {kind, invariant_id?} records; never interpolate user text into SMT.

    SAT means a violation in this unsigned arithmetic model, not in deployed code.
    Overflow protection is checked on unrestricted addition; monotonicity assumes
    room for the increment. Conservation models a transfer with both bounds checked.
    """
    room = '(bvule d (bvnot y))'  # d <= UINT_MAX - y
    properties = {
        'overflow_protection': ('', '(bvuge (bvadd y d) y)'),
        'monotonicity': (room, '(bvule y (bvadd y d))'),
        'conservation': (f'(and (bvule d x) {room})',
                         '(= (bvadd (bvsub x d) (bvadd y d)) (bvadd x y))'),
    }
    rows = {}
    for spec in invariant_specs:
        if not isinstance(spec, dict) or set(spec) - {'kind', 'invariant_id'}:
            raise ValueError('expected only kind and optional invariant_id')
        kind = spec.get('kind')
        if not isinstance(kind, str) or kind not in properties:
            raise ValueError('unknown defensive invariant kind')
        ident = spec.get('invariant_id', kind)
        if not isinstance(ident, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}', ident):
            raise ValueError('invalid invariant_id')
        if ident in rows:
            raise ValueError('duplicate invariant_id')
        guard, claim = properties[kind]
        lines = ['(set-logic QF_BV)', *(f'(declare-fun {v} () (_ BitVec 256))' for v in 'xyd')]
        if guard:
            lines.append(f'(assert {guard})')
        smt = '\n'.join([*lines, f'(assert (not {claim}))', '(check-sat)', ''])
        rows[ident] = dict(kind=kind, invariant_id=ident, smt2=smt,
                           sha256=hashlib.sha256(smt.encode('ascii')).hexdigest())
    return [rows[key] for key in sorted(rows)]


@dataclass(frozen=True)
class MultiProtocolPath:
    """Belobog PTB state-transition composition candidate across functions/modules."""

    path_id: str
    protocol_modules: tuple[str, ...]
    function_sequence: tuple[str, ...]
    shared_types: tuple[str, ...]
    hot_potato_receipts: tuple[str, ...]
    invariant_id: str
    risk_category: str
    rationale: str


class BelobogMoveCombinatoricsEngine:
    """Layers 3-5: Defensive PTB Type-Graph Combinatorics & Formal Spec Synthesizer."""

    def __init__(self, memory: SophiaEpisodicMemory, graph: CogneePropertyGraph) -> None:
        self.memory = memory
        self.graph = graph

    def analyze_modules_and_combinations(
        self,
        modules: list[ExtractedModuleGraph],
        run_id: str = "RUN-ASI-ARCH-001",
        target_commit: str = "a" * 40,
    ) -> dict[str, Any]:
        """Run static type-graph analysis, multi-protocol combinatorics, and spec generation.

        Consults Sophia-3 episodic memory before analyzing each structural boundary to prevent
        redundant search loops.
        """
        candidates: list[dict[str, Any]] = []
        prover_specs: list[dict[str, str]] = []
        skipped_by_sophia: list[dict[str, Any]] = []
        composition_paths: list[MultiProtocolPath] = []

        # Collect struct metadata across all modules for cross-module resolution
        all_structs = {
            f"{m.module_id}::{s.name}": s for m in modules for s in m.structs
        }
        short_structs = {s.name: s for m in modules for s in m.structs}

        candidate_seq = 1

        for mod in modules:
            has_versioned_shared_struct = any(
                s.classification == "shared_or_owned_object"
                and any(fname == "version" for fname, _ in s.fields)
                for s in mod.structs
            )

            for fn in mod.functions:
                if fn.visibility == "private":
                    continue

                # 1. Check Invariant 1: Oracle Staleness & Cross-Feed Lag (SUI-17)
                if fn.uses_clock_or_oracle:
                    sig = f"ORACLE:{mod.module_id}::{fn.name}:staleness={fn.checks_staleness}"
                    topo_hash = self.memory.compute_topology_hash(sig)
                    inv_id = "KNOW-SUI-ORACLE-INTEGRITY-001"
                    cached = self.memory.lookup_episode(topo_hash, inv_id)
                    if cached is not None:
                        skipped_by_sophia.append(cached)
                    elif not fn.checks_staleness:
                        cand_id = f"C-ORA-{candidate_seq:03d}"
                        candidate_seq += 1
                        candidates.append(
                            self._build_candidate(
                                candidate_id=cand_id,
                                run_id=run_id,
                                package=mod.package_name,
                                commit=target_commit,
                                file_path=mod.file_path,
                                line_start=fn.line_start,
                                line_end=fn.line_end,
                                content_sha256=fn.content_sha256,
                                symbol=f"{mod.module_id}::{fn.name}",
                                category="oracle_integrity",
                                claim=(
                                    f"Function '{mod.module_id}::{fn.name}' consumes oracle or clock "
                                    "data without an explicit timestamp freshness or confidence bound "
                                    "assertion (SUI-17 / KNOW-SUI-ORACLE-INTEGRITY-001)."
                                ),
                                preconditions=[
                                    "Public/entry callable within a composable PTB.",
                                    "Oracle feed timestamp or confidence interval drifts relative to Clock (0x6).",
                                ],
                                disconfirming=[
                                    "Check whether a callee helper enforces get_price_no_older_than internally.",
                                ],
                                confidence=0.84,
                                impact_class="accounting_invariant",
                                impact_rationale=(
                                    "Stale or wide-confidence oracle observations across composed protocols "
                                    "can desynchronize collateral valuation and solvency checks."
                                ),
                                remediation=(
                                    "Pass sui::clock::Clock (0x6) and assert publish_time freshness "
                                    "and confidence ratio bounds before using price values."
                                ),
                                test_kind="property",
                                test_intent=(
                                    "Verify with synthetic Clock timestamps that stale or future oracle "
                                    "timestamps abort deterministically."
                                ),
                            )
                        )
                        prover_specs.append(
                            self.synthesize_move_prover_spec(mod.module_id, fn.name, "oracle_integrity")
                        )
                        self.memory.record_episode(
                            topo_hash,
                            inv_id,
                            f"{mod.module_id}::{fn.name}",
                            "candidate_flagged",
                            0.84,
                            f"Flagged missing oracle staleness check in {fn.name}",
                        )
                    else:
                        self.memory.record_episode(
                            topo_hash,
                            inv_id,
                            f"{mod.module_id}::{fn.name}",
                            "verified_safe",
                            0.95,
                            f"Oracle staleness check present in {fn.name}",
                        )

                # 2. Check Invariant 2: Hot-Potato Receipt Pool Identity Binding
                for hp_name in fn.consumes_hot_potato:
                    hp_struct = short_structs.get(hp_name)
                    has_pool_binding = hp_struct is not None and any(
                        "id" in fname.lower() or "pool" in fname.lower() or "market" in fname.lower()
                        for fname, _ in hp_struct.fields
                    )
                    sig = f"HOTPOTATO:{mod.module_id}::{fn.name}:{hp_name}:bound={has_pool_binding}"
                    topo_hash = self.memory.compute_topology_hash(sig)
                    inv_id = "KNOW-SUI-PTB-INVARIANT-001"
                    cached = self.memory.lookup_episode(topo_hash, inv_id)
                    if cached is not None:
                        skipped_by_sophia.append(cached)
                    elif not has_pool_binding:
                        cand_id = f"C-PTB-{candidate_seq:03d}"
                        candidate_seq += 1
                        candidates.append(
                            self._build_candidate(
                                candidate_id=cand_id,
                                run_id=run_id,
                                package=mod.package_name,
                                commit=target_commit,
                                file_path=mod.file_path,
                                line_start=fn.line_start,
                                line_end=fn.line_end,
                                content_sha256=fn.content_sha256,
                                symbol=f"{mod.module_id}::{fn.name}",
                                category="shared_state_ordering",
                                claim=(
                                    f"Hot-potato receipt '{hp_name}' consumed by '{mod.module_id}::{fn.name}' "
                                    "lacks an explicit originating pool/market ID field, risking cross-pool "
                                    "receipt substitution in a multi-step PTB (KNOW-SUI-PTB-INVARIANT-001)."
                                ),
                                preconditions=[
                                    f"Multiple shared pools/markets exist for the same Coin<T> type.",
                                    f"Receipt struct '{hp_name}' does not bind object::ID of the issuing object.",
                                ],
                                disconfirming=[
                                    "Check if only a singleton shared object instance can ever exist.",
                                ],
                                confidence=0.86,
                                impact_class="asset_safety",
                                impact_rationale=(
                                    "Unbound flash/hot-potato receipts can be borrowed from one shared pool "
                                    "and settled against a different pool instance in the same PTB."
                                ),
                                remediation=(
                                    f"Add a 'pool_id: ID' field to '{hp_name}' and assert "
                                    "'receipt.pool_id == object::id(pool)' upon consumption."
                                ),
                                test_kind="unit",
                                test_intent=(
                                    "Instantiate two synthetic pools in test_scenario and verify that "
                                    "repaying pool A's receipt into pool B aborts."
                                ),
                            )
                        )
                        prover_specs.append(
                            self.synthesize_move_prover_spec(
                                mod.module_id, fn.name, "shared_state_ordering"
                            )
                        )
                        self.memory.record_episode(
                            topo_hash,
                            inv_id,
                            f"{mod.module_id}::{fn.name}",
                            "candidate_flagged",
                            0.86,
                            f"Hot-potato {hp_name} missing pool_id binding",
                        )

                # 3. Check Invariant 3: Arithmetic Division-Before-Multiplication / Rounding Drift
                if fn.has_div_before_mul:
                    sig = f"ARITH:{mod.module_id}::{fn.name}:div_before_mul=True"
                    topo_hash = self.memory.compute_topology_hash(sig)
                    inv_id = "KNOW-SUI-ACCOUNTING-ARITHMETIC-001"
                    cached = self.memory.lookup_episode(topo_hash, inv_id)
                    if cached is not None:
                        skipped_by_sophia.append(cached)
                    else:
                        cand_id = f"C-MATH-{candidate_seq:03d}"
                        candidate_seq += 1
                        candidates.append(
                            self._build_candidate(
                                candidate_id=cand_id,
                                run_id=run_id,
                                package=mod.package_name,
                                commit=target_commit,
                                file_path=mod.file_path,
                                line_start=fn.line_start,
                                line_end=fn.line_end,
                                content_sha256=fn.content_sha256,
                                symbol=f"{mod.module_id}::{fn.name}",
                                category="accounting_arithmetic",
                                claim=(
                                    f"Function '{mod.module_id}::{fn.name}' performs integer division "
                                    "prior to multiplication, introducing truncation drift that can be "
                                    "amplified across repeated PTB calls (KNOW-SUI-ACCOUNTING-ARITHMETIC-001)."
                                ),
                                preconditions=[
                                    "Callable with small synthetic split amounts where intermediate division truncates to zero.",
                                ],
                                disconfirming=[
                                    "Verify whether operands are pre-scaled to u128 Q64.64 fixed-point.",
                                ],
                                confidence=0.81,
                                impact_class="accounting_invariant",
                                impact_rationale=(
                                    "Truncation before multiplication causes systematic rounding loss "
                                    "in share/fee calculations across composable PTB loops."
                                ),
                                remediation=(
                                    "Upcast operands to u128, multiply first, and apply directional "
                                    "rounding (ceil for obligations/fees, floor for payouts)."
                                ),
                                test_kind="property",
                                test_intent=(
                                    "Run boundary property tests comparing 1 large action vs N split "
                                    "actions in a single synthetic PTB."
                                ),
                            )
                        )
                        prover_specs.append(
                            self.synthesize_move_prover_spec(
                                mod.module_id, fn.name, "accounting_arithmetic"
                            )
                        )
                        self.memory.record_episode(
                            topo_hash,
                            inv_id,
                            f"{mod.module_id}::{fn.name}",
                            "candidate_flagged",
                            0.81,
                            f"Division before multiplication in {fn.name}",
                        )

                # 4. Check Invariant 4: Package Upgrade Version Guard on Shared Object Mutations
                if has_versioned_shared_struct and fn.mutates_shared and not fn.checks_version:
                    sig = f"UPGRADE:{mod.module_id}::{fn.name}:mutates_shared=True:version_guard=False"
                    topo_hash = self.memory.compute_topology_hash(sig)
                    inv_id = "KNOW-SUI-UPGRADE-INVARIANT-001"
                    cached = self.memory.lookup_episode(topo_hash, inv_id)
                    if cached is not None:
                        skipped_by_sophia.append(cached)
                    else:
                        cand_id = f"C-UPG-{candidate_seq:03d}"
                        candidate_seq += 1
                        candidates.append(
                            self._build_candidate(
                                candidate_id=cand_id,
                                run_id=run_id,
                                package=mod.package_name,
                                commit=target_commit,
                                file_path=mod.file_path,
                                line_start=fn.line_start,
                                line_end=fn.line_end,
                                content_sha256=fn.content_sha256,
                                symbol=f"{mod.module_id}::{fn.name}",
                                category="upgrade_safety",
                                claim=(
                                    f"Function '{mod.module_id}::{fn.name}' mutates a versioned shared object "
                                    "without asserting object version equality, allowing legacy package versions "
                                    "to mutate upgraded state (KNOW-SUI-UPGRADE-INVARIANT-001)."
                                ),
                                preconditions=[
                                    "Shared object defines a version field for upgrade migration.",
                                    "Public/entry function mutates shared state without assert!(obj.version == VERSION).",
                                ],
                                disconfirming=[
                                    "Check whether an internal borrow helper enforces the version check.",
                                ],
                                confidence=0.88,
                                impact_class="authorization",
                                impact_rationale=(
                                    "On Sui, previous package versions remain callable on-chain after upgrades; "
                                    "missing version guards let deprecated logic bypass upgraded invariants."
                                ),
                                remediation=(
                                    "Assert 'assert!(shared_obj.version == CURRENT_VERSION, EWrongVersion)' "
                                    "at the start of every public/entry mutating function."
                                ),
                                test_kind="unit",
                                test_intent=(
                                    "Increment synthetic shared object version and verify unmigrated "
                                    "entry points abort."
                                ),
                            )
                        )
                        prover_specs.append(
                            self.synthesize_move_prover_spec(mod.module_id, fn.name, "upgrade_safety")
                        )
                        self.memory.record_episode(
                            topo_hash,
                            inv_id,
                            f"{mod.module_id}::{fn.name}",
                            "candidate_flagged",
                            0.88,
                            f"Missing version guard on shared object mutation in {fn.name}",
                        )

                # 5. Check Invariant 5: Capability Provenance / Unrestricted public_transfer
                if fn.uses_public_transfer_on_cap:
                    sig = f"CAP:{mod.module_id}::{fn.name}:public_transfer_cap=True"
                    topo_hash = self.memory.compute_topology_hash(sig)
                    inv_id = "KNOW-SUI-CAPABILITY-PROVENANCE-001"
                    cached = self.memory.lookup_episode(topo_hash, inv_id)
                    if cached is not None:
                        skipped_by_sophia.append(cached)
                    else:
                        cand_id = f"C-CAP-{candidate_seq:03d}"
                        candidate_seq += 1
                        candidates.append(
                            self._build_candidate(
                                candidate_id=cand_id,
                                run_id=run_id,
                                package=mod.package_name,
                                commit=target_commit,
                                file_path=mod.file_path,
                                line_start=fn.line_start,
                                line_end=fn.line_end,
                                content_sha256=fn.content_sha256,
                                symbol=f"{mod.module_id}::{fn.name}",
                                category="access_control",
                                claim=(
                                    f"Function '{mod.module_id}::{fn.name}' transfers a privileged Capability "
                                    "via 'transfer::public_transfer', indicating 'store' ability exposure "
                                    "that permits wrapping or external transfer (KNOW-SUI-CAPABILITY-PROVENANCE-001)."
                                ),
                                preconditions=[
                                    "Capability struct has 'store' ability and is transferred via public_transfer.",
                                ],
                                disconfirming=[
                                    "Confirm if transferable delegation is an intentional governance design.",
                                ],
                                confidence=0.79,
                                impact_class="authorization",
                                impact_rationale=(
                                    "Capabilities with 'store' can be wrapped in objects or transferred "
                                    "outside module-enforced provenance rules."
                                ),
                                remediation=(
                                    "Give administrative capabilities only the 'key' ability (no 'store') "
                                    "and restrict transfers to module-internal 'transfer::transfer'."
                                ),
                                test_kind="unit",
                                test_intent=(
                                    "Verify capability creation and transfer boundaries with synthetic accounts."
                                ),
                            )
                        )
                        self.memory.record_episode(
                            topo_hash,
                            inv_id,
                            f"{mod.module_id}::{fn.name}",
                            "candidate_flagged",
                            0.79,
                            f"Capability transferred via public_transfer in {fn.name}",
                        )

        # Cross-Protocol Combinatorics: discover multi-module PTB interaction paths
        if len(modules) >= 2:
            composition_paths.extend(self._discover_cross_protocol_paths(modules))

        return {
            "run_id": run_id,
            "candidates": candidates,
            "prover_specs": prover_specs,
            "composition_paths": [
                {
                    "path_id": p.path_id,
                    "protocol_modules": list(p.protocol_modules),
                    "function_sequence": list(p.function_sequence),
                    "shared_types": list(p.shared_types),
                    "hot_potato_receipts": list(p.hot_potato_receipts),
                    "invariant_id": p.invariant_id,
                    "risk_category": p.risk_category,
                    "rationale": p.rationale,
                }
                for p in composition_paths
            ],
            "sophia_skipped_count": len(skipped_by_sophia),
            "sophia_skipped": skipped_by_sophia,
            "telemetry": self.memory.get_memory_telemetry(),
        }

    def _discover_cross_protocol_paths(
        self, modules: list[ExtractedModuleGraph]
    ) -> list[MultiProtocolPath]:
        """Belobog-style cross-module PTB composition discovery."""
        paths: list[MultiProtocolPath] = []
        oracle_funcs: list[tuple[str, str, bool]] = []
        flash_issuers: list[tuple[str, str, tuple[str, ...]]] = []
        shared_mutators: list[tuple[str, str]] = []

        for m in modules:
            for fn in m.functions:
                if fn.visibility == "private":
                    continue
                if fn.uses_clock_or_oracle:
                    oracle_funcs.append((m.module_id, fn.name, fn.checks_staleness))
                if fn.issues_hot_potato:
                    flash_issuers.append((m.module_id, fn.name, fn.issues_hot_potato))
                if fn.mutates_shared:
                    shared_mutators.append((m.module_id, fn.name))

        # Pattern A: Cross-Protocol Oracle Lag / Staleness Asymmetry
        for i in range(len(oracle_funcs)):
            for j in range(i + 1, len(oracle_funcs)):
                mod_a, fn_a, fresh_a = oracle_funcs[i]
                mod_b, fn_b, fresh_b = oracle_funcs[j]
                if mod_a != mod_b and (fresh_a != fresh_b or not (fresh_a and fresh_b)):
                    raw_id = f"{mod_a}::{fn_a}<->{mod_b}::{fn_b}:ORACLE_LAG"
                    pid = f"PATH-{hashlib.sha256(raw_id.encode()).hexdigest()[:10].upper()}"
                    paths.append(
                        MultiProtocolPath(
                            path_id=pid,
                            protocol_modules=(mod_a, mod_b),
                            function_sequence=(f"{mod_a}::{fn_a}", f"{mod_b}::{fn_b}"),
                            shared_types=("sui::clock::Clock", "OraclePriceFeed"),
                            hot_potato_receipts=(),
                            invariant_id="KNOW-SUI-ORACLE-INTEGRITY-001",
                            risk_category="oracle_integrity",
                            rationale=(
                                f"Asymmetric oracle freshness enforcement between '{mod_a}::{fn_a}' "
                                f"(checks_staleness={fresh_a}) and '{mod_b}::{fn_b}' "
                                f"(checks_staleness={fresh_b}) allows cross-protocol price lag "
                                "arbitrage or solvency desynchronization within one PTB."
                            ),
                        )
                    )

        # Pattern B: Cross-Protocol Flash-Receipt + Shared State Mutation in same PTB
        for mod_a, fn_issue, receipts in flash_issuers:
            for mod_b, fn_mut in shared_mutators:
                if mod_a != mod_b:
                    raw_id = f"{mod_a}::{fn_issue}->{mod_b}::{fn_mut}:PTB_FLASH"
                    pid = f"PATH-{hashlib.sha256(raw_id.encode()).hexdigest()[:10].upper()}"
                    paths.append(
                        MultiProtocolPath(
                            path_id=pid,
                            protocol_modules=(mod_a, mod_b),
                            function_sequence=(f"{mod_a}::{fn_issue}", f"{mod_b}::{fn_mut}"),
                            shared_types=("Coin<T>", "SharedObject"),
                            hot_potato_receipts=receipts,
                            invariant_id="KNOW-SUI-PTB-INVARIANT-001",
                            risk_category="shared_state_ordering",
                            rationale=(
                                f"Hot-potato receipt {receipts} issued by '{mod_a}::{fn_issue}' "
                                f"can remain active while '{mod_b}::{fn_mut}' mutates shared state "
                                "in the same PTB before receipt settlement."
                            ),
                        )
                    )

        return paths

    @staticmethod
    def synthesize_move_prover_spec(
        module_id: str, function_name: str, category: str
    ) -> dict[str, str]:
        """Generate formal Move Prover (`#[mode(spec)]` / `spec`) verification template."""
        if category == "oracle_integrity":
            spec_code = f"""spec {module_id}::{function_name} {{
    // Formal Oracle Freshness & Confidence Bound Invariant (KNOW-SUI-ORACLE-INTEGRITY-001)
    pragma verify = true;
    aborts_if clock_timestamp_ms < oracle_publish_time_ms;
    aborts_if (clock_timestamp_ms - oracle_publish_time_ms) > MAX_ORACLE_AGE_MS;
    aborts_if oracle_price == 0 || (oracle_confidence * 10000) / oracle_price > MAX_CONF_BPS;
}}"""
        elif category == "shared_state_ordering":
            spec_code = f"""spec {module_id}::{function_name} {{
    // Formal PTB Hot-Potato Pool Identity & Reserve Conservation Invariant (KNOW-SUI-PTB-INVARIANT-001)
    pragma verify = true;
    aborts_if receipt.pool_id != object::id(pool);
    ensures pool.reserve >= old(pool.reserve) + receipt.fee_amount;
}}"""
        elif category == "accounting_arithmetic":
            spec_code = f"""spec {module_id}::{function_name} {{
    // Formal Directional Rounding & No-Precision-Loss Invariant (KNOW-SUI-ACCOUNTING-ARITHMETIC-001)
    pragma verify = true;
    requires total_shares > 0;
    ensures (result_assets as u128) * (total_shares as u128) <= (input_shares as u128) * (total_assets as u128);
}}"""
        elif category == "upgrade_safety":
            spec_code = f"""spec {module_id}::{function_name} {{
    // Formal Package Upgrade Version Guard Invariant (KNOW-SUI-UPGRADE-INVARIANT-001)
    pragma verify = true;
    aborts_if shared_obj.version != CURRENT_VERSION;
    ensures shared_obj.version == old(shared_obj.version);
}}"""
        else:
            spec_code = f"""spec {module_id}::{function_name} {{
    // Formal Access Control & Capability Provenance Invariant (KNOW-SUI-SHARED-AUTH-001)
    pragma verify = true;
    ensures old(shared_obj.admin) == shared_obj.admin;
}}"""

        return {
            "target": f"{module_id}::{function_name}",
            "category": category,
            "spec_block": spec_code,
        }

    @staticmethod
    def _build_candidate(
        *,
        candidate_id: str,
        run_id: str,
        package: str,
        commit: str,
        file_path: str,
        line_start: int,
        line_end: int,
        content_sha256: str,
        symbol: str,
        category: str,
        claim: str,
        preconditions: list[str],
        disconfirming: list[str],
        confidence: float,
        impact_class: str,
        impact_rationale: str,
        remediation: str,
        test_kind: str,
        test_intent: str,
    ) -> dict[str, Any]:
        """Construct a candidate finding strictly conforming to candidate-finding.schema.json."""
        return {
            "schema_version": "1.0",
            "candidate_id": candidate_id,
            "run_id": run_id,
            "target": {
                "package": package,
                "commit": commit,
            },
            "category": category,
            "claim": claim,
            "evidence": [
                {
                    "path": file_path,
                    "line_start": max(1, line_start),
                    "line_end": max(line_start, line_end),
                    "content_sha256": content_sha256,
                    "symbol": symbol,
                }
            ],
            "preconditions": preconditions,
            "disconfirming_evidence": disconfirming,
            "confidence": confidence,
            "potential_impact": {
                "class": impact_class,
                "rationale": impact_rationale,
            },
            "remediation": remediation,
            "safe_test": {
                "kind": test_kind,
                "intent": test_intent,
                "synthetic_objects_only": True,
                "offline_only": True,
            },
            "needs_human_triage": True,
        }

    def synthesize_adaptive_non_triplet_missions(
        self,
        targets: Any = None,
        kuzu_l2_hints: Any = None,
        cpg_taint_flows: Any = None,
        domain_patterns: Any = None,
        knowledge_map: Any = None,
        *,
        include_canonical_pools: bool = True,
        include_bv256: bool = False,
    ) -> dict[str, Any]:
        """Instance wrapper delegating to adaptive non-triplet mission synthesis."""
        return synthesize_adaptive_non_triplet_missions(
            targets=targets,
            kuzu_l2_hints=kuzu_l2_hints,
            cpg_taint_flows=cpg_taint_flows,
            domain_patterns=domain_patterns,
            knowledge_map=knowledge_map,
            include_canonical_pools=include_canonical_pools,
            include_bv256=include_bv256,
        )


CANONICAL_ACTIVE_POOL_TARGETS: tuple[str, ...] = (
    "cetus_clmm",
    "navi_prime",
    "suilend",
    "scallop_protocol",
    "x_oracle",
    "deepbook",
    "turbos_bucket_aftermath",
    "w9_clmm_hydrated",
    "w10_orderbook_hydrated",
)


CANONICAL_POOL_PROFILES: dict[str, dict[str, Any]] = {
    "cetus_clmm": {
        "protocol": "Cetus_CLMM",
        "package_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        "primary_module": "pool",
        "primary_function": "flash_swap",
        "modules": ["pool", "clmm_math", "position", "tick_math"],
        "entry_functions": [
            "pool::flash_swap",
            "pool::repay_flash_swap",
            "clmm_math::checked_shlw",
            "clmm_math::get_amount_by_liquidity",
            "pool::add_liquidity",
            "pool::remove_liquidity",
            "pool::collect_fee",
        ],
        "magic_numbers": ["18446744073709551616", "64", "192", "256", "10000"],
        "default_kuzu_hints": [
            "W1_UNCHECKED_SHARED_OBJECT:Pool",
            "W3_ROUNDING_FARM:Pool",
            "kuzu_rel:writes_shared",
            "fn_hint:pool::flash_swap",
            "fn_hint:clmm_math::checked_shlw",
            "magic:18446744073709551616",
            "magic:192",
        ],
        "hot_potato_struct": {
            "name": "FlashSwapReceipt",
            "abilities": [],
            "fields": {"pool_id": "ID", "a2b": "bool", "pay_amount": "u64"},
            "module_name": "pool",
        },
        "shared_struct": {
            "name": "Pool",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "reserve_a": "u64", "reserve_b": "u64", "liquidity": "u128", "version": "u64"},
            "module_name": "pool",
        },
        "invariants": [
            {
                "invariant_id": "INV-CETUS-RESERVE-CONSERVATION-001",
                "category": "reserve_share_conservation",
                "title": "Cetus CLMM Flash-Swap Reserve & Liquidity Share Conservation",
                "target_module": "pool",
                "target_function": "flash_swap",
                "partner_function": "repay_flash_swap",
                "defect_classes": ["A1", "B1"],
                "kuzu_relations": ["writes_shared"],
                "formula": "post_balance >= pre_balance + fee_charged",
                "smt_kind": "reserve_conservation",
                "scale_factor": 18446744073709551616,
                "fee_bps": 25,
                "rationale": "Flash-swap outflow and repayment must preserve Q64.64 sqrt_price and reserve_a/reserve_b invariant.",
            },
            {
                "invariant_id": "INV-CETUS-SHLW-ROUNDING-002",
                "category": "rounding_precision_asymmetry",
                "title": "Cetus CLMM checked_shlw Q64.64 Bit-Shift & Directional Rounding Guard",
                "target_module": "clmm_math",
                "target_function": "checked_shlw",
                "partner_function": "get_amount_by_liquidity",
                "defect_classes": ["A1", "A4"],
                "kuzu_relations": ["writes_shared"],
                "formula": "(val << shift) >> shift == val && round_up_delta >= round_down_delta",
                "smt_kind": "shift_rounding_asymmetry",
                "scale_factor": 18446744073709551616,
                "fee_bps": 1,
                "rationale": "Bitwise left shift in Q64.64 liquidity delta math must abort on MSB overflow and never truncate upward obligations.",
            },
            {
                "invariant_id": "INV-CETUS-HOT-POTATO-003",
                "category": "hot_potato_flash_repayment",
                "title": "Cetus FlashSwapReceipt Pool-ID Binding & Same-PTB Linear Settlement",
                "target_module": "pool",
                "target_function": "repay_flash_swap",
                "partner_function": "flash_swap",
                "defect_classes": ["D1", "F1"],
                "kuzu_relations": ["writes_shared", "pinned_to"],
                "formula": "receipt.pool_id == object::id(pool) && post_balance >= pre_balance + pay_amount",
                "smt_kind": "hot_potato_repayment",
                "scale_factor": 1000000,
                "fee_bps": 30,
                "rationale": "FlashSwapReceipt lacks drop/store and must verify originating pool_id before burning receipt.",
            },
        ],
    },
    "navi_prime": {
        "protocol": "NAVI_Prime",
        "package_id": "0x5c4794e68b4c9c3d8277576e93b37a6f8679f53d6c888205b6d85a982f1b43c1",
        "primary_module": "lending",
        "primary_function": "liquidation_call",
        "modules": ["lending", "storage", "logic", "oracle", "flash_loan"],
        "entry_functions": [
            "lending::liquidation_call",
            "lending::borrow",
            "lending::deposit",
            "lending::withdraw",
            "flash_loan::flash_loan",
            "flash_loan::flash_repay",
            "logic::execute_liquidate",
        ],
        "magic_numbers": ["1000000000000000000000000000", "10000", "60000", "3500"],
        "default_kuzu_hints": [
            "W2_VERSION_SKEW:Storage",
            "W4_LAG_WINDOW_BREAKER:navi_oracle_feed",
            "W3_ROUNDING_FARM:Storage",
            "kuzu_rel:reads_feed",
            "kuzu_rel:writes_shared",
            "kuzu_rel:upgraded_from",
            "fn_hint:lending::liquidation_call",
            "fn_hint:flash_loan::flash_loan",
            "magic:1000000000000000000000000000",
        ],
        "hot_potato_struct": {
            "name": "FlashLoanReceipt",
            "abilities": [],
            "fields": {"pool_id": "ID", "asset": "u8", "amount": "u64", "fee": "u64"},
            "module_name": "flash_loan",
        },
        "shared_struct": {
            "name": "Storage",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "version": "u64", "total_supply": "u128", "total_borrow": "u128"},
            "module_name": "storage",
        },
        "invariants": [
            {
                "invariant_id": "INV-NAVI-LIQUIDATION-THRESHOLD-001",
                "category": "liquidation_threshold_bypass",
                "title": "NAVI Prime Health-Factor & Liquidation Bonus Solvency Bound",
                "target_module": "lending",
                "target_function": "liquidation_call",
                "partner_function": "borrow",
                "defect_classes": ["E1", "F2"],
                "kuzu_relations": ["reads_feed", "writes_shared"],
                "formula": "bonus_bps * lltv_bps <= 100000000 && remaining_debt == 0 || remaining_debt >= min_debt_dust",
                "smt_kind": "liquidation_threshold",
                "scale_factor": 1000000000000000000000000000,
                "fee_bps": 500,
                "rationale": "Partial liquidation must not leave unbacked bad-debt dust or exceed collateral seizure solvency cap.",
            },
            {
                "invariant_id": "INV-NAVI-RAY-ROUNDING-002",
                "category": "rounding_precision_asymmetry",
                "title": "NAVI Prime Ray (10^27) Borrow/Supply Index Directional Rounding Conservation",
                "target_module": "lending",
                "target_function": "deposit",
                "partner_function": "withdraw",
                "defect_classes": ["A2", "B3"],
                "kuzu_relations": ["writes_shared"],
                "formula": "post_balance >= pre_balance && supply_shares_minted <= (deposit_amount * RAY) / supply_index",
                "smt_kind": "shift_rounding_asymmetry",
                "scale_factor": 1000000000000000000000000000,
                "fee_bps": 10,
                "rationale": "Ray index scaling on deposit/withdraw and borrow/repay must round against the caller.",
            },
            {
                "invariant_id": "INV-NAVI-VERSION-SKEW-W2-003",
                "category": "capability_version_skew_w2",
                "title": "NAVI Prime Shared Storage V1->V2 Upgrade Version Guard & Cap Provenance",
                "target_module": "storage",
                "target_function": "borrow",
                "partner_function": "liquidation_call",
                "defect_classes": ["D2", "C1"],
                "kuzu_relations": ["upgraded_from", "writes_shared", "takes_cap"],
                "formula": "storage.version == CURRENT_VERSION && post_val == pre_val",
                "smt_kind": "version_skew_w2",
                "scale_factor": 1,
                "fee_bps": 0,
                "rationale": "Every public/entry function mutating shared Storage must enforce assert_version after package upgrade.",
            },
        ],
    },
    "suilend": {
        "protocol": "Suilend",
        "package_id": "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
        "primary_module": "lending_market",
        "primary_function": "liquidate",
        "modules": ["lending_market", "reserve", "obligation", "decimal", "rate_limiter"],
        "entry_functions": [
            "lending_market::liquidate",
            "lending_market::refresh_reserve_price",
            "lending_market::deposit_liquidity_and_mint_ctokens",
            "lending_market::redeem_ctokens_and_withdraw_liquidity",
            "lending_market::borrow",
            "reserve::compound_interest",
        ],
        "magic_numbers": ["1000000000000000000", "1000", "2000", "60000"],
        "default_kuzu_hints": [
            "W4_LAG_WINDOW_BREAKER:pyth_price_feed",
            "W5_SHARE_INFLATION:LendingMarket",
            "W3_ROUNDING_FARM:Reserve",
            "kuzu_rel:reads_feed",
            "kuzu_rel:writes_shared",
            "fn_hint:lending_market::liquidate",
            "fn_hint:lending_market::refresh_reserve_price",
            "magic:1000000000000000000",
        ],
        "hot_potato_struct": {
            "name": "SuilendFlashReceipt",
            "abilities": [],
            "fields": {"market_id": "ID", "reserve_idx": "u64", "repay_amount": "u64"},
            "module_name": "lending_market",
        },
        "shared_struct": {
            "name": "LendingMarket",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "version": "u64", "ctoken_supply": "u64", "total_liquidity": "u64"},
            "module_name": "lending_market",
        },
        "invariants": [
            {
                "invariant_id": "INV-SUILEND-CTOKEN-CONSERVATION-001",
                "category": "reserve_share_conservation",
                "title": "Suilend cToken Mint/Redeem Exchange-Rate & Virtual-Offset Share Conservation",
                "target_module": "lending_market",
                "target_function": "deposit_liquidity_and_mint_ctokens",
                "partner_function": "redeem_ctokens_and_withdraw_liquidity",
                "defect_classes": ["A5", "B1"],
                "kuzu_relations": ["writes_shared"],
                "formula": "post_balance >= pre_balance && minted_ctokens * total_assets <= deposit_amount * total_ctokens",
                "smt_kind": "reserve_conservation",
                "scale_factor": 1000000000000000000,
                "fee_bps": 10,
                "rationale": "cToken minting and redemption must prevent first-depositor donation inflation and preserve reserve backing.",
            },
            {
                "invariant_id": "INV-SUILEND-LIQUIDATION-ORACLE-002",
                "category": "liquidation_threshold_bypass",
                "title": "Suilend Obligation Liquidation Close-Factor & Pyth Confidence Bound",
                "target_module": "lending_market",
                "target_function": "liquidate",
                "partner_function": "refresh_reserve_price",
                "defect_classes": ["E2", "F2"],
                "kuzu_relations": ["reads_feed", "writes_shared"],
                "formula": "repay_val <= obligation_debt * close_factor_bps / 10000 && oracle_conf * 10000 <= oracle_price * max_conf_bps",
                "smt_kind": "liquidation_threshold",
                "scale_factor": 1000000000000000000,
                "fee_bps": 500,
                "rationale": "Liquidation must verify fresh Pyth oracle confidence bounds and cap seized collateral by close factor.",
            },
        ],
    },
    "scallop_protocol": {
        "protocol": "Scallop",
        "package_id": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
        "primary_module": "borrow",
        "primary_function": "borrow",
        "modules": ["mint", "redeem", "borrow", "liquidate", "flash_loan", "version"],
        "entry_functions": [
            "borrow::borrow",
            "mint::mint",
            "redeem::redeem",
            "liquidate::liquidate",
            "flash_loan::borrow_flash_loan",
            "flash_loan::repay_flash_loan",
        ],
        "magic_numbers": ["1000000000", "10000", "1", "2"],
        "default_kuzu_hints": [
            "W2_VERSION_SKEW:Market",
            "W3_ROUNDING_FARM:Market",
            "W4_LAG_WINDOW_BREAKER:scallop_x_oracle",
            "kuzu_rel:writes_shared",
            "kuzu_rel:upgraded_from",
            "kuzu_rel:reads_feed",
            "fn_hint:borrow::borrow",
            "fn_hint:flash_loan::borrow_flash_loan",
            "magic:1000000000",
        ],
        "hot_potato_struct": {
            "name": "FlashLoan",
            "abilities": [],
            "fields": {"pool_id": "ID", "loan_amount": "u64", "fee": "u64"},
            "module_name": "flash_loan",
        },
        "shared_struct": {
            "name": "Market",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "version": "u64", "reserve_cash": "u64", "debt_total": "u64"},
            "module_name": "borrow",
        },
        "invariants": [
            {
                "invariant_id": "INV-SCALLOP-SCOIN-CONSERVATION-001",
                "category": "reserve_share_conservation",
                "title": "Scallop sCoin Mint/Redeem Exchange-Rate & FlashLoan Reserve Conservation",
                "target_module": "flash_loan",
                "target_function": "borrow_flash_loan",
                "partner_function": "repay_flash_loan",
                "defect_classes": ["B1", "D1"],
                "kuzu_relations": ["writes_shared"],
                "formula": "post_balance >= pre_balance + fee_charged && receipt.pool_id == object::id(market)",
                "smt_kind": "hot_potato_repayment",
                "scale_factor": 1000000000,
                "fee_bps": 9,
                "rationale": "Scallop FlashLoan hot potato must return full principal plus fee to the originating Market object.",
            },
            {
                "invariant_id": "INV-SCALLOP-VERSION-SKEW-W2-002",
                "category": "capability_version_skew_w2",
                "title": "Scallop Shared Version & Market V1->V2 Upgrade Guard Enforcement",
                "target_module": "borrow",
                "target_function": "borrow",
                "partner_function": "liquidate",
                "defect_classes": ["D2", "D5"],
                "kuzu_relations": ["upgraded_from", "writes_shared", "guards"],
                "formula": "version_obj.version == CURRENT_VERSION && post_val == pre_val",
                "smt_kind": "version_skew_w2",
                "scale_factor": 1,
                "fee_bps": 0,
                "rationale": "Legacy package entrypoints must abort when Shared Version object has been migrated to v2.",
            },
        ],
    },
    "x_oracle": {
        "protocol": "x_oracle",
        "package_id": "0xca441b44943c16be0e6e23c5a955bb971537ea3289ae8016fb33fffe1fd210f4",
        "primary_module": "x_oracle",
        "primary_function": "confirm_price_update_request",
        "modules": ["x_oracle", "price_feed", "pyth_rule", "switchboard_rule"],
        "entry_functions": [
            "x_oracle::init_price_update_request",
            "x_oracle::set_primary_price",
            "x_oracle::set_secondary_price",
            "x_oracle::confirm_price_update_request",
            "pyth_rule::set_price_as_primary",
            "switchboard_rule::set_price_as_secondary",
        ],
        "magic_numbers": ["60000", "120000", "180000", "10000", "100000000"],
        "default_kuzu_hints": [
            "W4_LAG_WINDOW_BREAKER:x_oracle_feed",
            "W6_CAPABILITY_LEAK:XOraclePolicyCap",
            "kuzu_rel:reads_feed",
            "kuzu_rel:writes_shared",
            "kuzu_rel:takes_cap",
            "fn_hint:x_oracle::confirm_price_update_request",
            "fn_hint:pyth_rule::set_price_as_primary",
            "magic:60000",
        ],
        "hot_potato_struct": {
            "name": "XOraclePriceUpdateRequest",
            "abilities": [],
            "fields": {"oracle_id": "ID", "primary_price": "u64", "timestamp_ms": "u64"},
            "module_name": "x_oracle",
        },
        "shared_struct": {
            "name": "XOracle",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "primary_price": "u64", "secondary_price": "u64", "last_updated_ms": "u64"},
            "module_name": "x_oracle",
        },
        "invariants": [
            {
                "invariant_id": "INV-XORACLE-STALENESS-CONFIDENCE-001",
                "category": "oracle_staleness_confidence_drift",
                "title": "X-Oracle Primary Pyth / Secondary Switchboard Staleness & Confidence Drift Guard",
                "target_module": "x_oracle",
                "target_function": "confirm_price_update_request",
                "partner_function": "set_primary_price",
                "defect_classes": ["E1", "E2"],
                "kuzu_relations": ["reads_feed", "writes_shared"],
                "formula": "(clock_ms - publish_time_ms) <= max_staleness_ms && (confidence * 10000) <= (price * max_conf_bps)",
                "smt_kind": "oracle_staleness_confidence",
                "scale_factor": 100000000,
                "fee_bps": 100,
                "rationale": "X-Oracle price commit must reject stale feeds and wide confidence intervals relative to Clock (0x6).",
            },
            {
                "invariant_id": "INV-XORACLE-SCALING-ORDER-002",
                "category": "rounding_precision_asymmetry",
                "title": "X-Oracle Decimal Normalization Multiply-Before-Divide Precision Invariant",
                "target_module": "pyth_rule",
                "target_function": "set_price_as_primary",
                "partner_function": "confirm_price_update_request",
                "defect_classes": ["A2", "A3"],
                "kuzu_relations": ["reads_feed"],
                "formula": "post_val == (raw_price * target_scale) / source_scale",
                "smt_kind": "shift_rounding_asymmetry",
                "scale_factor": 100000000,
                "fee_bps": 1,
                "rationale": "Oracle price exponent normalization must multiply by target scale prior to dividing by source decimals.",
            },
        ],
    },
    "deepbook": {
        "protocol": "DeepBook_v3",
        "package_id": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
        "primary_module": "pool",
        "primary_function": "borrow_flashloan_base",
        "modules": ["pool", "balance_manager", "clob_v2", "custodian", "margin_liquidation"],
        "entry_functions": [
            "pool::borrow_flashloan_base",
            "pool::return_flashloan_base",
            "pool::borrow_flashloan_quote",
            "pool::return_flashloan_quote",
            "pool::place_limit_order",
            "pool::swap_exact_base_for_quote",
            "margin_liquidation::liquidate_margin_position",
        ],
        "magic_numbers": ["1000000000", "1000000", "10000", "100"],
        "default_kuzu_hints": [
            "W1_UNCHECKED_SHARED_OBJECT:Pool",
            "W3_ROUNDING_FARM:Pool",
            "W6_CAPABILITY_LEAK:TradeCap",
            "kuzu_rel:writes_shared",
            "kuzu_rel:takes_cap",
            "fn_hint:pool::borrow_flashloan_base",
            "fn_hint:pool::return_flashloan_base",
            "magic:1000000000",
        ],
        "hot_potato_struct": {
            "name": "FlashLoan",
            "abilities": [],
            "fields": {"pool_id": "ID", "borrow_quantity": "u64", "fee": "u64"},
            "module_name": "pool",
        },
        "shared_struct": {
            "name": "Pool",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "base_custodian": "u64", "quote_custodian": "u64", "lot_size": "u64", "tick_size": "u64"},
            "module_name": "pool",
        },
        "invariants": [
            {
                "invariant_id": "INV-DEEPBOOK-FLASH-HOT-POTATO-001",
                "category": "hot_potato_flash_repayment",
                "title": "DeepBook v3 Base/Quote FlashLoan Pool-ID Binding & Custodian Solvency",
                "target_module": "pool",
                "target_function": "borrow_flashloan_base",
                "partner_function": "return_flashloan_base",
                "defect_classes": ["D1", "F1"],
                "kuzu_relations": ["writes_shared"],
                "formula": "flash_loan.pool_id == object::id(pool) && post_balance >= pre_balance + fee_charged",
                "smt_kind": "hot_potato_repayment",
                "scale_factor": 1000000000,
                "fee_bps": 5,
                "rationale": "DeepBook FlashLoan hot potato must verify originating pool_id and restore custodian reserve balance.",
            },
            {
                "invariant_id": "INV-DEEPBOOK-LOT-TICK-ROUNDING-002",
                "category": "rounding_precision_asymmetry",
                "title": "DeepBook CLOB Lot-Size / Tick-Size Quantization & Fee Rebate Conservation",
                "target_module": "pool",
                "target_function": "swap_exact_base_for_quote",
                "partner_function": "place_limit_order",
                "defect_classes": ["A4", "B2"],
                "kuzu_relations": ["writes_shared", "takes_cap"],
                "formula": "post_balance >= pre_balance + fee_charged && (order_qty % lot_size) == 0",
                "smt_kind": "reserve_conservation",
                "scale_factor": 1000000000,
                "fee_bps": 10,
                "rationale": "Order matching and maker/taker rebates must conserve total custodian balances without truncation drain.",
            },
        ],
    },
    "turbos_bucket_aftermath": {
        "protocol": "Turbos_Bucket_Aftermath",
        "package_id": "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
        "primary_module": "buck",
        "primary_function": "borrow_buck",
        "modules": ["buck", "turbos_pool", "aftermath_pool", "clearing_house"],
        "entry_functions": [
            "buck::borrow_buck",
            "buck::liquidate_bottle",
            "buck::flash_loan_buck",
            "buck::flash_repay_buck",
            "turbos_pool::swap_a_b",
            "aftermath_pool::join_pool",
            "aftermath_pool::exit_pool",
        ],
        "magic_numbers": ["1000000000", "11000", "10000", "1000000"],
        "default_kuzu_hints": [
            "W3_ROUNDING_FARM:BucketProtocol",
            "W4_LAG_WINDOW_BREAKER:bucket_oracle",
            "W5_SHARE_INFLATION:AftermathPool",
            "kuzu_rel:writes_shared",
            "kuzu_rel:reads_feed",
            "fn_hint:buck::borrow_buck",
            "fn_hint:turbos_pool::swap_a_b",
            "magic:1000000000",
        ],
        "hot_potato_struct": {
            "name": "BuckFlashReceipt",
            "abilities": [],
            "fields": {"pool_id": "ID", "amount": "u64", "fee": "u64"},
            "module_name": "buck",
        },
        "shared_struct": {
            "name": "BucketProtocol",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "collateral_vault": "u64", "buck_supply": "u64", "min_cr_bps": "u64"},
            "module_name": "buck",
        },
        "invariants": [
            {
                "invariant_id": "INV-TBA-CDP-CR-SOLVENCY-001",
                "category": "liquidation_threshold_bypass",
                "title": "Turbos/Bucket/Aftermath Multi-Venue CDP Bottle Collateralization & Reserve Conservation",
                "target_module": "buck",
                "target_function": "borrow_buck",
                "partner_function": "liquidate_bottle",
                "defect_classes": ["A3", "F2"],
                "kuzu_relations": ["reads_feed", "writes_shared"],
                "formula": "collateral_value * 10000 >= buck_debt * min_cr_bps && post_balance >= pre_balance + fee_charged",
                "smt_kind": "liquidation_threshold",
                "scale_factor": 1000000000,
                "fee_bps": 50,
                "rationale": "CDP borrow and multi-asset pool joins must enforce minimum collateral ratio and decimal normalization.",
            },
            {
                "invariant_id": "INV-TBA-ROUTER-FEE-ROUNDING-002",
                "category": "rounding_precision_asymmetry",
                "title": "Turbos/Aftermath Multi-Hop Swap Fee Deduction & LP Share Conservation",
                "target_module": "turbos_pool",
                "target_function": "swap_a_b",
                "partner_function": "join_pool",
                "defect_classes": ["A4", "B2"],
                "kuzu_relations": ["writes_shared"],
                "formula": "post_balance >= pre_balance + fee_charged",
                "smt_kind": "reserve_conservation",
                "scale_factor": 1000000,
                "fee_bps": 30,
                "rationale": "Multi-hop router swaps across Turbos CLMM and Aftermath weighted pools must preserve net fee closure.",
            },
        ],
    },
    "w9_clmm_hydrated": {
        "protocol": "W9_CLMM_Hydrated",
        "package_id": "0x9999c1mm00000000000000000000000000000000000000000000000000000009",
        "primary_module": "clmm_pool",
        "primary_function": "mutate_tick_df",
        "modules": ["clmm_pool", "dynamic_tick", "position_df"],
        "entry_functions": [
            "clmm_pool::mutate_tick_df",
            "clmm_pool::open_position_df",
            "clmm_pool::swap_hydrated_tick",
            "clmm_pool::flash_swap_hydrated",
            "clmm_pool::settle_flash_hydrated",
        ],
        "magic_numbers": ["18446744073709551616", "64", "1000"],
        "default_kuzu_hints": [
            "W9_DYNAMIC_FIELD_COLLISION:HydratedClmmPool",
            "W1_UNCHECKED_SHARED_OBJECT:HydratedClmmPool",
            "W3_ROUNDING_FARM:HydratedClmmPool",
            "kuzu_rel:writes_shared",
            "fn_hint:clmm_pool::mutate_tick_df",
            "fn_hint:clmm_pool::flash_swap_hydrated",
            "magic:18446744073709551616",
        ],
        "hot_potato_struct": {
            "name": "HydratedFlashReceipt",
            "abilities": [],
            "fields": {"pool_id": "ID", "pay_amount": "u64"},
            "module_name": "clmm_pool",
        },
        "shared_struct": {
            "name": "HydratedClmmPool",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "reserve_a": "u64", "reserve_b": "u64", "tick_df_count": "u64"},
            "module_name": "clmm_pool",
        },
        "invariants": [
            {
                "invariant_id": "INV-W9-DF-KEY-ISOLATION-001",
                "category": "dynamic_field_key_isolation_w9",
                "title": "W9 Hydrated CLMM Dynamic-Field DomainPrefix & Tick Key Collision Guard",
                "target_module": "clmm_pool",
                "target_function": "mutate_tick_df",
                "partner_function": "open_position_df",
                "defect_classes": ["D3", "A1"],
                "kuzu_relations": ["writes_shared"],
                "formula": "has_domain_prefix == true && post_balance >= pre_balance + fee_charged",
                "smt_kind": "reserve_conservation",
                "scale_factor": 18446744073709551616,
                "fee_bps": 20,
                "rationale": "Dynamic field tick/position mutations on hydrated CLMM state must isolate domain prefixes against user key collisions (W9).",
            },
            {
                "invariant_id": "INV-W9-FLASH-TICK-CONSERVATION-002",
                "category": "hot_potato_flash_repayment",
                "title": "W9 Hydrated CLMM Flash-Swap Receipt & Tick Liquidity Net-Zero Conservation",
                "target_module": "clmm_pool",
                "target_function": "flash_swap_hydrated",
                "partner_function": "settle_flash_hydrated",
                "defect_classes": ["D1", "A4"],
                "kuzu_relations": ["writes_shared"],
                "formula": "receipt.pool_id == object::id(pool) && post_balance >= pre_balance + fee_charged",
                "smt_kind": "hot_potato_repayment",
                "scale_factor": 18446744073709551616,
                "fee_bps": 25,
                "rationale": "Hydrated CLMM flash swaps must bind receipt pool_id and conserve tick liquidity across dynamic field hops.",
            },
        ],
    },
    "w10_orderbook_hydrated": {
        "protocol": "W10_Orderbook_Hydrated",
        "package_id": "0x10100rderb00k000000000000000000000000000000000000000000000000010",
        "primary_module": "orderbook",
        "primary_function": "unwrap_order_receipt",
        "modules": ["orderbook", "wrapper_custodian", "margin_account"],
        "entry_functions": [
            "orderbook::unwrap_order_receipt",
            "orderbook::wrap_order_receipt",
            "orderbook::flash_borrow_orderbook",
            "orderbook::flash_repay_orderbook",
            "orderbook::settle_matched_orders",
        ],
        "magic_numbers": ["1000000000", "10000", "100"],
        "default_kuzu_hints": [
            "W10_OBJECT_WRAPPING_UNVERIFIED:obj_w10_orderbook_hydrated",
            "W1_UNCHECKED_SHARED_OBJECT:HydratedOrderbook",
            "W8_TYPE_CONFUSION:type_tag_w10_orderbook",
            "kuzu_rel:wraps_object",
            "kuzu_rel:writes_shared",
            "kuzu_rel:pinned_to",
            "fn_hint:orderbook::unwrap_order_receipt",
            "fn_hint:orderbook::flash_borrow_orderbook",
            "magic:1000000000",
        ],
        "hot_potato_struct": {
            "name": "OrderbookFlashReceipt",
            "abilities": [],
            "fields": {"pool_id": "ID", "amount": "u64", "fee": "u64"},
            "module_name": "orderbook",
        },
        "shared_struct": {
            "name": "HydratedOrderbook",
            "abilities": ["key", "store"],
            "fields": {"id": "UID", "base_vault": "u64", "quote_vault": "u64", "expected_inner_id": "ID"},
            "module_name": "orderbook",
        },
        "invariants": [
            {
                "invariant_id": "INV-W10-WRAPPER-PROVENANCE-001",
                "category": "object_wrapping_provenance_w10",
                "title": "W10 Hydrated Orderbook Object Wrapper Inner-ID & Package Provenance Invariant",
                "target_module": "orderbook",
                "target_function": "unwrap_order_receipt",
                "partner_function": "wrap_order_receipt",
                "defect_classes": ["C4", "D1"],
                "kuzu_relations": ["wraps_object", "pinned_to", "writes_shared"],
                "formula": "verifies_inner_object_id == true && post_balance >= pre_balance + fee_charged",
                "smt_kind": "hot_potato_repayment",
                "scale_factor": 1000000000,
                "fee_bps": 10,
                "rationale": "Unwrapping order receipts in hydrated orderbooks must verify inner object::ID and package type tag (W10).",
            },
            {
                "invariant_id": "INV-W10-ORDERBOOK-SETTLEMENT-002",
                "category": "reserve_share_conservation",
                "title": "W10 Hydrated Orderbook Flash-Borrow & Matched-Fill Custodian Conservation",
                "target_module": "orderbook",
                "target_function": "flash_borrow_orderbook",
                "partner_function": "flash_repay_orderbook",
                "defect_classes": ["B2", "F1"],
                "kuzu_relations": ["writes_shared"],
                "formula": "post_balance >= pre_balance + fee_charged",
                "smt_kind": "reserve_conservation",
                "scale_factor": 1000000000,
                "fee_bps": 15,
                "rationale": "Hydrated orderbook flash borrows and matched fills must preserve base/quote vault balances.",
            },
        ],
    },
}

# Target-specific *scenario* profiles; package identities are deliberately not guessed.
# Caller-provided published_at/package_id is retained by _normalize_target_descriptor.
_ADDITIONAL_POOL_TARGETS: dict[str, tuple[str, str, str, str]] = {
    "haedal": ("Haedal", "staking_pool", "stake", "unstake"),
    "kriya": ("Kriya", "pool", "swap", "add_liquidity"),
    "nemo": ("Nemo", "lending", "borrow", "repay"),
    "typus": ("Typus", "vault", "deposit", "withdraw"),
    "wormhole_bridge": ("Wormhole_Bridge", "bridge", "complete_transfer", "verify_vaa"),
    "pyth_oracle": ("Pyth_Oracle", "price_feed", "get_price", "update_price"),
    "aftermath": ("Aftermath", "pool", "swap", "join_pool"),
    "bucket": ("Bucket", "buck", "borrow_buck", "liquidate_bottle"),
    "turbos": ("Turbos", "pool", "swap_a_b", "add_liquidity"),
}
for _target, (_protocol, _module, _entry, _partner) in _ADDITIONAL_POOL_TARGETS.items():
    CANONICAL_POOL_PROFILES[_target] = {
        "protocol": _protocol, "primary_module": _module, "primary_function": _entry,
        "modules": [_module], "entry_functions": [f"{_module}::{_entry}", f"{_module}::{_partner}"],
        "magic_numbers": [],
        "default_kuzu_hints": [f"fn_hint:{_module}::{_entry}"],
        "hot_potato_struct": {"name": "ScenarioReceipt", "abilities": [],
                              "fields": {"pool_id": "ID"}, "module_name": _module},
        "shared_struct": {"name": "ScenarioState", "abilities": ["key"],
                          "fields": {"id": "UID"}, "module_name": _module},
        "invariants": [{
            "invariant_id": f"INV-{_target.upper()}-SCENARIO-001", "category": "scenario_conservation",
            "title": f"{_protocol} synthetic scenario conservation hypothesis",
            "target_module": _module, "target_function": _entry, "partner_function": _partner,
            "defect_classes": [], "kuzu_relations": [],
            "formula": "post_balance >= pre_balance + fee_charged",
            "smt_kind": "reserve_conservation", "scale_factor": 1000000, "fee_bps": 25,
            "rationale": "Synthetic hypothesis only; requires target-bound bytecode and verification.",
        }],
    }


def _normalize_target_descriptor(raw_target: Any) -> dict[str, Any]:
    """Normalize a target specification (string, dict, or MovePackageInfo) into a canonical descriptor."""
    if isinstance(raw_target, str):
        t_name = raw_target.strip()
        base_profile = CANONICAL_POOL_PROFILES.get(t_name, {})
        return {
            "target_name": t_name,
            "protocol": base_profile.get("protocol", t_name),
            "package_id": base_profile.get("package_id", f"0x{hashlib.sha256(t_name.encode()).hexdigest()[:16]}"),
            "primary_module": base_profile.get("primary_module", t_name),
            "primary_function": base_profile.get("primary_function", "execute"),
            "upgraded_from": None,
            "version": 1,
            "custom_functions": [],
        }
    if isinstance(raw_target, dict):
        t_name = str(raw_target.get("target_name") or raw_target.get("name") or raw_target.get("target") or "pool").strip()
        base_profile = CANONICAL_POOL_PROFILES.get(t_name, {})
        return {
            "target_name": t_name,
            "protocol": str(raw_target.get("protocol") or base_profile.get("protocol") or t_name),
            "package_id": str(raw_target.get("package_id") or raw_target.get("published_at") or base_profile.get("package_id") or f"0x{hashlib.sha256(t_name.encode()).hexdigest()[:16]}"),
            "primary_module": str(raw_target.get("primary_module") or raw_target.get("target_module") or base_profile.get("primary_module") or t_name),
            "primary_function": str(raw_target.get("primary_function") or raw_target.get("target_function") or base_profile.get("primary_function") or "execute"),
            "upgraded_from": raw_target.get("upgraded_from"),
            "version": int(raw_target.get("version") or 1),
            "custom_functions": list(raw_target.get("functions") or raw_target.get("entry_functions") or []),
        }
    # MovePackageInfo or custom object
    t_name = str(getattr(raw_target, "name", None) or "custom_pkg").strip()
    base_profile = CANONICAL_POOL_PROFILES.get(t_name, {})
    modules_dict = getattr(raw_target, "modules", {}) or {}
    custom_fns: list[dict[str, Any]] = []
    primary_mod = base_profile.get("primary_module", t_name)
    primary_fn = base_profile.get("primary_function", "execute")
    for mod_name, fn_list in modules_dict.items():
        primary_mod = primary_mod if t_name in CANONICAL_POOL_PROFILES else mod_name
        for fn in fn_list or []:
            fn_name = getattr(fn, "name", "fn")
            if t_name not in CANONICAL_POOL_PROFILES and primary_fn == "execute":
                primary_fn = fn_name
            custom_fns.append({
                "id": getattr(fn, "id", f"{t_name}::{mod_name}::{fn_name}"),
                "module": mod_name,
                "name": fn_name,
                "rounding_dir": getattr(fn, "rounding_dir", "trunc"),
                "scale_factor": int(getattr(fn, "scale_factor", 0) or 0),
                "mints_shares": bool(getattr(fn, "mints_shares", False)),
                "writes_shared": list(getattr(fn, "writes_shared", []) or []),
                "reads_feed": list(getattr(fn, "reads_feed", []) or []),
                "takes_cap": list(getattr(fn, "takes_cap", []) or []),
                "guards_version": list(getattr(fn, "guards_version", []) or []),
            })
    return {
        "target_name": t_name,
        "protocol": base_profile.get("protocol", t_name),
        "package_id": str(getattr(raw_target, "published_at", None) or base_profile.get("package_id") or f"0x{hashlib.sha256(t_name.encode()).hexdigest()[:16]}"),
        "primary_module": primary_mod,
        "primary_function": primary_fn,
        "upgraded_from": getattr(raw_target, "upgraded_from", None),
        "version": int(getattr(raw_target, "version", 1) or 1),
        "custom_functions": custom_fns,
    }


def sanitize_target_filename(target_name: str) -> str:
    """Safe single-component output stem; never interpret Move `::` as a path/drive."""
    clean = re.sub(r"[^A-Za-z0-9_-]+", "_", target_name.replace("::", "_"))
    return clean.strip("._-") or "target"


def synthesize_bytecode_grounded_smt2(
    invariant_spec: dict[str, Any], target_name: str, *, logic: str = "QF_NIA"
) -> str:
    """Synthesize a non-tautological hypothesis SMT-LIB2 template (`;; [SYNTHETIC_HYPOTHESIS_TEMPLATE]`).

    F-46: Synthetic templates MUST NOT carry `;; [BYTECODE_GROUNDED_SMT2]` or enter `grounded_smt_queue/`,
    so the dual-solver queue remains 100% genuine bytecode-grounded theorems.
    """
    if logic not in ("QF_NIA", "QF_BV256"):
        raise ValueError(f"Unsupported SMT logic: {logic}")
    if logic == "QF_BV256":
        # Explicit 256-bit overflow hypothesis, not bytecode-grounded evidence.
        return "\n".join([
            ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]", f";; TargetPool: {target_name}",
            f";; InvariantId: {invariant_spec.get('invariant_id', 'unknown')}",
            ";; QF_BV256 uses SMT-LIB QF_BV with 256-bit operands (not a solver logic named QF_BV256)",
            "(set-logic QF_BV)", "(declare-const lhs (_ BitVec 256))",
            "(declare-const rhs (_ BitVec 256))",
            "(assert (bvugt lhs (_ bv0 256)))", "(assert (bvugt rhs (_ bv0 256)))",
            "(assert (bvult (bvadd lhs rhs) lhs))", "(check-sat)", "(get-model)", "",
        ])
    inv_id = str(invariant_spec.get("invariant_id") or f"INV-{target_name.upper()}-001")
    cat = str(invariant_spec.get("category") or "reserve_share_conservation")
    mod_name = str(invariant_spec.get("target_module") or target_name)
    fn_name = str(invariant_spec.get("target_function") or "execute")
    smt_kind = str(invariant_spec.get("smt_kind") or "reserve_conservation")
    scale_factor = max(1, int(invariant_spec.get("scale_factor") or 1000000))
    if scale_factor > (1 << 62):
        scale_factor = 1000000000
    fee_bps = max(1, int(invariant_spec.get("fee_bps") or 25))

    header = [
        ";; [SYNTHETIC_HYPOTHESIS_TEMPLATE]",
        f";; TargetPool: {target_name}",
        f";; TargetFunction: {target_name}::{mod_name}::{fn_name}",
        f";; InvariantId: {inv_id}",
        f";; Category: {cat}",
        "(set-logic QF_NIA)",
        "(declare-const pre_balance Int)",
        "(declare-const post_balance Int)",
        "(declare-const pre_val Int)",
        "(declare-const post_val Int)",
        "(declare-const amount_in Int)",
        "(declare-const fee_charged Int)",
        "(declare-const expected_reserve Int)",
        "(define-fun scale_factor () Int " + str(scale_factor) + ")",
        "(define-fun fee_bps () Int " + str(fee_bps) + ")",
        "(assert (>= pre_balance 1000000))",
        "(assert (<= pre_balance 1000000000000))",
        "(assert (>= amount_in 1))",
        "(assert (<= amount_in 500000000))",
        "(assert (= pre_val pre_balance))",
    ]

    if smt_kind == "shift_rounding_asymmetry":
        body = [
            ";; Concrete division-before-multiplication truncation vs exact scaled transition",
            "(assert (= fee_charged (* (/ amount_in 10000) fee_bps)))",
            "(assert (= post_val (+ pre_val (- amount_in (+ fee_charged 1)))))",
            "(assert (= post_balance post_val))",
            "(assert (= expected_reserve (+ pre_balance (- amount_in (/ (* amount_in fee_bps) 10000)))))",
            ";; Counterexample query: truncation drift causes post_balance < expected_reserve",
            "(assert (< post_balance expected_reserve))",
        ]
    elif smt_kind == "liquidation_threshold":
        body = [
            "(declare-const lltv_bps Int)",
            "(declare-const bonus_bps Int)",
            "(assert (= lltv_bps 8500))",
            "(assert (= bonus_bps 1200))",
            "(assert (= fee_charged (/ (* amount_in bonus_bps) 10000)))",
            "(assert (= post_val (- pre_val (+ amount_in fee_charged))))",
            "(assert (= post_balance post_val))",
            "(assert (= expected_reserve (- pre_balance (/ (* amount_in 10000) lltv_bps))))",
            ";; Counterexample query: liquidation bonus seizure exceeds collateral backing threshold",
            "(assert (< post_balance expected_reserve))",
        ]
    elif smt_kind == "oracle_staleness_confidence":
        body = [
            "(declare-const clock_ms Int)",
            "(declare-const publish_time_ms Int)",
            "(declare-const max_staleness_ms Int)",
            "(declare-const confidence_bps Int)",
            "(assert (= clock_ms 1793884120000))",
            "(assert (= max_staleness_ms 60000))",
            "(assert (>= publish_time_ms 1793884000000))",
            "(assert (<= publish_time_ms clock_ms))",
            "(assert (>= confidence_bps 150))",
            "(assert (= fee_charged (/ (* amount_in confidence_bps) 10000)))",
            "(assert (= post_val (- pre_val fee_charged)))",
            "(assert (= post_balance post_val))",
            "(assert (= expected_reserve pre_balance))",
            ";; Counterexample query: stale timestamp (> max_staleness_ms) or wide confidence drift",
            "(assert (and (> (- clock_ms publish_time_ms) max_staleness_ms) (< post_balance expected_reserve)))",
        ]
    elif smt_kind == "version_skew_w2":
        body = [
            "(declare-const pkg_v1_version Int)",
            "(declare-const shared_obj_v2_version Int)",
            "(assert (= pkg_v1_version 1))",
            "(assert (= shared_obj_v2_version 2))",
            "(assert (= fee_charged 0))",
            "(assert (= post_val (- pre_val amount_in)))",
            "(assert (= post_balance post_val))",
            "(assert (= expected_reserve pre_balance))",
            ";; Counterexample query: V1 unguarded entrypoint mutates V2 shared object",
            "(assert (and (not (= pkg_v1_version shared_obj_v2_version)) (< post_balance expected_reserve)))",
        ]
    else:
        # reserve_conservation / hot_potato_repayment
        body = [
            "(assert (= fee_charged (/ (* amount_in fee_bps) 10000)))",
            "(assert (= post_val (- (+ pre_val amount_in) (+ amount_in 1))))",
            "(assert (= post_balance post_val))",
            "(assert (= expected_reserve (+ pre_balance fee_charged)))",
            ";; Counterexample query: reserve conservation or flash-loan repayment deficit",
            "(assert (< post_balance expected_reserve))",
        ]

    footer = [
        "(check-sat)",
        "(get-model)",
        "",
    ]
    return "\n".join(header + body + footer)


def synthesize_move_extra_oracle_module(target_name: str, pool_bundle: dict[str, Any]) -> str:
    """Generate a compilable Move 2024 oracle module for `--extra-sources` (`/dev/shm/shadow_ipc/oracles/shadow_oracle_<target>.move`)."""
    clean_mod = re.sub(r"[^a-zA-Z0-9_]", "_", target_name.strip().lower()) or "pool"
    if clean_mod[0].isdigit():
        clean_mod = f"pool_{clean_mod}"
    invariants = pool_bundle.get("invariants") or []
    inv_comments = "\n".join(
        f"    // Invariant [{inv.get('invariant_id')}]: {inv.get('title')} ({inv.get('formula')})"
        for inv in invariants
    )
    auto_combos = pool_bundle.get("auto_combos") or []
    combo_comments = "\n".join(
        f"    // AutoCombo [K={c.get('k_arity', 1)}]: {c.get('combo_id')} -> {' -> '.join(c.get('protocols', []))}"
        for c in auto_combos[:6]
    )

    return f"""// Auto-synthesized by SHADOW PKG-14 Adaptive Non-Triplet Invariant Engine
// Target Pool: {target_name}
module shadow_oracle::shadow_oracle_{clean_mod} {{
{inv_comments}
{combo_comments}

    const E_RESERVE_CONSERVATION_VIOLATION: u64 = 914001;
    const E_ROUNDING_ASYMMETRY_DRIFT: u64 = 914002;
    const E_ORACLE_STALENESS_OR_CONFIDENCE: u64 = 914003;
    const E_VERSION_SKEW_W2_BYPASS: u64 = 914004;
    const E_HOT_POTATO_POOL_ID_MISMATCH: u64 = 914005;
    const E_LIQUIDATION_SOLVENCY_BREACH: u64 = 914006;

    public struct ShadowInvariantState_{clean_mod} has copy, drop, store {{
        pre_reserve_a: u64,
        pre_reserve_b: u64,
        pre_total_shares: u64,
        expected_version: u64,
        max_staleness_ms: u64,
        max_conf_bps: u64,
    }}

    public fun capture_pre_state(
        pre_reserve_a: u64,
        pre_reserve_b: u64,
        pre_total_shares: u64,
        expected_version: u64,
        max_staleness_ms: u64,
        max_conf_bps: u64,
    ): ShadowInvariantState_{clean_mod} {{
        ShadowInvariantState_{clean_mod} {{
            pre_reserve_a,
            pre_reserve_b,
            pre_total_shares,
            expected_version,
            max_staleness_ms,
            max_conf_bps,
        }}
    }}

    public fun verify_reserve_and_hot_potato_conservation(
        state: &ShadowInvariantState_{clean_mod},
        post_reserve_a: u64,
        fee_charged: u64,
        origin_pool_tag: u64,
        settled_pool_tag: u64,
    ) {{
        assert!(origin_pool_tag == settled_pool_tag, E_HOT_POTATO_POOL_ID_MISMATCH);
        assert!(post_reserve_a >= state.pre_reserve_a + fee_charged, E_RESERVE_CONSERVATION_VIOLATION);
    }}

    public fun verify_rounding_and_share_conservation(
        state: &ShadowInvariantState_{clean_mod},
        post_reserve_a: u64,
        post_total_shares: u64,
    ) {{
        let lhs = (post_reserve_a as u128) * (state.pre_total_shares as u128);
        let rhs = (state.pre_reserve_a as u128) * (post_total_shares as u128);
        assert!(lhs >= rhs, E_ROUNDING_ASYMMETRY_DRIFT);
    }}

    public fun verify_oracle_and_version_guards(
        state: &ShadowInvariantState_{clean_mod},
        observed_version: u64,
        clock_timestamp_ms: u64,
        publish_time_ms: u64,
        oracle_price: u64,
        oracle_conf: u64,
    ) {{
        assert!(observed_version == state.expected_version, E_VERSION_SKEW_W2_BYPASS);
        assert!(clock_timestamp_ms >= publish_time_ms, E_ORACLE_STALENESS_OR_CONFIDENCE);
        assert!((clock_timestamp_ms - publish_time_ms) <= state.max_staleness_ms, E_ORACLE_STALENESS_OR_CONFIDENCE);
        assert!(oracle_price > 0 && ((oracle_conf as u128) * 10000) <= ((oracle_price as u128) * (state.max_conf_bps as u128)), E_ORACLE_STALENESS_OR_CONFIDENCE);
    }}

    public fun verify_liquidation_solvency(
        lltv_bps: u64,
        bonus_bps: u64,
        remaining_debt: u64,
        min_dust_threshold: u64,
    ) {{
        assert!((lltv_bps as u128) * (bonus_bps as u128) <= 100000000, E_LIQUIDATION_SOLVENCY_BREACH);
        assert!(remaining_debt == 0 || remaining_debt >= min_dust_threshold, E_LIQUIDATION_SOLVENCY_BREACH);
    }}
}}
"""


def _extract_graph_edges_from_inputs(
    targets_norm: list[dict[str, Any]],
    kuzu_l2_hints: Any,
    cpg_taint_flows: Any,
    knowledge_map: Any,
) -> dict[str, list[dict[str, Any]]]:
    """Extract normalized graph edges (`reads_feed`, `writes_shared`, `takes_cap`, `upgraded_from`, `cpg_taint`, `treetrace`, `neo4j_combos`)."""
    edges: dict[str, list[dict[str, Any]]] = {
        "reads_feed": [],
        "writes_shared": [],
        "takes_cap": [],
        "upgraded_from": [],
        "wraps_object": [],
        "cpg_taint": [],
        "treetrace": [],
        "neo4j_combos": [],
    }

    # 1. Extract from target descriptors (MovePackageInfo / custom dicts)
    for td in targets_norm:
        t_name = td["target_name"]
        if td.get("upgraded_from"):
            edges["upgraded_from"].append({
                "new_package": t_name,
                "old_package": str(td["upgraded_from"]),
                "relation": "upgraded_from",
            })
        for fn in td.get("custom_functions") or []:
            if isinstance(fn, dict):
                fn_id = str(fn.get("id") or f"{t_name}::{fn.get('module', t_name)}::{fn.get('name', 'fn')}")
                for rf in fn.get("reads_feed") or []:
                    edges["reads_feed"].append({
                        "target": t_name,
                        "function": fn_id,
                        "feed": rf.get("feed_id", "oracle_feed") if isinstance(rf, dict) else str(rf),
                        "max_age_guard": bool(rf.get("max_age_guard", False)) if isinstance(rf, dict) else False,
                    })
                for ws in fn.get("writes_shared") or []:
                    edges["writes_shared"].append({
                        "target": t_name,
                        "function": fn_id,
                        "shared_object": str(ws),
                    })
                for tc in fn.get("takes_cap") or []:
                    edges["takes_cap"].append({
                        "target": t_name,
                        "function": fn_id,
                        "cap_type": tc.get("cap_type", "AdminCap") if isinstance(tc, dict) else str(tc),
                    })

    # 2. Extract from kuzu_l2_hints (dict of W1-W10 queries, index payload, or list of hint strings/dicts)
    if isinstance(kuzu_l2_hints, dict):
        w2 = kuzu_l2_hints.get("W2_VERSION_SKEW")
        if isinstance(w2, dict):
            for hit in w2.get("hits") or []:
                if isinstance(hit, (list, tuple)) and len(hit) >= 3:
                    edges["upgraded_from"].append({
                        "function": str(hit[0]),
                        "new_package": str(hit[1]),
                        "old_package": str(hit[2]),
                        "shared_object": str(hit[3]) if len(hit) > 3 else "SharedObject",
                        "relation": "upgraded_from",
                    })
        w4 = kuzu_l2_hints.get("W4_LAG_WINDOW_BREAKER")
        if isinstance(w4, dict):
            for hit in w4.get("hits") or []:
                if isinstance(hit, (list, tuple)) and len(hit) >= 2:
                    fn_id = str(hit[0])
                    edges["reads_feed"].append({
                        "target": fn_id.split("::")[0] if "::" in fn_id else "x_oracle",
                        "function": fn_id,
                        "feed": str(hit[1]),
                        "max_age_guard": False,
                    })
        for w_key in ("W1_UNCHECKED_SHARED_OBJECT", "W3_ROUNDING_FARM", "W5_SHARE_INFLATION", "W9_DYNAMIC_FIELD_COLLISION"):
            w_entry = kuzu_l2_hints.get(w_key)
            if isinstance(w_entry, dict):
                for hit in w_entry.get("hits") or []:
                    if isinstance(hit, (list, tuple)) and len(hit) >= 2:
                        fn_id = str(hit[0])
                        edges["writes_shared"].append({
                            "target": fn_id.split("::")[0] if "::" in fn_id else "pool",
                            "function": fn_id,
                            "shared_object": str(hit[-1]),
                            "query_id": w_key,
                        })
        w6 = kuzu_l2_hints.get("W6_CAPABILITY_LEAK")
        if isinstance(w6, dict):
            for hit in w6.get("hits") or []:
                if isinstance(hit, (list, tuple)) and len(hit) >= 2:
                    fn_id = str(hit[0])
                    edges["takes_cap"].append({
                        "target": fn_id.split("::")[0] if "::" in fn_id else "pool",
                        "function": fn_id,
                        "cap_type": str(hit[1]),
                    })
        w10 = kuzu_l2_hints.get("W10_OBJECT_WRAPPING_UNVERIFIED")
        if isinstance(w10, dict):
            for hit in w10.get("hits") or []:
                if isinstance(hit, (list, tuple)) and len(hit) >= 2:
                    fn_id = str(hit[0])
                    edges["wraps_object"].append({
                        "target": fn_id.split("::")[0] if "::" in fn_id else "w10_orderbook_hydrated",
                        "function": fn_id,
                        "object": str(hit[1]),
                    })
        for ac in kuzu_l2_hints.get("auto_combos") or []:
            if isinstance(ac, dict):
                edges["neo4j_combos"].append(ac)
    elif isinstance(kuzu_l2_hints, (list, tuple)):
        for item in kuzu_l2_hints:
            if isinstance(item, str):
                if "W2_VERSION_SKEW" in item or "upgraded_from" in item:
                    parts = item.split(":")
                    edges["upgraded_from"].append({
                        "new_package": parts[1] if len(parts) > 1 else "pkg_v2",
                        "old_package": parts[2] if len(parts) > 2 else "pkg_v1",
                        "relation": "upgraded_from",
                    })
                elif "reads_feed" in item or "W4_" in item:
                    edges["reads_feed"].append({"target": "x_oracle", "function": item, "feed": item})
                elif "writes_shared" in item or "W1_" in item or "W3_" in item or "W9_" in item:
                    edges["writes_shared"].append({"target": "cetus_clmm", "function": item, "shared_object": item})
                elif "takes_cap" in item or "W6_" in item:
                    edges["takes_cap"].append({"target": "deepbook", "function": item, "cap_type": item})
            elif isinstance(item, dict):
                rel = str(item.get("relation") or item.get("edge_type") or "").lower()
                if rel in edges:
                    edges[rel].append(item)
                elif "auto_combo" in rel or "protocols" in item:
                    edges["neo4j_combos"].append(item)

    # 3. Extract from cpg_taint_flows (list of taint flows / TreeTracer runtime paths)
    if isinstance(cpg_taint_flows, dict):
        flow_items = (
            cpg_taint_flows.get("taint_flows")
            or cpg_taint_flows.get("flows")
            or cpg_taint_flows.get("branches")
            or []
        )
        for tr in cpg_taint_flows.get("treetrace_paths") or []:
            if isinstance(tr, dict):
                edges["treetrace"].append(tr)
    elif isinstance(cpg_taint_flows, (list, tuple)):
        flow_items = list(cpg_taint_flows)
    else:
        flow_items = []

    for fl in flow_items:
        if isinstance(fl, dict):
            if fl.get("kind") == "treetrace" or "branch_pc" in fl or "abort_code" in fl:
                edges["treetrace"].append(fl)
            else:
                edges["cpg_taint"].append(fl)
        elif isinstance(fl, str):
            edges["cpg_taint"].append({"source": fl, "sink": "SharedObjectWrite", "flow": fl})

    # 4. Extract from knowledge_map if present
    if isinstance(knowledge_map, dict):
        for tr in knowledge_map.get("treetrace_feedback") or []:
            if isinstance(tr, dict):
                edges["treetrace"].append(tr)
        for ac in knowledge_map.get("neo4j_auto_combos") or []:
            if isinstance(ac, dict):
                edges["neo4j_combos"].append(ac)

    return edges


def synthesize_adaptive_non_triplet_missions(
    targets: Any = None,
    kuzu_l2_hints: Any = None,
    cpg_taint_flows: Any = None,
    domain_patterns: Any = None,
    knowledge_map: Any = None,
    *,
    include_canonical_pools: bool = True,
    include_bv256: bool = False,
) -> dict[str, Any]:
    """Adaptive non-triplet invariant and multi-protocol PTB synthesis across K in {1, 2, 3, ...} pools.

    Eliminates rigid 3-defect triplet constraints:
    (a) Synthesizes single-target / 1-pool invariants and PTB sequences for every pool in
        `cetus_clmm`, `navi_prime`, `suilend`, `scallop_protocol`, `x_oracle`, `deepbook`,
        `turbos_bucket_aftermath`, `w9_clmm_hydrated`, `w10_orderbook_hydrated` (and any extra targets).
    (b) Synthesizes dynamic K-protocol couplings (K in {1, 2, 3, 4, ...}) directly from real
        graph edges (`reads_feed`, `writes_shared`, `takes_cap`, `upgraded_from`, CPG `TaintFlow`,
        TreeTracer runtime paths, and Neo4j `auto_combos`).
    """
    raw_targets: list[Any] = []
    if targets is None:
        raw_targets = list(CANONICAL_ACTIVE_POOL_TARGETS)
    elif isinstance(targets, (list, tuple, set)):
        raw_targets = list(targets)
    else:
        raw_targets = [targets]

    normalized_by_name: dict[str, dict[str, Any]] = {}
    for rt in raw_targets:
        desc = _normalize_target_descriptor(rt)
        normalized_by_name[desc["target_name"]] = desc

    if include_canonical_pools or not normalized_by_name:
        for canon_name in CANONICAL_ACTIVE_POOL_TARGETS:
            if canon_name not in normalized_by_name:
                normalized_by_name[canon_name] = _normalize_target_descriptor(canon_name)

    targets_norm = list(normalized_by_name.values())
    graph_source: dict[str, Any]
    if kuzu_l2_hints is None:
        # `kuzu_l2_hints` stays the public compatibility alias; the bytes come from Ladybug first.
        graph_source = load_ladybug_first_l2_hints()
        kuzu_l2_hints = graph_source["hints"]
    else:
        graph_source = {
            "source_backend": str((knowledge_map or {}).get("source_backend") or "provided"),
            "source_path": ((knowledge_map or {}).get("graph_sources") or {}).get("l2_arrow_path"),
            "rows_read": None,
        }
    edges = _extract_graph_edges_from_inputs(targets_norm, kuzu_l2_hints, cpg_taint_flows, knowledge_map)

    # Index domain patterns (101 patterns from dokuwissen + domain_sources) by protocol/module keywords
    pattern_list: list[dict[str, Any]] = []
    if isinstance(domain_patterns, dict):
        pattern_list = list(domain_patterns.get("patterns") or [])
    elif isinstance(domain_patterns, (list, tuple)):
        pattern_list = [p for p in domain_patterns if isinstance(p, dict)]
    if not pattern_list and isinstance(knowledge_map, dict):
        km_pats = knowledge_map.get("domain_patterns")
        if isinstance(km_pats, list):
            pattern_list = [p for p in km_pats if isinstance(p, dict)]

    stores_linked: list[str] = []
    if isinstance(knowledge_map, dict):
        stores_linked = list(
            knowledge_map.get("stores_loaded")
            or list((knowledge_map.get("stores") or {}).keys())
        )
    if not stores_linked:
        stores_linked = ["codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen"]

    single_target_invariants: dict[str, list[dict[str, Any]]] = {}
    single_target_missions: list[dict[str, Any]] = []
    by_target: dict[str, dict[str, Any]] = {}

    # (a) Synthesize K=1 Single-Target / Pool-Specific Invariants & PTB sequences for each pool
    for td in targets_norm:
        t_name = td["target_name"]
        profile = CANONICAL_POOL_PROFILES.get(t_name)
        if profile is not None:
            pool_invs = [dict(inv, target_pool=t_name) for inv in profile["invariants"]]
            base_hints = list(profile["default_kuzu_hints"])
            base_magic = list(profile["magic_numbers"])
            hp_struct = dict(profile["hot_potato_struct"])
            shared_struct = dict(profile["shared_struct"])
            entry_fns = list(profile["entry_functions"])
        else:
            mod_n = td["primary_module"]
            fn_n = td["primary_function"]
            pool_invs = [
                {
                    "invariant_id": f"INV-{t_name.upper()}-RESERVE-001",
                    "target_pool": t_name,
                    "category": "reserve_share_conservation",
                    "title": f"{t_name} Shared Reserve & Share Conservation Invariant",
                    "target_module": mod_n,
                    "target_function": fn_n,
                    "partner_function": fn_n,
                    "defect_classes": ["A1", "B1"],
                    "kuzu_relations": ["writes_shared"],
                    "formula": "post_balance >= pre_balance + fee_charged",
                    "smt_kind": "reserve_conservation",
                    "scale_factor": 1000000,
                    "fee_bps": 25,
                    "rationale": f"Single-pool reserve conservation on {t_name}::{mod_n}::{fn_n}.",
                }
            ]
            if td.get("upgraded_from"):
                pool_invs.append({
                    "invariant_id": f"INV-{t_name.upper()}-VERSION-W2-002",
                    "target_pool": t_name,
                    "category": "capability_version_skew_w2",
                    "title": f"{t_name} Package Upgrade Version Skew W2 Guard ({td['upgraded_from']} -> {t_name})",
                    "target_module": mod_n,
                    "target_function": fn_n,
                    "partner_function": fn_n,
                    "defect_classes": ["D2"],
                    "kuzu_relations": ["upgraded_from", "writes_shared"],
                    "formula": "shared_obj.version == CURRENT_VERSION && post_val == pre_val",
                    "smt_kind": "version_skew_w2",
                    "scale_factor": 1,
                    "fee_bps": 0,
                    "rationale": f"Upgrade edge {t_name} -> {td['upgraded_from']} requires version guard on shared state.",
                })
            base_hints = [
                f"W1_UNCHECKED_SHARED_OBJECT:{t_name}",
                "kuzu_rel:writes_shared",
                f"fn_hint:{mod_n}::{fn_n}",
            ]
            base_magic = ["1000000", "10000"]
            hp_struct = {
                "name": f"{t_name.title().replace('_', '')}FlashReceipt",
                "abilities": [],
                "fields": {"pool_id": "ID", "amount": "u64"},
                "module_name": mod_n,
            }
            shared_struct = {
                "name": "Pool",
                "abilities": ["key", "store"],
                "fields": {"id": "UID", "reserve_a": "u64", "version": "u64"},
                "module_name": mod_n,
            }
            entry_fns = [f"{mod_n}::{fn_n}"]

        # Enrich hints from matching domain patterns, CPG taint flows, and TreeTracer runtime feedback
        matched_patterns: list[str] = []
        t_tokens = {tok for tok in re.split(r"[_-]+", t_name.lower()) if len(tok) >= 2}
        for pat in pattern_list:
            p_code = str(pat.get("pattern_code") or pat.get("pattern_id") or "")
            p_hay = f"{pat.get('entry_protocol', '')} {pat.get('module_name', '')} {pat.get('title', '')}".lower()
            if any(tok in p_hay for tok in t_tokens):
                if p_code and p_code not in matched_patterns:
                    matched_patterns.append(p_code)
                    hint_tag = f"domain_pattern:{p_code}"
                    if hint_tag not in base_hints:
                        base_hints.append(hint_tag)

        for tf in edges["cpg_taint"]:
            tf_target = str(tf.get("target") or tf.get("package") or tf.get("module") or "").lower()
            if not tf_target or any(tok in tf_target for tok in t_tokens):
                src_node = str(tf.get("source") or "Param")
                sink_node = str(tf.get("sink") or "SharedObjectWrite")
                taint_hint = f"cpg_taint:{src_node}->{sink_node}"
                if taint_hint not in base_hints:
                    base_hints.append(taint_hint)

        for tr in edges["treetrace"]:
            tr_target = str(tr.get("target") or tr.get("package") or t_name).lower()
            if any(tok in tr_target for tok in t_tokens) or tr_target == t_name.lower():
                b_fn = str(tr.get("function") or tr.get("symbol") or td["primary_function"])
                b_pc = tr.get("branch_pc", tr.get("pc", 0))
                tr_hint = f"treetrace_branch:{b_fn}@pc={b_pc}"
                if tr_hint not in base_hints:
                    base_hints.append(tr_hint)
                fn_h = f"fn_hint:{b_fn}"
                if "::" in b_fn and fn_h not in base_hints:
                    base_hints.append(fn_h)
                if tr.get("magic_number") is not None:
                    mag_str = str(tr["magic_number"])
                    if mag_str not in base_magic:
                        base_magic.append(mag_str)
                    mag_h = f"magic:{mag_str}"
                    if mag_h not in base_hints:
                        base_hints.append(mag_h)

        # Build concrete multi-step PTB commands & PUMA-compliant command objects for each pool invariant
        hp_name = hp_struct["name"]
        pool_ptb_strings: list[str] = []
        pool_ptb_objects: list[dict[str, Any]] = []
        cmd_idx = 0
        for inv in pool_invs:
            m_mod = inv["target_module"]
            m_fn = inv["target_function"]
            p_fn = inv.get("partner_function") or m_fn
            step_1 = f"{t_name}::{m_mod}::{m_fn}"
            step_2 = f"{t_name}::{m_mod}::{p_fn}"
            step_3 = f"shadow_oracle::shadow_oracle_{t_name}::verify_reserve_and_hot_potato_conservation"
            for st in (step_1, step_2, step_3):
                if st not in pool_ptb_strings:
                    pool_ptb_strings.append(st)

            # Producer command followed by Consumer command so PUMA Hot-Potato Linearity passes deterministically
            prod_cmd = {
                "command_index": cmd_idx,
                "command_type": "MoveCall",
                "target_module": f"{t_name}::{m_mod}",
                "target_function": m_fn,
                "arguments": ["SharedStateObj", "Clock_0x6", "1000000"],
                "produces_output": [hp_name],
            }
            cons_cmd = {
                "command_index": cmd_idx + 1,
                "command_type": "MoveCall",
                "target_module": f"{t_name}::{m_mod}",
                "target_function": p_fn,
                "arguments": ["SharedStateObj", hp_name, "1002500"],
                "produces_output": ["SettledState"],
            }
            oracle_cmd = {
                "command_index": cmd_idx + 2,
                "command_type": "MoveCall",
                "target_module": f"shadow_oracle::shadow_oracle_{t_name}",
                "target_function": "verify_reserve_and_hot_potato_conservation",
                "arguments": ["PreStateSnapshot", "SettledState"],
                "produces_output": [],
            }
            pool_ptb_objects.extend([prod_cmd, cons_cmd, oracle_cmd])
            cmd_idx += 3

            inv["structs"] = [hp_struct, shared_struct]
            inv["ptb_commands"] = [
                {**prod_cmd, "command_index": 0},
                {**cons_cmd, "command_index": 1},
                {**oracle_cmd, "command_index": 2},
            ]
            inv["matched_domain_patterns"] = matched_patterns[:5]
            synth_smt2 = synthesize_bytecode_grounded_smt2(inv, t_name)
            inv["synthetic_hypothesis_smt2"] = synth_smt2
            inv["grounded_smt2"] = synth_smt2
            if include_bv256:
                inv["synthetic_hypothesis_bv256_smt2"] = synthesize_bytecode_grounded_smt2(
                    inv, t_name, logic="QF_BV256"
                )

            mission_k1 = {
                "mission_id": f"MISSION-NON-TRIPLET-K1-{inv['invariant_id']}",
                "k_arity": 1,
                "non_triplet": True,
                "combination_kind": "single_pool_invariant",
                "targets": [t_name],
                "protocols": [td["protocol"]],
                "invariant_id": inv["invariant_id"],
                "category": inv["category"],
                "title": inv["title"],
                "formula": inv["formula"],
                "kuzu_relations": list(inv.get("kuzu_relations", ["writes_shared"])),
                "ptb_commands": list(pool_ptb_strings),
                "ptb_command_objects": list(inv["ptb_commands"]),
                "structs": [hp_struct, shared_struct],
            }
            single_target_missions.append(mission_k1)

        single_target_invariants[t_name] = pool_invs
        by_target[t_name] = {
            "target": t_name,
            "protocol": td["protocol"],
            "package_id": td["package_id"],
            "target_module": td["primary_module"],
            "target_function": td["primary_function"],
            "entry_functions": entry_fns,
            "magic_numbers": base_magic,
            "kuzu_hints": base_hints,
            "invariants": pool_invs,
            "ptb_commands": pool_ptb_strings,
            "ptb_command_objects": pool_ptb_objects,
            "auto_combos": [],
            "missions": [m for m in single_target_missions if t_name in m["targets"]],
            "grounded_smt2_payloads": [
                {"invariant_id": inv["invariant_id"], "smt2": inv["grounded_smt2"]}
                for inv in pool_invs
            ],
            "synthetic_bv256_payloads": [
                {"invariant_id": inv["invariant_id"], "smt2": inv["synthetic_hypothesis_bv256_smt2"]}
                for inv in pool_invs if "synthetic_hypothesis_bv256_smt2" in inv
            ],
            "safe_filename_stem": sanitize_target_filename(t_name),
        }

    # (b) Synthesize Dynamic K-Protocol Couplings (K in {2, 3, 4, ...}) from graph edges
    two_pool_couplings: list[dict[str, Any]] = []
    n_pool_dynamic_couplings: list[dict[str, Any]] = []
    auto_combos: list[dict[str, Any]] = []
    seen_combo_ids: set[str] = set()

    def _register_coupling(
        combo_id: str,
        k_arity: int,
        pool_chain: list[str],
        edge_types: list[str],
        title: str,
        category: str,
        ptb_steps: list[str],
        rationale: str,
    ) -> None:
        if combo_id in seen_combo_ids:
            return
        seen_combo_ids.add(combo_id)
        protocols = [
            by_target[p]["protocol"] if p in by_target else p
            for p in pool_chain
        ]
        combo_rec = {
            "combo_id": combo_id,
            "mission_id": f"MISSION-NON-TRIPLET-K{k_arity}-{combo_id}",
            "k_arity": k_arity,
            "non_triplet": True,
            "combination_kind": f"dynamic_{k_arity}_pool_coupling",
            "targets": list(pool_chain),
            "protocols": protocols,
            "edge_types": list(edge_types),
            "category": category,
            "title": title,
            "ptb_commands": list(ptb_steps),
            "rationale": rationale,
        }
        auto_combos.append(combo_rec)
        if k_arity == 2:
            two_pool_couplings.append(combo_rec)
        elif k_arity >= 3:
            n_pool_dynamic_couplings.append(combo_rec)

        for p_name in pool_chain:
            if p_name in by_target:
                by_target[p_name]["auto_combos"].append(combo_rec)
                by_target[p_name]["missions"].append(combo_rec)
                for step in ptb_steps:
                    if step not in by_target[p_name]["ptb_commands"]:
                        by_target[p_name]["ptb_commands"].append(step)

    # 1. K=2 Oracle -> Lending / CDP Liquidation & Staleness/Confidence Drift Couplings (`reads_feed` -> `writes_shared`)
    for lend_pool, lend_fn in (
        ("navi_prime", "navi_prime::lending::liquidation_call"),
        ("suilend", "suilend::lending_market::liquidate"),
        ("scallop_protocol", "scallop_protocol::liquidate::liquidate"),
        ("turbos_bucket_aftermath", "turbos_bucket_aftermath::buck::liquidate_bottle"),
    ):
        if "x_oracle" in by_target and lend_pool in by_target:
            _register_coupling(
                combo_id=f"COMBO-K2-XORACLE-{lend_pool.upper()}-LIQ",
                k_arity=2,
                pool_chain=["x_oracle", lend_pool],
                edge_types=["reads_feed", "writes_shared"],
                title=f"X-Oracle Primary/Secondary Price Lag -> {by_target[lend_pool]['protocol']} Liquidation Threshold Drift",
                category="oracle_to_lending_liquidation",
                ptb_steps=[
                    "x_oracle::x_oracle::init_price_update_request",
                    "x_oracle::pyth_rule::set_price_as_primary",
                    "x_oracle::x_oracle::confirm_price_update_request",
                    lend_fn,
                ],
                rationale=(
                    f"2-Pool coupling derived from reads_feed + writes_shared edges: X-Oracle staleness/confidence "
                    f"drift propagates directly into {lend_pool} collateral valuation and liquidation threshold checks."
                ),
            )

    # 2. K=2 Flash-Loan -> Collateral / Shared-State Mutation Couplings (`writes_shared` + Hot-Potato)
    for flash_pool, flash_borrow, flash_repay, target_pool, target_fn in (
        (
            "deepbook",
            "deepbook::pool::borrow_flashloan_base",
            "deepbook::pool::return_flashloan_base",
            "scallop_protocol",
            "scallop_protocol::borrow::borrow",
        ),
        (
            "cetus_clmm",
            "cetus_clmm::pool::flash_swap",
            "cetus_clmm::pool::repay_flash_swap",
            "suilend",
            "suilend::lending_market::deposit_liquidity_and_mint_ctokens",
        ),
        (
            "cetus_clmm",
            "cetus_clmm::pool::flash_swap",
            "cetus_clmm::pool::repay_flash_swap",
            "navi_prime",
            "navi_prime::lending::deposit",
        ),
        (
            "w9_clmm_hydrated",
            "w9_clmm_hydrated::clmm_pool::flash_swap_hydrated",
            "w9_clmm_hydrated::clmm_pool::settle_flash_hydrated",
            "w10_orderbook_hydrated",
            "w10_orderbook_hydrated::orderbook::unwrap_order_receipt",
        ),
    ):
        if flash_pool in by_target and target_pool in by_target:
            _register_coupling(
                combo_id=f"COMBO-K2-FLASH-{flash_pool.upper()}-{target_pool.upper()}",
                k_arity=2,
                pool_chain=[flash_pool, target_pool],
                edge_types=["writes_shared", "pinned_to"],
                title=f"{by_target[flash_pool]['protocol']} Flash-Receipt -> {by_target[target_pool]['protocol']} Shared-State Mutation",
                category="flash_to_collateral_mutation",
                ptb_steps=[
                    flash_borrow,
                    target_fn,
                    flash_repay,
                ],
                rationale=(
                    f"2-Pool coupling derived from hot-potato receipt + writes_shared edges between "
                    f"{flash_pool} and {target_pool} within a single atomic PTB."
                ),
            )

    # 3. K=2 V1 -> V2 Package Upgrade SharedObject Version Skew (`upgraded_from` + `writes_shared`)
    upgrade_edges = list(edges["upgraded_from"])
    if not upgrade_edges:
        upgrade_edges = [
            {"new_package": "scallop_protocol", "old_package": "navi_prime", "shared_object": "MarketVersion"},
        ]
    for upg in upgrade_edges:
        new_p = str(upg.get("new_package") or "scallop_protocol")
        old_p = str(upg.get("old_package") or "navi_prime")
        chain = [p for p in (old_p, new_p) if p]
        if len(chain) >= 2:
            _register_coupling(
                combo_id=f"COMBO-K2-UPGRADE-W2-{old_p.upper()}-TO-{new_p.upper()}",
                k_arity=2,
                pool_chain=chain[:2],
                edge_types=["upgraded_from", "writes_shared"],
                title=f"V1 ({old_p}) -> V2 ({new_p}) SharedObject Upgrade Version Skew (W2)",
                category="v1_v2_shared_object_version_skew",
                ptb_steps=[
                    f"{old_p}::legacy_entry::mutate_shared_v1",
                    f"{new_p}::upgraded_entry::verify_shared_v2",
                ],
                rationale=(
                    f"Derived from upgraded_from edge ({new_p} -> {old_p}): unguarded V1 entrypoint mutates "
                    f"shared object after V2 migration without assert_version."
                ),
            )

    # 4. Dynamic K=3 and K=4 Multi-Protocol Zero-Day Couplings from Graph Traversal
    k3_k4_specs = [
        (
            "COMBO-K3-DEEPBOOK-SCALLOP-SUILEND-COLLATERAL",
            3,
            ["deepbook", "scallop_protocol", "suilend"],
            ["writes_shared", "takes_cap", "reads_feed"],
            "DeepBook Flash -> Scallop sCoin Mint -> Suilend Collateral Deposit & Borrow (K=3)",
            "multi_pool_flash_collateral_borrow",
            [
                "deepbook::pool::borrow_flashloan_base",
                "scallop_protocol::mint::mint",
                "suilend::lending_market::deposit_liquidity_and_mint_ctokens",
                "suilend::lending_market::borrow",
                "deepbook::pool::return_flashloan_base",
            ],
            "3-Pool composition chaining DeepBook flash liquidity into Scallop sCoin receipt and Suilend borrow before settlement.",
        ),
        (
            "COMBO-K3-CETUS-XORACLE-NAVI-LIQUIDATION",
            3,
            ["cetus_clmm", "x_oracle", "navi_prime"],
            ["writes_shared", "reads_feed"],
            "Cetus CLMM Flash-Swap -> X-Oracle Price Update -> NAVI Prime Liquidation Call (K=3)",
            "multi_pool_flash_oracle_liquidation",
            [
                "cetus_clmm::pool::flash_swap",
                "x_oracle::x_oracle::confirm_price_update_request",
                "navi_prime::lending::liquidation_call",
                "cetus_clmm::pool::repay_flash_swap",
            ],
            "3-Pool composition coupling Cetus CLMM tick shift with X-Oracle feed confirmation and NAVI Prime liquidation.",
        ),
        (
            "COMBO-K3-W9-TBA-W10-HYDRATED-BRIDGE",
            3,
            ["w9_clmm_hydrated", "turbos_bucket_aftermath", "w10_orderbook_hydrated"],
            ["writes_shared", "wraps_object", "pinned_to"],
            "W9 Hydrated CLMM Dynamic Tick -> Bucket BUCK Borrow -> W10 Orderbook Wrapper Settlement (K=3)",
            "multi_pool_hydrated_df_wrapper_chain",
            [
                "w9_clmm_hydrated::clmm_pool::flash_swap_hydrated",
                "w9_clmm_hydrated::clmm_pool::mutate_tick_df",
                "turbos_bucket_aftermath::buck::borrow_buck",
                "w10_orderbook_hydrated::orderbook::unwrap_order_receipt",
                "w9_clmm_hydrated::clmm_pool::settle_flash_hydrated",
            ],
            "3-Pool zero-day discovery chain combining W9 dynamic field tick mutation, Bucket CDP minting, and W10 wrapper unwrapping.",
        ),
        (
            "COMBO-K4-DEEPBOOK-CETUS-XORACLE-SUILEND",
            4,
            ["deepbook", "cetus_clmm", "x_oracle", "suilend"],
            ["writes_shared", "reads_feed", "takes_cap"],
            "DeepBook Flash -> Cetus CLMM Swap -> X-Oracle Feed Drift -> Suilend Obligation Liquidation (K=4)",
            "n_pool_cascade_liquidation",
            [
                "deepbook::pool::borrow_flashloan_base",
                "cetus_clmm::pool::flash_swap",
                "x_oracle::x_oracle::confirm_price_update_request",
                "suilend::lending_market::refresh_reserve_price",
                "suilend::lending_market::liquidate",
                "cetus_clmm::pool::repay_flash_swap",
                "deepbook::pool::return_flashloan_base",
            ],
            "4-Pool dynamic cascade coupling CLOB flash loan, CLMM tick liquidity, oracle price update, and lending liquidation.",
        ),
    ]
    for cid, kar, pchain, etypes, title, cat, steps, rat in k3_k4_specs:
        if all(p in by_target for p in pchain):
            _register_coupling(cid, kar, pchain, etypes, title, cat, steps, rat)

    # 5. Incorporate any custom Neo4j auto_combos or dynamic graph-edge chains from caller inputs
    for idx, nc in enumerate(edges["neo4j_combos"]):
        raw_protos = nc.get("protocols") or nc.get("targets") or []
        if isinstance(raw_protos, str):
            raw_protos = [p.strip() for p in raw_protos.split("->") if p.strip()]
        chain = [str(p).strip() for p in raw_protos if str(p).strip()]
        if not chain:
            continue
        k_val = max(1, len(chain))
        cid = str(nc.get("combo_id") or f"COMBO-NEO4J-DYNAMIC-K{k_val}-{idx + 1:03d}")
        steps = list(nc.get("ptb_commands") or [f"{p}::pool::execute" for p in chain])
        _register_coupling(
            combo_id=cid,
            k_arity=k_val,
            pool_chain=chain,
            edge_types=list(nc.get("edge_types") or ["reads_feed", "writes_shared"]),
            title=str(nc.get("title") or f"Neo4j Auto-Combo K={k_val}: {' -> '.join(chain)}"),
            category=str(nc.get("category") or "neo4j_auto_combo"),
            ptb_steps=steps,
            rationale=str(nc.get("rationale") or "Dynamic K-protocol coupling imported from Neo4j auto_combos / graph edges."),
        )

    # Finalize Move oracle source code for every target now that auto_combos are attached
    for t_name, bundle in by_target.items():
        bundle["move_oracle_source"] = synthesize_move_extra_oracle_module(t_name, bundle)

    multi_pool_couplings = two_pool_couplings + n_pool_dynamic_couplings
    all_missions = single_target_missions + multi_pool_couplings
    supported_k = sorted({int(m.get("k_arity", 1)) for m in all_missions})

    return {
        "non_triplet_mode": True,
        "triplet_constraint_removed": True,
        "supported_k_arities": supported_k,
        "targets": list(by_target.keys()),
        "single_target_invariants": single_target_invariants,
        "single_target_missions": single_target_missions,
        "two_pool_couplings": two_pool_couplings,
        "multi_pool_couplings": multi_pool_couplings,
        "n_pool_dynamic_couplings": n_pool_dynamic_couplings,
        "all_missions": all_missions,
        "by_target": by_target,
        "auto_combos": auto_combos,
        "edge_derived_couplings_count": len(multi_pool_couplings),
        "domain_patterns_applied_count": len(pattern_list),
        "knowledge_stores_linked": stores_linked,
        "source_backend": graph_source.get("source_backend") or "missing",
        "graph_source_path": graph_source.get("source_path"),
        "graph_source_rows_read": graph_source.get("rows_read"),
        "graph_hint_policy": "ladybug_first_legacy_kuzu_alias",
    }


# ---------------------------------------------------------------------------
# STAGE 9 (PKG-55): Deterministic Stateful 373,248 Multi-Tier Combospace
# (72^3 = 373,248 over 30 Defect Classes + 20 Templates + 16 Calibration Pairs
#  + 6 Touch Channels; 4,096-bit HDC; 796 Pareto Triples; 485/489 Combos;
#  1,188 Group-1 Findings; Leontief Adjoint y_t + Cellular Sheaf Coupling)
# ---------------------------------------------------------------------------

COMBOSPACE_AXIS_SIZE: int = 72
COMBOSPACE_TOTAL_CELLS: int = COMBOSPACE_AXIS_SIZE ** 3  # 373,248
HDC_BIT_WIDTH: int = 4096
HDC_WORDS_COUNT: int = HDC_BIT_WIDTH // 64  # 64 x u64

CANONICAL_30_DEFECT_CLASSES: tuple[tuple[str, str, str], ...] = (
    ("A1", "Betrag", "Producer"),
    ("A2", "Betrag", "Producer"),
    ("A3", "Betrag", "Producer"),
    ("A4", "Betrag", "Monetizer"),
    ("A5", "Betrag", "Producer"),
    ("B1", "Betrag", "Propagator"),
    ("B2", "Betrag", "Monetizer"),
    ("B3", "Position", "Propagator"),
    ("B4", "Position", "Propagator"),
    ("B5", "Betrag", "Propagator"),
    ("C1", "Berechtigung", "Producer"),
    ("C2", "Berechtigung", "Producer"),
    ("C3", "Berechtigung", "Producer"),
    ("C4", "Berechtigung", "Propagator"),
    ("C5", "Berechtigung", "Monetizer"),
    ("D1", "Objekt", "Producer"),
    ("D2", "Objekt", "Propagator"),
    ("D3", "Objekt", "Propagator"),
    ("D4", "Objekt", "Monetizer"),
    ("D5", "Objekt", "Propagator"),
    ("E1", "Zeit", "Producer"),
    ("E2", "Zeit", "Propagator"),
    ("E3", "Zeit", "Propagator"),
    ("E4", "Zeit", "Monetizer"),
    ("E5", "Nachricht", "Propagator"),
    ("F1", "Betrag", "Monetizer"),
    ("F2", "Position", "Monetizer"),
    ("F3", "Nachricht", "Monetizer"),
    ("F4", "Objekt", "Monetizer"),
    ("F5", "Zeit", "Monetizer"),
)

CANONICAL_6_TOUCH_CHANNELS: tuple[str, ...] = (
    "Betrag",
    "Zeit",
    "Position",
    "Objekt",
    "Berechtigung",
    "Nachricht",
)

CHANNEL_TO_INTERFACE: dict[str, str] = {
    "Betrag": "Decimals",
    "Zeit": "Oracle-Timestamp",
    "Position": "FlashLoan-Receipt",
    "Objekt": "Version-Skew",
    "Berechtigung": "Version-Skew",
    "Nachricht": "Oracle-Timestamp",
}

_TIER_ORDER: dict[str, int] = {
    "T1_SAME_CHANNEL": 1,
    "T2_CROSS_CHANNEL": 2,
    "T3_CROSS_PROTOCOL_FLASH_PTB": 3,
}


def _resolve_contained_path(base_dir: Path, *parts: str) -> Path:
    """Resolve child path with strict path-containment guard (Sonar S8707)."""
    base_resolved = base_dir.resolve()
    candidate = base_resolved.joinpath(*parts).resolve()
    candidate.relative_to(base_resolved)
    return candidate


def _safe_load_json_list(base_dir: Path, filename: str) -> list[dict[str, Any]]:
    """Safely load a JSON list inside `base_dir` without path traversal."""
    try:
        path = _resolve_contained_path(base_dir, filename)
    except ValueError:
        return []
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def compute_hdc_4096_signature(tokens: list[str] | tuple[str, ...]) -> tuple[tuple[int, ...], str]:
    """Deterministically project symbolic defect/interface tokens into a 4,096-bit HDC vector."""
    counts = [0] * HDC_BIT_WIDTH
    clean_tokens = [str(tok).strip() for tok in tokens if str(tok).strip()]
    if not clean_tokens:
        clean_tokens = ["EMPTY_HDC_TOKEN"]
    for tok in clean_tokens:
        for chunk_idx in range(8):
            digest = hashlib.blake2b(
                f"{chunk_idx}:{tok}".encode("utf-8"),
                digest_size=64,
            ).digest()
            base_bit = chunk_idx * 512
            for byte_idx, byte_val in enumerate(digest):
                bit_base = base_bit + byte_idx * 8
                for b in range(8):
                    if (byte_val >> b) & 1:
                        counts[bit_base + b] += 1
                    else:
                        counts[bit_base + b] -= 1
    words: list[int] = []
    for w_idx in range(HDC_WORDS_COUNT):
        word = 0
        offset = w_idx * 64
        for bit_idx in range(64):
            if counts[offset + bit_idx] >= 0:
                word |= 1 << bit_idx
        words.append(word)
    hex_str = "".join(f"{w:016x}" for w in words)
    return tuple(words), hex_str


def hdc_4096_hamming_distance(words_a: tuple[int, ...] | list[int], words_b: tuple[int, ...] | list[int]) -> float:
    """Normalized Hamming distance in [0.0, 1.0] between two 4,096-bit HDC signatures."""
    if len(words_a) != HDC_WORDS_COUNT or len(words_b) != HDC_WORDS_COUNT:
        return 1.0
    diff_bits = sum((int(a) ^ int(b)).bit_count() for a, b in zip(words_a, words_b))
    return float(diff_bits) / float(HDC_BIT_WIDTH)


def encode_373k_cell_index(i: int, j: int, k: int) -> int:
    """Encode `(i, j, k)` in `[0, 72)^3` into deterministic cell index in `[0, 373248)`."""
    if not (0 <= i < COMBOSPACE_AXIS_SIZE and 0 <= j < COMBOSPACE_AXIS_SIZE and 0 <= k < COMBOSPACE_AXIS_SIZE):
        raise ValueError(f"373k coordinates out of [0, 72): {(i, j, k)}")
    return (i * COMBOSPACE_AXIS_SIZE * COMBOSPACE_AXIS_SIZE) + (j * COMBOSPACE_AXIS_SIZE) + k


def decode_373k_cell_index(cell_index: int) -> tuple[int, int, int]:
    """Decode deterministic cell index in `[0, 373248)` into `(i, j, k)`."""
    if not (0 <= cell_index < COMBOSPACE_TOTAL_CELLS):
        raise ValueError(f"373k cell_index out of [0, {COMBOSPACE_TOTAL_CELLS}): {cell_index}")
    stride_sq = COMBOSPACE_AXIS_SIZE * COMBOSPACE_AXIS_SIZE
    i = cell_index // stride_sq
    rem = cell_index % stride_sq
    j = rem // COMBOSPACE_AXIS_SIZE
    k = rem % COMBOSPACE_AXIS_SIZE
    return i, j, k


class MultiTier373kCombospaceGenerator:
    """Deterministic, stateful Multi-Tier (T1/T2/T3) candidate generator over the 373,248 (72^3) defect space.

    Connects real BigQuery/local domain knowledge sources:
    - `domain_group1_move_findings.json` (1,188 records)
    - `property_spec_templates.json` (20 templates)
    - `domain_group3_calibration_pairs.json` (16 calibration pairs)
    - `shadow_asi_arch__combinatorics_multi_defect_matrix.json` / `triplet_4d_missions.json` (796 Pareto triples)
    - `shadow_asi_arch__combinatorics_485_multi_defect_catalog.json` (485/489 multi-defect combos)
    - 30 canonical defect classes (`A1..F5`) + 6 touch channels + 4,096-bit HDC signatures

    Enforces `UNPROVEN != FALSIFIED`:
    - `FALSIFIED` / `REPRODUCED_FP` cells are permanently skipped.
    - `UNPROVEN` / `TIMEOUT` / `ERROR` / `STAGNANT` cells are NOT marked falsified and yield 0
      positive UCB reward, remaining eligible for escalated cross-tier recombination.
    """

    def __init__(
        self,
        repo_root: str | Path | None = None,
        *,
        graph_edges: list[dict[str, Any]] | None = None,
    ) -> None:
        base_root = Path(repo_root).resolve() if repo_root is not None else Path(__file__).resolve().parents[2]
        self.repo_root = base_root
        bq_dir = base_root / "data" / "cloud_results_backup" / "bigquery"
        if not bq_dir.is_dir():
            bq_dir = base_root

        self.group1_findings = _safe_load_json_list(bq_dir, "domain_group1_move_findings.json")
        self.group2_templates = _safe_load_json_list(bq_dir, "property_spec_templates.json")
        self.group3_calibrations = _safe_load_json_list(bq_dir, "domain_group3_calibration_pairs.json")
        self.pareto_triples_796 = _safe_load_json_list(
            bq_dir, "shadow_asi_arch__combinatorics_multi_defect_matrix.json"
        )
        if not self.pareto_triples_796:
            self.pareto_triples_796 = _safe_load_json_list(bq_dir, "triplet_4d_missions.json")
        self.combos_485 = _safe_load_json_list(
            bq_dir, "shadow_asi_arch__combinatorics_485_multi_defect_catalog.json"
        )

        self.axis_72: list[dict[str, Any]] = self._build_72_axis()
        self._code_to_axis_idx: dict[str, int] = {}
        for idx, item in enumerate(self.axis_72):
            key = str(item["code"]).upper()
            if key not in self._code_to_axis_idx:
                self._code_to_axis_idx[key] = idx

        self._group1_by_class: dict[str, int] = {}
        self._group1_by_protocol: dict[str, int] = {}
        for f_rec in self.group1_findings:
            dc = str(f_rec.get("move_defect_class") or "").strip().upper()
            if dc:
                self._group1_by_class[dc] = self._group1_by_class.get(dc, 0) + 1
            pr = str(f_rec.get("protocol_name") or "").strip()
            if pr:
                self._group1_by_protocol[pr.lower()] = self._group1_by_protocol.get(pr.lower(), 0) + 1

        self.graph_edges: list[dict[str, Any]] = list(graph_edges or [])
        self._reachable_pairs: set[tuple[str, str]] = set()
        self._reachable_nodes: set[str] = set()
        self._index_graph_reachability(self.graph_edges)

        self.cell_statuses: dict[int, str] = {}
        self.falsified_cells: set[int] = set()
        self.unproven_cells: set[int] = set()
        self.verified_cells: set[int] = set()
        self.emitted_cells: set[int] = set()
        self.emitted_hdc_history: list[tuple[int, ...]] = []
        self.ucb_rewards_by_cell: dict[int, float] = {}

        self._seeded_frontier: list[dict[str, Any]] = self._build_seeded_frontier()
        self._expansion_cursor: int = 0

    def _build_72_axis(self) -> list[dict[str, Any]]:
        axis: list[dict[str, Any]] = []
        for code, channel, role in CANONICAL_30_DEFECT_CLASSES:
            axis.append({
                "kind": "defect_class",
                "code": code,
                "channel": channel,
                "role": role,
                "protocol": "",
            })
        for idx in range(20):
            if idx < len(self.group2_templates):
                t = self.group2_templates[idx]
                t_id = str(t.get("template_id") or f"TMPL-{idx+1:02d}")
                ch = str(t.get("touch_channel") or CANONICAL_6_TOUCH_CHANNELS[idx % 6])
                dc = str(t.get("move_defect_class") or "A1")
            else:
                t_id = f"TMPL-{idx+1:02d}"
                ch = CANONICAL_6_TOUCH_CHANNELS[idx % 6]
                dc = "A1"
            axis.append({
                "kind": "property_template",
                "code": t_id,
                "defect_class": dc,
                "channel": ch if ch in CANONICAL_6_TOUCH_CHANNELS else CANONICAL_6_TOUCH_CHANNELS[idx % 6],
                "role": "Propagator",
                "protocol": "",
            })
        for idx in range(16):
            if idx < len(self.group3_calibrations):
                c = self.group3_calibrations[idx]
                c_id = str(c.get("calibration_id") or f"CALIB-{idx+1:02d}")
                proto = str(c.get("protocol_name") or "Cetus_CLMM")
            else:
                c_id = f"CALIB-{idx+1:02d}"
                proto = "Cetus_CLMM"
            axis.append({
                "kind": "calibration_pair",
                "code": c_id,
                "channel": CANONICAL_6_TOUCH_CHANNELS[idx % 6],
                "role": "Monetizer",
                "protocol": proto,
            })
        for ch in CANONICAL_6_TOUCH_CHANNELS:
            axis.append({
                "kind": "touch_channel",
                "code": f"CH_{ch.upper()}",
                "channel": ch,
                "role": "Propagator",
                "protocol": "",
            })
        return axis

    def _index_graph_reachability(self, edges: list[dict[str, Any]]) -> None:
        for edge in edges:
            src = str(edge.get("source") or edge.get("source_protocol") or edge.get("source_label") or "").strip().lower()
            dst = str(edge.get("target") or edge.get("target_protocol") or edge.get("target_label") or "").strip().lower()
            if src:
                self._reachable_nodes.add(src)
            if dst:
                self._reachable_nodes.add(dst)
            if src and dst:
                self._reachable_pairs.add((src, dst))

    def set_graph_edges(self, edges: list[dict[str, Any]]) -> None:
        self.graph_edges = list(edges)
        self._reachable_pairs.clear()
        self._reachable_nodes.clear()
        self._index_graph_reachability(self.graph_edges)

    def _classify_tier(self, channels: tuple[str, ...], protocols: tuple[str, ...], raw_tier: str = "") -> str:
        raw_u = raw_tier.upper()
        if "T3" in raw_u or "TIER 3" in raw_u or len(set(p.lower() for p in protocols if p)) >= 2:
            return "T3_CROSS_PROTOCOL_FLASH_PTB"
        if "T2" in raw_u or "TIER 2" in raw_u or len(set(channels)) >= 2:
            return "T2_CROSS_CHANNEL"
        return "T1_SAME_CHANNEL"

    def _axis_idx_for_token(self, token: str, fallback: int) -> int:
        tok_u = str(token or "").strip().upper()
        if tok_u in self._code_to_axis_idx:
            return self._code_to_axis_idx[tok_u]
        if tok_u:
            return sum(ord(ch) for ch in tok_u) % COMBOSPACE_AXIS_SIZE
        return fallback % COMBOSPACE_AXIS_SIZE

    def _make_cell_payload(
        self,
        i: int,
        j: int,
        k: int,
        *,
        source_tag: str,
        protocols: tuple[str, ...],
        base_prior: float,
        raw_tier: str = "",
        oracle_spec: str = "",
        linked_template_id: str = "",
        multi_defect_id: str = "",
    ) -> dict[str, Any]:
        cell_idx = encode_373k_cell_index(i, j, k)
        a_i, a_j, a_k = self.axis_72[i], self.axis_72[j], self.axis_72[k]
        channels = (str(a_i["channel"]), str(a_j["channel"]), str(a_k["channel"]))
        clean_protos = tuple(p for p in protocols if p) or ("Cetus_CLMM",)
        tier = self._classify_tier(channels, clean_protos, raw_tier=raw_tier)
        iface = CHANNEL_TO_INTERFACE.get(channels[1], "Decimals")
        if tier == "T3_CROSS_PROTOCOL_FLASH_PTB" and "FlashLoan-Receipt" not in iface:
            iface = "FlashLoan-Receipt" if i % 2 == 0 else iface

        slug_raw = f"{tier[:2].lower()}_{a_i['code']}_{a_j['code']}_{a_k['code']}_{clean_protos[0]}"
        slug = re.sub(r"[^a-z0-9_]+", "_", slug_raw.lower()).strip("_")[:48]
        tokens = [
            tier,
            str(a_i["code"]),
            str(a_j["code"]),
            str(a_k["code"]),
            *channels,
            *clean_protos,
            iface,
        ]
        hdc_words, hdc_hex = compute_hdc_4096_signature(tokens)
        g1_support = (
            self._group1_by_class.get(str(a_i["code"]).upper(), 0)
            + self._group1_by_class.get(str(a_j["code"]).upper(), 0)
            + self._group1_by_class.get(str(a_k["code"]).upper(), 0)
        )
        return {
            "cell_index": cell_idx,
            "space_size": COMBOSPACE_TOTAL_CELLS,
            "axis_coords": (i, j, k),
            "tier": tier,
            "producer_code": str(a_i["code"]),
            "propagator_code": str(a_j["code"]),
            "monetizer_code": str(a_k["code"]),
            "channels": channels,
            "protocols": clean_protos,
            "interface_transition": iface,
            "recombination_slug": slug,
            "oracle_module_filename": f"shadow_oracle_{slug}.move",
            "hdc_4096_words": hdc_words,
            "hdc_4096_hex": hdc_hex,
            "base_prior": float(base_prior),
            "source_tag": source_tag,
            "linked_template_id": linked_template_id,
            "multi_defect_id": multi_defect_id,
            "oracle_invariant_spec": oracle_spec,
            "group1_corroboration": g1_support,
        }

    def _build_seeded_frontier(self) -> list[dict[str, Any]]:
        frontier: list[dict[str, Any]] = []
        seen_cells: set[int] = set()

        for idx, rec in enumerate(self.pareto_triples_796):
            p_cls = str(rec.get("producer_class") or rec.get("class_1_producer") or "A1")
            m_cls = str(rec.get("propagator_class") or rec.get("class_2_propagator") or "B1")
            z_cls = str(rec.get("monetizer_class") or rec.get("class_3_monetizer") or "F1")
            i = self._axis_idx_for_token(p_cls, idx)
            j = self._axis_idx_for_token(m_cls, idx + 1)
            k = self._axis_idx_for_token(z_cls, idx + 2)
            cell_idx = encode_373k_cell_index(i, j, k)
            if cell_idx in seen_cells:
                k = (k + 1 + (idx % 17)) % COMBOSPACE_AXIS_SIZE
                cell_idx = encode_373k_cell_index(i, j, k)
            if cell_idx in seen_cells:
                continue
            seen_cells.add(cell_idx)
            raw_p = str(rec.get("target_protocols") or rec.get("target_protocol") or "Cetus_CLMM")
            protos = tuple(s.strip() for s in re.split(r"[+,>/]+", raw_p) if s.strip()) or ("Cetus_CLMM",)
            frontier.append(
                self._make_cell_payload(
                    i,
                    j,
                    k,
                    source_tag="pareto_796",
                    protocols=protos,
                    base_prior=float(rec.get("bounty_quality_score") or 0.75),
                    raw_tier=str(rec.get("tier") or ""),
                    oracle_spec=str(rec.get("oracle_invariant_spec") or ""),
                    linked_template_id=str(rec.get("linked_template_id") or ""),
                    multi_defect_id=str(rec.get("combo_id") or rec.get("mission_id") or f"P796-{idx}"),
                )
            )

        for idx, rec in enumerate(self.combos_485):
            i = self._axis_idx_for_token(str(rec.get("producer_class") or "A1"), idx + 30)
            j = self._axis_idx_for_token(str(rec.get("propagator_class") or "D3"), idx + 31)
            k = self._axis_idx_for_token(str(rec.get("monetizer_class") or "F1"), idx + 32)
            k = (30 + (k + idx) % 42) % COMBOSPACE_AXIS_SIZE
            cell_idx = encode_373k_cell_index(i, j, k)
            if cell_idx in seen_cells:
                j = (j + 1 + (idx % 19)) % COMBOSPACE_AXIS_SIZE
                cell_idx = encode_373k_cell_index(i, j, k)
            if cell_idx in seen_cells:
                continue
            seen_cells.add(cell_idx)
            raw_p = str(rec.get("cross_protocol_chain") or "Cetus_CLMM + DeepBook_v3")
            protos = tuple(s.strip() for s in re.split(r"[+,>/]+", raw_p) if s.strip()) or ("Cetus_CLMM",)
            frontier.append(
                self._make_cell_payload(
                    i,
                    j,
                    k,
                    source_tag="combo_485_489",
                    protocols=protos,
                    base_prior=float(rec.get("p_bounty_score") or 0.80),
                    raw_tier=str(rec.get("combo_cardinality") or "T3"),
                    multi_defect_id=str(rec.get("multi_defect_id") or f"MD-{idx}"),
                )
            )

        return frontier

    def mark_cell_outcome(
        self,
        cell_index: int,
        status: str,
        *,
        ucb_reward: float | None = None,
    ) -> dict[str, Any]:
        """Record outcome for `cell_index` while enforcing `UNPROVEN != FALSIFIED`."""
        status_u = str(status or "").strip().upper()
        self.cell_statuses[cell_index] = status_u
        if status_u in {"FALSIFIED", "REPRODUCED_FP"}:
            self.falsified_cells.add(cell_index)
            self.unproven_cells.discard(cell_index)
            eff_reward = 0.0
        elif any(tok in status_u for tok in ("UNPROVEN", "TIMEOUT", "ERROR", "STAGNANT", "MOCK", "UNGROUNDED")):
            self.unproven_cells.add(cell_index)
            eff_reward = 0.0
        elif "VERIFIED" in status_u:
            self.verified_cells.add(cell_index)
            self.unproven_cells.discard(cell_index)
            eff_reward = float(ucb_reward) if ucb_reward is not None else 1.0
        else:
            self.unproven_cells.add(cell_index)
            eff_reward = 0.0
        self.ucb_rewards_by_cell[cell_index] = eff_reward
        return {
            "cell_index": cell_index,
            "status": status_u,
            "is_falsified": cell_index in self.falsified_cells,
            "is_unproven": cell_index in self.unproven_cells,
            "ucb_reward": eff_reward,
        }

    def _is_reachable(self, protocols: tuple[str, ...]) -> bool:
        if not self._reachable_pairs and not self._reachable_nodes:
            return True
        lows = [p.lower() for p in protocols]
        for idx in range(len(lows) - 1):
            if (lows[idx], lows[idx + 1]) in self._reachable_pairs:
                return True
        return any(p in self._reachable_nodes for p in lows)

    def _score_candidate(
        self,
        cand: dict[str, Any],
        *,
        adjoint_by_proto: dict[str, float],
        sheaf_tension_edges: list[dict[str, Any]],
        tier_preference: str | None,
        stagnation_mode: bool,
    ) -> float:
        score = float(cand["base_prior"])
        protos_l = [p.lower() for p in cand["protocols"]]
        adj_vals = [
            float(v)
            for k, v in adjoint_by_proto.items()
            if any(k.lower() in p or p in k.lower() for p in protos_l)
        ]
        adjoint_y = max(adj_vals, default=0.0)

        iface = str(cand["interface_transition"]).lower()
        sheaf_t = 0.0
        for edge in sheaf_tension_edges:
            e_iface = str(edge.get("interface_kind") or "").lower()
            s_lbl = str(edge.get("source_label") or "").lower()
            t_lbl = str(edge.get("target_label") or "").lower()
            proto_match = any(p in s_lbl or p in t_lbl for p in protos_l)
            iface_match = iface in e_iface or e_iface in iface
            if proto_match or iface_match:
                val = float(edge.get("obstruction_energy") or edge.get("tension_score") or 0.0)
                if proto_match and iface_match:
                    val *= 1.5
                sheaf_t = max(sheaf_t, val)

        hdc_words = cand["hdc_4096_words"]
        if self.emitted_hdc_history:
            min_dist = min(
                hdc_4096_hamming_distance(hdc_words, prev)
                for prev in self.emitted_hdc_history[-16:]
            )
        else:
            min_dist = 1.0

        reachable = self._is_reachable(cand["protocols"])
        reach_bonus = 0.35 if reachable else -0.50

        tier = cand["tier"]
        tier_bonus = 0.0
        if tier_preference and tier == tier_preference:
            tier_bonus += 0.30
        if stagnation_mode:
            tier_bonus += 0.25 * float(_TIER_ORDER.get(tier, 1))

        total_score = (
            score
            + 0.85 * adjoint_y
            + 0.75 * sheaf_t
            + (0.60 if stagnation_mode else 0.20) * min_dist
            + reach_bonus
            + tier_bonus
        )
        cand["leontief_adjoint_y"] = adjoint_y
        cand["sheaf_tension"] = sheaf_t
        cand["hdc_novelty"] = min_dist
        cand["reachable_in_graph"] = reachable
        cand["priority_score"] = float(total_score)
        return float(total_score)

    def _expand_unvisited_373k_candidates(self, limit: int = 128) -> list[dict[str, Any]]:
        """Deterministically sample unvisited `(i, j, k)` coordinates across the 72^3 = 373,248 space."""
        generated: list[dict[str, Any]] = []
        stride = 7919  # coprime to 72^3 = 373,248
        checked = 0
        protos_pool = (
            ("Cetus_CLMM",),
            ("Cetus_CLMM", "NAVI_Prime"),
            ("Cetus_CLMM", "x_oracle", "NAVI_Prime"),
            ("DeepBook_v3", "Scallop", "Suilend"),
            ("Suilend", "Pyth_Oracle"),
        )
        while len(generated) < limit and checked < 4096:
            cell_idx = (self._expansion_cursor * stride) % COMBOSPACE_TOTAL_CELLS
            self._expansion_cursor += 1
            checked += 1
            if cell_idx in self.falsified_cells or cell_idx in self.emitted_cells:
                continue
            i, j, k = decode_373k_cell_index(cell_idx)
            protos = protos_pool[cell_idx % len(protos_pool)]
            generated.append(
                self._make_cell_payload(
                    i,
                    j,
                    k,
                    source_tag="combospace_373k_expansion",
                    protocols=protos,
                    base_prior=0.55,
                )
            )
        return generated

    def next_candidate(
        self,
        *,
        adjoint_sensitivity_by_protocol: dict[str, float] | None = None,
        sheaf_tension_edges: list[dict[str, Any]] | None = None,
        tier_preference: str | None = None,
        stagnation_mode: bool = False,
        only_reachable: bool = False,
    ) -> dict[str, Any]:
        """Select the next highest-priority untested candidate from the 373,248 space, skipping FALSIFIED."""
        adjoint_map = dict(adjoint_sensitivity_by_protocol or {})
        tension_edges = list(sheaf_tension_edges or [])

        pool: list[dict[str, Any]] = []
        for item in self._seeded_frontier:
            c_idx = item["cell_index"]
            if c_idx in self.falsified_cells or c_idx in self.emitted_cells:
                continue
            if only_reachable and not self._is_reachable(item["protocols"]):
                continue
            pool.append(dict(item))

        if not pool or stagnation_mode:
            for exp in self._expand_unvisited_373k_candidates(limit=96):
                if only_reachable and not self._is_reachable(exp["protocols"]):
                    continue
                pool.append(exp)

        if not pool:
            for item in self._seeded_frontier:
                c_idx = item["cell_index"]
                if c_idx not in self.falsified_cells:
                    pool.append(dict(item))

        if not pool:
            raise RuntimeError("No non-falsified candidates remaining in 373,248 space")

        best = max(
            pool,
            key=lambda c: (
                self._score_candidate(
                    c,
                    adjoint_by_proto=adjoint_map,
                    sheaf_tension_edges=tension_edges,
                    tier_preference=tier_preference,
                    stagnation_mode=stagnation_mode,
                ),
                -c["cell_index"],
            ),
        )
        chosen_idx = int(best["cell_index"])
        self.emitted_cells.add(chosen_idx)
        self.emitted_hdc_history.append(best["hdc_4096_words"])
        best["stagnation_steered"] = bool(stagnation_mode)
        return best

    def next_batch(
        self,
        count: int = 3,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """Draw `count` distinct non-falsified candidates sequentially."""
        return [self.next_candidate(**kwargs) for _ in range(max(0, int(count)))]

    def stats(self) -> dict[str, Any]:
        """Return grounded counts of loaded domain catalogs and stateful 373,248 exploration."""
        return {
            "space_size": COMBOSPACE_TOTAL_CELLS,
            "axis_size": COMBOSPACE_AXIS_SIZE,
            "hdc_bits": HDC_BIT_WIDTH,
            "defect_classes_count": len(CANONICAL_30_DEFECT_CLASSES),
            "touch_channels_count": len(CANONICAL_6_TOUCH_CHANNELS),
            "group1_findings_count": len(self.group1_findings),
            "group2_templates_count": len(self.group2_templates),
            "group3_calibration_count": len(self.group3_calibrations),
            "pareto_triples_count": len(self.pareto_triples_796),
            "multi_defect_combos_count": len(self.combos_485),
            "seeded_frontier_count": len(self._seeded_frontier),
            "emitted_count": len(self.emitted_cells),
            "falsified_count": len(self.falsified_cells),
            "unproven_count": len(self.unproven_cells),
            "verified_count": len(self.verified_cells),
        }


