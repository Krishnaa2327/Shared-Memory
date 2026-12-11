import asyncio
import importlib
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

@pytest.fixture
def hosted(monkeypatch, tmp_path):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://shared-memory.onrender.com")
    monkeypatch.setenv("MEMORY_API_KEY", "a" * 64)
    monkeypatch.setenv("JWT_SIGNING_KEY", "b" * 64)
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("GITHUB_ALLOWED_LOGIN", "Krishnaa2327")
    monkeypatch.setenv("USE_SUPABASE", "false")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "memories.db"))
    import hosted_app
    hosted_app = importlib.reload(hosted_app)
    hosted_app.backend.DB_PATH = str(tmp_path / "memories.db")
    hosted_app.backend.init_db()
    return hosted_app

def test_rest_requires_key(hosted):
    client = TestClient(hosted.app)
    for path in ["/memory/list", "/memory/search?query=test", "/memory/export"]:
        assert client.get(path).status_code == 401
    assert client.post("/memory/add", json={"project": "test", "content": "test"}).status_code == 401
    assert client.delete("/memory/delete/test").status_code == 401
    assert client.get("/memory/list", headers={"Authorization": "Bearer wrong"}).status_code == 401

def test_authenticated_rest_roundtrip(hosted):
    client = TestClient(hosted.app)
    headers = {"Authorization": "Bearer " + "a" * 64}
    result = client.post("/memory/add", headers=headers, json={"project": "test", "content": "unique hosted test"})
    assert result.status_code == 200
    results = client.get("/memory/search", headers=headers, params={"query": "unique hosted test"}).json()
    assert results["count"] == 1

def test_mcp_requires_oauth(hosted):
    client = TestClient(hosted.app)
    response = client.post("/mcp", headers={"Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}
    })
    assert response.status_code == 401

def test_owner_restriction(hosted, monkeypatch):
    monkeypatch.setattr(hosted, "get_access_token", lambda: None)
    with pytest.raises(PermissionError):
        hosted.require_owner()
    monkeypatch.setattr(hosted, "get_access_token", lambda: SimpleNamespace(claims={"login": "someone-else"}))
    with pytest.raises(PermissionError):
        hosted.require_owner()
    monkeypatch.setattr(hosted, "get_access_token", lambda: SimpleNamespace(claims={"login": "Krishnaa2327"}))
    assert hosted.require_owner() is None
    assert asyncio.run(hosted.request_api("GET", "/memory/list"))["success"] is True

def test_hosted_lifespan(hosted, monkeypatch):
    monkeypatch.setattr(hosted.backend.app.router, "on_startup", [])
    with TestClient(hosted.app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/.well-known/oauth-authorization-server").status_code == 200

def test_delete_memory(hosted, monkeypatch):
    monkeypatch.setattr(hosted, "get_access_token", lambda: SimpleNamespace(claims={"login": "Krishnaa2327"}))
    async def check():
        first = await hosted.request_api("POST", "/memory/add", json={"project": "test", "content": "delete target"})
        second = await hosted.request_api("POST", "/memory/add", json={"project": "test", "content": "keep target"})
        memory_id = first["memory"]["id"]
        with pytest.raises(ValueError):
            await hosted.delete_memory_by_id(memory_id)
        with pytest.raises(ValueError):
            await hosted.delete_memory_by_id("../other", True)
        result = await hosted.delete_memory_by_id(memory_id, True)
        assert result["success"] is True
        remaining = await hosted.request_api("GET", "/memory/list")
        assert [m["id"] for m in remaining["memories"]] == [second["memory"]["id"]]
        monkeypatch.setattr(hosted, "get_access_token", lambda: SimpleNamespace(claims={"login": "someone-else"}))
        with pytest.raises(PermissionError):
            await hosted.delete_memory_by_id(second["memory"]["id"], True)
    asyncio.run(check())

def test_delete_tool_metadata(hosted):
    from fastmcp import Client
    async def check():
        async with Client(hosted.mcp) as client:
            tools = await client.list_tools()
        tool = next(t for t in tools if t.name == "delete_memory")
        assert tool.annotations.destructiveHint is True
        assert tool.annotations.readOnlyHint is False
    asyncio.run(check())
