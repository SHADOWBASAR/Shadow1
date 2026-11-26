"""Read-only memory MCP server (stdio) for Codex / Copilot.

Exposes fixed, bounded lookups over the Shadow knowledge layer:
  - search_plan: hybrid search over the Azure AI Search index
  - list_decisions / list_progress: recent records from Cosmos `agent-memory`
  - memory_health: read-only endpoint & configuration summary (no secrets)
No writes, no arbitrary queries, no secrets. Auth: Entra ID via Azure CLI credential.
"""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional

import requests

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # pragma: no cover - lightweight fallback when mcp is absent
    class FastMCP:  # type: ignore[no-redef]
        def __init__(self, name: str):
            self.name = name

        def tool(self):
            def _decorator(fn):
                return fn
            return _decorator

        def run(self):
            raise RuntimeError("mcp package is required to run the stdio MCP server")


DEFAULT_COSMOS_ENDPOINT = "https://ers.documents.azure.com:443/"
DEFAULT_SEARCH_ENDPOINT = "https://12333.search.windows.net"
DEFAULT_SEARCH_INDEX = "sui-defensive-index"
DEFAULT_COSMOS_DATABASE = "agent-memory"
MAX_TOP = 8
MAX_CHARS = 2500

mcp = FastMCP("shadow-memory")
_CRED_CACHE: Optional[Any] = None


def resolve_memory_config() -> Dict[str, Any]:
    """Resolve Azure Search and Cosmos endpoints from ENV with canonical `ers`/`12333` defaults."""
    approved_flag = os.environ.get("SHADOW_APPROVED_FOR_CLOUD_ONLY", "true").strip().lower()
    return {
        "cosmos_endpoint": os.environ.get("SHADOW_COSMOS_ENDPOINT", DEFAULT_COSMOS_ENDPOINT).strip().rstrip("/") + "/",
        "cosmos_database": os.environ.get("SHADOW_COSMOS_DATABASE", DEFAULT_COSMOS_DATABASE).strip(),
        "search_endpoint": os.environ.get("SHADOW_SEARCH_ENDPOINT", DEFAULT_SEARCH_ENDPOINT).strip().rstrip("/"),
        "search_index": os.environ.get("SHADOW_SEARCH_INDEX", DEFAULT_SEARCH_INDEX).strip(),
        "approved_for_cloud_only": approved_flag not in ("0", "false", "no"),
    }


def _get_credential():
    global _CRED_CACHE
    if _CRED_CACHE is None:
        from azure.identity import AzureCliCredential

        _CRED_CACHE = AzureCliCredential()
    return _CRED_CACHE


def _container(name: str, *, cosmos_client_cls=None, credential=None):
    cfg = resolve_memory_config()
    if cosmos_client_cls is None:
        from azure.cosmos import CosmosClient

        cosmos_client_cls = CosmosClient
    cred = credential if credential is not None else _get_credential()
    return (
        cosmos_client_cls(cfg["cosmos_endpoint"], credential=cred)
        .get_database_client(cfg["cosmos_database"])
        .get_container_client(name)
    )


@mcp.tool()
def memory_health() -> Dict[str, Any]:
    """Return non-secret endpoint configuration and read-only governance mode."""
    cfg = resolve_memory_config()
    return {
        "status": "configured_readonly",
        "read_only": True,
        "auth_mode": "entra_id_azure_cli",
        **cfg,
    }


@mcp.tool()
def search_plan(query: str, top: int = 4) -> List[Dict[str, str]]:
    """Search the SHADOW master architecture / defensive index; returns titled passages."""
    return _search_plan(query, top)


def _search_plan(
    query: str,
    top: int = 4,
    *,
    credential=None,
    http_post: Callable[..., Any] = requests.post,
) -> List[Dict[str, str]]:
    """Internal search implementation with injectable dependencies for offline tests."""
    cfg = resolve_memory_config()
    bounded_top = max(1, min(int(top), MAX_TOP))
    cred = credential if credential is not None else _get_credential()
    token = cred.get_token("https://search.azure.com/.default").token
    body: Dict[str, Any] = {
        "search": str(query)[:500],
        "top": bounded_top,
        "select": "title,source,content",
    }
    if cfg["approved_for_cloud_only"]:
        body["filter"] = "approved_for_cloud eq true"
    r = http_post(
        f"{cfg['search_endpoint']}/indexes/{cfg['search_index']}/docs/search?api-version=2024-07-01",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=body,
        timeout=30,
    )
    r.raise_for_status()
    return [
        {
            "title": str(d.get("title", "")),
            "source": str(d.get("source", "")),
            "content": str(d.get("content", ""))[:MAX_CHARS],
        }
        for d in (r.json().get("value") or [])
    ]


def _recent(container: str, limit: int, *, container_fn=None) -> List[Dict[str, Any]]:
    bounded_limit = max(1, min(int(limit), 20))
    getter = container_fn or _container
    items = getter(container).query_items(
        f"SELECT TOP {bounded_limit} * FROM c ORDER BY c._ts DESC",
        partition_key="shadow",
    )
    return [{k: v for k, v in i.items() if not k.startswith("_")} for i in items]


@mcp.tool()
def list_decisions(limit: int = 10) -> List[Dict[str, Any]]:
    """Most recent architecture/planning decisions."""
    return _recent("decisions", limit)


@mcp.tool()
def list_progress(limit: int = 10) -> List[Dict[str, Any]]:
    """Most recent project progress records."""
    return _recent("progress", limit)


if __name__ == "__main__":
    mcp.run()
