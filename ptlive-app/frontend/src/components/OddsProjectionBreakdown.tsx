import type { ProjectionPpBreakdownLine, ProjectionRow } from "../types";

function formatPp(v: number): string {
  return v.toFixed(2);
}

function formatExpected(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  if (Math.abs(v) >= 1 || v === 0) return v.toFixed(2);
  return v.toFixed(3);
}

function basisLabel(basis: string | null | undefined): string {
  const b = (basis ?? "").toLowerCase();
  if (b === "market") return "Market";
  if (b === "mixed") return "Mixed";
  if (b === "model") return "Model";
  return basis ?? "—";
}

function basisClass(basis: string | null | undefined): string {
  const b = (basis ?? "").toLowerCase();
  if (b === "market") return "odds-basis-chip odds-basis-market";
  if (b === "mixed") return "odds-basis-chip odds-basis-mixed";
  if (b === "model") return "odds-basis-chip odds-basis-model";
  return "odds-basis-chip";
}

export function OddsProjectionBreakdown({ row }: { row: ProjectionRow }) {
  const lines = row.pp_breakdown ?? [];

  if (!lines.length) {
    return (
      <>
        <div className="bullpens-relievers-title">PP breakdown</div>
        <p className="muted">No priced components for this projection.</p>
        {!row.has_required_markets && row.missing_markets?.length ? (
          <p className="odds-projection-missing">
            Missing markets: {row.missing_markets.join(", ")}
          </p>
        ) : null}
      </>
    );
  }

  return (
    <>
      <div className="bullpens-relievers-title">
        {row.player_name} · {formatPp(row.proj_pp_slot)} PP ·{" "}
        <span className={basisClass(row.projection_basis)}>
          {basisLabel(row.projection_basis)}
        </span>
      </div>
      <table className="data-table bullpens-relievers-table">
        <thead>
          <tr>
            <th className="col-player">Component</th>
            <th className="col-num">E[stat]</th>
            <th className="col-num">PP</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <BreakdownLineRow key={line.key} line={line} />
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th>Total</th>
            <td />
            <td className="col-num odds-projection-sum">
              {formatPp(row.proj_pp_slot)}
            </td>
          </tr>
        </tfoot>
      </table>
      {!row.has_required_markets && row.missing_markets?.length ? (
        <p className="odds-projection-missing">
          Partial pricing — missing: {row.missing_markets.join(", ")}
        </p>
      ) : null}
    </>
  );
}

function BreakdownLineRow({ line }: { line: ProjectionPpBreakdownLine }) {
  const pos = line.points >= 0;
  return (
    <tr className={pos ? "" : "odds-breakdown-neg"}>
      <td className="col-player">{line.label}</td>
      <td className="col-num muted">
        {line.expected != null ? formatExpected(line.expected) : "—"}
      </td>
      <td className={`col-num ${pos ? "odds-pp-pos" : "odds-pp-neg"}`}>
        {pos ? "+" : ""}
        {formatPp(line.points)}
      </td>
    </tr>
  );
}

export { basisClass, basisLabel, formatPp };
