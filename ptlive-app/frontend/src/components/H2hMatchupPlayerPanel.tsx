import type { PlayerCardDetailResponse } from "../types";
import { H2hMatchupBio } from "./H2hMatchupBio";
import { H2hPlayerSearch, type H2hSearchPool } from "./H2hPlayerSearch";

interface H2hMatchupPlayerPanelProps {
  side: H2hSearchPool;
  title: string;
  searchLabel: string;
  searchPlaceholder: string;
  mlbamId: number | null;
  data: PlayerCardDetailResponse | null;
  loading: boolean;
  error: string | null;
  onSelect: (mlbamId: number) => void;
  onClear: () => void;
}

export function H2hMatchupPlayerPanel({
  side,
  title,
  searchLabel,
  searchPlaceholder,
  mlbamId,
  data,
  loading,
  error,
  onSelect,
  onClear,
}: H2hMatchupPlayerPanelProps) {
  return (
    <section className="card h2h-matchup-panel" aria-label={title}>
      <header className="team-panel-header h2h-matchup-panel-header">
        <h2 className="team-panel-title">{title}</h2>
      </header>

      <div className="h2h-matchup-panel-body">
        <H2hPlayerSearch
          pool={side}
          label={searchLabel}
          placeholder={searchPlaceholder}
          selectedMlbamId={mlbamId}
          onSelect={onSelect}
          onClear={onClear}
        />

        {loading ? <div className="loading h2h-matchup-loading">Loading player…</div> : null}
        {error ? <div className="error h2h-matchup-error">{error}</div> : null}

        {!loading && !error && mlbamId == null ? (
          <p className="muted h2h-matchup-placeholder">
            Search for a {side === "hitter" ? "hitter" : "pitcher"} with an MLB-mapped PT Live card.
          </p>
        ) : null}

        {data && !loading && !error ? (
          <H2hMatchupBio card={data.card} side={side} />
        ) : null}
      </div>
    </section>
  );
}
