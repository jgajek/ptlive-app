-- THE BAT X PLAYERID → MLBAM (via Chadwick register names + active roster team match).

create table if not exists public.thebatx_player_crosswalk (
  thebat_player_id  bigint primary key,
  mlbam_id          integer not null references public.players (mlbam_id),
  player_name       text not null,
  team_abbr         text,
  brefid            text,
  source            text not null default 'roster'
    check (source in ('roster', 'chadwick', 'manual')),
  refreshed_at      timestamptz not null default now()
);

create index if not exists thebatx_player_crosswalk_mlbam_idx
  on public.thebatx_player_crosswalk (mlbam_id);

create index if not exists thebatx_player_crosswalk_brefid_idx
  on public.thebatx_player_crosswalk (brefid)
  where brefid is not null;

alter table public.thebatx_player_crosswalk enable row level security;
create policy "thebatx_player_crosswalk_read"
  on public.thebatx_player_crosswalk for select using (true);
grant select on public.thebatx_player_crosswalk to PUBLIC;
