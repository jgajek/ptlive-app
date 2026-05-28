import { useEffect, useMemo, useState } from "react";
import { CardHomePlateBadge } from "./CardHomePlateBadge";
import { PlayerCardLink } from "./PlayerCardLink";
import type {
  PpSeasonSummary,
  RosterBuilderCard,
  RosterOppSpH2hMatchup,
  RosterSavantBatterStats,
  RosterSavantPitcherStats,
} from "../types";
import { formatH2hMatchupRate } from "../utils/h2hMatchupFormat";
import {
  formatSavantStat,
  percentileColorStyle,
  savantPctRank,
  type SavantFormat,
} from "../utils/savantStats";
import {
  loadHitterPoolSort,
  loadRpPoolSort,
  loadSpPoolSort,
  saveHitterPoolSort,
  saveRpPoolSort,
  saveSpPoolSort,
  type HitterPoolSortKey,
  type RpPoolSortKey,
  type SpPoolSortKey,
} from "../utils/rosterStorage";
import {
  isBatterSlot,
  isRpSlot,
  isSpSlot,
  isReadyForTodayPool,
  wouldRosterAcceptCard,
  type RosterSlot,
} from "../utils/rosterRules";

export type PoolCardRow = RosterBuilderCard & {
  pp_for_slot_1d: number;
  pp_for_slot: number;
};

type SortKey =
  | "pp_7d"
  | "thebatx_pp"
  | "rotowire_pp_sp"
  | "rotowire_pp_bat"
  | "odds_pp_sp"
  | "odds_pp_bat"
  | SpPoolSortKey
  | HitterPoolSortKey
  | RpPoolSortKey;

interface RosterCardPoolTableProps {
  selectedSlot: RosterSlot;
  cards: PoolCardRow[];
  assignedCards: { card_value: number }[];
  /** Active matchup slate from API (may be tomorrow when today's games are final). */
  matchupDate?: string | null;
  /** Leaderboard playing slate — enables daily PP breakdown tooltip for the selected slot. */
  scoringSlateDate?: string | null;
  onAssign: (cardId: number) => void;
}

function formatBatSide(code: string | null | undefined): string {
  const c = (code ?? "").trim().toUpperCase();
  if (c === "R" || c === "L" || c === "S") return c;
  return "—";
}

function formatPitchHand(code: string | null | undefined): string | null {
  const c = (code ?? "").trim().toUpperCase();
  if (c === "R") return "RHP";
  if (c === "L") return "LHP";
  return null;
}

function statNum(value: unknown): number | null {
  if (value == null || value === "") return null;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : null;
}

function batxPpForRow(row: PoolCardRow, slot: RosterSlot): number | null {
  if (isSpSlot(slot)) return statNum(row.thebatx_sp_pp);
  return statNum(row.thebatx_pp);
}

function formatVegasSpread(sp: number | null | undefined): string {
  if (sp == null || !Number.isFinite(sp)) return "—";
  const n = Number(sp);
  return n > 0 ? `+${n.toFixed(1)}` : n.toFixed(1);
}

function formatSeasonStat(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
}

function formatSeasonCount(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return String(Math.round(value));
}

function formatRunsPerGame(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return Number(value).toFixed(1);
}

function formatRpOppMatchup(label: string | null | undefined): string {
  if (!label) return "—";
  return label.trim();
}

function formatOps(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  const s = Number(value).toFixed(3);
  return s.startsWith("0.") ? s.slice(1) : s;
}

function formatPerGameRate(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return Number(value).toFixed(2);
}

function formatValueWithPct(valueText: string, pct: number | null | undefined): string {
  if (valueText === "—" && (pct == null || !Number.isFinite(pct))) return "—";
  if (valueText === "—") return `(${pct})`;
  if (pct == null || !Number.isFinite(pct)) return valueText;
  return `${valueText} (${pct})`;
}

function RosterPctStat({
  className,
  title,
  label,
  valueText,
  pct,
}: {
  className: string;
  title?: string;
  label: string;
  valueText: string;
  pct: number | null | undefined;
}) {
  const body = formatValueWithPct(valueText, pct);
  const display = label ? `${label} ${body}` : body;
  if (valueText === "—" && (pct == null || !Number.isFinite(pct))) {
    return (
      <span className="roster-pool-muted" title={title}>
        {label ? `${label} —` : "—"}
      </span>
    );
  }
  return (
    <span className={className} style={percentileColorStyle(pct)} title={title}>
      {display}
    </span>
  );
}

