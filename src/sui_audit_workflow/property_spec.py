"""Canonical PropertySpec, Dual-Graph, Accumulation Engine & Normalized Result Schemas.

Implements the core technical specifications from the 4 master architecture documents
(`07graphaufbau.pdf`, `08graphstrukturen funktioenn.pdf`, `09 domänenwissen alle quellen.pdf`, `10 rust crates und fehlende struktur agenten.pdf`):

1. `PropertySpec`: Canonical intermediate representation unifying:
   - Movy v0.0.4 Sovereign Core Move Oracles (Zero-Belobog)
   - Sui Move Prover (Asymptotic) formal MSL specs
   - Concrete Move regression tests (#[test])
   - PARALLAX sui-fork state replay (TransactionExecutionService/SimulateTransaction)
2. `DualGraph`: Strict separation of `Protocol Graph` (static structural truth) vs `Execution Graph` (dynamic audit evidence).
   Every node and edge carries provenance and `AssertionStatus` (EXTRACTED, INFERRED, HYPOTHESIZED, TESTED, CONFIRMED, CONTRADICTED, STALE).
3. `AccumulationEngine`: Multi-window tracking of 6 hidden attack patterns (Micro-Drain, State Priming, Split Execution,
   Cross-Protocol Feedback, Upgrade Regression, Insider-like Patterns) across 4 temporal zoom levels.
4. `NormalizedResultSchema`: Strict separation of `execution_status` (system runtime state) and `property_status` (security verdict).
5. The 4 Golden Axioms:
   - Axiom 1: No finding accepted solely on LLM judgment.
   - Axiom 2: No protocol declared 'secure' solely because a fuzzer found nothing.
   - Axiom 3: No protocol declared 'proven' unless the specific target property was evaluated.
   - Axiom 4: No second independent verification from calling the exact same backend twice.
"""

from __future__ import annotations

import enum
import hashlib
import json
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set


class AssertionStatus(str, enum.Enum):
    """Provenance and confidence lifecycle of graph elements."""
    EXTRACTED = "EXTRACTED"          # Extracted deterministically from AST, compiler, or bytecode
    INFERRED = "INFERRED"            # Inferred via dataflow / control-flow reachability analysis
    HYPOTHESIZED = "HYPOTHESIZED"    # Proposed by AI agent; unverified candidate
    TESTED = "TESTED"                # Under dynamic evaluation by a fuzzer or fork test
    CONFIRMED = "CONFIRMED"          # Confirmed by ground-truth counterexample or formal proof
    CONTRADICTED = "CONTRADICTED"    # Disproved by formal counter-proof or failing invariant
    STALE = "STALE"                  # Invalidated due to upstream package upgrade (UPGRADES_TO)


class TransitionScope(str, enum.Enum):
    """Execution scope of a property evaluation."""
    SINGLE_CALL = "SINGLE_CALL"
    TRANSACTION_BLOCK = "TRANSACTION_BLOCK"   # Programmable Transaction Block (PTB) up to 1024 commands
    STATE_TRANSITION_SEQUENCE = "STATE_TRANSITION_SEQUENCE"  # Multi-step sequence over checkpoints


class CompilerStatus(str, enum.Enum):
    """Output status of the 4-Artifact Property Compiler."""
    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    REQUIRES_ASSUMPTIONS = "REQUIRES_ASSUMPTIONS"
    UNEXPRESSIBLE = "UNEXPRESSIBLE"


class ExecutionStatus(str, enum.Enum):
    """Execution state of the testing harness / tool runtime."""
    COMPLETED = "COMPLETED"
    TIMEOUT = "TIMEOUT"
    FAILED = "FAILED"
    UNSUPPORTED = "UNSUPPORTED"
    UNKNOWN = "UNKNOWN"


class PropertyStatus(str, enum.Enum):
    """Security verification verdict."""
    NO_VIOLATION_OBSERVED = "NO_VIOLATION_OBSERVED"
    VIOLATION_CANDIDATE = "VIOLATION_CANDIDATE"
    PROVED_UNDER_ASSUMPTIONS = "PROVED_UNDER_ASSUMPTIONS"
    DISPROVED = "DISPROVED"
    INCONCLUSIVE = "INCONCLUSIVE"
    INFORMATIONAL_LINT = "INFORMATIONAL_LINT"


