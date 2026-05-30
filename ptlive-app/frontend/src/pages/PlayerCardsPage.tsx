import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { CardHomePlateBadge } from "../components/CardHomePlateBadge";
import { PlayerCardLink } from "../components/PlayerCardLink";
import { PlayerHeadshot } from "../components/PlayerHeadshot";
import type { PlayerCardSummary, PlayerCardsListResponse, PpSeasonSummary } from "../types";
import {
  type CardDatabaseView,
  formatCardDatabasePos,
  formatSeasonPpStat,
  isHitterPoolCard,
  isPitcherPoolCard,
  ppSeasonForCard,
} from "../utils/cardDatabase";
import { loadPlayerCardsCached } from "../utils/dataCache";
import { filterPlayerCards } from "../utils/filterPlayerCards";
import { formatMlbTeamName, playerCardPath } from "../utils/mlbHeadshot";
import { linkStateFromHere } from "../utils/navigation";

type SortKey =
  | "value"
  | "name"
  | "tier"
  | "med_pp"
  | "max_pp"
  | "total_pp"
  | "pp_per_game";

function InjuryBadge({ card }: { card: PlayerCardSummary }) {
  if (card.is_on_injured_list) {
    return (
      <span className="badge badge-il" title={card.injury_note ?? undefined}>
        IL
      </span>
    );
  }
  if (card.is_on_active_roster) {
    return <span className="badge badge-active">Active</span>;
  }
  return <span className="roster-injury-muted">{card.roster_status_code ?? "—"}</span>;
}

function ppSortValue(summary: PpSeasonSummary | null | undefined, key: SortKey): number {
  if (!summary) return sortDescSentinel(key);
  if (key === "med_pp") return summary.median_pp ?? sortDescSentinel(key);
  if (key === "max_pp") return summary.max_pp ?? sortDescSentinel(key);
  if (key === "total_pp") return summary.total_pp ?? sortDescSentinel(key);
  if (key === "pp_per_game") return summary.pp_per_game ?? sortDescSentinel(key);
  return sortDescSentinel(key);
}

function sortDescSentinel(key: SortKey): number {
  return key === "name" ? Number.POSITIVE_INFINITY : -1;
}

