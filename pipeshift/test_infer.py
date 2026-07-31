#!/usr/bin/env python3
"""Prove Pipeshift inference end-to-end and time it.

Pulls a person's real cross-source history from HydraDB, sends it to the
Pipeshift-served model, prints the JSON briefing and the latency. This is the
"utilize Pipeshift for inference" evidence + the number for your speed slide.

    # in ../.env:
    #   RAPPORT_MODEL=pipeshift
    #   PIPESHIFT_BASE_URL=<openai-compatible url from your Pipeshift deployment>
    #   PIPESHIFT_API_KEY=<...>
    #   PIPESHIFT_MODEL=<model id you deployed>
    python test_infer.py "Priya"
"""
import os, sys, time, json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import rap_core as core
import llm

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
except ImportError:
    pass

person = sys.argv[1] if len(sys.argv) > 1 else "Priya"

if llm.MODEL != "pipeshift":
    print("Set RAPPORT_MODEL=pipeshift in ../.env first "
          f"(currently '{llm.MODEL}').")
    sys.exit(1)
for v in ("PIPESHIFT_BASE_URL", "PIPESHIFT_API_KEY", "PIPESHIFT_MODEL"):
    if not os.environ.get(v):
        print(f"Missing {v} in ../.env (get it from your Pipeshift deployment).")
        sys.exit(1)

print(f"model = {os.environ['PIPESHIFT_MODEL']} @ {os.environ['PIPESHIFT_BASE_URL']}\n")

rap = core.Rapport()
history = rap.history(person)
print(f"recalled {len(history)} messages for {person} "
      f"across {sorted({m.provider for m in history})}\n")

t0 = time.time()
try:
    brief = llm.brief_via_model(person, history)
except Exception as e:
    print(f"Pipeshift call failed: {type(e).__name__}: {e}")
    sys.exit(1)
dt = (time.time() - t0) * 1000

print(json.dumps(brief, indent=2, ensure_ascii=False))
print(f"\n⏱  {dt:.0f} ms on Pipeshift  ·  specialized in-one-shot briefing")
