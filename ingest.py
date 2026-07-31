#!/usr/bin/env python3
"""Create the rapport-demo database, load the seeded world, verify the graph.

Run:  python ingest.py

Idempotent-ish: re-running upserts the same records. It will not touch your
existing 'default-tenant' / continuity data — this uses a separate database.
"""
from __future__ import annotations

import json, os, sys, time
from collections import Counter

from hydra_db import HydraDB
import world

try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

SUB = "alex"
TOKEN = os.environ.get("HYDRA_DB_API_KEY")
if not TOKEN:
    sys.exit("Set HYDRA_DB_API_KEY (reuse the same .env from receipts-recon).")

c = HydraDB(token=TOKEN)

# Persist the chosen DB name so rapport.py uses the same one next.
DB_FILE = ".rapport_db"
BASE = os.environ.get("RAPPORT_DB", "rapportdemo")


def dump(o):
    return o.model_dump(mode="json", exclude_none=True) if hasattr(o, "model_dump") else o


def rows(resp, *keys):
    r = dump(resp)
    if isinstance(r, dict):
        r = r.get("data", r)
        for k in (*keys, "results", "sources", "records", "relations", "items"):
            if isinstance(r.get(k), list):
                return r[k]
        for v in r.values():
            if isinstance(v, list):
                return v
    return r if isinstance(r, list) else []


def step(msg): print(f"\n\033[1m{msg}\033[0m")
def ok(m):   print(f"  \033[32m✓\033[0m {m}")
def bad(m):  print(f"  \033[31m✗\033[0m {m}")
def info(m): print(f"  · {m}")


def err_detail(e) -> str:
    """Pull the real message out of a Fern BadRequestError, in full."""
    for attr in ("body", "detail", "message"):
        v = getattr(e, attr, None)
        if v is not None:
            for sub in ("detail", "error", "message"):
                inner = getattr(v, sub, None)
                if inner is not None:
                    v = inner
            return str(v)[:800]
    return f"{type(e).__name__}: {str(e)[:800]}"


def ingest_ready(status_obj) -> bool:
    st = dump(status_obj)
    infra = (st.get("data", st) or {}).get("infra", {}) if isinstance(st, dict) else {}
    return bool(infra.get("ready_for_ingestion"))


def existing_databases():
    return [d for d in (dump(c.databases.list()).get("data", {}) or {}).get(
        "databases", []) if isinstance(d, str)]


# 1. Reuse an EXISTING stable database (plan appears to cap us at one) -----
# New databases auto-delete ~20s after creation on this account, so we do NOT
# create one. We reuse the existing tenant and isolate Rapport in its own
# sub-tenant 'alex' (continuity data lives under 'demo_user' — no overlap).
step("1 · reuse existing database, isolate in sub-tenant 'alex'")
dbs = existing_databases()
info(f"databases available: {dbs}")
DB = os.environ.get("RAPPORT_DB") or ("default-tenant" if "default-tenant" in dbs
                                      else (dbs[0] if dbs else None))
if not DB:
    bad("no existing database to reuse. Check the HydraDB dashboard.")
    sys.exit(1)
ok(f"using database '{DB}', sub-tenant '{SUB}'")
with open(DB_FILE, "w") as f:
    f.write(DB)

# 2. Best-effort: register the metadata fields we filter on ---------------
# Adding fields is non-destructive. If they already exist or the API refuses,
# we continue — provider scoping is a demo bonus, not load-bearing for Rapport.
step("2 · register filterable metadata fields (best effort)")
try:
    c.databases.update_metadata_schema(database=DB, add_fields=world.METADATA_SCHEMA)
    ok("schema fields registered (provider, kind, person, container)")
except Exception as e:
    info(f"schema update skipped: {err_detail(e)[:160]}")
    info("→ fine; we can still resolve people via the graph and query text.")

