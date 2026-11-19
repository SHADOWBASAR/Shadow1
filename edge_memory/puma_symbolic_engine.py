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
from typing import Any, Dict, List, Optional, Set, Tuple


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


def _default_metta_rules_path() -> str:
    env_path = os.environ.get("SHADOW_PUMA_METTA_PATH", "").strip()
    if env_path:
        return env_path
    local_candidate = Path(__file__).resolve().parent / "move_rules.metta"
    if local_candidate.exists():
        return str(local_candidate)
    return str(Path(__file__).resolve().parents[1] / "data" / "memory" / "move_rules.metta")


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

            # Check if command produces the linear type
            for out in cmd.produces_output:
                if struct_def.name in out:
                    produced = True
                    producer_idx = cmd.command_index
                    producer_cmd = cmd
                    unconsumed_producers.append(cmd.command_index)

        ordered_consumed = bool(produced and consumed and not unconsumed_producers and producer_idx < consumer_idx)

        # Evaluate loaded MeTTa rule `validate-hot-potato-consumption` when present
        if "validate-hot-potato-consumption" in self.parsed_metta_rules and produced:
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

        if produced and not ordered_consumed:
            return RuleEvaluationResult(
                rule_name="HotPotatoLinearity",
                passed=False,
                verdict="VIOLATION",
                details=(
                    f"Hot-Potato '{struct_def.name}' produced at command {producer_idx} "
                    f"was not properly consumed after production within PTB scope (consumer_idx={consumer_idx})."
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