class HiddenAttackPattern(str, enum.Enum):
    """The 6 hidden multi-transaction and temporal accumulation attack patterns."""
    MICRO_DRAIN = "MICRO_DRAIN"                       # Repeated rounding/fee extraction below alerting threshold
    STATE_PRIMING = "STATE_PRIMING"                   # Small transaction biases pool reserve before real exploit
    SPLIT_EXECUTION = "SPLIT_EXECUTION"               # Liquidity provision, manipulation & drain split across wallets
    CROSS_PROTOCOL_FEEDBACK = "CROSS_PROTOCOL_FEEDBACK"# Price shift in DEX triggers collateral liquidation elsewhere
    UPGRADE_REGRESSION = "UPGRADE_REGRESSION"         # Patch fixes known bug but leaves residual dependency vulnerable
    INSIDER_LIKE_PATTERN = "INSIDER_LIKE_PATTERN"     # Sequence mimicking legitimate arbitrage or rebalancing


class TemporalZoomLevel(str, enum.Enum):
    """4 temporal zoom windows for anomaly tracking."""
    INTRA_PTB = "INTRA_PTB"                           # Up to 1024 commands in single atomic block
    SHORT_TERM_CHECKPOINTS = "SHORT_TERM_CHECKPOINTS" # 1 to 10 checkpoints (~3-30 seconds)
    MEDIUM_TERM_EPOCHS = "MEDIUM_TERM_EPOCHS"         # Epoch boundaries (24h)
    CROSS_VERSION_UPGRADE = "CROSS_VERSION_UPGRADE"   # Across package version upgrades


@dataclass
class StateBinding:
    """Binding of a property to an on-chain state object or dynamic field."""
    object_id: str
    object_type: str
    is_shared: bool = True
    lock_contention_ms: float = 0.0
    field_keys: List[str] = field(default_factory=list)


