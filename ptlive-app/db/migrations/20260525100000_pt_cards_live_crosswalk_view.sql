-- Resolve MLBAM via crosswalk join (pt_cards.brefid → player_id_crosswalk), not stored mlbam_id.

create or replace view public.pt_cards_live as
select
  c.card_id,
  c.season,
  c.brefid,
  x.mlbam_id,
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
left join public.player_id_crosswalk x on x.brefid = c.brefid
left join public.players p on p.mlbam_id = x.mlbam_id;

grant select on public.pt_cards_live to PUBLIC;
