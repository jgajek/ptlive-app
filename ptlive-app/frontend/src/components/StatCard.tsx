import { rankTier } from "../utils/rankTier";

interface StatItem {
  label: string;
  value: string | number | null | undefined;
  rank?: number | null;
  rankTotal?: number;
}

export function StatCard({ title, stats }: { title: string; stats: StatItem[] }) {
  return (
    <div className="card">
      <div className="card-title">{title}</div>
      <div className="stat-tiles">
        {stats.map((s) => (
          <div key={s.label} className="stat-tile">
            <div className="value-row">
              <span className="value">{formatVal(s.value)}</span>
              {s.rank != null && s.rank > 0 ? (
                <span
                  className={`stat-rank rank-tier-${rankTier(s.rank, s.rankTotal ?? 30)}`}
                >
                  #{s.rank}
                </span>
              ) : null}
            </div>
            <div className="label">{s.label}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function formatVal(v: string | number | null | undefined): string {
  if (v === null || v === undefined || v === "") return "—";
  return String(v);
}
