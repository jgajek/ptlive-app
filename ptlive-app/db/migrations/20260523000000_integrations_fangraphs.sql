-- Third-party integrations and FanGraphs team stat snapshots.

create table if not exists public.integration_sync_runs (
  id              uuid primary key default gen_random_uuid(),
  source          text not null,
  sync_kind       text not null default 'full',
  season          integer,
  started_at      timestamptz not null default now(),
  finished_at     timestamptz,
  status          text not null default 'running',
  rows_teams      integer,
  rows_batting    integer,
  rows_pitching   integer,
  rows_fielding   integer,
  error_message   text,
  metadata        jsonb
);

create index if not exists integration_sync_runs_source_started_idx
  on public.integration_sync_runs (source, started_at desc);

create table if not exists public.fangraphs_team_stats (
  season          integer not null,
  team_id_fg      integer not null,
  category        text not null check (category in ('batting', 'pitching', 'fielding')),
  team_name       text,
  mlb_team_id     integer references public.teams (mlb_team_id),
  stats           jsonb not null,
  fetched_at      timestamptz not null default now(),
  primary key (season, team_id_fg, category)
);

create index if not exists fangraphs_team_stats_mlb_idx
  on public.fangraphs_team_stats (season, mlb_team_id, category);
