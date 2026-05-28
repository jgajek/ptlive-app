-- Moneyline and run-line fields for game environment (bullpen / RP targeting).

alter table public.odds_api_game_lines
  add column if not exists p_home_win numeric(6, 5),
  add column if not exists p_away_win numeric(6, 5),
  add column if not exists home_spread numeric(4, 1),
  add column if not exists away_spread numeric(4, 1);
