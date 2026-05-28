import { Link, useLocation } from "react-router-dom";
import { PlayerHeadshot } from "./PlayerHeadshot";
import type { PlayerCardSummary } from "../types";
import { formatMlbTeamName } from "../utils/mlbHeadshot";
import { linkStateFromHere } from "../utils/navigation";
import {
  formatHandednessSegments,
  formatPlayerAge,
  formatPlayerHeight,
  formatPlayerWeight,
} from "../utils/playerBioFormat";

interface H2hMatchupBioProps {
  card: PlayerCardSummary;
  side: "hitter" | "pitcher";
}

export function H2hMatchupBio({ card, side }: H2hMatchupBioProps) {
  const location = useLocation();
  const positionLine =
    side === "pitcher"
      ? [card.pitcher_subtype ?? "P", card.position_label !== "P" ? card.position_label : null]
          .filter(Boolean)
          .join(" · ")
      : card.position_label;
  const teamLabel = formatMlbTeamName(card);
  const showTeamLink = Boolean(card.mlb_team_id && teamLabel !== "—");
  const bioLine1 = [
    ...formatHandednessSegments(card),
    formatPlayerHeight(card.height),
    formatPlayerWeight(card.weight_pounds),
  ]
    .filter(Boolean)
    .join(" · ");
  const bioLine2 = formatPlayerAge(card.birth_date);

  return (
    <header className="h2h-matchup-hero">
      <PlayerHeadshot
        mlbamId={card.mlbam_id}
        name={card.player_name}
        size={64}
        className="h2h-matchup-hero-photo"
      />

      <div className="h2h-matchup-hero-main">
        <div className="h2h-matchup-hero-block h2h-matchup-hero-block--identity">
          <h3 className="h2h-matchup-hero-name">
            <Link
              to={`/players/${card.mlbam_id}`}
              state={linkStateFromHere(location, "Head-to-Head Matchup")}
              className="player-card-link"
            >
              {card.player_name}
            </Link>
          </h3>
          {positionLine ? <p className="h2h-matchup-hero-meta">{positionLine}</p> : null}
        </div>

        <span className="h2h-matchup-hero-rule" aria-hidden />

        <div className="h2h-matchup-hero-block h2h-matchup-hero-block--team">
          {showTeamLink ? (
            <Link
              to={`/teams/${card.mlb_team_id}`}
              state={linkStateFromHere(location)}
              className="h2h-matchup-hero-team-link"
            >
              {teamLabel}
            </Link>
          ) : teamLabel !== "—" ? (
            <span className="h2h-matchup-hero-meta">{teamLabel}</span>
          ) : null}
          <div className="h2h-matchup-hero-status">
            {card.is_on_injured_list ? (
              <span className="badge badge-il" title={card.injury_note ?? undefined}>
                Injured list
              </span>
            ) : card.is_on_active_roster ? (
              <span className="badge badge-active">Active roster</span>
            ) : card.roster_status_code ? (
              <span className="badge badge-40">{card.roster_status_code}</span>
            ) : null}
          </div>
        </div>

        {bioLine1 || bioLine2 ? (
          <>
            <span className="h2h-matchup-hero-rule" aria-hidden />
            <div className="h2h-matchup-hero-block h2h-matchup-hero-block--details">
              {bioLine1 ? <p className="h2h-matchup-hero-meta">{bioLine1}</p> : null}
              {bioLine2 ? <p className="h2h-matchup-hero-meta">{bioLine2}</p> : null}
            </div>
          </>
        ) : null}
      </div>
    </header>
  );
}