function isSpPoolSortKey(key: SortKey): key is SpPoolSortKey {
  return (
    key === "sp_median_pp" ||
    key === "sp_max_pp" ||
    key === "sp_pp_per_game" ||
    key === "thebatx_pp" ||
    key === "rotowire_pp_sp" ||
    key === "odds_pp_sp" ||
    key === "sp_xera" ||
    key === "sp_k_percent" ||
    key === "sp_bb_percent" ||
    key === "sp_brl_percent"
  );
}

function isHitterPoolSortKey(key: SortKey): key is HitterPoolSortKey {
  return (
    key === "bat_median_pp" ||
    key === "bat_max_pp" ||
    key === "bat_pp_per_game" ||
    key === "thebatx_pp" ||
    key === "rotowire_pp_bat" ||
    key === "odds_pp_bat" ||
    key === "xwoba" ||
    key === "xba" ||
    key === "xslg"
  );
}

function isRpPoolSortKey(key: SortKey): key is RpPoolSortKey {
  return (
    key === "rp_median_pp" ||
    key === "rp_max_pp" ||
    key === "rp_pp_per_game" ||
    key === "rp_saves" ||
    key === "rp_holds" ||
    key === "rp_fresh" ||
    key === "team_vegas_p_win" ||
    key === "team_vegas_spread_abs" ||
    key === "rp_opp_matchup" ||
    key === "rp_opp_rpg"
  );
}

function formatVegasWinPct(p: number | null | undefined): string {
  if (p == null || !Number.isFinite(p)) return "—";
  return `${Math.round(Number(p) * 100)}%`;
}

function rpFreshSortValue(row: PoolCardRow): number {
  if (row.rp_back_to_back) return 0;
  if (row.rp_pitched_yesterday && !row.rp_pitched_two_days_ago) return 1;
  return 2;
}

function sortValue(
  row: PoolCardRow,
  key: SortKey,
  slot: RosterSlot,
  scoringSlateDate?: string | null,
): number | null {
  if (key === "pp_7d") {
    return scoringSlateDate != null ? row.pp_for_slot_1d : row.pp_for_slot;
  }
  if (key === "thebatx_pp") return batxPpForRow(row, slot);
  if (key === "rotowire_pp_sp") return statNum(row.rotowire_pp_sp);
  if (key === "rotowire_pp_bat") return statNum(row.rotowire_pp_bat);
  if (key === "odds_pp_sp") return statNum(row.odds_pp_sp);
  if (key === "odds_pp_bat") return statNum(row.odds_pp_bat);
  if (key === "bat_median_pp") return statNum(row.batter_pp_season?.median_pp);
  if (key === "bat_max_pp") return statNum(row.batter_pp_season?.max_pp);
  if (key === "bat_pp_per_game") return statNum(row.batter_pp_season?.pp_per_game);
  if (key === "rp_median_pp") return statNum(row.rp_pp_season?.median_pp);
  if (key === "rp_max_pp") return statNum(row.rp_pp_season?.max_pp);
  if (key === "rp_pp_per_game") return statNum(row.rp_pp_season?.pp_per_game);
  if (key === "rp_saves") return statNum(row.rp_season_saves);
  if (key === "rp_holds") return statNum(row.rp_season_holds);
  if (key === "rp_opp_rpg") return statNum(row.rp_opp_runs_per_game);
  if (key === "sp_median_pp") return statNum(row.sp_pp_season?.median_pp);
  if (key === "sp_max_pp") return statNum(row.sp_pp_season?.max_pp);
  if (key === "sp_pp_per_game") return statNum(row.sp_pp_season?.pp_per_game);
  if (key === "sp_xera") {
    const s = row.savant_pitcher as Record<string, unknown> | undefined;
    return savantPctRank(s, "pct_xera");
  }
  if (key === "sp_k_percent") {
    const s = row.savant_pitcher as Record<string, unknown> | undefined;
    return savantPctRank(s, "pct_k_percent");
  }
  if (key === "sp_bb_percent") {
    const s = row.savant_pitcher as Record<string, unknown> | undefined;
    return savantPctRank(s, "pct_bb_percent");
  }
  if (key === "sp_brl_percent") {
    const s = row.savant_pitcher as Record<string, unknown> | undefined;
    return savantPctRank(s, "pct_brl_percent");
  }
  if (key === "rp_fresh") return rpFreshSortValue(row);
  if (key === "team_vegas_p_win") return statNum(row.team_vegas_p_win);
  if (key === "team_vegas_spread_abs") return statNum(row.team_vegas_spread_abs);
  const stats = row.savant_batter;
  if (!stats) return null;
  if (key === "xwoba") return statNum(stats.est_woba);
  if (key === "xba") return statNum(stats.est_ba);
  if (key === "xslg") return statNum(stats.est_slg);
  return null;
}

