-- Hand-maintained OOTP brefid → MLBAM overrides (survive crosswalk refresh).

create table if not exists public.player_id_crosswalk_manual (
  brefid        text primary key,
  mlbam_id      integer not null references public.players (mlbam_id),
  note          text,
  updated_at    timestamptz not null default now()
);

comment on table public.player_id_crosswalk_manual is
  'Hand-maintained brefid fixes; merged after auto manual matching on crosswalk refresh.';

insert into public.player_id_crosswalk_manual (brefid, mlbam_id, note)
values
  (
    'pallet000pey',
    688883,
    'Peyton Pallette — Rule 5 CLE/CHW; not on 40-man during auto match'
  ),
  (
    'pushar000mat',
    690155,
    'Matt Pushard — Rule 5 STL; not on 40-man during auto match'
  )
on conflict (brefid) do update set
  mlbam_id = excluded.mlbam_id,
  note = excluded.note,
  updated_at = now();

insert into public.player_id_crosswalk (
  brefid, mlbam_id, name_first, name_last, source, refreshed_at
)
select
  m.brefid,
  m.mlbam_id,
  c.first_name,
  c.last_name,
  'manual',
  now()
from public.player_id_crosswalk_manual m
join public.pt_cards c on c.brefid = m.brefid
on conflict (brefid) do update set
  mlbam_id = excluded.mlbam_id,
  name_first = excluded.name_first,
  name_last = excluded.name_last,
  source = excluded.source,
  refreshed_at = excluded.refreshed_at
where player_id_crosswalk.source = 'manual';
