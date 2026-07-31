"""The demo world for Rapport.

You are ALEX RIVERA, founder/PM at Lumen (a small analytics startup).
Around you is a network of people you talk to across Gmail and Slack.

This file is authored, not random. Every contact is planted with:
  - a cross-source presence (the SAME person appears in Gmail AND Slack, so
    HydraDB has to resolve one human from two identifiers — the thing a plain
    vector DB cannot do),
  - a stated preference ("prefers async", "hates jargon", "text not email"),
  - and, for the demo hero (Priya), an UNKEPT PROMISE with a deadline.

`records()` converts all of this into HydraDB app-source records with the
field shapes documented at docs.hydradb.com/essentials/v2/connectors.
"""

from __future__ import annotations

OWNER = "alex@lumen.so"
OWNER_SLACK = "U_ALEX"

# --------------------------------------------------------------------------
# The cast. slack_id + email are the two identifiers HydraDB must fuse.
# --------------------------------------------------------------------------
PEOPLE = {
    "priya": {
        "name": "Priya Nair", "email": "priya@lumen.so", "slack_id": "U_PRIYA",
        "role": "Head of Design, Lumen",
        "prefers": "async written feedback over live calls; short bullets",
    },
    "marcus": {
        "name": "Marcus Bell", "email": "marcus@northwind.vc", "slack_id": "U_MARCUS",
        "role": "Partner at Northwind (lead investor)",
        "prefers": "a phone call over email; hates long threads",
    },
    "dana": {
        "name": "Dana Osei", "email": "dana@brightpath.io", "slack_id": "U_DANA",
        "role": "VP Eng at BrightPath (design-partner customer)",
        "prefers": "plain language, no startup jargon; wants dates not adjectives",
    },
    "sam": {
        "name": "Sam Cho", "email": "sam@lumen.so", "slack_id": "U_SAM",
        "role": "Founding engineer, Lumen",
        "prefers": "Slack DMs; async; will not read long emails",
    },
    "lena": {
        "name": "Lena Fischer", "email": "lena.fischer@gmail.com", "slack_id": "U_LENA",
        "role": "Senior PM candidate (interviewing)",
        "prefers": "clear timelines; gets anxious when left waiting",
    },
    "raj": {
        "name": "Raj Patel", "email": "raj@lumen.so", "slack_id": "U_RAJ",
        "role": "Growth lead, Lumen",
        "prefers": "quick decisions; likes when you tl;dr the ask up front",
    },
}

# --------------------------------------------------------------------------
# Gmail threads. Each thread = a list of messages (from, to, ts, subject, body).
# --------------------------------------------------------------------------
GMAIL_THREADS = [
    {
        "id": "t_priya_review", "subject": "Design review — feedback",
        "msgs": [
            ("priya", OWNER, "2026-06-15T09:00:00Z",
             "Hey Alex — thanks for jumping on the design review yesterday. Could you "
             "send me your top 3 concerns in writing? I'd rather have it async than "
             "book another call, easier for me to action."),
            (OWNER, "priya", "2026-06-15T14:20:00Z",
             "Absolutely. I'll get you three concise bullets by Friday. Won't need a call."),
        ],
    },
    {
        "id": "t_dana_pilot", "subject": "BrightPath pilot — timeline",
        "msgs": [
            ("dana", OWNER, "2026-06-10T16:00:00Z",
             "Alex, my team is bought in on the pilot but leadership wants a concrete "
             "date for the SSO piece. Please — no 'soon' or 'end of quarter'. An actual day."),
            (OWNER, "dana", "2026-06-11T08:30:00Z",
             "Understood. Targeting SSO in your hands by July 18. I'll hold that date."),
            ("dana", OWNER, "2026-06-28T11:00:00Z",
             "Following up — are we still good for the 18th? Need to tell my CISO."),
        ],
    },
    {
        "id": "t_marcus_update", "subject": "June investor update",
        "msgs": [
            ("marcus", OWNER, "2026-06-20T18:00:00Z",
             "Good numbers this month. Quick note: I really don't need the long email "
             "thread — if something's material just call me. Faster for both of us."),
        ],
    },
    {
        "id": "t_lena_offer", "subject": "Next steps",
        "msgs": [
            ("lena", OWNER, "2026-06-25T13:00:00Z",
             "Hi Alex! Really enjoyed the final round. I don't want to be pushy but the "
             "waiting is the hard part — any sense of timing on a decision?"),
            (OWNER, "lena", "2026-06-25T20:00:00Z",
             "You were excellent. We'll have a decision to you by early next week."),
        ],
    },
]

