import { useCallback, useEffect, useRef, useState } from "react";
import type { TheBatxCrosswalkStats } from "../types";
import { MlbHubFetchPanel } from "../components/MlbHubFetchPanel";
import { OddsApiSyncPanel } from "../components/OddsApiSyncPanel";
import {
  fetchSyncStatus,
  importPtCardsCsv,
  importTheBatxCsv,
  importRotowireCsv,
  triggerCrosswalkRefresh,
  triggerMlbSync,
  triggerSavantSync,
} from "../api/client";
import type { TheBatxImportResult } from "../types";
import { formatImportSummary, TheBatxSyncPanel } from "../components/TheBatxSyncPanel";
import {
  formatRotowireImportSummary,
  RotowireSyncPanel,
} from "../components/RotowireSyncPanel";
import type { IntegrationInfo, SyncStatusResponse } from "../types";
import { formatRefreshTime } from "../utils/formatRefreshTime";

function statusBadge(status: string | null | undefined, running?: boolean) {
  if (running) return <span className="sync-badge sync-badge-running">Running</span>;
  if (!status) return <span className="sync-badge sync-badge-muted">No runs</span>;
  const s = status.toLowerCase();
  if (s === "success") return <span className="sync-badge sync-badge-ok">Success</span>;
  if (s === "running") return <span className="sync-badge sync-badge-running">Running</span>;
  if (s === "failed") return <span className="sync-badge sync-badge-fail">Failed</span>;
  return <span className="sync-badge sync-badge-muted">{status}</span>;
}

