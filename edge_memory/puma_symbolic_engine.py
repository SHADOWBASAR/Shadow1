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


class PumaSymbolicEngine:
    """Symbolic rule evaluator enforcing Move linearity and multi-agent hygiene."""

    def __init__(self, metta_file_path: str = "/home/or/shadow1/data/memory/move_rules.metta") -> None:
        self.metta_file_path = metta_file_path
        self.metta_rules: List[str] = []
        self.load_metta_rules()

    def load_metta_rules(self) -> None:
        """Load MeTTa symbolic expressions from file if present."""
        if os.path.exists(self.metta_file_path):
            try:
                with open(self.metta_file_path, "r", encoding="utf-8") as f:
                    self.metta_rules = [
                        line.strip() for line in f if line.strip() and not line.strip().startswith(";;")
                    ]
            except Exception as e:
                print(f"[PUMA Warning] Could not load MeTTa rules: {e}")

    def check_hot_potato_linearity(
        self,
        struct_def: StructDef,
        ptb_commands: List[PtbCommand],
    ) -> RuleEvaluationResult:
        """Rule 1: Verify that a linear type without `drop` produced in a PTB is consumed after production."""
        if "drop" in struct_def.abilities:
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
                    unconsumed_producers.append(cmd.command_index)

        if produced and (not consumed or unconsumed_producers or not (producer_idx < consumer_idx)):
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
        """Rule 2: Sui 2024 Ability Invariance for public transfer."""
        is_public_transfer = "public_transfer" in transfer_function.lower() or "public_freeze" in transfer_function.lower()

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
        """Rule 3: Multi-LLM Context Hygiene.

        Prohibits mixing unproven HYPOTHESIZED assertions into ground-truth Move AST slices
        without explicit status segregation metadata.
        """
        ast_slice = context_packet.get("target_slice_ast", "")
        hypotheses = context_packet.get("hypotheses", [])
        ground_truth = context_packet.get("ground_truth_facts", [])
        strict_segregated = context_packet.get("strict_segregation_flag", False)

        # Check if AST slice contains fabricated / hallucinated comments pretending to be facts
        for h in hypotheses:
            h_text = h if isinstance(h, str) else h.get("claim", "")
            if h_text and h_text in ast_slice and not strict_segregated:
                return RuleEvaluationResult(
                    rule_name="MultiLlmContextHygiene",
                    passed=False,
                    verdict="VIOLATION",
                    details=(
                        f"Unverified hypothesis '{h_text[:60]}' leaked into canonical AST slice for worker {target_llm} "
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
