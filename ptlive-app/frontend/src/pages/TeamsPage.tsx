import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { fetchStandings } from "../api/client";
import type { StandingsDivision, StandingsTeam } from "../types";
import { TeamLogo } from "../components/TeamLogo";
import { formatMlbTeamName } from "../utils/mlbHeadshot";
import { linkStateFromHere } from "../utils/navigation";
import { formatStreak, formatWinPct } from "../utils/standings";

export function TeamsPage() {
  const [data, setData] = useState<Awaited<ReturnType<typeof fetchStandings>> | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    fetchStandings()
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

  if (loading) return <div className="loading">Loading standings…</div>;
  if (error) return <div className="error">Failed to load standings: {error}</div>;
  if (!data) return null;

  return (
    <>
      <header className="page-header">
        <h1>MLB Standings</h1>
        <p>
          {data.season} season — browse by league and division (standings from MLB Stats API)
        </p>
      </header>

      <div className="standings-grid">
        {data.leagues.map((league) => (
          <section key={league.league_id} className="league-block">
            <h2>{league.league_name}</h2>
            {league.divisions.map((div) => (
              <DivisionStandings key={div.division_id} division={div} />
            ))}
          </section>
        ))}
      </div>
    </>
  );
}

function DivisionStandings({ division }: { division: StandingsDivision }) {
  return (
    <div className="division-block card">
      <div className="card-title">{division.division_name ?? "Division"}</div>
      <table className="data-table standings-table">
        <colgroup>
          <col className="col-rank" />
          <col className="col-team" />
          <col className="col-stat" />
          <col className="col-stat" />
          <col className="col-stat" />
          <col className="col-stat" />
          <col className="col-stat" />
          <col className="col-stat" />
          <col className="col-stat" />
        </colgroup>
        <thead>
          <tr>
            <th className="col-rank">#</th>
            <th className="col-team">Team</th>
            <th className="col-stat">W</th>
            <th className="col-stat">L</th>
            <th className="col-stat">PCT</th>
            <th className="col-stat">GB</th>
            <th className="col-stat">RS</th>
            <th className="col-stat">RA</th>
            <th className="col-stat">Str</th>
          </tr>
        </thead>
        <tbody>
          {division.teams.map((t) => (
            <StandingsRow key={t.mlb_team_id} team={t} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StandingsRow({ team: t }: { team: StandingsTeam }) {
  const location = useLocation();
  return (
    <tr>
      <td className="col-rank">{t.divisionRank}</td>
      <td className="col-team">
        <Link
          to={`/teams/${t.mlb_team_id}`}
          state={linkStateFromHere(location)}
          className="standings-team-link"
        >
          <TeamLogo
            mlbTeamId={t.mlb_team_id}
            abbreviation={t.abbreviation}
            size={24}
            className="standings-team-logo"
          />
          <span className="standings-team-name">{t.display_name ?? formatMlbTeamName(t)}</span>
        </Link>
      </td>
      <td className="col-stat">{t.wins}</td>
      <td className="col-stat">{t.losses}</td>
      <td className="col-stat">{formatWinPct(t.winningPercentage)}</td>
      <td className="col-stat">{t.gamesBack}</td>
      <td className="col-stat">{t.runsScored ?? "—"}</td>
      <td className="col-stat">{t.runsAllowed ?? "—"}</td>
      <td className="col-stat">{formatStreak(t)}</td>
    </tr>
  );
}
