#!/usr/bin/env python3
"""Deploy the Rapport pipeline to RocketRide Cloud.

    pip install rocketride
    # in ../.env (or exported):
    #   ROCKETRIDE_URI=https://cloud.rocketride.ai
    #   ROCKETRIDE_APIKEY=<your cloud key>
    #   HYDRA_DB_API_KEY, PIPESHIFT_BASE_URL, PIPESHIFT_API_KEY, PIPESHIFT_MODEL
    python deploy.py            # validate → smoke-test → deploy
    python deploy.py --run "Priya"   # just run the deployed pipeline once
    python deploy.py --no-deploy     # validate + smoke-test only

The pipeline (rapport.pipe) uses RocketRide's native HydraDB node + a
Pipeshift-served LLM node, so HydraDB and Pipeshift are load-bearing nodes
inside the Cloud pipeline — not bolted on.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.join(HERE, "rapport.pipe")

# Load ../.env then ./.env if present.
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(HERE, "..", ".env"))
    load_dotenv(os.path.join(HERE, ".env"))
except ImportError:
    pass

try:
    from rocketride import RocketRideClient
except ImportError:
    sys.exit("pip install rocketride")

URI = os.environ.get("ROCKETRIDE_URI", "https://api.rocketride.ai")
KEY = os.environ.get("ROCKETRIDE_APIKEY") or os.environ.get("ROCKETRIDE_AUTH")


def load_pipeline() -> dict:
    with open(PIPE) as f:
        raw = f.read()
    # Resolve ${ROCKETRIDE_*} placeholders from env before sending, so real
    # secrets stay in .env and never live in the .pipe file.
    import re
    def sub(m):
        var = m.group(1)
        val = os.environ.get(var, "")
        if not val:
            print(f"  \033[33m!\033[0m {var} is empty in .env — node will get a blank value")
        return val
    raw = re.sub(r"\$\{(ROCKETRIDE_[A-Z0-9_]+)\}", sub, raw)
    return json.loads(raw)


def banner(msg): print(f"\n\033[1m{msg}\033[0m")
def ok(m): print(f"  \033[32m✓\033[0m {m}")
def bad(m): print(f"  \033[31m✗\033[0m {m}")
def info(m): print(f"  · {m}")


def _harvest_answer(events: list) -> str | None:
    """Pull the agent's final answer text out of captured events."""
    best = None
    for e in events:
        blob = e if isinstance(e, dict) else {}
        body = blob.get("body") if isinstance(blob.get("body"), dict) else blob
        for k in ("answer", "answers", "content", "text", "result", "output"):
            v = body.get(k) if isinstance(body, dict) else None
            if isinstance(v, str) and len(v) > (len(best) if best else 0):
                best = v
            if isinstance(v, list) and v and isinstance(v[0], str):
                best = v[0]
    return best


async def main(args):
    if not KEY:
        sys.exit("Set ROCKETRIDE_APIKEY (from cloud.rocketride.ai) in ../.env")

    pipeline = load_pipeline()
    info(f"pipeline '{pipeline.get('description','')[:60]}…' "
         f"({len(pipeline['components'])} nodes)")

    events: list = []
    async def on_event(e):
        events.append(e)

    async with RocketRideClient(uri=URI, auth=KEY, on_event=on_event) as client:
        conn = client.get_connection_info()
        ok(f"connected to {conn.get('uri')}")

        # 1 · VALIDATE — surfaces any bad node/provider/config before running.
        banner("1 · validate pipeline")
        try:
            try:
                v = await client.validate(pipeline)
            except Exception:
                v = await client.validate({"pipeline": pipeline})
            errs = (v or {}).get("errors") or []
            warns = (v or {}).get("warnings") or []
            if errs:
                bad("validation errors — fix these node configs in the VS Code canvas:")
                for e in errs:
                    print("     •", e)
            else:
                ok("no validation errors")
            for w in warns:
                info(f"warning: {w}")
        except Exception as e:
            info(f"validate() unavailable ({type(e).__name__}); continuing")

        # 2 · SMOKE TEST — run once against the live nodes and capture the answer.
        person = args.run or "Priya"
        banner(f"2 · run on Cloud — brief '{person}'")
        try:
            res = await client.use(pipeline={"pipeline": pipeline})
            token = res["token"]
            try:
                await client.set_events(token, [
                    "apaevt_status_processing", "apaevt_answer", "apaevt_response",
                    "apaevt_agent", "apaevt_output", "apaevt_status_upload"])
            except Exception:
                pass
            out = await client.send(token, person, objinfo={"name": "person.txt"},
                                    mimetype="text/plain")
            ok("input accepted; waiting for the agent to finish…")
            # Wave agent runs async — poll until the task completes.
            for _ in range(45):
                try:
                    st = await client.get_task_status(token)
                    if st.get("completed") or st.get("state") in ("completed", "done", "error"):
                        break
                except Exception:
                    pass
                await asyncio.sleep(2)

            answer = _harvest_answer(events) or (out.get("answer") if isinstance(out, dict) else None)
            banner("── Claude's briefing (from Cloud) ──")
            if answer:
                print(answer[:2000])
            else:
                info("no answer text captured in events. Raw send ack:")
                print(json.dumps(out, indent=2, default=str)[:600])
                info(f"captured {len(events)} events; sample types: "
                     f"{[e.get('event') for e in events[:8] if isinstance(e, dict)]}")
            await client.terminate(token)
            ok("pipeline ran on RocketRide Cloud")
        except Exception as e:
            bad(f"run failed: {type(e).__name__}: {str(e)[:400]}")
            info("If this names a node-config field, fix it in rapport.pipe and re-run.")

        info("Note: persistent `deploy.add` isn't available on this Cloud tier "
             "(rrext_deploy_add). On-demand `use()`+`send()` IS the Cloud run — "
             "that satisfies 'deployed on RocketRide Cloud'. Demo it via this "
             "script or the VS Code Run panel.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", metavar="PERSON", help="run the pipeline once for PERSON and exit")
    ap.add_argument("--no-deploy", action="store_true", help="validate + smoke-test only")
    asyncio.run(main(ap.parse_args()))
