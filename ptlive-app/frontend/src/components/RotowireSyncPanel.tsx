import { useRef, useState } from "react";
import type { IntegrationInfo, RotowireImportResult } from "../types";
import { formatSlateDateLabel } from "../utils/rosterBuilderSlate";

function todayIsoDate(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function formatRotowireImportSummary(res: RotowireImportResult): string {
  if (res.status === "unchanged") {
    return res.message ?? "File already imported (same checksum).";
  }
  const matched = res.rows_matched ?? 0;
  const total = res.rows_total ?? 0;
  const sup =
    res.superseded_prior != null && res.superseded_prior > 0
      ? ` (replaced ${res.superseded_prior} prior import)`
      : "";
  return (
    `RotoWire: ${total} players scored, ${matched} matched to PT cards${sup}.`
  );
}

export function RotowireSyncPanel({
  integration,
  season,
  busy,
  onImport,
  onMissingFile,
}: {
  integration: IntegrationInfo;
  season?: number;
  busy: boolean;
  onImport: (
    slateDate: string,
    file: File,
    force: boolean,
  ) => Promise<RotowireImportResult | void>;
  onMissingFile: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [slateDate, setSlateDate] = useState(todayIsoDate());
  const [force, setForce] = useState(false);
  const stats = integration.rotowire_stats;
  const recent = integration.rotowire_recent_imports ?? [];

  return (
    <>
      {stats && !stats.table_missing ? (
        <dl className="sync-meta sync-meta--thebatx">
          <div>
            <dt>Active imports</dt>
            <dd>
              {stats.active_imports ?? 0} ({(stats.active_rows ?? 0).toLocaleString()} rows)
            </dd>
          </div>
          <div>
            <dt>Matched to PT cards</dt>
            <dd>{(stats.active_matched ?? 0).toLocaleString()}</dd>
          </div>
          <div>
            <dt>Slate days in DB</dt>
            <dd>{stats.slate_days ?? 0}</dd>
          </div>
          <div>
            <dt>Superseded imports</dt>
            <dd>{(stats.historical_imports ?? 0).toLocaleString()}</dd>
          </div>
        </dl>
      ) : stats?.table_missing ? (
        <p className="muted sync-import-label">Run database migrations, then upload projections.</p>
      ) : null}

      <div className="sync-actions">
        <div className="sync-import">
          <p className="sync-import-label">
            Upload RotoWire <code>mlb-daily-projections-All.csv</code>
            {season != null ? ` for season ${season}` : ""}. Re-importing the same slate replaces
            the active rowset but keeps prior imports for history. Cards must be in the database
            (upload <code>pt_card_list.csv</code> first).
          </p>
          <div className="sync-import-fields sync-import-fields--thebatx">
            <label>
              Slate date
              <input
                type="date"
                value={slateDate}
                onChange={(e) => setSlateDate(e.target.value)}
              />
            </label>
            <label className="sync-import-force">
              <input
                type="checkbox"
                checked={force}
                onChange={(e) => setForce(e.target.checked)}
              />
              Force re-import (same file checksum)
            </label>
          </div>
          <div className="sync-import-files">
            <label>
              Daily projections CSV
              <input ref={fileRef} type="file" accept=".csv,text/csv" />
            </label>
          </div>
          <button
            type="button"
            className="btn-primary"
            disabled={busy}
            onClick={() => {
              const f = fileRef.current?.files?.[0] ?? null;
              if (!f) {
                onMissingFile();
                return;
              }
              void onImport(slateDate, f, force)
                .catch(() => {})
                .finally(() => {
                  if (fileRef.current) fileRef.current.value = "";
                });
            }}
          >
            {busy ? "Importing…" : "Upload projections"}
          </button>
        </div>
      </div>

      {recent.length > 0 ? (
        <div className="sync-recent">
          <h3>Recent imports</h3>
          <table className="data-table">
            <thead>
              <tr>
                <th>Imported</th>
                <th>Slate</th>
                <th className="num">Rows</th>
                <th className="num">Matched</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((r) => (
                <tr key={r.id}>
                  <td>{r.imported_at ? new Date(r.imported_at).toLocaleString() : "—"}</td>
                  <td>
                    {r.slate_date ? formatSlateDateLabel(r.slate_date) : "—"}
                  </td>
                  <td className="num">{r.rows_imported ?? "—"}</td>
                  <td className="num">{r.rows_matched ?? "—"}</td>
                  <td>{r.superseded_at ? "Superseded" : "Active"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </>
  );
}
