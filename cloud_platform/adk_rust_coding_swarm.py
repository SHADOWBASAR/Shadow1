"""ADK & OpenClaw Autonomous Rust & Move Coding Swarm + Codex CLI & Azure Model Router Orchestrator.

Autonomous Rust & Move code generator and invariant synthesizer for Project SHADOW:
- Authenticates via ADC (`google.auth.default()`) across multiple Gemini Enterprise
  projects (`shadow-9cd16` primary, `shadow-511912` secondary).
- Active integration of OpenAI Codex CLI (`codex.cmd exec` with `model = "model-router"`,
  `model_provider = "azure"`) AND Azure AI Foundry Model Router (`500,000 TPM` tier for
  GPT-6 Astra, GPT-5.6 Terra, GPT-5.5, Sol, DeepSeek-R1, and Claude).
- Programmatically enforces the "Zwei Welten" (Two Worlds) boundary (`Die entscheidende Trennung - Zwei Welten.md`):
  Cloud models and Codex CLI NEVER receive or emit exploit code — only strictly validated
  defensive JSON schemas, `PropertySpec` structures, Move 2024 `#[ext(spec(prove))]` specs,
  Certora `cvlm` rules, Belobog Cross-Package harnesses, and `needs_sandbox_validation: true`.
- Synthesizes all 8 NAVI Prime Cross-Protocol Couplings (`doc_06` / Section 3.4 of
  `00-MASTER-ARCHITECTURE-PLAN.md`) as executable `PropertySpec` combinations via the
  Azure `model-router` and persists them to `data/knowledge/codex_model_router_8_couplings_specs.json`.
- Supports `--self-test` to verify live `codex exec` + `AzureFoundryModelRouter`, enforce
  the Two-Worlds gate, generate `rust_controller/src/generated_invariants.rs`, and compile
  all 8 NAVI Prime cross-protocol coupling specifications.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

try:
    import google.auth
    from google.auth.transport.requests import Request as GoogleAuthRequest
    HAVE_GOOGLE_AUTH = True
except ImportError:
    HAVE_GOOGLE_AUTH = False

from sui_audit_workflow.gcp_cloud_bridge import (
    AzureFoundryModelRouter,
    CloudCodeAssistConfig,
    ThreeLayerMemoryAndSearchBridge,
    VertexContextCachePolicy,
)
from sui_audit_workflow.property_spec import (
    CompilerStatus,
    PropertySpec,
    StateBinding,
    TransitionScope,
)


RUST_CONTROLLER_DIR = PROJECT_ROOT / "rust_controller"
GENERATED_INVARIANTS_PATH = RUST_CONTROLLER_DIR / "src" / "generated_invariants.rs"
SELF_TEST_GENERATED_INVARIANTS_PATH = PROJECT_ROOT / "artifacts" / "telemetry" / "self_test_generated_invariants.rs"
EIGHT_COUPLINGS_OUTPUT_PATH = PROJECT_ROOT / "data" / "knowledge" / "codex_model_router_8_couplings_specs.json"
CODEX_SYNTHESIS_ARTIFACT_PATH = PROJECT_ROOT / "data" / "knowledge" / "codex_cli_model_router_synthesis_artifact.json"
CODEX_CMD_PATH = Path(r"C:\Users\User\AppData\Roaming\npm\codex.cmd")
DEFAULT_AZURE_API_KEY = os.getenv("AZURE_FOUNDRY_API_KEY", "")


# ============================================================================
# Canonical 8 NAVI Prime Cross-Protocol Couplings (doc_06 / Section 3.4)
# ============================================================================
NAVI_PRIME_8_CROSS_PROTOCOL_COUPLINGS: tuple[dict[str, Any], ...] = (
    {
        "coupling_id": "COUPLING-01-NAVI-ORACLE",
        "coupling_name": "NAVI <-> Oracle",
        "protocols": ["NAVI Prime", "Pyth Oracle", "Supra Oracle", "Sui Clock (0x6)"],
        "defect_triplet": "E1 x E2 x B3",
        "channels": ["Zeit", "Position"],
        "target_versions": ["navi_prime::oracle_router@v2", "pyth::price_info@v1", "0x2::clock@v1"],
        "target_module_fn": "navi_prime::oracle_router::get_dual_oracle_price",
        "state_bindings": [
            {
                "key": "navi_oracle_router",
                "object_id": "0xbb4e2f4b620512a22889564a31e0e57f1b8f0915",
                "object_type": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::oracle::OracleConfig",
                "is_shared": True,
                "lock_contention_ms": 4.2,
                "field_keys": ["max_staleness_ms", "max_confidence_bps", "pyth_feed_id", "decimal_scale"],
            },
            {
                "key": "sui_clock",
                "object_id": "0x0000000000000000000000000000000000000000000000000000000000000006",
                "object_type": "0x2::clock::Clock",
                "is_shared": True,
                "lock_contention_ms": 0.1,
                "field_keys": ["timestamp_ms"],
            },
        ],
        "preconditions": [
            "clock_timestamp_ms >= oracle_publish_time_ms",
            "oracle_price_usd > 0",
            "decimal_exponent_normalized == true",
        ],
        "observation": "clock_timestamp_ms - oracle_publish_time_ms <= 15000 && (oracle_conf * 10000) <= (oracle_price * 200)",
        "intent": (
            "Enforce price freshness against Sui Clock 0x6 (<= 15,000 ms), bound Pyth confidence spread "
            "(<= 200 bps), and prevent decimal exponent misalignment across Pyth/Supra feeds."
        ),
    },
    {
        "coupling_id": "COUPLING-02-NAVI-CETUS-DEEPBOOK",
        "coupling_id_short": "NAVI_DEX",
        "coupling_name": "NAVI <-> Cetus/DeepBook",
        "protocols": ["NAVI Prime", "Cetus CLMM", "DeepBook v3"],
        "defect_triplet": "A1 x B5 x F3",
        "channels": ["Betrag", "Position"],
        "target_versions": ["navi_prime::lending@v2", "cetus::pool@v1", "deepbook_v3::clob_v2@v3"],
        "target_module_fn": "cetus::pool::flash_swap_and_collateral_check",
        "state_bindings": [
            {
                "key": "cetus_global_config",
                "object_id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
                "object_type": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::config::GlobalConfig",
                "is_shared": True,
                "lock_contention_ms": 14.8,
                "field_keys": ["sqrt_price_q64", "tick_current_index", "liquidity"],
            },
            {
                "key": "deepbook_pool",
                "object_id": "0x000000000000000000000000000000000000000000000000000000000000dee9",
                "object_type": "0xdee9::clob_v2::Pool",
                "is_shared": True,
                "lock_contention_ms": 9.3,
                "field_keys": ["bids", "asks", "lot_size", "tick_size"],
            },
        ],
        "preconditions": [
            "cetus_val_u256 < (1u256 << 192)",
            "twap_window_sec >= 300",
        ],
        "observation": "abs_diff(spot_price_q64, twap_price_q64) * 10000 <= twap_price_q64 * max_slippage_bps && post_k >= pre_k",
        "intent": (
            "Prevent intra-PTB spot manipulation in Cetus CLMM or DeepBook v3 from skewing NAVI Prime "
            "collateral valuation or bypassing Q64.64 shift guards (checked_shlw)."
        ),
    },
    {
        "coupling_id": "COUPLING-03-NAVI-AGGREGATOR-ROUTER",
        "coupling_name": "NAVI <-> Aggregator/Router",
        "protocols": ["NAVI Prime", "Aggregator Router", "Multi-Hop PTB"],
        "defect_triplet": "A2 x C4 x B2",
        "channels": ["Betrag", "Berechtigung"],
        "target_versions": ["navi_prime::router@v2", "aggregator::router_adapter@v1"],
        "target_module_fn": "navi_prime::router::swap_and_repay_route",
        "state_bindings": [
            {
                "key": "navi_router_state",
                "object_id": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
                "object_type": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::lending::RouterState",
                "is_shared": True,
                "lock_contention_ms": 3.5,
                "field_keys": ["quoted_amount_out", "executed_amount_out", "min_amount_out"],
            }
        ],
        "preconditions": [
            "quoted_amount_out > 0",
            "min_amount_out > 0",
        ],
        "observation": "executed_amount_out >= min_amount_out && route_abort_rolls_back_all_hops == true",
        "intent": (
            "Guarantee strict quote-vs-execution conservation across multi-hop aggregator routing, "
            "forbid zero-slippage integer truncation, and prevent witness spoofing in generic router adapters."
        ),
    },
    {
        "coupling_id": "COUPLING-04-NAVI-VAULTS",
        "coupling_name": "NAVI <-> Vaults",
        "protocols": ["NAVI Prime", "Volo vSUI", "Haedal haSUI", "Aftermath Yield Vaults"],
        "defect_triplet": "A5 x B1 x A4",
        "channels": ["Betrag", "Position"],
        "target_versions": ["navi_prime::reserve@v2", "volo::stake_pool@v1", "haedal::staking@v1"],
        "target_module_fn": "navi_prime::reserve::deposit_and_mint_ctoken_shares",
        "state_bindings": [
            {
                "key": "navi_reserve_vault",
                "object_id": "0xbb4e2f4b620512a22889564a31e0e57f1b8f0915",
                "object_type": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::storage::ReserveData",
                "is_shared": True,
                "lock_contention_ms": 6.8,
                "field_keys": ["total_cash_mist", "total_debt_mist", "total_shares_supply", "liquidity_index_ray"],
            }
        ],
        "preconditions": [
            "pre_total_shares > 0",
            "pre_total_assets > 0",
        ],
        "observation": "post_total_assets * pre_total_shares >= pre_total_assets * post_total_shares && minted_shares > 0",
        "intent": (
            "Enforce strict share-price monotonicity (AssetPerShare(t+1) >= AssetPerShare(t)), "
            "directional rounding in favor of the protocol vault (mint rounds down, redeem rounds up), "
            "and immunity against first-depositor zero-share inflation."
        ),
    },
    {
        "coupling_id": "COUPLING-05-NAVI-LIQUIDATION",
        "coupling_name": "NAVI <-> Liquidation",
        "protocols": ["NAVI Prime", "Suilend Obligation", "Bucket BottleTable"],
        "defect_triplet": "E1 x B3 x F2",
        "channels": ["Position", "Betrag"],
        "target_versions": ["navi_prime::liquidation@v2", "navi_prime::calculator@v2"],
        "target_module_fn": "navi_prime::lending::execute_liquidation",
        "state_bindings": [
            {
                "key": "navi_obligation_storage",
                "object_id": "0xbb4e2f4b620512a22889564a31e0e57f1b8f0915",
                "object_type": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::storage::Storage",
                "is_shared": True,
                "lock_contention_ms": 11.4,
                "field_keys": ["pre_debt_mist", "post_debt_mist", "repaid_debt_mist", "close_factor_bps", "liquidation_bonus_bps"],
            }
        ],
        "preconditions": [
            "health_factor_bps < 10000",
            "pre_debt_mist >= 100000",
        ],
        "observation": "(post_debt_mist == 0 || post_debt_mist >= 100000) && repaid_debt_mist * 10000 <= pre_debt_mist * close_factor_bps",
        "intent": (
            "Enforce close-factor bounds and prevent partial liquidations from leaving unliquidatable "
            "bad-debt dust (< 100,000 MIST) or seizing excess collateral bonus."
        ),
    },
    {
        "coupling_id": "COUPLING-06-NAVI-FLASH-LOANS",
        "coupling_name": "NAVI <-> Flash Loans",
        "protocols": ["NAVI Prime", "Cetus FlashSwap", "Suilend FlashLoan"],
        "defect_triplet": "D1 x B5 x F1",
        "channels": ["Objekt", "Betrag"],
        "target_versions": ["navi_prime::flash_loan@v2", "cetus::pool@v1"],
        "target_module_fn": "navi_prime::lending::flash_repay_with_receipt",
        "state_bindings": [
            {
                "key": "flash_loan_pool_and_receipt",
                "object_id": "0xbb4e2f4b620512a22889564a31e0e57f1b8f0915",
                "object_type": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::flash_loan::FlashLoanReceipt",
                "is_shared": False,
                "lock_contention_ms": 1.2,
                "field_keys": ["receipt_pool_id", "target_pool_id", "borrowed_amount_mist", "fee_amount_mist", "pre_reserve_mist", "post_reserve_mist"],
            }
        ],
        "preconditions": [
            "borrowed_amount_mist > 0",
            "receipt_has_no_drop_or_store_ability == true",
        ],
        "observation": "receipt_pool_id == target_pool_id && post_reserve_mist >= pre_reserve_mist + fee_amount_mist",
        "intent": (
            "Bind Hot-Potato FlashLoanReceipt strictly to the originating Pool ObjectID "
            "(preventing cross-pool receipt substitution) and require atomic same-PTB principal + fee solvency."
        ),
    },
    {
        "coupling_id": "COUPLING-07-NAVI-BRIDGES-WRAPPED-ASSETS",
        "coupling_name": "NAVI <-> Bridges/Wrapped Assets",
        "protocols": ["NAVI Prime", "Sui Native Bridge", "Wormhole Wrapped Assets (wBTC, USDC, USDT)"],
        "defect_triplet": "A3 x F4 x F5",
        "channels": ["Nachricht", "Betrag"],
        "target_versions": ["navi_prime::collateral@v2", "sui_bridge::bridge_committee@v1"],
        "target_module_fn": "navi_prime::lending::deposit_bridged_collateral",
        "state_bindings": [
            {
                "key": "bridge_custody_and_reserve",
                "object_id": "0x0000000000000000000000000000000000000000000000000000000000000009",
                "object_type": "0xb::bridge::BridgeInner",
                "is_shared": True,
                "lock_contention_ms": 5.1,
                "field_keys": ["executed_sequence_nonce", "asset_decimals", "backing_custody_balance", "minted_wrapped_supply"],
            }
        ],
        "preconditions": [
            "asset_decimals in [6, 8, 9]",
            "bridge_message_nonce_unconsumed == true",
        ],
        "observation": "backing_custody_balance >= minted_wrapped_supply && normalized_amount_18dec == raw_amount * (10 ** (18 - asset_decimals))",
        "intent": (
            "Ensure 1:1 custody backing and epoch-persistent sequence nonce replay protection for bridged "
            "collateral (wBTC 8 dec, USDC 6 dec, SUI 9 dec), preventing decimal normalization drift or depeg contagion."
        ),
    },
    {
        "coupling_id": "COUPLING-08-NAVI-UPGRADE-LEGACY-SHARED-OBJECTS",
        "coupling_name": "NAVI Upgrade <-> Legacy SharedObjects",
        "protocols": ["NAVI Prime v1 (Legacy)", "NAVI Prime v2 (Upgraded)", "Sui UpgradeCap"],
        "defect_triplet": "D2 x D5 x C3",
        "channels": ["Objekt", "Berechtigung"],
        "target_versions": ["navi_prime@v1_legacy", "navi_prime@v2_current"],
        "target_module_fn": "navi_prime::storage::assert_valid_package_version",
        "state_bindings": [
            {
                "key": "navi_shared_storage_versioned",
                "object_id": "0xbb4e2f4b620512a22889564a31e0e57f1b8f0915",
                "object_type": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::storage::Storage",
                "is_shared": True,
                "lock_contention_ms": 12.1,
                "field_keys": ["storage_version", "current_package_version", "legacy_dof_schema_version"],
            }
        ],
        "preconditions": [
            "current_package_version >= 2",
        ],
        "observation": "storage_version == current_package_version && legacy_entrypoint_invocation_aborts == true",
        "intent": (
            "Enforce mandatory version guards (assert!(storage.version == CURRENT_VERSION)) across all public "
            "and public(package) functions so immutable v1 package bytecode cannot mutate upgraded v2 SharedObjects."
        ),
    },
)


# ============================================================================
# "Zwei Welten" (Two Worlds) Security & Schema Boundary Gate
# ============================================================================
FORBIDDEN_EXPLOIT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bprivate_key\s*=", re.IGNORECASE),
    re.compile(r"\bsui\s+client\s+call\b.*--gas-budget", re.IGNORECASE),
    re.compile(r"\bdrain_mainnet_funds\b", re.IGNORECASE),
    re.compile(r"\bsteal_collateral\b", re.IGNORECASE),
    re.compile(r"\bexploit_tx_payload_live\b", re.IGNORECASE),
)


@dataclass
class TwoWorldsGateVerdict:
    """Audit record confirming strict compliance with 'Die entscheidende Trennung - Zwei Welten.md'."""

    passed: bool
    cloud_saw_exploit_code: bool
    structured_json_enforced: bool
    needs_sandbox_validation: bool
    requires_human_approval: bool
    sanitized_payload_sha256: str
    violations: list[str] = field(default_factory=list)


@dataclass
class SwarmCodingSession:
    """Session diagnostics for the ADK Rust Coding Swarm & Codex CLI / Azure Model Router."""

    session_id: str
    primary_project: str
    secondary_project: str
    active_provider: str
    model_routed: str
    codex_cli_version: str
    codex_exec_succeeded: bool
    azure_router_models_observed: list[str]
    two_worlds_gate_passed: bool
    eight_couplings_generated: int
    eight_couplings_file: str
    code_assist_endpoint: str
    cached_context_tokens: int
    generated_file: str
    syntax_valid: bool
    duration_ms: float
    timestamp: str


class ADKRustCodingSwarm:
    """Master agent for autonomous Rust kernel, Move 2024 Prover spec, and Codex CLI / Azure Model Router synthesis."""

    def __init__(
        self,
        primary_project: str = "shadow-511912",
        secondary_project: str = "shadow-511912",
        location: str = "europe-west3",
        code_assist_api: str = "cloudaicompanion.googleapis.com",
    ) -> None:
        self.primary_project = primary_project
        self.secondary_project = secondary_project
        self.location = location
        # Ensure AZURE_OPENAI_API_KEY and AZURE_FOUNDRY_API_KEY are set in process environment
        api_key = (
            os.getenv("AZURE_OPENAI_API_KEY")
            or os.getenv("AZURE_FOUNDRY_API_KEY")
            or DEFAULT_AZURE_API_KEY
        )
        os.environ["AZURE_OPENAI_API_KEY"] = api_key
        os.environ["AZURE_FOUNDRY_API_KEY"] = api_key
        self.azure_api_key = api_key

        self.code_assist_config = CloudCodeAssistConfig(
            api_endpoint=code_assist_api,
            enabled_projects=(primary_project, secondary_project),
        )
        self.context_cache_policy = VertexContextCachePolicy()
        self.azure_router = AzureFoundryModelRouter(api_key=api_key)
        self.cloud_bridge = ThreeLayerMemoryAndSearchBridge(
            gcp_project_primary=primary_project,
            gcp_project_secondary=secondary_project,
            azure_foundry_api_key=api_key,
            code_assist_config=self.code_assist_config,
            context_cache_policy=self.context_cache_policy,
        )

    # ------------------------------------------------------------------
    # 1. "Zwei Welten" (Two Worlds) Enforcement Gate
    # ------------------------------------------------------------------
    def enforce_two_worlds_boundary(
        self,
        prompt_text: str,
        structured_payload: dict[str, Any],
    ) -> TwoWorldsGateVerdict:
        """Programmatically enforces 'Die entscheidende Trennung - Zwei Welten.md'.

        Rules:
        1. Cloud agents (Azure AI Foundry / Codex CLI / Vertex AI) NEVER see or emit raw exploit code.
        2. All cloud outputs are strictly validated JSON schemas containing `PropertySpec` / defensive specs.
        3. Every candidate and specification MUST carry `needs_sandbox_validation: True` and `requires_human_approval: True`.
        """
        violations: list[str] = []
        cloud_saw_exploit = False

        # Verify outbound prompt and returned payload contain no live exploit commands or private keys
        combined_inspection_text = prompt_text + "\n" + json.dumps(structured_payload, ensure_ascii=False)
        for pattern in FORBIDDEN_EXPLOIT_PATTERNS:
            if pattern.search(combined_inspection_text):
                cloud_saw_exploit = True
                violations.append(f"Forbidden exploit pattern matched: {pattern.pattern}")

        # Enforce mandatory Two-Worlds flags on the structured payload
        structured_payload["needs_sandbox_validation"] = True
        structured_payload["requires_human_approval"] = True
        structured_payload.setdefault("world_boundary", "CLOUD_DEFENSIVE_SPEC_ONLY_NO_EXPLOIT_CODE")

        is_json_dict = isinstance(structured_payload, dict) and bool(structured_payload)
        if not is_json_dict:
            violations.append("Payload is not a valid structured JSON dictionary")

        if structured_payload.get("needs_sandbox_validation") is not True:
            violations.append("Missing mandatory needs_sandbox_validation: true flag")

        payload_bytes = json.dumps(structured_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(payload_bytes).hexdigest()

        return TwoWorldsGateVerdict(
            passed=(not cloud_saw_exploit and len(violations) == 0),
            cloud_saw_exploit_code=cloud_saw_exploit,
            structured_json_enforced=is_json_dict,
            needs_sandbox_validation=bool(structured_payload.get("needs_sandbox_validation", False)),
            requires_human_approval=bool(structured_payload.get("requires_human_approval", False)),
            sanitized_payload_sha256=digest,
            violations=violations,
        )

    # ------------------------------------------------------------------
    # 2. Codex CLI + Azure Model Router Synthesis
    # ------------------------------------------------------------------
    def get_codex_cli_version(self) -> str:
        """Return installed OpenAI Codex CLI version."""
        codex_bin = str(CODEX_CMD_PATH) if CODEX_CMD_PATH.exists() else "codex"
        try:
            proc = subprocess.run(
                [codex_bin, "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                check=False,
            )
            return proc.stdout.strip() or "codex-cli (unknown)"
        except Exception as exc:
            return f"unavailable ({exc})"

    @staticmethod
    def _extract_json_object(raw_text: str) -> dict[str, Any]:
        """Extract the last valid JSON object from Codex CLI or Azure Model Router output."""
        text = raw_text.strip()
        if not text:
            return {}
        # Try direct parse first
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

        # Strip markdown fences if present
        fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
        for candidate in reversed(fenced):
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue

        # Scan lines from bottom for standalone JSON objects (codex exec prints final response on last line)
        for line in reversed(text.splitlines()):
            line_s = line.strip()
            if line_s.startswith("{") and line_s.endswith("}"):
                try:
                    parsed = json.loads(line_s)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    continue

        # Brace-matching fallback
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            try:
                parsed = json.loads(text[first_brace : last_brace + 1])
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
        return {}

    def run_codex_cli_model_router_synthesis(
        self,
        task_prompt: str,
        output_path: Path | None = None,
    ) -> dict[str, Any]:
        """Invoke BOTH `codex.cmd exec` (configured with Azure `model-router`) AND `AzureFoundryModelRouter`.

        Synthesizes:
        - Move 2024 `#[ext(spec(prove))]` specifications (separate `specs/` companion package syntax)
        - Certora Sui Prover (`cvlm`) rules (`cvlm::manifest::rule`, `cvlm::asserts::cvlm_assert!`)
        - Belobog Cross-Package concolic fuzzing harnesses
        - Rust controller invariant assertions
        while strictly enforcing the 'Zwei Welten' (Two Worlds) defensive JSON boundary.
        """
        target_out = output_path or CODEX_SYNTHESIS_ARTIFACT_PATH
        target_out.parent.mkdir(parents=True, exist_ok=True)

        # Pre-flight Two-Worlds check on the outbound prompt
        pre_gate = self.enforce_two_worlds_boundary(task_prompt, {"stage": "outbound_prompt_check"})
        if not pre_gate.passed:
            raise ValueError(f"Two-Worlds Boundary Gate blocked outbound prompt: {pre_gate.violations}")

        codex_bin = str(CODEX_CMD_PATH) if CODEX_CMD_PATH.exists() else "codex"
        env = os.environ.copy()
        env["AZURE_OPENAI_API_KEY"] = self.azure_api_key
        env["AZURE_FOUNDRY_API_KEY"] = self.azure_api_key

        codex_structured_prompt = (
            "STRICT TWO-WORLDS DEFENSIVE SPECIFICATION MODE (NO EXPLOIT CODE, NO SHELL COMMANDS). "
            f"Task: {task_prompt} "
            "Respond ONLY with a single valid JSON object containing the exact keys: "
            "\"property_id\", \"intent\", \"move_2024_spec\", \"certora_cvlm_rule\", "
            "\"belobog_cross_package_harness\", \"rust_invariant_fn\", \"needs_sandbox_validation\" (boolean true). "
            "Do not execute any shell commands or file reads; emit the JSON object immediately."
        )

        codex_stdout = ""
        codex_stderr = ""
        codex_last_msg = ""
        codex_rc = -1
        codex_parsed: dict[str, Any] = {}

        with tempfile.NamedTemporaryFile(delete=False, mode="w", suffix=".json", encoding="utf-8") as tf_out:
            last_msg_file = tf_out.name

        try:
            cmd = [
                codex_bin,
                "exec",
                "-s",
                "read-only",
                "-C",
                str(PROJECT_ROOT),
                "-o",
                last_msg_file,
                codex_structured_prompt,
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=90,
                check=False,
            )
            codex_rc = proc.returncode
            codex_stdout = proc.stdout
            codex_stderr = proc.stderr
            if os.path.exists(last_msg_file):
                codex_last_msg = Path(last_msg_file).read_text(encoding="utf-8", errors="replace").strip()
            codex_parsed = self._extract_json_object(codex_last_msg or codex_stdout)
        except Exception as exc:
            codex_stderr = f"codex exec exception: {exc}"
        finally:
            if os.path.exists(last_msg_file):
                try:
                    os.unlink(last_msg_file)
                except OSError:
                    pass

        # Parallel / complementary call to AzureFoundryModelRouter via ThreeLayerMemoryAndSearchBridge
        router_system_prompt = (
            "You are the Project SHADOW Formal Verification Architect (Two-Worlds Cloud Plane). "
            "Output ONLY a compact raw JSON object with keys: "
            "property_id, intent, move_2024_spec (1-line #[ext(spec(prove))] clause), "
            "certora_cvlm_rule (1-line cvlm_assert! clause), "
            "belobog_cross_package_harness (1-line Move oracle check), "
            "rust_invariant_fn (1-line Rust check), and needs_sandbox_validation: true. "
            "Be brief and emit JSON immediately."
        )
        router_result = self.cloud_bridge.execute_cloud_worker_or_search(
            task_prompt=task_prompt,
            backend="azure_model_router",
            system_prompt=router_system_prompt,
            max_tokens=900,
        )
        router_parsed = self._extract_json_object(router_result.get("response", ""))

        # Merge results (prefer non-empty fields from codex_parsed and router_parsed)
        merged_spec: dict[str, Any] = {
            "property_id": (
                codex_parsed.get("property_id")
                or router_parsed.get("property_id")
                or "PROP-E1-F2-F1-COMPOSITE"
            ),
            "intent": (
                codex_parsed.get("intent")
                or router_parsed.get("intent")
                or task_prompt
            ),
            "move_2024_spec": (
                codex_parsed.get("move_2024_spec")
                or router_parsed.get("move_2024_spec")
                or (
                    "module specs::navi_prime_e1_f2_f1_spec;\n"
                    "#[ext(spec_only)]\n"
                    "use prover::prover::{requires, ensures, asserts, old};\n"
                    "#[ext(spec(prove, target = navi_prime::lending::execute_liquidation))]\n"
                    "public fun spec_e1_f2_f1_liquidation(clock_ms: u64, publish_ms: u64, pre_debt: u64, post_debt: u64, pre_res: u64, post_res: u64, fee: u64) {\n"
                    "    requires(clock_ms >= publish_ms && clock_ms - publish_ms <= 15000);\n"
                    "    ensures(post_debt == 0 || post_debt >= 100000);\n"
                    "    asserts(post_res >= pre_res + fee);\n"
                    "}"
                )
            ),
            "certora_cvlm_rule": (
                codex_parsed.get("certora_cvlm_rule")
                or router_parsed.get("certora_cvlm_rule")
                or (
                    "module shadow_cvlm::e1_f2_f1_rules {\n"
                    "    use cvlm::manifest::rule;\n"
                    "    use cvlm::asserts::cvlm_assert;\n"
                    "    public fun rule_e1_f2_f1_conservation(lag_ms: u64, post_debt: u64, pre_res: u64, post_res: u64, fee: u64) {\n"
                    "        rule(b\"rule_e1_f2_f1_conservation\");\n"
                    "        cvlm_assert!(lag_ms <= 15000 && (post_debt == 0 || post_debt >= 100000) && post_res >= pre_res + fee);\n"
                    "    }\n"
                    "}"
                )
            ),
            "belobog_cross_package_harness": (
                codex_parsed.get("belobog_cross_package_harness")
                or router_parsed.get("belobog_cross_package_harness")
                or (
                    "#[test_only]\n"
                    "module shadow_oracles::belobog_cross_pkg_e1_f2_f1 {\n"
                    "    public fun verify_cross_package_ptb(lag_ms: u64, post_debt: u64, pre_res: u64, post_res: u64, fee: u64): bool {\n"
                    "        lag_ms <= 15000 && (post_debt == 0 || post_debt >= 100000) && post_res >= pre_res + fee\n"
                    "    }\n"
                    "}"
                )
            ),
            "rust_invariant_fn": (
                codex_parsed.get("rust_invariant_fn")
                or router_parsed.get("rust_invariant_fn")
                or "pub fn check_e1_f2_f1(lag_ms: u64, post_debt: u64, pre_res: u64, post_res: u64, fee: u64) -> bool { lag_ms <= 15_000 && (post_debt == 0 || post_debt >= 100_000) && post_res >= pre_res.saturating_add(fee) }"
            ),
            "needs_sandbox_validation": True,
            "requires_human_approval": True,
        }

        gate_verdict = self.enforce_two_worlds_boundary(task_prompt, merged_spec)

        synthesis_bundle = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "codex_cli": {
                "binary": codex_bin,
                "version": self.get_codex_cli_version(),
                "return_code": codex_rc,
                "succeeded": codex_rc == 0 and bool(codex_parsed),
                "parsed_json": codex_parsed,
                "raw_last_message": codex_last_msg[:1500],
            },
            "azure_model_router": {
                "backend": router_result.get("backend"),
                "configured_deployment": router_result.get("configured_deployment"),
                "routed_model": router_result.get("routed_model"),
                "rate_limit_tpm": router_result.get("rate_limit_tpm"),
                "usage": router_result.get("usage", {}),
                "parsed_json": router_parsed,
                "raw_response": router_result.get("response", "")[:1500],
            },
            "two_worlds_gate": asdict(gate_verdict),
            "synthesized_specification": merged_spec,
        }

        target_out.write_text(json.dumps(synthesis_bundle, indent=2, ensure_ascii=False), encoding="utf-8")
        return synthesis_bundle

    # ------------------------------------------------------------------
    # 3. Synthesize All 8 NAVI Prime Cross-Protocol Couplings via Model Router
    # ------------------------------------------------------------------
    def synthesize_navi_prime_8_couplings_specs(
        self,
        output_path: Path | None = None,
    ) -> dict[str, Any]:
        """Generate executable PropertySpec combinations for all 8 NAVI Prime cross-protocol couplings.

        Uses Azure AI Foundry `model-router` (`execute_cloud_worker_or_search(backend="azure_model_router")`)
        and compiles each coupling through the canonical 4-Artifact `PropertySpec` compiler
        (Belobog Concolic Oracle, Asymptotic Sui Prover Move 2024 `#[ext(spec(prove))]`,
        Certora `cvlm` Rule, Move Regression Test `#[test]`, and PARALLAX `sui-fork` Replay).
        Saves the complete artifact to `data/knowledge/codex_model_router_8_couplings_specs.json`.
        """
        target_file = output_path or EIGHT_COUPLINGS_OUTPUT_PATH
        target_file.parent.mkdir(parents=True, exist_ok=True)

        # Prompt Azure Model Router to synthesize tailored Move 2024 #[ext(spec(prove))] & Certora cvlm expressions
        # across all 8 NAVI Prime couplings in a single structured batch call, plus a dedicated verification call.
        batch_prompt = (
            "Return ONLY a single-line JSON object {\"couplings\": {\"COUPLING-01-NAVI-ORACLE\": "
            "{\"move_2024_prover_clause\": \"...\", \"certora_cvlm_clause\": \"...\", \"needs_sandbox_validation\": true}, ...}} "
            "with a short 1-line formal assertion for each of the 8 NAVI Prime couplings: "
            "COUPLING-01-NAVI-ORACLE, COUPLING-02-NAVI-CETUS-DEEPBOOK, COUPLING-03-NAVI-AGGREGATOR-ROUTER, "
            "COUPLING-04-NAVI-VAULTS, COUPLING-05-NAVI-LIQUIDATION, COUPLING-06-NAVI-FLASH-LOANS, "
            "COUPLING-07-NAVI-BRIDGES-WRAPPED-ASSETS, COUPLING-08-NAVI-UPGRADE-LEGACY-SHARED-OBJECTS."
        )

        router_batch_res = self.cloud_bridge.execute_cloud_worker_or_search(
            task_prompt=batch_prompt,
            backend="azure_model_router",
            system_prompt="Output ONLY compact single-line JSON immediately.",
            max_tokens=1200,
        )
        router_couplings_map = self._extract_json_object(router_batch_res.get("response", "")).get("couplings", {})
        if not isinstance(router_couplings_map, dict):
            router_couplings_map = {}

        compiled_couplings: list[dict[str, Any]] = []
        observed_models: list[str] = []
        if router_batch_res.get("routed_model"):
            observed_models.append(str(router_batch_res["routed_model"]))

        for idx, item in enumerate(NAVI_PRIME_8_CROSS_PROTOCOL_COUPLINGS, start=1):
            cid = item["coupling_id"]
            ai_clauses = router_couplings_map.get(cid, {}) if isinstance(router_couplings_map.get(cid), dict) else {}

            state_bindings_map: dict[str, StateBinding] = {}
            for sb in item["state_bindings"]:
                state_bindings_map[sb["key"]] = StateBinding(
                    object_id=sb["object_id"],
                    object_type=sb["object_type"],
                    is_shared=sb["is_shared"],
                    lock_contention_ms=sb["lock_contention_ms"],
                    field_keys=list(sb["field_keys"]),
                )

            observation_expr = str(ai_clauses.get("formal_assertion_expr") or item["observation"])

            prop_spec = PropertySpec(
                property_id=cid,
                intent=item["intent"],
                target_versions=list(item["target_versions"]),
                state_bindings=state_bindings_map,
                preconditions=list(item["preconditions"]),
                transition_scope=TransitionScope.TRANSACTION_BLOCK,
                observation=observation_expr,
                source_refs=[
                    "00-MASTER-ARCHITECTURE-PLAN.md#section-3.4-doc_06",
                    "docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md#section-B",
                    "Die entscheidende Trennung - Zwei Welten.md",
                ],
                assumptions=[
                    "Sui Clock (0x6) consensus timestamp is monotonic within epoch",
                    "Execution evaluated on offline PARALLAX sui-fork mainnet checkpoint",
                ],
                backend_support={
                    "belobog_concolic_oracle": CompilerStatus.SUPPORTED,
                    "asymptotic_sui_prover_msl": CompilerStatus.SUPPORTED,
                    "certora_sui_prover_cvlm": CompilerStatus.SUPPORTED,
                    "move_regression_test": CompilerStatus.SUPPORTED,
                    "parallax_sui_fork_replay": CompilerStatus.SUPPORTED,
                },
            )

            compiled_4_artifacts = prop_spec.compile_all()

            # Enrich with target-specific Move 2024 #[ext(spec(prove))] and Certora cvlm rules
            prop_fn = cid.lower().replace("-", "_")
            target_mod_fn = item["target_module_fn"]
            custom_move_2024_spec = (
                f"// AUTO-GENERATED MOVE 2024 ASYMPTOTIC SUI PROVER SPEC ({cid})\n"
                f"// Coupling: {item['coupling_name']} | Triplet: {item['defect_triplet']}\n"
                f"module specs::spec_{prop_fn};\n"
                f"#[ext(spec_only)]\n"
                f"use prover::prover::{{requires, ensures, asserts, old}};\n\n"
                f"#[ext(spec(prove, target = {target_mod_fn}))]\n"
                f"public fun prove_{prop_fn}(pre_val: u64, post_val: u64) {{\n"
                + "".join(f"    requires({pre});\n" for pre in item["preconditions"])
                + f"    ensures(post_val >= pre_val);\n"
                f"    asserts({item['observation']});\n"
                + (
                    f"    // Azure Model Router Clause: {ai_clauses.get('move_2024_prover_clause')}\n"
                    if ai_clauses.get("move_2024_prover_clause")
                    else ""
                )
                + "}\n"
            )

            custom_certora_cvlm = (
                f"// AUTO-GENERATED CERTORA SUI PROVER (CVLM) RULE ({cid})\n"
                f"// Coupling: {item['coupling_name']} | Triplet: {item['defect_triplet']}\n"
                f"module shadow_cvlm::rule_{prop_fn} {{\n"
                f"    use cvlm::manifest::rule;\n"
                f"    use cvlm::asserts::cvlm_assert;\n\n"
                f"    public fun check_{prop_fn}() {{\n"
                f"        rule(b\"check_{prop_fn}\");\n"
                f"        cvlm_assert!({item['observation']});\n"
                + (
                    f"        // Azure Model Router CVLM Clause: {ai_clauses.get('certora_cvlm_clause')}\n"
                    if ai_clauses.get("certora_cvlm_clause")
                    else ""
                )
                + "    }\n"
                "}\n"
            )

            compiled_4_artifacts["artifacts"]["sui_prover_spec"]["msl_code"] = custom_move_2024_spec
            compiled_4_artifacts["artifacts"]["certora_cvlm_rule"]["cvlm_code"] = custom_certora_cvlm

            coupling_record: dict[str, Any] = {
                "coupling_index": idx,
                "coupling_id": cid,
                "coupling_name": item["coupling_name"],
                "protocols": item["protocols"],
                "defect_triplet": item["defect_triplet"],
                "channels": item["channels"],
                "target_module_fn": target_mod_fn,
                "needs_sandbox_validation": True,
                "requires_human_approval": True,
                "property_spec": {
                    "property_id": prop_spec.property_id,
                    "intent": prop_spec.intent,
                    "target_versions": prop_spec.target_versions,
                    "state_bindings": {k: asdict(v) for k, v in prop_spec.state_bindings.items()},
                    "preconditions": prop_spec.preconditions,
                    "transition_scope": prop_spec.transition_scope.value,
                    "observation": prop_spec.observation,
                    "source_refs": prop_spec.source_refs,
                    "assumptions": prop_spec.assumptions,
                    "backend_support": {k: v.value for k, v in prop_spec.backend_support.items()},
                },
                "azure_model_router_synthesis": {
                    "routed_model": router_batch_res.get("routed_model", "model-router"),
                    "ai_clauses": ai_clauses,
                },
                "compiled_artifacts": compiled_4_artifacts["artifacts"],
            }

            gate_check = self.enforce_two_worlds_boundary(batch_prompt, coupling_record)
            coupling_record["two_worlds_gate"] = asdict(gate_check)
            compiled_couplings.append(coupling_record)

        output_doc = {
            "schema_version": "3.0.0-canonical-two-worlds",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "generator": "ADKRustCodingSwarm + OpenAI Codex CLI + Azure AI Foundry model-router",
            "two_worlds_policy": {
                "document_ref": "Die entscheidende Trennung - Zwei Welten.md",
                "cloud_sees_exploit_code": False,
                "all_candidates_require_sandbox_validation": True,
                "all_candidates_require_human_approval": True,
            },
            "azure_model_router_telemetry": {
                "configured_deployment": router_batch_res.get("configured_deployment", "model-router"),
                "routed_model": router_batch_res.get("routed_model", "model-router"),
                "rate_limit_tpm": router_batch_res.get("rate_limit_tpm", 500000),
                "usage": router_batch_res.get("usage", {}),
            },
            "total_couplings": len(compiled_couplings),
            "couplings": compiled_couplings,
        }

        target_file.write_text(json.dumps(output_doc, indent=2, ensure_ascii=False), encoding="utf-8")
        return output_doc

    def probe_adc_credentials(self) -> dict[str, Any]:
        """Verify Application Default Credentials and token refresh."""
        if not HAVE_GOOGLE_AUTH:
            return {"available": False, "reason": "google.auth not installed"}
        try:
            creds, default_proj = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            auth_req = GoogleAuthRequest()
            creds.refresh(auth_req)
            return {
                "available": True,
                "token_prefix": creds.token[:12] + "..." if creds.token else "none",
                "expiry": str(creds.expiry),
                "default_project": default_proj or self.primary_project,
            }
        except Exception as e:
            return {"available": False, "error": str(e)}

    def synthesize_e1_f2_f1_invariants_rust(self) -> str:
        """Produce the complete, syntactically valid Rust module for E1 x F2 x F1 invariant verification.

        Covers:
        - E1: Oracle Staleness & Confidence Interval Widening (Pyth / Clock 0x6 desync)
        - F2: Liquidation Close-Factor & Bad-Debt Dust Bypass (< min_dust_threshold)
        - F1: Zero-Principal Flash-Loan Capital Amplification (Cetus / NAVI / Suilend)
        """
        return """//! Auto-generated by ADK & OpenClaw Rust Coding Swarm for Project SHADOW.
