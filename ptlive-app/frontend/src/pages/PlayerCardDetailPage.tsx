import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { fetchPlayerCardByMlbam, fetchPlayerCardDetail } from "../api/client";
import { BackLink } from "../components/BackLink";
import { PtLivePerformancePanel } from "../components/PtLivePerformancePanel";
import { PlayerStatsPanel } from "../components/PlayerStatsPanel";
import { SavantPercentilePanel } from "../components/SavantPercentilePanel";
import { CardHomePlateBadge } from "../components/CardHomePlateBadge";
import { PlayerHeadshot } from "../components/PlayerHeadshot";
import { formatMlbTeamName } from "../utils/mlbHeadshot";
import { linkStateFromHere } from "../utils/navigation";
import { buildPlayerBioLine } from "../utils/playerBioFormat";
import type { PlayerCardDetailResponse, PlayerPpPerformance } from "../types";

export function PlayerCardDetailPage() {
  const { cardId } = useParams<{ cardId: string }>();
  const id = Number(cardId);

  const [data, setData] = useState<PlayerCardDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!Number.isFinite(id)) {
      setError("Invalid card id");
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    fetchPlayerCardDetail(id)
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
  }, [id]);

  if (loading) return <div className="loading">Loading player card…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!data) return null;

  return (
    <PlayerCardDetailView
      data={data}
      backFallbackTo="/player-cards"
      backFallbackLabel="Card Database"
    />
  );
}

export function PlayerByMlbamPage() {
  const { mlbamId } = useParams<{ mlbamId: string }>();
  const id = Number(mlbamId);

  const [data, setData] = useState<PlayerCardDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!Number.isFinite(id)) {
      setError("Invalid player id");
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    fetchPlayerCardByMlbam(id)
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
  }, [id]);

  if (loading) return <div className="loading">Loading player…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!data) return null;

  const teamFallbackTo = data.card.mlb_team_id
    ? `/teams/${data.card.mlb_team_id}`
    : "/player-cards";
  const teamFallbackLabel =
    data.card.mlb_team_name || data.card.mlb_team_abbr
      ? `${formatMlbTeamName(data.card)} roster`
      : "Card Database";

  return (
    <PlayerCardDetailView
      data={data}
      backFallbackTo={teamFallbackTo}
      backFallbackLabel={teamFallbackLabel}
    />
  );
}

function PlayerCardDetailView({
  data,
  backFallbackTo,
  backFallbackLabel,
}: {
  data: PlayerCardDetailResponse;
  backFallbackTo: string;
  backFallbackLabel: string;
}) {
  const location = useLocation();
  const { card, savant_stats, pp_performance } = data;
  const performance: PlayerPpPerformance = pp_performance ?? {
    kind: "hitter",
    default_view: "hitter",
    available_views: [],
  };
  const positionLine = [
    card.position_label,
    card.pitcher_subtype ? card.pitcher_subtype : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const teamLabel = formatMlbTeamName(card);
  const bioLine = buildPlayerBioLine(card);
  const showTeamLink = Boolean(card.mlb_team_id && teamLabel !== "—");

  return (
    <div className="player-card-detail">
      <BackLink
        fallbackTo={backFallbackTo}
        fallbackLabel={backFallbackLabel}
        className="back-link player-card-back"
      />

      <header className="player-card-hero">
        <div className="player-card-hero-inner">
          <div className="player-card-hero-photo-wrap">
            <PlayerHeadshot
              mlbamId={card.mlbam_id}
              name={card.player_name}
              size={104}
              className="player-card-hero-photo"
            />
          </div>
          <div className="player-card-hero-body">
            <div className="player-card-hero-name-row">
              <h1 className="player-card-hero-name">{card.player_name}</h1>
              <CardHomePlateBadge
                tier={card.tier}
                value={card.card_value}
                size="lg"
                cardDetails={card}
              />
            </div>
            <div className="player-card-hero-meta">
              {(positionLine || showTeamLink) ? (
                <p className="player-card-hero-meta-primary">
                  {positionLine ? <span>{positionLine}</span> : null}
                  {positionLine && showTeamLink ? (
                    <span className="player-card-hero-meta-sep"> · </span>
                  ) : null}
                  {showTeamLink ? (
                    <Link
                      to={`/teams/${card.mlb_team_id}`}
                      state={linkStateFromHere(location)}
                      className="player-card-hero-team-link"
                    >
                      {teamLabel}
                    </Link>
                  ) : null}
                </p>
              ) : null}
              {bioLine ? (
                <p className="player-card-hero-meta-secondary">{bioLine}</p>
              ) : null}
            </div>
            <div className="player-card-hero-status">
              {card.is_on_injured_list ? (
                <span className="badge badge-il" title={card.injury_note ?? undefined}>
                  Injured list
                </span>
              ) : card.is_on_active_roster ? (
                <span className="badge badge-active">Active roster</span>
              ) : card.roster_status_code ? (
                <span className="badge badge-40">{card.roster_status_code}</span>
              ) : null}
              {card.injury_note && !card.is_on_injured_list ? (
                <span className="player-card-injury">{card.injury_note}</span>
              ) : null}
            </div>
          </div>
        </div>
      </header>

      <div className="player-card-layout">
        <div className="player-card-main">
          <PtLivePerformancePanel
            season={data.season}
            performance={performance}
            playerName={card.player_name}
            cardId={card.card_id}
          />

          <PlayerStatsPanel
            season={data.season}
            savant={savant_stats ?? {}}
            mlbSeasonStats={data.mlb_season_stats}
            card={card}
          />

          {card.mlbam_id == null ? (
            <section className="card player-card-empty">
              <p className="muted">
                This card is not mapped to an MLB player yet. Run crosswalk refresh on the
                Sync page.
              </p>
            </section>
          ) : null}
        </div>

        <aside className="player-card-aside">
          {card.mlbam_id != null ? (
            <SavantPercentilePanel
              season={data.season}
              savant={savant_stats ?? {}}
              card={card}
            />
          ) : (
            <section className="card player-card-empty">
              <p className="muted">
                Percentile ranks require an MLB player link. Run crosswalk refresh on the
                Sync page.
              </p>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}
