import type { CardPpDetailResponse, DailyPpColumn } from "../../types";
import { statCountValue } from "./format";
import { ppVolumeLabel, showPitchCount } from "./breakdownRows";

/** Normalized PP breakdown payload for a single tooltip body. */
export type PpBreakdownModel = {
  playerName?: string | null;
  breakdown: Record<string, number>;
  statCounts?: Record<string, number | string>;
  columns: DailyPpColumn[];
  scoringMode: string;
  ppTotal: number;
  hasLiveGame: boolean;
  liveGameLine?: string | null;
  metaParts: string[];
  spotStartSpScoring?: boolean;
};

function volumeMetaParts(
  scoringMode: string,
  plateAppearances: number | null | undefined,
  pitchesThrown: number | null | undefined,
): string[] {
  const parts: string[] = [];
  const volumeLabel = ppVolumeLabel(scoringMode);
  if (plateAppearances != null) {
    parts.push(`${plateAppearances} ${volumeLabel}`);
  }
  if (showPitchCount(scoringMode) && pitchesThrown != null) {
    parts.push(`${pitchesThrown} PC`);
  }
  return parts;
}

export function breakdownRowsFromModel(model: PpBreakdownModel): DailyPpColumn[] {
  const seen = new Set<string>();
  const rows: DailyPpColumn[] = [];
  for (const col of model.columns) {
    if (seen.has(col.key)) continue;
    const pp = model.breakdown[col.key];
    const count = statCountValue(model.statCounts, col.key);
    const hasPp = pp != null && pp !== 0;
    const hasCount = count != null;
    if (!hasPp && !hasCount) continue;
    seen.add(col.key);
    rows.push(col);
  }
  return rows;
}

export function detailToBreakdownModel(detail: CardPpDetailResponse): PpBreakdownModel {
  return {
    playerName: detail.player_name,
    breakdown: detail.breakdown,
    statCounts: detail.stat_counts,
    columns: detail.columns,
    scoringMode: detail.scoring_mode,
    ppTotal: detail.pp_total,
    hasLiveGame: detail.has_live_game,
    liveGameLine: detail.live_game_line,
    metaParts: [
      `${detail.date} (ET)`,
      `${detail.games} G`,
      ...volumeMetaParts(
        detail.scoring_mode,
        detail.plate_appearances,
        detail.pitches_thrown,
      ),
      `${Math.round(detail.pp_total)} PP`,
    ],
  };
}

/** Leaderboard / performance timeline slot for card-pp-detail API. */
export function ppDetailSlotForPerformanceView(
  view: "hitter" | "sp" | "rp",
): string {
  if (view === "hitter") return "BATTER";
  if (view === "sp") return "SP";
  return "RP";
}
