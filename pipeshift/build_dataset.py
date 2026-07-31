#!/usr/bin/env python3
"""Build a fine-tuning dataset for the Rapport extractor/briefer.

The task: given a person's raw messages (Gmail + Slack), output a strict JSON
briefing — sources, promises-with-deadlines, open asks, preferences, draft reply.

We synthesize many labelled examples by composing realistic message sets from
templates and deriving the GROUND-TRUTH label with the same deterministic
extractors the product uses (rap_core). So the fine-tune teaches a small model
to do in one shot what the rules do — specialized, fast, and cheap on Pipeshift.

    python build_dataset.py            # writes rapport_ft.jsonl (chat format)
    python build_dataset.py --n 400 --out rapport_ft.jsonl

Output: OpenAI-style chat JSONL — {"messages":[{system},{user},{assistant}]}.
Most fine-tune platforms (Pipeshift included) accept this shape.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import rap_core as core  # reuse the exact extractors as the labeller

SYSTEM = (
    "You are Rapport, a relationship-memory briefer. Given a person's recent "
    "emails and Slack messages, output ONLY this JSON: {\"person\":str,"
    "\"sources\":[str],\"cross_source\":bool,\"you_owe\":[{\"text\":str,"
    "\"deadline\":str|null}],\"waiting\":[str],\"preferences\":[str],"
    "\"draft_reply\":str}. No prose outside the JSON."
)

FIRST = ["Priya", "Marcus", "Dana", "Sam", "Lena", "Raj", "Nina", "Omar", "Tara",
         "Ivan", "Mona", "Cole", "Aisha", "Ben", "Zoe", "Hugo", "Kira", "Leo"]
LAST = ["Nair", "Bell", "Osei", "Cho", "Fischer", "Patel", "Reyes", "Khan",
        "Ito", "Vasquez", "Park", "Okafor", "Singh", "Moore", "Adler"]

PROMISES = [
    ("I'll get you the three bullets by {dl}. Won't need a call.", True),
    ("Targeting the SSO piece in your hands by {dl}. I'll hold that date.", True),
    ("We'll have the fix shipped by {dl}, promise.", True),
    ("I'll send the revised deck before {dl}.", True),
    ("You'll have a decision from me by {dl}.", True),
    ("I'll circle back on this — probably early next week.", False),
    ("Let me look into it and get back to you.", False),
]
DEADLINES = ["Friday", "end of day", "Monday", "July 18", "tomorrow", "next Tuesday",
             "end of week", "Thursday"]
WAITING = [
    "still waiting on that whenever you get a sec — it's blocking us",
    "following up, any update on the timeline?",
    "been waiting about two weeks now, even a rough version helps",
    "can you confirm the date? my team is asking",
    "gentle nudge on this, no rush but it's on the critical path",
    "hey, are we still good for what we discussed?",
]
PREFS = [
    ("I'd rather have it async than book another call.", "async written"),
    ("please ping me on slack, i never open the long emails", "slack"),
    ("just call me if it's material — don't email", "call"),
    ("no jargon please, give me a real date not adjectives", "plain/date"),
    ("keep it to a tl;dr, just need a yes/no", "tldr"),
]
NEUTRAL = [
    "thanks for the update earlier, appreciated it.",
    "good catching up yesterday.",
    "sharing the notes from the sync.",
    "nice work on the launch numbers.",
]


def make_person():
    name = f"{random.choice(FIRST)} {random.choice(LAST)}"
    handle = name.split()[0].lower()
    email = f"{handle}@example.com"
    slack = f"U_{handle.upper()}"
    msgs: list[core.Msg] = []
    t = 0

    def add(provider, direction, body, who):
        nonlocal t
        t += 1
        msgs.append(core.Msg(person=name, provider=provider, direction=direction,
                             created_at=f"2026-06-{t:02d}T10:00:00Z", body=body,
                             who_from=who, container="thread"))

    # optional promise (outbound, you=Alex)
    if random.random() < 0.75:
        tmpl, dated = random.choice(PROMISES)
        body = tmpl.format(dl=random.choice(DEADLINES)) if dated else tmpl
        add("gmail", "outbound", body, "alex@lumen.so")
    # optional waiting (inbound) — sometimes on slack (cross-source)
    for _ in range(random.randint(0, 2)):
        prov = random.choice(["gmail", "slack"])
        add(prov, "inbound", random.choice(WAITING), slack if prov == "slack" else email)
    # optional preference (inbound)
    if random.random() < 0.7:
        body, _ = random.choice(PREFS)
        prov = random.choice(["gmail", "slack"])
        add(prov, "inbound", body, slack if prov == "slack" else email)
    # neutral filler for realism
    for _ in range(random.randint(0, 2)):
        prov = random.choice(["gmail", "slack"])
        add(prov, random.choice(["inbound", "outbound"]), random.choice(NEUTRAL),
            "alex@lumen.so" if random.random() < .5 else (slack if prov == "slack" else email))

    random.shuffle(msgs)
    return name, msgs


def render_user(name, msgs):
    lines = [f"Person: {name}", "Messages:"]
    for m in sorted(msgs, key=lambda x: x.created_at):
        lines.append(f"  [{m.provider}] ({m.direction}) {m.body}")
    return "\n".join(lines)


def label(name, msgs):
    promises = core.extract_promises(msgs)
    asks = core.extract_open_asks(msgs)
    prefs = core.extract_preferences(msgs)
    sources = sorted({m.provider for m in msgs})
    return {
        "person": name,
        "sources": sources,
        "cross_source": len(sources) >= 2,
        "you_owe": [{"text": p["text"], "deadline": p["deadline"]} for p in promises],
        "waiting": [a["text"] for a in asks],
        "preferences": [p["text"] for p in prefs],
        "draft_reply": _draft(name, promises, prefs),
    }


def _draft(name, promises, prefs):
    import llm
    return llm._rule_reply(name.split()[0], promises, prefs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "rapport_ft.jsonl"))
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    random.seed(a.seed)

    n_cross = n_promise = 0
    with open(a.out, "w") as f:
        for _ in range(a.n):
            name, msgs = make_person()
            y = label(name, msgs)
            n_cross += y["cross_source"]
            n_promise += bool(y["you_owe"])
            rec = {"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": render_user(name, msgs)},
                {"role": "assistant", "content": json.dumps(y, ensure_ascii=False)},
            ]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"wrote {a.n} examples → {a.out}")
    print(f"  {n_cross} cross-source, {n_promise} with a promise")
    print("  format: chat JSONL (system/user/assistant). Upload to Pipeshift fine-tune.")


if __name__ == "__main__":
    main()