# --------------------------------------------------------------------------
# Slack messages. channel or dm; the SAME people as above.
# --------------------------------------------------------------------------
SLACK_MSGS = [
    ("priya", "#design", "2026-06-18T10:15:00Z",
     "still waiting on those 3 bullets from the review whenever you get a sec 🙂 no rush but "
     "it's blocking the Figma handoff"),
    ("sam", "dm:alex", "2026-06-22T09:05:00Z",
     "pushed the auth refactor. btw please ping me on slack not email, i genuinely never "
     "open the long ones lol"),
    ("dana", "#brightpath-lumen", "2026-06-29T15:40:00Z",
     "hey team, my CISO is asking about the July 18 SSO date — can someone confirm it's firm?"),
    ("raj", "#growth", "2026-06-30T12:00:00Z",
     "alex can you approve the paid-search budget? tl;dr: $8k for July, same channels. "
     "just need a yes/no"),
    ("priya", "dm:alex", "2026-07-01T17:30:00Z",
     "no worries if busy but the handoff's been waiting ~2 weeks now. even a rough version helps"),
    ("marcus", "dm:alex", "2026-06-21T08:00:00Z",
     "saw the update, looks strong. call me if the enterprise deal moves — don't email"),
]


# --------------------------------------------------------------------------
# Conversion to HydraDB app-source records.
# --------------------------------------------------------------------------
def _who(key: str) -> dict:
    if key == OWNER:
        return {"name": "Alex Rivera", "email": OWNER, "slack_id": OWNER_SLACK}
    return PEOPLE[key]


def records(tenant_id: str, sub_tenant_id: str = "alex") -> list[dict]:
    out: list[dict] = []

    # Gmail: one record per message, thread linked via relations + thread_id.
    for th in GMAIL_THREADS:
        for i, (frm, to, ts, body) in enumerate(th["msgs"]):
            ext = f"{th['id']}_{i}"
            sender, recipient = _who(frm), _who(to)
            counterpart = recipient if frm == OWNER else sender
            out.append({
                "id": f"gmail_{ext}",
                "tenant_id": tenant_id, "sub_tenant_id": sub_tenant_id,
                "kind": "email", "provider": "gmail", "external_id": ext,
                "fields": {
                    "kind": "email", "subject": th["subject"], "body": body,
                    "from": sender["email"], "to": recipient["email"],
                    "thread_id": th["id"], "created_at": ts,
                },
                "metadata": {  # schema-declared tenant metadata (filterable)
                    "provider": "gmail", "kind": "email",
                    "person": counterpart["name"], "container": th["subject"],
                },
                "additional_metadata": {
                    "person_email": counterpart["email"],
                    "person_slack": counterpart.get("slack_id", ""),
                    "direction": "outbound" if frm == OWNER else "inbound",
                    "thread": th["id"],
                    "created_at": ts,
                },
            })

    # Slack: one record per message.
    for i, (frm, channel, ts, body) in enumerate(SLACK_MSGS):
        person = _who(frm)
        out.append({
            "id": f"slack_{i}",
            "tenant_id": tenant_id, "sub_tenant_id": sub_tenant_id,
            "kind": "message", "provider": "slack", "external_id": f"msg_{i}",
            "fields": {
                "kind": "message", "body": body,
                "author": person["slack_id"], "author_name": person["name"],
                "thread_id": f"{channel}:{i}", "created_at": ts,
            },
            "metadata": {
                "provider": "slack", "kind": "message",
                "person": person["name"], "container": channel,
            },
            "additional_metadata": {
                "person_email": person["email"],
                "person_slack": person["slack_id"],
                "channel": channel, "created_at": ts,
            },
        })

    return out


# Metadata schema for the rapport database (VARCHAR fields we filter on).
METADATA_SCHEMA = [
    {"name": "provider",  "data_type": "VARCHAR", "enable_match": True, "max_length": 32},
    {"name": "kind",      "data_type": "VARCHAR", "enable_match": True, "max_length": 32},
    {"name": "person",    "data_type": "VARCHAR", "enable_match": True, "max_length": 128},
    {"name": "container", "data_type": "VARCHAR", "enable_match": True, "max_length": 256},
]


if __name__ == "__main__":
    import json
    recs = records("rapport-demo")
    print(f"{len(recs)} records "
          f"({sum(r['provider']=='gmail' for r in recs)} gmail, "
          f"{sum(r['provider']=='slack' for r in recs)} slack)")
    print("people:", sorted({r['metadata']['person'] for r in recs}))
    print(json.dumps(recs[0], indent=2))
