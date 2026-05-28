-- Live score snapshot from latest boxscore sync (cleared when game is Final).

alter table public.games
  add column if not exists linescore_away_runs integer,
  add column if not exists linescore_home_runs integer,
  add column if not exists linescore_inning integer,
  add column if not exists linescore_inning_half text;