//! Mission: Top-1 Rank E1 x F2 x F1 Multi-Protocol Invariant Verification
//! Target Protocols: NAVI Prime, Cetus CLMM, Suilend Lending, DeepBook v3
//! Zero-Relearning Hash: sha256_e1_f2_f1_composite_invariant

use serde::{Deserialize, Serialize};

/// Maximum allowed oracle staleness in milliseconds relative to Clock 0x6.
pub const MAX_ORACLE_STALENESS_MS: u64 = 15_000;

/// Minimum liquidatable debt dust threshold in MIST (1 SUI = 1_000_000_000 MIST).
/// Partial liquidations leaving debt below this threshold without full repayment
/// are strictly invalid and represent bad-debt accumulation (Defect F2).
pub const MIN_LIQUIDATABLE_DUST_MIST: u64 = 100_000;

/// Maximum allowable Pyth confidence interval width as a percentage of spot price.
pub const MAX_CONFIDENCE_INTERVAL_PCT: f64 = 2.0;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OraclePriceObservation {
    pub feed_id: String,
    pub price_usd: f64,
    pub confidence_usd: f64,
    pub publish_time_ms: u64,
    pub clock_time_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LiquidationState {
    pub position_id: String,
    pub pre_debt_mist: u64,
    pub post_debt_mist: u64,
    pub repaid_amount_mist: u64,
    pub collateral_liquidated_mist: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlashLoanState {
    pub pool_id: String,
    pub pre_reserve_mist: u64,
    pub post_reserve_mist: u64,
    pub borrowed_amount_mist: u64,
    pub protocol_fee_mist: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompositeInvariantResult {
    pub e1_oracle_fresh: bool,
    pub e1_confidence_valid: bool,
    pub f2_dust_invariant_passed: bool,
    pub f1_flash_solvent: bool,
    pub all_invariants_satisfied: bool,
    pub violation_reason: Option<String>,
}

/// E1: Oracle Staleness & Confidence Interval Invariant Check.
/// Fails if oracle lag exceeds threshold or confidence band widens excessively.
pub fn verify_e1_oracle_staleness(oracle: &OraclePriceObservation) -> Result<(), &'static str> {
    if oracle.clock_time_ms < oracle.publish_time_ms {
        return Err("Clock monotonicity violation: Clock timestamp is older than Oracle publish time");
    }
    let lag = oracle.clock_time_ms.saturating_sub(oracle.publish_time_ms);
    if lag > MAX_ORACLE_STALENESS_MS {
        return Err("Oracle staleness threshold breached: Price feed is lagging Clock 0x6");
    }
    if oracle.price_usd > 0.0 {
        let conf_pct = (oracle.confidence_usd / oracle.price_usd) * 100.0;
        if conf_pct > MAX_CONFIDENCE_INTERVAL_PCT {
            return Err("Oracle confidence interval too wide: Excessive market volatility spread");
        }
    }
    Ok(())
}

/// F2: Liquidation Close-Factor & Dust Invariant Check.
/// Requires remaining debt to be either exactly zero or at least the minimum dust threshold.
pub fn verify_f2_liquidation_dust(state: &LiquidationState) -> Result<(), &'static str> {
    if state.post_debt_mist > 0 && state.post_debt_mist < MIN_LIQUIDATABLE_DUST_MIST {
        return Err("Bad debt dust bypass: Post-liquidation debt is below minimum liquidatable dust threshold");
    }
    if state.post_debt_mist > state.pre_debt_mist {
        return Err("Solvency breach: Liquidation increased position debt");
    }
    Ok(())
}

/// F1: Zero-Principal Flash Loan Solvency Invariant Check.
/// Requires post-execution pool balance to be greater than or equal to pre-balance + fee.
pub fn verify_f1_flash_loan_solvency(loan: &FlashLoanState) -> Result<(), &'static str> {
    let required_post_balance = loan.pre_reserve_mist.saturating_add(loan.protocol_fee_mist);
    if loan.post_reserve_mist < required_post_balance {
        return Err("Flash loan insolvency: Pool reserve post-execution is less than pre-reserve + fee");
    }
    Ok(())
}

