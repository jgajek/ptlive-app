import { Fragment, useEffect, useState } from "react";
import { PlayerCardLink } from "./PlayerCardLink";
import { fetchBullpens } from "../api/client";
import type {
  BullpenProbableSp,
  BullpenReliever,
  BullpenTeamRow,
  BullpensPitchCountDates,
} from "../types";

function formatRate(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  return v.toFixed(2);
}

function formatPitchCount(v: number | null | undefined): string {
  if (v == null) return "—";
  return String(v);
}

function formatEarnWinPct(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "—";
  return `${v.toFixed(1)}%`;
}

function fipToughnessClass(
  fip: number | null | undefined,
): "tough" | "avg" | "easy" | null {
  if (fip == null || Number.isNaN(fip)) return null;
  if (fip < 3) return "tough";
  if (fip > 4.5) return "easy";
  return "avg";
}

function SpCell({ sp }: { sp: BullpenProbableSp | null }) {
  if (!sp?.name) {
    return <span className="roster-matchup-muted">TBD</span>;
  }
  const tough = fipToughnessClass(sp.season?.fip ?? null);
  const hand = sp.pitch_hand ? ` (${sp.pitch_hand})` : "";
  const fip =
    sp.season?.fip != null && !Number.isNaN(sp.season.fip)
      ? sp.season.fip.toFixed(2)
      : null;
  const title = [hand.trim(), fip != null ? `FIP ${fip}` : null]
    .filter(Boolean)
    .join(" · ");
  return (
    <span
      className={
        tough ? `roster-matchup-sp roster-matchup-${tough}` : "roster-matchup-sp"
      }
      title={title || undefined}
    >
      <span className="roster-matchup-name">
        <PlayerCardLink name={sp.name} mlbamId={sp.mlbam_id} />
        {hand}
      </span>
      {fip != null ? (
        <span className="roster-matchup-detail"> · {fip}</span>
      ) : null}
    </span>
  );
}

