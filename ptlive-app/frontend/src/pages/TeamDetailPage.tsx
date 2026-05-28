import { useEffect, useMemo, useState } from "react";
import { BackLink } from "../components/BackLink";
import { TeamLogo } from "../components/TeamLogo";
import { useParams } from "react-router-dom";
import { fetchTeamDetail } from "../api/client";
import { TeamRunProfilePanel } from "../components/TeamRunProfilePanel";
import { CardHomePlateBadge } from "../components/CardHomePlateBadge";
import { PlayerCardLink } from "../components/PlayerCardLink";
import { formatMlbTeamName } from "../utils/mlbHeadshot";
import { formatDivisionStanding, formatWinPct } from "../utils/standings";
import type {
  RosterPlayer,
  TeamDetailResponse,
  TransactionRow,
} from "../types";
import {
  standardColumnsForRole,
  statcastColumnsForRole,
  TeamRosterStandardStatCells,
  TeamRosterStatcastStatCells,
  type TeamRosterStatsRole,
} from "../components/TeamRosterStatsCells";
import {
  formatTeamRosterBatSide,
  formatTeamRosterThrowSide,
} from "../utils/teamRosterFormat";

type RosterView = "hitters" | "starters" | "bullpen" | "il" | "transactions";

const ROSTER_VIEWS: {
  key: RosterView;
  label: string;
  subtitle: string;
  ppLabel?: string;
}[] = [
  {
    key: "hitters",
    label: "Hitters",
    subtitle: "Active position players · last 7 games",
    ppLabel: "PP (7d)",
  },
  {
    key: "starters",
    label: "Starters",
    subtitle: "Active rotation · last 5 starts",
    ppLabel: "PP (5 starts)",
  },
  {
    key: "bullpen",
    label: "Bullpen",
    subtitle: "Active relief · last 5 appearances",
    ppLabel: "PP (5 app)",
  },
  {
    key: "il",
    label: "Injured list",
    subtitle: "Injured list assignments",
  },
  {
    key: "transactions",
    label: "Transactions",
    subtitle: "Latest roster moves",
  },
];

