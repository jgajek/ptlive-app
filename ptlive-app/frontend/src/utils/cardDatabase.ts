import type { PlayerCardSummary, PpSeasonSummary } from "../types";

export type CardDatabaseView = "hitters" | "pitchers";

export function isHitterPoolCard(card: PlayerCardSummary): boolean {
  return card.position_code !== "1" || card.is_two_way;
}

export function isPitcherPoolCard(card: PlayerCardSummary): boolean {
  /** Two-way players (e.g. Ohtani) may be carded as DH/UTIL, not position_code pitcher. */
  if (card.is_two_way) return true;
  return card.position_code === "1";
}

export function formatCardDatabasePos(
  card: PlayerCardSummary,
  view: CardDatabaseView,
): string {
  if (view === "pitchers" || card.position_code === "1") {
    if (card.is_two_way) return "TW";
    const sub = (card.pitcher_subtype ?? "").trim().toUpperCase();
    if (sub === "SP" || sub === "RP" || sub === "CL") return sub;
    return "P";
  }
  return card.position_label;
}

export function ppSeasonForCard(
  card: PlayerCardSummary,
  view: CardDatabaseView,
): PpSeasonSummary | null | undefined {
  if (view === "hitters") {
    return card.batter_pp_season;
  }
  const sub = (card.pitcher_subtype ?? "").trim().toUpperCase();
  if (sub === "RP" || sub === "CL") {
    return card.rp_pp_season;
  }
  return card.sp_pp_season;
}

export function formatSeasonPpStat(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
}
