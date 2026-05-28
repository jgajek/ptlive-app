/**
 * Browser-local roster state shared across PT Live routes (same origin).
 *
 * Keys use the `ptlive-` prefix. Future features (e.g. daily leaderboard)
 * should add helpers here or sibling modules that follow the same pattern.
 */

import { ROSTER_SLOTS, type RosterSlot } from "./rosterRules";

/** localStorage key prefix for per-season roster slot → card_id assignments. */
export const ROSTER_ASSIGNMENTS_KEY_PREFIX = "ptlive-roster-assignments";

/** localStorage key for last-selected roster builder slot. */
export const ROSTER_SELECTED_SLOT_KEY = "ptlive-roster-selected-slot";

/** localStorage key for SP pool table sort (SP1/SP2). */
export const SP_POOL_SORT_KEY = "ptlive-sp-pool-sort";

/** localStorage key for hitter pool table sort (C, IF, OF, UTIL, DH). */
export const HITTER_POOL_SORT_KEY = "ptlive-hitter-pool-sort";

export type SpPoolSortKey =
  | "sp_median_pp"
  | "sp_max_pp"
  | "sp_pp_per_game"
  | "thebatx_pp"
  | "rotowire_pp_sp"
  | "odds_pp_sp"
  | "sp_xera"
  | "sp_k_percent"
  | "sp_bb_percent"
  | "sp_brl_percent";

const SP_POOL_SORT_KEYS: readonly SpPoolSortKey[] = [
  "sp_median_pp",
  "sp_max_pp",
  "sp_pp_per_game",
  "thebatx_pp",
  "rotowire_pp_sp",
  "odds_pp_sp",
  "sp_xera",
  "sp_k_percent",
  "sp_bb_percent",
  "sp_brl_percent",
];

function isSpPoolSortKey(value: string): value is SpPoolSortKey {
  return (SP_POOL_SORT_KEYS as readonly string[]).includes(value);
}

