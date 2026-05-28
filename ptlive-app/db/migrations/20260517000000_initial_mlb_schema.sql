-- PT Live Hub: MLB teams, players, roster status, transactions, sync audit.
-- Apply via Supabase SQL editor or `supabase db push`.

-- ---------------------------------------------------------------------------
-- Teams
-- ---------------------------------------------------------------------------
create table if not exists public.teams (
  mlb_team_id    integer primary key,
  abbreviation   text not null unique,
  name           text not null,
  team_name      text,
  location_name  text,
  team_code      text,
  file_code      text,
  league_id      integer,
  division_id    integer,
  season         integer not null default 2026,
  updated_at     timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Players (biographical; keyed by MLBAM person id)
-- ---------------------------------------------------------------------------
create table if not exists public.players (
  mlbam_id              integer primary key,
  full_name             text not null,
  first_name            text,
  last_name             text,
  use_name              text,
  birth_date            date,
  primary_position_abbr text,
  bat_side              text,
  pitch_hand            text,
  primary_number        text,
  name_slug             text,
  mlb_debut_date        date,
  is_active             boolean,
  brefid                text unique,
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now()
);

create index if not exists players_full_name_idx on public.players (full_name);
create index if not exists players_brefid_idx on public.players (brefid) where brefid is not null;

-- ---------------------------------------------------------------------------
-- Current roster / injury status (one row per player; upserted each sync)
-- ---------------------------------------------------------------------------
create table if not exists public.player_roster_status (
  mlbam_id                  integer primary key references public.players (mlbam_id) on delete cascade,
  mlb_team_id               integer not null references public.teams (mlb_team_id),
  jersey_number             text,
  roster_position_abbr      text,
  roster_status_code        text not null,
  roster_status_description text,
  injury_note               text,
  is_on_injured_list        boolean not null default false,
  is_on_active_roster       boolean not null default false,
  status_date               date,
  roster_type               text not null default '40Man',
  synced_at                 timestamptz not null default now()
);

create index if not exists prs_team_idx on public.player_roster_status (mlb_team_id);
create index if not exists prs_status_idx on public.player_roster_status (roster_status_code);
create index if not exists prs_injured_idx on public.player_roster_status (is_on_injured_list)
  where is_on_injured_list;

-- ---------------------------------------------------------------------------
-- Transactions (append-only; MLB transaction id is natural key)
-- ---------------------------------------------------------------------------
create table if not exists public.transactions (
  transaction_id    bigint primary key,
  mlbam_id          integer references public.players (mlbam_id),
  transaction_date  date not null,
  effective_date    date,
  resolution_date   date,
  type_code         text not null,
  type_desc         text,
  description       text not null,
  from_team_id      integer references public.teams (mlb_team_id),
  to_team_id        integer references public.teams (mlb_team_id),
  fetched_at        timestamptz not null default now()
);

create index if not exists transactions_player_date_idx
  on public.transactions (mlbam_id, transaction_date desc);
create index if not exists transactions_date_idx
  on public.transactions (transaction_date desc);

-- ---------------------------------------------------------------------------
-- Sync audit
-- ---------------------------------------------------------------------------
create table if not exists public.sync_runs (
  id                  uuid primary key default gen_random_uuid(),
  sync_kind           text not null,
  started_at          timestamptz not null default now(),
  finished_at         timestamptz,
  status              text not null default 'running',
  rows_teams          integer,
  rows_players        integer,
  rows_roster         integer,
  rows_transactions   integer,
  error_message       text,
  watermark_date      date
);

-- ---------------------------------------------------------------------------
-- Convenience view for the web app
-- ---------------------------------------------------------------------------
create or replace view public.active_mlb_players as
select
  p.mlbam_id,
  p.full_name,
  p.brefid,
  t.abbreviation as team_abbr,
  t.name as team_name,
  r.jersey_number,
  r.roster_position_abbr,
  r.roster_status_code,
  r.roster_status_description,
  r.injury_note,
  r.is_on_injured_list,
  r.is_on_active_roster,
  r.status_date,
  r.synced_at
from public.player_roster_status r
join public.players p on p.mlbam_id = r.mlbam_id
join public.teams t on t.mlb_team_id = r.mlb_team_id;

-- ---------------------------------------------------------------------------
-- updated_at trigger for players
-- ---------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists players_updated_at on public.players;
create trigger players_updated_at
  before update on public.players
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Row Level Security (read-only for authenticated/anon; writes via service role)
-- ---------------------------------------------------------------------------
alter table public.teams enable row level security;
alter table public.players enable row level security;
alter table public.player_roster_status enable row level security;
alter table public.transactions enable row level security;
alter table public.sync_runs enable row level security;

create policy "teams_read" on public.teams for select using (true);
create policy "players_read" on public.players for select using (true);
create policy "prs_read" on public.player_roster_status for select using (true);
create policy "transactions_read" on public.transactions for select using (true);
create policy "sync_runs_read" on public.sync_runs for select using (true);

-- Service role bypasses RLS; no insert/update policies for anon/authenticated.

grant select on public.teams to PUBLIC;
grant select on public.players to PUBLIC;
grant select on public.player_roster_status to PUBLIC;
grant select on public.transactions to PUBLIC;
grant select on public.active_mlb_players to PUBLIC;
