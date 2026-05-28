-- Saved PT Live rosters per slate (one row per season + slate_date; last save wins).

create table if not exists public.saved_rosters (
  id bigserial primary key,
  season int not null,
  slate_date date not null,
  assignments jsonb not null,
  saved_at timestamptz not null default now(),
  constraint saved_rosters_season_slate_unique unique (season, slate_date)
);

create index if not exists saved_rosters_season_slate_idx
  on public.saved_rosters (season, slate_date desc);
