/**
 * PT Live PP performance color tiers (2026 boxscore calibration).
 * Red (worst) → Violet (best); DNP is separate from Red.
 */

export type PpPerformanceTier =
  | "red"
  | "orange"
  | "yellow"
  | "green"
  | "blue"
  | "violet";

export type PpPerformanceTierOrDnp = PpPerformanceTier | "dnp";

export type PlayerPpRole = "hitter" | "sp" | "rp";

/** Upper inclusive bound per tier (red … blue); above blue max → violet. */
const PLAYER_PP_MAX: Record<PlayerPpRole, [number, number, number, number, number]> = {
  hitter: [0, 3, 8, 15, 25],
  sp: [12, 18, 26, 38, 53],
  rp: [2, 5, 8, 15, 26],
};

/** Upper inclusive bound for roster daily total (15 slots). */
const ROSTER_DAILY_PP_MAX: [number, number, number, number, number] = [
  99, 149, 199, 259, 319,
];

const TIER_ORDER: PpPerformanceTier[] = [
  "red",
  "orange",
  "yellow",
  "green",
  "blue",
  "violet",
];

function tierFromMaxBounds(pp: number, maxBounds: [number, number, number, number, number]): PpPerformanceTier {
  const p = Math.round(pp);
  for (let i = 0; i < TIER_ORDER.length - 1; i++) {
    if (p <= maxBounds[i]) return TIER_ORDER[i];
  }
  return "violet";
}

export function getPlayerGamePpTier(
  role: PlayerPpRole,
  pp: number,
  didNotPlay?: boolean,
): PpPerformanceTierOrDnp {
  if (didNotPlay) return "dnp";
  return tierFromMaxBounds(pp, PLAYER_PP_MAX[role]);
}

export function getRosterDailyPpTier(pp: number): PpPerformanceTier {
  return tierFromMaxBounds(pp, ROSTER_DAILY_PP_MAX);
}

export function playerGamePpTierClass(
  role: PlayerPpRole,
  pp: number,
  didNotPlay?: boolean,
): string {
  return `ptlive-performance-tier--${getPlayerGamePpTier(role, pp, didNotPlay)}`;
}

export function rosterDailyPpBadgeClass(pp: number): string {
  return `leaderboard-total-pp-badge--${getRosterDailyPpTier(pp)}`;
}

const TIER_LABEL: Record<PpPerformanceTierOrDnp, string> = {
  red: "Red",
  orange: "Orange",
  yellow: "Yellow",
  green: "Green",
  blue: "Blue",
  violet: "Violet",
  dnp: "Did not play",
};

export function ppPerformanceTierLabel(tier: PpPerformanceTierOrDnp): string {
  return TIER_LABEL[tier];
}

export function playerGamePpTierTitle(
  role: PlayerPpRole,
  pp: number,
  didNotPlay?: boolean,
): string {
  const tier = getPlayerGamePpTier(role, pp, didNotPlay);
  if (tier === "dnp") return TIER_LABEL.dnp;
  return `${TIER_LABEL[tier]} day · ${Math.round(pp)} PP`;
}

export function rosterDailyPpTierTitle(pp: number): string {
  const tier = getRosterDailyPpTier(pp);
  return `${TIER_LABEL[tier]} roster day · ${Math.round(pp)} total PP`;
}
