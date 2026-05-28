-- Joseph Cantillo (THE BAT X) → Joey Cantillo (MLBAM 676282)

insert into public.thebatx_crosswalk_manual (thebat_player_id, mlbam_id, note)
values (2039964, 676282, 'Joseph Cantillo → Joey Cantillo (CLE)')
on conflict (thebat_player_id) do update set
  mlbam_id = excluded.mlbam_id,
  note = excluded.note,
  updated_at = now();