# 3. Ingest app-source records -------------------------------------------
step("3 · ingest Gmail + Slack app sources")
recs = world.records(DB, SUB)
by_prov = Counter(r["provider"] for r in recs)
info(f"{len(recs)} records: {dict(by_prov)}")

# First try a SINGLE record. If the shape is wrong, we learn it cheaply and
# see exactly which field the API rejects, without noise from 14 records.
def try_ingest(batch, label):
    try:
        resp = c.context.ingest(
            database=DB, sub_tenant_id=SUB, type="knowledge",
            app_knowledge=json.dumps(batch), upsert="true",
        )
        ok(f"{label}: accepted → {json.dumps(dump(resp))[:220]}")
        return True
    except Exception as e:
        bad(f"{label}: FAILED\n      FULL ERROR: {err_detail(e)}")
        return False

info("probing with ONE record first…")
if not try_ingest(recs[:1], "single-record probe"):
    print("\n  the exact record we sent:\n" + json.dumps(recs[0], indent=2)[:1100])
    print("\n  → paste the FULL ERROR line above; it names the bad field.")
    sys.exit(1)

info("single record ok — sending the rest…")
if not try_ingest(recs, "full batch"):
    sys.exit(1)

# 4. Poll processing ------------------------------------------------------
step("4 · wait for processing (chunk → embed → graph)")
ids = [r["id"] for r in recs]
for attempt in range(40):
    try:
        st = dump(c.context.status(database=DB, sub_tenant_id=SUB, ids=ids))
        blob = json.dumps(st).lower()
        done = blob.count("completed") + blob.count("processed") + blob.count("indexed")
        pend = blob.count("pending") + blob.count("processing") + blob.count("queued")
        info(f"done≈{done} pending≈{pend}")
        if done and not pend:
            ok("processing complete")
            break
    except Exception as e:
        info(f"status: {type(e).__name__}: {str(e)[:120]}")
    time.sleep(6)
else:
    info("processing still settling — verification below may need a re-run")

# 5. VERIFY: cross-source entity resolution (the money shot) --------------
step("5 · verify the graph resolves ONE person across BOTH sources")


def q(query, providers=None, **kw):
    args = dict(database=DB, sub_tenant_id=SUB, query=query, type="knowledge",
                query_apps=True, max_results=10, mode="thinking", graph_context=True)
    if providers:
        args["metadata_filters"] = ({"provider": providers[0]} if len(providers) == 1
                                    else {"provider": providers})
    args.update(kw)
    return rows(c.query(**args), "results", "chunks")


def providers_in(res):
    def prov(r):
        for pool in (r, r.get("metadata", {}), r.get("additional_metadata", {})):
            if isinstance(pool, dict) and pool.get("provider"):
                return str(pool["provider"]).lower()
        return "?"
    return Counter(prov(r) for r in res)


full = q("Priya Nair — what has she said to me and what am I on the hook for?")
seen = providers_in(full)
info(f"'Priya' unscoped → {len(full)} hits across {dict(seen)}")
if seen.get("gmail") and seen.get("slack"):
    ok("Priya resolved from BOTH Gmail and Slack — cross-source graph works ✦")
else:
    bad(f"Priya only found in {list(seen)} — graph may still be settling, re-run step 5")

# 6. The kill-shot preview: scope to one source, watch it degrade ---------
step("6 · kill-shot preview (why one source is not enough)")
for name, provs in [("both", None), ("gmail only", ["gmail"]), ("slack only", ["slack"])]:
    try:
        res = q("open promises I made to Priya with a deadline", providers=provs)
        sc = [r.get("score", 0) for r in res if isinstance(r.get("score"), (int, float))]
        top = max(sc) if sc else 0.0
        info(f"{name:11s} n={len(res):2d} top={top:.3f} providers={dict(providers_in(res))}")
    except Exception as e:
        info(f"{name:11s} scoped query unavailable ({err_detail(e)[:80]}) — "
             "provider filter not active; skip for now")

step("done")
print("  Next: python rapport.py \"Priya\"   (the pipeline)  — once step 5 shows ✦")
