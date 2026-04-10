"""
Keep-Alive System for Shared Memory
=====================================
1. Pings the Render deployment every 14 minutes to prevent free-tier sleep.
2. Every 3 days, adds a heartbeat memory to Supabase (project: _keepalive)
   and deletes the oldest one from the same project to keep the DB active.

Run:  python keep_alive.py
Stop: Ctrl+C

Environment variables needed (same .env as your project):
  - SUPABASE_URL
  - SUPABASE_ANON_KEY

Optional:
  - RENDER_URL  (defaults to https://shared-memory.onrender.com)
  - KEEPALIVE_PROJECT  (defaults to _keepalive)
  - PING_INTERVAL_MINUTES  (defaults to 10)
  - SUPABASE_CYCLE_DAYS  (defaults to 3)
"""

import os
import time
import uuid
import threading
import logging
from datetime import datetime, timedelta

import requests

# ─── Configuration ──────────────────────────────────────────────────────────

RENDER_URL = os.getenv("RENDER_URL", "https://shared-memory.onrender.com")
KEEPALIVE_PROJECT = os.getenv("KEEPALIVE_PROJECT", "_keepalive")
PING_INTERVAL = int(os.getenv("PING_INTERVAL_MINUTES", "10")) * 60          # seconds
SUPABASE_CYCLE = int(os.getenv("SUPABASE_CYCLE_DAYS", "3")) * 86400         # seconds

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")

# ─── Logging ────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("keep_alive")

# ─── Supabase helpers (direct REST — no dependency on storage_supabase.py) ──

HEADERS = {
    "apikey": SUPABASE_KEY or "",
    "Authorization": f"Bearer {SUPABASE_KEY or ''}",
    "Content-Type": "application/json",
    "Prefer": "return=representation",
}

TABLE_URL = f"{SUPABASE_URL}/rest/v1/memories" if SUPABASE_URL else None


def _supabase_add_heartbeat():
    """Insert a small heartbeat memory into the _keepalive project."""
    if not TABLE_URL:
        log.warning("Supabase not configured — skipping add.")
        return

    now = datetime.utcnow().isoformat()
    payload = {
        "id": f"mem_{uuid.uuid4().hex[:16]}",
        "project": KEEPALIVE_PROJECT,
        "content": f"keepalive heartbeat at {now}",
        "tags": ["keepalive", "auto"],
        "created_at": now,
        "updated_at": now,
    }

    try:
        resp = requests.post(TABLE_URL, json=payload, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        log.info("[OK]  Supabase heartbeat ADDED  (id: %s)", payload["id"])
    except Exception as exc:
        log.error("[FAIL]  Supabase add failed: %s", exc)


def _supabase_delete_oldest():
    """Delete the oldest memory from the _keepalive project (if any)."""
    if not TABLE_URL:
        log.warning("Supabase not configured — skipping delete.")
        return

    try:
        # Fetch the oldest _keepalive memory
        params = {
            "project": f"eq.{KEEPALIVE_PROJECT}",
            "order": "created_at.asc",
            "limit": "1",
        }
        resp = requests.get(TABLE_URL, params=params, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        rows = resp.json()

        if not rows:
            log.info("[INFO]  No old keepalive memories to delete.")
            return

        mem_id = rows[0]["id"]
        del_resp = requests.delete(
            TABLE_URL,
            params={"id": f"eq.{mem_id}"},
            headers=HEADERS,
            timeout=15,
        )
        del_resp.raise_for_status()
        log.info("[OK]  Supabase heartbeat DELETED (id: %s)", mem_id)

    except Exception as exc:
        log.error("[FAIL]  Supabase delete failed: %s", exc)


# ─── Ping loop (Render keep-alive) ─────────────────────────────────────────

def _ping_render():
    """Hit the Render health endpoint to prevent free-tier sleep."""
    try:
        resp = requests.get(RENDER_URL, timeout=15)
        log.info("[PING]  Render  %s  -> %s", RENDER_URL, resp.status_code)
    except Exception as exc:
        log.error("[FAIL]  Render ping failed: %s", exc)


def render_ping_loop():
    """Runs forever — pings Render every PING_INTERVAL seconds."""
    while True:
        _ping_render()
        time.sleep(PING_INTERVAL)


# ─── Supabase cycle loop ───────────────────────────────────────────────────

def supabase_cycle_loop():
    """Runs forever — every SUPABASE_CYCLE seconds, add + delete a heartbeat."""
    while True:
        log.info("[CYCLE]  Supabase keep-alive cycle starting...")
        _supabase_add_heartbeat()
        _supabase_delete_oldest()
        log.info("[WAIT]  Next Supabase cycle in %d day(s).", SUPABASE_CYCLE // 86400)
        time.sleep(SUPABASE_CYCLE)


# ─── Entry point ────────────────────────────────────────────────────────────

def main():
    log.info("=" * 60)
    log.info("  KEEP-ALIVE SYSTEM STARTED")
    log.info("  Render URL       : %s", RENDER_URL)
    log.info("  Ping interval    : every %d minutes", PING_INTERVAL // 60)
    log.info("  Supabase cycle   : every %d day(s)", SUPABASE_CYCLE // 86400)
    log.info("  Keepalive project: %s", KEEPALIVE_PROJECT)
    log.info("  Supabase configured: %s", "Yes" if TABLE_URL else "No")
    log.info("=" * 60)

    # Start Render ping in a daemon thread
    ping_thread = threading.Thread(target=render_ping_loop, daemon=True)
    ping_thread.start()

    # Run Supabase cycle on main thread (blocks here)
    try:
        supabase_cycle_loop()
    except KeyboardInterrupt:
        log.info("Keep-alive stopped. Goodbye!")


if __name__ == "__main__":
    # Load .env if python-dotenv is available (optional)
    try:
        from dotenv import load_dotenv
        load_dotenv()
        # Re-read after dotenv
        SUPABASE_URL = os.getenv("SUPABASE_URL")
        SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")
        HEADERS["apikey"] = SUPABASE_KEY or ""
        HEADERS["Authorization"] = f"Bearer {SUPABASE_KEY or ''}"
        TABLE_URL = f"{SUPABASE_URL}/rest/v1/memories" if SUPABASE_URL else None
    except ImportError:
        pass

    main()
