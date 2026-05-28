-- Standard MLB season stat lines (MLB Stats API; Savant player page Standard tab).

create table if not exists public.player_season_standard_stats (
  season      integer not null,
  mlbam_id    integer not null references public.players (mlbam_id) on delete cascade,
  role        text not null check (role in ('batter', 'pitcher')),
  stats       jsonb not null,
  fetched_at  timestamptz not null default now(),
  primary key (season, mlbam_id, role)
);

create index if not exists player_season_standard_stats_season_role_idx
  on public.player_season_standard_stats (season, role);

create index if not exists player_season_standard_stats_mlbam_idx
  on public.player_season_standard_stats (mlbam_id);

alter table public.player_season_standard_stats enable row level security;

create policy "player_season_standard_stats_read"
  on public.player_season_standard_stats for select using (true);

grant select on public.player_season_standard_stats to PUBLIC;
