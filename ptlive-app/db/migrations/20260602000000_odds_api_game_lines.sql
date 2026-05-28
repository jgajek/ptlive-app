-- Vegas game lines (O/U totals, moneylines) from The Odds API bulk /odds endpoint.

create table if not exists public.odds_api_game_lines (
  id                  bigserial primary key,
  fetch_run_id        uuid not null references public.integration_sync_runs (id) on delete cascade,
  prop_date           date not null,
  event_id            text not null,
  home_team           text not null,
  away_team           text not null,
  home_mlb_team_id    integer references public.teams (mlb_team_id),
  away_mlb_team_id    integer references public.teams (mlb_team_id),
  commence_time       timestamptz,
  total_line          numeric(4, 1) not null,
  p_over              numeric(6, 5),
  books               jsonb not null default '[]'::jsonb,
  created_at          timestamptz not null default now()
);

create index if not exists odds_api_game_lines_date_idx
  on public.odds_api_game_lines (prop_date desc);

create index if not exists odds_api_game_lines_run_idx
  on public.odds_api_game_lines (fetch_run_id);

create unique index if not exists odds_api_game_lines_day_event_uidx
  on public.odds_api_game_lines (prop_date, event_id);

create index if not exists odds_api_game_lines_home_team_idx
  on public.odds_api_game_lines (prop_date, home_mlb_team_id);

create index if not exists odds_api_game_lines_away_team_idx
  on public.odds_api_game_lines (prop_date, away_mlb_team_id);

alter table public.odds_api_game_lines enable row level security;

create policy "odds_api_game_lines_read" on public.odds_api_game_lines for select using (true);
create policy "odds_api_game_lines_write" on public.odds_api_game_lines
  for all using (true) with check (true);

grant select, insert, update, delete on public.odds_api_game_lines to PUBLIC;
