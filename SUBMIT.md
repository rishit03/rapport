# Submitting Rapport

The submission wants three things: a **public repo**, a **project description**
(the top-level `README.md` is one), and a **working demo** (live or recorded).
Your RocketRide pipeline is already deployed on Cloud, so "deployed" is covered.
Everything below is about letting judges *see the web app*.

---

## 0. Before anything — push a public repo

```bash
cd rapport
git init && git add -A && git commit -m "Rapport — relationship-memory agent"
# create an empty repo on github.com, then:
git remote add origin https://github.com/<you>/rapport.git
git push -u origin main
```

`.gitignore` already excludes `.env`, so **your keys won't be pushed** — verify
with `git status` that `.env` is untracked. Judges get the code; secrets stay local.

---

## 1. Zero deploy — demo live (what most teams do)

```bash
python serve.py      # http://localhost:8000
```

Present from your laptop at the 3:30 demo. Totally acceptable per the rules
("live or local demonstration").

---

## 2. Shareable link in 30 seconds — a tunnel (no hosting)

Keep `serve.py` running, then in another terminal:

```bash
npx cloudflared tunnel --url http://localhost:8000    # no signup, prints https URL
# or:  ngrok http 8000
```

Copy the `https://…` URL into the submission form or hand it to a judge. It
points at your laptop and lasts while the command runs — ideal for the event.

---

## 3. Persistent hosted URL — Render (free)

Files are ready: `Procfile`, `render.yaml`, `Dockerfile`.

1. Push the repo (step 0).
2. render.com → **New → Blueprint** → pick your repo (it reads `render.yaml`).
3. In the dashboard, set the secret env vars (marked `sync: false`):
   - `HYDRA_DB_API_KEY` = your key
   - (optional) `RAPPORT_MODEL=anthropic` + `ANTHROPIC_API_KEY` for Claude drafts
4. Deploy → you get `https://rapport-xxxx.onrender.com`.

Railway / Fly.io / Cloud Run work too via the `Dockerfile`. The free Render
instance sleeps when idle and takes ~30s to wake — fine for judging, just hit it
a minute before you present.

Required env on any host: `HYDRA_DB_API_KEY`, `RAPPORT_DB=default-tenant`,
`RAPPORT_SUB=alex` (the last two default in the config files).

---

## 4. Record a 60–90s demo video (the safest universal deliverable)

Async judges may not run your code, so a screen recording is the highest-leverage
artifact. Script (matches `README.md`):

1. Land on **Who needs you** — "Rapport tells me who I've left hanging."
2. Click **Priya** — cross-source ✦, the promise, the two Slack chases, her preference.
3. Toggle **Gmail only** — watch it break (banner + counts drop).
4. Toggle back → the **draft types out**.
5. One line: "Memory in HydraDB, agent pipeline on RocketRide Cloud, Claude drafting, InsForge intent."

QuickTime (⌘⇧5 on Mac) or Loom. Keep it under 90s.

---

## What to put in the submission form / Discord `/submit`

- **Repo:** the GitHub URL
- **Live demo:** the tunnel or Render URL (or "demoed live at the event")
- **Description:** paste from `README.md` (the architecture + "how the techs weave together")
- **Video:** the 90s recording (optional but strongly recommended)
- **RocketRide:** mention it's deployed on Cloud (`rocketride/rapport.pipe`), for the 2× bonus
