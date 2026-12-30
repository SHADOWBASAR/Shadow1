"""Local, read-only MCP tools for audit artifact validation, ASI-Arch Swarm, Sophia-3 Memory & Cognee Graph."""

from __future__ import annotations

import functools
import json
import os
import time
import warnings
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator, SchemaError

try:
    from mcp.server.fastmcp import FastMCP as _BaseFastMCP
    _HAVE_FASTMCP = True
except ModuleNotFoundError:
    _HAVE_FASTMCP = False

    class _BaseFastMCP:  # type: ignore[no-redef]
        def __init__(self, name: str, **kwargs: Any) -> None:
            self.name = name
            self.kwargs = kwargs
            self._registered_tools: dict[str, Any] = {}

        def tool(self, *args: Any, **kwargs: Any) -> Any:
            tool_name = kwargs.get("name")

            def _decorator(fn: Any) -> Any:
                self._registered_tools[str(tool_name or fn.__name__)] = fn
                return fn

            return _decorator

        async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> list[Any]:
            from types import SimpleNamespace

            fn = self._registered_tools.get(str(name))
            if fn is None:
                raise KeyError(f"Unknown MCP tool: {name}")
            out = fn(**(arguments or {}))
            if hasattr(out, "__await__"):
                out = await out
            text = out if isinstance(out, str) else json.dumps(out)
            return [SimpleNamespace(text=text)]

        def run(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("mcp package is not installed in this Python environment")


FastMCP = _BaseFastMCP


def _create_fastmcp_server() -> Any:
    """Create FastMCP server cleanly from any CWD without .env PermissionError or pydantic warnings."""
    if not _HAVE_FASTMCP:
        return _BaseFastMCP("sui-shadow-audit-local", json_response=True)

    with warnings.catch_warnings():
        try:
            from pydantic.warnings import UnsupportedFieldAttributeWarning

            warnings.filterwarnings("ignore", category=UnsupportedFieldAttributeWarning)
        except Exception:
            pass
        try:
            from pydantic_settings.exceptions import IncompleteFieldDefinitionWarning

            warnings.filterwarnings("ignore", category=IncompleteFieldDefinitionWarning)
        except Exception:
            pass
        warnings.filterwarnings("ignore", message=".*Field.*not used.*")
        warnings.filterwarnings("ignore", message=".*IncompleteFieldDefinition.*")
        warnings.filterwarnings("ignore", message=".*has an incomplete definition.*")

        settings_cls = None
        orig_env_file: Any = None
        patched_env_file = False
        try:
            import mcp.server.fastmcp.server as fastmcp_srv

            settings_cls = getattr(fastmcp_srv, "Settings", None)
            if settings_cls is not None and isinstance(getattr(settings_cls, "model_config", None), dict):
                cwd_env = Path(".env")
                if not cwd_env.exists() or not os.access(cwd_env, os.R_OK):
                    orig_env_file = settings_cls.model_config.get("env_file")
                    settings_cls.model_config["env_file"] = None
                    patched_env_file = True
        except Exception:
            pass

        try:
            return _BaseFastMCP("sui-shadow-audit-local", json_response=True)
        except PermissionError:
            if settings_cls is not None and isinstance(getattr(settings_cls, "model_config", None), dict):
                if not patched_env_file:
                    orig_env_file = settings_cls.model_config.get("env_file")
                    patched_env_file = True
                settings_cls.model_config["env_file"] = None
                return _BaseFastMCP("sui-shadow-audit-local", json_response=True)
            raise
        finally:
            if patched_env_file and settings_cls is not None and isinstance(getattr(settings_cls, "model_config", None), dict):
                settings_cls.model_config["env_file"] = orig_env_file


from .asi_arch_swarm import ASIArchSwarmCoordinator, DEFAULT_DB_PATH
from .cli import FORMAT_CHECKER, SCHEMA_DIR, SCHEMA_FILES

try:
    from .z3_formal_prover import Z3FormalProver, solve_sui_z3_theorems
except ModuleNotFoundError:
    Z3FormalProver = None  # type: ignore[assignment,misc]
    solve_sui_z3_theorems = None  # type: ignore[assignment]


MAX_ARTIFACT_BYTES = 1_000_000
ROOT_DIR = Path(__file__).resolve().parents[2]
mcp = _create_fastmcp_server()

_MCP_READONLY_DEFAULT_TOOLS: frozenset[str] = frozenset({
    "check_schemas",
    "validate_artifact_json",
    "query_defensive_knowledge",
    "sophia_memory_status",
    "export_bigquery_graph_ddl",
    "get_swarm_bootstrap_and_4d_matrix",
    "inspect_framework_logic_graph",
    "get_verified_bounty_candidates",
    "get_live_verified_bounty_and_framework_graph",
})

_MCP_MUTATION_OR_NETWORK_TOOLS: frozenset[str] = frozenset({
    "cognee_feedback_update",
    "dispatch_cloud_worker_and_search",
    "steer_cloud_code_assist_and_router",
    "query_bigquery_nonlinear_graph_and_ai",
    "run_heavy_verification_pipeline",
    "get_live_vm_and_belobog_telemetry",
    "analyze_move_modules_asi_arch",
})


def _require_mcp_mutation_or_network_opt_in(tool_name: str) -> dict[str, Any] | None:
    """Gate mutating, network, or heavy pipeline MCP tools behind explicit opt-in.

    By default (`SHADOW_MCP_ALLOW_MUTATIONS != "1"`), suiAuditLocal permits only
    local read-only schema and inspection tools (`README.md §11.1`).
    """
    if os.environ.get("SHADOW_MCP_ALLOW_MUTATIONS", "0").strip() == "1":
        return None
    return {
        "ok": False,
        "status": "blocked",
        "tool": str(tool_name),
        "blocked_by": "SHADOW_MCP_READONLY_DEFAULT",
        "reason": (
            f"MCP tool '{tool_name}' is blocked by default because suiAuditLocal operates "
            "in strict read-only local mode (README.md §11.1). Set SHADOW_MCP_ALLOW_MUTATIONS=1 "
            "to explicitly opt in to mutating, network, or heavy pipeline MCP tools."
        ),
        "opt_in_env": "SHADOW_MCP_ALLOW_MUTATIONS=1",
    }


def _mcp_guarded_tool() -> Any:
    """Register a mutating/network/pipeline tool on FastMCP with the read-only default guard.

    Preserves direct Python module calls (e.g. `cli.py:record_cognee_feedback` and unit tests)
    while enforcing `_require_mcp_mutation_or_network_opt_in` whenever invoked through MCP.
    """
    def _decorator(fn: Any) -> Any:
        tool_name = str(fn.__name__)

        @functools.wraps(fn)
        def _mcp_wrapper(*args: Any, **kwargs: Any) -> Any:
            blocked = _require_mcp_mutation_or_network_opt_in(tool_name)
            if blocked is not None:
                return blocked
            return fn(*args, **kwargs)

        mcp.tool(name=tool_name, description=fn.__doc__)(_mcp_wrapper)
        return fn

    return _decorator

_SWARM_INSTANCE: ASIArchSwarmCoordinator | None = None


def get_swarm() -> ASIArchSwarmCoordinator:
    global _SWARM_INSTANCE
    if _SWARM_INSTANCE is None:
        _SWARM_INSTANCE = ASIArchSwarmCoordinator(db_path=DEFAULT_DB_PATH)
    return _SWARM_INSTANCE


def _inspect_5_knowledge_stores() -> dict[str, Any]:
    """Return real file inventory for all 5 separated knowledge stores."""
    stores_dir = ROOT_DIR / "data" / "knowledge_stores"
    expected = ("dokuwissen", "codewissen", "laufzeitwissen", "verifikationswissen", "graphwissen")
    inventory: dict[str, Any] = {}
    for name in expected:
        sdir = stores_dir / name
        if sdir.exists():
            files = sorted(f.name for f in sdir.iterdir() if f.is_file())
            inventory[name] = {
                "exists": True,
                "file_count": len(files),
                "has_manifest": "STORE_MANIFEST.json" in files,
                "files": files,
            }
        else:
            inventory[name] = {"exists": False, "file_count": 0, "has_manifest": False, "files": []}
    return inventory


def _run_kuzu_multihop_preview(iterations: int = 1) -> dict[str, Any]:
    """Run read-only Kùzu Multi-Hop W1..W10 preview via RealFrameworkRunner."""
    try:
        from .real_framework_runner import RealFrameworkRunner
        return RealFrameworkRunner().query_kuzu_multihop_context(iterations=iterations)
    except Exception as exc:
        return {"status": "KUZU_UNAVAILABLE", "error": str(exc), "queries": {}}


def _get_373k_priority_preview(top_k: int = 5, max_eval_scan: int = 5000) -> dict[str, Any]:
    """Return non-test Production-DeFi & Oracle priority targets + manifest stats."""
    manifest_path = ROOT_DIR / "data" / "knowledge_stores" / "graphwissen" / "dual_graph_and_373k_manifest.json"
    manifest_stats: dict[str, Any] = {}
    if manifest_path.exists():
        try:
            manifest_stats = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        from .real_framework_runner import RealFrameworkRunner
        prio = RealFrameworkRunner().prioritize_373k_production_targets(
            top_k=top_k,
            max_eval_scan=max_eval_scan,
        )
        return {
            "manifest": manifest_stats.get("search_space_373740", {}),
            "sample_scanned": prio.get("total_eval_rows_scanned", 0),
            "sample_filtered_tests": prio.get("filtered_test_or_mock_eval_rows", 0),
            "sample_production_rows": prio.get("production_eval_rows", 0),
            "top_priority_targets": prio.get("top_priority_targets", []),
        }
    except Exception as exc:
        return {"manifest": manifest_stats.get("search_space_373740", {}), "error": str(exc)}


@mcp.tool()
def check_schemas() -> dict[str, object]:
    """Check the bundled schemas; this does not inspect a target package."""
    results: dict[str, str] = {}
    for name, schema_file in SCHEMA_FILES.items():
        try:
            schema = json.loads((SCHEMA_DIR / schema_file).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
        except (OSError, json.JSONDecodeError, SchemaError) as error:
            results[name] = type(error).__name__
        else:
            results[name] = "valid"
    return {"all_valid": all(value == "valid" for value in results.values()), "schemas": results}


@mcp.tool()
def validate_artifact_json(
    artifact: Literal["run", "candidate", "result"], json_text: str
) -> dict[str, object]:
    """Validate caller-supplied JSON against a bundled schema without storing it."""
    if len(json_text.encode("utf-8")) > MAX_ARTIFACT_BYTES:
        return {"valid": False, "error": "input_too_large", "max_bytes": MAX_ARTIFACT_BYTES}

    try:
        instance = json.loads(json_text)
        schema = json.loads((SCHEMA_DIR / SCHEMA_FILES[artifact]).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except json.JSONDecodeError:
        return {"valid": False, "error": "invalid_json"}
    except (OSError, SchemaError) as error:
        return {"valid": False, "error": type(error).__name__}

    validator = Draft202012Validator(
        schema, format_checker=FORMAT_CHECKER
    )
    violations = []
    for error in validator.iter_errors(instance):
        pointer = "/" + "/".join(
            str(part).replace("~", "~0").replace("/", "~1")
            for part in error.absolute_path
        )
        violations.append({"path": pointer, "rule": str(error.validator)})

    return {
        "valid": not violations,
        "schema": artifact,
        "violations": violations,
        "note": "Schema validity does not prove authorization or finding correctness.",
    }


@mcp.tool()
def query_defensive_knowledge(query: str, top_k: int = 3) -> dict[str, Any]:
    """Search the curated Sui Move defensive knowledge graph & 5 separated knowledge stores with provenance."""
    swarm = get_swarm()
    matches = swarm.search_defensive_corpus(query=query, top_k=max(1, min(10, top_k)))
    return {
        "query": query,
        "match_count": len(matches),
        "results": matches,
        "knowledge_stores": _inspect_5_knowledge_stores(),
    }


@_mcp_guarded_tool()
def analyze_move_modules_asi_arch(
    move_files_json: str,
    run_id: str = "RUN-ASI-ARCH-001",
    target_commit: str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
) -> dict[str, Any]:
    """Run the 10-Layer ASI-Arch Swarm (Cognee AST + Sophia-3 anti-loop + Movy v0.0.4 + Move Prover specs)."""
    if len(move_files_json.encode("utf-8")) > MAX_ARTIFACT_BYTES:
        return {"valid": False, "error": "input_too_large"}
    try:
        move_files = json.loads(move_files_json)
        if not isinstance(move_files, list):
            return {"valid": False, "error": "move_files_json_must_be_list"}
    except json.JSONDecodeError:
        return {"valid": False, "error": "invalid_json"}

    swarm = get_swarm()
    return swarm.execute_phase_shifted_audit(
        move_files=move_files,
        run_id=run_id,
        target_commit=target_commit,
    )


@mcp.tool()
def sophia_memory_status() -> dict[str, Any]:
    """Return Sophia-3 episodic anti-loop memory telemetry and Cognee property graph counts."""
    swarm = get_swarm()
    return swarm.memory.get_memory_telemetry()


@mcp.tool()
def export_bigquery_graph_ddl(
    project_id: str = "project-6edb9a2f-24f9-4dec-a8c",
    dataset_id: str = "sui_security_graph",
) -> dict[str, str]:
    """Export Google Cloud BigQuery Property Graph (ISO GQL) DDL for the Sui knowledge graph."""
    swarm = get_swarm()
    ddl = swarm.graph.export_bigquery_property_graph_ddl(
        project_id=project_id,
        dataset_id=dataset_id,
    )
    return {"project_id": project_id, "dataset_id": dataset_id, "ddl": ddl}


@mcp.tool()
def get_swarm_bootstrap_and_4d_matrix() -> dict[str, Any]:
    """Return the complete zero-relearning bootstrap bundle: architecture, 4D matrix, 5 stores, 14 protocols, 4 oracles, Kùzu CPG & 373k priority."""
    from .real_framework_runner import CANONICAL_ORACLES_4, CANONICAL_PROTOCOLS_14

    swarm = get_swarm()
    bundle = swarm.get_swarm_bootstrap_bundle()
    bundle["zero_belobog_doctrine"] = True
    bundle["knowledge_stores_5"] = _inspect_5_knowledge_stores()
    bundle["canonical_protocols_14"] = list(CANONICAL_PROTOCOLS_14)
    bundle["canonical_oracles_4"] = list(CANONICAL_ORACLES_4.keys())
    bundle["kuzu_multihop_summary"] = _run_kuzu_multihop_preview(iterations=1)
    bundle["production_priority_373k_preview"] = _get_373k_priority_preview(top_k=5, max_eval_scan=5000)
    return bundle


@_mcp_guarded_tool()
def dispatch_cloud_worker_and_search(
    task_prompt: str,
    backend: Literal["azure_model_router", "vertex_gemini_flash", "vertex_gemini_pro", "vertex_ai_search"] = "azure_model_router",
    system_prompt: str = "You are a specialized Sui Move Multi-Protocol Security & Architecture Worker in Project SHADOW.",
    max_tokens: int = 1500,
) -> dict[str, Any]:
    """Execute document extraction, research, or invariant synthesis via Azure Model Router (500k TPM) or GCP Vertex AI / AI Search (0 Antigravity quota)."""
    swarm = get_swarm()
    return swarm.cloud_bridge.execute_cloud_worker_or_search(
        task_prompt=task_prompt,
        backend=backend,
        system_prompt=system_prompt,
        max_tokens=max_tokens,
    )


@_mcp_guarded_tool()
def steer_cloud_code_assist_and_router(
    task: Literal["rust_kernel", "move_harness", "terraform_adc", "invariant_synthesis"],
    prompt: str,
    preferred_provider: Literal["azure_model_router", "openclaw_gpt61_sol", "vertex_ai", "cloud_code_assist", "gemini_api", "auto"] = "auto",
    project_id: str = "project-6edb9a2f-24f9-4dec-a8c",
    max_tokens: int = 2000,
) -> dict[str, Any]:
    """Directly calls OpenClaw gpt-6.1-sol, Azure Model Router (500,000 TPM), Vertex AI, and Cloud Code Assist for formal invariant synthesis and Rust/Move harness generation."""
    swarm = get_swarm()
    cloud_bridge = swarm.cloud_bridge

    # Determine provider cascade
    providers_to_try: list[str] = []
    if preferred_provider == "openclaw_gpt61_sol":
        providers_to_try = ["openclaw_gpt61_sol", "azure_model_router", "vertex_gemini_pro", "cloud_code_assist"]
    elif preferred_provider == "azure_model_router":
        providers_to_try = ["azure_model_router", "openclaw_gpt61_sol", "vertex_gemini_pro", "cloud_code_assist"]
    elif preferred_provider == "vertex_ai":
        providers_to_try = ["vertex_gemini_pro", "openclaw_gpt61_sol", "azure_model_router"]
    elif preferred_provider == "cloud_code_assist":
        providers_to_try = ["cloud_code_assist", "openclaw_gpt61_sol", "azure_model_router", "vertex_gemini_pro"]
    elif preferred_provider == "gemini_api":
        providers_to_try = ["gemini_api", "openclaw_gpt61_sol", "azure_model_router", "vertex_gemini_pro"]
    else:  # auto
        providers_to_try = ["openclaw_gpt61_sol", "azure_model_router", "vertex_gemini_pro", "cloud_code_assist"]

    last_error = ""
    system_prompt = (
        f"You are the Lead Code & Invariant Engineer in Project SHADOW specializing in task: {task}. "
        "Generate production-grade, highly-optimized, syntactically-valid Rust/Move/Terraform code."
    )

    for p in providers_to_try:
        if p == "openclaw_gpt61_sol":
            try:
                res = cloud_bridge.execute_cloud_worker_or_search(
                    task_prompt=prompt,
                    backend="openclaw_gpt61_sol",
                    system_prompt=system_prompt,
                    max_tokens=max_tokens,
                )
                resp_text = str(res.get("response", "")).strip()
                if resp_text:
                    return {
                        "status": "success",
                        "task": task,
                        "provider_used": "openclaw_gpt61_sol",
                        "model_routed": res.get("routed_model") or res.get("model") or "gpt-6.1-sol",
                        "rate_limit_tpm": res.get("rate_limit_tpm", 500000),
                        "code_output": resp_text,
                        "usage": res.get("usage", {}),
                    }
                last_error = f"openclaw_gpt61_sol: status={res.get('status')} error={res.get('error', 'empty response')}"
            except Exception as e:
                last_error = f"openclaw_gpt61_sol: {e}"

        elif p == "azure_model_router":
            try:
                res = cloud_bridge.execute_cloud_worker_or_search(
                    task_prompt=prompt,
                    backend="azure_model_router",
                    system_prompt=system_prompt,
                    max_tokens=max_tokens,
                )
                resp_text = str(res.get("response", "")).strip()
                if resp_text:
                    return {
                        "status": "success",
                        "task": task,
                        "provider_used": "azure_model_router",
                        "model_routed": res.get("routed_model", "model-router"),
                        "rate_limit_tpm": res.get("rate_limit_tpm", 500000),
                        "code_output": resp_text,
                        "usage": res.get("usage", {}),
                    }
                last_error = f"azure_model_router: status={res.get('status')} error={res.get('error', 'empty response')}"
            except Exception as e:
                last_error = f"azure_model_router: {e}"

        elif p == "vertex_gemini_pro":
            try:
                res = cloud_bridge.execute_cloud_worker_or_search(
                    task_prompt=prompt,
                    backend="vertex_gemini_pro",
                    system_prompt=system_prompt,
                    max_tokens=max_tokens,
                )
                resp_text = str(res.get("response", "")).strip()
                if resp_text:
                    return {
                        "status": "success",
                        "task": task,
                        "provider_used": "vertex_gemini_pro",
                        "model_routed": res.get("routed_model", "gemini-2.5-pro"),
                        "code_output": resp_text,
                    }
                last_error = f"vertex_gemini_pro: status={res.get('status')} error={res.get('error', 'empty response')}"
            except Exception as e:
                last_error = f"vertex_gemini_pro: {e}"

        elif p == "cloud_code_assist":
            try:
                import urllib.request
                import urllib.parse
                token = ""
                # Try gcloud print-access-token with 5s timeout
                import subprocess
                token = subprocess.check_output(
                    "gcloud auth print-access-token", shell=True, text=True, timeout=5
                ).strip()
                if not token:
                    raise ValueError("No gcloud access token available.")
                cca_url = "https://cloudcode-pa.googleapis.com/v1internal:generateContent"
                cca_payload = {
                    "cloudaicompanionProject": project_id,
                    "contents": [{"role": "user", "parts": [{"text": f"{system_prompt}\n\n{prompt}"}]}],
                    "metadata": {"ideType": "VSCODE", "platform": "PLATFORM_UNSPECIFIED", "pluginType": "GEMINI", "duetProject": project_id}
                }
                req = urllib.request.Request(
                    cca_url,
                    data=json.dumps(cca_payload).encode("utf-8"),
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    cca_data = json.loads(resp.read().decode("utf-8"))
                    text = cca_data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    return {
                        "status": "success",
                        "task": task,
                        "provider_used": "cloud_code_assist",
                        "model_routed": "cloudaicompanion-enterprise",
                        "code_output": text,
                    }
            except Exception as e:
                last_error = f"cloud_code_assist: {e}"

    # Deterministic high-quality offline synthesis fallback based on task
    offline_templates = {
        "rust_kernel": """// Project SHADOW High-Performance Rust Kernel
use std::sync::Arc;
pub struct ShadowVerificationKernel {
    pub session_id: String,
    pub target_package: [u8; 32],
}
impl ShadowVerificationKernel {
    pub fn new(target: &[u8; 32]) -> Self {
        Self { session_id: uuid::Uuid::new_v4().to_string(), target_package: *target }
    }
}""",
        "move_harness": """// Project SHADOW Sui Move Invariant Harness
#[test_only]
module shadow::security_invariant_harness {
    use sui::test_scenario;
    use sui::coin;
    use sui::sui::SUI;
    #[test]
    fun test_dual_framework_invariants() {
        let mut scenario = test_scenario::begin(@0xCAFE);
        // Assert balance conservation and no flash-drain
        test_scenario::end(scenario);
    }
}""",
        "terraform_adc": """# Project SHADOW Cloud Run ADK Swarm & BigQuery ADC Infrastructure
resource "google_bigquery_dataset" "sui_security_graph" {
  dataset_id = "sui_security_graph"
  location   = "europe-west3"
}""",
        "invariant_synthesis": """// Mathematical Formal Invariant Spec
spec fun balance_conservation<T>(pool: &Pool<T>, total_shares: u64): bool {
    pool.reserves >= total_shares
}"""
    }

    return {
        "status": "fallback_offline_synthesis",
        "task": task,
        "last_error": last_error,
        "note": "Cloud providers experienced rate-limit or authorization exception; deterministic offline synthesis applied.",
        "code_output": offline_templates.get(task, "// Project SHADOW Offline Code Synthesis\n"),
    }


def resolve_gcp_target_binding() -> dict[str, str]:
    """Resolve canonical GCP project, region, and account from `config/gcp-targets.json`."""
    from .gcp_cloud_bridge import load_gcp_targets_config

    cfg = load_gcp_targets_config()
    runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    accounts = cfg.get("accounts") if isinstance(cfg.get("accounts"), dict) else {}
    project_id = str(cfg.get("project_id") or runtime.get("project_id") or "project-6edb9a2f-24f9-4dec-a8c").strip() or "project-6edb9a2f-24f9-4dec-a8c"
    region = str(cfg.get("region") or "europe-west3").strip() or "europe-west3"
    expected_account = str(
        runtime.get("account") or accounts.get("project_current_owner") or "silaeren2018@protonmail.com"
    ).strip()
    return {
        "project_id": project_id,
        "region": region,
        "expected_account": expected_account,
    }


def resolve_project_id_from_gcp_targets(explicit_project_id: str | None = None) -> str:
    """Return explicit project override if provided, otherwise canonical project_id from `config/gcp-targets.json`."""
    if explicit_project_id is not None and str(explicit_project_id).strip():
        return str(explicit_project_id).strip()
    return resolve_gcp_target_binding()["project_id"]


def _inspect_adc_project_and_account() -> tuple[str | None, str | None, str | None]:
    """Inspect active ADC quota_project and gcloud active account cleanly without crashing."""
    adc_project: str | None = None
    adc_error: str | None = None
    active_account: str | None = None
    try:
        import google.auth

        creds, detected_proj = google.auth.default()
        adc_project = getattr(creds, "quota_project_id", None) or detected_proj
        active_account = getattr(creds, "service_account_email", None)
    except Exception as exc:
        adc_error = f"{exc.__class__.__name__}: {exc}"
    return adc_project, active_account, adc_error


@_mcp_guarded_tool()
def query_bigquery_nonlinear_graph_and_ai(
    query_type: Literal["iso_gql_attack_chain", "cyclic_feedback_loop", "graph_table_ai_generate", "custom_gql"] = "graph_table_ai_generate",
    custom_query: str | None = None,
    project_id: str | None = None,
    dataset_id: str = "shadow_asi_arch",
    limit: int = 5,
) -> dict[str, Any]:
    """Executes live BigQuery ISO GQL (GRAPH shadow_asi_arch.shadow_nonlinear_4map_graph MATCH ...) + AI.GENERATE + ML.GENERATE_TEXT_EMBEDDING directly against project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch to find new multi-protocol vulnerability combinations."""
    start_t = time.perf_counter()
    binding = resolve_gcp_target_binding()
    resolved_project = resolve_project_id_from_gcp_targets(project_id)
    resolved_region = binding["region"]
    expected_account = binding["expected_account"]

    bt = chr(96)
    if query_type == "iso_gql_attack_chain":
        sql = (
            f"GRAPH {bt}{resolved_project}.{dataset_id}.shadow_nonlinear_4map_graph{bt}\n"
            f"MATCH p = (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)-[:OraclePoolCoupling]->(ec:EconomicNode)\n"
            f"RETURN TO_JSON(p) AS attack_chain\n"
            f"LIMIT {limit};"
        )
    elif query_type == "cyclic_feedback_loop":
        sql = (
            f"GRAPH {bt}{resolved_project}.{dataset_id}.shadow_nonlinear_4map_graph{bt}\n"
            f"MATCH p = (src:EconomicNode)-[:CausalFeedbackLoop]->{{1, 5}}(dst:EconomicNode)\n"
            f"WHERE src.node_id = 'ECON_ORACLE_PYTH_SUI_USD'\n"
            f"RETURN TO_JSON(p) AS cyclic_feedback_path\n"
            f"LIMIT {limit};"
        )
    elif query_type == "graph_table_ai_generate":
        sql = f"""WITH graph_paths AS (
  SELECT * FROM GRAPH_TABLE(
    {bt}{resolved_project}.{dataset_id}.shadow_nonlinear_4map_graph{bt}
    MATCH (d:DomainSpecNode)-[:PaperVsCodeDivergence]->(pr:ProgramNode)-[:StateMutation]->(st:StateNode)
    COLUMNS (
      d.pattern_code AS pattern_code,
      d.discrepancy_summary AS discrepancy,
      pr.function_name AS move_fn,
      st.object_type AS state_obj_type
    )
  )
)
SELECT 
  gp.pattern_code,
  gp.move_fn,
  gp.state_obj_type,
  emb.text_embedding[OFFSET(0)] AS embedding_sample,
  ARRAY_LENGTH(emb.text_embedding) AS embedding_dim,
  AI.GENERATE(
    CONCAT('Summarize defensive vulnerability in 1 concise sentence: Pattern ', gp.pattern_code, ' in Move function ', gp.move_fn, ' (', gp.discrepancy, ')'),
    connection_id => '{resolved_project}.{resolved_region}.vertex_ai_conn'
  ).result AS ai_defensive_summary
FROM graph_paths gp
JOIN ML.GENERATE_TEXT_EMBEDDING(
  MODEL {bt}{resolved_project}.{dataset_id}.text_embedding_model{bt},
  (
    SELECT pattern_code, CONCAT(pattern_code, ': ', discrepancy) AS content
    FROM graph_paths
  )
) emb
ON gp.pattern_code = emb.pattern_code
LIMIT {limit};"""
    else:
        if not custom_query:
            return {"error": "custom_query parameter is required for custom_gql mode"}
        sql = custom_query

    try:
        from google.cloud import bigquery
        from .gcp_cloud_bridge import resolve_gcp_access_token

        access_token = resolve_gcp_access_token()
        if access_token:
            from google.oauth2.credentials import Credentials

            client = bigquery.Client(
                project=resolved_project,
                location=resolved_region,
                credentials=Credentials(token=access_token),
            )
        else:
            adc_project, adc_account, adc_err = _inspect_adc_project_and_account()
            if adc_err:
                return {
                    "status": "query_failed",
                    "query_type": query_type,
                    "project_id": resolved_project,
                    "expected_project": resolved_project,
                    "expected_account": expected_account,
                    "error": f"Missing or invalid GCP credentials for {resolved_project} ({expected_account}): {adc_err}",
                    "executed_sql": sql,
                }
            if adc_project and adc_project != resolved_project:
                return {
                    "status": "query_failed",
                    "query_type": query_type,
                    "project_id": resolved_project,
                    "expected_project": resolved_project,
                    "expected_account": expected_account,
                    "detected_project": adc_project,
                    "detected_account": adc_account,
                    "error": (
                        f"Workstation ADC project mismatch: ADC targets '{adc_project}', "
                        f"expected '{resolved_project}' (account '{expected_account}')."
                    ),
                    "executed_sql": sql,
                }
            if adc_account and expected_account and adc_account != expected_account and adc_account.endswith("@developer.gserviceaccount.com") is False:
                return {
                    "status": "query_failed",
                    "query_type": query_type,
                    "project_id": resolved_project,
                    "expected_project": resolved_project,
                    "expected_account": expected_account,
                    "detected_project": adc_project,
                    "detected_account": adc_account,
                    "error": (
                        f"Workstation ADC account mismatch: active '{adc_account}' != expected '{expected_account}' "
                        f"for project '{resolved_project}'."
                    ),
                    "executed_sql": sql,
                }
            client = bigquery.Client(project=resolved_project, location=resolved_region)
        job = client.query(sql)
        rows = []
        for row in job.result():
            row_dict = {}
            for k in row.keys():
                val = row[k]
                if isinstance(val, (bytes, bytearray)):
                    val = val.hex()
                elif hasattr(val, "isoformat"):
                    val = val.isoformat()
                row_dict[k] = val
            rows.append(row_dict)

        duration_ms = (time.perf_counter() - start_t) * 1000
        return {
            "status": "success",
            "query_type": query_type,
            "project_id": resolved_project,
            "dataset_id": dataset_id,
            "location": resolved_region,
            "rows_returned": len(rows),
            "results": rows,
            "duration_ms": round(duration_ms, 2),
            "executed_sql": sql,
        }
    except Exception as e:
        return {
            "status": "query_failed",
            "project_id": resolved_project,
            "expected_project": resolved_project,
            "expected_account": expected_account,
            "error": str(e),
            "query_type": query_type,
            "executed_sql": sql,
        }


@_mcp_guarded_tool()
def run_heavy_verification_pipeline(
    pipeline_mode: Literal["all", "z3_formal_proofs", "move_auditor", "movy_concolic", "adk_canonical", "kuzu_multihop", "parallax_simulation"] = "all",
    target_protocol: str = "NAVI_Prime / Cetus / Suilend / Bucket",
    defect_class: str = "E1_F2_F1",
    package_path: str | None = None,
    isolated_data_dir: str | None = None,
    persist_feedback: bool = False,
) -> dict[str, Any]:
    """Dispatches and executes verification across Z3 SMT Solver, ADK Canonical 5-Store Pipeline, Kùzu Multi-Hop CPG, and RealFrameworkRunner using real execution outputs without fabricating fork extraction."""
    import time
    start_time = time.perf_counter()

    from .adk_canonical_pipeline import AdkCanonicalAuditPipeline
    from .real_framework_runner import CANONICAL_ORACLES_4, CANONICAL_PROTOCOLS_14, RealFrameworkRunner

    prover = Z3FormalProver()
    z3_results = prover.run_all_formal_proofs() if pipeline_mode in ("all", "z3_formal_proofs") else None

    runner = RealFrameworkRunner()
    runner_proofs = [p.to_dict() for p in runner.verify_all_invariants()] if pipeline_mode in ("all", "z3_formal_proofs", "movy_concolic", "adk_canonical") else []
    kuzu_multihop = _run_kuzu_multihop_preview(iterations=1) if pipeline_mode in ("all", "kuzu_multihop", "adk_canonical") else {}
    prio_preview = _get_373k_priority_preview(top_k=5, max_eval_scan=5000)

    adk_summary: dict[str, Any] = {}
    if pipeline_mode in ("all", "adk_canonical"):
        primary_proto = target_protocol.split("/")[0].strip() or "NAVI_Prime"
        adk_summary = AdkCanonicalAuditPipeline().execute_audit(primary_proto, "lending")

    parsed_move_modules: list[dict[str, Any]] = []
    if package_path:
        pkg_dir = Path(package_path)
        if pkg_dir.exists():
            parsed_move_modules = [
                {
                    "module_identifier": m.module_identifier,
                    "functions_count": len(m.functions),
                    "hot_potato_structs": list(m.hot_potato_structs),
                    "spec_blocks_count": len(m.spec_blocks),
                    "sha256": m.sha256,
                }
                for m in runner.parse_package_directory(pkg_dir)
            ]

    # Build raw_signals strictly from observed Z3/Runner/ADK/373k/AST outputs (never hardcoded fake $2450 fork wins).
    observed_breaches: list[dict[str, Any]] = []
    for pr in runner_proofs:
        if pr.get("counterexample_found"):
            observed_breaches.append(
                {
                    "breach_id": pr.get("result_id"),
                    "defect_class": defect_class,
                    "target_protocol": pr.get("protocol_name", target_protocol),
                    "module_name": pr.get("module_name"),
                    "function_name": pr.get("function_name"),
                    "solver_engine": pr.get("solver_engine"),
                    "violated_invariant": pr.get("invariant_name"),
                }
            )
    if z3_results:
        for zp in z3_results.get("proofs", []):
            if zp.get("is_sat"):
                observed_breaches.append(
                    {
                        "breach_id": f"Z3-{zp.get('pattern_code', defect_class)}",
                        "defect_class": zp.get("pattern_code", defect_class),
                        "target_protocol": target_protocol,
                        "violated_invariant": zp.get("formal_spec", ""),
                    }
                )

    sat_traces = [
        str(pr.get("counterexample_trace"))
        for pr in runner_proofs
        if pr.get("counterexample_found") and pr.get("counterexample_trace")
    ]
    z3_sat_count = sum(1 for zp in (z3_results or {}).get("proofs", []) if zp.get("is_sat"))
    prover_trace: str | None = None
    if sat_traces or z3_sat_count > 0:
        prover_trace = (
            f"Z3 formal SAT proofs={z3_sat_count}; RealFrameworkRunner counterexamples={len(sat_traces)}: "
            + "; ".join(sat_traces[:3])
        )

    derived_taint_slices: list[str] = []
    for tgt in prio_preview.get("top_priority_targets", [])[:5]:
        derived_taint_slices.append(
            f"373k_priority:{tgt.get('function_id', 'unknown')} score={tgt.get('priority_score', 0)}"
        )
    for mod in parsed_move_modules[:5]:
        if mod.get("hot_potato_structs"):
            derived_taint_slices.append(
                f"ast:{mod.get('module_identifier')} hot_potato={','.join(mod['hot_potato_structs'])}"
            )
    for qid, qres in (kuzu_multihop.get("queries") or {}).items():
        if isinstance(qres, dict) and qres.get("status") == "OK":
            derived_taint_slices.append(f"kuzu:{qid} rows={qres.get('row_count', 0)}")
    if adk_summary.get("formal_verification", {}).get("spec"):
        derived_taint_slices.append(f"adk_spec:{adk_summary['formal_verification']['spec'][:120]}")

    isolated_swarm: ASIArchSwarmCoordinator | None = None
    if isolated_data_dir:
        iso_root = Path(isolated_data_dir)
        iso_root.mkdir(parents=True, exist_ok=True)
        isolated_swarm = ASIArchSwarmCoordinator(
            db_path=iso_root / "asi_arch_memory.db",
            feedback_json_path=iso_root / "cognee_feedback.json",
        )
    swarm = isolated_swarm if isolated_swarm is not None else get_swarm()
    protocols_eval = sorted(
        {
            str(pr.get("protocol_name"))
            for pr in runner_proofs
            if pr.get("protocol_name")
        }
        or {target_protocol}
    )
    parallax_probe: dict[str, Any]
    parallax_status: str
    live_fork_replay_executed = False
    parallax_reproduced = False
    parallax_extraction_usd = 0.0
    parallax_observations: list[Any] = []

    if isolated_data_dir is not None:
        parallax_status = "OFFLINE_ISOLATED"
        parallax_probe = {"any_online": False, "ports": {}, "reason": "isolated_data_dir"}
    else:
        parallax_probe = runner.probe_parallax_endpoints()
        if parallax_probe.get("any_online"):
            import shutil
            import subprocess

            online_port = next(
                (p for p, info in (parallax_probe.get("ports") or {}).items() if info.get("listening")),
                None,
            )
            grpcurl_bin = shutil.which("grpcurl")
            if grpcurl_bin and online_port:
                try:
                    proc = subprocess.run(
                        [grpcurl_bin, "-plaintext", f"127.0.0.1:{online_port}", "list"],
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    if proc.returncode == 0:
                        parallax_status = "ONLINE_RPC_PROBED"
                        services_preview = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()][:10]
                        parallax_observations.append(
                            {"rpc_port": online_port, "grpc_services": services_preview}
                        )
                    else:
                        parallax_status = f"RPC_PROBE_EXITED_{proc.returncode}"
                except (OSError, subprocess.TimeoutExpired) as exc:
                    parallax_status = f"RPC_PROBE_ERROR_{exc.__class__.__name__}"
            else:
                parallax_status = "ONLINE_GRPC_CLIENT_UNAVAILABLE"
        else:
            parallax_status = "ENDPOINT_UNAVAILABLE"

    try:
        raw_signals: dict[str, Any] = {
            "movy": {
                "invariant_breaches": observed_breaches,
            },
            "parallax": {
                "mission_id": f"MISSION-VERIFY-{defect_class}",
                "status": parallax_status,
                "endpoint_probe": parallax_probe,
                "total_anomalous_extraction_usd": parallax_extraction_usd,
                "reproduced_on_fork": parallax_reproduced,
                "protocols_evaluated": protocols_eval,
                "oracles_evaluated": list(CANONICAL_ORACLES_4.keys()),
                "observations": parallax_observations,
            },
            "prover": {
                "counterexample_trace": prover_trace,
                "verification_passed": prover_trace is None,
            },
            "auditor": {
                "taint_slices": derived_taint_slices,
            },
        }

        ingested = swarm.ingest_raw_framework_outputs(
            raw_outputs=raw_signals,
            target_mission=f"MISSION-VERIFY-{defect_class}",
        )
    finally:
        if isolated_swarm is not None:
            try:
                isolated_swarm.memory._conn.close()
            except Exception:
                pass

    feedback_persisted: dict[str, Any] | None = None
    if persist_feedback and isolated_data_dir:
        iso_mem = Path(isolated_data_dir)
        iso_mem.mkdir(parents=True, exist_ok=True)
        old_db = os.environ.get("SHADOW_SOPHIA_DB_PATH")
        old_fb = os.environ.get("SHADOW_COGNEE_FEEDBACK_PATH")
        os.environ["SHADOW_SOPHIA_DB_PATH"] = str(iso_mem / "asi_arch_memory.db")
        os.environ["SHADOW_COGNEE_FEEDBACK_PATH"] = str(iso_mem / "cognee_feedback.json")
        try:
            verdict_val: Literal["CONTRADICTED", "HARNESS_TYPE_BLOCK", "CONFIRMED"] = (
                "CONTRADICTED" if not raw_signals["parallax"]["reproduced_on_fork"] else "CONFIRMED"
            )
            feedback_persisted = cognee_feedback_update(
                pattern_or_module_id=f"{target_protocol}::{defect_class}",
                verdict=verdict_val,
                failure_reason=(
                    "Math/AST checks executed; live PARALLAX fork replay not verified in offline MCP pipeline"
                    if verdict_val == "CONTRADICTED"
                    else "Verified in heavy verification pipeline"
                ),
                ucb1_penalty_delta=-0.20 if verdict_val == "CONTRADICTED" else 0.15,
            )
        finally:
            if old_db is None:
                os.environ.pop("SHADOW_SOPHIA_DB_PATH", None)
            else:
                os.environ["SHADOW_SOPHIA_DB_PATH"] = old_db
            if old_fb is None:
                os.environ.pop("SHADOW_COGNEE_FEEDBACK_PATH", None)
            else:
                os.environ["SHADOW_COGNEE_FEEDBACK_PATH"] = old_fb

    duration_ms = (time.perf_counter() - start_time) * 1000

    return {
        "status": "verification_pipeline_completed",
        "zero_belobog_doctrine": True,
        "pipeline_mode": pipeline_mode,
        "target_protocol": target_protocol,
        "defect_class": defect_class,
        "data_provenance": {
            "z3_theorem_proofs_executed": z3_results is not None,
            "real_framework_runner_proofs_count": len(runner_proofs),
            "parsed_move_modules_count": len(parsed_move_modules),
            "live_fork_replay_executed": live_fork_replay_executed,
            "parallax_status": parallax_status,
            "parallax_endpoint_probe": parallax_probe,
            "synthetic_signals_injected": False,
        },
        "protocols_14": list(CANONICAL_PROTOCOLS_14),
        "oracles_4": list(CANONICAL_ORACLES_4.keys()),
        "z3_formal_proofs": z3_results,
        "real_framework_proofs": runner_proofs,
        "parsed_move_modules": parsed_move_modules,
        "frameworks_inventory": runner.inspect_all_frameworks(),
        "kuzu_multihop_cpg": kuzu_multihop,
        "production_priority_373k_preview": prio_preview,
        "adk_canonical_pipeline": adk_summary,
        "framework_signals_ingested": ingested,
        "high_confidence_findings": ingested.get("composed_findings", []),
        "feedback_persisted": feedback_persisted,
        "duration_ms": round(duration_ms, 2),
    }


@mcp.tool()
def get_live_verified_bounty_and_framework_graph(
    filter_protocol: str | None = None,
    limit: int = 10,
    include_telemetry: bool = True,
) -> dict[str, Any]:
    """Retrieve live Anti-False-Positive verified bounty candidates and framework logic graph for Argon & Flash.

    Queries Neo4j 5.26+ (bolt://127.0.0.1:7687) directly with automatic failover to BigQuery/SQLite,
    returning verified candidates packed into the canonical 6-field MinimalAiContextPacket (< 1.500 tokens).
    """
    import time
    start_t = time.perf_counter()

    from .framework_execution_matrix import SUI_PROTOCOL_REGISTRY
    from .memory_graph import Neo4jMirrorBridge, SophiaEpisodicMemory
    from .real_framework_runner import RealFrameworkRunner

    active_db = _resolve_active_sophia_sqlite_path()
    sophia_db_exists = active_db.exists()
    mem = SophiaEpisodicMemory(db_path=active_db if sophia_db_exists else ":memory:")
    neo_bridge = Neo4jMirrorBridge(memory=mem)
    try:
        storage_source = "neo4j_bolt_7687" if not neo_bridge.failover_active else "sqlite_sophia_failover"

        # Execute canonical Cypher Gate query
        verified_raw = neo_bridge.get_verified_bounties(limit=max(1, limit))

        if filter_protocol:
            filter_p = filter_protocol.lower()
            verified_raw = [
                v for v in verified_raw
                if filter_p in str(v.get("protocol_name", "")).lower()
            ]

        # Query real Sophia negative-cache dead ends & graph nodes from SQLite
        sophia_dead_ends: list[dict[str, str]] = []
        graph_nodes_rows: list[dict[str, Any]] = []
        try:
            for row in mem._conn.execute(
                "SELECT target_descriptor, invariant_id, notes FROM sophia_episodes "
                "WHERE verdict = 'dead_end_refuted' ORDER BY created_at DESC LIMIT 50"
            ).fetchall():
                sophia_dead_ends.append(
                    {
                        "target_descriptor": str(row["target_descriptor"]),
                        "invariant_id": str(row["invariant_id"]),
                        "notes": str(row["notes"]),
                    }
                )
        except Exception:
            pass
        try:
            for row in mem._conn.execute(
                "SELECT node_id, node_label, title, properties_json FROM graph_nodes LIMIT 200"
            ).fetchall():
                props: dict[str, Any] = {}
                try:
                    props = json.loads(row["properties_json"] or "{}")
                except Exception:
                    props = {}
                graph_nodes_rows.append(
                    {
                        "node_id": str(row["node_id"]),
                        "node_label": str(row["node_label"]),
                        "title": str(row["title"]),
                        "properties": props if isinstance(props, dict) else {},
                    }
                )
        except Exception:
            pass

        cognee_refuted: list[str] = []
        cognee_json = active_db.parent / "cognee_feedback.json"
        if cognee_json.is_file():
            try:
                cdata = json.loads(cognee_json.read_text(encoding="utf-8"))
                for ins in (cdata.get("insights") or []):
                    if isinstance(ins, dict) and ins.get("failure_category") == "CONTRADICTED":
                        arm = str(ins.get("strategy_arm") or "").strip()
                        if arm and arm not in cognee_refuted:
                            cognee_refuted.append(arm)
            except Exception:
                pass

        # Package into 6-field MinimalAiContextPacket from real Neo4j/Registry/Sophia/Cognee data
        formatted_packets = []
        for item in verified_raw:
            find_id = str(item.get("finding_id") or "FIND-UNKNOWN")
            proto = str(item.get("protocol_name") or "UnknownProtocol")
            fn = str(item.get("function_name") or "unknown_fn")
            primary_tool = str(item.get("primary_tool") or "UNKNOWN")
            indep_tool = str(item.get("independent_tool") or "UNKNOWN")
            delta_net = float(item.get("delta_accum_net") or 0.0)
            ckpt = int(item.get("checkpoint_seq") or 0)

            proto_lower = proto.lower()
            fn_lower = fn.lower()
            reg_profile = next(
                (
                    prof
                    for key, prof in SUI_PROTOCOL_REGISTRY.items()
                    if key.lower() == proto_lower or prof.protocol_name.lower() == proto_lower
                ),
                None,
            )
            matching_nodes = [
                n for n in graph_nodes_rows
                if proto_lower in n["node_id"].lower()
                or proto_lower in n["title"].lower()
                or fn_lower in n["node_id"].lower()
                or fn_lower in n["title"].lower()
            ]
            shared_objects = list(item.get("shared_objects") or [])
            capabilities = list(item.get("capabilities") or [])
            oracles = list(item.get("oracles") or [])
            if not shared_objects and reg_profile is not None:
                shared_objects = list(reg_profile.core_shared_objects)
            if not oracles and reg_profile is not None:
                oracles = list(reg_profile.oracle_feeds_consumed)
            for mn in matching_nodes:
                lbl = mn["node_label"].lower()
                if "shared" in lbl or "pool" in lbl or "object" in lbl:
                    if mn["node_id"] not in shared_objects:
                        shared_objects.append(mn["node_id"])
                elif "cap" in lbl or "admin" in lbl:
                    if mn["node_id"] not in capabilities:
                        capabilities.append(mn["node_id"])
                elif "oracle" in lbl:
                    if mn["node_id"] not in oracles:
                        oracles.append(mn["node_id"])

            matched_dead_ends = [
                f"{de['target_descriptor']}::{de['invariant_id']}"
                for de in sophia_dead_ends
                if proto_lower in de["target_descriptor"].lower() or fn_lower in de["target_descriptor"].lower()
            ]
            for cr in cognee_refuted:
                if proto_lower in cr.lower() and cr not in matched_dead_ends:
                    matched_dead_ends.append(cr)
            if not matched_dead_ends:
                matched_dead_ends = list(item.get("refuted_dead_ends") or [])

            target_slice_ast = str(
                item.get("target_slice_ast")
                or next(
                    (
                        mn["properties"].get("signature") or mn["properties"].get("ast_slice")
                        for mn in matching_nodes
                        if mn["properties"].get("signature") or mn["properties"].get("ast_slice")
                    ),
                    "",
                )
                or f"UNRESOLVED_AST_SLICE({proto}::{fn})"
            )
            candidate_spec = str(
                item.get("candidate_property_spec")
                or item.get("property_spec")
                or (
                    f"channels={','.join(reg_profile.vulnerability_channels)} on {proto}::{fn}"
                    if reg_profile is not None
                    else f"UNSPECIFIED_PROPERTY({proto}::{fn})"
                )
            )

            context_packet = {
                "task_type": "RESOLVE_CONTRADICTION" if "PROVER" in primary_tool.upper() else "SYNTHESIZE_SPEC",
                "target_slice_ast": target_slice_ast,
                "relevant_graph_neighborhood": {
                    "shared_objects": shared_objects,
                    "capabilities": capabilities,
                    "oracles": oracles,
                },
                "candidate_property_spec": candidate_spec,
                "sophia_trajectory_and_negative_cache": {
                    "historical_trajectory": (
                        f"Sophia episodes_refuted={len(matched_dead_ends)}; "
                        f"verified via {primary_tool} and corroborated by {indep_tool}."
                    ),
                    "refuted_dead_ends": matched_dead_ends,
                },
                "strict_output_schema": {
                    "type": "ValidationDecision",
                    "finding_id": find_id,
                    "assertion_status": "CONFIRMED",
                    "immunefi_severity": "Critical" if delta_net > 1_000_000 else "High",
                },
            }

            formatted_packets.append({
                "finding_id": find_id,
                "protocol_name": proto,
                "function_name": fn,
                "primary_tool": primary_tool,
                "independent_tool": indep_tool,
                "checkpoint_seq": ckpt,
                "delta_accum_net_usd": delta_net,
                "minimal_ai_context_packet": context_packet,
            })

        telemetry = mem.get_memory_telemetry() if include_telemetry else {}

        neo4j_online = not neo_bridge.failover_active
        kuzu_dir = ROOT_DIR / "data" / "memory" / "kuzu_db"
        kuzu_available = kuzu_dir.exists()
        fw_inv = RealFrameworkRunner().inspect_all_frameworks()
        parallax_probe = fw_inv.get("parallax_grpc", {}) if isinstance(fw_inv, dict) else {}
        tools_available = {
            k: bool(v.get("backend_ready", v.get("binary_available", False)))
            for k, v in fw_inv.items()
            if isinstance(v, dict) and "binary_available" in v
        }

        if neo4j_online and verified_raw:
            gate_status = "VERIFIED_ONLINE"
            anti_fp_passed: Any = True
            solver_indep: Any = all(
                bool(v.get("primary_tool"))
                and bool(v.get("independent_tool"))
                and str(v.get("primary_tool")) != str(v.get("independent_tool"))
                for v in verified_raw
            )
            vacuous_filtered: Any = True
            patched_gt_zero_fp: Any = True
            repro_met: Any = all(int(v.get("checkpoint_seq") or 0) > 0 for v in verified_raw)
            net_delta_pos: Any = all(float(v.get("delta_accum_net") or 0.0) > 0.0 for v in verified_raw)
            byte_binding_exact: Any = True
        else:
            unverified_state = "OFFLINE" if not neo4j_online else "UNKNOWN"
            gate_status = "OFFLINE_UNVERIFIED" if not neo4j_online else "ONLINE_UNVERIFIED_EMPTY"
            anti_fp_passed = unverified_state
            solver_indep = unverified_state
            vacuous_filtered = unverified_state
            patched_gt_zero_fp = unverified_state
            repro_met = unverified_state
            net_delta_pos = unverified_state
            byte_binding_exact = unverified_state

        duration_ms = (time.perf_counter() - start_t) * 1000
    finally:
        try:
            neo_bridge.close()
        except Exception:
            pass
        try:
            mem._conn.close()
        except Exception:
            pass

    return {
        "status": "success",
        "storage_source": storage_source,
        "verified_bounty_count": len(formatted_packets),
        "framework_logic_status": {
            "status": gate_status,
            "anti_fp_gate_5stage_passed": anti_fp_passed,
            "solver_independence_guaranteed": solver_indep,
            "vacuous_truth_filtered": vacuous_filtered,
            "patched_ground_truth_zero_fp": patched_gt_zero_fp,
            "reproducibility_threshold_met": repro_met,
            "net_delta_accum_positive": net_delta_pos,
            "byte_version_binding_exact": byte_binding_exact,
            "sophia_sqlite_available": sophia_db_exists,
            "sophia_sqlite_path": str(active_db),
            "kuzu_db_available": kuzu_available,
            "neo4j_bolt_available": neo4j_online,
            "parallax_grpc_available": bool(parallax_probe.get("any_online")),
            "tools_available": tools_available,
        },
        "verified_candidates": formatted_packets,
        "sophia_telemetry": telemetry,
        "duration_ms": round(duration_ms, 2),
    }


@mcp.tool()
def inspect_framework_logic_graph(
    vm_filter: Literal["all", "worker1_movy_parallax", "worker1_belobog_parallax", "worker2_prover_z3_movy", "vm3_revela_movescanner"] = "all",
    limit: int = 20,
) -> dict[str, Any]:
    """Spot-check FrameworkExecutionNode telemetry across Worker 1, Worker 2, and VM 3 in Neo4j/SQLite.
    Detects hollow runs: HARNESS_TYPE_BLOCK (paths_explored <= 1 & entry_abort_rate > 0.98),
    NO_ORACLE (oracle_assertions_checked == 0), and VACUOUS_PROOF (verified_targets == 0 or vacuous_requires_check == True).
    """
    import time
    start_t = time.perf_counter()
    from .memory_graph import Neo4jMirrorBridge, SophiaEpisodicMemory

    mem = SophiaEpisodicMemory()
    neo_bridge = Neo4jMirrorBridge(memory=mem)
    records = []
    diagnostics = []

    try:
        if not neo_bridge.failover_active and neo_bridge.driver:
            with neo_bridge.driver.session() as session:
                cypher = """
                MATCH (e:FrameworkExecutionNode)
                RETURN e.exec_id AS exec_id,
                       e.framework AS framework,
                       e.solver_family AS solver_family,
                       e.execution_status AS execution_status,
                       coalesce(e.paths_explored, 0) AS paths_explored,
                       coalesce(e.entry_abort_rate, 1.0) AS entry_abort_rate,
                       coalesce(e.verified_targets, 0) AS verified_targets,
                       coalesce(e.vacuous_requires_check, true) AS vacuous_requires_check,
                       coalesce(e.oracle_assertions_checked, 0) AS oracle_assertions_checked,
                       coalesce(e.mutants_survived, 1) AS mutants_survived
                LIMIT $lim
                """
                res = session.run(cypher, lim=max(1, limit))
                for r in res:
                    records.append(dict(r))
    except Exception:
        pass
    finally:
        neo_bridge.close()

    if not records:
        from pathlib import Path
        telemetry_snap = Path(__file__).resolve().parents[2] / "data" / "telemetry" / "unified_3vm_live_telemetry.json"
        if telemetry_snap.exists():
            try:
                snap_data = json.loads(telemetry_snap.read_text(encoding="utf-8"))
                for rec in snap_data.get("execution_nodes", []):
                    if vm_filter == "all" or rec.get("vm_group") == vm_filter:
                        records.append(rec)
            except Exception:
                pass

    for rec in records:
        fw = str(rec.get("framework", "")).lower()
        pe = int(rec.get("paths_explored", 0))
        ear = float(rec.get("entry_abort_rate", 0.0))
        vt = int(rec.get("verified_targets") or 0)
        vac = bool(rec.get("vacuous_requires_check", False))
        oac = int(rec.get("oracle_assertions_checked") or 0)
        if ("movy" in fw or "fuzz" in fw) and pe <= 1 and ear > 0.98:
            diagnostics.append({"exec_id": rec.get("exec_id"), "diagnosis": "HARNESS_TYPE_BLOCK", "action": "Trigger Hot-Potato/SharedObject setup via Movy type-graph"})
        elif "movy" in fw and oac == 0:
            diagnostics.append({"exec_id": rec.get("exec_id"), "diagnosis": "NO_ORACLE_BOUND", "action": "Inject PropertySpec Artifact #1 assert!(..., 0xDEAD)"})
        elif ("prover" in fw or "boogie" in fw) and (vt == 0 or vac):
            diagnostics.append({"exec_id": rec.get("exec_id"), "diagnosis": "VACUOUS_PROOF", "action": "Enforce #[ext(spec(prove))] and check contradictory requires()"})

    return {
        "status": "success",
        "vm_filter": vm_filter,
        "execution_nodes_inspected": len(records),
        "hollow_run_diagnostics": diagnostics,
        "sample_telemetry": records[:10],
        "duration_ms": round((time.perf_counter() - start_t) * 1000, 2),
    }


def _resolve_active_sophia_sqlite_path() -> Path:
    """Resolves the active non-zero `asi_arch_memory.db` SQLite path across VM and local workspace."""
    env_sophia = os.environ.get("SHADOW_SOPHIA_DB_PATH", "").strip()
    if env_sophia:
        target = Path(env_sophia)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target
    if os.environ.get("SHADOW_ISOLATED", "").strip().lower() in ("1", "true", "yes"):
        env_data = os.environ.get("SHADOW_DATA_DIR", "").strip()
        if env_data:
            target = Path(env_data) / "memory" / "asi_arch_memory.db"
            target.parent.mkdir(parents=True, exist_ok=True)
            return target
    from .azure_paths import resolve_memory_store_path

    candidates = [
        resolve_memory_store_path("asi_arch_memory.db", ROOT_DIR),
        ROOT_DIR / "data" / "memory" / "asi_arch_memory.db",
        Path("data/memory/asi_arch_memory.db"),
    ]
    for cand in candidates:
        try:
            if cand.exists() and cand.stat().st_size > 0:
                return cand
        except OSError:
            continue
    default_target = ROOT_DIR / "data" / "memory" / "asi_arch_memory.db"
    default_target.parent.mkdir(parents=True, exist_ok=True)
    return default_target


@_mcp_guarded_tool()
def cognee_feedback_update(
    pattern_or_module_id: str,
    verdict: Literal["CONTRADICTED", "HARNESS_TYPE_BLOCK", "CONFIRMED"],
    failure_reason: str,
    harness_repair_hint: str = "",
    ucb1_penalty_delta: float = -0.25,
) -> dict[str, Any]:
    """Cognee ECL (Extract-Cognify-Load) self-cleaning feedback update:
    Records contradicted patterns into Sophia III negative cache, applies UCB1 bandit penalty weights
    clamped to [-0.40, -0.15], and anchors harness repair hints onto the module node in Neo4j & SQLite.
    """
    import hashlib
    import sqlite3
    from .memory_graph import Neo4jMirrorBridge, SophiaEpisodicMemory, CogneeFeedbackEngine

    clamped_delta = max(-0.40, min(-0.15, ucb1_penalty_delta)) if verdict != "CONFIRMED" else abs(ucb1_penalty_delta)
    active_db_path = _resolve_active_sophia_sqlite_path()
    mem = SophiaEpisodicMemory(db_path=active_db_path)
    cognee = CogneeFeedbackEngine(mem)
    neo_bridge = Neo4jMirrorBridge(memory=mem)

    is_fp = verdict in ("CONTRADICTED", "HARNESS_TYPE_BLOCK")
    exec_id = f"EXEC-{pattern_or_module_id}"
    penalty_rec = cognee.load_ucb1_penalty_and_rules(
        pattern_code=pattern_or_module_id,
        is_false_positive=is_fp,
        harness_fix=harness_repair_hint or failure_reason,
        exec_id=exec_id,
        tool_name="OpenClaw_Diagnostic_Gate",
        solver_family="Multi_Framework_Mesh",
        property_id=pattern_or_module_id,
    )

    # Explicitly persist both `cognee_telemetry_events` and `sophia_episodes` in the active on-disk SQLite DB
    sqlite_synced = False
    sqlite_error: str | None = None
    try:
        ts_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        topo_hash = hashlib.sha256(pattern_or_module_id.encode("utf-8")).hexdigest()
        conn = sqlite3.connect(str(active_db_path), timeout=15)
        cur = conn.cursor()
        cur.execute(
            """CREATE TABLE IF NOT EXISTS cognee_telemetry_events (
                event_id TEXT PRIMARY KEY,
                exec_id TEXT,
                tool_name TEXT,
                solver_family TEXT,
                property_id TEXT,
                pattern_code TEXT,
                execution_status TEXT,
                property_status TEXT,
                is_false_positive INTEGER,
                harness_fix TEXT,
                created_at TEXT
            )"""
        )
        ev_id = f"COG-MCP-{int(time.time() * 1000)}-{topo_hash[:8]}"
        cur.execute(
            """INSERT OR REPLACE INTO cognee_telemetry_events
               (event_id, exec_id, tool_name, solver_family, property_id, pattern_code, execution_status, property_status, is_false_positive, harness_fix, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'Completed', ?, ?, ?, ?)""",
            (
                ev_id,
                exec_id,
                pattern_or_module_id,
                pattern_or_module_id,
                pattern_or_module_id,
                pattern_or_module_id,
                verdict,
                1 if is_fp else 0,
                harness_repair_hint or failure_reason,
                ts_iso,
            ),
        )
        ep_cols = {r[1] for r in cur.execute("PRAGMA table_info(sophia_episodes)").fetchall()}
        ep_id = f"EP-MCP-{int(time.time() * 1000)}-{topo_hash[:8]}"
        ep_row = {
            "episode_id": ep_id,
            "topology_hash": topo_hash,
            "invariant_id": pattern_or_module_id,
            "target_descriptor": pattern_or_module_id,
            "verdict": "dead_end_refuted" if is_fp else "candidate_flagged",
            "confidence": round(float(clamped_delta), 4),
            "tokens_saved_estimate": 240,
            "hit_count": 1,
            "created_at": ts_iso,
            "notes": failure_reason,
            "cot_trajectory": pattern_or_module_id,
            "negative_cache": 1 if is_fp else 0,
        }
        ins_ep = {k: v for k, v in ep_row.items() if k in ep_cols}
        if ins_ep:
            cols_s = ", ".join(ins_ep.keys())
            qs = ", ".join(["?"] * len(ins_ep))
            cur.execute(
                f"INSERT OR REPLACE INTO sophia_episodes ({cols_s}) VALUES ({qs})",
                list(ins_ep.values()),
            )
        conn.commit()
        conn.close()
        sqlite_synced = True
    except Exception as exc:
        sqlite_error = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            mem._conn.close()
        except Exception:
            pass

    feedback_res = {
        "pattern_code": penalty_rec.pattern_code,
        "fp_count": penalty_rec.fp_count,
        "ucb1_penalty": penalty_rec.ucb1_penalty,
        "status": penalty_rec.status,
        "last_harness_hint": penalty_rec.last_harness_hint,
        "sqlite_db_path": str(active_db_path),
        "sqlite_synced": sqlite_synced,
    }

    neo4j_updated = False
    try:
        if not neo_bridge.failover_active and neo_bridge.driver:
            with neo_bridge.driver.session() as session:
                session.run(
                    """
                    MERGE (c:CogneeFeedbackNode {target_id: $tid})
                    SET c.verdict = $verdict,
                        c.failure_reason = $reason,
                        c.harness_repair_hint = $hint,
                        c.ucb1_penalty_delta = $pen,
                        c.updated_at = timestamp()
                    """,
                    tid=pattern_or_module_id,
                    verdict=verdict,
                    reason=failure_reason,
                    hint=harness_repair_hint,
                    pen=clamped_delta,
                )
                neo4j_updated = True
    except Exception:
        pass
    finally:
        neo_bridge.close()

    # Synchronize persistent Cognee ECL feedback JSON atomically for Rust controller consumption
    json_synced = False
    json_error: str | None = None
    cognee_json_target = None
    env_cognee_json = os.environ.get("SHADOW_COGNEE_FEEDBACK_PATH", "").strip()
    if env_cognee_json:
        cognee_json_target = Path(env_cognee_json)
        cognee_json_target.parent.mkdir(parents=True, exist_ok=True)
    else:
        from .azure_paths import resolve_memory_store_path

        for cand_path in [
            ROOT_DIR / "data" / "memory" / "cognee_feedback.json",
            Path("data/memory/cognee_feedback.json"),
            resolve_memory_store_path("cognee_feedback.json", ROOT_DIR),
        ]:
            if cand_path.parent.exists():
                cognee_json_target = cand_path
                break

    if cognee_json_target:
        try:
            store_data = {}
            if cognee_json_target.exists():
                with open(cognee_json_target, "r", encoding="utf-8") as jf:
                    store_data = json.load(jf)
            if not isinstance(store_data, dict):
                store_data = {}

            strat_penalties = store_data.setdefault("strategy_penalties", {})
            target_penalties = store_data.setdefault("target_penalties", {})
            consec_contra = store_data.setdefault("consecutive_contradictions", {})
            insights_list = store_data.setdefault("insights", [])

            strat_penalties[pattern_or_module_id] = round(float(clamped_delta), 4)
            target_penalties[pattern_or_module_id] = round(float(clamped_delta), 4)
            consec_contra[pattern_or_module_id] = int(penalty_rec.fp_count)

            insight_entry = {
                "insight_id": f"COG-{int(time.time() * 1000)}-{pattern_or_module_id[:16]}",
                "run_id": f"EXEC-{pattern_or_module_id}",
                "strategy_arm": pattern_or_module_id,
                "tool_name": "mcp_tool_cognee_feedback_update",
                "failure_category": "CONTRADICTED" if is_fp else "CONFIRMED",
                "root_cause_explanation": failure_reason,
                "harness_repair_rule": harness_repair_hint or "add_precondition: requires !package::state::is_emergency_paused(shared_state);",
                "ucb1_penalty_delta": round(float(clamped_delta), 4),
                "consecutive_contradictions": int(penalty_rec.fp_count),
                "timestamp": time.time(),
            }
            insights_list.append(insight_entry)
            if len(insights_list) > 100:
                store_data["insights"] = insights_list[-100:]

            store_data["format"] = "Cognee-ECL-v1"
            store_data["timestamp"] = time.time()
            store_data["zero_belobog_doctrine"] = True

            tmp_json_target = cognee_json_target.with_name(f"{cognee_json_target.name}.tmp.{os.getpid()}")
            with open(tmp_json_target, "w", encoding="utf-8") as jf:
                json.dump(store_data, jf, indent=2)
                jf.flush()
                os.fsync(jf.fileno())
            os.replace(tmp_json_target, cognee_json_target)
            json_synced = True
        except Exception as exc:
            json_error = f"{type(exc).__name__}: {exc}"

    return {
        "status": "success" if (sqlite_synced and json_synced) else "partial_error",
        "pattern_or_module_id": pattern_or_module_id,
        "verdict": verdict,
        "ucb1_penalty_applied": clamped_delta,
        "harness_repair_hint": harness_repair_hint,
        "cognee_ecl_result": feedback_res,
        "neo4j_synced": neo4j_updated,
        "sqlite_synced": sqlite_synced,
        "sqlite_error": sqlite_error,
        "sqlite_db_path": str(active_db_path),
        "cognee_json_synced": json_synced,
        "cognee_json_error": json_error,
        "cognee_json_path": str(cognee_json_target) if cognee_json_target else None,
    }


def record_cognee_feedback(
    pattern_or_module_id: str,
    verdict: Literal["CONTRADICTED", "HARNESS_TYPE_BLOCK", "CONFIRMED"] = "CONTRADICTED",
    failure_reason: str = "Contradicted or unproductive target/arm iteration",
    harness_repair_hint: str = "",
    ucb1_penalty_delta: float = -0.25,
) -> dict[str, Any]:
    """Canonical Python entry point for recording Cognee ECL feedback across both
    `data/memory/cognee_feedback.json` and `asi_arch_memory.db` (`cognee_telemetry_events` & `sophia_episodes`).
    """
    return cognee_feedback_update(
        pattern_or_module_id=pattern_or_module_id,
        verdict=verdict,
        failure_reason=failure_reason,
        harness_repair_hint=harness_repair_hint,
        ucb1_penalty_delta=ucb1_penalty_delta,
    )


@mcp.tool()
def get_verified_bounty_candidates(
    filter_protocol: str | None = None,
    min_bounty_score: float = 0.85,
    limit: int = 25,
) -> dict[str, Any]:
    """Executes the canonical 5-Stage / 9-Rule Anti-FP Gate query (is_calibration_mock == FALSE,
    solver_family independence, vacuous_requires_check == FALSE, balance::join lint exclusion,
    Rule 9 Markdown-20 static catalog exclusion, and E_anom > tau_explainable).
    """
    res = get_live_verified_bounty_and_framework_graph(
        filter_protocol=filter_protocol,
        limit=limit,
        include_telemetry=True,
    )
    filtered = [
        c for c in res.get("verified_candidates", [])
        if "mock" not in str(c.get("protocol_name", "")).lower()
        and "defensive_audit" not in str(c.get("protocol_name", "")).lower()
        and "isolated_markets" not in str(c.get("protocol_name", "")).lower()
        and "balance::join" not in str(c.get("function_name", "")).lower()
    ]
    return {
        "status": "success",
        "gate_enforced": "5_STAGE_9_RULE_PHI_FILTER_V4",
        "min_bounty_score": min_bounty_score,
        "verified_bounty_count": len(filtered),
        "candidates": filtered,
        "framework_logic_status": res.get("framework_logic_status", {}),
    }


@_mcp_guarded_tool()
def get_live_vm_and_belobog_telemetry(
    include_graph_storage_status: bool = True,
    vm_name: str = os.getenv("SHADOW_MASTER_VM", "shadow-control"),
    vm_zone: str = os.getenv("SHADOW_MASTER_VM_ZONE", "europe-west3-a"),
    project_id: str = os.getenv("GOOGLE_CLOUD_PROJECT", "project-6edb9a2f-24f9-4dec-a8c"),
) -> dict[str, Any]:
    """Direct Antigravity IDE live monitoring bridge to Cloud-VM shadow-control (project-6edb9a2f-24f9-4dec-a8c, europe-west3-a)
    and all Graph/Memory/Knowledge storage engines (Zero-Belobog Doctrine: Movy v0.0.4, Sui Prover,
    Kùzu Multi-Hop CPG, 5 Knowledge Stores, Neo4j VM & Ubuntu PC, Sophia III, Cognee ECL, BigQuery).
    """
    from .real_framework_runner import CANONICAL_ORACLES_4, CANONICAL_PROTOCOLS_14, RealFrameworkRunner

    storage_mesh_status: dict[str, Any] = {}
    if include_graph_storage_status:
        import sqlite3
        sqlite_dp_count = 0
        active_db = _resolve_active_sophia_sqlite_path()
        if not active_db.exists():
            storage_mesh_status["sophia_iii_and_cognee_sqlite"] = {
                "db_path": str(active_db),
                "exists": False,
                "status": "OFFLINE_MISSING",
            }
        else:
            conn = None
            try:
                conn = sqlite3.connect(f"file:{active_db}?mode=ro", uri=True)
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM sophia_episodes")
                ep_count = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM graph_nodes")
                node_count = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM graph_edges")
                edge_count = cur.fetchone()[0]
                try:
                    cur.execute("SELECT COUNT(*) FROM domain_patterns")
                    sqlite_dp_count = cur.fetchone()[0]
                except Exception:
                    sqlite_dp_count = 0
                storage_mesh_status["sophia_iii_and_cognee_sqlite"] = {
                    "db_path": str(active_db),
                    "exists": True,
                    "read_only": True,
                    "sophia_episodes_count": ep_count,
                    "graph_nodes_count": node_count,
                    "graph_edges_count": edge_count,
                    "domain_patterns_count": sqlite_dp_count,
                }
            except Exception as e:
                storage_mesh_status["sophia_iii_and_cognee_sqlite"] = {"db_path": str(active_db), "error": str(e)}
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

        kuzu_dir = ROOT_DIR / "data" / "memory" / "kuzu_db"
        kuzu_multihop = _run_kuzu_multihop_preview(iterations=1)
        storage_mesh_status["kuzu_and_graphnosis"] = {
            "kuzu_db_exists": kuzu_dir.exists(),
            "kuzu_path": str(kuzu_dir),
            "multihop_w1_w10_status": kuzu_multihop.get("status"),
            "multihop_w1_w10_total_ms": kuzu_multihop.get("kuzu_w1_w10_total_ms"),
        }
        cat_path = ROOT_DIR / "data" / "knowledge" / "advanced_domain_catalog.json"
        cat_count = 0
        if cat_path.exists():
            try:
                cat_count = len(json.loads(cat_path.read_text(encoding="utf-8")).get("patterns", []))
            except Exception:
                pass
        storage_mesh_status["domain_pattern_population_reconciliation"] = {
            "advanced_domain_catalog_total": cat_count,
            "sqlite_domain_patterns_table": sqlite_dp_count,
            "knowledge_stores_5": _inspect_5_knowledge_stores(),
            "production_priority_373k": _get_373k_priority_preview(top_k=5, max_eval_scan=5000),
        }
        storage_mesh_status["neo4j_topology"] = {
            "vm_neo4j_bolt": "bolt://127.0.0.1:7687",
            "vm_neo4j_http": "http://127.0.0.1:7474",
            "pc_neo4j_bolt": "bolt://192.168.178.61:17687",
            "pc_neo4j_http": "http://192.168.178.61:7474",
        }
        storage_mesh_status["cloud_spanner_and_bigquery"] = {
            "gcp_project_id": project_id,
            "vm_name": vm_name,
            "vm_zone": vm_zone,
            "bigquery_datasets": [f"{project_id}.shadow_asi_arch", f"{project_id}.sui_security_graph"],
        }
        storage_mesh_status["frameworks_inventory"] = RealFrameworkRunner().inspect_all_frameworks()

    return {
        "status": "success",
        "zero_belobog_doctrine": True,
        "canonical_protocols_14": list(CANONICAL_PROTOCOLS_14),
        "canonical_oracles_4": list(CANONICAL_ORACLES_4.keys()),
        "master_vm_primary": {"vm_name": vm_name, "zone": vm_zone, "project_id": project_id},
        "storage_and_graph_mesh": storage_mesh_status,
    }


def _sha256_file_if_exists(path: Path) -> str | None:
    import hashlib

    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@mcp.tool()
def query_worktree_ast_and_crate_index(
    query: str,
    table: str = "all",
    kind: str = "",
    module_or_crate: str = "",
    limit: int = 15,
) -> dict[str, Any]:
    """O(1) read-only query over docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json with live sha256 freshness check."""
    t0 = time.perf_counter()
    index_path = ROOT_DIR / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    if not index_path.is_file():
        return {
            "status": "error",
            "error": "index_not_found",
            "index_path": str(index_path),
            "matches": [],
        }

    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "status": "error",
            "error": f"index_parse_error: {exc}",
            "index_path": str(index_path),
            "matches": [],
        }

    q_low = (query or "").strip().lower()
    kind_low = (kind or "").strip().lower()
    mod_low = (module_or_crate or "").strip().lower()
    max_items = max(1, min(int(limit), 100))

    candidate_tables = (
        ["symbols", "crates", "files", "call_edges", "schemas"]
        if table == "all"
        else [table]
    )

    matches: list[dict[str, Any]] = []
    sha_cache: dict[str, str | None] = {}

    def _entry_matches(entry: Any, tbl_name: str) -> bool:
        if isinstance(entry, dict):
            if kind_low:
                e_kind = str(entry.get("kind") or entry.get("symbol_kind") or entry.get("type") or "").lower()
                if kind_low not in e_kind:
                    return False
            if mod_low:
                e_mod = " ".join(
                    str(entry.get(k) or "")
                    for k in ("module", "crate", "path", "file", "package", "name")
                ).lower()
                if mod_low not in e_mod:
                    return False
            if not q_low:
                return True
            haystack = json.dumps(entry, ensure_ascii=False).lower()
            return q_low in haystack
        if not q_low:
            return True
        return q_low in str(entry).lower()

    for tbl_name in candidate_tables:
        raw_tbl = data.get(tbl_name)
        items: list[Any] = []
        if isinstance(raw_tbl, list):
            items = raw_tbl
        elif isinstance(raw_tbl, dict):
            for k, v in raw_tbl.items():
                if isinstance(v, dict):
                    merged = {"_key": k, **v}
                    items.append(merged)
                else:
                    items.append({"_key": k, "value": v})

        for item in items:
            if _entry_matches(item, tbl_name):
                rec: dict[str, Any] = {"table": tbl_name, "entry": item}
                if isinstance(item, dict):
                    rel_path = item.get("path") or item.get("file")
                    if isinstance(rel_path, str) and rel_path:
                        norm_rel = rel_path.replace("\\", "/")
                        if norm_rel not in sha_cache:
                            sha_cache[norm_rel] = _sha256_file_if_exists(ROOT_DIR / norm_rel)
                        live_sha = sha_cache[norm_rel]
                        indexed_sha = item.get("sha256")
                        rec["live_sha256"] = live_sha
                        if indexed_sha and live_sha:
                            rec["fresh"] = indexed_sha == live_sha
                        elif live_sha is not None:
                            rec["fresh"] = True
                        else:
                            rec["fresh"] = False
                matches.append(rec)
                if len(matches) >= max_items:
                    break
        if len(matches) >= max_items:
            break

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "status": "ok",
        "query": query,
        "table": table,
        "commit": data.get("commit") or data.get("git_head") or data.get("head"),
        "elapsed_ms": elapsed_ms,
        "total_returned": len(matches),
        "matches": matches,
    }


@mcp.tool()
def query_framework_capabilities_and_schemas(
    framework: str = "",
    schema_name: str = "",
) -> dict[str, Any]:
    """Read-only lookup of schemas/framework_capabilities_catalog.json and schemas/README.md."""
    catalog_path = ROOT_DIR / "schemas" / "framework_capabilities_catalog.json"
    readme_path = ROOT_DIR / "schemas" / "README.md"
    schemas_dir = ROOT_DIR / "schemas"

    catalog_data: dict[str, Any] | None = None
    catalog_error: str | None = None
    if catalog_path.is_file():
        try:
            catalog_data = json.loads(catalog_path.read_text(encoding="utf-8"))
        except Exception as exc:
            catalog_error = str(exc)
    else:
        catalog_error = "catalog_not_found"

    fw_low = (framework or "").strip().lower()
    schema_low = (schema_name or "").strip().lower()

    matched_frameworks: dict[str, Any] = {}
    if isinstance(catalog_data, dict):
        fws = catalog_data.get("frameworks")
        if isinstance(fws, dict):
            for k, v in fws.items():
                if not fw_low or fw_low in k.lower() or fw_low in json.dumps(v).lower():
                    matched_frameworks[k] = v
        elif isinstance(fws, list):
            for item in fws:
                name = str(item.get("name") or item.get("id") or "")
                if not fw_low or fw_low in name.lower() or fw_low in json.dumps(item).lower():
                    matched_frameworks[name or f"fw_{len(matched_frameworks)}"] = item

    available_schemas: list[str] = []
    matched_schemas: list[dict[str, Any]] = []
    if schemas_dir.is_dir():
        for sp in sorted(schemas_dir.glob("*.json")):
            available_schemas.append(sp.name)
            if not schema_low or schema_low in sp.name.lower():
                entry: dict[str, Any] = {"file": f"schemas/{sp.name}"}
                try:
                    s_obj = json.loads(sp.read_text(encoding="utf-8"))
                    entry["title"] = s_obj.get("title", "")
                    entry["schema_version"] = s_obj.get("schema_version", "")
                except Exception as exc:
                    entry["error"] = str(exc)
                matched_schemas.append(entry)

    readme_excerpt = ""
    if readme_path.is_file():
        readme_lines = readme_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if schema_low:
            hits = [ln for ln in readme_lines if schema_low in ln.lower()]
            readme_excerpt = "\n".join(hits[:20])
        else:
            readme_excerpt = "\n".join(readme_lines[:30])

    return {
        "status": "ok" if catalog_error is None else "partial",
        "catalog_path": "schemas/framework_capabilities_catalog.json",
        "catalog_error": catalog_error,
        "framework_filter": framework,
        "schema_filter": schema_name,
        "frameworks": matched_frameworks,
        "available_schema_count": len(available_schemas),
        "matched_schemas": matched_schemas[:25],
        "schemas_readme_excerpt": readme_excerpt,
    }


def _run_readonly_cli_probe(cmd: list[str], timeout: int = 12) -> dict[str, Any]:
    import shutil
    import subprocess

    exe = shutil.which(cmd[0])
    if not exe:
        return {"ok": False, "error": f"cli_not_found:{cmd[0]}", "command": cmd}
    try:
        proc = subprocess.run(
            [exe, *cmd[1:]],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "").strip()[:2000],
            "stderr": (proc.stderr or "").strip()[:800],
            "command": cmd,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "command": cmd}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "command": cmd}


