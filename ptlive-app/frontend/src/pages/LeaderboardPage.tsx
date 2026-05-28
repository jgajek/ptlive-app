import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { fetchLeaderboard } from "../api/client";
import {
  type BoxscoreAutoRefreshInterval,
  useBoxscoreRefresh,
} from "../hooks/useBoxscoreRefresh";
import { useRelativeTimeTick } from "../hooks/useRelativeTimeTick";
import { formatRelativeAgo } from "../utils/formatRefreshTime";
import { formatSlateDateLabel } from "../utils/rosterBuilderSlate";
import {
  loadBoxscoreAutoRefresh,
  saveBoxscoreAutoRefresh,
} from "../utils/boxscoreRefreshStorage";
import { clearPpDetailCache, PpBreakdownCell } from "../components/PpBreakdownCell";
import { BoxscoreRefreshControls } from "../components/BoxscoreRefreshControls";
import { CardHomePlateBadge } from "../components/CardHomePlateBadge";
import { PlayerCardLink } from "../components/PlayerCardLink";
import { TeamLink } from "../components/TeamLink";
import type {
  LeaderboardEntry,
  LeaderboardResponse,
  MyRosterLeaderboardRow,
} from "../types";
import { rosterDailyPpBadgeClass, rosterDailyPpTierTitle } from "../utils/ppPerformanceTiers";

const SLOT_LEADERBOARD_ORDER = [
  "C",
  "1B",
  "2B",
  "3B",
  "SS",
  "LF",
  "CF",
  "RF",
  "DH",
  "SP",
  "RP",
] as const;

function slotLabel(slot: string): string {
  if (slot === "UTIL1") return "U1";
  if (slot === "UTIL2") return "U2";
  return slot;
}

function formatLeaderboardPp(pp: number): string {
  return String(Math.round(pp));
}

function tierClass(tier: string | null | undefined): string {
  const t = (tier ?? "").toLowerCase();
  if (t === "perfect") return "badge badge-perfect";
  if (t === "diamond") return "badge badge-diamond";
  if (t === "gold") return "badge badge-gold";
  if (t === "silver") return "badge badge-silver";
  if (t === "bronze") return "badge badge-bronze";
  return "badge";
}

function ppSlotForRow(
  row: LeaderboardEntry | MyRosterLeaderboardRow,
  defaultSlot: string,
): string {
  if ("slot" in row && row.slot) return row.slot;
  return defaultSlot;
}

function achievementBadgeTitle(badge: {
  tier: string;
  label: string;
  title: string;
}): string {
  const tier =
    badge.tier.charAt(0).toUpperCase() + badge.tier.slice(1).toLowerCase();
  return `${tier} · ${badge.title}`;
}

function overallRankBadgeTier(rank: number): "perfect" | "diamond" | "gold" | null {
  if (rank <= 3) return "perfect";
  if (rank <= 10) return "diamond";
  if (rank <= 15) return "gold";
  return null;
}

