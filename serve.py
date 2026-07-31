#!/usr/bin/env python3
"""Rapport web app — the demo surface.

    pip install fastapi uvicorn
    python serve.py           # → http://localhost:8000

Wraps the exact pipeline from rapport.py. The same run() that will deploy on
RocketRide backs these endpoints, so the UI and the Cloud pipeline never drift.
"""
from __future__ import annotations

import os
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import rapport
import rap_core as core

HERE = os.path.dirname(os.path.abspath(__file__))
app = FastAPI(title="Rapport")

_rap: core.Rapport | None = None


def rap() -> core.Rapport:
    global _rap
    if _rap is None:
        _rap = core.Rapport()
    return _rap


@app.get("/api/people")
def people():
    return {"people": rap().people()}


@app.get("/api/overview")
def overview(sources: str | None = Query(None)):
    """The triage home: everyone who needs you, ranked by urgency."""
    provs = [s.strip() for s in sources.split(",")] if sources else None
    try:
        return {"rows": rapport.triage(providers=provs)}
    except Exception as e:
        return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.get("/api/brief")
def brief(person: str = Query(...), sources: str | None = Query(None)):
    """sources: comma list e.g. 'gmail' or 'gmail,slack'. Omit = all."""
    provs = [s.strip() for s in sources.split(",")] if sources else None
    try:
        return JSONResponse(rapport.run(person, providers=provs))
    except Exception as e:
        return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "ui", "index.html"))


if os.path.isdir(os.path.join(HERE, "ui")):
    app.mount("/ui", StaticFiles(directory=os.path.join(HERE, "ui")), name="ui")


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))   # hosts (Render/Railway) inject $PORT
    print(f"Rapport → http://localhost:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")
