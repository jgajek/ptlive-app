-- PT Live card database: OOTP pt_card_list.csv imports.

create table if not exists public.pt_card_imports (
  id                uuid primary key default gen_random_uuid(),
  season            integer not null,
  source_path       text not null,
  file_checksum     text not null,
  source_mtime      timestamptz,
  cards_seen        integer not null default 0,
  cards_added       integer not null default 0,
  cards_updated     integer not null default 0,
  cards_unchanged   integer not null default 0,
  imported_at       timestamptz not null default now()
);

create index if not exists pt_card_imports_season_idx
  on public.pt_card_imports (season, imported_at desc);

create table if not exists public.pt_cards (
  card_id             bigint primary key,
  season              integer not null,
  brefid              text,
  mlbam_id            integer references public.players (mlbam_id),
  card_value          integer not null,
  tier_export         integer,
  tier                text not null check (
    tier in ('perfect', 'diamond', 'gold', 'silver', 'bronze', 'iron')
  ),
  position_code       text not null,
  position_label      text not null,
  pitcher_subtype     text check (pitcher_subtype in ('SP', 'RP', 'CL')),
  is_two_way          boolean not null default false,
  franchise           text,
  team_name           text,
  first_name          text,
  last_name           text,
  card_title          text,
  source_export_date  date,
  last_import_id      uuid references public.pt_card_imports (id),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

create index if not exists pt_cards_season_idx on public.pt_cards (season);
create index if not exists pt_cards_brefid_idx on public.pt_cards (brefid) where brefid is not null;
create index if not exists pt_cards_mlbam_idx on public.pt_cards (mlbam_id) where mlbam_id is not null;
create index if not exists pt_cards_tier_idx on public.pt_cards (tier);
create index if not exists pt_cards_position_idx on public.pt_cards (position_label);

create table if not exists public.pt_card_history (
  id                  uuid primary key default gen_random_uuid(),
  card_id             bigint not null,
  season              integer not null,
  import_id           uuid not null references public.pt_card_imports (id),
  valid_from          timestamptz not null default now(),
  brefid              text,
  mlbam_id            integer,
  card_value          integer not null,
  tier_export         integer,
  tier                text not null,
  position_code       text not null,
  position_label      text not null,
  pitcher_subtype     text,
  is_two_way          boolean not null default false,
  franchise           text,
  team_name           text,
  first_name          text,
  last_name           text,
  card_title          text,
  source_export_date  date
);

create index if not exists pt_card_history_card_idx
  on public.pt_card_history (card_id, valid_from desc);
create index if not exists pt_card_history_import_idx
  on public.pt_card_history (import_id);

drop trigger if exists pt_cards_updated_at on public.pt_cards;
create trigger pt_cards_updated_at
  before update on public.pt_cards
  for each row execute function public.set_updated_at();

create or replace view public.pt_cards_live as
select
  c.card_id,
  c.season,
  c.brefid,
  c.mlbam_id,
  p.full_name as player_full_name,
  c.card_value,
  c.tier_export,
  c.tier,
  c.position_code,
  c.position_label,
  c.pitcher_subtype,
  c.is_two_way,
  c.franchise,
  c.team_name,
  c.first_name,
  c.last_name,
  c.card_title,
  c.source_export_date,
  c.updated_at
from public.pt_cards c
left join public.players p on p.mlbam_id = c.mlbam_id;
