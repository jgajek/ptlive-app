-- Precomputed rolling period PP (7 hitter team games / 5 SP or RP apps).

create table if not exists public.player_rolling_pp_period (
  season          integer not null,
  mlbam_id        integer not null,
  mlb_team_id     integer,
  pp_bat_period   numeric not null default 0,
  pp_sp_period    numeric not null default 0,
  pp_rp_period    numeric not null default 0,
  computed_at     timestamptz not null default now(),
  primary key (season, mlbam_id)
);

create index if not exists player_rolling_pp_period_season_idx
  on public.player_rolling_pp_period (season);

create index if not exists player_rolling_pp_period_computed_idx
  on public.player_rolling_pp_period (season, computed_at desc);
