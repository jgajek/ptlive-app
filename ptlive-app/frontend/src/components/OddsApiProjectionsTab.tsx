import { Fragment, useCallback, useEffect, useState } from "react";
import {
  fetchProjections,
  fetchProjectionsStatus,
  refreshProjections,
} from "../api/client";
import { formatRelativeAgo } from "../utils/formatRefreshTime";
import type {
  ProjectionsResponse,
  ProjectionsStatusResponse,
  ProjectionRow,
} from "../types";
import type { RosterSlot } from "../utils/rosterRules";
import { PlayerCardLink } from "./PlayerCardLink";
import {
  OddsProjectionBreakdown,
  basisClass,
  basisLabel,
  formatPp,
} from "./OddsProjectionBreakdown";

const SLOT_GROUPS: { label: string; slots: RosterSlot[] }[] = [
  { label: "Field", slots: ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"] },
  { label: "DH / Util", slots: ["DH", "UTIL1", "UTIL2"] },
  { label: "Starters", slots: ["SP1", "SP2"] },
  { label: "Relief", slots: ["RP1", "RP2"] },
];

function tierClass(tier: string | null | undefined): string {
  const t = (tier ?? "").toLowerCase();
  if (t === "perfect") return "badge badge-perfect";
  if (t === "diamond") return "badge badge-diamond";
  if (t === "gold") return "badge badge-gold";
  if (t === "silver") return "badge badge-silver";
  if (t === "bronze") return "badge badge-bronze";
  return "badge";
}

function formatMatchup(home: string | null, away: string | null): string {
  if (away && home) return `${away} @ ${home}`;
  return home ?? away ?? "—";
}

function rowKey(row: ProjectionRow): string {
  return `${row.card_id}-${row.event_id}`;
}

const ODDS_PROJECTIONS_COL_COUNT = 7;

export function OddsApiProjectionsTab() {
  const [status, setStatus] = useState<ProjectionsStatusResponse | null>(null);
  const [data, setData] = useState<ProjectionsResponse | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<RosterSlot>("C");
  const [includePartial, setIncludePartial] = useState(false);
  const [loading, setLoading] = useState(true);
  const [rowsLoading, setRowsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshBusy, setRefreshBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const loadStatus = useCallback(async () => {
    const s = await fetchProjectionsStatus();
    setStatus(s);
    return s;
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetchProjectionsStatus()
      .then((s) => {
        if (!cancelled) setStatus(s);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setRowsLoading(true);
    setError(null);
    setExpanded(new Set());
    fetchProjections({ slot: selectedSlot, include_partial: includePartial })
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message);
      })
      .finally(() => {
        if (!cancelled) setRowsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSlot, includePartial]);

  useEffect(() => {
    if (!status?.refresh_running && !refreshBusy) return;
    const id = window.setInterval(() => {
      loadStatus().then((s) => {
        if (!s?.refresh_running) {
          setRefreshBusy(false);
          setActionMsg(
            s?.last_error
              ? `Refresh failed: ${s.last_error}`
              : "Props refreshed.",
          );
          fetchProjections({
            slot: selectedSlot,
            include_partial: includePartial,
          }).then(setData);
        }
      });
    }, 2000);
    return () => window.clearInterval(id);
  }, [
    status?.refresh_running,
    refreshBusy,
    loadStatus,
    selectedSlot,
    includePartial,
  ]);

  const onRefresh = () => {
    setRefreshBusy(true);
    setActionMsg(null);
    refreshProjections()
      .then((r) => {
        setStatus((prev) => ({
          ...(prev ?? {
            prop_date: r.prop_date,
            last_updated: null,
            refresh_running: true,
            last_error: null,
            last_run_status: null,
          }),
          prop_date: r.prop_date,
          refresh_running: true,
          last_error: r.last_error ?? null,
        }));
        setActionMsg(r.message ?? "Refreshing props…");
      })
      .catch((e: Error) => {
        setRefreshBusy(false);
        setActionMsg(e.message);
      });
  };

  const toggle = (key: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const lastUpdated = status?.last_updated ?? null;
  const running = refreshBusy || (status?.refresh_running ?? false);
  const topRow = data?.rows[0];

  if (loading) return <div className="loading">Loading Odds API projections…</div>;

  return (
    <>
      <p className="projections-tab-desc muted">
        Expected PP from today&apos;s prop lines (de-vigged where possible). Expand a
        player to see each scoring component and implied stat expectations. Basis
        indicates whether lines used market alt distributions, single-line models, or
        both.
      </p>

      <div className="projections-tab-toolbar odds-projections-toolbar">
        <button
          type="button"
          className="btn btn-primary"
          disabled={running}
          onClick={onRefresh}
        >
          {running ? "Refreshing props…" : "Refresh props"}
        </button>
        <span className="projections-updated" title={lastUpdated ?? undefined}>
          Updated {formatRelativeAgo(lastUpdated)}
          {status?.prop_date ? ` · Slate ${status.prop_date}` : ""}
        </span>
      </div>

      {actionMsg ? (
        <p className={`projections-msg ${status?.last_error ? "error" : ""}`}>
          {actionMsg}
        </p>
      ) : null}

      <div className="projections-filters">
        <label className="projections-partial-toggle">
          <input
            type="checkbox"
            checked={includePartial}
            onChange={(e) => setIncludePartial(e.target.checked)}
          />
          Show partially priced players
        </label>
        {data ? (
          <span className="projections-count muted">
            {data.count} player{data.count === 1 ? "" : "s"} · slot {data.slot}
            {topRow ? ` · top ${formatPp(topRow.proj_pp_slot)} PP` : ""}
          </span>
        ) : null}
      </div>

      <div className="projections-layout">
        <aside className="odds-slot-panel">
          <div className="odds-slot-panel-head">
            <span className="odds-slot-panel-title">Roster slot</span>
            {data ? (
              <span className="odds-slot-panel-active">{data.slot}</span>
            ) : (
              <span className="odds-slot-panel-active">{selectedSlot}</span>
            )}
          </div>
          <nav className="odds-slot-nav" aria-label="Projection slot">
            {SLOT_GROUPS.map((g) => (
              <div key={g.label} className="odds-slot-group">
                <div className="odds-slot-group-label">{g.label}</div>
                <div className="odds-slot-grid">
                  {g.slots.map((slot) => (
                    <button
                      key={slot}
                      type="button"
                      className={`odds-slot-btn${
                        selectedSlot === slot ? " odds-slot-btn--active" : ""
                      }`}
                      aria-pressed={selectedSlot === slot}
                      onClick={() => setSelectedSlot(slot)}
                    >
                      {slot}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </nav>
        </aside>

        <section className="projections-main odds-projections-main">
          {error ? <div className="error">{error}</div> : null}
          {rowsLoading ? (
            <div className="loading">Loading slot projections…</div>
          ) : !data?.rows.length ? (
            <p className="muted odds-projections-empty">
              No projections for this slot
              {includePartial ? "" : " (fully priced only)"}. Fetch props from Sync
              or use Refresh props above.
            </p>
          ) : (
            <div className="table-wrap bullpens-table-wrap">
              <table className="roster-table bullpens-table odds-projections-table">
                <thead>
                  <tr>
                    <th className="col-expand" aria-label="Expand" />
                    <th className="col-num odds-col-rank">#</th>
                    <th className="col-player odds-col-player">Player</th>
                    <th className="col-num odds-col-pp">Proj PP</th>
                    <th className="col-center">Basis</th>
                    <th className="col-center odds-col-game">Game</th>
                    <th className="col-center">Pricing</th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((row, index) => {
                    const key = rowKey(row);
                    const isOpen = expanded.has(key);
                    const hasBreakdown = (row.pp_breakdown?.length ?? 0) > 0;
                    return (
                      <Fragment key={key}>
                        <tr
                          className={
                            hasBreakdown
                              ? "bullpens-row-expandable"
                              : "bullpens-row-empty"
                          }
                        >
                          <td className="col-expand">
                            {hasBreakdown ? (
                              <button
                                type="button"
                                className="bullpens-expand-btn"
                                aria-expanded={isOpen}
                                aria-label={
                                  isOpen
                                    ? `Collapse ${row.player_name} breakdown`
                                    : `Expand ${row.player_name} breakdown`
                                }
                                onClick={() => toggle(key)}
                              >
                                {isOpen ? "▼" : "▶"}
                              </button>
                            ) : null}
                          </td>
                          <td className="col-num odds-col-rank">{index + 1}</td>
                          <td
                            className="col-player odds-col-player"
                            title={
                              row.odds_player_name &&
                              row.odds_player_name !== row.player_name
                                ? `Odds API: ${row.odds_player_name}`
                                : undefined
                            }
                          >
                            <span className="projections-player-name">
                              <PlayerCardLink
                                name={row.player_name ?? "—"}
                                cardId={row.card_id}
                              />
                            </span>
                            <span className="odds-projection-meta">
                              <span className={tierClass(row.tier)}>
                                {row.tier}
                              </span>
                              <span className="odds-projection-meta-sep">·</span>
                              <span>{row.card_value}</span>
                              <span className="odds-projection-meta-sep">·</span>
                              <span>
                                {row.position_label ?? row.position_code}
                              </span>
                              {row.mlb_team_abbr ? (
                                <>
                                  <span className="odds-projection-meta-sep">
                                    ·
                                  </span>
                                  <span>{row.mlb_team_abbr}</span>
                                </>
                              ) : null}
                            </span>
                          </td>
                          <td className="col-num odds-col-pp">
                            {formatPp(row.proj_pp_slot)}
                          </td>
                          <td className="col-center">
                            <span className={basisClass(row.projection_basis)}>
                              {basisLabel(row.projection_basis)}
                            </span>
                          </td>
                          <td className="col-center odds-col-game">
                            {formatMatchup(row.home_team, row.away_team)}
                          </td>
                          <td className="col-center">
                            {row.has_required_markets ? (
                              <span className="badge badge-active">Full</span>
                            ) : (
                              <span
                                className="badge badge-warn"
                                title={
                                  row.missing_markets?.length
                                    ? `Missing: ${row.missing_markets.join(", ")}`
                                    : "Partial markets"
                                }
                              >
                                Partial
                              </span>
                            )}
                          </td>
                        </tr>
                        {isOpen && hasBreakdown ? (
                          <tr className="bullpens-detail-row">
                            <td colSpan={ODDS_PROJECTIONS_COL_COUNT}>
                              <div className="bullpens-relievers-wrap">
                                <OddsProjectionBreakdown row={row} />
                              </div>
                            </td>
                          </tr>
                        ) : null}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