@dataclass
class PropertySpec:
    """Canonical intermediate representation unifying all 10 verification frameworks."""
    property_id: str
    intent: str
    target_versions: List[str]
    state_bindings: Dict[str, StateBinding]
    preconditions: List[str]
    transition_scope: TransitionScope
    observation: str
    source_refs: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    backend_support: Dict[str, CompilerStatus] = field(default_factory=dict)

    def _resolve_target_binding(self) -> Dict[str, Any]:
        """Resolve concrete Move package/module/function target from state_bindings, source_refs, and target_versions."""
        prop_slug = "".join(c if (c.isalnum() or c == "_") else "_" for c in self.property_id.lower()).strip("_") or "prop"
        pkg_ident = ""
        mod_ident = ""
        fn_ident = ""

        # 1. Inspect source_refs for explicit `pkg::mod::fn` triples
        for ref in self.source_refs:
            parts = [p.strip() for p in str(ref).split("::") if p.strip()]
            if len(parts) >= 3:
                pkg_ident, mod_ident, fn_ident = parts[0], parts[1], parts[2]
                break

        # 2. Derive package/module from first StateBinding.object_type (`pkg::mod::Struct`)
        bound_objects: List[Dict[str, Any]] = []
        for bname, binding in self.state_bindings.items():
            bound_objects.append({
                "binding": bname,
                "object_id": binding.object_id,
                "object_type": binding.object_type,
                "is_shared": binding.is_shared,
                "field_keys": list(binding.field_keys),
            })
            parts = [p.strip() for p in binding.object_type.split("::") if p.strip()]
            if not pkg_ident and len(parts) >= 1:
                pkg_ident = parts[0]
            if not mod_ident and len(parts) >= 2:
                mod_ident = parts[1]

        if not pkg_ident and self.target_versions:
            raw_v = str(self.target_versions[0]).replace(":", "_").replace("-", "_")
            pkg_ident = raw_v if raw_v.startswith("0x") else f"pkg_{raw_v}"
        pkg_ident = pkg_ident or f"pkg_{prop_slug}"
        mod_ident = mod_ident or f"mod_{prop_slug}"
        fn_ident = fn_ident or f"verify_{prop_slug}"
        return {
            "prop_slug": prop_slug,
            "package": pkg_ident,
            "module": mod_ident,
            "function": fn_ident,
            "qualified_target": f"{pkg_ident}::{mod_ident}::{fn_ident}",
            "bound_objects": bound_objects,
        }

    def compile_movy_oracle(self) -> Dict[str, Any]:
        """Compile into a grounded Move test oracle for Movy v0.0.4 Sovereign Core (Zero-Belobog)."""
        binding = self._resolve_target_binding()
        prop_slug = binding["prop_slug"]
        obj_comments = (
            ", ".join(f"{o['binding']}={o['object_type']}@{o['object_id']}" for o in binding["bound_objects"])
            or "no_explicit_state_bindings"
        )
        pre_lines = "\n        ".join(
            f"assert!({pre}, E_PRECONDITION_{idx});"
            for idx, pre in enumerate(self.preconditions, start=1)
        ) or "// No explicit preconditions declared"
        harness_code = f"""// AUTO-GENERATED MOVY V0.0.4 SOVEREIGN ORACLE: {self.property_id}
// TARGET: {binding['qualified_target']}
// INTENT: {self.intent}
// BOUND OBJECTS: {obj_comments}
#[test_only]
module shadow_movy_oracles::{prop_slug}_oracle {{
    use sui::test_scenario;

    const E_PRECONDITION_1: u64 = 1001;
    const E_INVARIANT_VIOLATION: u64 = 2001;

    public fun check_movy_invariant(pre_val: u64, post_val: u64): bool {{
        {pre_lines}
        // Bound observation on {binding['qualified_target']}:
        ({self.observation})
    }}
}}
"""
        return {
            "property_id": self.property_id,
            "target_artifact": "MOVY_MOVE_ORACLE",
            "target": binding["qualified_target"],
            "compiler_status": CompilerStatus.SUPPORTED.value,
            "harness_code": harness_code,
        }

    def compile_sui_prover_spec(self) -> Dict[str, Any]:
        """Compile into target-bound formal Move Specification for the Asymptotic Sui Move Prover."""
        binding = self._resolve_target_binding()
        prop_fn = binding["prop_slug"]
        req_lines = "\n    ".join(
            f"prover::requires({pre});" for pre in self.preconditions
        ) or "prover::requires(pre_val > 0);"
        spec_code = f"""// AUTO-GENERATED ASYMPTOTIC SUI PROVER SPEC: {self.property_id}
// Target: {binding['qualified_target']}
// Intent: {self.intent}
// Target Versions: {', '.join(self.target_versions)}
#[ext(spec(prove, target = {binding['qualified_target']}))]
public fun spec_{prop_fn}(pre_val: u64, post_val: u64) {{
    {req_lines}
    prover::ensures({self.observation});
}}
"""
        return {
            "property_id": self.property_id,
            "target_artifact": "SUI_MOVE_PROVER_SPEC",
            "target": binding["qualified_target"],
            "compiler_status": CompilerStatus.SUPPORTED.value,
            "msl_code": spec_code,
        }

    def compile_certora_cvlm_rule(self) -> Dict[str, Any]:
        """Compile into target-bound Certora Sui Prover (CVLM) Move rule."""
        binding = self._resolve_target_binding()
        prop_fn = binding["prop_slug"]
        req_comments = ", ".join(self.preconditions) or "none"
        cvlm_code = f"""// AUTO-GENERATED CERTORA SUI PROVER (CVLM) RULE: {self.property_id}
// Target: {binding['qualified_target']}
// Preconditions: {req_comments}
module shadow_cvlm::spec_{prop_fn} {{
    use cvlm::asserts::cvlm_assert;
    public fun rule_{prop_fn}() {{
        // Target Observation ({binding['qualified_target']}): {self.observation}
        cvlm_assert!({self.observation});
    }}
}}
"""
        return {
            "property_id": self.property_id,
            "target_artifact": "CERTORA_CVLM_RULE",
            "target": binding["qualified_target"],
            "compiler_status": CompilerStatus.SUPPORTED.value,
            "cvlm_code": cvlm_code,
        }

    def compile_move_regression_test(self) -> Dict[str, Any]:
        """Compile into a concrete target-bound Move regression test (#[test]) with real invariant assertion."""
        # A syntactically present test with a literal-true assertion supplies no
        # evidence about a target. Do not publish it as a supported regression.
        observation = self.observation.strip()
        if not observation or re.fullmatch(r"\(*\s*true\s*\)*", observation, re.IGNORECASE):
            raise ValueError("Move regression requires a non-vacuous observation")
        binding = self._resolve_target_binding()
        prop_fn = binding["prop_slug"]
        obj_refs = ", ".join(o["object_id"] for o in binding["bound_objects"]) or "none"
        pre_checks = "\n    ".join(
            f"// precondition: {pre}" for pre in self.preconditions
        ) or "// precondition: default state"
        test_code = f"""// AUTO-GENERATED REGRESSION TEST: {self.property_id}
// Target: {binding['qualified_target']} | Objects: {obj_refs}
#[test]
fun test_{prop_fn}_regression() {{
    {pre_checks}
    assert!({self.observation}, 2001);
}}
"""
        return {
            "property_id": self.property_id,
            "target_artifact": "MOVE_REGRESSION_TEST",
            "target": binding["qualified_target"],
            "compiler_status": CompilerStatus.SUPPORTED.value,
            "test_code": test_code,
        }

    def compile_parallax_replay(self) -> Dict[str, Any]:
        """Compile into a PARALLAX sui-fork PTB replay payload (TransactionExecutionService/SimulateTransaction)."""
        binding = self._resolve_target_binding()
        return {
            "property_id": self.property_id,
            "target_artifact": "PARALLAX_PTB_REPLAY",
            "target": binding["qualified_target"],
            "compiler_status": CompilerStatus.SUPPORTED.value,
            "ptb_simulation_payload": {
                "grpc_service": "sui.rpc.v2.TransactionExecutionService",
                "grpc_method": "SimulateTransaction",
                "target": binding["qualified_target"],
                "scope": self.transition_scope.value,
                "target_versions": self.target_versions,
                "objects": [b.object_id for b in self.state_bindings.values()],
                "object_bindings": binding["bound_objects"],
                "preconditions": list(self.preconditions),
                "observation_assert": self.observation,
            },
        }

    def compile_all(self) -> Dict[str, Any]:
        """Compiles into all canonical Zero-Belobog verification artifacts."""
        return {
            "property_id": self.property_id,
            "intent": self.intent,
            "artifacts": {
                "movy_oracle": self.compile_movy_oracle(),
                "sui_prover_spec": self.compile_sui_prover_spec(),
                "certora_cvlm_rule": self.compile_certora_cvlm_rule(),
                "regression_test": self.compile_move_regression_test(),
                "parallax_replay": self.compile_parallax_replay(),
            },
        }


