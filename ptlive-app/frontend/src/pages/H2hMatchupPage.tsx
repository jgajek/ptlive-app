import { useState } from "react";
import { H2hMatchupEffectivePanel } from "../components/H2hMatchupEffectivePanel";
import { H2hMatchupPlayerPanel } from "../components/H2hMatchupPlayerPanel";
import { H2hMatchupStatsPanel } from "../components/H2hMatchupStatsPanel";
import { usePlayerCardDetail } from "../hooks/usePlayerCardDetail";

export function H2hMatchupPage() {
  const [hitterMlbamId, setHitterMlbamId] = useState<number | null>(null);
  const [pitcherMlbamId, setPitcherMlbamId] = useState<number | null>(null);
  const hitter = usePlayerCardDetail(hitterMlbamId);
  const pitcher = usePlayerCardDetail(pitcherMlbamId);
  const showStatsRow = hitterMlbamId != null || pitcherMlbamId != null;
  const showEffective = hitterMlbamId != null && pitcherMlbamId != null;
  const matchupSeason = hitter.data?.season ?? pitcher.data?.season;

  const statsBoardClass = [
    "h2h-matchup-stats-board",
    showEffective ? "h2h-matchup-stats-board--triple" : "h2h-matchup-stats-board--dual",
    hitterMlbamId != null && pitcherMlbamId == null ? "h2h-matchup-stats-board--hitter-only" : "",
    pitcherMlbamId != null && hitterMlbamId == null ? "h2h-matchup-stats-board--pitcher-only" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="h2h-matchup-page">
      <header className="page-header">
        <h1>Head-to-Head Matchup</h1>
        <p>
          Compare a hitter and pitcher — bio, Statcast percentiles, and league-adjusted matchup
          ratings.
        </p>
      </header>

      <div className="h2h-matchup-players">
        <H2hMatchupPlayerPanel
          side="hitter"
          title="Hitter"
          searchLabel="Search hitter"
          searchPlaceholder="Player name…"
          mlbamId={hitterMlbamId}
          data={hitter.data}
          loading={hitter.loading}
          error={hitter.error}
          onSelect={setHitterMlbamId}
          onClear={() => setHitterMlbamId(null)}
        />
        <H2hMatchupPlayerPanel
          side="pitcher"
          title="Pitcher"
          searchLabel="Search pitcher"
          searchPlaceholder="Player name…"
          mlbamId={pitcherMlbamId}
          data={pitcher.data}
          loading={pitcher.loading}
          error={pitcher.error}
          onSelect={setPitcherMlbamId}
          onClear={() => setPitcherMlbamId(null)}
        />
      </div>

      {showStatsRow ? (
        <div className={statsBoardClass}>
          {hitterMlbamId != null ? (
            <H2hMatchupStatsPanel side="hitter" data={hitter.data} loading={hitter.loading} />
          ) : null}

          {showEffective && hitterMlbamId != null && pitcherMlbamId != null ? (
            <H2hMatchupEffectivePanel
              hitterMlbamId={hitterMlbamId}
              pitcherMlbamId={pitcherMlbamId}
              season={matchupSeason}
            />
          ) : null}

          {pitcherMlbamId != null ? (
            <H2hMatchupStatsPanel side="pitcher" data={pitcher.data} loading={pitcher.loading} />
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
