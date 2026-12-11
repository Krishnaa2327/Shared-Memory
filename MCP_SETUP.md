# ChatGPT plugin replacement for GPT Actions

This is a private MCP bridge to the existing Shared Memory REST API. It exposes `search_memory` and `add_memory`; existing Supabase or SQLite records stay in the original API.

## Run

Install dependencies in a Python 3.11+ virtual environment:

```powershell
pip install -r requirements-mcp.txt
$env:SHARED_MEMORY_API_URL = "https://YOUR-RENDER-SERVICE.onrender.com"
python mcp_server.py
```

The MCP server listens on `127.0.0.1:8001/mcp`. Use ChatGPT Plugins → Add custom MCP server → Tunnel, with a [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) forwarding to that local URL. Keep this process and the tunnel client running while you use the plugin. Select No authentication only for this private tunnel; do not expose the MCP port publicly. Install the plugin and test search and add before migrating the GPT.

**Important:** The original REST API currently has no authentication, so its public endpoints remain accessible independently of this MCP bridge. Secure the existing API and its other clients separately before storing sensitive data. The bridge does not fix that exposure. An always-on public deployment needs proper OAuth for the MCP endpoint; do not publish this server as-is.