function compareSort(a: number | null, b: number | null, desc: boolean): number {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  const mul = desc ? -1 : 1;
  return (a - b) * mul;
}

function PoolStatValue({
  stats,
  valueKey,
  format,
}: {
  stats: Record<string, unknown> | null | undefined;
  valueKey: string;
  format: SavantFormat;
}) {
  if (!stats) {
    return <span className="roster-pool-muted">—</span>;
  }
  const text = formatSavantStat(stats[valueKey], format);
  if (text === "—") {
    return <span className="roster-pool-muted">—</span>;
  }
  return <span className="roster-pool-stat">{text}</span>;
}

function BatterSavantCells({ stats }: { stats: RosterSavantBatterStats | null | undefined }) {
  const s = stats as Record<string, unknown> | null | undefined;
  return (
    <>
      <td className="col-center col-statcast">
        <PoolStatValue stats={s} valueKey="est_woba" format="rate" />
      </td>
      <td className="col-center col-statcast">
        <PoolStatValue stats={s} valueKey="est_ba" format="rate" />
      </td>
      <td className="col-center col-statcast">
        <PoolStatValue stats={s} valueKey="est_slg" format="rate" />
      </td>
    </>
  );
}

function SpSavantCell({
  stats,
  valueKey,
  percentileKey,
  format,
}: {
  stats: RosterSavantPitcherStats | null | undefined;
  valueKey: keyof RosterSavantPitcherStats;
  percentileKey: keyof RosterSavantPitcherStats;
  format: SavantFormat;
}) {
  const s = stats as Record<string, unknown> | null | undefined;
  if (!s) {
    return <span className="roster-pool-muted">—</span>;
  }
  const text = formatSavantStat(s[valueKey], format);
  const pct = savantPctRank(s, String(percentileKey));
  const display = formatValueWithPct(text, pct);
  if (display === "—") {
    return <span className="roster-pool-muted">—</span>;
  }
  return (
    <span
      className="roster-pool-stat"
      style={percentileColorStyle(pct)}
      title={pct != null ? `${text} · ${pct}th percentile` : text}
    >
      {display}
    </span>
  );
}

function SpSeasonPpCells({ summary }: { summary: PpSeasonSummary | null | undefined }) {
  const items = [
    summary?.median_pp,
    summary?.max_pp,
    summary?.pp_per_game,
  ] as const;
  return (
    <>
      {items.map((val, i) => (
        <td key={i} className="col-center col-num">
          <span className="roster-pool-stat roster-pool-stat--pp">
            {formatSeasonStat(val)}
          </span>
        </td>
      ))}
    </>
  );
}

function SpProjectionCell({ value, title }: { value: number | null | undefined; title: string }) {
  if (value == null || !Number.isFinite(value)) {
    return (
      <td className="col-center">
        <span className="roster-pool-muted">—</span>
      </td>
    );
  }
  return (
    <td className="col-center">
      <span className="roster-pool-stat" title={title}>
        {Math.round(value)}
      </span>
    </td>
  );
}

function RpCountCell({
  value,
  title,
}: {
  value: number | null | undefined;
  title: string;
}) {
  return (
    <td className="col-center col-num">
      <span className="roster-pool-stat" title={title}>
        {formatSeasonCount(value)}
      </span>
    </td>
  );
}

