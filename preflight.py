#!/usr/bin/env python3
"""Rapport preflight — run this before you demo.

Walks every component top to bottom and prints PASS / WARN / FAIL with a final
go/no-go. Safe to run repeatedly.

    python preflight.py             # core checks (fast)
    python preflight.py --cloud     # also test the RocketRide Cloud connection
    python preflight.py --person "Dana"
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys

try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

G, Y, R, B, X = "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[0m"
results: list[tuple[str, str, str]] = []   # (status, name, detail)


def check(name, fn, warn_only=False):
    try:
        ok, detail = fn()
        status = "PASS" if ok else ("WARN" if warn_only else "FAIL")
    except Exception as e:
        status, detail = ("WARN" if warn_only else "FAIL"), f"{type(e).__name__}: {e}"
    color = {"PASS": G, "WARN": Y, "FAIL": R}[status]
    print(f"  {color}{status:4}{X}  {name}" + (f"  {B}·{X} {detail}" if detail else ""))
    results.append((status, name, detail))
    return status == "PASS"


ap = argparse.ArgumentParser()
ap.add_argument("--cloud", action="store_true", help="test RocketRide Cloud connection")
ap.add_argument("--person", default="Priya")
args = ap.parse_args()
PERSON = args.person

print(f"\n{B}Rapport preflight{X}\n" + "─" * 60)

# ── 1. Environment & dependencies ────────────────────────────────────────
print(f"\n{B}1 · environment & dependencies{X}")
check("HYDRA_DB_API_KEY set",
      lambda: (bool(os.environ.get("HYDRA_DB_API_KEY")), ""))
check("hydra_db SDK importable",
      lambda: (bool(importlib.import_module("hydra_db")), ""))
check("fastapi + uvicorn importable",
      lambda: (bool(importlib.import_module("fastapi") and importlib.import_module("uvicorn")), ""))
check("requests importable (InsForge)",
      lambda: (bool(importlib.import_module("requests")), ""))
check("ANTHROPIC key for RocketRide agent",
      lambda: (os.environ.get("ROCKETRIDE_ANTHROPIC_KEY", "").startswith("sk-ant"),
               "used by the Cloud agent's Claude node"), warn_only=True)
check("RocketRide creds present",
      lambda: (bool(os.environ.get("ROCKETRIDE_APIKEY") or os.environ.get("ROCKETRIDE_AUTH")),
               os.environ.get("ROCKETRIDE_URI", "")), warn_only=True)

# ── 2. HydraDB: data & cross-source graph ────────────────────────────────
print(f"\n{B}2 · HydraDB — memory graph{X}")
import rap_core as core
rap = core.Rapport()

def c_db_reachable():
    dbs = core._dump(rap.client.databases.list())
    dbs = (dbs.get("data", dbs) or {}).get("databases", []) if isinstance(dbs, dict) else []
    return (rap.db in dbs or bool(dbs), f"db='{rap.db}' sub='{rap.sub}' visible={dbs}")

def c_data():
    msgs = rap.all_messages()
    provs = sorted({m.provider for m in msgs})
    return (len(msgs) >= 6 and {"gmail", "slack"} <= set(provs),
            f"{len(msgs)} messages across {provs}")

def c_cross_source():
    h = rap.history(PERSON)
    provs = sorted({m.provider for m in h})
    return (len(provs) >= 2, f"{PERSON}: {len(h)} msgs across {provs}")

check("database reachable", c_db_reachable)
check("seed data present (≥6 msgs, gmail+slack)", c_data)
check(f"cross-source resolution for {PERSON} ✦", c_cross_source)

# ── 3. Extraction quality ────────────────────────────────────────────────
print(f"\n{B}3 · extraction{X}")
def c_extract():
    h = rap.history(PERSON)
    pr = core.extract_promises(h); asks = core.extract_open_asks(h); prefs = core.extract_preferences(h)
    dated = [p for p in pr if p["has_deadline"]]
    return (bool(dated) and bool(asks) and bool(prefs),
            f"promises={len(pr)}(dated {len(dated)}) waiting={len(asks)} prefs={len(prefs)}")
check(f"promise/waiting/preference found for {PERSON}", c_extract)

# ── 4. The pipeline (rapport.run) ────────────────────────────────────────
print(f"\n{B}4 · pipeline — rapport.run(){X}")
import rapport
def c_pipeline():
    b = rapport.run(PERSON)
    r, ex, br = b["resolve"], b["extract"], b["brief"]
    ok = (r["cross_source"] and ex["promises"] and ex["open_asks"] and br["draft_reply"])
    return (bool(ok), f"cross={r['cross_source']} owe={len(ex['promises'])} "
                      f"waiting={len(ex['open_asks'])} draft={'yes' if br['draft_reply'] else 'no'}")
check("full briefing assembles", c_pipeline)

def c_triage():
    rows = rapport.triage()
    top = rows[0] if rows else {}
    return (len(rows) >= 1 and top.get("score", 0) > 0,
            f"{len(rows)} need you; top: {top.get('person')} ({top.get('reason')})")
check("triage ranks who needs you now", c_triage)

def c_killshot():
    both = rapport.run(PERSON)
    gmail = rapport.run(PERSON, providers=["gmail"])
    # scoping to gmail should drop the slack 'waiting' messages
    dropped = len(gmail["extract"]["open_asks"]) < len(both["extract"]["open_asks"]) \
        or not gmail["resolve"]["cross_source"]
    return (dropped, f"all-sources waiting={len(both['extract']['open_asks'])} → "
                     f"gmail-only waiting={len(gmail['extract']['open_asks'])}")
check("kill-shot: answer degrades on one source", c_killshot)

# ── 5. Demo UI wiring ────────────────────────────────────────────────────
print(f"\n{B}5 · demo UI{X}")
def c_ui_files():
    return (os.path.exists(os.path.join(os.path.dirname(__file__), "ui", "index.html")),
            "ui/index.html present")
def c_ui_import():
    s = importlib.import_module("serve")
    ppl = s.people()["people"]
    return (PERSON.split()[0] in " ".join(ppl), f"/api/people → {ppl}")
check("UI file present", c_ui_files)
check("serve.py endpoints work", c_ui_import)

# ── 6. InsForge backend ──────────────────────────────────────────────────
print(f"\n{B}6 · InsForge{X}")
import insforge_store as store
def c_insforge():
    if not store.enabled():
        return (True, "not configured → graceful fallback (intent defaults, no-op writes)")
    intent = store.get_intent()
    return (bool(intent), f"intent live: {intent}")
check("InsForge reachable or graceful", c_insforge, warn_only=not store.enabled())

# ── 7. RocketRide Cloud (optional) ───────────────────────────────────────
if args.cloud:
    print(f"\n{B}7 · RocketRide Cloud{X}")
    def c_cloud():
        import asyncio
        from rocketride import RocketRideClient
        uri = os.environ.get("ROCKETRIDE_URI", "https://api.rocketride.ai")
        key = os.environ.get("ROCKETRIDE_APIKEY") or os.environ.get("ROCKETRIDE_AUTH")
        async def go():
            async with RocketRideClient(uri=uri, auth=key) as c:
                return c.get_connection_info()
        info = asyncio.run(go())
        return (bool(info.get("connected") or info.get("uri")), f"connected: {info.get('uri')}")
    check("connects to api.rocketride.ai", c_cloud)
else:
    print(f"\n{B}7 · RocketRide Cloud{X}\n  {Y}SKIP{X}  pass --cloud to test "
          "(also demo via the VS Code Run panel)")

# ── Verdict ──────────────────────────────────────────────────────────────
print("\n" + "─" * 60)
n_fail = sum(s == "FAIL" for s, _, _ in results)
n_warn = sum(s == "WARN" for s, _, _ in results)
n_pass = sum(s == "PASS" for s, _, _ in results)
print(f"  {G}{n_pass} pass{X}  {Y}{n_warn} warn{X}  {R}{n_fail} fail{X}")
if n_fail == 0:
    print(f"\n  {B}{G}GO{X} — every critical piece works. You're demo-ready.")
    if n_warn:
        print(f"  {Y}(warnings are optional integrations; the core demo runs without them.){X}")
else:
    print(f"\n  {B}{R}NOT READY{X} — {n_fail} critical check(s) failed above. Fix those first.")
    for s, name, detail in results:
        if s == "FAIL":
            print(f"    {R}·{X} {name}: {detail}")
sys.exit(1 if n_fail else 0)
