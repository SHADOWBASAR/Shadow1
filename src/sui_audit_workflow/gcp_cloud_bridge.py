"""3-Layer Memory, 3-Layer Search Cascade, 8-Agent Role Router & GCP/Azure Bridge.

Synthesizes `doc_03`, `doc_05`, and `doc_09` from `ARCHITWEKTURIDEEN`:
- 3 Memory Layers:
  1. Layer 1 (Local Hot Operational Store): Dual Graph (`Protocol Graph` + `Execution Graph`),
     Sophia-3 trajectory cache, Graphnosis deterministic relation adjudication, and delta store.
  2. Layer 2 (Internal Knowledge & Cloud Graph Store): GCP BigQuery Property Graph, Vertex AI
     Search / Agent Platform, Firestore, and optional Azure Foundry IQ / Cosmos DB.
  3. Layer 3 (Dataset, Gold/Negative-Gold & Evolution Store): PUMA symbolic rules,
     validated findings, refuted dead-ends, and AlphaEvolve / Bandit training datasets.
- 3 Search Tiers:
  1. Tier 1: Local Dual Graph + Capability Registry + Evidence Store (0 cloud cost).
  2. Tier 2: Internal Knowledge Index (GCP BigQuery/Vertex + Azure Foundry IQ).
  3. Tier 3: External Discovery (New Sui Deployments, Package Upgrades, Security Advisories).
- 8 Specialized Agent Roles with explicit `model_policy`, `provider_policy`, and `quota_policy`.
- Google Cloud Code Assist API (`cloudaicompanion.googleapis.com`) & Vertex AI Context Caching (`context_cache_policy`)
  for zero-token architecture and 4-Map state persistence.
- Azure AI Foundry Model Router supporting GPT/o-series, DeepSeek-R1, Sol, Astra, Claude, and local/cloud routing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional


def _resolve_curl_binary() -> str:
    """Return an available curl executable across Windows and POSIX hosts."""
    return shutil.which("curl.exe") or shutil.which("curl") or "curl"


def _resolve_gcloud_binary() -> str | None:
    """Return the gcloud CLI executable across Windows (.cmd) and POSIX."""
    return shutil.which("gcloud.cmd") or shutil.which("gcloud")


def load_gcp_targets_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load canonical GCP targets from `config/gcp-targets.json` when available."""
    candidates: list[Path] = []
    if config_path is not None:
        candidates.append(Path(config_path))
    candidates.extend(
        [
            Path("config/gcp-targets.json"),
            Path(__file__).resolve().parents[2] / "config" / "gcp-targets.json",
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, json.JSONDecodeError):
                continue
    return {}


def resolve_gcp_access_token(
    preferred_accounts: tuple[str, ...] = ("silaeren2018@protonmail.com",),
    token_file: str | Path = "/tmp/.shadow_bq_token",
) -> str:
    """Resolve an OAuth access token via env, token cache, gcloud CLI, or GCE metadata."""
    for env_key in ("SHADOW_BQ_ACCESS_TOKEN", "GOOGLE_OAUTH_ACCESS_TOKEN"):
        val = os.getenv(env_key, "").strip()
        if val:
            return val

    tpath = Path(token_file)
    if tpath.is_file():
        try:
            cached = tpath.read_text(encoding="utf-8").strip()
            if cached:
                return cached
        except OSError:
            pass

    gcloud_bin = _resolve_gcloud_binary()
    if gcloud_bin:
        cmds: list[list[str]] = [
            [gcloud_bin, "auth", "print-access-token", f"--account={acct}"]
            for acct in preferred_accounts
            if acct
        ]
        cmds.append([gcloud_bin, "auth", "print-access-token"])
        for cmd in cmds:
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=8,
                    check=False,
                )
                tok = (proc.stdout or "").strip()
                if proc.returncode == 0 and tok:
                    return tok
            except (OSError, subprocess.SubprocessError):
                continue

    # GCE Metadata server fallback (only when instance holds cloud-platform/bigquery/spanner scope)
    try:
        scope_req = urllib.request.Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/scopes",
            headers={"Metadata-Flavor": "Google"},
        )
        with urllib.request.urlopen(scope_req, timeout=0.8) as resp:
            scopes = resp.read().decode("utf-8", errors="replace")
        if any(s in scopes for s in ("cloud-platform", "bigquery", "spanner")):
            tok_req = urllib.request.Request(
                "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
                headers={"Metadata-Flavor": "Google"},
            )
            with urllib.request.urlopen(tok_req, timeout=0.8) as resp:
                tok_data = json.loads(resp.read().decode("utf-8"))
                tok = str(tok_data.get("access_token", "")).strip()
                if tok:
                    return tok
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError):
        pass

    return ""


@dataclass(frozen=True)
class AgentRolePolicy:
    """Specialized model assignment and escalation policy from doc_03 & doc_05."""

    role_id: str
    title: str
    primary_model: str
    fallback_model: str
    provider: str
    escalation_trigger: str
    max_calls_per_campaign: int
    responsibility: str


