-- Precomputed season PP summaries (hitter / SP / RP views) from player_game_lines.

create table if not exists public.player_season_pp_summaries (
  season            integer not null,
  mlbam_id          integer not null,
  view              text not null check (view in ('hitter', 'sp', 'rp')),
  mean_pp           numeric,
  median_pp         numeric,
  max_pp            numeric,
  total_pp          numeric,
  pp_per_game       numeric,
  qualified_games   integer not null default 0,
  computed_at       timestamptz not null default now(),
  primary key (season, mlbam_id, view)
);

create index if not exists player_season_pp_summaries_season_idx
  on public.player_season_pp_summaries (season);

create index if not exists player_season_pp_summaries_computed_idx
  on public.player_season_pp_summaries (season, computed_at desc);
