"""Rapport core: HydraDB access + the parsing/extraction the pipeline stages use.

Kept separate from the pipeline orchestration (rapport.py) and the model layer
(llm.py) so RocketRide, the CLI, and the UI can all import the same primitives.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, asdict
from hydra_db import HydraDB

try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

# You.
OWNER_EMAILS = {"alex@lumen.so"}
OWNER_SLACK = {"U_ALEX"}
OWNER_NAMES = {"alex rivera", "alex"}


def _db() -> str:
    if os.path.exists(".rapport_db"):
        return open(".rapport_db").read().strip()
    return os.environ.get("RAPPORT_DB", "default-tenant")


DB = _db()
SUB = os.environ.get("RAPPORT_SUB", "alex")


def _dump(o):
    return o.model_dump(mode="json", exclude_none=True) if hasattr(o, "model_dump") else o


# --------------------------------------------------------------------------
# A normalised message pulled from a HydraDB chunk.
# --------------------------------------------------------------------------
@dataclass
class Msg:
    person: str
    provider: str            # gmail | slack
    direction: str           # inbound (they→you) | outbound (you→them)
    created_at: str
    body: str
    who_from: str
    container: str           # subject or channel
    score: float = 0.0

    def as_dict(self):
        return asdict(self)


def _kv_lines(chunk_content: str) -> dict:
    """chunk_content is markdown 'key: value' lines under a '## Data' header."""
    out = {}
    for line in chunk_content.splitlines():
        if ":" in line and not line.strip().startswith("#"):
            k, v = line.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_chunk(ch: dict) -> Msg:
    md = ch.get("metadata", {}) or {}
    am = ch.get("additional_metadata", {}) or {}
    kv = _kv_lines(ch.get("chunk_content", "") or "")

    who_from = kv.get("from") or kv.get("author_name") or kv.get("author") or ""
    provider = str(md.get("provider") or am.get("app_provider") or "").lower()
    if provider == "google":
        provider = "gmail"

    direction = am.get("direction")
    if not direction:
        f = who_from.lower()
        is_owner = (f in OWNER_EMAILS or f in OWNER_SLACK or f in OWNER_NAMES
                    or any(o in f for o in OWNER_EMAILS))
        direction = "outbound" if is_owner else "inbound"

    return Msg(
        person=md.get("person") or am.get("person_name") or "Unknown",
        provider=provider or "?",
        direction=direction,
        created_at=am.get("created_at") or kv.get("created_at") or "",
        body=kv.get("body") or "",
        who_from=who_from,
        container=md.get("container") or kv.get("subject") or am.get("channel") or "",
        score=float(ch.get("relevancy_score") or ch.get("score") or 0.0),
    )


# --------------------------------------------------------------------------
# HydraDB access.
# --------------------------------------------------------------------------
class Rapport:
    def __init__(self, token: str | None = None, database: str | None = None,
                 sub: str | None = None):
        self.client = HydraDB(token=token or os.environ["HYDRA_DB_API_KEY"])
        self.db = database or DB
        self.sub = sub or SUB

    def _chunks(self, resp) -> list:
        r = _dump(resp)
        r = r.get("data", r) if isinstance(r, dict) else r
        if isinstance(r, dict):
            for k in ("chunks", "results"):
                if isinstance(r.get(k), list):
                    return r[k]
        return r if isinstance(r, list) else []

    def query(self, q: str, providers: list[str] | None = None, max_results: int = 25,
              mode: str = "thinking") -> list[Msg]:
        args = dict(database=self.db, sub_tenant_id=self.sub, query=q, type="knowledge",
                    query_apps=True, max_results=max_results, mode=mode, graph_context=True)
        if providers:
            args["metadata_filters"] = ({"provider": providers[0]} if len(providers) == 1
                                        else {"provider": providers})
        return [parse_chunk(ch) for ch in self._chunks(self.client.query(**args))]

    # -- deterministic enumeration (Recall stage) --------------------------
    # Semantic search is right for the trigger and the kill-shot, but building
    # a person's FULL timeline needs completeness, not relevance. So we list
    # every source and inspect it. Cached in-process; pass refresh=True to reload.
    _cache: list[Msg] | None = None

    def _source_ids(self) -> list[str]:
        ids, page = [], 1
        while True:
            resp = _dump(self.client.context.list(
                database=self.db, sub_tenant_id=self.sub, type="knowledge",
                page=page, page_size=100))
            resp = resp.get("data", resp) if isinstance(resp, dict) else resp
            items = next((v for v in (resp.values() if isinstance(resp, dict) else [])
                          if isinstance(v, list)), [])
            if not items:
                break
            for it in items:
                sid = (it.get("id") or it.get("source_id") or it.get("source_name")) \
                    if isinstance(it, dict) else None
                if sid:
                    ids.append(str(sid).removesuffix(".json"))
            if len(items) < 100:
                break
            page += 1
        return ids

    def _inspect(self, sid: str) -> Msg | None:
        resp = _dump(self.client.context.inspect(
            id=sid, database=self.db, sub_tenant_id=self.sub, mode="content"))
        d = resp.get("data", resp) if isinstance(resp, dict) else {}
        content = d.get("content")
        obj = json.loads(content) if isinstance(content, str) else (content or {})
        if not isinstance(obj, dict):
            return None
        af = obj.get("app_fields", {}) or {}
        tm = obj.get("tenant_metadata", {}) or {}
        dm = obj.get("document_metadata", {}) or {}
        provider = str(tm.get("provider") or obj.get("app_provider") or "").lower()
        if provider == "google":
            provider = "gmail"
        who = af.get("from") or af.get("author_name") or af.get("author") or ""
        direction = dm.get("direction")
        if not direction:
            f = who.lower()
            direction = "outbound" if (f in OWNER_EMAILS or f in OWNER_SLACK
                                       or f in OWNER_NAMES) else "inbound"
        body = af.get("body") or af.get("text") or ""
        if not body:
            return None
        return Msg(person=tm.get("person") or "Unknown", provider=provider or "?",
                   direction=direction,
                   created_at=dm.get("created_at") or af.get("created_at") or "",
                   body=body, who_from=who,
                   container=tm.get("container") or af.get("subject")
                   or dm.get("channel") or "")

    def all_messages(self, refresh: bool = False) -> list[Msg]:
        if self._cache is None or refresh:
            msgs = []
            for sid in self._source_ids():
                try:
                    m = self._inspect(sid)
                    if m:
                        msgs.append(m)
                except Exception:
                    continue
            self._cache = msgs
        return self._cache

    def history(self, person: str, providers: list[str] | None = None) -> list[Msg]:
        p = person.lower()
        msgs = [m for m in self.all_messages()
                if p in (m.person or "").lower() or p in (m.who_from or "").lower()]
        if providers:
            provs = {x.lower() for x in providers}
            msgs = [m for m in msgs if m.provider in provs]
        return sorted(msgs, key=lambda m: m.created_at)

    def people(self) -> list[str]:
        return sorted({m.person for m in self.all_messages()
                       if m.person and m.person != "Unknown"})


# --------------------------------------------------------------------------
# Deterministic extractors — operate on RETRIEVED text, not the seed file, so
# nothing is hardcoded. llm.py can override these with a Pipeshift model.
# --------------------------------------------------------------------------
DEADLINE_RE = re.compile(
    r"\b(?:by|before|no later than|due(?: by)?|on)\s+"
    r"(?:today|tonight|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"next week|this week|next month|end of (?:day|week|month|the \w+)|"
    r"q[1-4]|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}|"
    r"\w+day|\d{1,2}(?:st|nd|rd|th)?)"
    r"|\b(?:eod|eow|by eod|by eow|end of day|end of week|end of the day|end of the week)\b",
    re.I)

COMMIT_RE = re.compile(
    r"\b(i'?ll|we'?ll|i will|we will|i'?m going to|targeting|i'?ll get you|"
    r"you'?ll have|i'?ll send|we'?ll ship|i'?ll hold|by |decision to you)\b", re.I)

WAITING_RE = re.compile(
    r"\b(still waiting|following up|any (sense|update|word)|are we (still )?good|"
    r"can you (confirm|approve|send)|need (a )?(date|confirm|decision)|waiting is the hard|"
    r"blocking|been waiting|whenever you get)\b", re.I)

PREF_RE = re.compile(
    r"\b(prefer|rather|i don'?t (need|open)|never (open|read)|hate[s]?|"
    r"just (call|text) me|no (jargon|long)|async|ping me on slack|call me|"
    r"don'?t email|tl;dr|yes/no)\b", re.I)


def _first_name(full: str) -> str:
    return (full or "").split()[0] if full else ""


def extract_promises(history: list[Msg]) -> list[dict]:
    out = []
    for m in history:
        if m.direction == "outbound" and COMMIT_RE.search(m.body):
            dl = DEADLINE_RE.search(m.body)
            out.append({"text": m.body, "deadline": dl.group(0) if dl else None,
                        "when": m.created_at, "provider": m.provider,
                        "has_deadline": bool(dl)})
    out.sort(key=lambda p: (not p["has_deadline"], p["when"]))
    return out


def extract_open_asks(history: list[Msg]) -> list[dict]:
    out = []
    for m in history:
        if m.direction == "inbound" and WAITING_RE.search(m.body):
            out.append({"text": m.body, "when": m.created_at, "provider": m.provider,
                        "where": m.container})
    out.sort(key=lambda a: a["when"], reverse=True)
    return out


def extract_preferences(history: list[Msg]) -> list[dict]:
    seen, out = set(), []
    for m in history:
        if PREF_RE.search(m.body):
            key = m.body.lower()[:40]
            if key in seen:
                continue
            seen.add(key)
            out.append({"text": m.body, "provider": m.provider})
    return out
