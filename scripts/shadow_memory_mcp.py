"""Read-only memory MCP server (stdio) for Codex / Copilot.

Exposes fixed, bounded lookups over the Shadow knowledge layer:
  - search_plan: hybrid search over the `shadow-plan` AI Search index
  - list_decisions / list_progress: recent records from Cosmos `agent-memory`
No writes, no arbitrary queries, no secrets. Auth: Entra ID via Azure CLI credential.
"""
import requests
from azure.cosmos import CosmosClient
from azure.identity import AzureCliCredential
from mcp.server.fastmcp import FastMCP

COSMOS = "https://shadow-memory-cosmos.documents.azure.com:443/"
SEARCH = "https://shadow-memory-search.search.windows.net"
MAX_TOP = 8
MAX_CHARS = 2500

cred = AzureCliCredential()
mcp = FastMCP("shadow-memory")


def _container(name: str):
    return CosmosClient(COSMOS, credential=cred).get_database_client("agent-memory").get_container_client(name)


@mcp.tool()
def search_plan(query: str, top: int = 4) -> list[dict]:
    """Search the SHADOW master architecture plan; returns titled passages."""
    top = max(1, min(top, MAX_TOP))
    token = cred.get_token("https://search.azure.com/.default").token
    r = requests.post(
        f"{SEARCH}/indexes/shadow-plan/docs/search?api-version=2024-07-01",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"search": query[:500], "top": top, "select": "title,source,content"},
        timeout=30,
    )
    r.raise_for_status()
    return [
        {"title": d["title"], "source": d["source"], "content": d["content"][:MAX_CHARS]}
        for d in r.json()["value"]
    ]


def _recent(container: str, limit: int) -> list[dict]:
    limit = max(1, min(limit, 20))
    items = _container(container).query_items(
        f"SELECT TOP {limit} * FROM c ORDER BY c._ts DESC", partition_key="shadow"
    )
    return [{k: v for k, v in i.items() if not k.startswith("_")} for i in items]


@mcp.tool()
def list_decisions(limit: int = 10) -> list[dict]:
    """Most recent architecture/planning decisions."""
    return _recent("decisions", limit)


@mcp.tool()
def list_progress(limit: int = 10) -> list[dict]:
    """Most recent project progress records."""
    return _recent("progress", limit)


if __name__ == "__main__":
    mcp.run()
