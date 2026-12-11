"""Private MCP bridge for the existing Shared Memory API.

Run this on a machine reachable through a Secure MCP Tunnel. Do not publish
this unauthenticated HTTP endpoint to the internet.
"""
import os
from urllib.parse import urlparse

import httpx
from mcp.server.fastmcp import FastMCP

API_URL = os.environ.get("SHARED_MEMORY_API_URL", "").rstrip("/")
if not API_URL or urlparse(API_URL).scheme not in ("http", "https"):
    raise RuntimeError("Set SHARED_MEMORY_API_URL to the existing API base URL")

mcp = FastMCP(
    "shared-memory",
    host="127.0.0.1",
    port=int(os.environ.get("MCP_PORT", "8001")),
    stateless_http=True,
    json_response=True,
    instructions="Search existing memories when relevant. Save a memory only when the user asks to remember or store it. Use a meaningful project name and concise content.",
)

async def api_request(method: str, path: str, **kwargs) -> dict:
    headers = {}
    if os.environ.get("MEMORY_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["MEMORY_API_KEY"]
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=False, headers=headers) as client:
        response = await client.request(method, f"{API_URL}{path}", **kwargs)
        response.raise_for_status()
        return response.json()

@mcp.tool()
async def search_memory(query: str, limit: int = 10) -> dict:
    """Search stored memories by text, project, or tag. Use when prior context may help answer the user."""
    if not query.strip():
        raise ValueError("query cannot be empty")
    return await api_request("GET", "/memory/search", params={"query": query, "limit": max(1, min(limit, 50))})

@mcp.tool()
async def add_memory(project: str, content: str, tags: list[str] | None = None) -> dict:
    """Save a durable memory when the user explicitly asks to remember information."""
    if not project.strip() or not content.strip():
        raise ValueError("project and content cannot be empty")
    return await api_request("POST", "/memory/add", json={
        "project": project.strip(), "content": content.strip(), "tags": tags or []
    })

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
