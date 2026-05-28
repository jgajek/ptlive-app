import { formatRelativeAgo } from "../utils/formatRefreshTime";
import type { RosterBuilderDataSource } from "../types";

function formatSlateDate(slate: string | null | undefined): string {
  if (!slate) return "—";
  if (/^\d{4}$/.test(slate)) return `${slate} season`;
  return slate;
}

interface RosterBuilderDataSourcesProps {
  sources: RosterBuilderDataSource[];
}

export function RosterBuilderDataSources({ sources }: RosterBuilderDataSourcesProps) {
  if (!sources.length) return null;

  return (
    <section className="card roster-builder-sources" aria-label="Data sources">
      <header className="team-panel-header roster-builder-sources-header">
        <h2 className="team-panel-title">Data sources</h2>
      </header>
      <div className="roster-builder-sources-body">
        <table className="roster-builder-sources-table">
          <thead>
            <tr>
              <th scope="col">Source</th>
              <th scope="col">Slate</th>
              <th scope="col">Updated</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((src) => (
              <tr key={src.id}>
                <th scope="row">{src.label}</th>
                <td className="roster-builder-sources-slate">{formatSlateDate(src.slate_date)}</td>
                <td
                  className="roster-builder-sources-updated"
                  title={src.last_updated ?? undefined}
                >
                  {formatRelativeAgo(src.last_updated)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