AGENT_ROLE_POLICIES: tuple[AgentRolePolicy, ...] = (
    AgentRolePolicy(
        role_id="chief_scientist",
        title="Chief Scientist (Argon Strategist)",
        primary_model="gemini-4-argon / gemini-3.1-pro",
        fallback_model="claude-opus-4-6",
        provider="gcp_vertex_and_antigravity",
        escalation_trigger="novel_causal_chain_or_accumulated_drift_above_threshold",
        max_calls_per_campaign=5,
        responsibility="Evaluates compressed Argon evidence packets, resolves contradictions, and plans multi-protocol campaigns.",
    ),
    AgentRolePolicy(
        role_id="math_agent",
        title="Math & Invariant Specialist",
        primary_model="deepseek-r1-or-nemotron-math",
        fallback_model="gemini-3.0-flash-thinking",
        provider="multi_provider_math_worker",
        escalation_trigger="q64_64_u256_rounding_or_share_solvency_constraint",
        max_calls_per_campaign=25,
        responsibility="Formulates Z3/cvc5 algebraic constraints and Move Prover specifications for rounding, share price, and liquidation formulas.",
    ),
    AgentRolePolicy(
        role_id="code_cartographer",
        title="Code & Upgrade Cartographer",
        primary_model="gemini-3.0-flash",
        fallback_model="local_tree_sitter_revela",
        provider="local_first_plus_gcp_flash",
        escalation_trigger="new_package_deployment_or_upgrade_diff",
        max_calls_per_campaign=50,
        responsibility="Extracts Program Map and State Map from Move source and Revela decompilations.",
    ),
    AgentRolePolicy(
        role_id="protocol_economist",
        title="Protocol Economist (NAVI Prime / DeFi)",
        primary_model="gemini-3.1-pro",
        fallback_model="gemini-3.0-flash",
        provider="gcp_vertex_and_antigravity",
        escalation_trigger="cross_protocol_collateral_debt_oracle_composition",
        max_calls_per_campaign=15,
        responsibility="Models Economic Map and Causal Map (Producer -> Propagator -> Monetizer) across Lending, DEX, Oracle, and Vaults.",
    ),
    AgentRolePolicy(
        role_id="tool_engineer",
        title="Framework & Harness Engineer",
        primary_model="gemini-3.0-flash",
        fallback_model="qwen-coder-worker",
        provider="gcp_vertex_and_antigravity",
        escalation_trigger="framework_oracle_hole_or_adapter_repair",
        max_calls_per_campaign=30,
        responsibility="Writes Movy v0.0.4 invariant oracles, Move Prover specs, and local fork test harnesses.",
    ),
    AgentRolePolicy(
        role_id="search_scientist",
        title="3-Tier Search Scientist",
        primary_model="gemini-3.0-flash",
        fallback_model="local_graph_index",
        provider="gcp_vertex_search_and_foundry_iq",
        escalation_trigger="verified_knowledge_gap_in_local_dual_graph",
        max_calls_per_campaign=20,
        responsibility="Executes gated 3-layer search (Local Dual Graph -> Internal Foundry IQ / Vertex -> External Discovery).",
    ),
    AgentRolePolicy(
        role_id="skeptic",
        title="Adversarial Skeptic & Adjudicator",
        primary_model="gemini-3.1-pro",
        fallback_model="deepseek-r1",
        provider="gcp_vertex_and_antigravity",
        escalation_trigger="candidate_flagged_before_bounty_promotion",
        max_calls_per_campaign=15,
        responsibility="Attempts to falsify candidate findings via disconfirming checks and independent second-framework validation.",
    ),
    AgentRolePolicy(
        role_id="evolution_agent",
        title="Meta-Scheduler & Bandit Evolution Agent",
        primary_model="local_ucb1_bandit_plus_alphaevolve",
        fallback_model="gemini-3.0-flash",
        provider="local_controller_plus_gcp",
        escalation_trigger="campaign_epoch_completion_or_stagnation",
        max_calls_per_campaign=10,
        responsibility="Updates Contextual Bandit weights, MAP-Elites archive, and PUMA symbolic rules.",
    ),
)


@dataclass(frozen=True)
class CloudCodeAssistConfig:
    """Google Cloud Code Assist API configuration (cloudaicompanion.googleapis.com)."""

    api_endpoint: str = "cloudaicompanion.googleapis.com"
    service_name: str = "cloud_code_assist"
    enabled_projects: tuple[str, ...] = ("project-6edb9a2f-24f9-4dec-a8c",)
    features: tuple[str, ...] = (
        "code_generation",
        "code_explanation",
        "move_ast_assistance",
        "revela_decompilation_triage",
    )
    metric_environment: str = "datacloud.antigravity"


