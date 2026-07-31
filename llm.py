"""Model layer. One switch (RAPPORT_MODEL) chooses the backend.

  rule      — deterministic templates, no network. Default; always works.
  pipeshift — a fine-tuned model served on Pipeshift (wired in task 8).

Both expose the same two functions the Brief stage calls: draft_reply() and
summarize_relationship(). This is the seam where Pipeshift plugs in without the
pipeline changing.
"""
from __future__ import annotations

import os
import textwrap

MODEL = os.environ.get("RAPPORT_MODEL", "rule")


# --------------------------------------------------------------------------
# Backends. draft_reply / brief_via_model route through _chat().
# --------------------------------------------------------------------------
def _pipeshift_chat(system: str, user: str) -> str:
    from openai import OpenAI  # Pipeshift is OpenAI-compatible
    client = OpenAI(base_url=os.environ["PIPESHIFT_BASE_URL"],
                    api_key=os.environ["PIPESHIFT_API_KEY"])
    resp = client.chat.completions.create(
        model=os.environ.get("PIPESHIFT_MODEL", "rapport-extractor"),
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        temperature=0.2, max_tokens=300)
    return resp.choices[0].message.content.strip()


def _anthropic_chat(system: str, user: str) -> str:
    from anthropic import Anthropic
    key = (os.environ.get("ANTHROPIC_API_KEY")
           or os.environ.get("ROCKETRIDE_ANTHROPIC_KEY"))
    client = Anthropic(api_key=key)
    resp = client.messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5"),
        max_tokens=400, system=system,
        messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def _chat(system: str, user: str) -> str:
    if MODEL == "anthropic":
        return _anthropic_chat(system, user)
    return _pipeshift_chat(system, user)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def draft_reply(first: str, promises: list[dict], prefs: list[dict],
                asks: list[dict]) -> str:
    """A ready-to-send reply that honours the open promise and the preference."""
    if MODEL in ("pipeshift", "anthropic"):
        sys = ("You are the user's assistant. Draft a short, warm reply (2-3 "
               "sentences, no subject line, no preamble) that delivers on the "
               "open promise and respects the recipient's stated preference. "
               "Write as the user, first person. Output only the message.")
        usr = (f"Recipient: {first}\nOpen promise I made: {promises[0]['text'] if promises else '—'}\n"
               f"Their preference: {prefs[0]['text'] if prefs else '—'}\n"
               f"They are waiting on: {asks[0]['text'] if asks else '—'}")
        try:
            return _chat(sys, usr)
        except Exception:
            return _rule_reply(first, promises, prefs)  # graceful fallback
    return _rule_reply(first, promises, prefs)


def _rule_reply(first: str, promises: list[dict], prefs: list[dict]) -> str:
    promise = promises[0]["text"] if promises else None
    pref = prefs[0]["text"].lower() if prefs else ""
    dl = promises[0].get("deadline") if promises else None

    opener = f"Hi {first},"
    if promise and dl:
        core = (f"Following up on what I owe you — you'll have this {dl.lower()} as promised. "
                "Sending it over now so it's off your plate.")
    elif promise:
        core = "Circling back on the thing I said I'd get you — it's ready, sharing below."
    else:
        core = "Wanted to close the loop with you before it slips."

    # honour preference
    if "async" in pref or "written" in pref or "bullet" in pref:
        tail = "Keeping it to a few tight bullets so you can action it without a call."
    elif "call" in pref or "phone" in pref:
        tail = "Happy to jump on a quick call if that's easier — just say when."
    elif "slack" in pref:
        tail = "Pinging you on Slack too since I know that's where you'll see it."
    elif "jargon" in pref or "date" in pref or "plain" in pref:
        tail = "Concrete and plain, with a real date — no hand-waving."
    else:
        tail = ""

    return textwrap.fill(f"{opener} {core} {tail}".strip(), width=88)


BRIEF_SYSTEM = (
    "You are Rapport, a relationship-memory briefer. Given a person's recent "
    "emails and Slack messages, output ONLY this JSON: {\"person\":str,"
    "\"sources\":[str],\"cross_source\":bool,\"you_owe\":[{\"text\":str,"
    "\"deadline\":str|null}],\"waiting\":[str],\"preferences\":[str],"
    "\"draft_reply\":str}. No prose outside the JSON."
)


def render_history(name: str, history: list) -> str:
    lines = [f"Person: {name}", "Messages:"]
    for m in history:
        lines.append(f"  [{m.provider}] ({m.direction}) {m.body}")
    return "\n".join(lines)


def brief_via_model(name: str, history: list) -> dict:
    """One-shot briefing from the Pipeshift-served model (the specialized path).

    Returns the parsed JSON dict. Raises if MODEL != pipeshift or the call fails
    — callers fall back to the deterministic extractors in rap_core.
    """
    if MODEL not in ("pipeshift", "anthropic"):
        raise RuntimeError("brief_via_model requires RAPPORT_MODEL=pipeshift|anthropic")
    import json as _json
    raw = _chat(BRIEF_SYSTEM, render_history(name, history))
    # tolerate code fences
    raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return _json.loads(raw)


def summarize_relationship(first: str, history: list, promises, asks, prefs) -> str:
    if MODEL in ("pipeshift", "anthropic"):
        sys = "Summarise this relationship in one warm sentence for a busy person about to reply. No preamble."
        usr = (f"{first}: {len(history)} messages. "
               f"Open promises: {[p['text'] for p in promises]}. "
               f"Waiting on: {[a['text'] for a in asks]}. Prefs: {[p['text'] for p in prefs]}")
        try:
            return _chat(sys, usr)
        except Exception:
            pass
    n = len(history)
    bits = [f"{n} messages across your inbox and Slack"]
    if promises:
        bits.append(f"{len(promises)} thing(s) you promised and owe")
    if asks:
        bits.append("they're actively waiting on you")
    return "; ".join(bits) + "."