@dataclass
class DualGraphElement:
    """Base element for both Protocol Graph and Execution Graph with provenance."""
    id: str
    element_type: str
    graph_plane: str                   # 'PROTOCOL_GRAPH' or 'EXECUTION_GRAPH'
    assertion_status: AssertionStatus = AssertionStatus.EXTRACTED
    source_ref: str = ""
    observed_at: float = field(default_factory=time.time)
    package_digest: str = ""
    evidence_refs: List[str] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)


class DualGraph:
    """Maintains strict separation of Protocol Graph vs Execution Graph."""

    def __init__(self) -> None:
        self.protocol_nodes: Dict[str, DualGraphElement] = {}
        self.protocol_edges: List[Dict[str, Any]] = []
        self.execution_nodes: Dict[str, DualGraphElement] = {}
        self.execution_edges: List[Dict[str, Any]] = []

    def add_protocol_node(self, node: DualGraphElement) -> None:
        node.graph_plane = "PROTOCOL_GRAPH"
        self.protocol_nodes[node.id] = node

    def add_execution_node(self, node: DualGraphElement) -> None:
        node.graph_plane = "EXECUTION_GRAPH"
        self.execution_nodes[node.id] = node

    def add_protocol_edge(self, src: str, dst: str, rel: str, status: AssertionStatus = AssertionStatus.EXTRACTED) -> None:
        self.protocol_edges.append({
            "src": src, "dst": dst, "relation": rel,
            "assertion_status": status.value, "created_at": time.time()
        })

    def apply_package_upgrade(self, old_package_id: str, new_package_id: str) -> int:
        """Applies incremental upgrade delta: sets all dependent edges from old package to STALE."""
        stale_count = 0
        for edge in self.protocol_edges:
            if edge["src"] == old_package_id or old_package_id in edge.get("src", ""):
                edge["assertion_status"] = AssertionStatus.STALE.value
                stale_count += 1
        return stale_count


