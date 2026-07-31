-- Rapport backend on InsForge (Postgres).
-- Apply with:  npx @insforge/cli db migrations up --all
-- (or paste into the InsForge SQL studio).

-- 1. People Rapport knows — the profile it accumulates over time.
create table if not exists rapport_people (
  id           uuid primary key default gen_random_uuid(),
  name         text not null unique,
  email        text,
  slack_id     text,
  role         text,
  preferences  jsonb default '[]'::jsonb,   -- learned "how they like to work"
  last_briefed timestamptz,
  brief_count  int default 0,
  created_at   timestamptz default now(),
  updated_at   timestamptz default now()
);

-- 2. THE AGENT INTENT PROFILE — one row that configures Rapport's behaviour.
--    This is the load-bearing InsForge piece: changing this row changes what
--    the agent does, without touching code.
create table if not exists rapport_intent (
  id                    int primary key default 1,
  owner                 text default 'alex@lumen.so',
  promise_needs_deadline boolean default true,   -- only count dated commitments as "owed"
  draft_tone            text default 'warm-brief',-- warm-brief | formal | casual
  nudge_after_days      int default 7,            -- flag asks waiting longer than this
  max_draft_words       int default 60,
  updated_at            timestamptz default now(),
  constraint singleton check (id = 1)
);

insert into rapport_intent (id) values (1) on conflict (id) do nothing;

-- 3. The briefing ledger — every time Rapport briefs someone.
create table if not exists rapport_ledger (
  id            uuid primary key default gen_random_uuid(),
  person        text not null,
  briefed_at    timestamptz default now(),
  sources       text[],          -- ['gmail','slack']
  cross_source  boolean,
  promises      int default 0,
  open_asks     int default 0,
  drafted       boolean default false,
  headline      text
);

create index if not exists rapport_ledger_person_idx on rapport_ledger (person, briefed_at desc);