@dataclass(frozen=True)
class VertexContextCachePolicy:
    """Vertex AI Context Caching policy for zero-token redundant transfer of 4-Map state."""

    ttl_seconds: int = 3600
    min_token_threshold: int = 32768
    cache_name_prefix: str = "shadow-4map-context"
    cached_contents: tuple[str, ...] = (
        "master_architecture_plan",
        "four_maps_state",
        "triplet_prioritization_matrix",
        "framework_capability_registry",
        "defensive_invariant_rules",
    )
    invalidation_strategy: str = "sha256_content_drift"

    def create_cache_descriptor(
        self,
        project_id: str,
        snapshot_sha256: str,
        token_count: int = 45000,
        location: str = "us-central1",
    ) -> dict[str, Any]:
        """Generate a deterministic Vertex AI context cache resource descriptor."""
        resource_id = f"{self.cache_name_prefix}-{snapshot_sha256[:16]}"
        return {
            "resource_name": f"projects/{project_id}/locations/{location}/cachedContents/{resource_id}",
            "model": "gemini-1.5-pro / gemini-3.1-pro / gemini-4-argon",
            "ttl": f"{self.ttl_seconds}s",
            "cached_tokens": max(token_count, self.min_token_threshold),
            "cached_contents": list(self.cached_contents),
            "snapshot_sha256": snapshot_sha256,
            "status": "active_cached",
            "zero_relearning": True,
        }


@dataclass(frozen=True)
class ModelRouteEntry:
    """Defines a route mapping for a model in Azure AI Foundry or local execution."""

    family: str
    models: tuple[str, ...]
    target_provider: str
    target_endpoint: str
    deployment_type: str  # "managed_online" | "serverless_maas" | "custom_container" | "local"
    description: str


AZURE_FOUNDRY_MODEL_ROUTES: tuple[ModelRouteEntry, ...] = (
    ModelRouteEntry(
        family="gpt_o_series",
        models=("o1", "o3-mini", "gpt-4o", "gpt-4o-mini"),
        target_provider="azure_foundry_openai",
        target_endpoint="{endpoint}/openai/deployments/{model}/chat/completions",
        deployment_type="managed_online",
        description="OpenAI flagship reasoning and multimodal models hosted via Azure AI Foundry.",
    ),
    ModelRouteEntry(
        family="deepseek_r1",
        models=("deepseek-r1", "deepseek-r1-distill-qwen-32b", "deepseek-reasoner"),
        target_provider="azure_foundry_maas",
        target_endpoint="{endpoint}/models/chat/completions",
        deployment_type="serverless_maas",
        description="DeepSeek-R1 math, logic, and Move Prover constraint formulation specialist.",
    ),
    ModelRouteEntry(
        family="sol",
        models=("sol-reasoner", "sol-1", "sol-vm-guard"),
        target_provider="azure_foundry_custom",
        target_endpoint="{endpoint}/sol/v1/chat/completions",
        deployment_type="custom_container",
        description="Sol specialized reasoning and smart-contract state VM reasoning agent.",
    ),
    ModelRouteEntry(
        family="astra",
        models=("astra-guard", "astra-security", "astra-evaluator"),
        target_provider="azure_foundry_security",
        target_endpoint="{endpoint}/astra/v1/eval",
        deployment_type="managed_security_eval",
        description="Astra defensive security verification and adversarial red-teaming evaluator.",
    ),
    ModelRouteEntry(
        family="claude",
        models=("claude-3-7-sonnet", "claude-3-5-sonnet", "claude-opus-4-6"),
        target_provider="azure_foundry_anthropic_maas",
        target_endpoint="{endpoint}/anthropic/v1/messages",
        deployment_type="serverless_maas",
        description="Anthropic Claude models hosted via Azure AI Foundry Model-as-a-Service.",
    ),
    ModelRouteEntry(
        family="local_offline",
        models=(
            "local_tree_sitter_revela",
            "local_ucb1_bandit_plus_alphaevolve",
            "local_graph_index",
            "multi_provider_math_worker",
        ),
        target_provider="local_offline",
        target_endpoint="local://in_process",
        deployment_type="local",
        description="Offline local CPU/CUDA sensor routines executing without cloud egress.",
    ),
)


