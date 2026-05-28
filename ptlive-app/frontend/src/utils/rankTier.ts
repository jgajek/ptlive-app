/** Map MLB rank (1 = best) to display tier 1–6 for color gradient. */
export function rankTier(rank: number, total = 30): 1 | 2 | 3 | 4 | 5 | 6 {
  if (rank < 1) return 6;
  const t = Math.min(total, Math.max(1, rank));
  const bucket = Math.ceil((t / total) * 6);
  return Math.min(6, Math.max(1, bucket)) as 1 | 2 | 3 | 4 | 5 | 6;
}

/** Convert league rank (1 = best) to a 0–100 percentile for Savant-style bars. */
export function rankToPercentile(rank: number | null | undefined, total = 30): number | null {
  if (rank == null || rank < 1 || total < 2) return null;
  const clamped = Math.min(total, Math.max(1, rank));
  return Math.round(((total - clamped) / (total - 1)) * 100);
}