export function loadSpPoolSort(): { key: SpPoolSortKey; desc: boolean } {
  const fallback = { key: "sp_pp_per_game" as const, desc: true };
  try {
    const raw = localStorage.getItem(SP_POOL_SORT_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as { key?: string; desc?: boolean };
    if (!parsed.key || !isSpPoolSortKey(parsed.key)) return fallback;
    return { key: parsed.key, desc: parsed.desc !== false };
  } catch {
    return fallback;
  }
}

export function saveSpPoolSort(key: SpPoolSortKey, desc: boolean): void {
  localStorage.setItem(SP_POOL_SORT_KEY, JSON.stringify({ key, desc }));
}

export type HitterPoolSortKey =
  | "bat_median_pp"
  | "bat_max_pp"
  | "bat_pp_per_game"
  | "thebatx_pp"
  | "rotowire_pp_bat"
  | "odds_pp_bat"
  | "xwoba"
  | "xba"
  | "xslg";

const HITTER_POOL_SORT_KEYS: readonly HitterPoolSortKey[] = [
  "bat_median_pp",
  "bat_max_pp",
  "bat_pp_per_game",
  "thebatx_pp",
  "rotowire_pp_bat",
  "odds_pp_bat",
  "xwoba",
  "xba",
  "xslg",
];

function isHitterPoolSortKey(value: string): value is HitterPoolSortKey {
  return (HITTER_POOL_SORT_KEYS as readonly string[]).includes(value);
}

export function loadHitterPoolSort(): { key: HitterPoolSortKey; desc: boolean } {
  const fallback = { key: "bat_pp_per_game" as const, desc: true };
  try {
    const raw = localStorage.getItem(HITTER_POOL_SORT_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as { key?: string; desc?: boolean };
    if (!parsed.key || !isHitterPoolSortKey(parsed.key)) return fallback;
    return { key: parsed.key, desc: parsed.desc !== false };
  } catch {
    return fallback;
  }
}

export function saveHitterPoolSort(key: HitterPoolSortKey, desc: boolean): void {
  localStorage.setItem(HITTER_POOL_SORT_KEY, JSON.stringify({ key, desc }));
}

/** localStorage key for RP pool table sort (RP1/RP2). */
export const RP_POOL_SORT_KEY = "ptlive-rp-pool-sort";

export type RpPoolSortKey =
  | "rp_median_pp"
  | "rp_max_pp"
  | "rp_pp_per_game"
  | "rp_saves"
  | "rp_holds"
  | "rp_fresh"
  | "team_vegas_p_win"
  | "team_vegas_spread_abs"
  | "rp_opp_matchup"
  | "rp_opp_rpg";

const RP_POOL_SORT_KEYS: readonly RpPoolSortKey[] = [
  "rp_median_pp",
  "rp_max_pp",
  "rp_pp_per_game",
  "rp_saves",
  "rp_holds",
  "rp_fresh",
  "team_vegas_p_win",
  "team_vegas_spread_abs",
  "rp_opp_matchup",
  "rp_opp_rpg",
];

function isRpPoolSortKey(value: string): value is RpPoolSortKey {
  return (RP_POOL_SORT_KEYS as readonly string[]).includes(value);
}

export function loadRpPoolSort(): { key: RpPoolSortKey; desc: boolean } {
  const fallback = { key: "rp_pp_per_game" as const, desc: true };
  try {
    const raw = localStorage.getItem(RP_POOL_SORT_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as { key?: string; desc?: boolean };
    if (!parsed.key || !isRpPoolSortKey(parsed.key)) return fallback;
    return { key: parsed.key, desc: parsed.desc !== false };
  } catch {
    return fallback;
  }
}

export function saveRpPoolSort(key: RpPoolSortKey, desc: boolean): void {
  localStorage.setItem(RP_POOL_SORT_KEY, JSON.stringify({ key, desc }));
}

/** Slot code → PT Live card_id for the user's built roster. */
export type RosterAssignments = Partial<Record<RosterSlot, number>>;

export function rosterAssignmentsStorageKey(season: number): string {
  return `${ROSTER_ASSIGNMENTS_KEY_PREFIX}-${season}`;
}

function sanitizeAssignments(raw: unknown): RosterAssignments {
  if (!raw || typeof raw !== "object") return {};
  const parsed = raw as Record<string, unknown>;
  const out: RosterAssignments = {};
  for (const slot of ROSTER_SLOTS) {
    const id = parsed[slot];
    if (typeof id === "number" && Number.isFinite(id)) out[slot] = id;
  }
  return out;
}

/** Load the saved roster for a season, or an empty object if none / invalid. */
export function loadRosterAssignments(season: number): RosterAssignments {
  try {
    const raw = localStorage.getItem(rosterAssignmentsStorageKey(season));
    if (!raw) return {};
    return sanitizeAssignments(JSON.parse(raw));
  } catch {
    return {};
  }
}

/** Persist the full roster assignment map for a season. */
export function saveRosterAssignments(season: number, assignments: RosterAssignments): void {
  localStorage.setItem(
    rosterAssignmentsStorageKey(season),
    JSON.stringify(assignments),
  );
}

/** Remove saved roster for a season. */
export function clearRosterAssignments(season: number): void {
  localStorage.removeItem(rosterAssignmentsStorageKey(season));
}

/** Saved roster for the highest season key found in localStorage. */
export function loadLatestRosterAssignmentsPayload(): Record<string, number> {
  let bestSeason = -1;
  let best: RosterAssignments = {};
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i);
    if (!key?.startsWith(`${ROSTER_ASSIGNMENTS_KEY_PREFIX}-`)) continue;
    const season = Number(key.slice(ROSTER_ASSIGNMENTS_KEY_PREFIX.length + 1));
    if (!Number.isFinite(season) || season < bestSeason) continue;
    bestSeason = season;
    best = loadRosterAssignments(season);
  }
  return rosterAssignmentsPayload(best);
}

/** API-ready map of filled slots only (string keys). */
export function rosterAssignmentsPayload(
  assignments: RosterAssignments,
): Record<string, number> {
  const out: Record<string, number> = {};
  for (const slot of ROSTER_SLOTS) {
    const id = assignments[slot];
    if (id != null) out[slot] = id;
  }
  return out;
}

export function filledRosterSlotCount(assignments: RosterAssignments): number {
  return ROSTER_SLOTS.filter((slot) => assignments[slot] != null).length;
}

export function assignedCardIds(assignments: RosterAssignments): number[] {
  return ROSTER_SLOTS.map((slot) => assignments[slot]).filter(
    (id): id is number => id != null,
  );
}

function isRosterSlot(value: string): value is RosterSlot {
  return (ROSTER_SLOTS as readonly string[]).includes(value);
}

/** Last roster builder slot selected in this browser, or ``C`` if unset / invalid. */
export function loadSelectedRosterSlot(): RosterSlot {
  try {
    const raw = localStorage.getItem(ROSTER_SELECTED_SLOT_KEY);
    if (raw && isRosterSlot(raw)) return raw;
  } catch {
    /* ignore */
  }
  return "C";
}

/** Remember the active roster builder slot across page reloads. */
export function saveSelectedRosterSlot(slot: RosterSlot): void {
  localStorage.setItem(ROSTER_SELECTED_SLOT_KEY, slot);
}
