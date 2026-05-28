-- THE BAT X daily projection imports (historical rowsets per upload; active slot superseded on re-import).

create table if not exists public.thebatx_imports (
  id                uuid primary key default gen_random_uuid(),
  season            integer not null,
  projection_role   text not null check (projection_role in ('hitter', 'sp')),
  slate_date        date not null,
  slate_key         text not null default '--',
  schedule_id       bigint,
  source_path       text not null,
  file_checksum     text not null,
  rows_imported     integer not null default 0,
  imported_at       timestamptz not null default now(),
  superseded_at     timestamptz,
  superseded_by     uuid references public.thebatx_imports (id)
);

create index if not exists thebatx_imports_season_date_idx
  on public.thebatx_imports (season, slate_date desc, imported_at desc);

create index if not exists thebatx_imports_active_slot_idx
  on public.thebatx_imports (season, slate_date, projection_role, slate_key, schedule_id)
  where superseded_at is null;

create index if not exists thebatx_imports_checksum_idx
  on public.thebatx_imports (season, projection_role, file_checksum);

create table if not exists public.thebatx_hitter_projections (
  import_id           uuid not null references public.thebatx_imports (id) on delete cascade,
  thebat_player_id    bigint not null,
  game_seq            smallint not null default 0,
  player_name         text not null,
  hand                text,
  team_abbr           text,
  opp_team_abbr       text,
  salary              integer,
  positions           text,
  lineup_pos          smallint,
  in_projected_lineup boolean,
  fpts                double precision,
  pa                  double precision,
  ab                  double precision,
  h                   double precision,
  hr                  double precision,
  r                   double precision,
  rbi                 double precision,
  sb                  double precision,
  bb                  double precision,
  k                   double precision,
  woba                double precision,
  cnwoba              double precision,
  floor               double precision,
  ceiling             double precision,
  pown                double precision,
  raw                 jsonb not null default '{}',
  primary key (import_id, thebat_player_id, game_seq)
);

create index if not exists thebatx_hitter_proj_player_idx
  on public.thebatx_hitter_projections (thebat_player_id);

create table if not exists public.thebatx_sp_projections (
  import_id           uuid not null references public.thebatx_imports (id) on delete cascade,
  thebat_player_id    bigint not null,
  schedule_id         bigint not null default 0,
  player_name         text not null,
  hand                text,
  team_abbr           text,
  opp_team_abbr       text,
  salary              integer,
  ip                  double precision,
  outs                double precision,
  era                 double precision,
  cnera               double precision,
  k                   double precision,
  bb                  double precision,
  h                   double precision,
  hr                  double precision,
  er                  double precision,
  w                   double precision,
  l                   double precision,
  qs                  double precision,
  cg                  double precision,
  fpts                double precision,
  floor               double precision,
  ceiling             double precision,
  pown                double precision,
  raw                 jsonb not null default '{}',
  primary key (import_id, thebat_player_id, schedule_id)
);

create index if not exists thebatx_sp_proj_player_idx
  on public.thebatx_sp_projections (thebat_player_id);

create or replace view public.thebatx_active_imports as
select *
from public.thebatx_imports
where superseded_at is null;

create or replace view public.thebatx_active_hitter_projections as
select p.*
from public.thebatx_hitter_projections p
join public.thebatx_active_imports i on i.id = p.import_id;

create or replace view public.thebatx_active_sp_projections as
select p.*
from public.thebatx_sp_projections p
join public.thebatx_active_imports i on i.id = p.import_id;