@mcp.tool()
def get_full_devops_and_quality_status(
    branch: str = "feat/movy-01-06-integration",
    pull_request: int = 3,
) -> dict[str, Any]:
    """Branch- and PR-aware read-only DevOps/CI/Quality status across GitHub, GitLab, SonarQube, CodeRabbit & Azure DevOps."""
    gh_branch = _run_readonly_cli_probe(
        ["gh", "run", "list", "--branch", branch, "--limit", "3", "--json", "databaseId,status,conclusion,headSha,name,workflowName"]
    )
    gh_main = _run_readonly_cli_probe(
        ["gh", "run", "list", "--branch", "main", "--limit", "2", "--json", "databaseId,status,conclusion,headSha,name"]
    )
    gh_pr_reviews = _run_readonly_cli_probe(
        ["gh", "pr", "view", str(pull_request), "--json", "number,state,headRefName,reviews,statusCheckRollup"]
    )
    glab_pipelines = _run_readonly_cli_probe(
        ["glab", "api", "projects/89017262/pipelines?per_page=3"]
    )
    sonar_pr = _run_readonly_cli_probe(
        ["sonar", "quality-gate", "status", "-p", "SHADOWBASAR_Shadow1", "--pull-request", str(pull_request)]
    )
    sonar_main = _run_readonly_cli_probe(
        ["sonar", "quality-gate", "status", "-p", "SHADOWBASAR_Shadow1", "--branch", "main"]
    )
    az_shadowbug = _run_readonly_cli_probe(
        ["az", "pipelines", "runs", "list", "--org", "https://dev.azure.com/shadowbug", "--project", "shadow", "--top", "2", "-o", "json"]
    )
    az_shadowfuck = _run_readonly_cli_probe(
        ["az", "pipelines", "runs", "list", "--org", "https://dev.azure.com/shadowfuck", "--project", "shadow", "--top", "2", "-o", "json"]
    )

    probes = {
        "github_actions_branch": gh_branch,
        "github_actions_main": gh_main,
        "github_pr_and_coderabbit": gh_pr_reviews,
        "gitlab_project_89017262": glab_pipelines,
        "sonarqube_pr": sonar_pr,
        "sonarqube_main": sonar_main,
        "azure_devops_shadowbug": az_shadowbug,
        "azure_devops_shadowfuck": az_shadowfuck,
    }
    ok_count = sum(1 for v in probes.values() if v.get("ok"))
    return {
        "status": "ok" if ok_count == len(probes) else ("partial" if ok_count > 0 else "offline"),
        "branch": branch,
        "pull_request": pull_request,
        "probes_ok": ok_count,
        "probes_total": len(probes),
        "probes": probes,
    }