function SpOppCell({ card }: { card: RosterBuilderCard }) {
  if (!card.has_game_today) {
    return (
      <td className="col-matchup">
        <span className="roster-pool-muted">Off</span>
      </td>
    );
  }
  const label = card.sp_opp_matchup;
  if (!label) {
    return (
      <td className="col-matchup">
        <span className="roster-pool-muted">TBD</span>
      </td>
    );
  }
  return (
    <td className="col-matchup">
      <div className="roster-sp-opp">
        <div className="roster-sp-opp-matchup">{label}</div>
        <div className="roster-sp-opp-stats">
          <RosterPctStat
            className="roster-sp-opp-stat"
            label="R/G"
            valueText={formatRunsPerGame(card.sp_opp_runs_per_game)}
            pct={card.sp_opp_rpg_percentile}
            title="Opponent runs per game (league percentile)"
          />
          <RosterPctStat
            className="roster-sp-opp-stat"
            label="OPS"
            valueText={formatOps(card.sp_opp_ops)}
            pct={card.sp_opp_ops_percentile}
            title="Opponent OPS (league percentile)"
          />
          <RosterPctStat
            className="roster-sp-opp-stat"
            label="HR/G"
            valueText={formatPerGameRate(card.sp_opp_hr)}
            pct={card.sp_opp_hr_percentile}
            title="Opponent home runs per game (league percentile)"
          />
          <RosterPctStat
            className="roster-sp-opp-stat"
            label="SO/G"
            valueText={formatPerGameRate(card.sp_opp_so)}
            pct={card.sp_opp_so_percentile}
            title="Opponent strikeouts per game (league percentile)"
          />
        </div>
      </div>
    </td>
  );
}

const OPP_SP_H2H_SPECS: {
  label: string;
  pctKey: keyof RosterOppSpH2hMatchup;
  rateKey: keyof RosterOppSpH2hMatchup;
  format: SavantFormat;
}[] = [
  { label: "xBA", pctKey: "pct_xba", rateKey: "rate_pct_xba", format: "rate" },
  { label: "Brl%", pctKey: "pct_brl_percent", rateKey: "rate_pct_brl_percent", format: "pct" },
  { label: "BB%", pctKey: "pct_bb_percent", rateKey: "rate_pct_bb_percent", format: "pct" },
  { label: "K%", pctKey: "pct_k_percent", rateKey: "rate_pct_k_percent", format: "pct" },
];

function OppSpCell({ card }: { card: RosterBuilderCard }) {
  if (!card.has_game_today) {
    return <span className="roster-pool-muted">Off</span>;
  }
  const name = card.opp_probable_sp_name;
  if (!name) {
    return <span className="roster-pool-muted">TBD</span>;
  }

  const hand = formatPitchHand(card.opp_probable_sp_hand);
  const h2h = card.opp_sp_h2h_matchup;

  return (
    <div className="roster-opp-sp">
      <div className="roster-opp-sp-name">
        <PlayerCardLink
          name={name}
          mlbamId={card.opp_probable_sp_mlbam_id}
          className="roster-opp-sp-label"
        />
        {hand ? (
          <span className="roster-opp-sp-hand" aria-label={`Throws ${hand}`}>
            {hand}
          </span>
        ) : null}
      </div>
      <div className="roster-opp-sp-stats">
        {OPP_SP_H2H_SPECS.map((spec) => (
          <OppSpH2hStat key={spec.label} h2h={h2h} {...spec} />
        ))}
      </div>
    </div>
  );
}

function OppSpH2hStat({
  h2h,
  label,
  pctKey,
  rateKey,
  format,
}: {
  h2h: RosterOppSpH2hMatchup | null | undefined;
  label: string;
  pctKey: keyof RosterOppSpH2hMatchup;
  rateKey: keyof RosterOppSpH2hMatchup;
  format: SavantFormat;
}) {
  const pctRaw = h2h?.[pctKey];
  const rateRaw = h2h?.[rateKey];
  const pct =
    pctRaw != null && Number.isFinite(Number(pctRaw)) ? Math.round(Number(pctRaw)) : null;
  const text =
    rateRaw != null && Number.isFinite(Number(rateRaw))
      ? formatH2hMatchupRate(Number(rateRaw), format)
      : "—";
  const title =
    pct != null
      ? `Matchup ${label}: ${text} · ${pct}th percentile (vs qualified hitter pool)`
      : h2h
        ? `Matchup ${label}: ${text}`
        : "H2H grid not built — run Savant sync";
  return (
    <RosterPctStat
      className="roster-opp-sp-stat"
      label={label}
      valueText={text}
      pct={pct}
      title={title}
    />
  );
}