function LeaderboardTable({
  rows,
  showPos = false,
  showTier = false,
  showAchievements = false,
  ppSlot = "overall",
  scoringDate,
}: {
  rows: LeaderboardEntry[];
  showPos?: boolean;
  showTier?: boolean;
  showAchievements?: boolean;
  ppSlot?: string;
  scoringDate?: string;
}) {
  if (!rows.length) {
    return <p className="empty-note">No scores yet for today.</p>;
  }
  return (
    <div className="table-wrap">
      <table className="roster-table leaderboard-table">
        <thead>
          <tr>
            <th className="col-num">#</th>
            {showPos ? <th className="col-center">Pos</th> : null}
            <th className="col-player">Player</th>
            <th className="col-center">MLB</th>
            {showTier ? <th className="col-center">Tier</th> : null}
            <th className="col-num">PP</th>
            {showAchievements ? (
              <th className="col-achievements" aria-label="Achievements" />
            ) : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.card_id}-${row.rank}`}>
              <td className="col-num">{row.rank ?? "—"}</td>
              {showPos ? (
                <td className="col-center">{row.position_label ?? "—"}</td>
              ) : null}
              <td className="col-player">
                <PlayerCardLink
                  name={row.player_name ?? "—"}
                  cardId={row.card_id}
                />
              </td>
              <td className="col-center">
                <TeamLink teamId={row.mlb_team_id} abbr={row.mlb_team_abbr} />
              </td>
              {showTier ? (
                <td className="col-center">
                  <span className={tierClass(row.tier)}>{row.tier}</span>
                </td>
              ) : null}
              <PpBreakdownCell
                cardId={row.card_id}
                slot={ppSlotForRow(row, ppSlot)}
                pp={row.pp_today}
                scoringDate={scoringDate}
              />
              {showAchievements ? (
                <td className="col-achievements">
                  <span className="leaderboard-achievement-badges">
                    {(row.achievement_badges ?? []).map((badge) => (
                      <CardHomePlateBadge
                        key={badge.label}
                        tier={badge.tier}
                        value={0}
                        displayValue={badge.label}
                        size="sm"
                        className="leaderboard-milestone-badge"
                        title={achievementBadgeTitle(badge)}
                      />
                    ))}
                  </span>
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type SlotLeaderboardKey = (typeof SLOT_LEADERBOARD_ORDER)[number];

export function LeaderboardPage() {
  const [season, setSeason] = useState<number | null>(null);
  const [data, setData] = useState<LeaderboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [selectedSlot, setSelectedSlot] = useState<SlotLeaderboardKey>("C");
  const [autoRefreshInterval, setAutoRefreshInterval] =
    useState<BoxscoreAutoRefreshInterval>(loadBoxscoreAutoRefresh);

  const handleAutoRefreshChange = useCallback(
    (interval: BoxscoreAutoRefreshInterval) => {
      setAutoRefreshInterval(interval);
      saveBoxscoreAutoRefresh(interval);
    },
    [],
  );

  const box = useBoxscoreRefresh({
    onComplete: () => setReloadKey((k) => k + 1),
    autoRefreshInterval,
  });

  useRelativeTimeTick();

  useEffect(() => {
    clearPpDetailCache();
  }, [reloadKey]);

  useEffect(() => {
    let cancelled = false;
    const initialLoad = data == null;
    if (initialLoad) setLoading(true);
    setError(null);
    fetchLeaderboard({ use_saved_roster: true })
      .then((d) => {
        if (cancelled) return;
        setSeason(d.season);
        setData(d);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message);
      })
      .finally(() => {
        if (initialLoad) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload on boxscore refresh key only
  }, [reloadKey]);

  const myRosterTotalPp = useMemo(() => {
    if (!data?.my_roster.length) return null;
    return data.my_roster.reduce((sum, row) => sum + row.pp_today, 0);
  }, [data?.my_roster]);

  const topOverallRankByCardId = useMemo(() => {
    const ranks = new Map<number, number>();
    for (const row of data?.top_overall ?? []) {
      if (row.rank != null) ranks.set(row.card_id, row.rank);
    }
    return ranks;
  }, [data?.top_overall]);

  if (loading && !data) {
    return <div className="loading">Loading leaderboard…</div>;
  }

  return (
    <div className="leaderboard-page">
      <header className="page-header roster-builder-header">
        <div>
          <h1>Leaderboard</h1>
          <p>
            PT Live PP
            {data?.slate_date ? (
              <>
                {" "}
                · Playing slate {formatSlateDateLabel(data.slate_date)}
                {data.scoring_slate?.games_remaining != null &&
                data.scoring_slate.games_remaining > 0
                  ? ` (${data.scoring_slate.games_remaining} games left)`
                  : ""}
              </>
            ) : data ? (
              ` · ${data.date} (ET)`
            ) : (
              ""
            )}
            {season != null ? ` · ${season} season` : ""}
            {data?.saved_roster?.saved_at ? (
              <> · Saved {formatRelativeAgo(data.saved_roster.saved_at)}</>
            ) : null}
          </p>
        </div>
        <BoxscoreRefreshControls
          refreshing={box.refreshing}
          lastUpdated={box.lastUpdated}
          autoRefreshInterval={autoRefreshInterval}
          onAutoRefreshChange={handleAutoRefreshChange}
          onRefresh={box.onRefresh}
        />
      </header>

      {error ? <div className="error">{error}</div> : null}

      {data ? (
        <div className="leaderboard-sections">
          <div className="leaderboard-top-row">
            <section className="card leaderboard-section">
              <header className="leaderboard-section-header">
                <h2 className="leaderboard-section-title">My roster</h2>
                {myRosterTotalPp != null ? (
                  <span
                    className={`leaderboard-header-stat ${rosterDailyPpBadgeClass(myRosterTotalPp)}`}
                    title={rosterDailyPpTierTitle(myRosterTotalPp)}
                  >
                    <span className="leaderboard-header-stat-value">
                      {formatLeaderboardPp(myRosterTotalPp)}
                    </span>
                    <span className="leaderboard-header-stat-label">Total PP</span>
                  </span>
                ) : null}
              </header>
              <div className="leaderboard-section-body">
              {!data.my_roster.length ? (
                <p className="empty-note">
                  No saved roster for this slate. Build a valid lineup on{" "}
                  <Link to="/roster">Roster Builder</Link> and click{" "}
                  <strong>Save roster</strong> before the lineup lock.
                </p>
              ) : (
                <div className="table-wrap">
                  <table className="roster-table leaderboard-table">
                    <thead>
                      <tr>
                        <th className="col-center">Slot</th>
                        <th className="col-player">Player</th>
                        <th className="col-center">MLB</th>
                        <th className="col-center">Tier</th>
                        <th className="col-num">PP</th>
                        <th className="col-num">Rank</th>
                        <th className="col-top15" aria-label="Top 15 overall" />
                      </tr>
                    </thead>
                    <tbody>
                      {data.my_roster.map((row) => {
                        const topOverallRank = topOverallRankByCardId.get(row.card_id);
                        const overallBadgeTier =
                          topOverallRank != null
                            ? overallRankBadgeTier(topOverallRank)
                            : null;
                        return (
                        <tr key={row.slot}>
                          <td className="col-center">{slotLabel(row.slot)}</td>
                          <td className="col-player">
                            <PlayerCardLink
                              name={row.player_name ?? "—"}
                              cardId={row.card_id}
                            />
                          </td>
                          <td className="col-center">
                <TeamLink teamId={row.mlb_team_id} abbr={row.mlb_team_abbr} />
              </td>
                          <td className="col-center">
                            <span className={tierClass(row.tier)}>{row.tier}</span>
                          </td>
                          <PpBreakdownCell
                            cardId={row.card_id}
                            slot={row.slot}
                            pp={row.pp_today}
                            scoringDate={data.date}
                          />
                          <td className="col-num">
                            {row.rank != null ? (
                              <>
                                #{row.rank}
                                <span className="leaderboard-rank-of">
                                  /{row.eligible_count}
                                </span>
                              </>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="col-top15">
                            {overallBadgeTier && topOverallRank != null ? (
                              <CardHomePlateBadge
                                tier={overallBadgeTier}
                                value={topOverallRank}
                                displayValue={`#${topOverallRank}`}
                                size="sm"
                                className="leaderboard-top15-badge"
                                title={`#${topOverallRank} overall today`}
                              />
                            ) : null}
                          </td>
                        </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              </div>
            </section>

            <section className="card leaderboard-section">
              <header className="leaderboard-section-header">
                <h2 className="leaderboard-section-title">Top 15 overall today</h2>
                <span
                  className="leaderboard-header-stat"
                  title="Active roster, MLB-mapped, team playing today"
                >
                  <span className="leaderboard-header-stat-value">
                    {data.active_cards_today}
                  </span>
                  <span className="leaderboard-header-stat-label">Active cards</span>
                </span>
              </header>
              <div className="leaderboard-section-body">
              <LeaderboardTable
                rows={data.top_overall}
                showPos
                showTier
                showAchievements
                ppSlot="overall"
                scoringDate={data.date}
              />
              </div>
            </section>

            <section className="card leaderboard-section leaderboard-section--by-slot">
              <header className="leaderboard-section-header leaderboard-section-header--by-slot">
                <h2 className="leaderboard-section-title">Top 10 by slot</h2>
                <div className="leaderboard-slot-tabs" role="tablist" aria-label="Roster slot">
                  {SLOT_LEADERBOARD_ORDER.map((slot) => (
                    <button
                      key={slot}
                      type="button"
                      role="tab"
                      className={selectedSlot === slot ? "active" : ""}
                      aria-selected={selectedSlot === slot}
                      onClick={() => setSelectedSlot(slot)}
                    >
                      {slotLabel(slot)}
                    </button>
                  ))}
                </div>
              </header>
              <div className="leaderboard-section-body">
              <LeaderboardTable
                rows={data.top_by_slot[selectedSlot] ?? []}
                showTier
                ppSlot={selectedSlot}
                scoringDate={data.date}
              />
              </div>
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}
