-- Precomputed H2H matchup effective percentiles (empirical over all Savant-qualified pairs).

create table if not exists public.h2h_matchup_percentiles (
  season              integer not null,
  hitter_mlbam_id     integer not null,
  pitcher_mlbam_id    integer not null,
  metrics             jsonb not null,
  matchup_rates       jsonb,
  computed_at         timestamptz not null default now(),
  savant_sync_run_id  uuid,
  primary key (season, hitter_mlbam_id, pitcher_mlbam_id)
);

create index if not exists h2h_matchup_percentiles_hitter_idx
  on public.h2h_matchup_percentiles (season, hitter_mlbam_id);

create index if not exists h2h_matchup_percentiles_pitcher_idx
  on public.h2h_matchup_percentiles (season, pitcher_mlbam_id);

create index if not exists h2h_matchup_percentiles_computed_idx
  on public.h2h_matchup_percentiles (season, computed_at desc);
