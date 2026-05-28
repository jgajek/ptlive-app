-- OOTP brefid ↔ MLBAM via Chadwick register (pybaseball) + manual name/team fallback.

create table if not exists public.player_id_crosswalk (
  brefid        text primary key,
  mlbam_id      integer not null,
  name_first    text,
  name_last     text,
  source        text not null default 'chadwick'
    check (source in ('chadwick', 'manual')),
  refreshed_at  timestamptz not null default now()
);

create index if not exists player_id_crosswalk_mlbam_idx
  on public.player_id_crosswalk (mlbam_id);

-- OOTP brefids may differ from Chadwick bbref for the same MLBAM id.
alter table public.player_id_crosswalk
  drop constraint if exists player_id_crosswalk_mlbam_id_key;

alter table public.player_id_crosswalk enable row level security;
create policy "player_id_crosswalk_read"
  on public.player_id_crosswalk for select using (true);
grant select on public.player_id_crosswalk to PUBLIC;
