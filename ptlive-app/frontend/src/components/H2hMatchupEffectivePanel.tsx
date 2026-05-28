import { SavantPercentileBarRow } from "./SavantPercentileBarRow";
import { useH2hMatchup } from "../hooks/useH2hMatchup";
import { formatH2hMatchupRate } from "../utils/h2hMatchupFormat";
import { H2H_MATCHUP_METRICS, h2hMatchupRowKey } from "../utils/h2hMatchupMetrics";

interface H2hMatchupEffectivePanelProps {
  hitterMlbamId: number;
  pitcherMlbamId: number;
  season?: number;
}

function matchupTooltip(computedAt: string | null): string {
  const updated = computedAt
    ? ` Updated ${new Date(computedAt).toLocaleDateString()}.`
    : "";
  return `Log5 expected rate ranked in the hitter pool (higher = better for the hitter).${updated}`;
}

export function H2hMatchupEffectivePanel({
  hitterMlbamId,
  pitcherMlbamId,
  season,
}: H2hMatchupEffectivePanelProps) {
  const { data, loading, error } = useH2hMatchup(hitterMlbamId, pitcherMlbamId, season);
  const byKey = new Map(data?.metrics.map((m) => [m.key, m]) ?? []);
  const tooltip = matchupTooltip(data?.computed_at ?? null);

  return (
    <section className="card h2h-matchup-effective-panel" aria-label="Matchup effective percentiles">
      <header className="team-panel-header h2h-matchup-stats-header">
        <h2
          className="team-panel-title h2h-matchup-effective-title"
          title={data ? tooltip : undefined}
        >
          Matchup <span className="h2h-matchup-title-muted">(league-adjusted)</span>
        </h2>
      </header>

      <div className="h2h-matchup-stats-body">
        {loading ? <p className="muted h2h-matchup-stats-message">Loading matchup…</p> : null}
        {error ? <p className="muted h2h-matchup-stats-message">{error}</p> : null}

        {!loading && !error && data ? (
          <div className="h2h-matchup-stats-rows">
            {H2H_MATCHUP_METRICS.map((metric) => {
              const row = byKey.get(metric.percentileKey ?? metric.label);
              const pct = row?.effective_percentile ?? null;
              const rate = row?.matchup_rate;
              const value = rate != null ? formatH2hMatchupRate(rate, metric.format) : "—";
              return (
                <div
                  key={h2hMatchupRowKey(metric)}
                  className="h2h-matchup-stats-row"
                  data-row={h2hMatchupRowKey(metric)}
                >
                  <SavantPercentileBarRow label={metric.label} value={value} percentile={pct} />
                </div>
              );
            })}
          </div>
        ) : null}

        {!loading && !error && !data ? (
          <p className="muted h2h-matchup-stats-message">
            Run Savant sync to build the matchup grid.
          </p>
        ) : null}
      </div>
    </section>
  );
}
