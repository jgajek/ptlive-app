-- Manual THE BAT X PLAYERID → MLBAM overrides (survive crosswalk refresh).

create table if not exists public.thebatx_crosswalk_manual (
  thebat_player_id  bigint primary key,
  mlbam_id          integer not null references public.players (mlbam_id),
  note              text,
  updated_at        timestamptz not null default now()
);

comment on table public.thebatx_crosswalk_manual is
  'Hand-maintained THE BAT PLAYERID fixes; merged after auto crosswalk on refresh.';

insert into public.thebatx_crosswalk_manual (thebat_player_id, mlbam_id, note)
values
  (18007, 571771, 'Kike Hernandez → Enrique Hernández (LAD)'),
  (6538449, 803011, 'Samuel Antonacci → Sam Antonacci (CHW)'),
  (12568667, 694371, 'Thomas Troy → Tommy Troy (ARI)'),
  (2039964, 676282, 'Joseph Cantillo → Joey Cantillo (CLE)'),
  (1454828, 669289, 'Santiago Espinal (LAD) → espinsa01')
on conflict (thebat_player_id) do update set
  mlbam_id = excluded.mlbam_id,
  note = excluded.note,
  updated_at = now();