function SortHeader({
  label,
  sortKey,
  activeKey,
  desc,
  onClick,
  thClassName,
}: {
  label: string;
  sortKey: SortKey;
  activeKey: SortKey;
  desc: boolean;
  onClick: (key: SortKey) => void;
  thClassName?: string;
}) {
  const active = sortKey === activeKey;
  return (
    <th className={thClassName ? `col-center col-sortable ${thClassName}` : "col-center col-sortable"}>
      <button type="button" className="roster-pool-sort-btn" onClick={() => onClick(sortKey)}>
        {label}
        {active ? (
          <span className="roster-pool-sort-indicator" aria-hidden>
            {desc ? " ↓" : " ↑"}
          </span>
        ) : null}
      </button>
    </th>
  );
}

function activeGameFilterLabel(
  matchupDate: string | null | undefined,
  slot: RosterSlot,
): string {
  if (isSpSlot(slot)) {
    if (!matchupDate) return "Active and scheduled to start today";
    return `Active and scheduled to start on ${matchupDate}`;
  }
  if (!matchupDate) return "Active with game today";
  return `Active with game on ${matchupDate}`;
}

function emptyPoolFilterMessage(
  matchupDate: string | null | undefined,
  slot: RosterSlot,
): string {
  if (isSpSlot(slot)) {
    return matchupDate
      ? `No active probable starters on ${matchupDate} for this slot.`
      : "No active probable starters today for this slot.";
  }
  return matchupDate
    ? `No active players with a game on ${matchupDate} for this slot.`
    : "No active players with a game today for this slot.";
}

