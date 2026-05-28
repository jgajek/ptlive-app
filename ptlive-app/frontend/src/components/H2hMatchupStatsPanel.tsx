import { Link } from "react-router-dom";
import { SavantPercentileBarRow } from "./SavantPercentileBarRow";
import type { PlayerCardDetailResponse } from "../types";
import { H2H_MATCHUP_METRICS, h2hMatchupRowKey } from "../utils/h2hMatchupMetrics";
import type { H2hSearchPool } from "./H2hPlayerSearch";
import {
  savantPercentileRank,
  savantPercentileValue,
  type SavantPercentileMetric,
} from "../utils/savantStats";

interface H2hMatchupStatsPanelProps {
  side: H2hSearchPool;
  data: PlayerCardDetailResponse | null;
  loading: boolean;
}

export function H2hMatchupStatsPanel({ side, data, loading }: H2hMatchupStatsPanelProps) {
  const title = side === "hitter" ? "Batting percentiles" : "Pitching percentiles";
  const tableMissing = data?.savant_stats?.table_missing;
  const stats =
    side === "hitter" ? data?.savant_stats?.batter?.stats : data?.savant_stats?.pitcher?.stats;
  const showRowGrid = !loading && !tableMissing;

  return (
    <section className="card h2h-matchup-stats-panel" aria-label={title}>
      <header className="team-panel-header h2h-matchup-stats-header">
        <h2 className="team-panel-title">{title}</h2>
      </header>

      <div className="h2h-matchup-stats-body">
        {loading ? <p className="muted h2h-matchup-stats-message">Loading percentiles…</p> : null}

        {!loading && tableMissing ? (
          <p className="muted h2h-matchup-stats-message">
            Statcast tables are not migrated yet. Run database migrations.
          </p>
        ) : null}

        {showRowGrid ? (
          <>
            {!loading && data != null && stats == null ? (
              <p className="muted h2h-matchup-stats-message h2h-matchup-stats-message--inline">
                No {data.season} percentile data yet. Run <Link to="/sync">Savant sync</Link>.
              </p>
            ) : null}
            <div className="h2h-matchup-stats-rows">
              {H2H_MATCHUP_METRICS.map((metric) => (
                <H2hMatchupStatRow
                  key={h2hMatchupRowKey(metric)}
                  metric={metric}
                  stats={stats}
                  rowKey={h2hMatchupRowKey(metric)}
                />
              ))}
            </div>
          </>
        ) : null}
      </div>
    </section>
  );
}

function H2hMatchupStatRow({
  metric,
  stats,
  rowKey,
}: {
  metric: SavantPercentileMetric;
  stats: Record<string, unknown> | undefined;
  rowKey: string;
}) {
  const pct = stats ? savantPercentileRank(stats, metric) : null;
  const value = stats ? savantPercentileValue(stats, metric) : "—";

  return (
    <div className="h2h-matchup-stats-row" data-row={rowKey}>
      <SavantPercentileBarRow label={metric.label} value={value} percentile={pct} />
    </div>
  );
}
