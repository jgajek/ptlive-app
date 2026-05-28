import { SavantPercentileBarRow } from "./SavantPercentileBarRow";
import { formatSavantStat } from "../utils/savantStats";
import { rankToPercentile } from "../utils/rankTier";
import type { TeamRunPrevention, TeamRunProduction, TeamRunProfile } from "../types";

interface TeamMetricRow {
  label: string;
  value: string;
  rank: number | null | undefined;
}

function formatRate(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return value.toFixed(2);
}

function formatMaybe(value: string | number | null | undefined): string {
  if (value == null || value === "") return "—";
  return String(value);
}

/** Ordered to align with run prevention rows (K/9, BB/9, HR/9 at the bottom). */
function productionMetrics(prod: TeamRunProduction): TeamMetricRow[] {
  return [
    {
      label: "R/G",
      value: formatRate(prod.runs_per_game),
      rank: prod.ranks.runs_per_game,
    },
    {
      label: "xwOBA",
      value: formatSavantStat(prod.xwoba, "rate"),
      rank: prod.ranks.xwoba,
    },
    {
      label: "wOBA",
      value: formatSavantStat(prod.woba, "rate"),
      rank: prod.ranks.woba,
    },
    {
      label: "OPS",
      value: formatMaybe(prod.ops),
      rank: prod.ranks.ops,
    },
    {
      label: "OBP",
      value: formatMaybe(prod.obp),
      rank: prod.ranks.obp,
    },
    {
      label: "SO",
      value: formatMaybe(prod.strikeouts),
      rank: prod.ranks.strikeouts,
    },
    {
      label: "BB",
      value: formatMaybe(prod.walks),
      rank: prod.ranks.walks,
    },
    {
      label: "HR",
      value: formatMaybe(prod.home_runs),
      rank: prod.ranks.home_runs,
    },
  ];
}

function preventionMetrics(prev: TeamRunPrevention): TeamMetricRow[] {
  return [
    {
      label: "RA/G",
      value: formatRate(prev.runs_allowed_per_game),
      rank: prev.ranks.runs_allowed_per_game,
    },
    {
      label: "xwOBAa",
      value: formatSavantStat(prev.xwoba_against, "rate"),
      rank: prev.ranks.xwoba_against,
    },
    {
      label: "wOBAa",
      value: formatSavantStat(prev.woba_against, "rate"),
      rank: prev.ranks.woba_against,
    },
    {
      label: "ERA",
      value: formatMaybe(prev.era),
      rank: prev.ranks.era,
    },
    {
      label: "WHIP",
      value: formatMaybe(prev.whip),
      rank: prev.ranks.whip,
    },
    {
      label: "K/9",
      value: formatMaybe(prev.k_per_9),
      rank: prev.ranks.k_per_9,
    },
    {
      label: "BB/9",
      value: formatMaybe(prev.bb_per_9),
      rank: prev.ranks.bb_per_9,
    },
    {
      label: "HR/9",
      value: formatMaybe(prev.hr_per_9),
      rank: prev.ranks.hr_per_9,
    },
  ];
}

function TeamPercentileColumn({
  title,
  metrics,
  rankTotal,
}: {
  title: string;
  metrics: TeamMetricRow[];
  rankTotal: number;
}) {
  return (
    <div className="team-run-percentile-col">
      <h3 className="team-run-percentile-col-title">{title}</h3>
      <div className="savant-percentile-body team-run-percentile-body">
        {metrics.map((metric) => (
          <SavantPercentileBarRow
            key={metric.label}
            label={metric.label}
            value={metric.value}
            percentile={rankToPercentile(metric.rank, rankTotal)}
          />
        ))}
      </div>
    </div>
  );
}

export function TeamRunProfilePanel({ profile }: { profile: TeamRunProfile | null | undefined }) {
  if (!profile) return null;

  const rt = profile.rank_total ?? 30;

  return (
    <section className="card team-run-profile-panel">
      <header className="team-panel-header">
        <h2 className="team-panel-title">Team stats</h2>
      </header>

      <div className="team-run-percentile-grid">
        <TeamPercentileColumn
          title="Run production"
          metrics={productionMetrics(profile.production)}
          rankTotal={rt}
        />
        <TeamPercentileColumn
          title="Run prevention"
          metrics={preventionMetrics(profile.prevention)}
          rankTotal={rt}
        />
      </div>

      {profile.savant_synced === false ? (
        <p className="sync-notice team-run-savant-notice">
          Team Statcast expected stats are not loaded yet. Run <code>make sync-savant</code> from{" "}
          <code>ptlive-app</code>.
        </p>
      ) : null}
    </section>
  );
}