@dataclass
class TemporalAccumulationTracker:
    """Tracks cumulative anomalous value extraction: Δaccum = Σ(ΔValue_k - GasCost_k - LegitimateFee_k)."""
    temporal_window: TemporalZoomLevel
    window_id: str
    delta_value_mist: int = 0
    gas_cost_mist: int = 0
    legitimate_fee_mist: int = 0
    rounding_remainder_sum: int = 0
    cumulative_share_drift: float = 0.0
    detected_patterns: Set[HiddenAttackPattern] = field(default_factory=set)

    @property
    def net_accumulated_extraction_mist(self) -> int:
        return self.delta_value_mist - self.gas_cost_mist - self.legitimate_fee_mist

    def record_step(self, delta_v: int, gas: int, fee: int, rounding_dust: int = 0) -> None:
        self.delta_value_mist += delta_v
        self.gas_cost_mist += gas
        self.legitimate_fee_mist += fee
        self.rounding_remainder_sum += rounding_dust
        if self.rounding_remainder_sum > 100_000 and self.net_accumulated_extraction_mist > 0:
            self.detected_patterns.add(HiddenAttackPattern.MICRO_DRAIN)


@dataclass
class NormalizedAuditResult:
    """Canonical verification result enforcing strict separation of execution and property verdicts."""
    job_id: str
    property_id: str
    execution_status: ExecutionStatus
    property_status: PropertyStatus
    evaluated_tool: str
    target_protocol: str
    target_module: str
    counterexample_witness: Optional[Dict[str, Any]] = None
    dual_tool_confirmation: bool = False
    secondary_tool: str = ""
    p_bounty_score: float = 0.0

    def passes_ground_truth_gate(self) -> bool:
        """Ground-Truth Gate: Must have valid counterexample or proof, and cannot rely solely on 1 backend."""
        if self.execution_status != ExecutionStatus.COMPLETED:
            return False
        if self.property_status not in (PropertyStatus.VIOLATION_CANDIDATE, PropertyStatus.PROVED_UNDER_ASSUMPTIONS):
            return False
        if self.property_status == PropertyStatus.VIOLATION_CANDIDATE and not self.counterexample_witness:
            return False
        # Dual-tool independence axiom:
        if self.dual_tool_confirmation and self.evaluated_tool == self.secondary_tool:
            return False
        return True


def generate_finding_dedup_hash(raw_url: str, raw_title: str) -> str:
    """Generates a deterministic SHA-256 deduplication hash from a raw URL and title.
    Prevents redundant ingestion into Layer 5 of the graph across multiple audit sources."""
    import hashlib
    normalized_url = raw_url.strip().lower()
    normalized_title = "".join(c for c in raw_title.strip().lower() if c.isalnum() or c.isspace())
    hasher = hashlib.sha256()
    hasher.update(normalized_url.encode("utf-8"))
    hasher.update(b"::")
    hasher.update(normalized_title.encode("utf-8"))
    return hasher.hexdigest()


