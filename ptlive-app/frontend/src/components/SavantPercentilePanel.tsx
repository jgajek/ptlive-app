import { useState } from "react";
import { Link } from "react-router-dom";
import type { PlayerCardSummary, SavantPlayerStats } from "../types";
import { SavantPercentileBarRow } from "./SavantPercentileBarRow";
import {
  hasSavantPercentileData,
  SAVANT_BATTING_PERCENTILES,
  SAVANT_PITCHING_PERCENTILES,
  savantPercentileRank,
  savantPercentileValue,
  type SavantPercentileMetric,
} from "../utils/savantStats";

type PercentileRole = "batter" | "pitcher";

const PITCHER_POSITIONS = new Set(["P", "SP", "RP"]);

interface SavantPercentilePanelProps {
  season: number;
  savant: SavantPlayerStats;
  card: PlayerCardSummary;
  /** When set, show only this role (no batting/pitching toggle). */
  forceRole?: PercentileRole;
}

export function SavantPercentilePanel({
  season,
  savant,
  card,
  forceRole,
}: SavantPercentilePanelProps) {
  const roles = forceRole ? [forceRole] : resolvePercentileRoles(card);
  const [activeRole, setActiveRole] = useState<PercentileRole>(roles[0] ?? "batter");

  const role = forceRole ?? (roles.length === 1 ? roles[0]! : activeRole);
  const statcast = role === "batter" ? savant.batter : savant.pitcher;
  const metrics = role === "batter" ? SAVANT_BATTING_PERCENTILES : SAVANT_PITCHING_PERCENTILES;
  const hasData = hasSavantPercentileData(statcast?.stats, metrics);

  if (savant.table_missing) {
    return (
      <section className="card savant-percentile-panel savant-percentile-panel--empty">
        <header className="savant-percentile-header">
          <PercentileHeaderTitle role={role} />
        </header>
        <p className="muted savant-percentile-empty">
          Statcast tables are not migrated yet. Run database migrations.
        </p>
      </section>
    );
  }

  if (!hasData) {
    return (
      <section className="card savant-percentile-panel savant-percentile-panel--empty">
        <header className="savant-percentile-header">
          <PercentileHeaderTitle role={role} />
        </header>
        <p className="muted savant-percentile-empty">
          No {savant.season ?? season} percentile data yet. Run{" "}
          <Link to="/sync">Savant sync</Link>.
        </p>
      </section>
    );
  }

  return (
    <section className="card savant-percentile-panel">
      <header className="savant-percentile-header">
        <PercentileHeaderTitle role={role} />
        {!forceRole && roles.length > 1 ? (
          <div
            className="stats-panel-mode-toggle savant-percentile-toggle"
            role="tablist"
            aria-label="Percentile role"
          >
            <button
              type="button"
              role="tab"
              aria-selected={role === "batter"}
              className={role === "batter" ? "active" : undefined}
              onClick={() => setActiveRole("batter")}
            >
              Batting
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={role === "pitcher"}
              className={role === "pitcher" ? "active" : undefined}
              onClick={() => setActiveRole("pitcher")}
            >
              Pitching
            </button>
          </div>
        ) : null}
      </header>

      <div className="savant-percentile-body">
        {metrics.map((metric) => (
          <PercentileRow key={metric.label} metric={metric} stats={statcast!.stats ?? {}} />
        ))}
      </div>
    </section>
  );
}

function PercentileHeaderTitle({ role }: { role: PercentileRole }) {
  return (
    <div className="savant-percentile-header-main">
      {role === "batter" ? <BatterIcon /> : <PitcherIcon />}
      <h2 className="savant-percentile-title">{role === "batter" ? "Batting" : "Pitching"}</h2>
    </div>
  );
}

function PercentileRow({
  metric,
  stats,
}: {
  metric: SavantPercentileMetric;
  stats: Record<string, unknown>;
}) {
  const pct = savantPercentileRank(stats, metric);
  const value = savantPercentileValue(stats, metric);
  return <SavantPercentileBarRow label={metric.label} value={value} percentile={pct} />;
}

function BatterIcon() {
  return (
    <svg className="savant-percentile-icon" viewBox="0 0 32 32" aria-hidden>
      <circle cx="22" cy="7" r="3.5" fill="currentColor" />
      <path
        d="M19 11.5 11 14v2.5l4.5 1.2-3.2 8.5 2.8 1 3.5-9.2 3.8 9.5 2.7-1.1-3.5-9 4.2-1.3V14l-6.5-2.5"
        fill="currentColor"
      />
    </svg>
  );
}

function PitcherIcon() {
  return (
    <svg className="savant-percentile-icon" viewBox="0 0 32 32" aria-hidden>
      <circle cx="21" cy="7.5" r="3.5" fill="currentColor" />
      <path
        d="M18.5 11.5 10 15v2l5.5 1.5-1 10.5 3-.5 1.2-8.5 4 1.2V16l-8.5-3.5"
        fill="currentColor"
      />
    </svg>
  );
}

function resolvePercentileRoles(card: PlayerCardSummary): PercentileRole[] {
  if (card.is_two_way) return ["batter", "pitcher"];
  const pos = card.position_label?.toUpperCase() ?? "";
  if (card.position_code === "1" || PITCHER_POSITIONS.has(pos)) return ["pitcher"];
  return ["batter"];
}
