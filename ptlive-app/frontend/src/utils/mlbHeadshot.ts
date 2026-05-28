/** Official MLB team logo (SVG) from MLB Static CDN. */
export function mlbTeamLogoUrl(mlbTeamId: number): string {
  return `https://www.mlbstatic.com/team-logos/team-primary-on-light/${mlbTeamId}.svg`;
}

/** MLB Static CDN headshot URL — square crop at source to avoid stretch in the UI. */
export function mlbHeadshotUrl(mlbamId: number | null | undefined, size = 180): string {
  const crop = `c_fill,w_${size},h_${size},g_face`;
  if (mlbamId == null) {
    return `https://img.mlbstatic.com/mlb-photos/image/upload/d_people:generic:headshot:67:current.png/${crop},q_auto:best/v1/people/0/headshot/67/current`;
  }
  return `https://img.mlbstatic.com/mlb-photos/image/upload/d_people:generic:headshot:67:current.png/${crop},q_auto:best/v1/people/${mlbamId}/headshot/67/current`;
}

export function playerCardPath(cardId: number): string {
  return `/player-cards/${cardId}`;
}

export function playerByMlbamPath(mlbamId: number): string {
  return `/players/${mlbamId}`;
}

export function playerLinkPath(
  cardId?: number | null,
  mlbamId?: number | null,
): string | null {
  if (cardId != null) return playerCardPath(cardId);
  if (mlbamId != null) return playerByMlbamPath(mlbamId);
  return null;
}

/** Full MLB team label from synced ``teams.name`` (official MLB name). */
export function formatMlbTeamName(team: {
  mlb_team_name?: string | null;
  location_name?: string | null;
  team_name?: string | null;
  name?: string | null;
  abbreviation?: string | null;
}): string {
  if (team.mlb_team_name) return team.mlb_team_name;
  if (team.name) return team.name;
  const loc = (team.location_name ?? "").trim();
  const nick = (team.team_name ?? "").trim();
  if (loc && nick) return `${loc} ${nick}`;
  return team.abbreviation ?? "—";
}