export function PlayerCardsPage() {
  const [catalog, setCatalog] = useState<PlayerCardsListResponse | null>(null);
  const [revalidating, setRevalidating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [view, setView] = useState<CardDatabaseView>("hitters");
  const [tier, setTier] = useState("");
  const [position, setPosition] = useState("");
  const [pitcherRole, setPitcherRole] = useState("");
  const [mlbTeamId, setMlbTeamId] = useState("");
  const [mappedOnly, setMappedOnly] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>("value");
  const [sortDesc, setSortDesc] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setError(null);

    void loadPlayerCardsCached({
      onCached: (cached) => {
        if (cancelled) return;
        setCatalog(cached);
      },
    })
      .then((fresh) => {
        if (cancelled) return;
        setCatalog(fresh);
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to load card database");
        }
      })
      .finally(() => {
        if (!cancelled) setRevalidating(false);
      });

    setRevalidating(true);

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setPosition("");
    setPitcherRole("");
  }, [view]);

  const filteredCards = useMemo(() => {
    if (!catalog) return [];
    return filterPlayerCards(catalog.cards, {
      q: search.trim() || undefined,
      tier: tier || undefined,
      position_label: view === "hitters" ? position || undefined : undefined,
      mlb_team_id: mlbTeamId ? Number(mlbTeamId) : undefined,
      has_mlbam: mappedOnly ? true : undefined,
    });
  }, [catalog, search, tier, position, mlbTeamId, mappedOnly, view]);

  const poolCards = useMemo(() => {
    return filteredCards.filter((card) => {
      if (view === "hitters" && !isHitterPoolCard(card)) return false;
      if (view === "pitchers" && !isPitcherPoolCard(card)) return false;
      if (view === "pitchers" && pitcherRole) {
        const sub = (card.pitcher_subtype ?? "").trim().toUpperCase();
        if (pitcherRole === "TW" && !card.is_two_way) return false;
        if (pitcherRole !== "TW" && sub !== pitcherRole) return false;
      }
      return true;
    });
  }, [filteredCards, view, pitcherRole]);

  const hitterPositions = useMemo(() => {
    if (!catalog) return [];
    return catalog.filters.positions.filter((p) => p !== "P");
  }, [catalog]);

  const displayed = useMemo(() => {
    const mul = sortDesc ? -1 : 1;
    return [...poolCards].sort((a, b) => {
      if (sortKey === "value") {
        if (a.card_value !== b.card_value) return (a.card_value - b.card_value) * mul;
      } else if (sortKey === "tier") {
        const cmp = a.tier.localeCompare(b.tier);
        if (cmp !== 0) return cmp * mul;
      } else if (
        sortKey === "med_pp" ||
        sortKey === "max_pp" ||
        sortKey === "total_pp" ||
        sortKey === "pp_per_game"
      ) {
        const av = ppSortValue(ppSeasonForCard(a, view), sortKey);
        const bv = ppSortValue(ppSeasonForCard(b, view), sortKey);
        if (av !== bv) return (av - bv) * mul;
      }
      return a.player_name.localeCompare(b.player_name) * (sortDesc ? -1 : 1);
    });
  }, [poolCards, sortKey, sortDesc, view]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortDesc((d) => !d);
    else {
      setSortKey(key);
      setSortDesc(key !== "name");
    }
  };

  const sortIndicator = (key: SortKey) =>
    sortKey === key ? (sortDesc ? " ↓" : " ↑") : "";

  const loading = catalog == null && !error;

  return (
    <div className="card-database-page">
      <header className="page-header">
        <h1>Card Database</h1>
        <p>
          {catalog
            ? `${catalog.total_count} PT Live cards for the ${catalog.season} season — search, filter, and compare season PP`
            : "Browse the current PT Live card population"}
        </p>
      </header>

      <section className="card card-database-panel" aria-label="Card database">
        <div className="roster-tabs card-database-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={view === "hitters"}
            className={view === "hitters" ? "active" : ""}
            onClick={() => setView("hitters")}
          >
            Hitters
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "pitchers"}
            className={view === "pitchers" ? "active" : ""}
            onClick={() => setView("pitchers")}
          >
            Pitchers
          </button>
        </div>

        <div className="card-database-filters">
          <label className="card-database-filter-search">
            <span>Search</span>
            <input
              type="search"
              placeholder="Name or card title…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              autoComplete="off"
            />
          </label>
          <label>
            <span>Tier</span>
            <select value={tier} onChange={(e) => setTier(e.target.value)}>
              <option value="">All tiers</option>
              {catalog?.filters.tiers.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          {view === "hitters" ? (
            <label>
              <span>Position</span>
              <select value={position} onChange={(e) => setPosition(e.target.value)}>
                <option value="">All positions</option>
                {hitterPositions.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label>
              <span>Role</span>
              <select value={pitcherRole} onChange={(e) => setPitcherRole(e.target.value)}>
                <option value="">All roles</option>
                <option value="SP">SP</option>
                <option value="RP">RP</option>
                <option value="CL">CL</option>
                <option value="TW">Two-way</option>
              </select>
            </label>
          )}
          <label>
            <span>Team</span>
            <select value={mlbTeamId} onChange={(e) => setMlbTeamId(e.target.value)}>
              <option value="">All teams</option>
              {catalog?.filters.teams.map((t) => (
                <option key={t.mlb_team_id} value={String(t.mlb_team_id)}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label className="card-database-filter-checkbox">
            <input
              type="checkbox"
              checked={mappedOnly}
              onChange={(e) => setMappedOnly(e.target.checked)}
            />
            <span>MLB mapped only</span>
          </label>
          <span className="card-database-filter-count muted">
            {loading
              ? "Loading…"
              : revalidating
                ? `${displayed.length} shown · updating…`
                : `${displayed.length} shown`}
          </span>
        </div>

        {error ? <div className="error card-database-error">{error}</div> : null}
        {loading ? (
          <div className="loading card-database-loading">Loading card database…</div>
        ) : null}

        {catalog && !loading ? (
          displayed.length === 0 ? (
            <p className="empty-note">No cards match your filters.</p>
          ) : (
            <div className="card-database-table-wrap table-wrap">
              <table className="data-table card-database-table">
                <thead>
                  <tr>
                    <th className="col-photo" aria-label="Photo" />
                    <th className="col-player">
                      <button type="button" className="th-sort" onClick={() => toggleSort("name")}>
                        Player{sortIndicator("name")}
                      </button>
                    </th>
                    <th className="col-ovr">
                      <button type="button" className="th-sort" onClick={() => toggleSort("value")}>
                        OVR{sortIndicator("value")}
                      </button>
                    </th>
                    <th className="col-center col-pos">Pos</th>
                    <th className="col-team">Team</th>
                    <th className="col-center">Status</th>
                    <th className="col-num">
                      <button type="button" className="th-sort" onClick={() => toggleSort("med_pp")}>
                        MED PP{sortIndicator("med_pp")}
                      </button>
                    </th>
                    <th className="col-num">
                      <button type="button" className="th-sort" onClick={() => toggleSort("max_pp")}>
                        MAX PP{sortIndicator("max_pp")}
                      </button>
                    </th>
                    <th className="col-num">
                      <button
                        type="button"
                        className="th-sort"
                        onClick={() => toggleSort("total_pp")}
                      >
                        TOT PP{sortIndicator("total_pp")}
                      </button>
                    </th>
                    <th className="col-num">
                      <button
                        type="button"
                        className="th-sort"
                        onClick={() => toggleSort("pp_per_game")}
                      >
                        PP/G{sortIndicator("pp_per_game")}
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {displayed.map((card) => (
                    <PlayerCardRow key={card.card_id} card={card} view={view} />
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}
      </section>
    </div>
  );
}

function PlayerCardRow({
  card,
  view,
}: {
  card: PlayerCardSummary;
  view: CardDatabaseView;
}) {
  const location = useLocation();
  const teamName = formatMlbTeamName(card);
  const season = ppSeasonForCard(card, view);

  return (
    <tr>
      <td className="col-photo">
        <Link
          to={playerCardPath(card.card_id)}
          state={linkStateFromHere(location)}
          className="card-database-photo-link"
        >
          <PlayerHeadshot mlbamId={card.mlbam_id} name={card.player_name} size={48} />
        </Link>
      </td>
      <td className="col-player">
        <PlayerCardLink
          name={card.player_name}
          cardId={card.card_id}
          mlbamId={card.mlbam_id}
        />
      </td>
      <td className="col-ovr">
        <CardHomePlateBadge tier={card.tier} value={card.card_value} size="sm" />
      </td>
      <td className="col-center col-pos">{formatCardDatabasePos(card, view)}</td>
      <td className="col-team">{teamName}</td>
      <td className="col-center">
        <InjuryBadge card={card} />
      </td>
      <td className="col-num">
        <span className="card-database-pp">{formatSeasonPpStat(season?.median_pp)}</span>
      </td>
      <td className="col-num">
        <span className="card-database-pp">{formatSeasonPpStat(season?.max_pp)}</span>
      </td>
      <td className="col-num">
        <span className="card-database-pp">{formatSeasonPpStat(season?.total_pp)}</span>
      </td>
      <td className="col-num">
        <span className="card-database-pp">{formatSeasonPpStat(season?.pp_per_game)}</span>
      </td>
    </tr>
  );
}
