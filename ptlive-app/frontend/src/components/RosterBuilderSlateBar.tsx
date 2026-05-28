import type { RosterBuilderSlate } from "../types";
import {
  formatCountdown,
  formatEtDateTime,
  formatSlateDateLabel,
  msUntilCutoff,
  slateAdvanceLabel,
} from "../utils/rosterBuilderSlate";

interface RosterBuilderSlateBarProps {
  slate: RosterBuilderSlate;
  nowMs: number;
}

export function RosterBuilderSlateBar({ slate, nowMs }: RosterBuilderSlateBarProps) {
  const remainingMs = msUntilCutoff(slate, nowMs);
  const advanceNote = slateAdvanceLabel(slate);

  return (
    <section className="card roster-builder-slate-bar" aria-label="Active slate and lineup lock">
      <header className="team-panel-header roster-builder-slate-bar-header">
        <div className="roster-builder-slate-bar-main">
          <h2 className="team-panel-title">
            Slate {formatSlateDateLabel(slate.slate_date)}
            {slate.is_next_slate ? (
              <span className="roster-builder-slate-badge">Next slate</span>
            ) : null}
          </h2>
          {advanceNote ? <p className="roster-builder-slate-advance">{advanceNote}</p> : null}
        </div>
        <div className="roster-builder-slate-countdown" aria-live="polite">
          <span className="roster-builder-slate-countdown-label">Lock lineup in</span>
          <span className="roster-builder-slate-countdown-value">
            {formatCountdown(remainingMs)}
          </span>
        </div>
      </header>
      <div className="roster-builder-slate-bar-details">
        <dl className="roster-builder-slate-stats">
          <div>
            <dt>Cutoff</dt>
            <dd>
              {formatEtDateTime(slate.cutoff_at)}
              <span className="roster-builder-slate-cutoff-hint">
                ({slate.cutoff_minutes} min before first pitch)
              </span>
            </dd>
          </div>
          <div>
            <dt>First pitch</dt>
            <dd>
              {slate.first_game_start ? formatEtDateTime(slate.first_game_start) : "—"}
              {slate.first_game_matchup ? (
                <span className="roster-builder-slate-matchup"> · {slate.first_game_matchup}</span>
              ) : null}
            </dd>
          </div>
          <div>
            <dt>Games</dt>
            <dd>{slate.games_on_slate}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
