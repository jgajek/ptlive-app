-- Baseball Savant team-level expected stats (offense + pitching staff).

create table if not exists public.savant_team_stats (
  season          integer not null,
  mlb_team_id     integer not null,
  role            text not null check (role in ('batter', 'pitcher')),
  team_name       text,
  stats           jsonb not null,
  fetched_at      timestamptz not null default now(),
  primary key (season, mlb_team_id, role)
);

create index if not exists savant_team_stats_season_role_idx
  on public.savant_team_stats (season, role);

create index if not exists savant_team_stats_mlb_team_idx
  on public.savant_team_stats (mlb_team_id);