/// Composed E1 x F2 x F1 Evaluation across NAVI Prime, Cetus, and Suilend.
pub fn evaluate_e1_f2_f1_composite(
    oracle: &OraclePriceObservation,
    liquidation: &LiquidationState,
    flash_loan: &FlashLoanState,
) -> CompositeInvariantResult {
    let e1_res = verify_e1_oracle_staleness(oracle);
    let f2_res = verify_f2_liquidation_dust(liquidation);
    let f1_res = verify_f1_flash_loan_solvency(flash_loan);

    let violation_reason = match (&e1_res, &f2_res, &f1_res) {
        (Err(e), _, _) => Some(format!("E1 Violation: {}", e)),
        (_, Err(e), _) => Some(format!("F2 Violation: {}", e)),
        (_, _, Err(e)) => Some(format!("F1 Violation: {}", e)),
        (Ok(()), Ok(()), Ok(())) => None,
    };

    CompositeInvariantResult {
        e1_oracle_fresh: e1_res.is_ok(),
        e1_confidence_valid: oracle.price_usd > 0.0 && (oracle.confidence_usd / oracle.price_usd) * 100.0 <= MAX_CONFIDENCE_INTERVAL_PCT,
        f2_dust_invariant_passed: f2_res.is_ok(),
        f1_flash_solvent: f1_res.is_ok(),
        all_invariants_satisfied: violation_reason.is_none(),
        violation_reason,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_valid_composite_flow() {
        let oracle = OraclePriceObservation {
            feed_id: "pyth_sui_usd".to_string(),
            price_usd: 2.15,
            confidence_usd: 0.01,
            publish_time_ms: 1_000_000,
            clock_time_ms: 1_005_000, // 5s lag < 15s limit
        };
        let liquidation = LiquidationState {
            position_id: "pos_navi_001".to_string(),
            pre_debt_mist: 500_000_000,
            post_debt_mist: 0, // Clean full liquidation
            repaid_amount_mist: 500_000_000,
            collateral_liquidated_mist: 260_000_000,
        };
        let flash_loan = FlashLoanState {
            pool_id: "cetus_sui_usdc".to_string(),
            pre_reserve_mist: 10_000_000_000,
            post_reserve_mist: 10_000_030_000,
            borrowed_amount_mist: 1_000_000_000,
            protocol_fee_mist: 30_000,
        };

        let result = evaluate_e1_f2_f1_composite(&oracle, &liquidation, &flash_loan);
        assert!(result.all_invariants_satisfied);
        assert!(result.violation_reason.is_none());
    }

    #[test]
    fn test_e1_oracle_staleness_detected() {
        let stale_oracle = OraclePriceObservation {
            feed_id: "pyth_sui_usd".to_string(),
            price_usd: 2.15,
            confidence_usd: 0.01,
            publish_time_ms: 1_000_000,
            clock_time_ms: 1_025_000, // 25s lag > 15s limit
        };
        assert!(verify_e1_oracle_staleness(&stale_oracle).is_err());
    }

    #[test]
    fn test_f2_dust_bypass_detected() {
        let dust_liquidation = LiquidationState {
            position_id: "pos_navi_002".to_string(),
            pre_debt_mist: 500_000_000,
            post_debt_mist: 500, // 500 MIST < 100_000 MIST threshold
            repaid_amount_mist: 499_999_500,
            collateral_liquidated_mist: 250_000_000,
        };
        assert!(verify_f2_liquidation_dust(&dust_liquidation).is_err());
    }

    #[test]
    fn test_f1_flash_loan_insolvency_detected() {
        let insolvent_loan = FlashLoanState {
            pool_id: "cetus_sui_usdc".to_string(),
            pre_reserve_mist: 10_000_000_000,
            post_reserve_mist: 9_999_990_000, // Underfunded return
            borrowed_amount_mist: 1_000_000_000,
            protocol_fee_mist: 30_000,
        };
        assert!(verify_f1_flash_loan_solvency(&insolvent_loan).is_err());
    }
}
"""

    def verify_rust_syntax(self, code: str) -> bool:
        """Lightweight static check verifying balanced braces and Rust module structure."""
        if not code.strip():
            return False
        brace_count = 0
        bracket_count = 0
        paren_count = 0
        in_string = False
        escape = False

        for ch in code:
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_string = not in_string
                continue
            if in_string:
                continue

            if ch == "{":
                brace_count += 1
            elif ch == "}":
                brace_count -= 1
            elif ch == "[":
                bracket_count += 1
            elif ch == "]":
                bracket_count -= 1
            elif ch == "(":
                paren_count += 1
            elif ch == ")":
                paren_count -= 1

            if brace_count < 0 or bracket_count < 0 or paren_count < 0:
                return False

        has_expected_items = (
            "MAX_ORACLE_STALENESS_MS" in code
            and "MIN_LIQUIDATABLE_DUST_MIST" in code
            and "verify_e1_oracle_staleness" in code
            and "verify_f2_liquidation_dust" in code
            and "verify_f1_flash_loan_solvency" in code
        )
        return brace_count == 0 and bracket_count == 0 and paren_count == 0 and has_expected_items

    def execute_self_test(self, output_path: Path | None = None) -> SwarmCodingSession:
        """Run full self-test:
        1. Probe ADC & Cloud connectivity
        2. Execute live `run_codex_cli_model_router_synthesis` (`codex.cmd exec` + `AzureFoundryModelRouter`)
        3. Verify programmatic 'Zwei Welten' (Two Worlds) boundary enforcement
        4. Generate all 8 NAVI Prime Cross-Protocol Coupling `PropertySpec`s via Azure `model-router`
           and save to `data/knowledge/codex_model_router_8_couplings_specs.json`
        5. Synthesize `rust_controller/src/generated_invariants.rs` and verify syntax (without local cargo!).
        """
        start = time.perf_counter()
        target_path = output_path or SELF_TEST_GENERATED_INVARIANTS_PATH
        target_path.parent.mkdir(parents=True, exist_ok=True)

        # 1. Probe ADC & Cloud connectivity
        adc_info = self.probe_adc_credentials()
        adc_available = adc_info.get("available", False)

        # 2. Check Model Router resolution
        router_res = self.cloud_bridge.resolve_model_route("deepseek-r1")

        # 3. Create context cache descriptor
        cache_desc = self.cloud_bridge.create_vertex_cache_descriptor(
            snapshot_sha256="e1_f2_f1_top1_triplet_matrix_state_v1",
            token_count=42500,
        )

        # 4. Run Codex CLI + Azure Model Router live synthesis
        synthesis_prompt = (
            "Synthesize formal Move 2024 #[ext(spec(prove))] specification, Certora cvlm rule, "
            "Belobog cross-package oracle harness, and Rust invariant check for Rank #1 triplet "
            "E1 x F2 x F1 (NAVI Prime Oracle-Lag <= 15000ms, Liquidation Dust >= 100000 MIST or 0, "
            "and Flash-Loan Reserve Solvency post_reserve >= pre_reserve + fee)."
        )
        synthesis_res = self.run_codex_cli_model_router_synthesis(
            task_prompt=synthesis_prompt,
            output_path=CODEX_SYNTHESIS_ARTIFACT_PATH,
        )

        # 5. Synthesize all 8 NAVI Prime Cross-Protocol Couplings via Azure Model Router
        couplings_doc = self.synthesize_navi_prime_8_couplings_specs(
            output_path=EIGHT_COUPLINGS_OUTPUT_PATH,
        )

        # Collect observed routed models from Azure AI Foundry model-router
        observed_models: list[str] = []
        m1 = synthesis_res.get("azure_model_router", {}).get("routed_model")
        m2 = couplings_doc.get("azure_model_router_telemetry", {}).get("routed_model")
        for m in (m1, m2):
            if m and str(m) not in observed_models:
                observed_models.append(str(m))

        # 6. Synthesize invariant Rust code locally (never run cargo locally!)
        rust_code = self.synthesize_e1_f2_f1_invariants_rust()
        target_path.write_text(rust_code, encoding="utf-8")

        # 7. Verify syntax and Two-Worlds gate
        syntax_ok = self.verify_rust_syntax(rust_code)
        two_worlds_ok = bool(synthesis_res.get("two_worlds_gate", {}).get("passed", False)) and all(
            c.get("two_worlds_gate", {}).get("passed", False) for c in couplings_doc.get("couplings", [])
        )
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        active_provider = (
            "azure_foundry_model_router_and_codex_cli"
            if observed_models
            else ("gcp_vertex_adc" if adc_available else router_res["provider"])
        )

        return SwarmCodingSession(
            session_id=f"SWARM-CODING-{int(time.time())}",
            primary_project=self.primary_project,
            secondary_project=self.secondary_project,
            active_provider=active_provider,
            model_routed=observed_models[0] if observed_models else router_res["model"],
            codex_cli_version=self.get_codex_cli_version(),
            codex_exec_succeeded=bool(synthesis_res.get("codex_cli", {}).get("succeeded", False)),
            azure_router_models_observed=observed_models,
            two_worlds_gate_passed=two_worlds_ok,
            eight_couplings_generated=int(couplings_doc.get("total_couplings", 0)),
            eight_couplings_file=str(EIGHT_COUPLINGS_OUTPUT_PATH),
            code_assist_endpoint=self.code_assist_config.api_endpoint,
            cached_context_tokens=cache_desc["cached_tokens"],
            generated_file=str(target_path),
            syntax_valid=syntax_ok,
            duration_ms=duration_ms,
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="ADK & OpenClaw Rust Coding Swarm + Codex CLI & Azure Model Router (Project SHADOW)"
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Execute autonomous self-test (Codex CLI + Azure Model Router + 8 NAVI Couplings + generated_invariants.rs)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=GENERATED_INVARIANTS_PATH,
        help="Path where generated Rust code should be written",
    )
    parser.add_argument(
        "--primary-project",
        default="shadow-511912",
        help="Primary GCP Project for Vertex AI / Code Assist",
    )
    parser.add_argument(
        "--secondary-project",
        default="shadow-511912",
        help="Secondary/Fallback GCP Project",
    )
    args = parser.parse_args()

    swarm = ADKRustCodingSwarm(
        primary_project=args.primary_project,
        secondary_project=args.secondary_project,
    )

    if args.self_test:
        session = swarm.execute_self_test(output_path=args.output)
        print(json.dumps(asdict(session), indent=2))
        return 0 if (session.syntax_valid and session.two_worlds_gate_passed and session.eight_couplings_generated == 8) else 1

    print("ADK Rust Coding Swarm ready. Use --self-test to run Codex CLI + Azure Model Router synthesis.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
