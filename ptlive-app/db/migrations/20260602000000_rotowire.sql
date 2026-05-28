-- RotoWire daily projection imports (one active import per season + slate date).

create table if not exists public.rotowire_imports (
  id                uuid primary key default gen_random_uuid(),
  season            integer not null,
  slate_date        date not null,
  source_path       text not null,
  file_checksum     text not null,
  rows_imported     integer not null default 0,
  rows_matched      integer not null default 0,
  imported_at       timestamptz not null default now(),
  superseded_at     timestamptz,
  superseded_by     uuid references public.rotowire_imports (id)
);

create unique index if not exists rotowire_imports_active_slate_uidx
  on public.rotowire_imports (season, slate_date)
  where superseded_at is null;

create index if not exists rotowire_imports_season_date_idx
  on public.rotowire_imports (season, slate_date desc, imported_at desc);

create index if not exists rotowire_imports_checksum_idx
  on public.rotowire_imports (season, file_checksum);

create table if not exists public.rotowire_projections (
  import_id           uuid not null references public.rotowire_imports (id) on delete cascade,
  player_name         text not null,
  join_name           text not null,
  rw_pos              text,
  rw_team             text,
  rw_opp              text,
  otp_franchise       text not null,
  card_id             bigint references public.pt_cards (card_id),
  brefid              text,
  has_batting         boolean not null default false,
  has_pitching        boolean not null default false,
  pitcher_role_used   text,
  pp_bat              double precision not null default 0,
  pp_sp               double precision not null default 0,
  pp_rp               double precision not null default 0,
  proj_ab             double precision,
  proj_h              double precision,
  proj_hr_bat         double precision,
  proj_ip             double precision,
  proj_k_pit          double precision,
  proj_w              double precision,
  proj_sv             double precision,
  proj_hld            double precision,
  proj_qs             double precision,
  raw                 jsonb not null default '{}',
  primary key (import_id, join_name, otp_franchise)
);

create index if not exists rotowire_projections_card_idx
  on public.rotowire_projections (import_id, card_id)
  where card_id is not null;

create or replace view public.rotowire_active_imports as
select *
from public.rotowire_imports
where superseded_at is null;

create or replace view public.rotowire_active_projections as
select p.*
from public.rotowire_projections p
join public.rotowire_active_imports i on i.id = p.import_id;
