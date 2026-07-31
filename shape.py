#!/usr/bin/env python3
"""Dump ONE full query-result record + one fetched source, so we know exactly
where the body text lives before writing the pipeline's extractor."""
import json, os
from hydra_db import HydraDB
try:
    from dotenv import load_dotenv; load_dotenv()
except ImportError:
    pass

DB = open(".rapport_db").read().strip() if os.path.exists(".rapport_db") else "default-tenant"
SUB = "alex"
c = HydraDB(token=os.environ["HYDRA_DB_API_KEY"])
dump = lambda o: o.model_dump(mode="json", exclude_none=True) if hasattr(o, "model_dump") else o

res = dump(c.query(database=DB, sub_tenant_id=SUB, query="Priya three bullets Friday",
                   type="knowledge", query_apps=True, max_results=2, mode="thinking",
                   graph_context=True))
res = res.get("data", res)
print("=== TOP-LEVEL KEYS:", list(res.keys()) if isinstance(res, dict) else type(res))
results = next((v for v in (res.values() if isinstance(res, dict) else []) if isinstance(v, list)), [])
print(f"=== {len(results)} results; FIRST RECORD IN FULL:")
print(json.dumps(results[0], indent=2)[:2500] if results else "none")

# Try fetching the source content directly for the same id.
if results:
    sid = results[0].get("source_id") or results[0].get("id") or results[0].get("chunk_uuid")
    print(f"\n=== fetch/content for source_id={sid}")
    try:
        fc = dump(c.context.inspect(id=sid, database=DB, sub_tenant_id=SUB, mode="content"))
        print(json.dumps(fc, indent=2)[:1200])
    except Exception as e:
        print("inspect err:", type(e).__name__, str(e)[:200])
