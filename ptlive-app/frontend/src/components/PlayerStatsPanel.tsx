import { useState } from "react";
import { Link } from "react-router-dom";
import type {
  MlbSeasonStats,
  PlayerCardSummary,
  SavantPlayerStats,
  SavantRoleStats,
} from "../types";
import {
  STATCAST_BATTING_COLUMNS,
  STATCAST_PITCHING_COLUMNS,
  statcastCellValue,
} from "../utils/savantStats";
import {
  formatStandardStat,
  hasStandardStats,
  STANDARD_BATTING_COLUMNS,
  STANDARD_PITCHING_COLUMNS,
  type StandardStatColumn,
} from "../utils/standardStats";

type StatsMode = "standard" | "statcast";
type StatsRole = "batter" | "pitcher";

interface PlayerStatsPanelProps {
  season: number;
  savant: SavantPlayerStats;
  mlbSeasonStats?: MlbSeasonStats;
  card: PlayerCardSummary;
}

const PITCHER_POSITIONS = new Set(["P", "SP", "RP"]);

export function PlayerStatsPanel({
  season,
  savant,
  mlbSeasonStats,
  card,
}: PlayerStatsPanelProps) {
  const statSeason = savant.season ?? season;
  const roles = resolveStatRoles(card);

  const panels = roles.map((role) => ({
    role,
    standard: role === "batter" ? mlbSeasonStats?.batting : mlbSeasonStats?.pitching,
    statcast: role === "batter" ? savant.batter : savant.pitcher,
  }));

  const hasAnyData = panels.some(
    (p) => hasStandardStats(p.standard) || hasStatcastData(p.statcast),
  );

  if (!hasAnyData) {
    return (
      <section className="card savant-panel savant-panel--empty">
        <header className="savant-panel-header">
          <div>
            <h2 className="savant-panel-title">MLB statistics</h2>
            <p className="savant-panel-subtitle">No {statSeason} stats yet.</p>
          </div>
        </header>
        <p className="muted">
          {savant.table_missing ? (
            <>Statcast tables are not migrated yet. Run database migrations.</>
          ) : (
            <>
              Run Hub sync (<code>make sync</code>) for standard stats and Savant sync on the{" "}
              <Link to="/sync">Sync page</Link> for Statcast.
            </>
          )}
        </p>
      </section>
    );
  }

  return (
    <div className="savant-panel-stack">
      {panels.map(({ role, standard, statcast }) => (
        <PlayerStatsRolePanel
          key={role}
          role={role}
          season={statSeason}
          standard={standard}
          statcast={statcast}
          showRoleLabel={roles.length > 1}
          savantTableMissing={Boolean(savant.table_missing)}
          fetchedAt={savant.fetched_at}
        />
      ))}
    </div>
  );
}

function PlayerStatsRolePanel({
  role,
  season,
  standard,
  statcast,
  showRoleLabel,
  savantTableMissing,
  fetchedAt,
}: {
  role: StatsRole;
  season: number;
  standard?: Record<string, unknown>;
  statcast?: SavantRoleStats | null;
  showRoleLabel: boolean;
  savantTableMissing: boolean;
  fetchedAt?: string | null;
}) {
  const hasStandard = hasStandardStats(standard);
  const hasStatcast = hasStatcastData(statcast);
  const defaultMode: StatsMode = hasStandard ? "standard" : "statcast";
  const [mode, setMode] = useState<StatsMode>(defaultMode);

  if (!hasStandard && !hasStatcast) return null;

  const roleLabel = role === "batter" ? "Batting" : "Pitching";
  const titleRole = showRoleLabel ? roleLabel : "Statistics";
  const subtitle =
    mode === "standard"
      ? `Standard MLB ${roleLabel.toLowerCase()} statistics`
      : `Baseball Savant leaderboards${fetchedAt ? ` · updated ${formatFetchedAt(fetchedAt)}` : ""}`;

  return (
    <section className="card savant-panel">
      <header className="savant-panel-header">
        <div className="savant-panel-header-main">
          <h2 className="savant-panel-title">
            MLB · {titleRole} · {season}
          </h2>
          <p className="savant-panel-subtitle">{subtitle}</p>
          {hasStandard && hasStatcast ? (
            <div
              className="stats-panel-mode-toggle"
              role="tablist"
              aria-label={`${roleLabel} stat mode`}
            >
              <button
                type="button"
                role="tab"
                aria-selected={mode === "standard"}
                className={mode === "standard" ? "active" : undefined}
                onClick={() => setMode("standard")}
              >
                Standard
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "statcast"}
                className={mode === "statcast" ? "active" : undefined}
                onClick={() => setMode("statcast")}
              >
                Statcast
              </button>
            </div>
          ) : null}
        </div>
        {mode === "statcast" && hasStatcast ? (
          <a
            href="https://baseballsavant.mlb.com"
            target="_blank"
            rel="noreferrer"
            className="savant-panel-link"
          >
            Savant ↗
          </a>
        ) : null}
      </header>

      {mode === "standard" ? (
        hasStandard ? (
          <StandardStatsTable role={role} stats={standard!} />
        ) : (
          <p className="muted stats-panel-empty">No standard stats for {season} yet.</p>
        )
      ) : savantTableMissing ? (
        <p className="muted stats-panel-empty">Statcast tables are not migrated yet.</p>
      ) : hasStatcast ? (
        <StatcastStatsTable role={role} stats={statcast!.stats ?? {}} />
      ) : (
        <p className="muted stats-panel-empty">No Statcast data for {season} yet.</p>
      )}
    </section>
  );
}

function StandardStatsTable({
  role,
  stats,
}: {
  role: StatsRole;
  stats: Record<string, unknown>;
}) {
  const columns =
    role === "batter" ? STANDARD_BATTING_COLUMNS : STANDARD_PITCHING_COLUMNS;

  return (
    <div className="standard-stats-wrap">
      <table className="standard-stats-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} scope="col">
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            {columns.map((col) => (
              <td key={col.key}>{cellValue(stats, col)}</td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function cellValue(stats: Record<string, unknown>, col: StandardStatColumn): string {
  const value = stats[col.key];
  if (col.format === "int" && (value === 0 || value === "0")) return "0";
  return formatStandardStat(value, col.format);
}

function StatcastStatsTable({
  role,
  stats,
}: {
  role: StatsRole;
  stats: Record<string, unknown>;
}) {
  const columns =
    role === "batter" ? STATCAST_BATTING_COLUMNS : STATCAST_PITCHING_COLUMNS;

  return (
    <div className="standard-stats-wrap">
      <table className="standard-stats-table statcast-stats-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} scope="col">
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            {columns.map((col) => (
              <td key={col.key}>{statcastCellValue(stats, col)}</td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function resolveStatRoles(card: PlayerCardSummary): StatsRole[] {
  if (card.is_two_way) return ["batter", "pitcher"];
  const pos = card.position_label?.toUpperCase() ?? "";
  if (card.position_code === "1" || PITCHER_POSITIONS.has(pos)) return ["pitcher"];
  return ["batter"];
}

function hasStatcastData(statcast?: SavantRoleStats | null): boolean {
  return Boolean(statcast?.stats && Object.keys(statcast.stats).length > 0);
}


function formatFetchedAt(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/** @deprecated Use PlayerStatsPanel */
export { PlayerStatsPanel as SavantStatsPanel };