function shortDate(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${Number(m)}/${Number(d)}`;
}

function pitchDateHeaders(dates: BullpensPitchCountDates): {
  yesterday: string;
  twoDaysAgo: string;
  threeDaysAgo: string;
} {
  return {
    yesterday: shortDate(dates.yesterday),
    twoDaysAgo: shortDate(dates.two_days_ago),
    threeDaysAgo: shortDate(dates.three_days_ago),
  };
}

function teamKey(team: BullpenTeamRow): string {
  return String(team.mlb_team_id);
}

const MAIN_COL_COUNT = 14;

export function BullpensTab() {
  const [data, setData] = useState<Awaited<ReturnType<typeof fetchBullpens>> | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchBullpens()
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

  if (loading) return <div className="loading">Loading bullpens…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!data) return null;

  const pitchHeaders = pitchDateHeaders(data.pitch_count_dates);

  return (
    <>
      <p className="projections-tab-desc muted">
        {data.team_count} team{data.team_count === 1 ? "" : "s"} on the slate for{" "}
        {data.game_date}
        {data.schedule_games > 0
          ? ` (${data.schedule_games} game${data.schedule_games === 1 ? "" : "s"})`
          : ""}
        . Active-roster relievers sorted by saves, then holds; season pitching and
        daily pitch counts (through {pitchHeaders.yesterday}) from synced boxscores (
        {data.season}). Sorted by Odds API earn-win chance for the probable starter.
      </p>

      {!data.teams.length ? (
        <p className="muted">No teams on the schedule for this date.</p>
      ) : (
        <div className="table-wrap bullpens-table-wrap">
          <table className="roster-table bullpens-table">
            <thead>
              <tr>
                <th className="col-expand" aria-label="Expand" />
                <th className="col-center bullpens-col-team">Team</th>
                <th className="col-center bullpens-col-record">W-L</th>
                <th className="col-num bullpens-col-rate">R/G</th>
                <th className="col-num bullpens-col-rate">RA/G</th>
                <th className="col-center bullpens-col-streak">Streak</th>
                <th className="col-center bullpens-col-sp">Probable SP</th>
                <th className="col-num bullpens-col-earnw">Earn W</th>
                <th className="col-center bullpens-col-matchup">Matchup</th>
                <th className="col-center bullpens-col-record">Opp W-L</th>
                <th className="col-num bullpens-col-rate">Opp R/G</th>
                <th className="col-num bullpens-col-rate">Opp RA/G</th>
                <th className="col-center bullpens-col-streak">Opp Streak</th>
                <th className="col-center bullpens-col-sp">Opp SP</th>
              </tr>
            </thead>
            <tbody>
              {data.teams.map((team) => {
                const key = teamKey(team);
                const isOpen = expanded.has(key);
                const hasRelievers = team.relievers.length > 0;
                return (
                  <Fragment key={key}>
                    <tr
                      className={
                        hasRelievers ? "bullpens-row-expandable" : "bullpens-row-empty"
                      }
                    >
                      <td className="col-expand">
                        {hasRelievers ? (
                          <button
                            type="button"
                            className="bullpens-expand-btn"
                            aria-expanded={isOpen}
                            aria-label={
                              isOpen
                                ? `Collapse ${team.abbreviation} bullpen`
                                : `Expand ${team.abbreviation} bullpen`
                            }
                            onClick={() => toggle(key)}
                          >
                            {isOpen ? "▼" : "▶"}
                          </button>
                        ) : null}
                      </td>
                      <td className="col-center bullpens-col-team">
                        <strong>{team.abbreviation}</strong>
                        {team.game_status ? (
                          <span className="bullpens-game-status muted">
                            {team.game_status}
                          </span>
                        ) : null}
                      </td>
                      <td className="col-center bullpens-col-record">{team.record}</td>
                      <td className="col-num bullpens-col-rate">
                        {formatRate(team.runs_per_game)}
                      </td>
                      <td className="col-num bullpens-col-rate">
                        {formatRate(team.runs_allowed_per_game)}
                      </td>
                      <td className="col-center bullpens-col-streak">
                        {team.streak ?? "—"}
                      </td>
                      <td className="col-center bullpens-col-sp">
                        <SpCell sp={team.probable_sp} />
                      </td>
                      <td className="col-num bullpens-col-earnw">
                        {formatEarnWinPct(team.probable_sp_earn_win_pct)}
                      </td>
                      <td className="col-center bullpens-col-matchup">{team.matchup}</td>
                      <td className="col-center bullpens-col-record">
                        {team.opponent_record}
                      </td>
                      <td className="col-num bullpens-col-rate">
                        {formatRate(team.opponent_runs_per_game)}
                      </td>
                      <td className="col-num bullpens-col-rate">
                        {formatRate(team.opponent_runs_allowed_per_game)}
                      </td>
                      <td className="col-center bullpens-col-streak">
                        {team.opponent_streak ?? "—"}
                      </td>
                      <td className="col-center bullpens-col-sp">
                        <SpCell sp={team.opponent_probable_sp} />
                      </td>
                    </tr>
                    {isOpen && hasRelievers ? (
                      <tr className="bullpens-detail-row">
                        <td colSpan={MAIN_COL_COUNT}>
                          <div className="bullpens-relievers-wrap">
                            <div className="bullpens-relievers-title">
                              {team.abbreviation} bullpen ({team.relievers.length})
                            </div>
                            <table className="data-table bullpens-relievers-table">
                              <thead>
                                <tr>
                                  <th className="col-player">Pitcher</th>
                                  <th className="col-num">FIP</th>
                                  <th className="col-num">G</th>
                                  <th className="col-num">GS</th>
                                  <th className="col-num">IP</th>
                                  <th className="col-num">W</th>
                                  <th className="col-num">L</th>
                                  <th className="col-num">SV</th>
                                  <th className="col-num">BS</th>
                                  <th className="col-num">HLD</th>
                                  <th className="col-num">K/9</th>
                                  <th className="col-num">BB/9</th>
                                  <th className="col-num">HR/9</th>
                                  <th className="col-num">{pitchHeaders.yesterday}</th>
                                  <th className="col-num">{pitchHeaders.twoDaysAgo}</th>
                                  <th className="col-num">{pitchHeaders.threeDaysAgo}</th>
                                </tr>
                              </thead>
                              <tbody>
                                {team.relievers.map((rel) => (
                                  <RelieverRow key={rel.mlbam_id} rel={rel} />
                                ))}
                              </tbody>
                            </table>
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

function RelieverRow({ rel }: { rel: BullpenReliever }) {
  return (
    <tr>
      <td className="col-player">
        <PlayerCardLink name={rel.name} mlbamId={rel.mlbam_id} />
      </td>
      <td className="col-num">{formatRate(rel.season.fip)}</td>
      <td className="col-num">{rel.season.g}</td>
      <td className="col-num">{rel.season.gs}</td>
      <td className="col-num">{rel.season.ip}</td>
      <td className="col-num">{rel.season.w}</td>
      <td className="col-num">{rel.season.l}</td>
      <td className="col-num">{rel.season.sv}</td>
      <td className="col-num">{rel.season.bs}</td>
      <td className="col-num">{rel.season.hld}</td>
      <td className="col-num">{formatRate(rel.season.k9)}</td>
      <td className="col-num">{formatRate(rel.season.bb9)}</td>
      <td className="col-num">{formatRate(rel.season.hr9)}</td>
      <td className="col-num">{formatPitchCount(rel.pitches.yesterday)}</td>
      <td className="col-num">{formatPitchCount(rel.pitches.two_days_ago)}</td>
      <td className="col-num">{formatPitchCount(rel.pitches.three_days_ago)}</td>
    </tr>
  );
}
