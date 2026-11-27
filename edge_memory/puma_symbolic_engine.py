"""PUMA: Symbolic Move Rule Engine (Hyperon / MeTTa Compatible) for Jetson Orin Nano.

Implements deterministic Move 2024 symbolic checking without calling LLMs:
1. Hot-Potato Linearity:
   - A struct lacking `drop` and `store` MUST be consumed in the same PTB.
   - Prevents unconsumed debt obligations, unfinalized flash receipts, or dropped caps.
2. `key/store` Ability Invariance:
   - Objects with `key` only cannot be passed to `sui::transfer::public_transfer`.
   - Prevents bypass of custom transfer policies.
3. Multi-LLM Context Hygiene:
   - Enforces strict segregation between HYPOTHESIZED unproven claims and CONFIRMED ground truth facts
     before packets are dispatched to Argon, Flash, or Azure Foundry model-router.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Set, Tuple


@dataclass
class StructDef:
    name: str
    abilities: Set[str]  # e.g. {"key", "store"} or set()
    fields: Dict[str, str] = field(default_factory=dict)
    module_name: str = "main"

    @property
    def is_hot_potato(self) -> bool:
        """Hot Potato: Has neither drop nor store."""
        return "drop" not in self.abilities and "store" not in self.abilities

    @property
    def can_public_transfer(self) -> bool:
        """Sui 2024 Rule: Must have both key and store for public_transfer."""
        return "key" in self.abilities and "store" in self.abilities


@dataclass
class PtbCommand:
    command_index: int
    command_type: str  # "MoveCall", "SplitCoins", "MergeCoins", "TransferObjects", "Publish"
    target_module: str
    target_function: str
    arguments: List[str]
    produces_output: List[str]


@dataclass
class RuleEvaluationResult:
    rule_name: str
    passed: bool
    verdict: str  # "VALID" | "VIOLATION"
    details: str
    severity: str  # "HIGH", "CRITICAL", "INFO"


class CandidateValidationResult(NamedTuple):
    """Deterministic pre-compilation validation tuple `(is_valid, matched_rules, rejection_reason)`."""

    is_valid: bool
    matched_rules: List[str]
    rejection_reason: Optional[str]

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, str):
            if key in ("is_valid", "matched_rules", "rejection_reason"):
                return getattr(self, key)
            raise KeyError(key)
        return tuple.__getitem__(self, key)


def _default_metta_rules_path() -> str:
    env_path = os.environ.get("SHADOW_PUMA_METTA_PATH", "").strip()
    if env_path:
        return env_path
    repo_root = Path(__file__).resolve().parents[1]
    for candidate in (
        Path(__file__).resolve().parent / "move_rules.metta",
        repo_root / "data" / "memory" / "move_rules.metta",
        repo_root / "data" / "knowledge" / "move_rules.metta",
    ):
        if candidate.exists():
            return str(candidate)
    return str(repo_root / "data" / "memory" / "move_rules.metta")


def _tokenize_metta(source: str) -> List[Tuple[str, str]]:
    """Tokenize MeTTa source into (kind, value) tokens: 'LPAREN', 'RPAREN', 'STRING', 'ATOM'."""
    tokens: List[Tuple[str, str]] = []
    # Strip line comments starting with ;; or ; outside string literals
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch.isspace():
            i += 1
            continue
        if ch == ";":
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch == "(":
            tokens.append(("LPAREN", "("))
            i += 1
            continue
        if ch == ")":
            tokens.append(("RPAREN", ")"))
            i += 1
            continue
        if ch == '"':
            j = i + 1
            buf: List[str] = []
            while j < n and source[j] != '"':
                if source[j] == "\\" and j + 1 < n:
                    buf.append(source[j + 1])
                    j += 2
                else:
                    buf.append(source[j])
                    j += 1
            tokens.append(("STRING", "".join(buf)))
            i = j + 1
            continue
        j = i
        while j < n and (not source[j].isspace()) and source[j] not in "();\"":
            j += 1
        tokens.append(("ATOM", source[i:j]))
        i = j
    return tokens


def _parse_metta_sexprs(source: str) -> List[Any]:
    """Parse MeTTa source into nested S-expression AST nodes."""
    tokens = _tokenize_metta(source)
    pos = 0

    def parse_one() -> Any:
        nonlocal pos
        kind, val = tokens[pos]
        pos += 1
        if kind == "LPAREN":
            items: List[Any] = []
            while pos < len(tokens) and tokens[pos][0] != "RPAREN":
                items.append(parse_one())
            if pos < len(tokens) and tokens[pos][0] == "RPAREN":
                pos += 1
            return items
        if kind == "STRING":
            return ("__str__", val)
        return val

    exprs: List[Any] = []
    while pos < len(tokens):
        if tokens[pos][0] == "RPAREN":
            pos += 1
            continue
        exprs.append(parse_one())
    return exprs


class PumaSymbolicEngine:
    """Symbolic rule evaluator parsing and executing MeTTa rules for Move linearity and multi-agent hygiene."""

    def __init__(self, metta_file_path: Optional[str] = None) -> None:
        self.metta_file_path = str(metta_file_path) if metta_file_path is not None else _default_metta_rules_path()
        self.metta_rules: List[str] = []
        self.metta_type_decls: Dict[str, str] = {}
        self.parsed_metta_rules: Dict[str, Tuple[List[str], Any]] = {}
        self.load_metta_rules()

    def load_metta_rules(self) -> None:
        """Load and parse MeTTa symbolic expressions from file if present."""
        self.metta_rules = []
        self.metta_type_decls = {}
        self.parsed_metta_rules = {}
        if self.metta_file_path and os.path.exists(self.metta_file_path):
            try:
                with open(self.metta_file_path, "r", encoding="utf-8") as f:
                    raw_text = f.read()
                self.metta_rules = [
                    line.strip()
                    for line in raw_text.splitlines()
                    if line.strip() and not line.strip().startswith(";;")
                ]
                for expr in _parse_metta_sexprs(raw_text):
                    if not isinstance(expr, list) or len(expr) < 3:
                        continue
                    head = expr[0]
                    if head == ":" and isinstance(expr[1], str) and isinstance(expr[2], str):
                        self.metta_type_decls[expr[1]] = expr[2]
                    elif head == "=" and isinstance(expr[1], list) and len(expr[1]) >= 1:
                        rule_name = str(expr[1][0])
                        params = [str(p) for p in expr[1][1:]]
                        body = expr[2]
                        self.parsed_metta_rules[rule_name] = (params, body)
            except Exception as e:
                print(f"[PUMA Warning] Could not load MeTTa rules: {e}")

    def evaluate_metta_expr(
        self,
        expr: Any,
        env: Dict[str, Any],
        builtins: Dict[str, Any],
        _depth: int = 0,
    ) -> Any:
        """Evaluate a parsed MeTTa S-expression against variable bindings and host predicates."""
        if _depth > 32:
            raise RecursionError("MeTTa rule evaluation exceeded maximum recursion depth")
        if isinstance(expr, tuple) and len(expr) == 2 and expr[0] == "__str__":
            return expr[1]
        if isinstance(expr, str):
            if expr.startswith("$"):
                return env.get(expr, expr)
            if expr == "True":
                return True
            if expr == "False":
                return False
            if re.fullmatch(r"-?\d+", expr):
                return int(expr)
            return expr
        if not isinstance(expr, list) or not expr:
            return expr

        op = expr[0]
        args = expr[1:]

        if op == "and":
            return all(bool(self.evaluate_metta_expr(a, env, builtins, _depth + 1)) for a in args)
        if op == "or":
            return any(bool(self.evaluate_metta_expr(a, env, builtins, _depth + 1)) for a in args)
        if op == "not":
            return not bool(self.evaluate_metta_expr(args[0], env, builtins, _depth + 1)) if args else True
        if op == "if":
            cond = bool(self.evaluate_metta_expr(args[0], env, builtins, _depth + 1))
            branch = args[1] if cond else (args[2] if len(args) > 2 else None)
            return self.evaluate_metta_expr(branch, env, builtins, _depth + 1)
        if op == "==":
            lhs = self.evaluate_metta_expr(args[0], env, builtins, _depth + 1)
            rhs = self.evaluate_metta_expr(args[1], env, builtins, _depth + 1)
            return lhs == rhs
        if op == "!=":
            lhs = self.evaluate_metta_expr(args[0], env, builtins, _depth + 1)
            rhs = self.evaluate_metta_expr(args[1], env, builtins, _depth + 1)
            return lhs != rhs
        if op == "Verdict":
            eval_args = [self.evaluate_metta_expr(a, env, builtins, _depth + 1) for a in args]
            verdict_str = str(eval_args[0]) if eval_args else "VIOLATION"
            msg_str = str(eval_args[1]) if len(eval_args) > 1 else ""
            return {"verdict": verdict_str, "details": msg_str}

        eval_args = [self.evaluate_metta_expr(a, env, builtins, _depth + 1) for a in args]

        if isinstance(op, str) and op in builtins:
            return builtins[op](*eval_args)

        if isinstance(op, str) and op in self.parsed_metta_rules:
            params, body = self.parsed_metta_rules[op]
            sub_env = dict(env)
            for pname, aval in zip(params, eval_args):
                sub_env[pname] = aval
            return self.evaluate_metta_expr(body, sub_env, builtins, _depth + 1)

        return [op, *eval_args]

    def evaluate_metta_rule(
        self,
        rule_name: str,
        args: List[Any],
        builtins: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Invoke a loaded MeTTa rule by name. Returns None if rule is not loaded."""
        if rule_name not in self.parsed_metta_rules:
            return None
        params, body = self.parsed_metta_rules[rule_name]
        env = {pname: aval for pname, aval in zip(params, args)}
        return self.evaluate_metta_expr(body, env, builtins or {})

    def check_hot_potato_linearity(
        self,
        struct_def: StructDef,
        ptb_commands: List[PtbCommand],
    ) -> RuleEvaluationResult:
        """Rule 1: Verify that a linear type without `drop` produced in a PTB is consumed after production.

        Evaluates loaded `is-hot-potato` and `validate-hot-potato-consumption` MeTTa rules when available,
        combined with Move 2024 linearity guards (`MakeMoveVec`, `TransferObjects`, production-before-consumption).
        """
        builtins = {
            "has-ability": lambda s, ab: str(ab) in s.abilities,
        }
        metta_is_hp = (
            bool(self.evaluate_metta_rule("is-hot-potato", [struct_def], builtins))
            if "is-hot-potato" in self.parsed_metta_rules
            else struct_def.is_hot_potato
        )

        if "drop" in struct_def.abilities and not metta_is_hp:
            return RuleEvaluationResult(
                rule_name="HotPotatoLinearity",
                passed=True,
                verdict="VALID",
                details=f"Struct '{struct_def.name}' has 'drop' ability (abilities: {struct_def.abilities})",
                severity="INFO",
            )

        # Linear type without `drop` (including strict Hot Potatoes without `drop` and `store`).
        produced = False
        consumed = False
        producer_idx = -1
        consumer_idx = -1
        producer_cmd: Optional[PtbCommand] = None
        consumer_cmd: Optional[PtbCommand] = None
        unconsumed_producers: List[int] = []
        orphan_consumers: List[int] = []

        for cmd in ptb_commands:
            # Rejection: MakeMoveVec hides linear types in a vector without explicit consumption
            if cmd.command_type == "MakeMoveVec":
                for arg in cmd.arguments:
                    if struct_def.name in arg:
                        return RuleEvaluationResult(
                            rule_name="HotPotatoLinearity",
                            passed=False,
                            verdict="VIOLATION",
                            details=(
                                f"Linear type '{struct_def.name}' cannot be hidden in MakeMoveVec without "
                                f"explicit consumption at PTB command {cmd.command_index}."
                            ),
                            severity="CRITICAL",
                        )

            # Rejection: If passed to TransferObjects without key+store, linear resource leaks
            if cmd.command_type == "TransferObjects" and not struct_def.can_public_transfer:
                for arg in cmd.arguments:
                    if struct_def.name in arg:
                        return RuleEvaluationResult(
                            rule_name="HotPotatoLinearity",
                            passed=False,
                            verdict="VIOLATION",
                            details=(
                                f"Hot-Potato '{struct_def.name}' cannot be transferred via TransferObjects "
                                f"at PTB command {cmd.command_index}. Hot potatoes must be unpacked or burned."
                            ),
                            severity="CRITICAL",
                        )

            # Check if command consumes the linear type
            for arg in cmd.arguments:
                if struct_def.name in arg:
                    if not cmd.command_type.startswith("Transfer"):
                        consumed = True
                        consumer_idx = cmd.command_index
                        consumer_cmd = cmd
                        # Match against an earlier producer (producer_idx < consumer_idx)
                        matched_pos = next(
                            (i for i, p_idx in enumerate(unconsumed_producers) if p_idx < cmd.command_index),
                            None,
                        )
                        if matched_pos is not None:
                            unconsumed_producers.pop(matched_pos)
                        else:
                            orphan_consumers.append(cmd.command_index)

            # Check if command produces the linear type
            for out in cmd.produces_output:
                if struct_def.name in out:
                    produced = True
                    producer_idx = cmd.command_index
                    producer_cmd = cmd
                    unconsumed_producers.append(cmd.command_index)

        ordered_consumed = bool(
            produced
            and consumed
            and not unconsumed_producers
            and not orphan_consumers
            and producer_idx < consumer_idx
        )

        # Evaluate loaded MeTTa rule `validate-hot-potato-consumption` when present
        if "validate-hot-potato-consumption" in self.parsed_metta_rules and (produced or orphan_consumers):
            hp_builtins = {
                **builtins,
                "same-ptb": lambda p_cmd, c_cmd, scope: (
                    p_cmd is not None and c_cmd is not None and p_cmd.command_index < c_cmd.command_index
                ),
                "consumes-hot-potato": lambda c_cmd, s: (
                    c_cmd is not None
                    and ordered_consumed
                    and any(s.name in arg for arg in c_cmd.arguments)
                ),
            }
            metta_out = self.evaluate_metta_rule(
                "validate-hot-potato-consumption",
                [struct_def, producer_cmd, consumer_cmd, ptb_commands],
                hp_builtins,
            )
            if isinstance(metta_out, dict) and metta_out.get("verdict") == "VIOLATION":
                return RuleEvaluationResult(
                    rule_name="HotPotatoLinearity",
                    passed=False,
                    verdict="VIOLATION",
                    details=f"[MeTTa:validate-hot-potato-consumption] {metta_out.get('details', '')} "
                            f"(struct='{struct_def.name}', producer_idx={producer_idx}, consumer_idx={consumer_idx})",
                    severity="CRITICAL",
                )

        if (produced and not ordered_consumed) or orphan_consumers:
            return RuleEvaluationResult(
                rule_name="HotPotatoLinearity",
                passed=False,
                verdict="VIOLATION",
                details=(
                    f"Hot-Potato '{struct_def.name}' produced at command {producer_idx} "
                    f"was not properly consumed after production within PTB scope "
                    f"(consumer_idx={consumer_idx}, orphan_consumers={orphan_consumers})."
                ),
                severity="CRITICAL",
            )

        return RuleEvaluationResult(
            rule_name="HotPotatoLinearity",
            passed=True,
            verdict="VALID",
            details=f"Hot-Potato '{struct_def.name}' safely produced at {producer_idx} and consumed at {consumer_idx}.",
            severity="INFO",
        )

    def check_ability_invariance(
        self,
        struct_def: StructDef,
        transfer_function: str,
    ) -> RuleEvaluationResult:
        """Rule 2: Sui 2024 Ability Invariance for public transfer (evaluates loaded MeTTa rules when present)."""
        is_public_transfer = "public_transfer" in transfer_function.lower() or "public_freeze" in transfer_function.lower()
        transfer_method_atom = "public-transfer" if is_public_transfer else transfer_function.strip()

        if "validate-transfer-safety" in self.parsed_metta_rules:
            builtins = {"has-ability": lambda s, ab: str(ab) in s.abilities}
            metta_out = self.evaluate_metta_rule(
                "validate-transfer-safety",
                [struct_def, transfer_method_atom],
                builtins,
            )
            if isinstance(metta_out, dict) and "verdict" in metta_out:
                passed = metta_out["verdict"] == "VALID"
                return RuleEvaluationResult(
                    rule_name="AbilityInvariance",
                    passed=passed,
                    verdict="VALID" if passed else "VIOLATION",
                    details=f"[MeTTa:validate-transfer-safety] {metta_out.get('details', '')} "
                            f"(struct='{struct_def.name}', abilities={sorted(struct_def.abilities)}, fn='{transfer_function}')",
                    severity="INFO" if passed else "HIGH",
                )

        if is_public_transfer and not struct_def.can_public_transfer:
            return RuleEvaluationResult(
                rule_name="AbilityInvariance",
                passed=False,
                verdict="VIOLATION",
                details=(
                    f"Struct '{struct_def.name}' lacks 'store' ability (has {struct_def.abilities}); "
                    f"invoking '{transfer_function}' violates Sui 2024 ability encapsulation."
                ),
                severity="HIGH",
            )

        return RuleEvaluationResult(
            rule_name="AbilityInvariance",
            passed=True,
            verdict="VALID",
            details=f"Struct '{struct_def.name}' transfer via '{transfer_function}' satisfies ability invariants.",
            severity="INFO",
        )

    def check_context_hygiene(
        self,
        context_packet: Dict[str, Any],
        target_llm: str = "Argon",
    ) -> RuleEvaluationResult:
        """Rule 3: Multi-LLM Context Hygiene (evaluates loaded MeTTa rules when present).

        Prohibits mixing unproven HYPOTHESIZED assertions into ground-truth Move AST slices
        without explicit status segregation metadata.
        """
        ast_slice = context_packet.get("target_slice_ast", "")
        hypotheses = context_packet.get("hypotheses", [])
        strict_segregated = bool(context_packet.get("strict_segregation_flag", False))

        leaked_claim = ""
        for h in hypotheses:
            h_text = h if isinstance(h, str) else str(h.get("claim", ""))
            h_status = "HYPOTHESIZED" if isinstance(h, str) else str(h.get("status", "HYPOTHESIZED")).upper()
            is_verified_truth = (
                bool(self.evaluate_metta_rule("is-verified-ground-truth", [h_status]))
                if "is-verified-ground-truth" in self.parsed_metta_rules
                else h_status in ("CONFIRMED", "EXTRACTED")
            )
            if h_text and h_text in ast_slice and not is_verified_truth:
                leaked_claim = h_text
                break

        if "validate-context-hygiene" in self.parsed_metta_rules:
            builtins = {
                "contains-mixed-unverified-claims": lambda _pkt: bool(leaked_claim),
                "strict-hygiene-flag": lambda pkt: bool(pkt.get("strict_segregation_flag", False)),
            }
            metta_out = self.evaluate_metta_rule(
                "validate-context-hygiene",
                [context_packet, target_llm],
                builtins,
            )
            if isinstance(metta_out, dict) and "verdict" in metta_out:
                passed = metta_out["verdict"] == "VALID"
                return RuleEvaluationResult(
                    rule_name="MultiLlmContextHygiene",
                    passed=passed,
                    verdict="VALID" if passed else "VIOLATION",
                    details=f"[MeTTa:validate-context-hygiene] {metta_out.get('details', '')} "
                            f"(worker='{target_llm}', leaked='{leaked_claim[:60]}')",
                    severity="INFO" if passed else "HIGH",
                )

        if leaked_claim and not strict_segregated:
            return RuleEvaluationResult(
                rule_name="MultiLlmContextHygiene",
                passed=False,
                verdict="VIOLATION",
                details=(
                    f"Unverified hypothesis '{leaked_claim[:60]}' leaked into canonical AST slice for worker {target_llm} "
                    f"without strict segregation tagging."
                ),
                severity="HIGH",
            )

        return RuleEvaluationResult(
            rule_name="MultiLlmContextHygiene",
            passed=True,
            verdict="VALID",
            details=f"Context packet for worker '{target_llm}' strictly satisfies hygiene constraints.",
            severity="INFO",
        )

    def check_capability_safety(self, struct_def: StructDef) -> RuleEvaluationResult:
        """Rule 4: Verify Move capability invariants (`key` required; `copy` and `drop` forbidden)."""
        if "validate-capability-safety" in self.parsed_metta_rules:
            builtins = {"has-ability": lambda s, ab: str(ab) in s.abilities}
            metta_out = self.evaluate_metta_rule(
                "validate-capability-safety",
                [struct_def],
                builtins,
            )
            if isinstance(metta_out, dict) and "verdict" in metta_out:
                passed = metta_out["verdict"] == "VALID"
                return RuleEvaluationResult(
                    rule_name="CapabilitySafety",
                    passed=passed,
                    verdict="VALID" if passed else "VIOLATION",
                    details=(
                        f"[MeTTa:validate-capability-safety] {metta_out.get('details', '')} "
                        f"(struct='{struct_def.name}', abilities={sorted(struct_def.abilities)})"
                    ),
                    severity="INFO" if passed else "HIGH",
                )

        violations: List[str] = []
        if "key" not in struct_def.abilities:
            violations.append(f"Capability struct '{struct_def.name}' requires 'key' ability")
        if "copy" in struct_def.abilities:
            violations.append(f"Capability struct '{struct_def.name}' must not have 'copy' ability")
        if "drop" in struct_def.abilities:
            violations.append(f"Capability struct '{struct_def.name}' must not have 'drop' ability")

        if violations:
            return RuleEvaluationResult(
                rule_name="CapabilitySafety",
                passed=False,
                verdict="VIOLATION",
                details="; ".join(violations),
                severity="HIGH",
            )
        return RuleEvaluationResult(
            rule_name="CapabilitySafety",
            passed=True,
            verdict="VALID",
            details=f"Capability struct '{struct_def.name}' satisfies key-only capability invariants.",
            severity="INFO",
        )

    def verify_hot_potato_bijection(
        self,
        issued: Iterable[str],
        consumed: Iterable[str],
    ) -> Dict[str, Any]:
        """Verify 1:1 multiset bijection between issued and consumed Hot-Potato receipts."""
        issued_list = [str(item) for item in issued]
        consumed_list = [str(item) for item in consumed]

        issued_counts: Dict[str, int] = {}
        for item in issued_list:
            issued_counts[item] = issued_counts.get(item, 0) + 1

        consumed_counts: Dict[str, int] = {}
        for item in consumed_list:
            consumed_counts[item] = consumed_counts.get(item, 0) + 1

        dangling_issued: List[str] = []
        orphan_consumed: List[str] = []
        for key in sorted(set(issued_counts.keys()) | set(consumed_counts.keys())):
            diff = issued_counts.get(key, 0) - consumed_counts.get(key, 0)
            if diff > 0:
                dangling_issued.extend([key] * diff)
            elif diff < 0:
                orphan_consumed.extend([key] * (-diff))

        metta_details = ""
        is_bijective = len(dangling_issued) == 0 and len(orphan_consumed) == 0
        if "validate-hot-potato-bijection" in self.parsed_metta_rules:
            metta_out = self.evaluate_metta_rule(
                "validate-hot-potato-bijection",
                [len(issued_list), len(consumed_list), len(dangling_issued), len(orphan_consumed)],
            )
            if isinstance(metta_out, dict) and "verdict" in metta_out:
                is_bijective = is_bijective and (metta_out["verdict"] == "VALID")
                metta_details = f"[MeTTa:validate-hot-potato-bijection] {metta_out.get('details', '')}"

        return {
            "is_bijective": is_bijective,
            "issued_count": len(issued_list),
            "consumed_count": len(consumed_list),
            "dangling_unconsumed_receipts": dangling_issued,
            "orphan_consumptions": orphan_consumed,
            "verdict": "VALID" if is_bijective else "VIOLATION",
            "details": metta_details or (
                "Hot-potato receipts satisfy 1:1 linear bijection"
                if is_bijective
                else f"Bijection violated (dangling={dangling_issued}, orphan={orphan_consumed})"
            ),
        }

    def sanitize_multi_llm_context(
        self,
        context_packet: Dict[str, Any],
        target_llm: Any = "model-router",
        *,
        proven_facts: Optional[Dict[str, Any]] = None,
        sqlite_db_path: Optional[Path | str] = None,
        arrow_path: Optional[Path | str] = None,
        package_digest: str = "",
    ) -> Dict[str, Any]:
        """Segregate proven ground truth from unverified hypotheses before LLM dispatch (`PKG-31`).

        Supports both canonical calling shapes:
        - ``sanitize_multi_llm_context(context_packet, target_llm="model-router")``
        - ``sanitize_multi_llm_context(hypothesis_context_dict, proven_facts_dict)``
          (backward-compatible adapter for ``memory_graph.py:1779``)

        SECURITY INVARIANT:
        Entries coming from ``hypotheses`` / ``hypothesis_context`` can NEVER self-promote
        into ``proven_ground_truth`` by declaring ``assertion_status="CONFIRMED"`` or
        ``"EXTRACTED"``. Only explicitly provided ``proven_facts`` enter ``proven_ground_truth``.
        """
        import hashlib
        import json
        import sqlite3
        import tempfile
        import time

        # Detect memory_graph.py:1779 calling signature: (hypothesis_context: dict, proven_facts: dict)
        if isinstance(target_llm, dict) and proven_facts is None:
            resolved_target_llm = "model-router"
            raw_hypothesis_ctx = context_packet if isinstance(context_packet, dict) else {}
            raw_proven_facts = target_llm
            packet_for_precheck: Dict[str, Any] = {
                "target_slice_ast": "",
                "hypotheses": [
                    {"key": str(k), "claim": str(v.get("claim") or v) if isinstance(v, dict) else str(v),
                     "assertion_status": str(v.get("assertion_status", "HYPOTHESIZED")) if isinstance(v, dict) else "HYPOTHESIZED",
                     "raw": v}
                    for k, v in raw_hypothesis_ctx.items()
                ],
                "proven_facts": raw_proven_facts,
            }
            ast_slice = ""
            hypotheses_items: List[Tuple[str, Any]] = [(str(k), v) for k, v in raw_hypothesis_ctx.items()]
        else:
            resolved_target_llm = str(target_llm or "model-router")
            packet_for_precheck = context_packet if isinstance(context_packet, dict) else {}
            ast_slice = str(packet_for_precheck.get("target_slice_ast") or "")
            raw_proven_facts = (
                proven_facts
                if proven_facts is not None
                else (packet_for_precheck.get("proven_facts") or {})
            )
            raw_hyps = packet_for_precheck.get("hypotheses")
            if raw_hyps is None and isinstance(packet_for_precheck.get("hypothesis_context"), dict):
                raw_hyps = packet_for_precheck.get("hypothesis_context")
            hypotheses_items = []
            if isinstance(raw_hyps, dict):
                for k, v in raw_hyps.items():
                    hypotheses_items.append((str(k), v))
            elif isinstance(raw_hyps, (list, tuple)):
                for idx, item in enumerate(raw_hyps, start=1):
                    key = str(item.get("id") or item.get("key") or f"hypothesis_{idx}") if isinstance(item, dict) else f"hypothesis_{idx}"
                    hypotheses_items.append((key, item))

        pre_check = self.check_context_hygiene(packet_for_precheck, target_llm=resolved_target_llm)

        clean_facts: Dict[str, Any] = {}
        if isinstance(raw_proven_facts, dict):
            for k, v in raw_proven_facts.items():
                clean_facts[str(k)] = {
                    "fact": v,
                    "epistemic_status": "VERIFIED_AXIOM",
                    "assertion_status": "CONFIRMED",
                }

        quarantined_hypotheses: List[Dict[str, Any]] = []
        unverified_hypotheses: Dict[str, Dict[str, Any]] = {}
        leaked_claims_stripped: List[str] = []
        self_promotion_blocked_count = 0
        sanitized_ast_slice = ast_slice

        for h_key, item in hypotheses_items:
            if isinstance(item, dict):
                claim_text = str(item.get("claim") or item.get("content") or "")
                declared_status = str(
                    item.get("assertion_status") or item.get("status") or "HYPOTHESIZED"
                ).strip().upper()
                original_content: Any = item
            else:
                claim_text = str(item)
                declared_status = "HYPOTHESIZED"
                original_content = item

            # HARD GUARD: Hypotheses must NEVER self-promote into proven_ground_truth via assertion_status
            self_promotion_attempted = declared_status in {
                "CONFIRMED",
                "EXTRACTED",
                "PROVEN",
                "VERIFIED",
                "VERIFIED_AXIOM",
            }
            if self_promotion_attempted:
                self_promotion_blocked_count += 1

            quarantined_entry = {
                "key": h_key,
                "claim": claim_text,
                "epistemic_status": "HYPOTHESIS_UNPROVEN",
                "assertion_status": declared_status,
                "self_promotion_blocked": self_promotion_attempted,
                "warning": "DO NOT TREAT AS CONFIRMED MOVE GROUND TRUTH",
            }
            quarantined_hypotheses.append(quarantined_entry)
            unverified_hypotheses[h_key] = {
                "content": original_content,
                "claim": claim_text,
                "epistemic_status": "HYPOTHESIS_UNPROVEN",
                "assertion_status": declared_status,
                "self_promotion_blocked": self_promotion_attempted,
                "warning": "DO NOT TREAT AS PROVEN GROUND TRUTH IN REASONING",
            }
            if claim_text and claim_text in sanitized_ast_slice:
                sanitized_ast_slice = sanitized_ast_slice.replace(
                    claim_text, "[REDACTED_UNVERIFIED_HYPOTHESIS]"
                )
                leaked_claims_stripped.append(claim_text)

        sanitized_ast_sha256 = hashlib.sha256(sanitized_ast_slice.encode("utf-8")).hexdigest()
        now_ns = time.time_ns()
        now_ts = now_ns / 1_000_000_000.0
        content_digest = hashlib.sha256(
            json.dumps(
                {
                    "package_digest": str(package_digest or ""),
                    "target_llm": resolved_target_llm,
                    "sanitized_ast_sha256": sanitized_ast_sha256,
                    "proven_ground_truth": clean_facts,
                    "quarantined_hypotheses": quarantined_hypotheses,
                    "leaked_claims_stripped": leaked_claims_stripped,
                },
                sort_keys=True,
                default=str,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        dispatch_id = hashlib.sha256(
            f"{content_digest}|{now_ns}".encode("utf-8")
        ).hexdigest()[:24]

        result: Dict[str, Any] = {
            "dispatch_id": dispatch_id,
            "target_llm": resolved_target_llm,
            "pre_sanitization_passed": pre_check.passed,
            "sanitized_target_slice_ast": sanitized_ast_slice,
            "sanitized_ast_sha256": sanitized_ast_sha256,
            "proven_ground_truth": clean_facts,
            "quarantined_hypotheses": quarantined_hypotheses,
            "unverified_hypotheses": unverified_hypotheses,
            "leaked_claims_stripped": leaked_claims_stripped,
            "self_promotion_blocked_count": self_promotion_blocked_count,
            "strict_segregation_flag": True,
            "quarantine_active": True,
            "context_hygiene_passed": True,
            "hygiene_verdict": "VALID",
        }

        # Optional typed SQLite WAL persistence (additive only; never called on pure in-memory checks)
        if sqlite_db_path is not None:
            from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock

            db_p = Path(sqlite_db_path)
            db_p.parent.mkdir(parents=True, exist_ok=True)
            lock_p = db_p.parent / "sophia_sqlite.writer.lock"
            with acquire_edge_writer_lock(lock_p):
                conn = sqlite3.connect(str(db_p), timeout=5.0, check_same_thread=False)
                try:
                    conn.execute("PRAGMA journal_mode = WAL;")
                    conn.execute("PRAGMA synchronous = NORMAL;")
                    conn.execute("PRAGMA busy_timeout = 5000;")
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS puma_sanitized_dispatch_packets (
                            dispatch_id TEXT PRIMARY KEY,
                            package_digest TEXT NOT NULL,
                            target_llm TEXT NOT NULL,
                            hygiene_verdict TEXT NOT NULL,
                            strict_segregation_flag INTEGER NOT NULL,
                            proven_facts_count INTEGER NOT NULL,
                            quarantined_hypotheses_count INTEGER NOT NULL,
                            leaked_claims_stripped_count INTEGER NOT NULL,
                            sanitized_ast_sha256 TEXT NOT NULL,
                            created_at REAL NOT NULL
                        );
                        """
                    )
                    conn.execute(
                        """
                        INSERT INTO puma_sanitized_dispatch_packets (
                            dispatch_id, package_digest, target_llm, hygiene_verdict,
                            strict_segregation_flag, proven_facts_count,
                            quarantined_hypotheses_count, leaked_claims_stripped_count,
                            sanitized_ast_sha256, created_at
                        ) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                        ON CONFLICT(dispatch_id) DO UPDATE SET
                            hygiene_verdict = excluded.hygiene_verdict,
                            proven_facts_count = excluded.proven_facts_count,
                            quarantined_hypotheses_count = excluded.quarantined_hypotheses_count,
                            leaked_claims_stripped_count = excluded.leaked_claims_stripped_count,
                            created_at = excluded.created_at;
                        """,
                        (
                            dispatch_id,
                            str(package_digest or ""),
                            resolved_target_llm,
                            "VALID",
                            len(clean_facts),
                            len(quarantined_hypotheses),
                            len(leaked_claims_stripped),
                            sanitized_ast_sha256,
                            now_ts,
                        ),
                    )
                    conn.commit()
                finally:
                    conn.close()
            result["sqlite_persisted"] = True

        # Optional Arrow IPC v2 context export (`puma_dispatch_context.arrow`)
        if arrow_path is not None:
            import pyarrow as pa
            import pyarrow.ipc as pa_ipc

            a_path = Path(arrow_path)
            a_path.parent.mkdir(parents=True, exist_ok=True)
            item_keys: List[str] = []
            epistemic_statuses: List[str] = []
            assertion_statuses: List[str] = []
            payloads: List[str] = []
            for fk, fv in clean_facts.items():
                item_keys.append(fk)
                epistemic_statuses.append("VERIFIED_AXIOM")
                assertion_statuses.append("CONFIRMED")
                payloads.append(json.dumps(fv.get("fact"), sort_keys=True, default=str))
            for q in quarantined_hypotheses:
                item_keys.append(str(q["key"]))
                epistemic_statuses.append("HYPOTHESIS_UNPROVEN")
                assertion_statuses.append(str(q["assertion_status"]))
                payloads.append(str(q["claim"]))

            schema = pa.schema(
                [
                    pa.field("item_key", pa.string(), nullable=False),
                    pa.field("epistemic_status", pa.string(), nullable=False),
                    pa.field("assertion_status", pa.string(), nullable=False),
                    pa.field("payload", pa.string(), nullable=False),
                ],
                metadata={
                    b"schema_version": b"1",
                    b"dispatch_id": dispatch_id.encode("utf-8"),
                    b"target_llm": resolved_target_llm.encode("utf-8"),
                    b"complete": b"1",
                },
            )
            batch = pa.RecordBatch.from_arrays(
                [
                    pa.array(item_keys, type=pa.string()),
                    pa.array(epistemic_statuses, type=pa.string()),
                    pa.array(assertion_statuses, type=pa.string()),
                    pa.array(payloads, type=pa.string()),
                ],
                schema=schema,
            )
            fd, tmp_name = tempfile.mkstemp(prefix=a_path.name + ".", suffix=".tmp", dir=str(a_path.parent))
            try:
                with os.fdopen(fd, "wb") as stream:
                    with pa_ipc.new_file(stream, schema) as writer:
                        writer.write_batch(batch)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp_name, a_path)
            finally:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
            result["arrow_path"] = str(a_path)

        return result

    @staticmethod
    def _coerce_abilities(raw: Any) -> Set[str]:
        if isinstance(raw, (set, frozenset, list, tuple)):
            return {str(a).strip().lower() for a in raw if str(a).strip()}
        if isinstance(raw, str):
            return {tok.strip().lower() for tok in re.split(r"[\s,|]+", raw) if tok.strip()}
        return set()

    @classmethod
    def _coerce_struct_defs(cls, candidate: Any) -> List[StructDef]:
        if isinstance(candidate, StructDef):
            return [candidate]
        if not isinstance(candidate, dict):
            sdef = getattr(candidate, "struct_def", None)
            if isinstance(sdef, StructDef):
                return [sdef]
            return []

        structs: List[StructDef] = []
        raw_sdef = candidate.get("struct_def")
        if isinstance(raw_sdef, StructDef):
            structs.append(raw_sdef)
        elif isinstance(raw_sdef, dict):
            structs.append(
                StructDef(
                    name=str(raw_sdef.get("name") or candidate.get("struct_name") or "TargetStruct"),
                    abilities=cls._coerce_abilities(raw_sdef.get("abilities", ())),
                    fields=dict(raw_sdef.get("fields") or {}),
                    module_name=str(raw_sdef.get("module_name") or candidate.get("module_name") or "main"),
                )
            )

        for item in candidate.get("structs") or []:
            if isinstance(item, StructDef):
                structs.append(item)
            elif isinstance(item, dict):
                structs.append(
                    StructDef(
                        name=str(item.get("name") or "TargetStruct"),
                        abilities=cls._coerce_abilities(item.get("abilities", ())),
                        fields=dict(item.get("fields") or {}),
                        module_name=str(item.get("module_name") or candidate.get("module_name") or "main"),
                    )
                )

        if not structs and ("abilities" in candidate or "struct_name" in candidate):
            structs.append(
                StructDef(
                    name=str(candidate.get("struct_name") or candidate.get("name") or candidate.get("invariant_id") or "TargetStruct"),
                    abilities=cls._coerce_abilities(candidate.get("abilities", ())),
                    fields=dict(candidate.get("fields") or {}),
                    module_name=str(candidate.get("module_name") or "main"),
                )
            )
        return structs

    @staticmethod
    def _coerce_ptb_commands(candidate: Any) -> List[PtbCommand]:
        raw_cmds = (
            candidate.get("ptb_commands") or candidate.get("commands")
            if isinstance(candidate, dict)
            else getattr(candidate, "ptb_commands", None)
        )
        if not raw_cmds:
            return []
        cmds: List[PtbCommand] = []
        for idx, c in enumerate(raw_cmds):
            if isinstance(c, PtbCommand):
                cmds.append(c)
            elif isinstance(c, dict):
                cmds.append(
                    PtbCommand(
                        command_index=int(c.get("command_index", idx)),
                        command_type=str(c.get("command_type") or "MoveCall"),
                        target_module=str(c.get("target_module") or "main"),
                        target_function=str(c.get("target_function") or ""),
                        arguments=[str(a) for a in (c.get("arguments") or [])],
                        produces_output=[str(o) for o in (c.get("produces_output") or [])],
                    )
                )
        return cmds

    def validate_candidate_invariants(self, candidates: Any) -> List[CandidateValidationResult]:
        """Deterministic pre-compilation validator over candidate invariants using loaded MeTTa rules.

        Evaluates Hot-Potato linearity (`is-hot-potato`, `validate-hot-potato-consumption`),
        ability drop/store and `can-public-transfer` (`validate-transfer-safety`), and optional
        context hygiene (`validate-context-hygiene`, `is-verified-ground-truth`) before
        PropertySpec compilation.

        Returns a list of `(is_valid, matched_rules, rejection_reason)` results (one per candidate).
        """
        if candidates is None:
            return []
        if isinstance(candidates, dict) or isinstance(candidates, StructDef):
            candidate_list = [candidates]
        elif isinstance(candidates, Iterable) and not isinstance(candidates, (str, bytes)):
            candidate_list = list(candidates)
        else:
            candidate_list = [candidates]

        if not self.parsed_metta_rules and self.metta_file_path and os.path.exists(self.metta_file_path):
            self.load_metta_rules()

        builtins = {"has-ability": lambda s, ab: str(ab) in s.abilities}
        results: List[CandidateValidationResult] = []

        for cand in candidate_list:
            matched_rules: List[str] = []
            rejection_reasons: List[str] = []

            def _add_rule(name: str) -> None:
                if name not in matched_rules:
                    matched_rules.append(name)

            cand_dict: Dict[str, Any] = cand if isinstance(cand, dict) else {}
            structs = self._coerce_struct_defs(cand)
            ptb_cmds = self._coerce_ptb_commands(cand)
            transfer_fn = str(
                cand_dict.get("transfer_function")
                or cand_dict.get("transfer_method")
                or cand_dict.get("target_function")
                or cand_dict.get("function_name")
                or ""
            ).strip()
            kind = str(cand_dict.get("kind") or cand_dict.get("role") or cand_dict.get("struct_kind") or "").strip().lower()

            for sdef in structs:
                # 1. MeTTa is-hot-potato & Hot-Potato Linearity
                if "is-hot-potato" in self.parsed_metta_rules:
                    is_hp = bool(self.evaluate_metta_rule("is-hot-potato", [sdef], builtins))
                    _add_rule("is-hot-potato")
                else:
                    is_hp = sdef.is_hot_potato

                if (kind == "hot_potato" or cand_dict.get("is_hot_potato") is True) and not is_hp:
                    _add_rule("validate-hot-potato-consumption")
                    rejection_reasons.append(
                        f"Hot-Potato struct '{sdef.name}' illegally carries drop/store abilities: {sorted(sdef.abilities)}"
                    )

                if ptb_cmds:
                    hp_res = self.check_hot_potato_linearity(sdef, ptb_cmds)
                    _add_rule("validate-hot-potato-consumption")
                    if not hp_res.passed:
                        rejection_reasons.append(hp_res.details)
                elif is_hp and (
                    cand_dict.get("consumed") is False
                    or cand_dict.get("hot_potato_consumed") is False
                    or cand_dict.get("unconsumed_hot_potato") is True
                ):
                    _add_rule("validate-hot-potato-consumption")
                    rejection_reasons.append(
                        f"Hot-Potato '{sdef.name}' is marked unconsumed within PTB scope."
                    )

                # 2. MeTTa can-public-transfer & Ability Drop/Store / Transfer Safety
                if "can-public-transfer" in self.parsed_metta_rules:
                    can_pub = bool(self.evaluate_metta_rule("can-public-transfer", [sdef], builtins))
                    _add_rule("can-public-transfer")
                else:
                    can_pub = sdef.can_public_transfer

                if kind == "capability":
                    cap_res = self.check_capability_safety(sdef)
                    _add_rule("validate-capability-safety")
                    if not cap_res.passed:
                        rejection_reasons.append(cap_res.details)

                if kind == "shared_object":
                    if "is-shared-object-valid" in self.parsed_metta_rules:
                        shared_ok = bool(self.evaluate_metta_rule("is-shared-object-valid", [sdef], builtins))
                        _add_rule("is-shared-object-valid")
                    else:
                        shared_ok = "key" in sdef.abilities
                    if not shared_ok:
                        rejection_reasons.append(
                            f"SharedObject struct '{sdef.name}' requires 'key' ability (has {sorted(sdef.abilities)})."
                        )

                if cand_dict.get("require_public_transfer") is True and not can_pub:
                    _add_rule("validate-transfer-safety")
                    rejection_reasons.append(
                        f"Struct '{sdef.name}' lacks key+store abilities required by can-public-transfer (has {sorted(sdef.abilities)})."
                    )

                if transfer_fn:
                    tr_res = self.check_ability_invariance(sdef, transfer_fn)
                    _add_rule("validate-transfer-safety")
                    if not tr_res.passed:
                        rejection_reasons.append(tr_res.details)

            if "issued_receipts" in cand_dict or "consumed_receipts" in cand_dict:
                bij_res = self.verify_hot_potato_bijection(
                    cand_dict.get("issued_receipts") or [],
                    cand_dict.get("consumed_receipts") or [],
                )
                _add_rule("validate-hot-potato-bijection")
                if not bij_res["is_bijective"]:
                    rejection_reasons.append(bij_res["details"])

            # 3. Context hygiene / verified ground truth (when present on candidate)
            ctx_pkt = cand_dict.get("context_packet")
            if ctx_pkt is None and ("target_slice_ast" in cand_dict or "hypotheses" in cand_dict):
                ctx_pkt = cand_dict
            if isinstance(ctx_pkt, dict):
                hyg_res = self.check_context_hygiene(
                    ctx_pkt, target_llm=str(cand_dict.get("target_llm") or "Argon")
                )
                _add_rule("validate-context-hygiene")
                if not hyg_res.passed:
                    rejection_reasons.append(hyg_res.details)

            if cand_dict.get("require_verified_ground_truth") is True:
                claim_status = str(
                    cand_dict.get("assertion_status") or cand_dict.get("claim_status") or "HYPOTHESIZED"
                ).upper()
                _add_rule("is-verified-ground-truth")
                is_truth = (
                    bool(self.evaluate_metta_rule("is-verified-ground-truth", [claim_status]))
                    if "is-verified-ground-truth" in self.parsed_metta_rules
                    else claim_status in ("CONFIRMED", "EXTRACTED")
                )
                if not is_truth:
                    rejection_reasons.append(
                        f"Candidate claim status '{claim_status}' is not verified ground truth."
                    )

            results.append(
                CandidateValidationResult(
                    is_valid=len(rejection_reasons) == 0,
                    matched_rules=matched_rules,
                    rejection_reason="; ".join(rejection_reasons) if rejection_reasons else None,
                )
            )

        return results


if __name__ == "__main__":
    engine = PumaSymbolicEngine()
    # Test hot potato
    hp = StructDef(name="FlashReceipt", abilities=set())
    cmds = [
        PtbCommand(0, "MoveCall", "navi_prime", "borrow_flash", ["1000"], ["FlashReceipt"]),
        PtbCommand(1, "MoveCall", "navi_prime", "repay_flash", ["FlashReceipt", "1005"], []),
    ]
    res = engine.check_hot_potato_linearity(hp, cmds)
    print("Hot potato test:", res.verdict, res.details)