export function RosterCardPoolTable({
  selectedSlot,
  cards,
  assignedCards,
  matchupDate,
  scoringSlateDate,
  onAssign,
}: RosterCardPoolTableProps) {
  const showHitterMatchups = isBatterSlot(selectedSlot);
  const showSpContext = isSpSlot(selectedSlot);
  const showRpContext = isRpSlot(selectedSlot);
  const activeGameLabel = activeGameFilterLabel(matchupDate, selectedSlot);
  const [nameQuery, setNameQuery] = useState("");
  const [activeWithGameToday, setActiveWithGameToday] = useState(true);
  const [sortKey, setSortKey] = useState<SortKey>(() => {
    if (isSpSlot(selectedSlot)) return loadSpPoolSort().key;
    if (isBatterSlot(selectedSlot)) return loadHitterPoolSort().key;
    if (isRpSlot(selectedSlot)) return loadRpPoolSort().key;
    return "pp_7d";
  });
  const [sortDesc, setSortDesc] = useState(() => {
    if (isSpSlot(selectedSlot)) return loadSpPoolSort().desc;
    if (isBatterSlot(selectedSlot)) return loadHitterPoolSort().desc;
    if (isRpSlot(selectedSlot)) return loadRpPoolSort().desc;
    return true;
  });

  useEffect(() => {
    setNameQuery("");
    if (showSpContext) {
      const saved = loadSpPoolSort();
      setSortKey(saved.key);
      setSortDesc(saved.desc);
      return;
    }
    if (showHitterMatchups) {
      const saved = loadHitterPoolSort();
      setSortKey(saved.key);
      setSortDesc(saved.desc);
      return;
    }
    if (showRpContext) {
      const saved = loadRpPoolSort();
      setSortKey(saved.key);
      setSortDesc(saved.desc);
      return;
    }
    setSortKey("pp_7d");
    setSortDesc(true);
  }, [selectedSlot, showHitterMatchups, showSpContext, showRpContext]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      const nextDesc = !sortDesc;
      setSortDesc(nextDesc);
      if (showSpContext && isSpPoolSortKey(key)) {
        saveSpPoolSort(key, nextDesc);
      } else if (showHitterMatchups && isHitterPoolSortKey(key)) {
        saveHitterPoolSort(key, nextDesc);
      } else if (showRpContext && isRpPoolSortKey(key)) {
        saveRpPoolSort(key, nextDesc);
      }
    } else {
      setSortKey(key);
      setSortDesc(true);
      if (showSpContext && isSpPoolSortKey(key)) {
        saveSpPoolSort(key, true);
      } else if (showHitterMatchups && isHitterPoolSortKey(key)) {
        saveHitterPoolSort(key, true);
      } else if (showRpContext && isRpPoolSortKey(key)) {
        saveRpPoolSort(key, true);
      }
    }
  };

  const displayed = useMemo(() => {
    const q = nameQuery.trim().toLowerCase();
    let rows = cards;
    if (activeWithGameToday) {
      rows = rows.filter((c) => isReadyForTodayPool(c, selectedSlot));
    }
    if (q) {
      rows = rows.filter((c) => (c.player_name ?? "").toLowerCase().includes(q));
    }
    return [...rows].sort((a, b) => {
      let cmp = 0;
      if (sortKey === "rp_opp_matchup") {
        cmp = formatRpOppMatchup(a.rp_opp_matchup).localeCompare(
          formatRpOppMatchup(b.rp_opp_matchup),
        );
        if (sortDesc) cmp = -cmp;
      } else {
        cmp = compareSort(
          sortValue(a, sortKey, selectedSlot, scoringSlateDate),
          sortValue(b, sortKey, selectedSlot, scoringSlateDate),
          sortDesc,
        );
      }
      if (cmp !== 0) return cmp;
      return (a.player_name ?? "").localeCompare(b.player_name ?? "");
    });
  }, [cards, nameQuery, activeWithGameToday, sortKey, sortDesc, selectedSlot, scoringSlateDate]);

  if (cards.length === 0) {
    return (
      <p className="empty-note">
        No eligible cards available (all may be assigned or none match this position).
      </p>
    );
  }

  return (
    <>
      <div className="roster-pool-filters">
        <label className="roster-pool-search">
          <span className="roster-pool-search-label">Search</span>
          <input
            type="search"
            placeholder="Filter by player name…"
            value={nameQuery}
            onChange={(e) => setNameQuery(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label className="roster-pool-checkbox">
          <input
            type="checkbox"
            checked={activeWithGameToday}
            onChange={(e) => setActiveWithGameToday(e.target.checked)}
          />
          <span>{activeGameLabel}</span>
        </label>
        <span className="roster-pool-filter-count">
          {displayed.length} of {cards.length} filtered cards
        </span>
      </div>
      {displayed.length === 0 ? (
        <p className="empty-note">
          {activeWithGameToday && !nameQuery.trim()
            ? emptyPoolFilterMessage(matchupDate, selectedSlot)
            : "No players match your filters."}
        </p>
      ) : (
        <div className="table-wrap team-roster-table-wrap roster-pool-table-wrap">
          <table
            className={`data-table roster-table roster-pool-table team-roster-table${showSpContext ? " roster-pool-table--sp" : ""}${showHitterMatchups ? " roster-pool-table--hitter" : ""}${showRpContext ? " roster-pool-table--rp" : ""}`}
          >
            <thead>
              <tr>
                <th className="col-slot" />
                <th className="col-player">Player</th>
                <th className="col-center">{showHitterMatchups ? "MLB" : "Team"}</th>
                {showHitterMatchups ? (
                  <th className="col-center col-bats">Bats</th>
                ) : null}
                <th className="col-center col-ovr">OVR</th>
                {showSpContext ? (
                  <>
                    <SortHeader
                      label="MED PP"
                      sortKey="sp_median_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="MAX PP"
                      sortKey="sp_max_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="PP/G"
                      sortKey="sp_pp_per_game"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="BATX"
                      sortKey="thebatx_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="RW"
                      sortKey="rotowire_pp_sp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="Odds"
                      sortKey="odds_pp_sp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="xERA"
                      sortKey="sp_xera"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="K%"
                      sortKey="sp_k_percent"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="BB%"
                      sortKey="sp_bb_percent"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="Brl%"
                      sortKey="sp_brl_percent"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <th className="col-matchup">Opp</th>
                  </>
                ) : showHitterMatchups ? (
                  <>
                    <SortHeader
                      label="MED PP"
                      sortKey="bat_median_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="MAX PP"
                      sortKey="bat_max_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="PP/G"
                      sortKey="bat_pp_per_game"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="BATX"
                      sortKey="thebatx_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="RW"
                      sortKey="rotowire_pp_bat"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="Odds"
                      sortKey="odds_pp_bat"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                  </>
                ) : showRpContext ? (
                  <>
                    <SortHeader
                      label="MED PP"
                      sortKey="rp_median_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="MAX PP"
                      sortKey="rp_max_pp"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="PP/G"
                      sortKey="rp_pp_per_game"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="SV"
                      sortKey="rp_saves"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="HLD"
                      sortKey="rp_holds"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                  </>
                ) : null}
                {showRpContext ? (
                  <>
                    <SortHeader
                      label="Fresh"
                      sortKey="rp_fresh"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="P(Win)"
                      sortKey="team_vegas_p_win"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="Spread"
                      sortKey="team_vegas_spread_abs"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <th className="col-center col-num" title="Game over/under (Vegas)">
                      O/U
                    </th>
                    <SortHeader
                      label="Opp"
                      sortKey="rp_opp_matchup"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                      thClassName="col-rp-opp"
                    />
                    <SortHeader
                      label="Opp R/G"
                      sortKey="rp_opp_rpg"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                  </>
                ) : null}
                {showHitterMatchups ? (
                  <>
                    <SortHeader
                      label="xwOBA"
                      sortKey="xwoba"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="xBA"
                      sortKey="xba"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <SortHeader
                      label="xSLG"
                      sortKey="xslg"
                      activeKey={sortKey}
                      desc={sortDesc}
                      onClick={toggleSort}
                    />
                    <th className="col-matchup">Opp SP</th>
                  </>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {displayed.map((c) => {
                const canSlot = wouldRosterAcceptCard(assignedCards, c);
                return (
                  <tr key={c.card_id}>
                    <td className="col-slot roster-pool-action">
                      <button
                        type="button"
                        className="btn-primary btn-sm"
                        onClick={() => onAssign(c.card_id)}
                        disabled={!canSlot}
                        title={
                          canSlot
                            ? undefined
                            : "No premium tier slot available (substitution caps full)"
                        }
                      >
                        Slot
                      </button>
                    </td>
                    <td className="col-player">
                      <PlayerCardLink
                        name={c.player_name ?? "—"}
                        cardId={c.card_id}
                        mlbamId={c.mlbam_id}
                        className="roster-pool-name"
                      />
                      {c.is_two_way ? (
                        <span className="badge badge-40" title="Two-way">
                          2W
                        </span>
                      ) : null}
                    </td>
                    <td className="col-center">{c.mlb_team_abbr ?? "—"}</td>
                    {showHitterMatchups ? (
                      <td className="col-center col-bats">{formatBatSide(c.bat_side)}</td>
                    ) : null}
                    <td className="col-center col-ovr">
                      <CardHomePlateBadge tier={c.tier} value={c.card_value} size="sm" />
                    </td>
                    {showSpContext ? (
                      <>
                        <SpSeasonPpCells summary={c.sp_pp_season} />
                        <SpProjectionCell
                          value={c.thebatx_sp_pp}
                          title={
                            c.thebatx_sp_k10_bonus_pp != null
                              ? `THE BAT X SP E[PP] · K10+ ≈ ${c.thebatx_sp_k10_bonus_pp.toFixed(1)}`
                              : "THE BAT X SP E[PP]"
                          }
                        />
                        <SpProjectionCell
                          value={c.rotowire_pp_sp}
                          title="RotoWire projected SP PP"
                        />
                        <SpProjectionCell
                          value={c.odds_pp_sp}
                          title="Odds API projected SP PP"
                        />
                        <td className="col-center col-statcast">
                          <SpSavantCell
                            stats={c.savant_pitcher}
                            valueKey="xera"
                            percentileKey="pct_xera"
                            format="era"
                          />
                        </td>
                        <td className="col-center col-statcast">
                          <SpSavantCell
                            stats={c.savant_pitcher}
                            valueKey="k_percent"
                            percentileKey="pct_k_percent"
                            format="pct"
                          />
                        </td>
                        <td className="col-center col-statcast">
                          <SpSavantCell
                            stats={c.savant_pitcher}
                            valueKey="bb_percent"
                            percentileKey="pct_bb_percent"
                            format="pct"
                          />
                        </td>
                        <td className="col-center col-statcast">
                          <SpSavantCell
                            stats={c.savant_pitcher}
                            valueKey="brl_percent"
                            percentileKey="pct_brl_percent"
                            format="pct"
                          />
                        </td>
                        <SpOppCell card={c} />
                      </>
                    ) : showHitterMatchups ? (
                      <>
                        <SpSeasonPpCells summary={c.batter_pp_season} />
                        <SpProjectionCell
                          value={c.thebatx_pp}
                          title={
                            c.thebatx_hits_bonus_pp != null
                              ? `THE BAT X E[PP] · 4+ H bonus ≈ ${c.thebatx_hits_bonus_pp.toFixed(1)} (truncated to ≤5 AB)${
                                  c.thebatx_in_lineup ? " · IPL" : ""
                                }${c.thebatx_fpts != null ? ` · BAT FPTS ${c.thebatx_fpts}` : ""}`
                              : "THE BAT X E[PP]"
                          }
                        />
                        <SpProjectionCell
                          value={c.rotowire_pp_bat}
                          title="RotoWire projected batter PP"
                        />
                        <SpProjectionCell
                          value={c.odds_pp_bat}
                          title="Odds API projected batter PP"
                        />
                      </>
                    ) : showRpContext ? (
                      <>
                        <SpSeasonPpCells summary={c.rp_pp_season} />
                        <RpCountCell
                          value={c.rp_season_saves}
                          title="Season saves"
                        />
                        <RpCountCell
                          value={c.rp_season_holds}
                          title="Season holds"
                        />
                      </>
                    ) : null}
                    {showRpContext ? (
                      <>
                        <td className="col-center">
                          {c.rp_back_to_back ? (
                            <span className="roster-rp-flag roster-rp-flag--b2b" title="Pitched yesterday and 2 days ago">
                              B2B
                            </span>
                          ) : c.rp_pitched_yesterday ? (
                            <span
                              className="roster-rp-flag roster-rp-flag--warn"
                              title="Pitched yesterday only"
                            >
                              1d
                            </span>
                          ) : (
                            <span className="roster-rp-flag roster-rp-flag--fresh" title="No back-to-back workload">
                              ✓
                            </span>
                          )}
                        </td>
                        <td className="col-center">
                          <span
                            className="roster-pool-stat"
                            title={
                              c.team_vegas_p_win != null
                                ? `Team win prob (Vegas ML) · O/U ${c.team_vegas_total ?? "—"}`
                                : undefined
                            }
                          >
                            {formatVegasWinPct(c.team_vegas_p_win)}
                          </span>
                        </td>
                        <td className="col-center">
                          <span
                            className="roster-pool-stat"
                            title={
                              c.team_vegas_spread != null
                                ? `Run line (${c.team_vegas_spread < 0 ? "favored" : "dog"})`
                                : undefined
                            }
                          >
                            {formatVegasSpread(c.team_vegas_spread)}
                          </span>
                        </td>
                        <td className="col-center col-num">
                          <span className="roster-pool-stat">
                            {c.team_vegas_total != null ? c.team_vegas_total.toFixed(1) : "—"}
                          </span>
                        </td>
                        <td className="col-center col-rp-opp">
                          {!c.has_game_today ? (
                            <span className="roster-pool-muted">Off</span>
                          ) : (
                            <span className="roster-pool-stat" title={c.rp_opp_matchup ?? undefined}>
                              {formatRpOppMatchup(c.rp_opp_matchup)}
                            </span>
                          )}
                        </td>
                        <td className="col-center col-num">
                          {!c.has_game_today ? (
                            <span className="roster-pool-muted">Off</span>
                          ) : (
                            <RosterPctStat
                              className="roster-pool-stat"
                              label=""
                              valueText={formatRunsPerGame(c.rp_opp_runs_per_game)}
                              pct={c.rp_opp_rpg_percentile}
                              title="Opponent runs per game (league percentile)"
                            />
                          )}
                        </td>
                      </>
                    ) : null}
                    {showHitterMatchups ? (
                      <>
                        <BatterSavantCells stats={c.savant_batter} />
                        <td className="col-matchup">
                          <OppSpCell card={c} />
                        </td>
                      </>
                    ) : null}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
