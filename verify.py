#!/usr/bin/env python3
"""Confirm the graph resolves people across BOTH sources. Run after ingest.py.

This is also the seed of the pipeline's Resolve+Recall stages, so it's not
throwaway — rapport.py will reuse this query shape.
"""
from __future__ import annotations
import json, os
from collections import Counter
from hydra_db import HydraDB

try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

DB = open(".rapport_db").read().strip() if os.path.exists(".rapport_db") else \
    os.environ.get("RAPPORT_DB", "default-tenant")
SUB = "alex"
c = HydraDB(token=os.environ["HYDRA_DB_API_KEY"])


def dump(o):
    return o.model_dump(mode="json", exclude_none=True) if hasattr(o, "model_dump") else o


def rows(resp):
    r = dump(resp)
    if isinstance(r, dict):
        r = r.get("data", r)
        for k in ("results", "chunks", "sources", "records", "items"):
            if isinstance(r.get(k), list):
                return r[k]
        for v in r.values():
            if isinstance(v, list):
                return v
    return r if isinstance(r, list) else []


def q(query, providers=None, max_results=12):
    args = dict(database=DB, sub_tenant_id=SUB, query=query, type="knowledge",
                query_apps=True, max_results=max_results, mode="thinking",
                graph_context=True)
    if providers:
        args["metadata_filters"] = ({"provider": providers[0]} if len(providers) == 1
                                    else {"provider": providers})
    return rows(c.query(**args))


def prov(r):
    for pool in (r, r.get("metadata", {}), r.get("additional_metadata", {})):
        if isinstance(pool, dict) and pool.get("provider"):
            return str(pool["provider"]).lower()
    return "?"


def body(r, n=120):
    for pool in (r.get("fields", {}), r, r.get("metadata", {})):
        for k in ("body", "subject", "text", "chunk"):
            v = pool.get(k) if isinstance(pool, dict) else None
            if isinstance(v, str) and v.strip():
                return v.strip()[:n]
    return json.dumps(r)[:n]


print(f"database={DB} sub_tenant={SUB}\n")

print("── Q: everything about Priya, across sources ──")
res = q("Priya Nair — what has she said to me and what am I on the hook for?")
tally = Counter(prov(r) for r in res)
for r in res[:10]:
    print(f"  [{prov(r):5s}] {body(r)!r}")
print(f"\n  provider tally: {dict(tally)}")
if tally.get("gmail") and tally.get("slack"):
    print("  \033[1;32m✦ Priya resolved from BOTH Gmail and Slack — the graph works.\033[0m")
else:
    print(f"  \033[33m! only {list(tally)} — wait 20s for indexing and re-run.\033[0m")

print("\n── Q: who am I on the hook for right now? ──")
for r in q("open promises and commitments I made with a deadline", max_results=8):
    print(f"  [{prov(r):5s}] {body(r, 100)!r}")

print("\n── kill-shot preview (provider scoping; may be inactive) ──")
for name, provs in [("both", None), ("gmail", ["gmail"]), ("slack", ["slack"])]:
    try:
        res = q("the three bullets I promised Priya by Friday", providers=provs, max_results=8)
        print(f"  {name:6s} n={len(res)} providers={dict(Counter(prov(r) for r in res))}")
    except Exception as e:
        print(f"  {name:6s} scoping inactive ({type(e).__name__})")
