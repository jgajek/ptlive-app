-- The Odds API: stored API key and daily raw player prop lines.

create table if not exists public.integration_secrets (
  key         text primary key,
  value       text not null,
  updated_at  timestamptz not null default now()
);

create table if not exists public.odds_api_player_props (
  id                    bigserial primary key,
  fetch_run_id          uuid not null references public.integration_sync_runs (id) on delete cascade,
  prop_date             date not null,
  player_name           text not null,
  event_id              text not null,
  home_team             text,
  away_team             text,
  role                  text not null check (role in ('batter', 'SP', 'RP')),
  lines                 jsonb not null default '{}'::jsonb,
  has_required_markets  boolean not null default false,
  missing_markets       jsonb not null default '[]'::jsonb,
  created_at            timestamptz not null default now()
);

create index if not exists odds_api_props_date_idx
  on public.odds_api_player_props (prop_date desc);

create index if not exists odds_api_props_run_idx
  on public.odds_api_player_props (fetch_run_id);

create unique index if not exists odds_api_props_day_player_role_uidx
  on public.odds_api_player_props (prop_date, player_name, event_id, role);

alter table public.integration_secrets enable row level security;
alter table public.odds_api_player_props enable row level security;

create policy "integration_secrets_read" on public.integration_secrets for select using (true);
create policy "integration_secrets_write" on public.integration_secrets
  for all using (true) with check (true);
create policy "odds_api_props_read" on public.odds_api_player_props for select using (true);
create policy "odds_api_props_write" on public.odds_api_player_props
  for all using (true) with check (true);

grant select, insert, update, delete on public.integration_secrets to PUBLIC;
grant select, insert, update, delete on public.odds_api_player_props to PUBLIC;
