-- Baseball Savant / Statcast season aggregates per MLBAM player.

create table if not exists public.savant_player_stats (
  season          integer not null,
  mlbam_id        integer not null,
  role            text not null check (role in ('batter', 'pitcher')),
  player_name     text,
  stats           jsonb not null,
  fetched_at      timestamptz not null default now(),
  primary key (season, mlbam_id, role)
);

create index if not exists savant_player_stats_season_role_idx
  on public.savant_player_stats (season, role);

create index if not exists savant_player_stats_mlbam_idx
  on public.savant_player_stats (mlbam_id);
