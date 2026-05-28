import type { DailyPpColumn } from "../../types";
import { formatPpPart, formatStatCount, statCountValue } from "./format";

export function PpBreakdownTable({
  rows,
  breakdown,
  statCounts,
  showCountColumn = true,
}: {
  rows: DailyPpColumn[];
  breakdown: Record<string, number>;
  statCounts?: Record<string, number | string>;
  showCountColumn?: boolean;
}) {
  if (rows.length === 0) {
    return <p className="pp-breakdown-tooltip-empty">No scoring events yet.</p>;
  }

  return (
    <table className="pp-breakdown-tooltip-table">
      <thead>
        <tr>
          <th scope="col" />
          {showCountColumn ? (
            <th scope="col" className="pp-breakdown-col-count">
              #
            </th>
          ) : null}
          <th scope="col" className="pp-breakdown-col-pp">
            PP
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((col) => (
          <tr key={col.key}>
            <th scope="row">{col.label}</th>
            {showCountColumn ? (
              <td className="pp-breakdown-col-count">
                {formatStatCount(statCountValue(statCounts, col.key))}
              </td>
            ) : null}
            <td className="pp-breakdown-col-pp">
              {formatPpPart(breakdown[col.key] ?? 0)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
