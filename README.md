# Rapport

### ▶︎ Try it live: **https://web-production-8a0ad.up.railway.app/**

No setup — open the link, click **Priya**, and flip the source toggle to watch it break.

---

**Never walk into a conversation cold.**

Rapport is a relationship-memory agent. The moment someone messages you — or
you're about to reply — it surfaces *who they are*, your whole history with
them, **what you promised and haven't delivered**, and *how they like to be
dealt with* — assembled live from your Gmail and Slack at once. Then it drafts
the reply that keeps the promise and honours the preference.

The lovable moment: *"it remembered the thing I forgot, and it already wrote the
reply."*

---

## The 90-second demo

0. **The open.** Launch the app — it lands on **"Who needs you now"**: everyone
   waiting on you, ranked. *"Rapport starts my day by telling me who I've left
   hanging. Priya's at the top — 42 days waiting."* Click her.
1. **"Every relationship has loose threads. Rapport keeps them for you."**
2. The briefing card loads live from HydraDB:
   - ✦ **resolved across gmail + slack** — one person, two sources
   - **You owe Priya:** *"the three bullets, by Friday"* ⏰
   - **They're waiting (2×):** her two Slack chases — *"blocking the handoff"*
   - **How they like to work:** *prefers async, no call*
   - **Draft reply** that delivers the bullets and says "keeping it async"
3. **The break.** Toggle to **Gmail only** → "They're waiting" empties, red
   banner: *you can't see she's chasing you on Slack.* Toggle **Slack only** →
   the promise vanishes: *no deadline, no proof.* The briefing only exists in
   the **join**.
4. **"This runs as a live agent pipeline on RocketRide Cloud, with Claude
   reasoning over a HydraDB people-graph, and its behaviour is configured in
   InsForge."**

---

## Architecture — every sponsor tech is load-bearing

```
  Gmail ─┐
         ├─▶  HydraDB people-graph  ─▶  Rapport pipeline  ─▶  Briefing + draft
  Slack ─┘   (one human, resolved         (5 stages)
              across both sources)
```

**HydraDB — the memory.** Both sources sync into one context graph. HydraDB
resolves `U_PRIYA` (Slack) and `priya@lumen.so` (Gmail) into a single person —
the thing a plain vector DB cannot do, and the reason the briefing is possible.
Kill either source and the answer degrades or vanishes (the demo's break step).
*(`rap_core.py`, `ingest.py`, seeded by `world.py`.)*

**RocketRide Cloud — the runtime.** The agent is a 6-node pipeline
(`rocketride/rapport.pipe`) deployed and run on `api.rocketride.ai`:
`webhook → RocketRide-Wave agent (Claude + HydraDB tool + memory) → response`.
It uses RocketRide's *native* HydraDB node and Anthropic node — not bolted on.
*(`rocketride/deploy.py`.)*

**Claude (Anthropic) — the reasoning.** Claude Sonnet 4.6 is the agent's brain:
it plans the `recall_memory` call, reads the cross-source history, and
synthesises the structured briefing. Wired as RocketRide's `llm_anthropic` node
and available locally via `llm.py`.

**InsForge — the intent + lifecycle.** The `rapport_intent` row *configures the
agent*: flip `promise_needs_deadline` and Rapport changes what counts as "owed"
— no code edit. Person profiles and a briefing ledger persist across sessions.
*(`insforge_store.py`, `insforge/migrations/001_rapport.sql`.)*

> Pipeshift was in the generic problem-statement's tech list but is **not**
> required for this event (confirmed in the hackathon Discord), so it's out of
> scope. The seam is kept (`llm.py`, optional `pipeshift/`) if ever needed.

---

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env            # add HYDRA_DB_API_KEY (+ RocketRide/Anthropic/InsForge as available)

python ingest.py               # load the demo world into HydraDB (once)
python verify.py               # confirm cross-source resolution (look for ✦)

python serve.py                # → http://localhost:8000   (the demo UI)
# or the terminal briefing:
python rapport.py "Priya"
```

RocketRide Cloud pipeline: `python rocketride/deploy.py` (or run
`rocketride/rapport.pipe` in the RocketRide VS Code extension).
InsForge backend: see `insforge/README.md`.

---

## What's in here

| Path | What |
|---|---|
| `world.py` | The authored demo world (Alex + 6 contacts, planted moments) |
| `ingest.py` / `verify.py` | Load into HydraDB; confirm the cross-source graph |
| `rap_core.py` | HydraDB access + deterministic promise/preference extractors |
| `llm.py` | Model layer (rule / anthropic) — draft + summarise |
| `rapport.py` | The 5-stage pipeline (`run()`), CLI, pretty-print |
| `serve.py` + `ui/` | FastAPI backend + the briefing-card web UI (the demo) |
| `rocketride/` | The native RocketRide `.pipe` + Cloud deploy script |
| `insforge/` + `insforge_store.py` | Intent profile, person profiles, ledger |
| `pipeshift/` | Optional fine-tune dataset + inference test (out of scope) |

Built for the **Agents You Love** hackathon.
