import re
import hmac
import os
from contextlib import asynccontextmanager

import httpx
from fastmcp import FastMCP
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.dependencies import get_access_token
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount
from starlette.middleware.base import BaseHTTPMiddleware
import backend

BASE_URL = os.environ["PUBLIC_BASE_URL"].rstrip("/")
REST_KEY = os.environ["MEMORY_API_KEY"]
OWNER = os.environ.get("GITHUB_ALLOWED_LOGIN", "Krishnaa2327").casefold()
if len(REST_KEY) < 32:
    raise RuntimeError("MEMORY_API_KEY must contain at least 32 characters")

auth = GitHubProvider(
    client_id=os.environ["GITHUB_CLIENT_ID"],
    client_secret=os.environ["GITHUB_CLIENT_SECRET"],
    base_url=BASE_URL,
    redirect_path="/auth/callback",
    jwt_signing_key=os.environ["JWT_SIGNING_KEY"],
)
mcp = FastMCP(
    "shared-memory",
    auth=auth,
    instructions="Search memories when relevant. Save only when the user asks to remember or store information.",
)

def require_owner():
    token = get_access_token()
    if token is None or str(token.claims.get("login", "")).casefold() != OWNER:
        raise PermissionError("This memory server is restricted to its owner")

async def request_api(method, path, **kwargs):
    require_owner()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=backend.app),
        base_url="http://internal",
        timeout=30,
    ) as client:
        response = await client.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json()

@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
async def search_memory(query: str, limit: int = 10) -> dict:
    """Search the owner's saved memories by text, project, or tag."""
    if not query.strip():
        raise ValueError("query cannot be empty")
    return await request_api("GET", "/memory/search", params={"query": query, "limit": max(1, min(limit, 50))})

@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
async def add_memory(project: str, content: str, tags: list[str] | None = None) -> dict:
    """Save information when the owner explicitly asks to remember it."""
    if not project.strip() or not content.strip():
        raise ValueError("project and content cannot be empty")
    return await request_api("POST", "/memory/add", json={"project": project.strip(), "content": content.strip(), "tags": tags or []})


async def delete_memory_by_id(memory_id: str, confirmed: bool = False) -> dict:
    require_owner()
    if not confirmed:
        raise ValueError("Deletion is permanent. Obtain the user's confirmation, then set confirmed=true.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", memory_id):
        raise ValueError("Use the exact memory ID returned by search_memory.")
    return await request_api("DELETE", "/memory/delete/" + memory_id)

@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False})
async def delete_memory(memory_id: str, confirmed: bool = False) -> dict:
    """Permanently delete one memory by its exact ID. Search first to identify it and obtain user confirmation. Set confirmed=true only after confirmation. Never guess an ID or delete unrelated memories."""
    return await delete_memory_by_id(memory_id, confirmed)

mcp_app = mcp.http_app(path="/mcp")

@asynccontextmanager
async def lifespan(app):
    async with backend.app.router.lifespan_context(backend.app):
        async with mcp_app.lifespan(mcp_app):
            yield

mcp_app.router.routes.append(Mount("/", backend.app))
app = Starlette(routes=[Mount("/", mcp_app)], lifespan=lifespan)

async def protect_rest(request, call_next):
    if request.url.path.rstrip("/") == "/memory" or request.url.path.startswith("/memory/"):
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied.encode(), ("Bearer " + REST_KEY).encode()):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
    return await call_next(request)

app.add_middleware(BaseHTTPMiddleware, dispatch=protect_rest)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
