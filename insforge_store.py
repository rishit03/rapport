"""InsForge backend for Rapport — intent profile, person profiles, ledger.

InsForge exposes every table as a PostgREST endpoint. We talk to it over plain
HTTP so the Python app stays dependency-light. Everything degrades gracefully:
if INSFORGE_API_URL / INSFORGE_API_KEY aren't set, reads return sane defaults
and writes are silent no-ops — so the demo never breaks on backend hiccups.

Env (from `npx @insforge/cli current` after login+link):
    INSFORGE_API_URL   e.g. https://<project>.insforge.app   (PostgREST base)
    INSFORGE_API_KEY   project/user API key (uak_...)
    INSFORGE_TABLE_PREFIX   optional path before the table, default "" (some
                            deployments use "/rest/v1" or "/api/v1"); we try a
                            few automatically.
"""
from __future__ import annotations

import os
from typing import Any

try:
    import requests
except ImportError:
    requests = None

try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

URL = (os.environ.get("INSFORGE_API_URL") or "").rstrip("/")
KEY = os.environ.get("INSFORGE_API_KEY") or ""
# Candidate path prefixes to locate the PostgREST table endpoint.
_PREFIXES = [os.environ.get("INSFORGE_TABLE_PREFIX"), "", "/rest/v1", "/api/v1",
            "/database/records", "/api/database/records"]
_PREFIXES = [p for p in _PREFIXES if p is not None]

DEFAULT_INTENT = {
    "owner": "alex@lumen.so",
    "promise_needs_deadline": True,
    "draft_tone": "warm-brief",
    "nudge_after_days": 7,
    "max_draft_words": 60,
}

_resolved_prefix: str | None = None


def enabled() -> bool:
    return bool(URL and KEY and requests)


def _headers() -> dict:
    return {"Authorization": f"Bearer {KEY}", "apikey": KEY,
            "Content-Type": "application/json"}


def _try(method: str, table: str, prefer: str | None = None, **kw) -> Any:
    """Issue a request, discovering the working path prefix once."""
    global _resolved_prefix
    if not enabled():
        return None
    headers = _headers()
    if prefer:
        headers["Prefer"] = prefer
    prefixes = [_resolved_prefix] if _resolved_prefix is not None else _PREFIXES
    last = None
    for pre in prefixes:
        u = f"{URL}{pre}/{table}"
        try:
            r = requests.request(method, u, headers=headers, timeout=8, **kw)
            if r.status_code < 400:
                _resolved_prefix = pre
                return r.json() if r.text.strip() else []
            last = f"{r.status_code} {r.text[:120]}"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    if _resolved_prefix is None:
        print(f"[insforge] {method} {table} failed ({last}); using local fallback")
    return None


# --------------------------------------------------------------------------
# Intent profile — configures the agent's behaviour.
# --------------------------------------------------------------------------
def get_intent() -> dict:
    rows = _try("GET", "rapport_intent", params={"id": "eq.1", "select": "*"})
    if isinstance(rows, list) and rows:
        return {**DEFAULT_INTENT, **rows[0]}
    return dict(DEFAULT_INTENT)


# --------------------------------------------------------------------------
# Person profiles.
# --------------------------------------------------------------------------
def upsert_person(name: str, email: str = "", slack_id: str = "",
                  role: str = "", preferences: list[str] | None = None) -> None:
    body = {"name": name, "email": email or None, "slack_id": slack_id or None,
            "role": role or None, "preferences": preferences or []}
    # PostgREST upsert on the unique `name`.
    _try("POST", "rapport_people", params={"on_conflict": "name"},
         prefer="resolution=merge-duplicates", json=body)


# --------------------------------------------------------------------------
# Ledger.
# --------------------------------------------------------------------------
def log_briefing(person: str, sources: list[str], cross_source: bool,
                 promises: int, open_asks: int, drafted: bool, headline: str) -> None:
    _try("POST", "rapport_ledger", json={
        "person": person, "sources": sources, "cross_source": cross_source,
        "promises": promises, "open_asks": open_asks, "drafted": drafted,
        "headline": headline[:280],
    })


def recent_briefings(limit: int = 10) -> list[dict]:
    rows = _try("GET", "rapport_ledger",
                params={"select": "*", "order": "briefed_at.desc", "limit": str(limit)})
    return rows if isinstance(rows, list) else []
