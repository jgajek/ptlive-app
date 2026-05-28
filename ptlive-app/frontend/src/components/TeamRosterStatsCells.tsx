import type { RosterSavantBatterStats, RosterSavantPitcherStats } from "../types";
import {
  TEAM_ROSTER_STATCAST_BATTING_COLUMNS,
  TEAM_ROSTER_STATCAST_PITCHING_COLUMNS,
  statcastCellValue,
  type StatcastStatColumn,
} from "../utils/savantStats";
import {
  formatStandardStat,
  STANDARD_BATTING_COLUMNS,
  STANDARD_PITCHING_COLUMNS,
  type StandardStatColumn,
} from "../utils/standardStats";

export type TeamRosterStatsRole = "batter" | "pitcher";

export function standardColumnsForRole(role: TeamRosterStatsRole): StandardStatColumn[] {
  return role === "batter" ? STANDARD_BATTING_COLUMNS : STANDARD_PITCHING_COLUMNS;
}

export function statcastColumnsForRole(role: TeamRosterStatsRole): StatcastStatColumn[] {
  return role === "batter"
    ? TEAM_ROSTER_STATCAST_BATTING_COLUMNS
    : TEAM_ROSTER_STATCAST_PITCHING_COLUMNS;
}

function standardCellValue(
  stats: Record<string, unknown> | null | undefined,
  col: StandardStatColumn,
): string {
  if (!stats) return "—";
  const value = stats[col.key];
  if (value == null || value === "") return "—";
  if (col.format === "int" && (value === 0 || value === "0")) return "0";
  return formatStandardStat(value, col.format);
}

function statcastCell(
  stats: Record<string, unknown> | null | undefined,
  col: StatcastStatColumn,
): string {
  if (!stats) return "—";
  const text = statcastCellValue(stats, col);
  return text === "—" ? "—" : text;
}

export function TeamRosterStandardStatCells({
  role,
  batting,
  pitching,
}: {
  role: TeamRosterStatsRole;
  batting?: Record<string, unknown> | null;
  pitching?: Record<string, unknown> | null;
}) {
  const stats = role === "batter" ? batting : pitching;
  return (
    <>
      {standardColumnsForRole(role).map((col) => (
        <td key={col.key} className="col-stat">
          {standardCellValue(stats, col)}
        </td>
      ))}
    </>
  );
}

export function TeamRosterStatcastStatCells({
  role,
  batterSavant,
  pitcherSavant,
}: {
  role: TeamRosterStatsRole;
  batterSavant?: RosterSavantBatterStats | null;
  pitcherSavant?: RosterSavantPitcherStats | null;
}) {
  const stats = (role === "batter" ? batterSavant : pitcherSavant) as
    | Record<string, unknown>
    | null
    | undefined;
  return (
    <>
      {statcastColumnsForRole(role).map((col) => (
        <td key={col.key} className="col-stat col-statcast">
          {statcastCell(stats, col)}
        </td>
      ))}
    </>
  );
}