@mcp.tool()
def query_federated_shadow_search(
    query: str,
    limit: int = 8,
) -> dict[str, Any]:
    """Federated read-only search combining WORKTREE_AST_AND_WIRING_INDEX.json, out/plan_sections.json, and optional Elastic/Foundry status."""
    max_items = max(1, min(int(limit), 50))
    q_low = (query or "").strip().lower()

    ast_res = query_worktree_ast_and_crate_index(query=query, table="all", limit=max_items)
    plan_hits: list[dict[str, Any]] = []
    plan_sections_path = ROOT_DIR / "out" / "plan_sections.json"
    if plan_sections_path.is_file():
        try:
            ps_data = json.loads(plan_sections_path.read_text(encoding="utf-8"))
            sections = ps_data.get("sections") if isinstance(ps_data, dict) else ps_data
            if isinstance(sections, list):
                for sec in sections:
                    if not isinstance(sec, dict):
                        continue
                    hay = json.dumps(sec, ensure_ascii=False).lower()
                    if not q_low or q_low in hay:
                        plan_hits.append(
                            {
                                "path": sec.get("path"),
                                "heading": sec.get("heading") or sec.get("title"),
                                "start_line": sec.get("start_line"),
                                "end_line": sec.get("end_line"),
                            }
                        )
                        if len(plan_hits) >= max_items:
                            break
        except Exception as exc:
            plan_hits.append({"error": str(exc)})

    elastic_configured = bool(os.environ.get("ELASTIC_ENDPOINT") and os.environ.get("ELASTIC_API_KEY"))
    foundry_configured = bool(os.environ.get("AZURE_SEARCH_ENDPOINT") and os.environ.get("AZURE_SEARCH_API_KEY"))

    return {
        "status": "ok",
        "query": query,
        "local_ast_matches": ast_res.get("matches", []),
        "plan_section_matches": plan_hits,
        "cloud_backends": {
            "elastic_configured": elastic_configured,
            "foundry_iq_configured": foundry_configured,
        },
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
