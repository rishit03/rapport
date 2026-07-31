# Rapport backend on InsForge

InsForge is the dev→deploy backend: it holds the **agent intent profile** (which
configures Rapport's behaviour), the **person profiles** it learns, and the
**briefing ledger**. `../insforge_store.py` talks to it over PostgREST and
degrades gracefully — if it's not configured, Rapport uses default intent and
skips persistence, so the demo never breaks.

## Why it's load-bearing

The `rapport_intent` row is read on every briefing. Flip
`promise_needs_deadline` to `false` in InsForge and Rapport immediately starts
counting undated commitments as "owed" — behaviour change, no code edit. That's
the "define agent intent profiles / manage the dev-to-deploy lifecycle" piece.

## Setup

```bash
# 1. Log in and link a project (opens a browser once).
npx @insforge/cli login
npx @insforge/cli link          # link THIS directory to a project
npx @insforge/cli current       # verify

# 2. Apply the schema (people, intent, ledger).
npx @insforge/cli db migrations up --all
#   (or paste insforge/migrations/001_rapport.sql into the InsForge SQL studio)

# 3. Get your project's API URL + key.
npx @insforge/cli metadata      # shows the API base URL
#   API key: the uak_... from login, or a project key in the dashboard
```

Then put them in `../.env`:

```
INSFORGE_API_URL=https://<your-project>.insforge.app
INSFORGE_API_KEY=uak_xxxxxxxx
# optional: if your table path isn't auto-detected, pin it
# INSFORGE_TABLE_PREFIX=/rest/v1
```

`insforge_store.py` auto-discovers the PostgREST path prefix on first call, so
you usually only need URL + key.

## Verify

```bash
python -c "import insforge_store as s; print('enabled:', s.enabled()); print(s.get_intent())"
python rapport.py "Priya"       # briefing now logs to rapport_ledger
python -c "import insforge_store as s;   \
  [print(r['person'], r['briefed_at']) for r in s.recent_briefings()]"
```

## Demo beats

- Show the `rapport_intent` row in the InsForge table editor.
- Set `promise_needs_deadline=false` → re-run a briefing → an undated "I'll look
  into it" now appears under "You owe". Config-driven behaviour.
- Show `rapport_ledger` filling up as you brief people — persistent memory of
  what the agent has done.