function IntegrationCard({
  integration,
  onFetchSavant,
  onImportPtCards,
  onImportPtCardsMissingFile,
  savantFetchBusy,
  ptCardsBusy,
  onRunMlb,
  mlbRunningJob,
  mlbBusyJob,
  onRefreshCrosswalk,
  crosswalkBusy,
  oddsFetchBusy,
  onOddsFetchStarted,
  onReload,
  onActionMsg,
  thebatxBusy,
  onImportTheBatx,
  onImportTheBatxMissingFiles,
  rotowireBusy,
  onImportRotowire,
  onImportRotowireMissingFile,
  season,
}: {
  integration: IntegrationInfo;
  onFetchSavant?: () => void;
  onImportPtCards?: (file: File) => void;
  onImportPtCardsMissingFile?: () => void;
  onRunMlb?: (jobId: string) => void;
  savantFetchBusy?: boolean;
  ptCardsBusy?: boolean;
  mlbRunningJob?: string | null;
  mlbBusyJob?: string | null;
  onRefreshCrosswalk?: () => void;
  crosswalkBusy?: boolean;
  oddsFetchBusy?: boolean;
  onOddsFetchStarted?: () => void;
  onReload?: () => void;
  onActionMsg?: (msg: string) => void;
  thebatxBusy?: boolean;
  onImportTheBatx?: (
    slateDate: string,
    hitter: File | null,
    sp: File | null,
    force: boolean,
  ) => Promise<TheBatxImportResult>;
  onImportTheBatxMissingFiles?: () => void;
  rotowireBusy?: boolean;
  onImportRotowire?: (
    slateDate: string,
    file: File,
    force: boolean,
  ) => Promise<import("../types").RotowireImportResult>;
  onImportRotowireMissingFile?: () => void;
  season?: number;
}) {
  const run = integration.last_run;
  const isSavant = integration.id === "savant";
  const isPtCards = integration.id === "pt_cards";
  const isMlb = integration.id === "mlb_hub";
  const isOddsApi = integration.id === "odds_api";
  const isTheBatx = integration.id === "thebatx";
  const isRotowire = integration.id === "rotowire";
  const xw = integration.crosswalk;
  const ptFileRef = useRef<HTMLInputElement>(null);
  const imp = integration.last_import;
  const stats = integration.card_stats;
  const savantStats = integration.savant_stats;

  return (
    <section className="card sync-card">
      <div className="sync-card-header">
        <div>
          <h2>{integration.name}</h2>
          {integration.deferred ? (
            <p className="sync-deferred-badge">Deferred — not used on team pages yet</p>
          ) : null}
          {!isMlb ? <p className="sync-card-desc">{integration.description}</p> : null}
        </div>
        {statusBadge(
          integration.last_status,
          (isSavant && savantFetchBusy) ||
            (isMlb && mlbRunningJob != null) ||
            (isPtCards && crosswalkBusy) ||
            (isOddsApi && oddsFetchBusy),
        )}
      </div>
      {isOddsApi && onOddsFetchStarted && onReload && onActionMsg ? (
        <OddsApiSyncPanel
          integration={integration}
          fetchBusy={oddsFetchBusy ?? false}
          onFetchStarted={onOddsFetchStarted}
          onActionMsg={onActionMsg}
          onReload={onReload}
        />
      ) : null}
      {isTheBatx && onImportTheBatx ? (
        <TheBatxSyncPanel
          integration={integration}
          season={season}
          busy={thebatxBusy ?? false}
          onImport={onImportTheBatx}
          onMissingFiles={onImportTheBatxMissingFiles ?? (() => {})}
        />
      ) : null}
      {isRotowire && onImportRotowire ? (
        <RotowireSyncPanel
          integration={integration}
          season={season}
          busy={rotowireBusy ?? false}
          onImport={onImportRotowire}
          onMissingFile={onImportRotowireMissingFile ?? (() => {})}
        />
      ) : null}
      {!isMlb && !isOddsApi && !isTheBatx && !isRotowire ? (
      <dl className="sync-meta">
        <div>
          <dt>Last data refresh</dt>
          <dd>{formatRefreshTime(integration.last_success_at)}</dd>
        </div>
        {run?.sync_kind && !isPtCards && !isSavant && (
          <div>
            <dt>Sync kind</dt>
            <dd>{run.sync_kind}</dd>
          </div>
        )}
        {(isSavant) && run?.season != null && (
          <div>
            <dt>Season</dt>
            <dd>{run.season}</dd>
          </div>
        )}
        {isSavant && run && (
          <div>
            <dt>Rows (bat / pit)</dt>
            <dd>
              {run.rows_batting ?? "—"} / {run.rows_pitching ?? "—"}
            </dd>
          </div>
        )}
        {isSavant && savantStats && !savantStats.table_missing ? (
          <>
            <div>
              <dt>Players in DB</dt>
              <dd>{savantStats.distinct_players.toLocaleString()}</dd>
            </div>
            <div>
              <dt>Batters / pitchers</dt>
              <dd>
                {savantStats.by_role.batter?.count?.toLocaleString() ?? "—"} /{" "}
                {savantStats.by_role.pitcher?.count?.toLocaleString() ?? "—"}
              </dd>
            </div>
          </>
        ) : null}
        {isPtCards && imp ? (
          <>
            <div>
              <dt>Import result</dt>
              <dd>
                {imp.cards_seen ?? "—"} seen — {imp.cards_added ?? 0} added,{" "}
                {imp.cards_updated ?? 0} updated, {imp.cards_unchanged ?? 0} unchanged
              </dd>
            </div>
            <div>
              <dt>Source file</dt>
              <dd>
                <code className="sync-hint">{imp.source_path ?? "—"}</code>
              </dd>
            </div>
          </>
        ) : null}
        {isPtCards && stats ? (
          <>
            <div>
              <dt>MLB Live cards</dt>
              <dd>{stats.total_cards}</dd>
            </div>
            <div>
              <dt>Cards linked (crosswalk)</dt>
              <dd>
                {xw?.cards_linked ?? stats.with_mlbam_id} / {stats.total_cards}
              </dd>
            </div>
            {xw && !xw.table_missing ? (
              <>
                <div>
                  <dt>Chadwick register</dt>
                  <dd>{xw.chadwick_rows.toLocaleString()} rows</dd>
                </div>
                <div>
                  <dt>Manual crosswalk</dt>
                  <dd>{xw.manual_rows.toLocaleString()} rows</dd>
                </div>
                <div>
                  <dt>Crosswalk refreshed</dt>
                  <dd>{formatRefreshTime(xw.last_refreshed_at)}</dd>
                </div>
                <div>
                  <dt>Brefids missing</dt>
                  <dd>{xw.brefs_missing_crosswalk}</dd>
                </div>
              </>
            ) : null}
            <div>
              <dt>Two-way</dt>
              <dd>{stats.two_way}</dd>
            </div>
            <div>
              <dt>OOTP export date</dt>
              <dd>{stats.latest_export_date ?? "—"}</dd>
            </div>
          </>
        ) : isPtCards ? (
          <div>
            <dt>MLB Live cards</dt>
            <dd>0 — upload a card list below</dd>
          </div>
        ) : null}
        <div>
          <dt>Schedule</dt>
          <dd>
            <code className="sync-hint">{integration.schedule_hint}</code>
          </dd>
        </div>
        {integration.docs_url && (
          <div>
            <dt>Docs</dt>
            <dd>
              <a href={integration.docs_url} target="_blank" rel="noreferrer">
                {integration.docs_url.replace(/^https?:\/\//, "")}
              </a>
            </dd>
          </div>
        )}
      </dl>
      ) : null}
      {isMlb && integration.fetch_types && integration.fetch_types.length > 0 && onRunMlb ? (
        <MlbHubFetchPanel
          fetchTypes={integration.fetch_types}
          onRun={onRunMlb}
          busyJob={mlbBusyJob ?? null}
          runningJob={mlbRunningJob ?? null}
        />
      ) : null}
      {run?.error_message && !isMlb && !isOddsApi && (
        <div className="sync-error-msg">
          <p>{run.error_message}</p>
        </div>
      )}
      {isSavant && integration.categories && (
        <p className="sync-categories">
          Datasets: {integration.categories.join(", ")}
        </p>
      )}
      {isPtCards && onRefreshCrosswalk && (
        <div className="sync-actions sync-actions-row">
          <button
            type="button"
            className="btn-secondary"
            disabled={crosswalkBusy}
            onClick={onRefreshCrosswalk}
          >
            {crosswalkBusy ? "Refreshing crosswalk…" : "Refresh crosswalk"}
          </button>
          <p className="sync-import-label">
            Loads Chadwick register (pybaseball) and name/team matches for unmapped OOTP brefids.
            Cards link via <code>pt_cards.brefid</code> → <code>player_id_crosswalk</code>.
            Run Hub sync first for manual matches.
          </p>
        </div>
      )}
      {isPtCards && onImportPtCards && (
        <div className="sync-actions">
          <div className="sync-import">
            <p className="sync-import-label">
              Upload OOTP <code>pt_card_list.csv</code> (// header row supported):
            </p>
            <div className="sync-import-files">
              <label>
                Card list CSV
                <input ref={ptFileRef} type="file" accept=".csv,text/csv" />
              </label>
            </div>
            <button
              type="button"
              className="btn-primary"
              disabled={ptCardsBusy}
              onClick={() => {
                const f = ptFileRef.current?.files?.[0];
                if (!f) {
                  onImportPtCardsMissingFile?.();
                  return;
                }
                onImportPtCards(f);
              }}
            >
              {ptCardsBusy ? "Importing…" : "Upload card list"}
            </button>
          </div>
        </div>
      )}
      {isSavant && onFetchSavant && (
        <div className="sync-actions">
          <button
            type="button"
            className="btn-primary"
            disabled={savantFetchBusy}
            onClick={onFetchSavant}
          >
            {savantFetchBusy ? "Fetching…" : "Fetch Savant now"}
          </button>
        </div>
      )}
      {isSavant && integration.recent_runs && integration.recent_runs.length > 0 && (
        <div className="sync-recent">
          <h3>Recent Savant runs</h3>
          <table className="data-table">
            <thead>
              <tr>
                <th>Started</th>
                <th>Status</th>
                <th>Season</th>
                <th className="num">Bat</th>
                <th className="num">Pit</th>
                <th>Error</th>
              </tr>
            </thead>
            <tbody>
              {integration.recent_runs.map((r) => (
                <tr key={r.id}>
                  <td>{formatRefreshTime(r.started_at)}</td>
                  <td>{statusBadge(r.status)}</td>
                  <td>{r.season ?? "—"}</td>
                  <td className="num">{r.rows_batting ?? "—"}</td>
                  <td className="num">{r.rows_pitching ?? "—"}</td>
                  <td className="sync-error-cell">
                    {r.error_message ? (
                      <span title={r.error_message}>
                        {r.error_message.slice(0, 80)}
                        {r.error_message.length > 80 ? "…" : ""}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function SyncPage() {
  const [data, setData] = useState<SyncStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [savantFetchBusy, setSavantFetchBusy] = useState(false);
  const [ptCardsBusy, setPtCardsBusy] = useState(false);
  const [thebatxBusy, setThebatxBusy] = useState(false);
  const [rotowireBusy, setRotowireBusy] = useState(false);
  const [mlbBusyJob, setMlbBusyJob] = useState<string | null>(null);
  const [crosswalkBusy, setCrosswalkBusy] = useState(false);
  const [oddsFetchBusy, setOddsFetchBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const crosswalkWasRunning = useRef(false);

  const load = useCallback((opts?: { preserveActionMsg?: boolean }) => {
    return fetchSyncStatus()
      .then((d) => {
        setData(d);
        setSavantFetchBusy(d.savant_job?.running ?? false);
        if (d.mlb_job?.running) {
          setMlbBusyJob(d.mlb_job.job ?? "…");
        } else {
          setMlbBusyJob(null);
        }
        setCrosswalkBusy(d.crosswalk_job?.running ?? false);
        setOddsFetchBusy(d.odds_api_job?.running ?? false);
        if (!opts?.preserveActionMsg) {
          if (d.savant_job?.last_error) {
            setActionMsg(`Savant: ${d.savant_job.last_error}`);
          } else if (d.mlb_job?.last_error) {
            setActionMsg(`MLB sync: ${d.mlb_job.last_error}`);
          } else if (d.odds_api_job?.last_error) {
            setActionMsg(`Odds API: ${d.odds_api_job.last_error}`);
          }
        }
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    let cancelled = false;
    load().finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [load]);

  const mlbRunning = data?.mlb_job?.running ?? false;
  const crosswalkRunning = data?.crosswalk_job?.running ?? false;
  const oddsRunning = data?.odds_api_job?.running ?? false;

  const savantRunning = data?.savant_job?.running ?? false;

  useEffect(() => {
    if (!savantRunning && !mlbRunning && !crosswalkRunning && !oddsRunning) return;
    const id = window.setInterval(() => {
      load({ preserveActionMsg: true });
    }, 3000);
    return () => window.clearInterval(id);
  }, [savantRunning, mlbRunning, crosswalkRunning, oddsRunning, load]);

  useEffect(() => {
    if (crosswalkWasRunning.current && !crosswalkRunning) {
      const result = data?.crosswalk_job?.last_result as
        | { thebatx_crosswalk?: TheBatxCrosswalkStats; cards_linked?: number }
        | undefined;
      const tx = result?.thebatx_crosswalk;
      if (tx?.mapped != null) {
        setActionMsg(
          `Crosswalk refreshed. Cards linked: ${result?.cards_linked ?? "—"}. ` +
            `THE BAT X: ${tx.mapped}/${tx.active_thebat_players ?? "?"} PLAYERIDs → MLBAM` +
            (tx.pct_mapped != null ? ` (${tx.pct_mapped}%).` : "."),
        );
      } else if (result?.cards_linked != null) {
        setActionMsg(`Crosswalk refreshed. Cards linked: ${result.cards_linked}.`);
      }
      void load({ preserveActionMsg: true });
    }
    crosswalkWasRunning.current = crosswalkRunning;
  }, [crosswalkRunning, data?.crosswalk_job?.last_result, load]);

  const onOddsFetchStarted = () => {
    setActionMsg(null);
    setOddsFetchBusy(true);
    load({ preserveActionMsg: true }).catch(() => {});
  };

  const onFetchSavant = () => {
    setActionMsg(null);
    setSavantFetchBusy(true);
    triggerSavantSync()
      .then((res) => {
        setActionMsg(res.message ?? "Savant sync started.");
        return load();
      })
      .catch((e: Error) => {
        setSavantFetchBusy(false);
        setActionMsg(e.message);
      });
  };


  const onImportPtCards = (file: File) => {
    setActionMsg(null);
    setPtCardsBusy(true);
    importPtCardsCsv(file, { season: data?.season })
      .then((res) => {
        if (res.status === "unchanged") {
          setActionMsg(res.message ?? "File already imported.");
        } else {
          const c = res.counts;
          setActionMsg(
            `Card import: ${c?.seen ?? 0} live cards — ${c?.added ?? 0} added, ${c?.updated ?? 0} updated. Refresh crosswalk to link MLBAM ids.`,
          );
        }
        return load({ preserveActionMsg: true });
      })
      .catch((e: Error) => setActionMsg(e.message))
      .finally(() => setPtCardsBusy(false));
  };

  const onRefreshCrosswalk = () => {
    setActionMsg(null);
    setCrosswalkBusy(true);
    triggerCrosswalkRefresh()
      .then((res) => {
        setActionMsg(res.message ?? "Crosswalk refresh started (Chadwick + THE BAT X PLAYERIDs).");
        return load({ preserveActionMsg: true });
      })
      .catch((e: Error) => {
        setCrosswalkBusy(false);
        setActionMsg(e.message);
      });
  };

  const onRunMlb = (jobId: string) => {
    setActionMsg(null);
    setMlbBusyJob(jobId);
    triggerMlbSync(jobId)
      .then((res) => {
        setActionMsg(res.message ?? `${res.label} started.`);
        return load({ preserveActionMsg: true });
      })
      .catch((e: Error) => {
        setMlbBusyJob(null);
        setActionMsg(e.message);
      });
  };

  const onImportPtCardsMissingFile = () => {
    setActionMsg("Choose a pt_card_list.csv file before uploading.");
  };

  const onImportTheBatx = async (
    slateDate: string,
    hitter: File | null,
    sp: File | null,
    force: boolean,
  ) => {
    setActionMsg(null);
    setThebatxBusy(true);
    try {
      const res = await importTheBatxCsv(
        slateDate,
        { hitter, sp },
        { season: data?.season, force },
      );
      setActionMsg(formatImportSummary(res));
      await load({ preserveActionMsg: true });
      return res;
    } catch (e) {
      setActionMsg(e instanceof Error ? e.message : "Import failed.");
      throw e;
    } finally {
      setThebatxBusy(false);
    }
  };

  const onImportTheBatxMissingFiles = () => {
    setActionMsg("Choose at least one THE BAT X CSV (hitters and/or starters).");
  };

  const onImportRotowire = async (slateDate: string, file: File, force: boolean) => {
    setActionMsg(null);
    setRotowireBusy(true);
    try {
      const res = await importRotowireCsv(slateDate, file, {
        season: data?.season,
        force,
      });
      setActionMsg(formatRotowireImportSummary(res));
      await load({ preserveActionMsg: true });
      return res;
    } catch (e) {
      setActionMsg(e instanceof Error ? e.message : "Import failed.");
      throw e;
    } finally {
      setRotowireBusy(false);
    }
  };

  const onImportRotowireMissingFile = () => {
    setActionMsg("Choose a RotoWire daily projections CSV before uploading.");
  };


  if (loading) return <div className="loading">Loading sync status…</div>;
  if (error) return <div className="error">Failed to load sync status: {error}</div>;
  if (!data) return null;

  return (
    <>
      <header className="page-header">
        <h1>Sync</h1>
        <p>
          Third-party data sources for {data.season}. Standard season stats and roster data sync via{" "}
          <code>make sync</code> (Hub). Baseball Savant Statcast syncs via{" "}
          <code>make sync-savant-daily</code> or manually from this page.
        </p>
      </header>
      {actionMsg && <p className="sync-action-msg">{actionMsg}</p>}
      <div className="sync-grid">
        {data.integrations.map((integ) => (
          <IntegrationCard
            key={integ.id}
            integration={integ}
            onFetchSavant={integ.id === "savant" ? onFetchSavant : undefined}
            onImportPtCards={integ.id === "pt_cards" ? onImportPtCards : undefined}
            onImportPtCardsMissingFile={
              integ.id === "pt_cards" ? onImportPtCardsMissingFile : undefined
            }
            savantFetchBusy={integ.id === "savant" ? savantFetchBusy : false}
            ptCardsBusy={integ.id === "pt_cards" ? ptCardsBusy : false}
            onRunMlb={integ.id === "mlb_hub" ? onRunMlb : undefined}
            mlbRunningJob={
              integ.id === "mlb_hub" && data.mlb_job?.running ? data.mlb_job.job ?? null : null
            }
            mlbBusyJob={integ.id === "mlb_hub" ? mlbBusyJob : null}
            onRefreshCrosswalk={integ.id === "pt_cards" ? onRefreshCrosswalk : undefined}
            crosswalkBusy={integ.id === "pt_cards" ? crosswalkBusy : false}
            oddsFetchBusy={integ.id === "odds_api" ? oddsFetchBusy : false}
            onOddsFetchStarted={integ.id === "odds_api" ? onOddsFetchStarted : undefined}
            onReload={() => load({ preserveActionMsg: true })}
            onActionMsg={setActionMsg}
            thebatxBusy={integ.id === "thebatx" ? thebatxBusy : false}
            onImportTheBatx={integ.id === "thebatx" ? onImportTheBatx : undefined}
            onImportTheBatxMissingFiles={
              integ.id === "thebatx" ? onImportTheBatxMissingFiles : undefined
            }
            rotowireBusy={integ.id === "rotowire" ? rotowireBusy : false}
            onImportRotowire={integ.id === "rotowire" ? onImportRotowire : undefined}
            onImportRotowireMissingFile={
              integ.id === "rotowire" ? onImportRotowireMissingFile : undefined
            }
            season={data.season}
          />
        ))}
      </div>
    </>
  );
}