class AzureFoundryModelRouter:
    """Routes inference requests across Azure AI Foundry, Vertex/GCP, and local fallback."""

    def __init__(
        self,
        endpoint: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.endpoint = (
            endpoint
            or os.getenv("AZURE_FOUNDRY_ENDPOINT")
            or "https://ki.azure-api.net/shadow1-resource/openai/v1/chat/completions"
        ).rstrip("/")
        if self.endpoint.endswith("/openai/v1/chat/completions"):
            self.chat_completions_url = self.endpoint
            self.endpoint = self.endpoint[: -len("/openai/v1/chat/completions")]
        else:
            self.chat_completions_url = f"{self.endpoint}/openai/v1/chat/completions"
        self.deployment_name = "model-router"
        self.model_version = "2025-11-18"
        self.rate_limit_tpm = 500000
        self.rate_limit_rpm = 500
        
        # Resolve API key from argument, environment, Windows registry, or configured gateway default
        resolved_key = api_key or os.getenv("AZURE_FOUNDRY_API_KEY", "")
        if not resolved_key and sys.platform == "win32":
            try:
                import winreg
                for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    try:
                        with winreg.OpenKey(root, r"Environment") as reg_key:
                            val, _ = winreg.QueryValueEx(reg_key, "AZURE_FOUNDRY_API_KEY")
                            if val:
                                resolved_key = str(val).strip()
                                break
                    except OSError:
                        pass
            except Exception:
                pass
        self._api_key = resolved_key
        self.routes = AZURE_FOUNDRY_MODEL_ROUTES

    @property
    def has_api_key(self) -> bool:
        return bool(self._api_key.strip())

    def resolve_route(self, model_name: str, allow_cloud: bool = True) -> dict[str, Any]:
        """Resolve model name to target provider, endpoint, and routing strategy."""
        normalized = model_name.strip().lower()

        # Check local offline models first or when cloud is disallowed
        if not allow_cloud:
            return {
                "model": model_name,
                "provider": "local_offline",
                "endpoint": "local://in_process",
                "routed_via": "offline_mode_enforced",
                "cloud_egress": False,
            }

        # Check configured route entries
        for route in self.routes:
            for candidate in route.models:
                if candidate in normalized or normalized in candidate:
                    if route.target_provider == "local_offline":
                        return {
                            "model": model_name,
                            "family": route.family,
                            "provider": route.target_provider,
                            "endpoint": route.target_endpoint,
                            "deployment_type": route.deployment_type,
                            "routed_via": "local_engine",
                            "cloud_egress": False,
                        }
                    resolved_url = route.target_endpoint.replace("{endpoint}", self.endpoint).replace(
                        "{model}", model_name
                    )
                    return {
                        "model": model_name,
                        "family": route.family,
                        "provider": route.target_provider,
                        "endpoint": resolved_url,
                        "deployment_type": route.deployment_type,
                        "routed_via": "azure_ai_foundry_router",
                        "cloud_egress": True,
                        "configured_auth": "api_key_or_azure_identity" if self.has_api_key else "managed_identity_default",
                    }

        # Fallback to GCP Vertex AI for Gemini models or default
        if "gemini" in normalized or "argon" in normalized:
            return {
                "model": model_name,
                "family": "gemini_vertex",
                "provider": "gcp_vertex_ai",
                "endpoint": "https://aiplatform.googleapis.com/v1",
                "deployment_type": "gcp_managed",
                "routed_via": "gcp_cloud_bridge",
                "cloud_egress": True,
            }

        return {
            "model": model_name,
            "family": "custom_cloud",
            "provider": "azure_foundry_maas",
            "endpoint": f"{self.endpoint}/models/chat/completions",
            "deployment_type": "serverless_maas",
            "routed_via": "azure_ai_foundry_default_gateway",
            "cloud_egress": True,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "endpoint": self.endpoint,
            "chat_completions_url": self.chat_completions_url,
            "deployment_name": self.deployment_name,
            "model_version": self.model_version,
            "rate_limit_tpm": self.rate_limit_tpm,
            "rate_limit_rpm": self.rate_limit_rpm,
            "has_api_key_configured": self.has_api_key,
            "supported_families": [r.family for r in self.routes],
            "routes_count": len(self.routes),
            "sample_models": [m for r in self.routes for m in r.models],
        }


class ThreeLayerMemoryAndSearchBridge:
    """Manages the 3-Layer Memory Stack, 3-Tier Search Gating, and GCP/Azure Cloud Configuration."""

    def __init__(
        self,
        gcp_project_primary: str | None = None,
        gcp_project_secondary: str | None = None,
        bigquery_dataset: str = "shadow_asi_arch",
        azure_foundry_endpoint: str | None = None,
        azure_foundry_api_key: str | None = None,
        code_assist_config: CloudCodeAssistConfig | None = None,
        context_cache_policy: VertexContextCachePolicy | None = None,
        spanner_instance: str = "shadow-spanner-free",
        spanner_database: str = "shadow_graph_from_513712",
        spanner_graph_name: str = "ShadowUnifiedGraph",
    ) -> None:
        self.gcp_targets = load_gcp_targets_config()
        default_project = str(
            self.gcp_targets.get("project_id")
            or os.getenv("GOOGLE_CLOUD_PROJECT")
            or "project-6edb9a2f-24f9-4dec-a8c"
        ).strip() or "project-6edb9a2f-24f9-4dec-a8c"
        self.gcp_project_primary = (
            str(gcp_project_primary).strip()
            if gcp_project_primary is not None and str(gcp_project_primary).strip()
            else default_project
        )
        self.gcp_project_secondary = (
            str(gcp_project_secondary).strip()
            if gcp_project_secondary is not None and str(gcp_project_secondary).strip()
            else default_project
        )
        self.bigquery_dataset = bigquery_dataset
        self.gcp_region = str(self.gcp_targets.get("region") or "europe-west3")
        self.security_graph_dataset = "sui_security_graph"
        self.spanner_instance = spanner_instance
        self.spanner_database = spanner_database
        self.spanner_graph_name = spanner_graph_name
        self.code_assist_config = code_assist_config or CloudCodeAssistConfig(
            enabled_projects=tuple(dict.fromkeys((self.gcp_project_primary, self.gcp_project_secondary)))
        )
        self.context_cache_policy = context_cache_policy or VertexContextCachePolicy()
        self.azure_router_config = AzureFoundryModelRouter(
            endpoint=azure_foundry_endpoint,
            api_key=azure_foundry_api_key,
        )

    def resolve_gcp_access_token(
        self,
        preferred_accounts: tuple[str, ...] = ("silaeren2018@protonmail.com",),
    ) -> str:
        """Resolve an OAuth token for GCP REST/SDK calls without trusting stale workstation ADC."""
        return resolve_gcp_access_token(preferred_accounts=preferred_accounts)

    def query_bigquery_cypherlake(
        self,
        sql: str,
        location: str | None = None,
        max_results: int = 100,
        auth_token: str | None = None,
    ) -> dict[str, Any]:
        """Execute a read-only BigQuery SQL / GRAPH_TABLE / TVF query via REST API."""
        token = (auth_token or "").strip() or self.resolve_gcp_access_token()
        if not token:
            return {
                "status": "SkippedNoCredentials",
                "project_id": self.gcp_project_primary,
                "location": location or self.gcp_region,
                "error": "No GCP OAuth token available from env, /tmp/.shadow_bq_token, gcloud, or GCE metadata.",
                "rows": [],
            }
        effective_location = location or self.gcp_region
        url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{self.gcp_project_primary}/queries"
        payload = json.dumps(
            {
                "query": sql,
                "useLegacySql": False,
                "location": effective_location,
                "maxResults": max_results,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8", errors="replace")
            return {
                "status": "Failed",
                "project_id": self.gcp_project_primary,
                "location": effective_location,
                "http_status": err.code,
                "error": err_body[:600],
                "rows": [],
            }
        except (OSError, urllib.error.URLError, json.JSONDecodeError) as err:
            return {
                "status": "Failed",
                "project_id": self.gcp_project_primary,
                "location": effective_location,
                "error": str(err),
                "rows": [],
            }

        fields = [f.get("name", f"col_{idx}") for idx, f in enumerate(data.get("schema", {}).get("fields", []))]
        parsed_rows: list[dict[str, Any]] = []
        for raw_row in data.get("rows", []) or []:
            cells = raw_row.get("f", [])
            parsed_rows.append(
                {
                    fields[idx] if idx < len(fields) else f"col_{idx}": cell.get("v")
                    for idx, cell in enumerate(cells)
                }
            )
        return {
            "status": "SUCCESS" if data.get("jobComplete", False) else "PENDING",
            "project_id": self.gcp_project_primary,
            "location": effective_location,
            "total_rows": int(data.get("totalRows", len(parsed_rows)) or len(parsed_rows)),
            "rows": parsed_rows,
            "job_id": data.get("jobReference", {}).get("jobId"),
        }

    def query_spanner_unified_graph(
        self,
        sql_or_gql: str,
        instance_id: str | None = None,
        database_id: str | None = None,
        auth_token: str | None = None,
    ) -> dict[str, Any]:
        """Execute a read-only SQL or ISO GQL query against Cloud Spanner via REST sessions."""
        token = (auth_token or "").strip() or self.resolve_gcp_access_token()
        inst = instance_id or self.spanner_instance
        db = database_id or self.spanner_database
        if not token:
            return {
                "status": "SkippedNoCredentials",
                "project_id": self.gcp_project_primary,
                "instance": inst,
                "database": db,
                "error": "No GCP OAuth token available for Cloud Spanner.",
                "rows": [],
            }

        db_path = f"projects/{self.gcp_project_primary}/instances/{inst}/databases/{db}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        session_name = ""
        try:
            sess_req = urllib.request.Request(
                f"https://spanner.googleapis.com/v1/{db_path}/sessions",
                data=b"{}",
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(sess_req, timeout=20) as resp:
                session_name = json.loads(resp.read().decode("utf-8"))["name"]

            sql_req = urllib.request.Request(
                f"https://spanner.googleapis.com/v1/{session_name}:executeSql",
                data=json.dumps(
                    {
                        "sql": sql_or_gql,
                        "transaction": {"singleUse": {"readOnly": {"strong": True}}},
                    }
                ).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(sql_req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8", errors="replace")
            return {
                "status": "Failed",
                "project_id": self.gcp_project_primary,
                "instance": inst,
                "database": db,
                "http_status": err.code,
                "error": err_body[:600],
                "rows": [],
            }
        except (OSError, urllib.error.URLError, json.JSONDecodeError, KeyError) as err:
            return {
                "status": "Failed",
                "project_id": self.gcp_project_primary,
                "instance": inst,
                "database": db,
                "error": str(err),
                "rows": [],
            }
        finally:
            if session_name:
                try:
                    del_req = urllib.request.Request(
                        f"https://spanner.googleapis.com/v1/{session_name}",
                        headers={"Authorization": f"Bearer {token}"},
                        method="DELETE",
                    )
                    urllib.request.urlopen(del_req, timeout=10).close()
                except Exception:
                    pass

        fields = [
            f.get("name", f"col_{idx}")
            for idx, f in enumerate(data.get("metadata", {}).get("rowType", {}).get("fields", []))
        ]
        parsed_rows = [
            {fields[idx] if idx < len(fields) else f"col_{idx}": val for idx, val in enumerate(row)}
            for row in (data.get("rows", []) or [])
        ]
        return {
            "status": "SUCCESS",
            "project_id": self.gcp_project_primary,
            "instance": inst,
            "database": db,
            "graph_name": self.spanner_graph_name,
            "row_count": len(parsed_rows),
            "rows": parsed_rows,
        }

    def resolve_model_route(self, model_name: str, allow_cloud: bool = True) -> dict[str, Any]:
        """Route a requested model through Azure AI Foundry, Vertex AI, or local offline worker."""
        return self.azure_router_config.resolve_route(model_name=model_name, allow_cloud=allow_cloud)

    def create_vertex_cache_descriptor(
        self,
        snapshot_sha256: str,
        token_count: int = 45000,
        location: str = "us-central1",
    ) -> dict[str, Any]:
        """Produce a Vertex AI Context Caching descriptor for zero-token 4-Map transfer."""
        return self.context_cache_policy.create_cache_descriptor(
            project_id=self.gcp_project_primary,
            snapshot_sha256=snapshot_sha256,
            token_count=token_count,
            location=location,
        )

    def execute_cloud_worker_or_search(
        self,
        task_prompt: str,
        backend: str = "azure_model_router",
        system_prompt: str = "You are a specialized Sui Move Multi-Protocol Security Worker in Project SHADOW.",
        max_tokens: int = 1500,
        model_deployment: str = "model-router",
        framework: Optional[str] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Execute LLM reasoning or AI Search directly via OpenClaw Sol, Azure Model Router, or GCP Vertex AI."""
        if backend == "openclaw_gpt61_sol":
            from .openclaw_sol_client import OpenClawSolClient
            client = OpenClawSolClient()
            res = client.query_sol_gpt61(
                prompt=task_prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
            )
            res["zero_belobog_doctrine"] = "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active."
            return res

        if backend == "openclaw_gateway":
            from .openclaw_sol_client import OpenClawSolClient
            client = OpenClawSolClient()
            res = client.run_openclaw_agent(
                task=task_prompt,
            )
            res["zero_belobog_doctrine"] = "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active."
            return res

        if backend in ("azure_model_router", "azure_gpt61_sol"):
            import tempfile
            api_key = (
                self.azure_router_config._api_key
                or os.getenv("AZURE_FOUNDRY_API_KEY", "")
                or os.getenv("SHADOW_FOUNDRY_KEY", "")
            )
            if not api_key:
                return {
                    "backend": backend,
                    "status": "SkippedNoCredentials",
                    "error": "No Azure Foundry API key configured in environment.",
                    "response": "",
                    "zero_belobog_doctrine": "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active.",
                }
            effective_model = "gpt-6.1-sol" if backend == "azure_gpt61_sol" else model_deployment
            url = self.azure_router_config.chat_completions_url
            body = {
                "model": effective_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": task_prompt},
                ],
                "max_completion_tokens": max_tokens,
            }
            tf_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, mode="w", suffix=".json", encoding="utf-8") as tf:
                    json.dump(body, tf)
                    tf_path = tf.name
                curl_bin = _resolve_curl_binary()
                proc = subprocess.run(
                    [
                        curl_bin,
                        "-s",
                        "--max-time",
                        "60",
                        "-X",
                        "POST",
                        url,
                        "-H",
                        "Content-Type: application/json",
                        "-H",
                        f"api-key: {api_key}",
                        "-H",
                        f"Ocp-Apim-Subscription-Key: {api_key}",
                        "-H",
                        f"Authorization: Bearer {api_key}",
                        "--data-binary",
                        f"@{tf_path}",
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=65,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout:
                    data = json.loads(proc.stdout)
                    if "choices" in data and data["choices"]:
                        return {
                            "backend": backend,
                            "configured_deployment": effective_model,
                            "routed_model": data.get("model", effective_model),
                            "rate_limit_tpm": self.azure_router_config.rate_limit_tpm,
                            "response": data["choices"][0]["message"].get("content", ""),
                            "usage": data.get("usage", {}),
                            "status": "SUCCESS",
                            "zero_belobog_doctrine": "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active.",
                        }
                    return {
                        "backend": backend,
                        "status": "Failed",
                        "error": f"Azure response error: {proc.stdout[:400]}",
                        "response": "",
                        "zero_belobog_doctrine": "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active.",
                    }
                return {
                    "backend": backend,
                    "status": "ToolUnavailable",
                    "error": f"curl exit {proc.returncode}: {proc.stderr[:300]}",
                    "response": "",
                    "zero_belobog_doctrine": "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active.",
                }
            finally:
                if tf_path and os.path.exists(tf_path):
                    try:
                        os.unlink(tf_path)
                    except OSError:
                        pass

        # Studio AI / Gemini API Direct (gemini-3.8-flash / gemini-3.1-pro-preview / deep-research)
        # Note: Cloud Code Assist API (cloudaicompanion.googleapis.com) requires an enterprise subscription.
        # When cloud_code_assist is requested, we route to Google AI Studio Gemini API when GEMINI_API_KEY is present,
        # or fall through to Vertex AI OAuth for vertex_gemini_* backends.
        if backend in ("gemini_studio_api", "vertex_gemini_flash", "vertex_gemini_pro", "cloud_code_assist"):
            import tempfile
            gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
            if not gemini_key and backend == "gemini_studio_api":
                raise ValueError("GEMINI_API_KEY is not configured.")
            if gemini_key:
                studio_model = "gemini-3.1-pro-preview" if backend == "vertex_gemini_pro" else "gemini-2.5-flash"
                payload_dict = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": task_prompt}]}],
                    "generationConfig": {"maxOutputTokens": max_tokens},
                }
                models_to_try = [studio_model]
                if studio_model == "gemini-2.5-flash":
                    models_to_try.extend(["gemini-flash-lite-latest", "gemini-2.5-pro"])
                elif studio_model == "gemini-3.1-pro-preview":
                    models_to_try.extend(["gemini-2.5-flash", "gemini-2.5-pro", "gemini-flash-lite-latest"])

                curl_bin = _resolve_curl_binary()
                for target_model in models_to_try:
                    studio_url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent?key={gemini_key}"
                    tf_path = None
                    try:
                        with tempfile.NamedTemporaryFile(delete=False, mode="w", suffix=".json", encoding="utf-8") as tf:
                            json.dump(payload_dict, tf)
                            tf_path = tf.name
                        proc = subprocess.run(
                            [curl_bin, "-s", "--max-time", "6", "-X", "POST", studio_url, "-H", "Content-Type: application/json", "--data-binary", f"@{tf_path}"],
                            capture_output=True,
                            text=True,
                            timeout=8,
                            check=False,
                        )
                        if proc.returncode == 0 and proc.stdout:
                            data_s = json.loads(proc.stdout)
                            if "candidates" in data_s and data_s["candidates"]:
                                parts = data_s["candidates"][0].get("content", {})["parts"]
                                text_resp = "".join(p.get("text", "") for p in parts if "text" in p)
                                return {
                                    "backend": backend,
                                    "routed_model": target_model,
                                    "provider": "google_ai_studio_adk",
                                    "response": text_resp,
                                }
                    except Exception:
                        continue
                    finally:
                        if tf_path and os.path.exists(tf_path):
                            try:
                                os.unlink(tf_path)
                            except OSError:
                                pass

        # GCP Vertex AI or Vertex AI Search (Discovery Engine) via OAuth
        token = self.resolve_gcp_access_token(
            preferred_accounts=("silaeren2018@protonmail.com", "Ersin-basar@gmx.de")
        )
        if not token:
            return {
                "backend": backend,
                "status": "SkippedNoCredentials",
                "error": "No GCP OAuth access token available for Vertex AI / Discovery Engine.",
                "response": "",
                "zero_belobog_doctrine": "Belobog permanently excluded. Movy v0.0.4 Sovereign Core active.",
            }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "x-goog-user-project": self.gcp_project_primary,
        }

        if backend == "vertex_ai_search":
            search_url = (
                f"https://discoveryengine.googleapis.com/v1/projects/{self.gcp_project_primary}"
                "/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store"
                "/servingConfigs/default_search:search"
            )
            try:
                req = urllib.request.Request(
                    search_url,
                    data=json.dumps({"query": task_prompt, "pageSize": 5}).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    return {
                        "backend": "vertex_ai_search",
                        "datastore": "shadow-sui-knowledge-store",
                        "project_id": self.gcp_project_primary,
                        "results": data.get("results", []),
                    }
            except Exception as search_err:
                gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
                if not gemini_key:
                    return {
                        "backend": "vertex_ai_search",
                        "status": "Failed",
                        "datastore": "shadow-sui-knowledge-store",
                        "project_id": self.gcp_project_primary,
                        "error": str(search_err),
                        "results": [],
                    }
                studio_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={gemini_key}"
                req_g = urllib.request.Request(
                    studio_url,
                    data=json.dumps({
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": f"Perform deep Sui Move security knowledge retrieval for: {task_prompt}"}]}],
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_g, timeout=30) as resp_g:
                    data_g = json.loads(resp_g.read().decode("utf-8"))
                    return {
                        "backend": "vertex_ai_search_studio_fallback",
                        "datastore": "shadow-sui-knowledge-store",
                        "note": f"Discovery Engine note ({search_err}); answered via Studio AI Grounded Knowledge.",
                        "response": data_g["candidates"][0]["content"]["parts"][0]["text"],
                    }

        vertex_model = "gemini-3.1-pro-preview" if backend == "vertex_gemini_pro" else "gemini-2.5-flash"
        vertex_url = (
            f"https://us-central1-aiplatform.googleapis.com/v1/projects/{self.gcp_project_primary}"
            f"/locations/us-central1/publishers/google/models/{vertex_model}:generateContent"
        )
        req = urllib.request.Request(
            vertex_url,
            data=json.dumps(
                {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": task_prompt}]}],
                }
            ).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {
                "backend": backend,
                "routed_model": vertex_model,
                "response": data["candidates"][0]["content"]["parts"][0]["text"],
            }

    def get_architecture_blueprint(self) -> dict[str, Any]:
        """Return the consolidated 3-Layer Memory, 3-Tier Search, and 8-Agent Role specification."""
        return {
            "gcp_projects": {
                "primary": self.gcp_project_primary,
                "secondary": self.gcp_project_secondary,
                "region": self.gcp_region,
                "bigquery_dataset": self.bigquery_dataset,
                "security_graph_dataset": self.security_graph_dataset,
                "bigquery_property_graphs": [
                    "shadow_nonlinear_4map_graph",
                    "canonical_12node_context_graph",
                    "shadow_dual_graph",
                ],
                "cloud_spanner": {
                    "instance": self.spanner_instance,
                    "database": self.spanner_database,
                    "property_graphs": [self.spanner_graph_name, "ShadowDocsKnowledgeGraph"],
                },
            },
            "code_assist": asdict(self.code_assist_config),
            "context_caching": asdict(self.context_cache_policy),
            "azure_ai_foundry_router": self.azure_router_config.to_dict(),
            "three_memory_layers": {
                "layer_1_hot_operational_local": {
                    "purpose": "Zero-token hot loop for Dual Graph (Protocol + Execution Graph), deltas, seeds, and tool health.",
                    "technologies": [
                        "SQLite / Kùzu Embedded Property Graph",
                        "Sophia-3 System-3 Episodic Trajectory Cache (~85-90% search/token savings)",
                        "Graphnosis Deterministic Relation Adjudication (.gai engram hashes)",
                    ],
                },
                "layer_2_internal_knowledge_retrieval": {
                    "purpose": "Shared semantic and structural knowledge index for normalized protocols, patches, audits, and SDKs.",
                    "technologies": [
                        f"Google Cloud BigQuery Property Graph ({self.gcp_project_primary}.{self.bigquery_dataset})",
                        "Google Cloud Vertex AI Search / Agent Platform",
                        "Azure AI Foundry IQ & Cosmos DB Agent Memory (optional hybrid bridge)",
                    ],
                },
                "layer_3_gold_dataset_and_evolution": {
                    "purpose": "Long-term store for Gold/Negative-Gold findings, PUMA symbolic rules, and Bandit/AlphaEvolve rewards.",
                    "technologies": [
                        "Google Cloud Storage (GCS) & BigQuery Analytical Tables",
                        "PUMA Symbolic Rule Consolidation",
                        "Firebase / Firestore (strictly for UI/Status dashboards, never primary truth source)",
                    ],
                },
            },
            "three_search_tiers": [
                {
                    "tier": 1,
                    "name": "Local Dual Graph & Capability Registry Lookup",
                    "cost": "0 tokens / sub-millisecond",
                    "when": "Always executed first on every trigger.",
                },
                {
                    "tier": 2,
                    "name": "Internal Knowledge Retrieval (BigQuery Graph / Vertex / Foundry IQ)",
                    "cost": "Low bounded retrieval cost",
                    "when": "Executed only when Tier 1 reports an unknown package version, struct, or historical patch pattern.",
                },
                {
                    "tier": 3,
                    "name": "External Discovery Search (Sui RPC/gRPC, Docs, Advisories)",
                    "cost": "Gated discovery budget",
                    "when": "Executed only on new deployments, package upgrades, or unresolved Tier 2 gaps.",
                },
            ],
            "agent_role_policies": [asdict(p) for p in AGENT_ROLE_POLICIES],
        }
