import type { PpSeasonSummary, RosterBuilderCard } from "../types";
import {
  isRpSlot,
  isSpSlot,
  ppForSlot,
  ROSTER_SLOTS,
  type RosterSlot,
} from "./rosterRules";
import type { RosterAssignments } from "./rosterStorage";

export interface RosterSummaryMetrics {
  filled_slots: number;
  med_pp_sum: number | null;
  pp_per_game_sum: number | null;
  batx_pp_total: number;
  rotowire_pp_total: number;
  odds_pp_total: number;
}

function seasonSummaryForSlot(
  card: RosterBuilderCard,
  slot: RosterSlot,
): PpSeasonSummary | null | undefined {
  if (isSpSlot(slot)) return card.sp_pp_season;
  if (isRpSlot(slot)) return card.rp_pp_season;
  return card.batter_pp_season;
}

function projectionComponents(
  card: RosterBuilderCard,
  source: "batx" | "rotowire" | "odds",
): [number, number, number] {
  if (source === "batx") {
    return [card.thebatx_pp ?? 0, card.thebatx_sp_pp ?? 0, 0];
  }
  if (source === "rotowire") {
    return [
      card.rotowire_pp_bat ?? 0,
      card.rotowire_pp_sp ?? 0,
      card.rotowire_pp_rp ?? 0,
    ];
  }
  return [
    card.odds_pp_bat ?? 0,
    card.odds_pp_sp ?? 0,
    card.odds_pp_rp ?? 0,
  ];
}

function projectedPpForSlot(
  card: RosterBuilderCard,
  slot: RosterSlot,
  source: "batx" | "rotowire" | "odds",
): number {
  const [ppBat, ppSp, ppRp] = projectionComponents(card, source);
  return ppForSlot(slot, ppBat, ppSp, ppRp);
}

export function computeRosterSummaryMetrics(
  assignments: RosterAssignments,
  cardById: Map<number, RosterBuilderCard>,
): RosterSummaryMetrics {
  let medSum = 0;
  let medCount = 0;
  let ppgSum = 0;
  let ppgCount = 0;
  let batxTotal = 0;
  let rotowireTotal = 0;
  let oddsTotal = 0;
  let filled = 0;

  for (const slot of ROSTER_SLOTS) {
    const cardId = assignments[slot];
    if (cardId == null) continue;
    const card = cardById.get(cardId);
    if (!card) continue;
    filled += 1;
    const summary = seasonSummaryForSlot(card, slot);
    if (summary?.median_pp != null) {
      medSum += summary.median_pp;
      medCount += 1;
    }
    if (summary?.pp_per_game != null) {
      ppgSum += summary.pp_per_game;
      ppgCount += 1;
    }
    batxTotal += projectedPpForSlot(card, slot, "batx");
    rotowireTotal += projectedPpForSlot(card, slot, "rotowire");
    oddsTotal += projectedPpForSlot(card, slot, "odds");
  }

  const round1 = (n: number) => Math.round(n * 10) / 10;

  return {
    filled_slots: filled,
    med_pp_sum: medCount > 0 ? round1(medSum) : null,
    pp_per_game_sum: ppgCount > 0 ? round1(ppgSum) : null,
    batx_pp_total: round1(batxTotal),
    rotowire_pp_total: round1(rotowireTotal),
    odds_pp_total: round1(oddsTotal),
  };
}

export function formatSummaryMetric(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return value.toFixed(1);
}
