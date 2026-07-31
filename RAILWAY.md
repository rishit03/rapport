# Deploy Rapport to Railway

The repo already has everything Railway needs (`Dockerfile`, `requirements.txt`,
`PORT` support in `serve.py`). The app serves the UI at `/` and talks to your
existing HydraDB cloud database — the seed data is already there, so nothing to
re-ingest.

**Only one secret is required: `HYDRA_DB_API_KEY`.** Everything else has a safe
default (`RAPPORT_DB=default-tenant`, `RAPPORT_SUB=alex`, `RAPPORT_MODEL=rule`).

---

## Option A — from GitHub (recommended; also satisfies the submission form)

1. Push the repo to GitHub (see `SUBMIT.md` §0) if you haven't.
2. Go to **railway.app** → sign in with GitHub.
3. **New Project → Deploy from GitHub repo →** pick `rapport`.
   Railway detects the `Dockerfile` and builds it.
4. Open the service → **Variables** tab → add:
   - `HYDRA_DB_API_KEY` = your key   *(required)*
   - *(optional, for Claude-written drafts)*
     `RAPPORT_MODEL` = `anthropic`
     `ANTHROPIC_API_KEY` = your `sk-ant-...` key
     `ANTHROPIC_MODEL` = `claude-sonnet-4-5`
5. **Settings → Networking → Generate Domain.**
   You get a public URL like `https://rapport-production-xxxx.up.railway.app`.
6. Open it — it lands on the **Who needs you** screen. Share the link.

## Option B — from your laptop (CLI, no GitHub needed)

```bash
npm i -g @railway/cli        # or: brew install railway
railway login
railway init                 # create a new project
railway up                   # uploads and builds this folder
railway variables --set HYDRA_DB_API_KEY=<your key>
# optional Claude drafts:
railway variables --set RAPPORT_MODEL=anthropic --set ANTHROPIC_API_KEY=<sk-ant-...>
railway domain               # generate + print the public URL
```

---

## Notes

- **Cost:** Railway no longer has a permanent free tier — you may need to add a
  payment method or use the trial credit. If you'd rather stay free, `render.yaml`
  is set up for Render's free tier (see `SUBMIT.md` §3), or just tunnel your
  laptop with `npx cloudflared tunnel --url http://localhost:8000`.
- **Model choice:** `rule` (default) is instant and bulletproof — great for a
  shared link judges hit cold. Use `anthropic` only if you want Claude-written
  drafts on the hosted site (slightly slower first response).
- **Secrets:** `.env` is gitignored and `.dockerignore`'d, so keys are never in
  the repo or image — Railway injects them at runtime via Variables.
- **Verify after deploy:** open the URL, click Priya, flip the source toggle. If
  `/api/*` calls fail, the `HYDRA_DB_API_KEY` variable is missing or wrong.
