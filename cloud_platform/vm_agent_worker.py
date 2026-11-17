"""================================================================================
SHADOW ASI-ARCH — Autonomous Heavy Compute VM Agent Worker Daemon
File: cloud_platform/vm_agent_worker.py
Service Unit: shadow-vm-verifier.service (Azure Standard_D8s_v5 / 32 GB RAM)
Integrates:
  1. Apigee API Hub / Cloud Run ADK Swarm (`https://shadow-adk-swarm-303598591671.europe-west3.run.app`)
  2. BigQuery Canonical 12-Node Context Graph & 5 Strictly Separated Knowledge Stores (`shadow-511912.shadow_asi_arch`)
  3. Azure AI Foundry Model Router (`500,000 TPM` - `https://ersin-basar-2009-resource.services.ai.azure.com`)
  4. Zero-Belobog Verification Stack: Movy v0.0.4 Sovereign Core (`movy`), Asymptotic Sui Move Prover (`sui-prover`),
     Z3 SMT Solver (`Z3FormalProver` + `RealFrameworkRunner`), and PARALLAX Replay Context
  5. Pre-loaded `advanced_domain_catalog.json` (Sui Move Invariant & Defect Patterns)

Workflow Loop (CA1 End-to-End Mission Binding):
  - Loads prioritized verification missions from BigQuery (`canonical_finding_nodes`), file, or caller input
  - Normalizes each loaded mission and enriches it across all 5 separated knowledge stores
    (`Dokuwissen`, `Codewissen`, `Laufzeitwissen`, `Verifikationswissen`, `Graphwissen`)
  - Dispatches each concrete mission to `ExecutorAgent` / `RealFrameworkRunner` / `Z3FormalProver`
    (no hardcoded Cetus/integer_mate override; honest reporting when CLI/model is unavailable)
  - Persists normalized `ProofResult` rows to BigQuery (`canonical_prover_results`) when enabled/available
    and writes normalized local delta + Cognee feedback records when an isolated/local feedback directory is configured
================================================================================
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
for _path in (str(PROJECT_ROOT), str(SRC_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from sui_audit_workflow.adk_canonical_pipeline import (  # noqa: E402
    AdkCanonicalAuditPipeline,
    GraphParameters,
    KnowledgeIsolationManager,
    RetrievalParameters,
    SourceClass,
)
from sui_audit_workflow.framework_execution_matrix import (  # noqa: E402
    load_live_mainnet_registry_overrides,
)
from sui_audit_workflow.gcp_cloud_bridge import AzureFoundryModelRouter  # noqa: E402
from sui_audit_workflow.real_framework_runner import (  # noqa: E402
    CANONICAL_ORACLES_4,
    KNOWLEDGE_STORES_DIR,
    ProofResult,
    RealFrameworkRunner,
)
from sui_audit_workflow.z3_formal_prover import FormalProofResult, Z3FormalProver  # noqa: E402

try:
    from edge_memory.cognee_ecl_feedback import CogneeEclFeedbackEngine  # noqa: E402
    from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock  # noqa: E402
except ImportError:
    CogneeEclFeedbackEngine = None  # type: ignore[assignment]
    acquire_edge_writer_lock = None  # type: ignore[assignment]

try:
    from google.cloud import bigquery  # noqa: E402

    HAVE_BIGQUERY = True
except ImportError:
    bigquery = None  # type: ignore[assignment]
    HAVE_BIGQUERY = False

logger = logging.getLogger("shadow_vm_agent_worker")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("[%(asctime)s][%(levelname)s][%(name)s] %(message)s")
    )
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


def _env_is_truthy(key: str) -> bool:
    return os.getenv(key, "").strip().lower() in {"1", "true", "yes"}


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Atomically write JSON without leaving temporary files behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(str(tmp_path), str(path))
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _safe_json_loads(raw: Any, default: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default
    return default


# Declarative mission-to-Z3 theorem dispatch table:
# (pattern_prefixes_or_codes, protocol_tokens, module_or_fn_tokens, theorem_method)
_THEOREM_DISPATCH_TABLE: List[Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...], str]] = [
    (
        ("DOM-CETUS-SHLW-001", "DOM-CETUS-002"),
        ("cetus",),
        ("checked_shlw", "shlw", "bitmask"),
        "prove_cetus_checked_shlw_overflow",
    ),
    (
        ("DOM-HOTPOTATO-SUBST-003", "DOM-HOTPOTATO-006"),
        ("suilend", "navi"),
        ("repay_flash_loan", "flash_loan", "hotpotato", "flash_receipt"),
        "prove_hotpotato_cross_pool_receipt_substitution",
    ),
    (
        ("DOM-SUILEND-CTOKEN-REDEMPTION-030",),
        ("suilend",),
        ("ctoken", "redeem_ctokens"),
        "prove_suilend_ctoken_redemption_rounding_drift",
    ),
    (
        ("DOM-NAVI-001", "DOM-NAVI-PRIME-006", "DOM-NAVI-PRIME-ORACLE-039", "E1_F2_F1"),
        ("navi",),
        ("repay_with_oracle_check", "liquidate", "oracle_lag", "dust"),
        "prove_e1_f2_f1_oracle_lag_and_dust_bad_debt",
    ),
    (
        ("DOM-TURBOS-SQRT-PRICE-013",),
        ("turbos",),
        ("get_sqrt_price_at_tick", "sqrt_price"),
        "prove_turbos_clmm_sqrt_price_underflow",
    ),
    (
        ("DOM-NEMO-004", "DOM-NEMO-SY-PY-STATE-040", "DOM-NEMO-REWARD-027"),
        ("nemo",),
        ("get_sy_amount_in_for_exact_py_out", "harvest_rewards"),
        "prove_nemo_view_state_mutation_and_flash_loan",
    ),
    (
        ("DOM-VOLO-VAULT-OPCAP-069", "DOM-VOLO-LST-UNSTAKE-043", "DOM-VOLO-EPOCH-UNSTAKE-TICKET-051"),
        ("volo",),
        ("withdraw_with_account_cap_v2", "instant_unstake", "request_unstake_instant"),
        "prove_dom_069_volo_lst_epoch_rate_jump",
    ),
    (
        ("DOM-AFTERMATH-BUILDER-FEE-070", "DOM-AFTERMATH-AF-LP-012"),
        ("aftermath",),
        ("clearinghouse", "deposit_and_withdraw", "builder_fee"),
        "prove_dom_070_aftermath_clearinghouse_margin",
    ),
    (
        ("DOM-BLUEFIN-MARGIN-BANK-071", "DOM-BLUEFIN-LIQUIDATION-HAIRCUT-072"),
        ("bluefin",),
        ("margin_bank", "sub_account_withdraw", "liquidate_cross_position"),
        "prove_dom_071_bluefin_isolated_margin",
    ),
    (
        ("DOM-TYPUS-BID-STRIKE-072", "DOM-TYPUS-ORACLE-ASSERT-039"),
        ("typus",),
        ("strike", "update_v2"),
        "prove_dom_072_typus_strike_validation",
    ),
    (
        ("DOM-MOVE2024-MACRO-NONLOCAL-RETURN-073",),
        (),
        ("macro_nonlocal_return", "nonlocal_return"),
        "prove_dom_073_move2024_macro_nonlocal_return",
    ),
    (
        ("DOM-MOVE2024-ENUM-VARIANT-DESYNC-074",),
        (),
        ("enum_variant", "deserialize_enum"),
        "prove_dom_074_move2024_enum_variant_deserialization",
    ),
]

_LOCAL_PACKAGE_DIR_MAP: Dict[str, Path] = {
    "navi_prime": PROJECT_ROOT / "packages" / "navi_prime_mock",
    "suilend": PROJECT_ROOT / "packages" / "suilend_defensive_audit",
    "shadow_canary": PROJECT_ROOT / "packages" / "shadow_canary_pkg",
}

_CHANNEL_TO_DOMAINS: Dict[str, List[str]] = {
    "betrag": ["accounting_arithmetic", "defi_accounting"],
    "zeit": ["oracle_integrity", "defi_accounting"],
    "position": ["defi_accounting", "accounting_arithmetic", "object_model"],
    "objekt": ["ptb_composability", "object_model", "defi_accounting"],
    "berechtigung": ["access_control", "object_model"],
    "nachricht": ["bridge_messaging", "indexing_consistency"],
}


class ShadowVmAgentWorker:
    """Full Agentic Worker Daemon for Heavy Compute Verification VMs."""

    def __init__(
        self,
        gcp_project: str = "shadow-511912",
        bq_dataset: str = "shadow_asi_arch",
        cloud_run_swarm_url: str = "https://shadow-adk-swarm-303598591671.europe-west3.run.app",
        azure_foundry_endpoint: str = "https://ersin-basar-2009-resource.services.ai.azure.com",
        azure_router_tpm: int = 500000,
        *,
        local_feedback_dir: Optional[Path | str] = None,
        mission_source_path: Optional[Path | str] = None,
        bq_client: Optional[Any] = None,
        allow_bigquery: Optional[bool] = None,
        allow_network: Optional[bool] = None,
        isolated_mode: Optional[bool] = None,
        execute_external_cli: bool = False,
        max_eval_scan: int = 250,
    ):
        os.environ["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"
        self.gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", gcp_project)
        self.bq_dataset = os.getenv("SHADOW_BQ_DATASET", bq_dataset)
        self.cloud_run_swarm_url = os.getenv("CLOUD_RUN_SWARM_URL", cloud_run_swarm_url)
        self.azure_foundry_endpoint = os.getenv(
            "AZURE_FOUNDRY_ENDPOINT", azure_foundry_endpoint
        )
        self.azure_router_tpm = azure_router_tpm

        self.isolated_mode = (
            _env_is_truthy("SHADOW_ISOLATED") if isolated_mode is None else bool(isolated_mode)
        )
        self.allow_bigquery = (
            (not self.isolated_mode) if allow_bigquery is None else bool(allow_bigquery)
        )
        self.allow_network = (
            (not self.isolated_mode) if allow_network is None else bool(allow_network)
        )
        self.execute_external_cli = bool(execute_external_cli)
        self.max_eval_scan = max(10, int(max_eval_scan))
        self._bq_client = bq_client
        self.local_feedback_dir = Path(local_feedback_dir) if local_feedback_dir else None
        self.mission_source_path = Path(mission_source_path) if mission_source_path else None
        self.last_mission_fetch_status: Dict[str, Any] = {"source": "uninitialized"}

        self.catalog_path = (
            PROJECT_ROOT / "data" / "knowledge" / "advanced_domain_catalog.json"
        )
        self.domain_catalog = self._load_domain_catalog()
        self._catalog_by_code: Dict[str, Dict[str, Any]] = {
            str(item.get("pattern_code") or item.get("pattern_id") or "").upper(): item
            for item in self.domain_catalog.get("patterns", [])
            if isinstance(item, dict) and (item.get("pattern_code") or item.get("pattern_id"))
        }

        self.knowledge_manager = KnowledgeIsolationManager()
        self.framework_runner = RealFrameworkRunner()
        self.z3_prover = Z3FormalProver()
        self.canonical_pipeline = AdkCanonicalAuditPipeline(
            project_id=self.gcp_project, dataset_id=self.bq_dataset
        )
        self.canonical_pipeline.km = self.knowledge_manager
        self.canonical_pipeline.runner = self.framework_runner
        self.canonical_pipeline.executor.runner = self.framework_runner
        self.canonical_pipeline.verifier.runner = self.framework_runner

    def _load_domain_catalog(self) -> Dict[str, Any]:
        """Pre-loads the domain catalog for grounded mission resolution."""
        candidates = [
            self.catalog_path,
            KNOWLEDGE_STORES_DIR / "dokuwissen" / "advanced_domain_catalog.json",
        ]
        for cand in candidates:
            if cand.exists():
                try:
                    data = json.loads(cand.read_text(encoding="utf-8"))
                    patterns = data.get("patterns", data.get("catalog", []))
                    self.catalog_path = cand
                    logger.info(
                        f"Pre-loaded {cand.name} ({len(patterns)} patterns, {cand.stat().st_size} bytes)"
                    )
                    return data
                except Exception as exc:
                    logger.warning(f"Failed to parse {cand}: {exc}")
        return {"patterns": []}

    def detect_local_binaries(self) -> Dict[str, Any]:
        """Honest availability check for Zero-Belobog heavy verification binaries & repos."""
        repo_info = self.framework_runner.inspect_cloned_repositories()
        frameworks = self.framework_runner.inspect_all_frameworks()
        sui_bin = shutil.which("sui")
        cargo_bin = shutil.which("cargo")
        return {
            "zero_belobog_doctrine": True,
            "belobog_excluded": True,
            "movy_binary": frameworks.get("movy", {}).get("binary_path"),
            "movy_available": bool(frameworks.get("movy", {}).get("binary_available")),
            "sui_prover_binary": frameworks.get("sui-prover", {}).get("binary_path"),
            "sui_prover_available": bool(frameworks.get("sui-prover", {}).get("binary_available")),
            "sui_cli_binary": sui_bin,
            "sui_cli_available": sui_bin is not None,
            "z3_binary": frameworks.get("z3", {}).get("binary_path"),
            "z3_python_binding": bool(frameworks.get("z3_python_binding")),
            "cargo_binary": cargo_bin,
            "frameworks_inventory": frameworks,
            "cloned_repositories": repo_info,
        }

    def ping_cloud_run_swarm(self) -> Dict[str, Any]:
        """Verifies connectivity with Apigee-governed Cloud Run ADK Swarm when network is allowed."""
        if not self.allow_network:
            return {
                "status": "skipped_isolated",
                "reason": "network_disabled_or_isolated",
            }
        url = f"{self.cloud_run_swarm_url.rstrip('/')}/health"
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "shadow-vm-verifier/1.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                logger.info(
                    f"Connected to Cloud Run ADK Swarm ({url}): status={payload.get('status')}"
                )
                return payload
        except Exception as exc:
            logger.warning(f"Cloud Run ADK Swarm health check warning: {exc}")
            return {"status": "offline_fallback", "error": str(exc)}

    def _get_bq_client(self) -> Tuple[Optional[Any], Optional[str]]:
        if self._bq_client is not None:
            return self._bq_client, None
        if self.isolated_mode or not self.allow_bigquery:
            return None, "bigquery_disabled_isolated_mode"
        if not HAVE_BIGQUERY or bigquery is None:
            return None, "bigquery_client_unavailable"
        try:
            return bigquery.Client(project=self.gcp_project), None
        except Exception as exc:
            return None, str(exc)

    def fetch_prioritized_missions_from_bigquery(
        self, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Pulls prioritized verification missions from local queue, BigQuery, or offline fallback."""
        if self.mission_source_path and self.mission_source_path.exists():
            try:
                raw_text = self.mission_source_path.read_text(encoding="utf-8")
                if self.mission_source_path.suffix.lower() == ".jsonl":
                    loaded = [
                        json.loads(line)
                        for line in raw_text.splitlines()
                        if line.strip()
                    ][: int(limit)]
                else:
                    parsed = json.loads(raw_text)
                    loaded = (
                        parsed.get("missions", parsed)
                        if isinstance(parsed, dict)
                        else list(parsed)
                    )[: int(limit)]
                self.last_mission_fetch_status = {
                    "source": "local_file",
                    "path": str(self.mission_source_path),
                    "bigquery_available": False,
                    "count": len(loaded),
                }
                return loaded
            except Exception as exc:
                logger.warning(f"Failed loading mission_source_path {self.mission_source_path}: {exc}")

        client, unavailable_reason = self._get_bq_client()
        if client is not None:
            try:
                query = f"""
                    SELECT
                      node_id AS mission_id,
                      pattern_code,
                      severity,
                      title,
                      description,
                      assigned_verifier
                    FROM `{self.gcp_project}.{self.bq_dataset}.canonical_finding_nodes`
                    ORDER BY created_at DESC
                    LIMIT {int(limit)}
                """
                rows = list(client.query(query).result())
                if rows:
                    missions = [
                        dict(r.items()) if hasattr(r, "items") else dict(r)
                        for r in rows
                    ]
                    self.last_mission_fetch_status = {
                        "source": "bigquery",
                        "table": f"{self.gcp_project}.{self.bq_dataset}.canonical_finding_nodes",
                        "bigquery_available": True,
                        "count": len(missions),
                    }
                    logger.info(
                        f"Fetched {len(missions)} prioritized verification missions from BigQuery `{self.bq_dataset}.canonical_finding_nodes`"
                    )
                    return missions
                unavailable_reason = "bigquery_empty_result"
            except Exception as exc:
                unavailable_reason = str(exc)
                logger.warning(f"BigQuery mission query fallback triggered: {exc}")

        self.last_mission_fetch_status = {
            "source": "offline_fallback",
            "bigquery_available": False,
            "reason": unavailable_reason or "bigquery_client_unavailable",
        }
        return [
            {
                "mission_id": "FIND_CETUS_SHLW",
                "pattern_code": "DOM-CETUS-SHLW-001",
                "severity": "CRITICAL",
                "title": "Cetus checked_shlw Bitmask Inversion Overflow",
                "description": "Faulty bitmask 0xFF..FF << 192 causes u256 wrap during tick calculation",
                "assigned_verifier": "movy_v0.0.4_sovereign_core",
            },
            {
                "mission_id": "FIND_SUILEND_FLASH",
                "pattern_code": "DOM-HOTPOTATO-SUBST-003",
                "severity": "CRITICAL",
                "title": "Flash Loan Receipt Cross-Pool Substitution",
                "description": "repay_flash_loan must verify receipt.pool_id == pool.id",
                "assigned_verifier": "sui_move_prover",
            },
        ][: int(limit)]

    def _lookup_catalog_entry(
        self,
        pattern_code: str,
        protocol: str,
        module: str,
        function: str,
    ) -> Optional[Dict[str, Any]]:
        code_u = pattern_code.strip().upper()
        if code_u and code_u in self._catalog_by_code:
            return self._catalog_by_code[code_u]
        proto_l = protocol.strip().lower()
        mod_l = module.strip().lower()
        fn_l = function.strip().lower()
        if not (proto_l or mod_l or fn_l):
            return None
        best_entry: Optional[Dict[str, Any]] = None
        best_score = 0
        for item in self.domain_catalog.get("patterns", []):
            if not isinstance(item, dict):
                continue
            score = 0
            item_proto = str(item.get("entry_protocol") or "").lower()
            item_protos = [str(p).lower() for p in item.get("protocols", [])]
            item_mod = str(item.get("module_name") or "").lower()
            item_fn = str(item.get("function_name") or "").lower()
            if proto_l and (proto_l == item_proto or proto_l in item_proto or proto_l in item_protos):
                score += 2
            if mod_l and mod_l == item_mod:
                score += 2
            if fn_l and fn_l == item_fn:
                score += 3
            if score > best_score and score >= 3:
                best_score = score
                best_entry = item
        return best_entry

    def _infer_domains(self, mission_fields: Dict[str, Any], catalog_entry: Optional[Dict[str, Any]]) -> List[str]:
        explicit = mission_fields.get("domains")
        if isinstance(explicit, list) and explicit:
            return [str(d) for d in explicit]
        domains: List[str] = []
        channel = str(mission_fields.get("shared_channel") or "").strip().lower()
        if channel in _CHANNEL_TO_DOMAINS:
            domains.extend(_CHANNEL_TO_DOMAINS[channel])

        hay = " ".join(
            [
                str(mission_fields.get("pattern_code") or ""),
                str(mission_fields.get("title") or ""),
                str(mission_fields.get("description") or ""),
                str(mission_fields.get("module") or ""),
                str(mission_fields.get("function") or ""),
                str((catalog_entry or {}).get("category") or ""),
            ]
        ).lower()

        keyword_domains = [
            (("shlw", "overflow", "arithmetic", "rounding", "tick", "u256", "q64"), "accounting_arithmetic"),
            (("flash", "hot_potato", "hotpotato", "receipt", "ptb", "repay"), "ptb_composability"),
            (("oracle", "pyth", "supra", "switchboard", "staleness", "price"), "oracle_integrity"),
            (("pool", "lending", "collateral", "liquidity", "ctoken", "debt", "margin"), "defi_accounting"),
            (("auth", "cap", "admin", "isolated", "shared", "pause", "permission"), "access_control"),
            (("bridge", "nonce", "epoch", "cross_chain"), "bridge_messaging"),
            (("upgrade", "package"), "package_upgrades"),
        ]
        for tokens, dom in keyword_domains:
            if any(tok in hay for tok in tokens) and dom not in domains:
                domains.append(dom)
        return domains or ["defi_accounting"]

    def _normalize_mission(self, raw_mission: Dict[str, Any]) -> Dict[str, Any]:
        """Normalizes BigQuery finding rows, 4D triplet missions, and explicit dicts."""
        mission_id = str(
            raw_mission.get("mission_id")
            or raw_mission.get("node_id")
            or raw_mission.get("id")
            or "MISSION-UNKNOWN"
        )
        pattern_code = str(
            raw_mission.get("pattern_code") or raw_mission.get("defect_class") or ""
        ).strip()
        title = str(raw_mission.get("title") or "").strip()
        description = str(
            raw_mission.get("description")
            or raw_mission.get("oracle_invariant_spec")
            or ""
        ).strip()

        explicit_proto = str(
            raw_mission.get("protocol")
            or raw_mission.get("target_protocol")
            or raw_mission.get("protocol_name")
            or raw_mission.get("entry_protocol")
            or ""
        ).strip()
        explicit_mod = str(
            raw_mission.get("module_name")
            or raw_mission.get("target_module")
            or raw_mission.get("module")
            or ""
        ).strip()
        explicit_fn = str(
            raw_mission.get("function_name")
            or raw_mission.get("target_function")
            or raw_mission.get("function")
            or ""
        ).strip()

        catalog_entry = self._lookup_catalog_entry(
            pattern_code, explicit_proto, explicit_mod, explicit_fn
        )

        registry = load_live_mainnet_registry_overrides()
        protocol = explicit_proto
        if not protocol and catalog_entry:
            protocol = str(catalog_entry.get("entry_protocol") or "")
        if not protocol:
            hay = f"{mission_id} {pattern_code} {title} {description}".lower()
            for reg_key, profile in registry.items():
                short_name = reg_key.split("_")[0].lower()
                if reg_key.lower() in hay or short_name in hay or (
                    pattern_code and pattern_code in profile.associated_dom_patterns
                ):
                    protocol = reg_key
                    break
        if not protocol:
            protocol = "Unknown_Protocol"

        reg_profile = next(
            (
                prof
                for key, prof in registry.items()
                if key.lower() == protocol.lower() or protocol.lower() in key.lower()
            ),
            None,
        )

        module = explicit_mod
        if not module and catalog_entry:
            module = str(catalog_entry.get("module_name") or "")
        if not module and reg_profile and reg_profile.primary_entry_functions:
            first_entry = reg_profile.primary_entry_functions[0]
            if "::" in first_entry:
                module = first_entry.split("::", 1)[0]
        if not module:
            module = "unknown_module"

        function = explicit_fn
        if not function and catalog_entry:
            function = str(catalog_entry.get("function_name") or "")
        if not function:
            fn_match = re.search(r"\b([a-z][a-z0-9_]{2,})\s*\(", description)
            if fn_match:
                function = fn_match.group(1)
            elif reg_profile and reg_profile.primary_entry_functions:
                for entry_fn in reg_profile.primary_entry_functions:
                    if entry_fn.startswith(f"{module}::"):
                        function = entry_fn.split("::", 1)[1]
                        break
        if not function:
            function = "verify_target"

        package_id = str(
            raw_mission.get("package_id")
            or (reg_profile.package_id if reg_profile else "")
            or CANONICAL_ORACLES_4.get(protocol, {}).get("package_id", "0x0")
        )
        shared_channel = str(
            raw_mission.get("shared_channel")
            or raw_mission.get("channel")
            or (catalog_entry.get("triplet_channel") if catalog_entry else "")
            or ""
        )
        invariant_name = str(
            raw_mission.get("invariant_name")
            or raw_mission.get("oracle_invariant_spec")
            or (catalog_entry.get("formal_invariant_spec") if catalog_entry else "")
            or (catalog_entry.get("formal_invariant") if catalog_entry else "")
            or f"inv_{protocol.lower()}_{module.lower()}_{function.lower()}"
        )

        requested_verifier = str(
            raw_mission.get("assigned_verifier")
            or raw_mission.get("assigned_framework")
            or (catalog_entry.get("assigned_verifier") if catalog_entry else "")
            or "movy_v0.0.4_sovereign_core"
        ).strip()
        zero_belobog_remapped = "belobog" in requested_verifier.lower()
        active_verifier = (
            "movy_v0.0.4_sovereign_core" if zero_belobog_remapped else requested_verifier
        )

        package_path = raw_mission.get("package_path")
        if not package_path:
            proto_l = protocol.lower()
            for key, cand_dir in _LOCAL_PACKAGE_DIR_MAP.items():
                if key in proto_l and cand_dir.exists():
                    package_path = str(cand_dir)
                    break

        normalized = {
            "mission_id": mission_id,
            "pattern_code": pattern_code,
            "severity": str(raw_mission.get("severity") or (catalog_entry or {}).get("severity") or "UNKNOWN"),
            "title": title or str((catalog_entry or {}).get("title") or f"{protocol}::{module}::{function}"),
            "description": description or str((catalog_entry or {}).get("discrepancy_summary") or ""),
            "protocol": protocol,
            "module": module,
            "function": function,
            "package_id": package_id,
            "shared_channel": shared_channel,
            "invariant_name": invariant_name,
            "requested_verifier": requested_verifier,
            "active_verifier": active_verifier,
            "zero_belobog_remapped": zero_belobog_remapped,
            "strategy_arm": str(
                raw_mission.get("strategy_arm")
                or (catalog_entry or {}).get("ucb1_bandit_arm")
                or f"{protocol.lower()}::{module.lower()}"
            ),
            "package_path": str(package_path) if package_path else None,
            "catalog_matched": catalog_entry is not None,
        }
        normalized["domains"] = self._infer_domains(
            {**raw_mission, **normalized}, catalog_entry
        )
        return normalized

    def _resolve_feedback_paths(self) -> Dict[str, Optional[Path]]:
        """Resolves local feedback files without mutating git-tracked repo DBs unexpectedly."""
        delta_env = os.getenv("SHADOW_DELTA_LOG_PATH", "").strip()
        cognee_env = os.getenv("SHADOW_COGNEE_FEEDBACK_PATH", "").strip()
        data_dir_env = os.getenv("SHADOW_DATA_DIR", "").strip()

        base_mem: Optional[Path] = None
        if self.local_feedback_dir is not None:
            base_mem = self.local_feedback_dir
        elif data_dir_env:
            base_mem = Path(data_dir_env) / "memory"
        elif not self.isolated_mode:
            vm_mem = Path("/mnt/disks/shadow-data/Shadow1/data/memory")
            if vm_mem.exists():
                base_mem = vm_mem

        delta_path = (
            Path(delta_env)
            if delta_env
            else (base_mem / "sync_delta_log.jsonl" if base_mem else None)
        )
        cognee_path = (
            Path(cognee_env)
            if cognee_env
            else (base_mem / "cognee_feedback.json" if base_mem else None)
        )
        return {
            "base_dir": base_mem,
            "delta_log_path": delta_path,
            "cognee_feedback_path": cognee_path,
        }

    def _load_prior_feedback_index(self) -> Dict[str, Any]:
        paths = self._resolve_feedback_paths()
        cognee_path = paths.get("cognee_feedback_path")
        if cognee_path and cognee_path.exists():
            try:
                return json.loads(cognee_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _query_laufzeit_mission_context(
        self, protocol: str, module: str, package_id: str
    ) -> Dict[str, Any]:
        """Extracts mission-specific runtime metadata from the Laufzeitwissen store."""
        lz_dir = KNOWLEDGE_STORES_DIR / "laufzeitwissen"
        proto_l = protocol.lower()
        mod_l = module.lower()
        pkg_prefix = package_id.lower()[:10] if package_id and package_id != "0x0" else ""

        matched_package: Optional[Dict[str, Any]] = None
        matched_shared_objects: List[Dict[str, Any]] = []
        reg_path = lz_dir / "sui_mainnet_live_registry.json"
        if reg_path.exists():
            try:
                reg = json.loads(reg_path.read_text(encoding="utf-8"))
                for pkg in reg.get("packages", []):
                    p_name = str(pkg.get("protocol") or "").lower()
                    p_id = str(pkg.get("package_id") or "").lower()
                    if (
                        (proto_l and (proto_l == p_name or proto_l in p_name or p_name in proto_l))
                        or (pkg_prefix and pkg_prefix in p_id)
                        or (mod_l and mod_l in [str(m).lower() for m in pkg.get("module_names", [])])
                    ):
                        matched_package = pkg
                        break
                for obj in reg.get("shared_objects", []):
                    o_proto = str(obj.get("protocol") or "").lower()
                    if proto_l and (proto_l in o_proto or o_proto in proto_l):
                        matched_shared_objects.append(
                            {
                                "protocol": obj.get("protocol"),
                                "object_id": obj.get("object_id"),
                                "label": obj.get("label") or obj.get("type"),
                            }
                        )
            except Exception:
                pass

        replay_matches: List[Dict[str, Any]] = []
        replay_path = lz_dir / "parallax_open_zerodays_replay_evidence.json"
        if replay_path.exists():
            try:
                rp = json.loads(replay_path.read_text(encoding="utf-8"))
                for tgt in rp.get("targets", []):
                    t_proto = str(tgt.get("protocol") or "").lower()
                    if proto_l and (proto_l in t_proto or t_proto in proto_l):
                        replay_matches.append(
                            {
                                "protocol": tgt.get("protocol"),
                                "severity": tgt.get("severity"),
                                "reproduced_on_fork": tgt.get("reproduced_on_fork"),
                                "e_anom_usd": tgt.get("e_anom_usd"),
                            }
                        )
            except Exception:
                pass

        return {
            "matched_registry_package": matched_package,
            "matched_shared_objects": matched_shared_objects[:5],
            "matched_parallax_targets": replay_matches[:5],
        }

    def _filter_verifikationswissen(
        self,
        verdicts: List[Dict[str, Any]],
        mission: Dict[str, Any],
        prior_feedback: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Ranks Verifikationswissen invariants against the mission's domains & targets."""
        mission_domains = {str(d).lower() for d in mission.get("domains", [])}
        mission_tokens = {
            tok
            for tok in re.split(
                r"[^a-z0-9]+",
                f"{mission.get('protocol', '')} {mission.get('module', '')} "
                f"{mission.get('function', '')} {mission.get('title', '')} "
                f"{mission.get('description', '')}".lower(),
            )
            if len(tok) > 2
        }
        scored: List[Tuple[int, Dict[str, Any]]] = []
        for item in verdicts:
            item_domains = {str(d).lower() for d in item.get("domains", [])}
            domain_overlap = len(mission_domains & item_domains)
            item_text = (
                f"{item.get('invariant_name', '')} {item.get('defensive_guidance', '')}"
            ).lower()
            token_overlap = sum(1 for tok in mission_tokens if tok in item_text)
            score = domain_overlap * 3 + token_overlap
            if score > 0:
                scored.append((score, item))
        scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("invariant_id", ""))))
        selected = [item for _, item in scored] or verdicts[:2]

        target_key = f"{mission.get('protocol')}::{mission.get('module')}::{mission.get('function')}"
        prior_penalties = prior_feedback.get("strategy_penalties", {})
        prior_verdicts = prior_feedback.get("mission_verdicts", {})
        if target_key in prior_penalties or mission.get("mission_id") in prior_verdicts:
            selected = list(selected)
            selected.append(
                {
                    "invariant_id": f"PRIOR-FEEDBACK-{mission.get('mission_id')}",
                    "invariant_name": "Prior Local Cognee/Sophia Experience",
                    "prior_strategy_penalty": prior_penalties.get(
                        mission.get("strategy_arm"), prior_penalties.get(target_key)
                    ),
                    "prior_mission_verdict": prior_verdicts.get(mission.get("mission_id")),
                    "solver_engine": "local_cognee_feedback",
                }
            )
        return selected

    def _filter_graphwissen(
        self,
        graph_paths: List[Dict[str, Any]],
        mission: Dict[str, Any],
        catalog_entry: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Extracts protocol/module-specific CPG relationships from Graphwissen results."""
        proto_l = str(mission.get("protocol") or "").lower()
        proto_short = proto_l.split("_")[0]
        mod_l = str(mission.get("module") or "").lower()
        fn_l = str(mission.get("function") or "").lower()
        pkg = str(mission.get("package_id") or "").lower()
        pkg_prefix = pkg[:10] if pkg and pkg != "0x0" else ""

        matched_samples: List[Dict[str, Any]] = []
        for entry in graph_paths:
            qid = entry.get("query_id")
            if qid == "GRAPH_MANIFEST_373K":
                continue
            for row in entry.get("sample", []):
                row_text = json.dumps(row).lower()
                if any(
                    tok
                    for tok in (proto_l, proto_short, mod_l, fn_l, pkg_prefix)
                    if tok and tok not in ("unknown_protocol", "unknown_module", "verify_target") and tok in row_text
                ):
                    matched_samples.append(
                        {"query_id": qid, "name": entry.get("name"), "row": row}
                    )

        graph_meta = _safe_json_loads((catalog_entry or {}).get("graphwissen"), {})
        return {
            "total_graph_queries": len(graph_paths),
            "matched_kuzu_paths_count": len(matched_samples),
            "matched_kuzu_paths": matched_samples[:8],
            "causal_chain_mapping": (catalog_entry or {}).get("causal_chain_mapping")
            or graph_meta.get("causal_chain_mapping"),
            "program_node_id": graph_meta.get("program_node_id"),
            "state_node_id": graph_meta.get("state_node_id"),
            "economic_node_id": graph_meta.get("economic_node_id"),
        }

    def enrich_with_5_knowledge_stores(
        self,
        protocol: str,
        module: str,
        mission: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Queries all 5 strictly isolated knowledge stores for the mission's actual context."""
        norm_mission = (
            dict(mission)
            if mission and "domains" in mission and "active_verifier" in mission
            else self._normalize_mission(
                {
                    **(mission or {}),
                    "protocol": protocol,
                    "module_name": module,
                }
            )
        )
        resolved_proto = norm_mission["protocol"]
        resolved_mod = norm_mission["module"]
        resolved_fn = norm_mission["function"]
        pattern_code = norm_mission.get("pattern_code", "")
        catalog_entry = self._lookup_catalog_entry(
            pattern_code, resolved_proto, resolved_mod, resolved_fn
        )

        # 1. Dokuwissen
        doku_terms = [
            resolved_proto,
            resolved_mod,
            resolved_fn,
            pattern_code,
            norm_mission.get("title", ""),
            norm_mission.get("description", ""),
        ]
        doku_query = " ".join(part for part in doku_terms if part).strip()
        doku = self.knowledge_manager.route_query(
            SourceClass.DOKUWISSEN,
            {
                "query": doku_query or f"Formal spec invariants for {resolved_proto}::{resolved_mod}",
                "params": RetrievalParameters(source_class=SourceClass.DOKUWISSEN),
            },
            "VmWorkerRetriever",
        )

        # 2. Codewissen
        code = self.knowledge_manager.route_query(
            SourceClass.CODEWISSEN,
            {"protocol": resolved_proto, "module": resolved_mod},
            "VmWorkerRetriever",
        )
        resolved_pkg_id = (
            norm_mission["package_id"]
            if norm_mission["package_id"] not in ("", "0x0")
            else str(code.get("package_id") or "0x0")
        )

        # 3. Laufzeitwissen (Zero-Belobog active tool + mission runtime telemetry)
        active_tool = norm_mission["active_verifier"]
        laufzeit = self.knowledge_manager.route_query(
            SourceClass.LAUFZEITWISSEN,
            {"tool_name": active_tool},
            "VmWorkerRetriever",
        )
        laufzeit_mission = self._query_laufzeit_mission_context(
            resolved_proto, resolved_mod, resolved_pkg_id
        )

        # 4. Verifikationswissen (isolated store query + domain/prior-feedback ranking)
        verifikation = self.knowledge_manager.route_query(
            SourceClass.VERIFIKATIONSWISSEN,
            {"package_id": resolved_pkg_id, "module": resolved_mod},
            "VmWorkerRetriever",
        )
        prior_feedback = self._load_prior_feedback_index()
        filtered_verif = self._filter_verifikationswissen(
            verifikation, norm_mission, prior_feedback
        )

        # 5. Graphwissen (Kuzu W1..W10 + causal neighborhood filtered to mission)
        graph = self.knowledge_manager.route_query(
            SourceClass.GRAPHWISSEN,
            {"protocol": resolved_proto, "params": GraphParameters()},
            "VmWorkerRetriever",
        )
        filtered_graph = self._filter_graphwissen(graph, norm_mission, catalog_entry)

        matched_doku_patterns = [
            item.get("pattern_code")
            for item in doku
            if isinstance(item, dict) and item.get("pattern_code")
        ]
        exposed_fns = list(code.get("exposed_functions", []))
        return {
            "mission_id": norm_mission["mission_id"],
            "protocol": resolved_proto,
            "module": resolved_mod,
            "function": resolved_fn,
            "package_id": resolved_pkg_id,
            # Backward-compatible top-level summary fields
            "dokuwissen_count": len(doku),
            "codewissen_module": code.get("module_name"),
            "laufzeitwissen_epoch": laufzeit.get("epoch"),
            "laufzeitwissen_success_rate": None,
            "verifikationswissen_prior_count": len(filtered_verif),
            "graphwissen_paths_count": filtered_graph["matched_kuzu_paths_count"]
            or len(graph),
            # Detailed per-store context (strictly separated)
            "dokuwissen": {
                "query": doku_query,
                "count": len(doku),
                "matched_patterns": matched_doku_patterns,
                "top_title": doku[0].get("title") if doku else None,
                "top_formal_invariant": doku[0].get("formal_invariant") if doku else None,
                "hits": doku[:3],
            },
            "codewissen": {
                "protocol": code.get("protocol"),
                "module_name": code.get("module_name"),
                "package_id": resolved_pkg_id,
                "exposed_functions": exposed_fns,
                "target_function_matched": any(
                    resolved_fn.lower() in str(fn).lower() for fn in exposed_fns
                ),
                "matched_canonical_modules": code.get("matched_canonical_modules", 0),
                "oracle_feeds": code.get("oracle_feeds", []),
                "has_hot_potatoes": code.get("has_hot_potatoes", False),
            },
            "laufzeitwissen": {
                "tool_name": laufzeit.get("tool_name"),
                "epoch": laufzeit.get("epoch"),
                "normalized_modules_ingested": laufzeit.get("normalized_modules_ingested"),
                "parallax_replay": laufzeit.get("parallax_replay"),
                **laufzeit_mission,
            },
            "verifikationswissen": {
                "total_store_invariants": len(verifikation),
                "matched_count": len(filtered_verif),
                "matched_invariant_ids": [
                    v.get("invariant_id") for v in filtered_verif
                ],
                "matched_invariants": filtered_verif[:4],
            },
            "graphwissen": filtered_graph,
            "store_provenance": {
                "dokuwissen_accesses": len(self.knowledge_manager.doku._access_log),
                "codewissen_accesses": len(self.knowledge_manager.code._access_log),
                "laufzeitwissen_accesses": len(self.knowledge_manager.laufzeit._access_log),
                "verifikationswissen_accesses": len(
                    self.knowledge_manager.verifikation._access_log
                ),
                "graphwissen_accesses": len(self.knowledge_manager.graph._access_log),
            },
        }

    def _select_z3_theorem(self, mission: Dict[str, Any]) -> Optional[str]:
        pattern_u = str(mission.get("pattern_code") or "").upper()
        proto_l = str(mission.get("protocol") or "").lower()
        target_hay = " ".join(
            [
                str(mission.get("module") or ""),
                str(mission.get("function") or ""),
                str(mission.get("title") or ""),
                str(mission.get("description") or ""),
                str(mission.get("invariant_name") or ""),
            ]
        ).lower()

        for pattern_keys, proto_tokens, fn_tokens, method_name in _THEOREM_DISPATCH_TABLE:
            if pattern_u and any(pattern_u == k or pattern_u.startswith(k) for k in pattern_keys):
                return method_name
            proto_hit = (not proto_tokens) or any(tok in proto_l for tok in proto_tokens)
            fn_hit = any(tok in target_hay for tok in fn_tokens)
            if proto_hit and fn_hit:
                return method_name
        return None

    def _inspect_mission_move_package(self, mission: Dict[str, Any]) -> Dict[str, Any]:
        pkg_path_str = mission.get("package_path")
        if not pkg_path_str:
            return {"parsed": False, "reason": "no_local_move_package_mapped", "modules": []}
        pkg_dir = Path(pkg_path_str)
        if not pkg_dir.exists():
            return {
                "parsed": False,
                "reason": f"package_path_missing:{pkg_dir}",
                "modules": [],
            }
        parsed = self.framework_runner.parse_package_directory(pkg_dir)
        return {
            "parsed": True,
            "package_path": str(pkg_dir),
            "modules_count": len(parsed),
            "modules": [
                {
                    "module_identifier": m.module_identifier,
                    "functions_count": len(m.functions),
                    "function_names": [f.get("name") for f in m.functions],
                    "hot_potato_structs": list(m.hot_potato_structs),
                    "spec_blocks_count": len(m.spec_blocks),
                    "sha256": m.sha256,
                }
                for m in parsed
            ],
        }

    def _run_external_cli_if_available(
        self, mission: Dict[str, Any], binaries: Dict[str, Any]
    ) -> Dict[str, Any]:
        verifier = mission["active_verifier"]
        pkg_path = mission.get("package_path")
        tool_map = {
            "movy": ("movy_binary", "movy_available"),
            "prover": ("sui_prover_binary", "sui_prover_available"),
            "z3": ("z3_binary", "z3_binary"),
        }
        bin_path: Optional[str] = None
        if "prover" in verifier.lower():
            bin_path = binaries.get("sui_prover_binary") if binaries.get("sui_prover_available") else None
        elif "movy" in verifier.lower():
            bin_path = binaries.get("movy_binary") if binaries.get("movy_available") else None

        if not bin_path:
            return {
                "executed": False,
                "tool": verifier,
                "binary_available": False,
                "reason": f"{verifier}_binary_unavailable",
            }
        if not self.execute_external_cli:
            return {
                "executed": False,
                "tool": verifier,
                "binary_available": True,
                "binary_path": bin_path,
                "reason": "external_cli_execution_disabled",
            }
        if not pkg_path or not Path(pkg_path).exists():
            return {
                "executed": False,
                "tool": verifier,
                "binary_available": True,
                "binary_path": bin_path,
                "reason": "no_local_move_package_for_cli",
            }
        cmd = (
            [bin_path, "sui", "static-analysis", "--path", pkg_path]
            if "movy" in verifier.lower()
            else [bin_path, "--path", pkg_path]
        )
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=30, check=False
            )
            return {
                "executed": True,
                "tool": verifier,
                "binary_available": True,
                "binary_path": bin_path,
                "returncode": proc.returncode,
                "stdout_head": proc.stdout[:500],
                "stderr_head": proc.stderr[:300],
            }
        except Exception as exc:
            return {
                "executed": False,
                "tool": verifier,
                "binary_available": True,
                "binary_path": bin_path,
                "reason": f"cli_invocation_failed:{exc}",
            }

    def _build_mission_proof_result(
        self,
        mission: Dict[str, Any],
        package_id: str,
        theorem_method: Optional[str],
        formal_res: Optional[FormalProofResult],
        ast_info: Dict[str, Any],
        cli_status: Dict[str, Any],
        duration_ms: int,
    ) -> Tuple[ProofResult, str]:
        digest = hashlib.sha256(
            f"{mission['mission_id']}:{mission['protocol']}:{mission['module']}:{mission['function']}".encode(
                "utf-8"
            )
        ).hexdigest()[:8].upper()
        result_id = f"PROOF-{re.sub(r'[^A-Za-z0-9_-]+', '_', mission['mission_id'])}-{digest}"

        if formal_res is not None:
            if formal_res.status == "SAT_COUNTEREXAMPLE_FOUND":
                status_label = "COUNTEREXAMPLE_FOUND"
                holds = False
                ce_found = True
                cov = 1.0
                trace = json.dumps(
                    {
                        "theorem": theorem_method,
                        "pattern_code": formal_res.pattern_code,
                        "formal_spec": formal_res.formal_spec,
                        "witness": formal_res.witness,
                    },
                    sort_keys=True,
                )
            elif formal_res.status == "UNSAT_PROOF_HOLDS":
                status_label = "PROOF_HOLDS"
                holds = True
                ce_found = False
                cov = 1.0
                trace = f"UNSAT ({theorem_method}): {formal_res.formal_spec}"
            else:
                status_label = "UNVERIFIED_TOOL_OR_MODEL_UNAVAILABLE"
                holds = False
                ce_found = False
                cov = 0.0
                trace = (
                    f"UNVERIFIED ({formal_res.status}) for {mission['protocol']}::"
                    f"{mission['module']}::{mission['function']}"
                )
            solver_engine = f"z3_formal_prover:{theorem_method}"
        else:
            status_label = "UNVERIFIED_TOOL_OR_MODEL_UNAVAILABLE"
            holds = False
            ce_found = False
            spec_blocks = sum(m.get("spec_blocks_count", 0) for m in ast_info.get("modules", []))
            cov = 0.25 if ast_info.get("parsed") and spec_blocks > 0 else 0.0
            solver_engine = (
                f"unverified:{mission['active_verifier']}_unavailable_no_z3_model"
            )
            trace = (
                f"UNVERIFIED: external verifier '{mission['active_verifier']}' "
                f"({cli_status.get('reason', 'unavailable')}) and no matching Z3 theorem "
                f"for {mission['protocol']}::{mission['module']}::{mission['function']}"
            )

        proof = ProofResult(
            result_id=result_id,
            protocol_name=mission["protocol"],
            package_id=package_id,
            module_name=mission["module"],
            function_name=mission["function"],
            invariant_name=mission["invariant_name"],
            property_holds=holds,
            counterexample_found=ce_found,
            proof_timeout=False,
            spec_coverage=cov,
            solver_engine=solver_engine,
            execution_duration_ms=max(1, int(duration_ms)),
            counterexample_trace=trace,
        )
        return proof, status_label

    def verify_mission(
        self,
        mission: Dict[str, Any],
        store_context: Dict[str, Any],
        binaries: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Dispatches one concrete mission through ExecutorAgent, AST inspection, and Z3/runner."""
        t0 = time.perf_counter()
        norm = (
            mission
            if "domains" in mission and "active_verifier" in mission
            else self._normalize_mission(mission)
        )
        binaries_info = binaries if binaries is not None else self.detect_local_binaries()
        code_ctx = dict(store_context.get("codewissen") or {})
        exposed = list(code_ctx.get("exposed_functions") or [])
        qualified_target = f"{norm['module']}::{norm['function']}"
        ordered_exposed = [qualified_target] + [
            fn for fn in exposed if fn != qualified_target
        ]
        executor_module_info = {
            "protocol": norm["protocol"],
            "module_name": norm["module"],
            "package_id": store_context.get("package_id") or norm["package_id"],
            "exposed_functions": ordered_exposed,
            "hot_potato_bijection_count": code_ctx.get("hot_potato_bijection_count", 0),
        }
        executor_dispatch = self.canonical_pipeline.executor.run_movy_concolic(
            executor_module_info, max_eval_scan=self.max_eval_scan
        )
        ast_info = self._inspect_mission_move_package(norm)
        cli_status = self._run_external_cli_if_available(norm, binaries_info)

        theorem_method = self._select_z3_theorem(norm)
        formal_res: Optional[FormalProofResult] = None
        if theorem_method and hasattr(self.z3_prover, theorem_method):
            formal_res = getattr(self.z3_prover, theorem_method)()

        dur_ms = max(1, int((time.perf_counter() - t0) * 1000))
        resolved_pkg_id = str(
            store_context.get("package_id") or norm.get("package_id") or "0x0"
        )
        proof, verification_status = self._build_mission_proof_result(
            norm, resolved_pkg_id, theorem_method, formal_res, ast_info, cli_status, dur_ms
        )

        return {
            "mission_id": norm["mission_id"],
            "normalized_mission": norm,
            "five_knowledge_stores_context": store_context,
            "executor_dispatch": {
                "framework": executor_dispatch.get("framework"),
                "protocol": executor_dispatch.get("protocol"),
                "module_name": executor_dispatch.get("module_name"),
                "package_id": executor_dispatch.get("package_id"),
                "target_function": executor_dispatch.get("target_function"),
                "priority_373k_non_test_count": executor_dispatch.get(
                    "priority_373k_non_test_count", 0
                ),
                "zero_belobog_doctrine": executor_dispatch.get("zero_belobog_doctrine", True),
            },
            "ast_inspection": ast_info,
            "theorem_dispatched": theorem_method,
            "external_cli_status": cli_status,
            "verification_status": verification_status,
            "proof_result": proof,
        }

    def persist_proof_results_to_bigquery(
        self, proof_results: List[ProofResult]
    ) -> Dict[str, Any]:
        """Writes canonical `ProofResult` objects to BigQuery `canonical_prover_results` when permitted."""
        rows_to_insert = [p.to_dict() for p in proof_results]
        table_ref = f"{self.gcp_project}.{self.bq_dataset}.canonical_prover_results"
        if not rows_to_insert:
            return {"persisted_to_bigquery": False, "reason": "no_proof_results", "table": table_ref}

        client, unavailable_reason = self._get_bq_client()
        if client is None:
            return {
                "persisted_to_bigquery": False,
                "reason": unavailable_reason or "bigquery_client_unavailable",
                "table": table_ref,
                "rows_pending": len(rows_to_insert),
            }

        try:
            errors = client.insert_rows_json(table_ref, rows_to_insert)
            if not errors:
                logger.info(
                    f"Successfully inserted {len(rows_to_insert)} ProofResult rows into `{table_ref}`"
                )
                return {
                    "persisted_to_bigquery": True,
                    "table": table_ref,
                    "rows_inserted": len(rows_to_insert),
                }
            logger.warning(f"BigQuery insert_rows_json reported errors: {errors}")
            return {
                "persisted_to_bigquery": False,
                "table": table_ref,
                "errors": str(errors),
                "rows_pending": len(rows_to_insert),
            }
        except Exception as exc:
            logger.warning(f"BigQuery persistence error: {exc}")
            return {
                "persisted_to_bigquery": False,
                "table": table_ref,
                "error": str(exc),
                "rows_pending": len(rows_to_insert),
            }

    def persist_normalized_local_feedback(
        self,
        mission_executions: List[Dict[str, Any]],
        bq_status: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Persists normalized mission delta logs and Cognee feedback into isolated/configured paths."""
        if not mission_executions:
            return {"local_feedback_persisted": False, "reason": "no_mission_executions"}

        paths = self._resolve_feedback_paths()
        delta_path = paths.get("delta_log_path")
        cognee_path = paths.get("cognee_feedback_path")
        if delta_path is None or cognee_path is None:
            return {
                "local_feedback_persisted": False,
                "reason": "no_isolated_feedback_dir_configured",
            }

        lock_dir = delta_path.parent
        lock_dir.mkdir(parents=True, exist_ok=True)
        lock_ctx = (
            acquire_edge_writer_lock(lock_dir / "edge_recovery.writer.lock")
            if acquire_edge_writer_lock is not None
            else nullcontext()
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        bq_persisted = bool((bq_status or {}).get("persisted_to_bigquery"))

        delta_records: List[Dict[str, Any]] = []
        for item in mission_executions:
            norm = item["normalized_mission"]
            proof: ProofResult = item["proof_result"]
            store_ctx = item["five_knowledge_stores_context"]
            delta_records.append(
                {
                    "schema_version": "ca1-normalized-v1",
                    "mission_id": norm["mission_id"],
                    "pattern_code": norm["pattern_code"],
                    "protocol_name": proof.protocol_name,
                    "package_id": proof.package_id,
                    "module_name": proof.module_name,
                    "function_name": proof.function_name,
                    "invariant_name": proof.invariant_name,
                    "requested_verifier": norm["requested_verifier"],
                    "active_verifier": norm["active_verifier"],
                    "zero_belobog_remapped": norm["zero_belobog_remapped"],
                    "theorem_dispatched": item["theorem_dispatched"],
                    "verification_status": item["verification_status"],
                    "external_cli_status": item["external_cli_status"],
                    "knowledge_stores_summary": {
                        "dokuwissen_patterns": store_ctx["dokuwissen"]["matched_patterns"][:3],
                        "codewissen_package_id": store_ctx["codewissen"]["package_id"],
                        "laufzeitwissen_tool": store_ctx["laufzeitwissen"]["tool_name"],
                        "verifikationswissen_ids": store_ctx["verifikationswissen"][
                            "matched_invariant_ids"
                        ],
                        "graphwissen_matched_paths": store_ctx["graphwissen"][
                            "matched_kuzu_paths_count"
                        ],
                    },
                    "proof_result": proof.to_dict(),
                    "bigquery_persisted": bq_persisted,
                    "recorded_at": now_iso,
                }
            )

        with lock_ctx:
            delta_path.parent.mkdir(parents=True, exist_ok=True)
            with open(delta_path, "a", encoding="utf-8") as handle:
                for rec in delta_records:
                    handle.write(json.dumps(rec) + "\n")

            if CogneeEclFeedbackEngine is not None:
                engine = CogneeEclFeedbackEngine(storage_path=str(cognee_path))
                for item in mission_executions:
                    if item["verification_status"] == "UNVERIFIED_TOOL_OR_MODEL_UNAVAILABLE":
                        norm = item["normalized_mission"]
                        proof = item["proof_result"]
                        engine.process_result(
                            {
                                "run_id": norm["mission_id"],
                                "target_package": proof.package_id,
                                "target_module": proof.module_name,
                                "target_function": proof.function_name,
                                "tool_name": norm["active_verifier"],
                                "execution_status": "UNVERIFIED",
                                "property_status": "CONTRADICTED",
                                "error_message": (
                                    f"missing function or unavailable verifier "
                                    f"{norm['active_verifier']}: {proof.counterexample_trace}"
                                ),
                            },
                            strategy_arm=norm["strategy_arm"],
                        )

            cognee_payload = (
                json.loads(cognee_path.read_text(encoding="utf-8"))
                if cognee_path.exists()
                else {
                    "format": "Cognee-ECL-v1",
                    "strategy_penalties": {},
                    "consecutive_contradictions": {},
                    "harness_repair_rules": [],
                    "insights": [],
                }
            )
            mission_verdicts = cognee_payload.setdefault("mission_verdicts", {})
            insights = cognee_payload.setdefault("insights", [])
            for item in mission_executions:
                norm = item["normalized_mission"]
                proof = item["proof_result"]
                status = item["verification_status"]
                mission_verdicts[norm["mission_id"]] = {
                    "pattern_code": norm["pattern_code"],
                    "protocol": proof.protocol_name,
                    "module": proof.module_name,
                    "function": proof.function_name,
                    "package_id": proof.package_id,
                    "verification_status": status,
                    "theorem_dispatched": item["theorem_dispatched"],
                    "result_id": proof.result_id,
                    "property_holds": proof.property_holds,
                    "counterexample_found": proof.counterexample_found,
                    "updated_at": now_iso,
                }
                if status in ("COUNTEREXAMPLE_FOUND", "PROOF_HOLDS"):
                    insights.append(
                        {
                            "insight_id": f"VMW-{proof.result_id}",
                            "run_id": norm["mission_id"],
                            "strategy_arm": norm["strategy_arm"],
                            "failure_category": status,
                            "root_cause_explanation": (
                                f"{proof.protocol_name}::{proof.module_name}::"
                                f"{proof.function_name} ({proof.solver_engine})"
                            ),
                            "ucb1_penalty_delta": 0.0,
                            "harness_repair_rule": None,
                            "consecutive_contradictions": 0,
                            "timestamp": time.time(),
                            "tool_name": norm["active_verifier"],
                        }
                    )
            cognee_payload["insights"] = insights[-50:]
            cognee_payload["total_insights_count"] = len(cognee_payload["insights"])
            cognee_payload["timestamp"] = time.time()
            _atomic_write_json(cognee_path, cognee_payload)

        return {
            "local_feedback_persisted": True,
            "delta_log_path": str(delta_path),
            "cognee_feedback_path": str(cognee_path),
            "records_appended": len(delta_records),
            "mission_ids_persisted": [r["mission_id"] for r in delta_records],
        }

    def run_single_cycle(
        self,
        missions: Optional[List[Dict[str, Any]]] = None,
        limit: int = 5,
    ) -> Dict[str, Any]:
        """Executes one complete end-to-end mission-bound VM verification cycle."""
        t0 = time.perf_counter()
        swarm_health = self.ping_cloud_run_swarm()
        binaries = self.detect_local_binaries()

        if missions is None:
            loaded_missions = self.fetch_prioritized_missions_from_bigquery(limit=limit)
            mission_fetch_status = dict(self.last_mission_fetch_status)
        else:
            loaded_missions = list(missions)
            mission_fetch_status = {
                "source": "explicit_input",
                "bigquery_available": False,
                "count": len(loaded_missions),
            }

        mission_executions: List[Dict[str, Any]] = []
        for raw_mission in loaded_missions:
            norm = self._normalize_mission(raw_mission)
            store_ctx = self.enrich_with_5_knowledge_stores(
                norm["protocol"], norm["module"], mission=norm
            )
            exec_res = self.verify_mission(norm, store_ctx, binaries=binaries)
            mission_executions.append(exec_res)

        proof_objects: List[ProofResult] = [
            item["proof_result"] for item in mission_executions
        ]
        bq_status = self.persist_proof_results_to_bigquery(proof_objects)
        local_status = self.persist_normalized_local_feedback(
            mission_executions, bq_status=bq_status
        )

        primary_store_context = (
            mission_executions[0]["five_knowledge_stores_context"]
            if mission_executions
            else {}
        )
        per_mission_contexts = {
            item["mission_id"]: item["five_knowledge_stores_context"]
            for item in mission_executions
        }

        serializable_executions = [
            {
                "mission_id": item["mission_id"],
                "normalized_mission": item["normalized_mission"],
                "five_knowledge_stores_context": item["five_knowledge_stores_context"],
                "executor_dispatch": item["executor_dispatch"],
                "ast_inspection": item["ast_inspection"],
                "theorem_dispatched": item["theorem_dispatched"],
                "external_cli_status": item["external_cli_status"],
                "verification_status": item["verification_status"],
                "proof_result": item["proof_result"].to_dict(),
            }
            for item in mission_executions
        ]

        foundry_configured = AzureFoundryModelRouter(
            endpoint=self.azure_foundry_endpoint
        ).has_api_key
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "worker_status": "CYCLE_COMPLETED" if mission_executions else "NO_MISSIONS",
            "zero_belobog_doctrine": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "duration_ms": duration_ms,
            "cloud_run_swarm_bridge": {
                "url": self.cloud_run_swarm_url,
                "health": swarm_health.get("status"),
            },
            "azure_foundry_model_router": {
                "endpoint": self.azure_foundry_endpoint,
                "capacity_tpm": self.azure_router_tpm,
                "status": "CONFIGURED_NOT_PROBED"
                if foundry_configured
                else "UNCONFIGURED_NO_API_KEY",
            },
            "domain_catalog_loaded": {
                "path": str(self.catalog_path),
                "exists": self.catalog_path.exists(),
                "pattern_count": len(self._catalog_by_code),
            },
            "mission_fetch_status": mission_fetch_status,
            "five_knowledge_stores_context": {
                **primary_store_context,
                "per_mission": per_mission_contexts,
            },
            "missions_pulled": len(loaded_missions),
            "missions": loaded_missions,
            "normalized_missions": [
                item["normalized_mission"] for item in mission_executions
            ],
            "mission_executions": serializable_executions,
            "local_binaries_and_repos": binaries,
            "verification_summary": {
                "total_proofs": len(proof_objects),
                "properties_holding": sum(1 for p in proof_objects if p.property_holds),
                "counterexamples_found": sum(
                    1 for p in proof_objects if p.counterexample_found
                ),
                "unverified_count": sum(
                    1
                    for item in mission_executions
                    if item["verification_status"] == "UNVERIFIED_TOOL_OR_MODEL_UNAVAILABLE"
                ),
                "average_spec_coverage": round(
                    sum(p.spec_coverage for p in proof_objects)
                    / max(1, len(proof_objects)),
                    4,
                ),
                "protocols_covered": len({p.protocol_name for p in proof_objects}),
                "mission_ids_verified": [item["mission_id"] for item in mission_executions],
                "zero_belobog_doctrine": True,
            },
            "canonical_prover_results": [p.to_dict() for p in proof_objects],
            "bigquery_persistence": bq_status,
            "local_feedback_persistence": local_status,
        }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SHADOW Heavy Compute VM Agent Worker Daemon"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single verification cycle and exit (for testing/CI)",
    )
    parser.add_argument(
        "--interval-sec",
        type=int,
        default=60,
        help="Polling interval in seconds for daemon mode",
    )
    parser.add_argument(
        "--feedback-dir",
        type=str,
        default=None,
        help="Optional local feedback directory for normalized delta/Cognee outputs",
    )
    parser.add_argument(
        "--missions-file",
        type=str,
        default=None,
        help="Optional JSON/JSONL file of verification missions",
    )
    parser.add_argument(
        "--isolated",
        action="store_true",
        help="Disable external network/BigQuery mutations",
    )
    args = parser.parse_args()

    worker = ShadowVmAgentWorker(
        local_feedback_dir=args.feedback_dir,
        mission_source_path=args.missions_file,
        isolated_mode=True if args.isolated else None,
    )
    if args.once:
        report = worker.run_single_cycle()
        print(json.dumps(report, indent=2))
        return

    logger.info("Starting shadow-vm-verifier.service continuous daemon loop...")
    while True:
        try:
            report = worker.run_single_cycle()
            logger.info(
                f"Cycle completed in {report['duration_ms']}ms | Proofs={report['verification_summary']['total_proofs']}"
            )
        except Exception as exc:
            logger.error(f"Error in VM worker cycle: {exc}", exc_info=True)
        time.sleep(args.interval_sec)


if __name__ == "__main__":
    main()
