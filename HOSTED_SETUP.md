# Hosted Shared Memory

Entrypoint: `python hosted_app.py`. Build: `pip install -r requirements.txt -r requirements-hosted.txt`.

Set these Render environment variables before deployment:

| Variable | Value |
| --- | --- |
| PUBLIC_BASE_URL | https://shared-memory.onrender.com |
| GITHUB_CLIENT_ID | ID from your GitHub OAuth app |
| GITHUB_CLIENT_SECRET | Secret from that OAuth app |
| GITHUB_ALLOWED_LOGIN | Krishnaa2327 |
| MEMORY_API_KEY | A randomly generated secret, at least 32 characters |
| JWT_SIGNING_KEY | Another independently generated random secret |
| USE_SUPABASE | Keep the value used by the existing deployment |

GitHub OAuth callback: `https://shared-memory.onrender.com/auth/callback`.

Deploy this entrypoint on the existing Render service. Do not run backend.py as the public entrypoint after switching: it does not enforce REST authentication. Keep existing Supabase credentials.

Every legacy /memory/* request now needs `Authorization: Bearer <MEMORY_API_KEY>`. Update Claude, Gemini, local tunnel clients, and any GPT Actions before switching them. Browser visits to /memory/list will return 401; use an authenticated API client instead. The root health route stays public for the existing keep_alive.py ping.

In ChatGPT create a new custom MCP connection with Server URL `https://shared-memory.onrender.com/mcp` and OAuth. Sign in using the allowed GitHub account. The GitHub client secret belongs in Render; ChatGPT should discover the MCP proxy's OAuth configuration.

Test unauthenticated REST and MCP denial, OAuth login with the owner, denial for other users, memory search, and save plus retrieval before retiring the tunnel. Keep secrets out of repository and chat.

The initial implementation uses the provider's default OAuth storage. Render restarts can require reconnecting the plugin because OAuth registrations and refresh state are not persisted. JWT_SIGNING_KEY alone does not persist these records. Add encrypted persistent OAuth storage later if repeated login after restarts becomes a problem.

Render Free may sleep after 15 minutes idle, restart, or exhaust its monthly workspace hour allowance. The existing self-ping can help while the process runs, but cannot guarantee availability or restart a sleeping process. Paid compute avoids idle spin-down; no hosting plan guarantees literally forever.
