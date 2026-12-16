"""Read-only MCP search interface for the SHADOW Elasticsearch index."""

from __future__ import annotations

try:
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError as error:
    raise RuntimeError("Install the MCP Python SDK in the local project environment to run this server") from error

from scripts.indexing.publish_elastic_index import search_index

mcp = FastMCP("shadow-elastic-search")


@mcp.tool()
def search_shadow_project(query: str, top_k: int = 5) -> dict:
    """Search indexed SHADOW source, symbols, framework code, and documentation."""
    return search_index(query, top_k)


if __name__ == "__main__":
    mcp.run(transport="stdio")
