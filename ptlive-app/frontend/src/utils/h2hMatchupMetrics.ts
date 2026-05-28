import type { SavantPercentileMetric } from "./savantStats";

/** H2H stats shown on both sides (same label, opposing roles). */
export const H2H_MATCHUP_METRICS: SavantPercentileMetric[] = [
  { label: "xBA", percentileKey: "pct_xba", valueKey: "est_ba", format: "rate" },
  { label: "Barrel %", percentileKey: "pct_brl_percent", valueKey: "brl_percent", format: "pct" },
  {
    label: "Chase %",
    percentileKey: "pct_chase_percent",
    valueKey: "chase_percent",
    format: "pct",
  },
  {
    label: "Whiff %",
    percentileKey: "pct_whiff_percent",
    valueKey: "whiff_percent",
    format: "pct",
  },
  { label: "K %", percentileKey: "pct_k_percent", valueKey: "k_percent", format: "pct" },
  { label: "BB %", percentileKey: "pct_bb_percent", valueKey: "bb_percent", format: "pct" },
];

export function h2hMatchupRowKey(metric: SavantPercentileMetric): string {
  return metric.percentileKey ?? metric.label;
}
