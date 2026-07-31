# Rapport on RocketRide Cloud

The Rapport pipeline runs natively on RocketRide: HydraDB and Pipeshift are
first-class nodes, not bolted on.

```
 Webhook ──▶ Rapport agent ──▶ Response
  (name)        │    │
               LLM   Tool
            Pipeshift  HydraDB   ← recall_memory() resolves one person
                                    across Gmail + Slack (collection "alex")
```

## Nodes

| id      | provider           | role |
|---------|--------------------|------|
| `in`    | `webhook`          | takes the person's name |
| `hydra` | `db_hydradb`       | cross-source memory — `database=default-tenant`, `collection=alex` |
| `brain` | `llm_openai_api`   | Pipeshift-served model (OpenAI-compatible) |
| `agent` | `agent_rocketride` | recalls history, extracts promises/prefs/asks, drafts a reply |
| `out`   | `response`         | returns the briefing JSON |

## Env (put in ../.env)

```
ROCKETRIDE_URI=https://cloud.rocketride.ai
ROCKETRIDE_APIKEY=<your cloud key>

HYDRA_DB_API_KEY=<already set>
# Pipeshift (task 8). Until then, swap node `brain` to llm_anthropic in the canvas.
PIPESHIFT_BASE_URL=<your pipeshift openai-compatible url>
PIPESHIFT_API_KEY=<...>
PIPESHIFT_MODEL=rapport-extractor
```

## Deploy

```bash
pip install rocketride
python deploy.py            # validate → smoke-test "Priya" → deploy (manual schedule)
python deploy.py --run "Dana"   # run the pipeline once
python deploy.py --no-deploy    # validate + smoke-test only
```

`deploy.py` calls `client.validate()` first, so if any node-config field name is
off for your engine version, you'll get the exact error to fix in the canvas.

## Authoring / fixing in VS Code (the reliable path)

`rapport.pipe` is a hand-authored scaffold. The RocketRide extension is the source
of truth for exact node config keys, so:

1. Install the **RocketRide** extension (VS Code marketplace).
2. Open `rapport.pipe` — it renders as a canvas.
3. Confirm each node's config in the inspector:
   - **HydraDB**: Database `default-tenant`, Collection `alex`, API key blank (uses `HYDRA_DB_API_KEY`).
   - **Pipeshift LLM**: base URL / key / model (or switch to an Anthropic node for now).
   - **Agent**: keep the system prompt; ensure the LLM and HydraDB tool are wired to it.
4. Hit **Run**, send `Priya`, confirm the JSON briefing.
5. **Deploy** (one-click) or `python deploy.py`.

## Note on the demo

The polished demo UI (`../serve.py`) runs the reliable local Python pipeline.
This RocketRide deployment is the production runtime and the "Best Use of
RocketRide" artifact — show the canvas + a live run. Optionally point `serve.py`
at the deployed pipeline via `RocketRideClient` to prove it's Cloud-served.
