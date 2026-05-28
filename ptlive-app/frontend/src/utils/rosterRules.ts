export const ROSTER_SLOTS = [
  "C",
  "1B",
  "2B",
  "3B",
  "SS",
  "LF",
  "CF",
  "RF",
  "DH",
  "UTIL1",
  "UTIL2",
  "SP1",
  "SP2",
  "RP1",
  "RP2",
] as const;

export type RosterSlot = (typeof ROSTER_SLOTS)[number];

const BATTER_SLOTS = new Set<RosterSlot>([
  "C",
  "1B",
  "2B",
  "3B",
  "SS",
  "LF",
  "CF",
  "RF",
  "DH",
  "UTIL1",
  "UTIL2",
]);

export function isBatterSlot(slot: RosterSlot): boolean {
  return BATTER_SLOTS.has(slot);
}

const SP_SLOTS = new Set<RosterSlot>(["SP1", "SP2"]);

export function isSpSlot(slot: RosterSlot): boolean {
  return SP_SLOTS.has(slot);
}

const RP_SLOTS = new Set<RosterSlot>(["RP1", "RP2"]);

export function isRpSlot(slot: RosterSlot): boolean {
  return RP_SLOTS.has(slot);
}

/** Active MLB roster and eligible for the pool filter (slot-aware). */
export function isReadyForTodayPool(
  card: {
    is_on_active_roster: boolean;
    is_on_injured_list: boolean;
    has_game_today?: boolean;
    is_probable_starter_on_slate?: boolean | null;
  },
  slot?: RosterSlot,
): boolean {
  if (!card.is_on_active_roster || card.is_on_injured_list) {
    return false;
  }
  if (slot != null && isSpSlot(slot)) {
    return card.is_probable_starter_on_slate === true;
  }
  return card.has_game_today === true;
}

export const TIER_CAPS = {
  perfect: 2,
  diamond: 3,
  gold: 4,
} as const;

export type TierBucket = keyof typeof TIER_CAPS;

/** Baseball-Reference ids with explicit two-way eligibility (e.g. Shohei Ohtani). */
export const OHTANI_BREF_IDS = new Set(["ohtansh01"]);

const TWO_WAY_BAT_SLOTS = new Set<RosterSlot>(["DH", "UTIL1", "UTIL2"]);
const TWO_WAY_SP_SLOTS = new Set<RosterSlot>(["SP1", "SP2"]);

const SLOT_POS_CODE: Record<string, string> = {
  C: "2",
  "1B": "3",
  "2B": "4",
  "3B": "5",
  SS: "6",
  LF: "7",
  CF: "8",
  RF: "9",
};

const SP_ROLES = new Set(["11"]);
const RP_ROLES = new Set(["12", "13"]);

const SUBTYPE_TO_ROLE: Record<string, string> = {
  SP: "11",
  RP: "12",
  CL: "13",
};

export function pitcherRoleCode(
  positionCode: string,
  pitcherSubtype: string | null | undefined,
): string {
  if (positionCode !== "1") return "";
  const sub = (pitcherSubtype ?? "").trim().toUpperCase();
  return SUBTYPE_TO_ROLE[sub] ?? "";
}

export function isTwoWayPlayer(
  isTwoWay: boolean,
  brefid: string | null | undefined,
): boolean {
  if (isTwoWay) return true;
  const b = (brefid ?? "").trim();
  return b.length > 0 && OHTANI_BREF_IDS.has(b);
}

export function eligibleForSlot(
  positionCode: string,
  pitcherSubtype: string | null | undefined,
  slot: RosterSlot,
  options?: { isTwoWay?: boolean; brefid?: string | null },
): boolean {
  const pos = (positionCode ?? "").trim();
  const pr = pitcherRoleCode(pos, pitcherSubtype);
  const tw = isTwoWayPlayer(options?.isTwoWay ?? false, options?.brefid);

  if (TWO_WAY_BAT_SLOTS.has(slot)) {
    if (tw) return true;
    return pos !== "1";
  }
  if (TWO_WAY_SP_SLOTS.has(slot)) {
    if (tw) return true;
    return pos === "1" && SP_ROLES.has(pr);
  }
  if (slot === "RP1" || slot === "RP2") {
    return pos === "1" && RP_ROLES.has(pr);
  }
  return pos === SLOT_POS_CODE[slot];
}

export function ppForSlot(
  slot: RosterSlot,
  ppBat: number,
  ppSp: number,
  ppRp: number,
): number {
  if (slot === "SP1" || slot === "SP2") return ppSp;
  if (slot === "RP1" || slot === "RP2") {
    return ppSp + ppRp;
  }
  return ppBat;
}

function consumeTierSlot(
  rating: number,
  remaining: Record<TierBucket, number>,
): boolean {
  let order: TierBucket[];
  if (rating >= 100) {
    order = ["perfect"];
  } else if (rating >= 90) {
    order = ["diamond", "perfect"];
  } else if (rating >= 80) {
    order = ["gold", "diamond", "perfect"];
  } else {
    return true;
  }

  for (const bucket of order) {
    if (remaining[bucket] > 0) {
      remaining[bucket] -= 1;
      return true;
    }
  }
  return false;
}

export interface TierSlotUsage {
  used: Record<TierBucket, number>;
  caps: Record<TierBucket, number>;
  overflowCount: number;
  valid: boolean;
}

/** Assign premium slots with substitution; highest OVR cards claim slots first. */
export function assignTierSlots(
  cards: { card_value: number }[],
): TierSlotUsage {
  const remaining: Record<TierBucket, number> = {
    perfect: TIER_CAPS.perfect,
    diamond: TIER_CAPS.diamond,
    gold: TIER_CAPS.gold,
  };
  const capCards = cards
    .filter((c) => c.card_value >= 80)
    .sort((a, b) => b.card_value - a.card_value);

  let overflowCount = 0;
  for (const c of capCards) {
    if (!consumeTierSlot(c.card_value, remaining)) {
      overflowCount += 1;
    }
  }

  return {
    used: {
      perfect: TIER_CAPS.perfect - remaining.perfect,
      diamond: TIER_CAPS.diamond - remaining.diamond,
      gold: TIER_CAPS.gold - remaining.gold,
    },
    caps: { ...TIER_CAPS },
    overflowCount,
    valid: overflowCount === 0,
  };
}

export function tierViolations(cards: { card_value: number; player_name?: string }[]): string[] {
  const usage = assignTierSlots(cards);
  if (usage.valid) return [];
  return [
    `Premium tier slots full (${usage.overflowCount} card${usage.overflowCount === 1 ? "" : "s"} over cap)`,
  ];
}

export function rosterValid(cards: { card_value: number }[]): boolean {
  return assignTierSlots(cards).valid;
}

/** True when every slot is filled and tier caps are satisfied (required to save to DB). */
export function rosterIsSaveable(
  assignments: Partial<Record<RosterSlot, number>>,
  assignedCards: { card_value: number }[],
): boolean {
  const filled = ROSTER_SLOTS.filter((slot) => assignments[slot] != null).length;
  if (filled !== ROSTER_SLOTS.length) return false;
  return rosterValid(assignedCards);
}

export function wouldRosterAcceptCard(
  assigned: { card_value: number }[],
  newCard: { card_value: number },
): boolean {
  return rosterValid([...assigned, newCard]);
}
