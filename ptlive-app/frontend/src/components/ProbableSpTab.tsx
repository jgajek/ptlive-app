import { Fragment, useEffect, useState } from "react";
import { PlayerCardLink } from "./PlayerCardLink";
import { fetchProbableSp } from "../api/client";
import type { ProbableSpRow, ProbableSpSeasonLine } from "../types";

function formatRate(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  return v.toFixed(2);
}

function formatEra(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  return v.toFixed(2);
}

const PROBABLE_SP_COL_COUNT = 16;

function oppCells(row: ProbableSpRow) {
  return (
    <>
      <td className="col-num">{formatRate(row.opponent_hr_per_game)}</td>
      <td className="col-num">{formatRate(row.opponent_bb_per_game)}</td>
      <td className="col-num">{formatRate(row.opponent_k_per_game)}</td>
    </>
  );
}

function seasonCells(s: ProbableSpSeasonLine | null) {
  if (!s) {
    return (
      <>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
        <td className="col-num">—</td>
      </>
    );
  }
  return (
    <>
      <td className="col-num">{formatEra(s.fip)}</td>
      <td className="col-num">{formatEra(s.era)}</td>
      <td className="col-num">{s.gs}</td>
      <td className="col-num">{s.ip}</td>
      <td className="col-num">{formatRate(s.h9)}</td>
      <td className="col-num">{formatRate(s.hr9)}</td>
      <td className="col-num">{formatRate(s.bb9)}</td>
      <td className="col-num">{formatRate(s.k9)}</td>
    </>
  );
}

function rowKey(row: ProbableSpRow): string {
  return `${row.game_pk}-${row.side}`;
}

export function ProbableSpTab() {
  const [data, setData] = useState<Awaited<ReturnType<typeof fetchProbableSp>> | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchProbableSp()
      .then((d) => {
        if (!cancelled) setData(d);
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

  const toggle = (key: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  if (loading) return <div className="loading">Loading probable starters…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!data) return null;

  return (
    <>
      <p className="projections-tab-desc muted">
        {data.probables_announced} of {data.count} slots have a named probable for{" "}
        {data.game_date}
        {data.schedule_games > 0
          ? ` (${data.schedule_games} game${data.schedule_games === 1 ? "" : "s"})`
          : ""}
        . Shows today&apos;s slate while any game is still scheduled; otherwise
        tomorrow. Sorted by season FIP (best first). Opp HR/G, BB/G, and K/G are the
        opposing team&apos;s season averages per game from synced boxscores (
        {data.season}).
      </p>

      {!data.rows.length ? (
        <p className="muted">No games on the schedule for this date.</p>
      ) : (
        <div className="table-wrap">
          <table className="roster-table probable-sp-table">
            <thead>
              <tr>
                <th className="col-expand" aria-label="Expand" />
                <th className="col-player">Pitcher</th>
                <th className="col-center">Hand</th>
                <th className="col-center">Team</th>
                <th className="col-center">Matchup</th>
                <th className="col-num">FIP</th>
                <th className="col-num">ERA</th>
                <th className="col-num">GS</th>
                <th className="col-num">IP</th>
                <th className="col-num">H/9</th>
                <th className="col-num">HR/9</th>
                <th className="col-num">BB/9</th>
                <th className="col-num">K/9</th>
                <th className="col-num">Opp HR/G</th>
                <th className="col-num">Opp BB/G</th>
                <th className="col-num">Opp K/G</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => {
                const key = rowKey(row);
                const isOpen = expanded.has(key);
                const canExpand = row.mlbam_id != null;
                return (
                  <Fragment key={key}>
                    <tr
                      className={
                        canExpand ? "probable-sp-row-expandable" : "probable-sp-row-tbd"
                      }
                    >
                      <td className="col-expand">
                        {canExpand ? (
                          <button
                            type="button"
                            className="probable-sp-expand-btn"
                            aria-expanded={isOpen}
                            aria-label={
                              isOpen
                                ? "Hide last five starts"
                                : "Show last five starts"
                            }
                            onClick={() => toggle(key)}
                          >
                            {isOpen ? "▾" : "▸"}
                          </button>
                        ) : null}
                      </td>
                      <td className="col-player">
                        <span className="projections-player-name">
                          <PlayerCardLink
                            name={row.name ?? "TBD"}
                            mlbamId={row.mlbam_id}
                          />
                        </span>
                        {row.game_status ? (
                          <span className="probable-sp-game-status muted">
                            {row.game_status}
                          </span>
                        ) : null}
                      </td>
                      <td className="col-center">{row.pitch_hand ?? "—"}</td>
                      <td className="col-center">{row.team_abbr}</td>
                      <td className="col-center">{row.matchup}</td>
                      {seasonCells(row.season)}
                      {oppCells(row)}
                    </tr>
                    {isOpen && canExpand ? (
                      <tr className="probable-sp-detail-row">
                        <td colSpan={PROBABLE_SP_COL_COUNT}>
                          <div className="probable-sp-starts-wrap">
                            <div className="probable-sp-starts-title">
                              Last 5 starts
                            </div>
                            {row.last_starts.length === 0 ? (
                              <p className="muted">No synced starts this season.</p>
                            ) : (
                              <table className="data-table probable-sp-starts-table">
                                <thead>
                                  <tr>
                                    <th>Date</th>
                                    <th>Opp</th>
                                    <th className="col-center">W/L</th>
                                    <th className="col-num">IP</th>
                                    <th className="col-num">ER</th>
                                    <th className="col-num">H</th>
                                    <th className="col-num">HR</th>
                                    <th className="col-num">BB</th>
                                    <th className="col-num">K</th>
                                    <th className="col-num">PP</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {row.last_starts.map((g) => (
                                    <tr key={`${key}-${g.game_date}`}>
                                      <td>{g.game_date}</td>
                                      <td>{g.matchup}</td>
                                      <td className="col-center">{g.decision}</td>
                                      <td className="col-num">{g.ip}</td>
                                      <td className="col-num">{g.er}</td>
                                      <td className="col-num">{g.h}</td>
                                      <td className="col-num">{g.hr}</td>
                                      <td className="col-num">{g.bb}</td>
                                      <td className="col-num">{g.k}</td>
                                      <td className="col-num">
                                        {g.pp != null ? g.pp : "—"}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            )}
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
    </>
  );
}
