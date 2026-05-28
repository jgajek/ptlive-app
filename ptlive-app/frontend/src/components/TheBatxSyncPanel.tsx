import { useRef, useState } from "react";
import type { IntegrationInfo, TheBatxImportResult } from "../types";

function todayIsoDate(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function formatImportSummary(res: TheBatxImportResult): string {
  if (res.status === "unchanged") {
    return res.message ?? "Files already imported (same checksum).";
  }
  const parts: string[] = [];
  for (const f of res.files ?? []) {
    if (f.status === "unchanged") {
      parts.push(`${f.role}: unchanged`);
      continue;
    }
    const slots = (f.imports ?? [])
      .map((imp) => {
        const sk = imp.slate_key ?? "—";
        const sid =
          imp.schedule_id != null && imp.schedule_id > 0 ? ` · sched ${imp.schedule_id}` : "";
        const sup =
          imp.superseded_prior && imp.superseded_prior > 0
            ? ` (replaced ${imp.superseded_prior} prior)`
            : "";
        return `${sk}${sid}: ${imp.rows ?? 0} rows${sup}`;
      })
      .join("; ");
    const skip =
      f.rows_skipped != null && f.rows_skipped > 0 ? `, ${f.rows_skipped} skipped` : "";
    parts.push(`${f.role}: ${f.rows_total ?? 0} rows${skip} — ${slots || "imported"}`);
  }
  const xw = res.crosswalk;
  if (xw?.mapped != null) {
    parts.push(
      `Crosswalk: ${xw.mapped}/${xw.candidates ?? xw.mapped} PLAYERID→MLBAM` +
        (xw.with_pt_card != null ? ` (${xw.with_pt_card} PT cards)` : "") +
        (xw.unmapped ? `, ${xw.unmapped} unmapped` : ""),
    );
  }
  return parts.join(" · ");
}

export function TheBatxSyncPanel({
  integration,
  season,
  busy,
  onImport,
  onMissingFiles,
}: {
  integration: IntegrationInfo;
  season?: number;
  busy: boolean;
  onImport: (
    slateDate: string,
    hitter: File | null,
    sp: File | null,
    force: boolean,
  ) => Promise<TheBatxImportResult | void>;
  onMissingFiles: () => void;
}) {
  const hitterRef = useRef<HTMLInputElement>(null);
  const spRef = useRef<HTMLInputElement>(null);
  const [slateDate, setSlateDate] = useState(todayIsoDate());
  const [force, setForce] = useState(false);
  const stats = integration.thebatx_stats;
  const recent = integration.recent_imports ?? [];

  return (
    <>
      {stats && !stats.table_missing ? (
        <dl className="sync-meta sync-meta--thebatx">
          <div>
            <dt>Active hitter imports</dt>
            <dd>
              {stats.active?.hitter?.active_imports ?? 0} (
              {(stats.active?.hitter?.active_rows ?? 0).toLocaleString()} rows)
            </dd>
          </div>
          <div>
            <dt>Active SP imports</dt>
            <dd>
              {stats.active?.sp?.active_imports ?? 0} (
              {(stats.active?.sp?.active_rows ?? 0).toLocaleString()} rows)
            </dd>
          </div>
          <div>
            <dt>Slate days in DB</dt>
            <dd>{stats.slate_days ?? 0}</dd>
          </div>
          <div>
            <dt>Superseded imports</dt>
            <dd>{(stats.historical_imports ?? 0).toLocaleString()}</dd>
          </div>
          {stats.crosswalk && !stats.crosswalk.table_missing ? (
            <>
              <div>
                <dt>PLAYERID → MLBAM</dt>
                <dd>
                  {stats.crosswalk.mapped ?? 0} / {stats.crosswalk.active_thebat_players ?? 0}
                  {stats.crosswalk.pct_mapped != null
                    ? ` (${stats.crosswalk.pct_mapped}%)`
                    : ""}
                </dd>
              </div>
              <div>
                <dt>With PT card (via bref)</dt>
                <dd>{stats.crosswalk.with_pt_card ?? 0}</dd>
              </div>
              <div>
                <dt>Crosswalk refreshed</dt>
                <dd>
                  {stats.crosswalk.last_refreshed_at
                    ? new Date(stats.crosswalk.last_refreshed_at).toLocaleString()
                    : "—"}
                </dd>
              </div>
            </>
          ) : null}
        </dl>
      ) : stats?.table_missing ? (
        <p className="muted sync-import-label">Run database migrations, then upload projections.</p>
      ) : null}

      <div className="sync-actions">
        <div className="sync-import">
          <p className="sync-import-label">
            Upload THE BAT X daily exports for slate date{" "}
            {season != null ? `(season ${season})` : ""}. Re-importing the same slate replaces the
            active rowset but keeps prior imports for history. A successful import also refreshes
            PLAYERID→MLBAM crosswalk (or use <strong>Refresh crosswalk</strong> on PT Live cards).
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
              Hitter CSV
              <input ref={hitterRef} type="file" accept=".csv,text/csv" />
            </label>
            <label>
              Starter SP CSV
              <input ref={spRef} type="file" accept=".csv,text/csv" />
            </label>
          </div>
          <button
            type="button"
            className="btn-primary"
            disabled={busy}
            onClick={() => {
              const hitter = hitterRef.current?.files?.[0] ?? null;
              const sp = spRef.current?.files?.[0] ?? null;
              if (!hitter && !sp) {
                onMissingFiles();
                return;
              }
              void onImport(slateDate, hitter, sp, force)
                .catch(() => {})
                .finally(() => {
                  if (hitterRef.current) hitterRef.current.value = "";
                  if (spRef.current) spRef.current.value = "";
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
                <th>Role</th>
                <th>Slate</th>
                <th className="num">Rows</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((r) => (
                <tr key={r.id}>
                  <td>{r.imported_at ? new Date(r.imported_at).toLocaleString() : "—"}</td>
                  <td>{r.projection_role ?? "—"}</td>
                  <td>
                    {r.slate_date ?? "—"} · <code>{r.slate_key ?? "—"}</code>
                    {r.schedule_id != null && r.schedule_id > 0 ? (
                      <> · {r.schedule_id}</>
                    ) : null}
                  </td>
                  <td className="num">{r.rows_imported ?? "—"}</td>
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

export { formatImportSummary };
