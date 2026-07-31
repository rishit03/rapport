#!/usr/bin/env python3
"""Rapport — the pipeline.

Five stages, exactly as deployed on RocketRide:
    Trigger → Resolve → Recall → Extract → Brief

Usage:
    python rapport.py "Priya"          # human-readable briefing
    python rapport.py "Priya" --json   # machine-readable (what the API returns)
    python rapport.py --list           # who Rapport knows

The function `run(person)` is the deployable unit: pure, JSON in/out.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

import rap_core as core
import llm
import insforge_store as store

C = {"b": "\033[1m", "d": "\033[2m", "g": "\033[32m", "y": "\033[33m",
     "c": "\033[36m", "r": "\033[31m", "_": "\033[0m"}


# --------------------------------------------------------------------------
# The pipeline
# --------------------------------------------------------------------------
def run(person: str, providers: list[str] | None = None) -> dict:
    rap = core.Rapport()

    # 0 · INTENT — InsForge configures how the agent behaves for THIS user.
    intent = store.get_intent()

    # 1 · TRIGGER — a name (in production: an inbound message's sender).
    trigger = {"person": person, "at": datetime.now(timezone.utc).isoformat()}

    # 2+3 · RESOLVE + RECALL — build the full cross-source timeline with them.
    history = rap.history(person, providers=providers)
    sources = sorted({m.provider for m in history})
    canonical = history[0].person if history else person
    resolve = {"canonical_name": canonical, "sources": sources,
               "cross_source": len(sources) >= 2, "message_count": len(history)}
    recall = [{"provider": m.provider, "direction": m.direction, "when": m.created_at,
               "where": m.container, "body": m.body} for m in history]

    # 4 · EXTRACT — promises you owe, their open asks, their preferences.
    promises = core.extract_promises(history)
    asks = core.extract_open_asks(history)
    prefs = core.extract_preferences(history)

    # Intent shapes the output: if the org only counts DATED commitments as
    # owed, drop undated ones from "you owe". (Changing the InsForge row changes
    # this — no code edit.)
    owed = [p for p in promises if p["has_deadline"]] if intent.get(
        "promise_needs_deadline") else promises

    # 5 · BRIEF — the card + a ready draft that honours promise + preference.
    first = canonical.split()[0] if canonical else person
    summary = llm.summarize_relationship(first, history, owed, asks, prefs)
    draft = llm.draft_reply(first, owed, prefs, asks) if (owed or asks) else None

    result = {
        "trigger": trigger,
        "resolve": resolve,
        "recall": recall,
        "extract": {"promises": owed, "open_asks": asks, "preferences": prefs},
        "brief": {"headline": summary, "draft_reply": draft},
        "intent": intent,
        "model": llm.MODEL,
    }

    # 6 · PERSIST — profile + ledger to InsForge (silent no-op if unconfigured).
    try:
        store.upsert_person(canonical, preferences=[p["text"] for p in prefs])
        store.log_briefing(canonical, sources, resolve["cross_source"],
                           len(owed), len(asks), bool(draft), summary)
    except Exception:
        pass

    return result


# --------------------------------------------------------------------------
# Pretty print (the demo view)
# --------------------------------------------------------------------------
def show(b: dict) -> None:
    r, ex, br = b["resolve"], b["extract"], b["brief"]
    name = r["canonical_name"]
    print(f"\n{C['b']}╭─ RAPPORT · {name} {C['_']}")
    badge = (f"{C['g']}✦ resolved across {', '.join(r['sources'])}{C['_']}"
             if r["cross_source"] else f"{C['y']}single source: {r['sources']}{C['_']}")
    print(f"{C['b']}│{C['_']}  {badge}   {C['d']}{r['message_count']} messages{C['_']}")
    print(f"{C['b']}│{C['_']}  {br['headline']}")

    if ex["promises"]:
        print(f"{C['b']}│{C['_']}\n{C['b']}│  You owe {name.split()[0]}:{C['_']}")
        for p in ex["promises"]:
            dl = f"  {C['r']}⏰ {p['deadline']}{C['_']}" if p["has_deadline"] else ""
            print(f"{C['b']}│{C['_']}    • {p['text'][:88]}{dl}")

    if ex["open_asks"]:
        print(f"{C['b']}│{C['_']}\n{C['b']}│  They're waiting ({len(ex['open_asks'])}×):{C['_']}")
        for a in ex["open_asks"][:3]:
            print(f"{C['b']}│{C['_']}    • {C['d']}[{a['provider']}]{C['_']} {a['text'][:80]}")

    if ex["preferences"]:
        print(f"{C['b']}│{C['_']}\n{C['b']}│  How they like to work:{C['_']}")
        for p in ex["preferences"][:2]:
            print(f"{C['b']}│{C['_']}    • {p['text'][:84]}")

    if br["draft_reply"]:
        print(f"{C['b']}│{C['_']}\n{C['b']}│  {C['c']}Draft reply (honours the above):{C['_']}")
        for line in br["draft_reply"].splitlines():
            print(f"{C['b']}│{C['_']}    {C['c']}{line}{C['_']}")
    print(f"{C['b']}╰─{C['_']}  {C['d']}model={b['model']}{C['_']}\n")


def _days_since(iso: str) -> int | None:
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - t).days
    except Exception:
        return None


def triage(providers: list[str] | None = None) -> list[dict]:
    """The anticipatory view: everyone who needs you, ranked by urgency.

    Reuses ONE Rapport instance (messages cached) so this stays fast. Urgency
    weighs open promises with deadlines, how long people have been waiting, and
    whether the relationship spans both sources.
    """
    rap = core.Rapport()
    intent = store.get_intent()
    rows = []
    for name in rap.people():
        h = rap.history(name, providers=providers)
        if not h:
            continue
        promises = core.extract_promises(h)
        asks = core.extract_open_asks(h)
        owed = [p for p in promises if p["has_deadline"]] if intent.get(
            "promise_needs_deadline") else promises
        sources = sorted({m.provider for m in h})
        # oldest still-open ask drives "how long they've been waiting"
        waited = max((d for a in asks if (d := _days_since(a["when"])) is not None),
                     default=0)
        score = (len(asks) * 3 + (4 if owed and asks else 0)
                 + (3 if waited >= 14 else 1 if waited >= 5 else 0)
                 + (2 if len(sources) >= 2 else 0))
        if score == 0 and not owed:
            continue
        # one-line reason
        bits = []
        if owed:
            dl = owed[0].get("deadline")
            bits.append(f"you owe them{f' ({dl})' if dl else ''}")
        if asks:
            bits.append(f"waiting {waited}d" if waited else "waiting on you")
        reason = " · ".join(bits) or "loose thread"
        rows.append({
            "person": name, "sources": sources, "cross_source": len(sources) >= 2,
            "owe": len(owed), "deadline": (owed[0].get("deadline") if owed else None),
            "waiting": len(asks), "days_waiting": waited, "score": score,
            "reason": reason,
        })
    rows.sort(key=lambda r: -r["score"])
    return rows


def who() -> list[str]:
    return core.Rapport().people()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("person", nargs="?", help="who you're about to talk to")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list", action="store_true", help="who Rapport knows")
    ap.add_argument("--triage", action="store_true", help="who needs you now, ranked")
    ap.add_argument("--source", action="append", help="scope to gmail/slack (repeatable)")
    a = ap.parse_args()

    if a.list:
        print("Rapport knows:", ", ".join(who()))
        return
    if a.triage:
        rows = triage(providers=a.source)
        print(f"\n{C['b']}Who needs you now{C['_']}\n" + "─" * 48)
        for r in rows:
            flag = f"{C['r']}⏰{C['_']}" if r["deadline"] else "  "
            src = f"{C['g']}✦{C['_']}" if r["cross_source"] else " "
            print(f"  {flag}{src} {C['b']}{r['person']:16}{C['_']} "
                  f"{C['d']}{r['reason']}{C['_']}")
        return
    if not a.person:
        ap.error("give a name, e.g.  python rapport.py \"Priya\"")

    b = run(a.person, providers=a.source)
    if a.json:
        print(json.dumps(b, indent=2))
    else:
        show(b)


if __name__ == "__main__":
    main()