export function TeamDetailPage() {
  const { teamId } = useParams<{ teamId: string }>();
  const id = Number(teamId);
  const [data, setData] = useState<TeamDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [rosterView, setRosterView] = useState<RosterView>("hitters");

  useEffect(() => {
    if (!Number.isFinite(id)) {
      setError("Invalid team id");
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    fetchTeamDetail(id)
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

  const viewMeta = ROSTER_VIEWS.find((v) => v.key === rosterView) ?? ROSTER_VIEWS[0];

  const rosterRows = useMemo(() => {
    if (!data || rosterView === "transactions") return [];
    const roster = data.roster;
    let rows: RosterPlayer[];
    if (rosterView === "il") {
      rows = roster.filter((p) => p.is_on_injured_list);
    } else {
      rows = roster.filter((p) => p.is_on_active_roster && !p.is_on_injured_list);
      if (rosterView === "hitters") rows = rows.filter(isHitter);
      else if (rosterView === "starters") rows = rows.filter(isStarter);
      else rows = rows.filter(isBullpen);
    }
    return sortRosterRows(rows, rosterView);
  }, [data, rosterView]);

  const transactions = data?.transactions ?? [];
  const panelCount =
    rosterView === "transactions" ? transactions.length : rosterRows.length;
  const panelCountLabel = rosterView === "transactions" ? "Moves" : "Players";

  if (loading) return <div className="loading">Loading team…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!data) return null;

  const { team, hub_synced, run_profile, standings } = data;

  const subtitleParts: string[] = [team.abbreviation];
  const divisionStanding = formatDivisionStanding(
    standings?.division_rank,
    team.division_name,
  );
  if (divisionStanding) {
    subtitleParts.push(divisionStanding);
  } else if (team.division_name) {
    subtitleParts.push(team.division_name);
  }
  subtitleParts.push(`${team.season} season`);
  if (standings?.record) {
    subtitleParts.push(standings.record);
  }
  const winPct = formatWinPct(standings?.winning_percentage ?? null);
  if (winPct !== "—") {
    subtitleParts.push(winPct);
  }
  if (standings?.streak) {
    subtitleParts.push(standings.streak);
  }

  return (
    <>
      <BackLink fallbackTo="/teams" fallbackLabel="MLB Standings" />
      <header className="page-header page-header--with-logo">
        <TeamLogo
          mlbTeamId={team.mlb_team_id}
          abbreviation={team.abbreviation}
          size={64}
          className="team-page-header-logo"
        />
        <div className="page-header-text">
          <h1>{formatMlbTeamName(team)}</h1>
          <p>{subtitleParts.join(" · ")}</p>
        </div>
      </header>

      {hub_synced === false ? (
        <p className="sync-notice">
          Roster and transactions are not loaded yet. From <code>ptlive-app</code> run{" "}
          <code>make sync</code> to fill Hub (Postgres), and <code>make sync-boxscores</code> for
          player stat lines.
        </p>
      ) : null}

      <div className="section-stack">
        <TeamRunProfilePanel profile={run_profile} />

        <section className="card team-roster-panel">
          <header className="team-panel-header team-roster-panel-header">
            <h2 className="team-panel-title">Roster</h2>
            <div className="team-panel-tabs team-roster-view-tabs" role="tablist" aria-label="Roster view">
              {ROSTER_VIEWS.map(({ key, label }) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={rosterView === key}
                  className={rosterView === key ? "active" : undefined}
                  onClick={() => setRosterView(key)}
                >
                  {label}
                </button>
              ))}
            </div>
            <span className="team-panel-meta">
              {panelCount} {panelCountLabel.toLowerCase()}
            </span>
          </header>

          <div className="team-roster-panel-body">
            {rosterView === "transactions" ? (
              <TransactionsTable rows={transactions} />
            ) : rosterRows.length === 0 ? (
              <p className="empty-note">No players in this view.</p>
            ) : (
              <div className="table-wrap team-roster-table-wrap">
                <table className="data-table roster-table team-roster-table">
                  <TeamRosterColGroup view={rosterView} />
                  <TeamRosterTableHead view={rosterView} ppLabel={viewMeta.ppLabel} />
                  <tbody>
                    {rosterRows.map((p) => (
                      <TeamRosterRow key={p.mlbam_id} player={p} view={rosterView} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </div>
    </>
  );
}

function TransactionsTable({ rows }: { rows: TransactionRow[] }) {
  if (!rows.length) {
    return <p className="empty-note">No transactions synced for this team yet.</p>;
  }
  return (
    <div className="table-wrap">
      <table className="data-table team-transactions-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Type</th>
            <th>Description</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((tx) => (
            <tr key={tx.transaction_id}>
              <td>{tx.transaction_date}</td>
              <td>{tx.type_desc ?? tx.type_code}</td>
              <td>{tx.description}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TeamRosterColGroup({ view }: { view: RosterView }) {
  if (view === "il") {
    return (
      <colgroup>
        <col className="col-pos" />
        <col className="col-ovr" />
        <col className="col-player" />
        <col className="col-il-list" />
        <col className="col-il-since" />
      </colgroup>
    );
  }
  if (view === "transactions") {
    return null;
  }
  const role: TeamRosterStatsRole = view === "hitters" ? "batter" : "pitcher";
  return (
    <colgroup>
      <col className="col-pos" />
      <col className="col-hand" />
      <col className="col-ovr" />
      <col className="col-player" />
      <col className="col-pp" />
      <col className="col-sep" />
      {standardColumnsForRole(role).map((col) => (
        <col key={`std-${col.key}`} className="col-stat" />
      ))}
      <col className="col-sep" />
      {statcastColumnsForRole(role).map((col) => (
        <col key={`sav-${col.key}`} className="col-stat" />
      ))}
    </colgroup>
  );
}

function TeamRosterTableHead({
  view,
  ppLabel,
}: {
  view: RosterView;
  ppLabel?: string;
}) {
  if (view === "il") {
    return (
      <thead>
        <tr>
          <th className="col-pos">Pos</th>
          <th className="col-ovr">OVR</th>
          <th className="col-player">Player</th>
          <th className="col-center">IL list</th>
          <th className="col-center">Since</th>
        </tr>
      </thead>
    );
  }
  const role: TeamRosterStatsRole = view === "hitters" ? "batter" : "pitcher";
  const handLabel = view === "hitters" ? "B" : "T";
  return (
    <thead>
      <tr>
        <th className="col-pos">Pos</th>
        <th className="col-hand">{handLabel}</th>
        <th className="col-ovr col-ovr--ghost" aria-hidden />
        <th className="col-player">Player</th>
        <th className="col-pp">{ppLabel}</th>
        <th className="col-sep" aria-hidden />
        {standardColumnsForRole(role).map((col) => (
          <th key={col.key} className="col-stat" scope="col">
            {col.label}
          </th>
        ))}
        <th className="col-sep" aria-hidden />
        {statcastColumnsForRole(role).map((col) => (
          <th key={col.key} className="col-stat" scope="col">
            {col.label}
          </th>
        ))}
      </tr>
    </thead>
  );
}

const PITCHER_ROSTER_POSITIONS = new Set(["P", "SP", "RP"]);
const HITTER_SLOT_ORDER = ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"] as const;
const STARTER_SUBTYPES = new Set(["SP"]);
const BULLPEN_SUBTYPES = new Set(["RP", "CL", "MR", "SU"]);
const IL_DURATION_BY_CODE: Record<string, string> = {
  D7: "7-day IL",
  D10: "10-day IL",
  D15: "15-day IL",
  D60: "60-day IL",
};

function rosterPos(p: RosterPlayer): string {
  return p.roster_position_abbr ?? p.primary_position_abbr ?? "";
}

function displayPos(p: RosterPlayer): string {
  const cardPos = (p.position_label ?? "").trim();
  if (cardPos && cardPos !== "P") return cardPos;
  const pos = rosterPos(p);
  if (pos === "TWP") return "DH";
  return pos || "—";
}

function isTwoWayPlayer(p: RosterPlayer): boolean {
  return Boolean(p.is_two_way) || rosterPos(p) === "TWP";
}

function isPitcherRosterPlayer(p: RosterPlayer): boolean {
  const pos = rosterPos(p);
  if (PITCHER_ROSTER_POSITIONS.has(pos)) return true;
  return !!p.pitching && !p.batting && !isTwoWayPlayer(p);
}

function isHitter(p: RosterPlayer): boolean {
  if (isTwoWayPlayer(p)) return true;
  if (isPitcherRosterPlayer(p)) return false;
  return true;
}

function isStarter(p: RosterPlayer): boolean {
  if (!isPitcherRosterPlayer(p) && !isTwoWayPlayer(p)) return false;
  const sub = (p.pitcher_subtype ?? "").trim().toUpperCase();
  if (STARTER_SUBTYPES.has(sub)) return true;
  if (BULLPEN_SUBTYPES.has(sub)) return false;
  const gs = p.pitching?.gs ?? 0;
  const g = p.pitching?.g ?? 0;
  if (g > 0) return gs / g >= 0.5;
  return isTwoWayPlayer(p);
}

function isBullpen(p: RosterPlayer): boolean {
  if (isTwoWayPlayer(p)) return false;
  if (!isPitcherRosterPlayer(p)) return false;
  if (isStarter(p)) return false;
  const sub = (p.pitcher_subtype ?? "").trim().toUpperCase();
  if (BULLPEN_SUBTYPES.has(sub)) return true;
  if (sub === "SP") return false;
  return true;
}

function hitterSlotSortIndex(p: RosterPlayer): number {
  const label = displayPos(p).toUpperCase();
  const idx = HITTER_SLOT_ORDER.indexOf(label as (typeof HITTER_SLOT_ORDER)[number]);
  return idx >= 0 ? idx : HITTER_SLOT_ORDER.length;
}

function ovrSortValue(p: RosterPlayer): number {
  return p.card_value ?? -1;
}

function sortRosterRows(rows: RosterPlayer[], view: RosterView): RosterPlayer[] {
  const sorted = [...rows];
  if (view === "hitters") {
    sorted.sort((a, b) => {
      const slot = hitterSlotSortIndex(a) - hitterSlotSortIndex(b);
      if (slot !== 0) return slot;
      return a.full_name.localeCompare(b.full_name);
    });
    return sorted;
  }
  if (view === "starters" || view === "bullpen") {
    sorted.sort((a, b) => {
      const oa = ovrSortValue(a);
      const ob = ovrSortValue(b);
      if (ob !== oa) return ob - oa;
      return a.full_name.localeCompare(b.full_name);
    });
    return sorted;
  }
  if (view === "il") {
    sorted.sort((a, b) => {
      const da = a.status_date ?? "";
      const db = b.status_date ?? "";
      if (da !== db) return da.localeCompare(db);
      return a.full_name.localeCompare(b.full_name);
    });
    return sorted;
  }
  return sorted;
}

function hasPtCard(p: RosterPlayer): boolean {
  return p.card_id != null;
}

function ppTotalForPlayer(p: RosterPlayer, view: RosterView): number | undefined {
  if (view === "hitters") return p.pp_bat_period;
  if (view === "starters") return p.pp_sp_period;
  if (view === "bullpen") return p.pp_rp_period;
  return undefined;
}

function formatPpTotal(value: number | undefined): string {
  if (value == null) return "—";
  return String(Math.round(value));
}

function ilDurationLabel(p: RosterPlayer): string {
  const code = (p.roster_status_code ?? "").trim().toUpperCase();
  if (IL_DURATION_BY_CODE[code]) return IL_DURATION_BY_CODE[code];
  if (p.roster_status_description) return p.roster_status_description;
  return code || "—";
}

function formatIlStart(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function handCodeForPlayer(p: RosterPlayer, view: RosterView): string {
  if (view === "hitters") return formatTeamRosterBatSide(p.bat_side);
  return formatTeamRosterThrowSide(p.pitch_hand);
}

function TeamRosterOvrCell({ player: p }: { player: RosterPlayer }) {
  return (
    <td className="col-ovr">
      {p.tier != null && p.card_value != null ? (
        <CardHomePlateBadge
          tier={p.tier}
          value={p.card_value}
          size="sm"
          className="team-roster-ovr-badge"
        />
      ) : (
        <span className="team-roster-ovr-placeholder" aria-hidden />
      )}
    </td>
  );
}

function TeamRosterRow({ player: p, view }: { player: RosterPlayer; view: RosterView }) {
  const linked = hasPtCard(p);

  if (view === "il") {
    return (
      <tr>
        <td className="col-pos">{displayPos(p)}</td>
        <TeamRosterOvrCell player={p} />
        <td className="col-player">
          {linked ? (
            <PlayerCardLink
              name={p.full_name}
              cardId={p.card_id}
              className="team-roster-player-link"
            />
          ) : (
            <span className="team-roster-no-pt-card">{p.full_name}</span>
          )}
          {p.injury_note ? <span className="injury-note">{p.injury_note}</span> : null}
        </td>
        <td className="col-center">{ilDurationLabel(p)}</td>
        <td className="col-center">{formatIlStart(p.status_date)}</td>
      </tr>
    );
  }

  const pp = ppTotalForPlayer(p, view);
  const statsRole: "batter" | "pitcher" = view === "hitters" ? "batter" : "pitcher";

  return (
    <tr>
      <td className="col-pos">{displayPos(p)}</td>
      <td className="col-hand">{handCodeForPlayer(p, view)}</td>
      <TeamRosterOvrCell player={p} />
      <td className="col-player">
        {linked ? (
          <PlayerCardLink
            name={p.full_name}
            cardId={p.card_id}
            className="team-roster-player-link"
          />
        ) : (
          <span className="team-roster-no-pt-card">{p.full_name}</span>
        )}
      </td>
      <td className="col-pp team-roster-pp">{formatPpTotal(pp)}</td>
      <td className="col-sep" aria-hidden />
      <TeamRosterStandardStatCells
        role={statsRole}
        batting={p.batting as Record<string, unknown> | null}
        pitching={p.pitching as Record<string, unknown> | null}
      />
      <td className="col-sep" aria-hidden />
      <TeamRosterStatcastStatCells
        role={statsRole}
        batterSavant={p.savant_batter}
        pitcherSavant={p.savant_pitcher}
      />
    </tr>
  );
}
