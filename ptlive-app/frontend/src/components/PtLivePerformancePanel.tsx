import { useMemo, useState } from "react";
import { PlayerCardLink } from "./PlayerCardLink";
import { PpScoreTooltip, ppDetailSlotForPerformanceView } from "./pp-tooltip";
import type { PpGameLogEntry, PpSeasonSummary, PlayerPpPerformance } from "../types";
import { formatCalendarDay } from "./pp-tooltip/format";
import { getPlayerGamePpTier, type PlayerPpRole } from "../utils/ppPerformanceTiers";

type PpView = PlayerPpRole;

function viewLabel(view: PpView): string {
  if (view === "hitter") return "Last 7 games";
  if (view === "sp") return "Last 5 starts";
  return "Last 5 appearances";
}

function formatSeasonStat(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
}

function PerformanceSeasonStats({ summary }: { summary: PpSeasonSummary | undefined }) {
  const items = [
    { label: "Median PP", value: summary?.median_pp },
    { label: "Max PP", value: summary?.max_pp },
    { label: "PP/G", value: summary?.pp_per_game },
  ];

  return (
    <div
      className="ptlive-performance-stats"
      aria-label={`Season stats across ${summary?.qualified_games ?? 0} qualified games`}
    >
      {items.map(({ label, value }) => (
        <div key={label} className="ptlive-performance-stat">
          <span className="ptlive-performance-stat-value">{formatSeasonStat(value)}</span>
          <span className="ptlive-performance-stat-label">{label}</span>
        </div>
      ))}
    </div>
  );
}

function sortPpGamesChronological(games: PpGameLogEntry[]): PpGameLogEntry[] {
  return [...games].sort((a, b) => {
    const byDate = a.game_date.localeCompare(b.game_date);
    if (byDate !== 0) return byDate;
    const sa = a.scheduled_instant ?? "";
    const sb = b.scheduled_instant ?? "";
    if (sa !== sb) return sa.localeCompare(sb);
    return a.game_pk - b.game_pk;
  });
}

function PerformanceDayCell({
  game,
  view,
  cardId,
}: {
  game: PpGameLogEntry;
  view: PpView;
  cardId: number;
}) {
  const { weekday, date } = formatCalendarDay(game.game_date);
  const isDnp = Boolean(game.did_not_play);
  const ppTier = getPlayerGamePpTier(view, game.pp_total, isDnp);

  return (
    <div className="ptlive-performance-day">
      <div className="ptlive-performance-day-date">
        <span className="ptlive-performance-weekday">{weekday}</span>
        <span className="ptlive-performance-date">{date}</span>
      </div>
      <div className="ptlive-performance-day-track" aria-hidden>
        <span className={`ptlive-performance-node ptlive-performance-node--${ppTier}`} />
      </div>
      <div className={`ptlive-performance-day-pp ptlive-performance-day-pp--${ppTier}`}>
        {isDnp ? (
          <span className="ptlive-pp-dnp" title="Did not play">
            DNP
          </span>
        ) : (
          <PpScoreTooltip
            cardId={cardId}
            slot={ppDetailSlotForPerformanceView(view)}
            pp={game.pp_total}
            scoringDate={game.game_date}
            gamePk={game.game_pk}
            align="center"
            className="ptlive-pp-value"
          />
        )}
      </div>
      <div className="ptlive-performance-day-opp">{game.matchup ?? game.opponent_abbr ?? "—"}</div>
      <div className="ptlive-performance-day-sp">
        {game.opp_sp_name ? (
          game.opp_sp_mlbam_id ? (
            <PlayerCardLink mlbamId={game.opp_sp_mlbam_id} name={game.opp_sp_name} />
          ) : (
            game.opp_sp_name
          )
        ) : (
          <span className="muted">—</span>
        )}
      </div>
    </div>
  );
}

export function PtLivePerformancePanel({
  season,
  performance,
  playerName,
  cardId,
}: {
  season: number;
  performance: PlayerPpPerformance;
  playerName: string;
  cardId: number;
}) {
  const isTwoWay = performance.kind === "two_way";
  const [view, setView] = useState<PpView>(
    (performance.default_view as PpView) || "hitter",
  );

  const log =
    view === "hitter"
      ? performance.hitter
      : view === "sp"
        ? performance.sp
        : performance.rp;

  const games = useMemo(
    () => sortPpGamesChronological(log?.games ?? []),
    [log?.games],
  );
  const seasonSummary = log?.season_summary;

  return (
    <section className="card ptlive-performance-panel">
      <header className="ptlive-performance-header">
        <div className="ptlive-performance-header-main">
          <h2 className="ptlive-performance-title">PT Live Performance · {season}</h2>
          <p className="ptlive-performance-subtitle">{viewLabel(view)}</p>
          {isTwoWay ? (
            <div className="ptlive-performance-toggle" role="tablist" aria-label="Hitting or pitching">
              <button
                type="button"
                role="tab"
                aria-selected={view === "hitter"}
                className={view === "hitter" ? "active" : undefined}
                onClick={() => setView("hitter")}
              >
                Hitting
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={view === "sp"}
                className={view === "sp" ? "active" : undefined}
                onClick={() => setView("sp")}
              >
                Pitching
              </button>
            </div>
          ) : null}
        </div>
        <PerformanceSeasonStats summary={seasonSummary} />
      </header>

      {games.length === 0 ? (
        <p className="muted ptlive-performance-empty">
          No {view === "hitter" ? "games" : view === "sp" ? "starts" : "appearances"} with boxscore
          lines yet for {playerName}.
        </p>
      ) : (
        <div className="ptlive-performance-timeline-wrap">
          <div className="ptlive-performance-timeline" role="list">
            {games.map((game) => (
              <PerformanceDayCell
                key={game.game_pk}
                game={game}
                view={view}
                cardId={cardId}
              />
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
