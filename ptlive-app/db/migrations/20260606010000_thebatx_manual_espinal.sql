-- Santiago Espinal (THE BAT X) → MLBAM 669289 (espinsa01)

insert into public.thebatx_crosswalk_manual (thebat_player_id, mlbam_id, note)
values (1454828, 669289, 'Santiago Espinal (LAD) → espinsa01')
on conflict (thebat_player_id) do update set
  mlbam_id = excluded.mlbam_id,
  note = excluded.note,
  updated_at = now();
