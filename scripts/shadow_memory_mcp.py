"""Read-only memory MCP server (stdio) for Codex / Copilot.

Exposes fixed, bounded lookups over the Shadow knowledge layer:
  - search_plan: hybrid search over the Azure AI Search index
  - memory_health: read-only configuration presence (no values)
Cosmos reads moved to cosmos_memory_mcp.py. Legacy tool names fail closed rather
than querying the old databases. No writes or arbitrary queries.
"""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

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


MAX_TOP = 8
MAX_CHARS = 2500

mcp = FastMCP("shadow-memory")
_CRED_CACHE: Optional[Any] = None


def resolve_memory_config() -> Dict[str, Any]:
    """Require explicit Azure Search settings and report shared Cosmos setting presence."""
    return {
        "cosmos_settings_present": all(
            os.environ.get(name, "").strip()
            for name in ("COSMOS_ENDPOINT", "COSMOS_DATABASE", "COSMOS_CONTAINER")
        ),
        "search_endpoint": os.environ.get("SHADOW_SEARCH_ENDPOINT", "").strip().rstrip("/"),
        "search_index": os.environ.get("SHADOW_SEARCH_INDEX", "").strip(),
    }


def _get_credential():
    global _CRED_CACHE
    if _CRED_CACHE is None:
        from azure.identity import AzureCliCredential

        _CRED_CACHE = AzureCliCredential()
    return _CRED_CACHE


@mcp.tool()
def memory_health() -> Dict[str, Any]:
    """Return configuration presence, without values or network access."""
    cfg = resolve_memory_config()
    return {
        "status": "legacy_search_only",
        "read_only": True,
        "auth_mode": "entra_id_azure_cli",
        "cosmos_settings_present": cfg["cosmos_settings_present"],
        "cosmos_adapter": "cosmos_memory_mcp.py",
        "search_settings_present": bool(cfg["search_endpoint"] and cfg["search_index"]),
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
    endpoint = urlsplit(cfg["search_endpoint"])
    hostname = endpoint.hostname or ""
    index = cfg["search_index"]
    if (
        endpoint.scheme != "https" or not hostname.endswith(".search.windows.net")
        or endpoint.username is not None or endpoint.password is not None
        or endpoint.port not in (None, 443) or endpoint.path or endpoint.query or endpoint.fragment
        or not index or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in index)
    ):
        raise ValueError("Set SHADOW_SEARCH_ENDPOINT and SHADOW_SEARCH_INDEX to an approved Azure Search target")
    bounded_top = max(1, min(int(top), MAX_TOP))
    cred = credential if credential is not None else _get_credential()
    token = cred.get_token("https://search.azure.com/.default").token
    body: Dict[str, Any] = {
        "search": str(query)[:500],
        "top": bounded_top,
        "select": "title,source,content",
        "filter": "approved_for_cloud eq true",
    }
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


@mcp.tool()
def list_decisions(limit: int = 10) -> List[Dict[str, Any]]:
    """Legacy method; use the shared Cosmos summary adapter."""
    raise RuntimeError("Legacy Cosmos reads disabled; use cosmos_memory_mcp.py")


@mcp.tool()
def list_progress(limit: int = 10) -> List[Dict[str, Any]]:
    """Legacy method; use the shared Cosmos summary adapter."""
    raise RuntimeError("Legacy Cosmos reads disabled; use cosmos_memory_mcp.py")


if __name__ == "__main__":
    mcp.run()
