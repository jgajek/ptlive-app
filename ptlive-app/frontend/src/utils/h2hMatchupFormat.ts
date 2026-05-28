import type { SavantFormat } from "./savantStats";

/** Format a Log5 matchup rate (0–1) for display in the middle panel. */
export function formatH2hMatchupRate(rate: number, format: SavantFormat): string {
  if (format === "pct") {
    return `${(rate * 100).toFixed(1)}%`;
  }
  if (format === "rate") {
    return rate.toFixed(3).replace(/^0(?=\.)/, "");
  }
  return rate.toFixed(3).replace(/^0(?=\.)/, "");
}
