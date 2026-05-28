-- Drop bulky full-json boxscores; track fetch time on games instead.

alter table public.games
  add column if not exists boxscore_fetched_at timestamptz;

create index if not exists games_boxscore_fetched_idx
  on public.games (boxscore_fetched_at desc)
  where boxscore_fetched_at is not null;

drop table if exists public.game_boxscores cascade;
