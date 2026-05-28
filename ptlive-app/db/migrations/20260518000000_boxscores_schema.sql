-- PT Live Hub: games, latest boxscore JSON, per-player game lines.

-- ---------------------------------------------------------------------------
-- Games (schedule index)
-- ---------------------------------------------------------------------------
create table if not exists public.games (
  game_pk              bigint primary key,
  season               integer not null,
  game_date            date not null,
  game_type            text not null default 'R',
  away_team_id         integer not null references public.teams (mlb_team_id),
  home_team_id         integer not null references public.teams (mlb_team_id),
  abstract_game_state  text,
  detailed_state       text,
  scheduled_instant    timestamptz,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now()
);

create index if not exists games_season_date_idx on public.games (season, game_date);
create index if not exists games_date_idx on public.games (game_date);
create index if not exists games_non_final_idx on public.games (game_date)
  where abstract_game_state is distinct from 'Final';

-- ---------------------------------------------------------------------------
-- Latest boxscore snapshot per game (no history table)
-- ---------------------------------------------------------------------------
create table if not exists public.game_boxscores (
  game_pk              bigint primary key references public.games (game_pk) on delete cascade,
  season               integer not null,
  game_date            date not null,
  abstract_game_state  text not null,
  detailed_state       text,
  payload              jsonb not null,
  payload_bytes        integer,
  fetched_at           timestamptz not null default now()
);

create index if not exists game_boxscores_date_idx on public.game_boxscores (game_date);
create index if not exists game_boxscores_fetched_idx on public.game_boxscores (fetched_at desc);
create index if not exists game_boxscores_non_final_idx on public.game_boxscores (game_date)
  where abstract_game_state is distinct from 'Final';

-- ---------------------------------------------------------------------------
-- Per-player batting / pitching lines (parsed from latest boxscore)
-- ---------------------------------------------------------------------------
create table if not exists public.player_game_lines (
  game_pk              bigint not null references public.games (game_pk) on delete cascade,
  mlbam_id             integer not null references public.players (mlbam_id),
  season               integer not null,
  game_date            date not null,
  team_side            text not null check (team_side in ('away', 'home')),
  mlb_team_id          integer not null references public.teams (mlb_team_id),
  batting              jsonb,
  pitching             jsonb,
  boxscore_name        text,
  fetched_at           timestamptz not null default now(),
  primary key (game_pk, mlbam_id),
  constraint player_game_lines_has_stats check (
    batting is not null or pitching is not null
  )
);

create index if not exists pgl_mlbam_date_idx
  on public.player_game_lines (mlbam_id, game_date desc);
create index if not exists pgl_date_idx on public.player_game_lines (game_date);
create index if not exists pgl_season_date_idx
  on public.player_game_lines (season, game_date);

-- ---------------------------------------------------------------------------
-- games.updated_at trigger
-- ---------------------------------------------------------------------------
drop trigger if exists games_updated_at on public.games;
create trigger games_updated_at
  before update on public.games
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- sync_runs: boxscore row counts
-- ---------------------------------------------------------------------------
alter table public.sync_runs add column if not exists rows_games integer;
alter table public.sync_runs add column if not exists rows_boxscores integer;
alter table public.sync_runs add column if not exists rows_player_lines integer;

-- ---------------------------------------------------------------------------
-- Row Level Security
-- ---------------------------------------------------------------------------
alter table public.games enable row level security;
alter table public.game_boxscores enable row level security;
alter table public.player_game_lines enable row level security;

create policy "games_read" on public.games for select using (true);
create policy "game_boxscores_read" on public.game_boxscores for select using (true);
create policy "player_game_lines_read" on public.player_game_lines for select using (true);

grant select on public.games to PUBLIC;
grant select on public.game_boxscores to PUBLIC;
grant select on public.player_game_lines to PUBLIC;
