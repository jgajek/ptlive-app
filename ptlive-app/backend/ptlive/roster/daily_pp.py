"""Daily PP breakdown for roster builder (per-game scoring, summed for display)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ptlive.roster.game_status import is_game_in_progress
from ptlive.roster.rules import ALL_SLOTS, eligible_for_slot
from ptlive.roster.scoring import (
    accumulate_daily_lines,
    accumulate_daily_stat_counts,
    count_daily_batters_faced,
    count_daily_pitches_thrown,
    count_daily_plate_appearances,
    merge_overall_stat_counts,
    score_pitcher_game,
)

TZ = ZoneInfo("America/New_York")

BATTER_COLUMNS: tuple[dict[str, str], ...] = (
    {"key": "1b", "label": "1B"},
    {"key": "2b", "label": "2B"},
    {"key": "3b", "label": "3B"},
    {"key": "hr", "label": "HR"},
    {"key": "bb", "label": "BB"},
    {"key": "hbp", "label": "HBP"},
    {"key": "r", "label": "R"},
    {"key": "rbi", "label": "RBI"},
    {"key": "sb", "label": "SB"},
    {"key": "cs", "label": "CS"},
    {"key": "hits_bonus_4plus", "label": "H4+"},
    {"key": "hr_bonus_3plus", "label": "3+ HR"},
)

SP_COLUMNS: tuple[dict[str, str], ...] = (
    {"key": "w", "label": "W"},
    {"key": "cg", "label": "CG"},
    {"key": "sho", "label": "SHO"},
    {"key": "ip", "label": "IP"},
    {"key": "k", "label": "K"},
    {"key": "k_bonus_10plus", "label": "K10+"},
    {"key": "qs", "label": "QS"},
    {"key": "er", "label": "ER"},
    {"key": "bb", "label": "BB"},
    {"key": "hbp", "label": "HBP"},
)

RP_COMBINED_COLUMNS: tuple[dict[str, str], ...] = (
    {"key": "w", "label": "W"},
    {"key": "cg", "label": "CG"},
    {"key": "sho", "label": "SHO"},
    {"key": "sv", "label": "SV"},
    {"key": "hld", "label": "HLD"},
    {"key": "ip", "label": "IP"},
    {"key": "k", "label": "K"},
    {"key": "k_bonus_10plus", "label": "K10+"},
    {"key": "qs", "label": "QS"},
    {"key": "er", "label": "ER"},
    {"key": "bs", "label": "BS"},
    {"key": "bb", "label": "BB"},
    {"key": "hbp", "label": "HBP"},
)


def today_et() -> date:
    return datetime.now(TZ).date()


# Leaderboard and Odds API props keep the prior slate until this hour (ET).
SCORING_DAY_ROLLOVER_HOUR_ET = 8
LEADERBOARD_ROLLOVER_HOUR_ET = SCORING_DAY_ROLLOVER_HOUR_ET  # backwards compat


def scoring_day_et(*, now: datetime | None = None) -> date:
    """
    Active scoring / props slate date in US/Eastern.

    Before 8:00 AM ET, returns yesterday's calendar date so late games and their
    prop lines still belong to the previous day's slate.
    """
    dt = now if now is not None else datetime.now(TZ)
    if dt.hour < SCORING_DAY_ROLLOVER_HOUR_ET:
        return dt.date() - timedelta(days=1)
    return dt.date()


def leaderboard_day_et(*, now: datetime | None = None) -> date:
    return scoring_day_et(now=now)


def boxscore_live_window_et(*, now: datetime | None = None) -> tuple[date, date]:
    """
    Inclusive date range for live boxscore refresh.

    From the active scoring day through the current ET calendar day so that,
    before the 8 AM rollover, yesterday's games keep receiving line updates.
    """
    dt = now if now is not None else datetime.now(TZ)
    calendar = dt.date()
    scoring = scoring_day_et(now=dt)
    return scoring, calendar


def scoring_mode_for_slot(slot: str) -> str:
    if slot in ("SP1", "SP2"):
        return "sp"
    if slot in ("RP1", "RP2"):
        return "rp_combined"
    return "batter"


def columns_for_mode(mode: str) -> list[dict[str, str]]:
    if mode == "sp":
        return list(SP_COLUMNS)
    if mode == "rp_combined":
        return list(RP_COMBINED_COLUMNS)
    return list(BATTER_COLUMNS)


def scoring_mode_for_pp_detail(slot: str | None) -> str | None:
    """
    Scoring mode for a single-card PP breakdown.

    ``None`` / ``overall`` uses batting + pitching (leaderboard top overall).
    Leaderboard keys ``SP`` / ``RP`` map to pitcher modes; field slots use batter.
    """
    if slot is None or slot.strip().upper() in ("", "OVERALL"):
        return None
    key = slot.strip().upper()
    if key == "SP":
        return "sp"
    if key == "RP":
        return "rp_combined"
    if key in ("BATTER", "HITTER", "HITTING"):
        return "batter"
    if key in ALL_SLOTS:
        return scoring_mode_for_slot(key)
    return "batter"


def _merge_pitching_breakdown(
    breakdown: dict[str, float],
    line_pairs: list[tuple[dict | None, dict | None]],
) -> list[dict[str, str]]:
    """Add pitcher stat columns that have non-zero points in any line."""
    extra_cols: list[dict[str, str]] = []
    seen: set[str] = set()
    for _bat, pit in line_pairs:
        scored = score_pitcher_game(pit) if pit else None
        if not scored:
            continue
        for k, v in scored.breakdown.items():
            breakdown[k] = breakdown.get(k, 0.0) + float(v)
        role = scored.role
        for col in SP_COLUMNS if role == "SP" else RP_COMBINED_COLUMNS:
            if col["key"] not in seen:
                seen.add(col["key"])
                extra_cols.append(col)
    return extra_cols


def build_card_pp_detail(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
    *,
    slot: str | None = None,
) -> dict[str, Any] | None:
    """One player's daily PP breakdown for tooltips (matches leaderboard PP rules)."""
    mlbam = card.get("mlbam_id")
    if mlbam is None:
        return None

    raw_lines = lines_by_mlbam.get(int(mlbam), [])
    line_pairs: list[tuple[dict | None, dict | None]] = []
    live = False
    live_game_line: str | None = None
    for bat, pit, state, line in raw_lines:
        if bat or pit:
            line_pairs.append((bat, pit))
        if is_game_in_progress(state):
            live = True
            if live_game_line is None and line:
                live_game_line = line

    mode = scoring_mode_for_pp_detail(slot)
    pitches_thrown: int | None = None

    if mode is None:
        _bat_total, bat_bd, bat_games, _ = accumulate_daily_lines(
            line_pairs, mode="batter"
        )
        breakdown = dict(bat_bd)
        columns = list(BATTER_COLUMNS)
        columns.extend(_merge_pitching_breakdown(breakdown, line_pairs))
        total = card_pp_overall_today(card, lines_by_mlbam)
        pa = count_daily_plate_appearances(line_pairs, mode="batter")
        bf = count_daily_batters_faced(line_pairs)
        pos = str(card.get("position_code") or "").strip()
        pitcher_primary = pos == "1" and not bool(card.get("is_two_way"))
        if pitcher_primary or (bf > 0 and pa == 0):
            scoring_mode = "overall_pitcher"
            plate_appearances = bf
            _, _, games, _ = accumulate_daily_lines(line_pairs, mode="rp_combined")
            stat_counts = accumulate_daily_stat_counts(line_pairs, mode="rp_combined")
            pitches_thrown = count_daily_pitches_thrown(line_pairs) or None
        else:
            scoring_mode = "overall"
            plate_appearances = pa
            games = bat_games
            bat_counts = accumulate_daily_stat_counts(line_pairs, mode="batter")
            pit_counts = accumulate_daily_stat_counts(line_pairs, mode="rp_combined")
            stat_counts = merge_overall_stat_counts(bat_counts, pit_counts)
            if pit_counts:
                pitches_thrown = count_daily_pitches_thrown(line_pairs) or None
    else:
        total, breakdown, games, _ = accumulate_daily_lines(line_pairs, mode=mode)
        breakdown = dict(breakdown)
        columns = columns_for_mode(mode)
        scoring_mode = mode
        plate_appearances = count_daily_plate_appearances(line_pairs, mode=mode)
        stat_counts = accumulate_daily_stat_counts(line_pairs, mode=mode)
        if mode in ("sp", "rp_combined"):
            pitches_thrown = count_daily_pitches_thrown(line_pairs) or None

    return {
        "player_name": card.get("player_name"),
        "pp_total": round(float(total), 2),
        "breakdown": _round_breakdown(breakdown),
        "stat_counts": stat_counts,
        "games": games,
        "plate_appearances": plate_appearances,
        "pitches_thrown": pitches_thrown,
        "has_live_game": live,
        "live_game_line": live_game_line,
        "columns": columns,
        "scoring_mode": scoring_mode,
    }


def _round_breakdown(b: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 2) for k, v in b.items()}


def build_daily_pp_rows(
    cards: list[dict[str, Any]],
    *,
    slot: str,
    game_date: date,
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> list[dict[str, Any]]:
    mode = scoring_mode_for_slot(slot)
    rows: list[dict[str, Any]] = []

    for card in cards:
        if not eligible_for_slot(
            position_code=str(card.get("position_code") or ""),
            pitcher_subtype=card.get("pitcher_subtype"),
            slot=slot,
            is_two_way=bool(card.get("is_two_way")),
            brefid=card.get("brefid"),
        ):
            continue

        mlbam = card.get("mlbam_id")
        raw_lines = lines_by_mlbam.get(int(mlbam)) if mlbam is not None else None
        line_pairs: list[tuple[dict | None, dict | None]] = []
        live = False
        if raw_lines:
            for bat, pit, state, _line in raw_lines:
                line_pairs.append((bat, pit))
                if is_game_in_progress(state):
                    live = True

        total, breakdown, games, _ = accumulate_daily_lines(line_pairs, mode=mode)

        rows.append(
            {
                "card_id": card["card_id"],
                "player_name": card.get("player_name"),
                "franchise": card.get("franchise"),
                "tier": card.get("tier"),
                "card_value": card.get("card_value"),
                "position_label": card.get("position_label"),
                "pitcher_subtype": card.get("pitcher_subtype"),
                "is_two_way": card.get("is_two_way"),
                "mlbam_id": mlbam,
                "pp_total": round(total, 2),
                "breakdown": _round_breakdown(breakdown),
                "games": games,
                "has_live_game": live,
            }
        )

    rows.sort(key=lambda r: (-float(r["pp_total"]), (r.get("player_name") or "")))
    return rows


def card_line_pairs(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> list[tuple[dict | None, dict | None]]:
    mlbam = card.get("mlbam_id")
    if mlbam is None:
        return []
    raw = lines_by_mlbam.get(int(mlbam), [])
    return [(b, p) for b, p, *_ in raw]


def card_pp_today(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
    *,
    mode: str,
) -> float:
    pairs = card_line_pairs(card, lines_by_mlbam)
    total, _, _, _ = accumulate_daily_lines(pairs, mode=mode)
    return round(total, 2)


def pitcher_roles_today(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> list[str]:
    """SP/RP per pitching line today (``gamesStarted`` >= 1 → SP)."""
    roles: list[str] = []
    for _bat, pit in card_line_pairs(card, lines_by_mlbam):
        if not pit:
            continue
        scored = score_pitcher_game(pit)
        if scored is not None:
            roles.append(scored.role)
    return roles


def card_pitcher_role_label_today(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> str | None:
    roles = pitcher_roles_today(card, lines_by_mlbam)
    if not roles:
        return None
    return "SP" if any(r == "SP" for r in roles) else "RP"


def overall_leaderboard_position_label(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> str | None:
    """Pitcher cards show SP/RP from today's boxscores; others use card position."""
    pos = str(card.get("position_code") or "").strip()
    if pos == "1":
        role = card_pitcher_role_label_today(card, lines_by_mlbam)
        if role:
            return role
    label = card.get("position_label")
    return str(label).strip() if label else None


def card_pp_overall_today(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> float:
    """Batting PP plus pitching PP using SP/RP rules per game line."""
    pairs = card_line_pairs(card, lines_by_mlbam)
    bat, _, _, _ = accumulate_daily_lines(pairs, mode="batter")
    pitch_total = 0.0
    for _bat, pit in pairs:
        if not pit:
            continue
        scored = score_pitcher_game(pit)
        if scored is not None:
            pitch_total += scored.points
    return round(bat + pitch_total, 2)


def card_overall_breakdown_today(
    card: dict[str, Any],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> dict[str, float]:
    """Merged batting + pitching breakdown for overall (top-15) scoring."""
    pairs = card_line_pairs(card, lines_by_mlbam)
    _total, bat_bd, _, _ = accumulate_daily_lines(pairs, mode="batter")
    breakdown = dict(bat_bd)
    _merge_pitching_breakdown(breakdown, pairs)
    return breakdown


PP_ACHIEVEMENT_BADGES: tuple[tuple[str, str, str, str], ...] = (
    ("diamond", "hr_bonus_3plus", "HR3+", "3+ home runs"),
    ("diamond", "sho", "SHO", "Shutout"),
    ("gold", "k_bonus_10plus", "K10+", "10+ strikeouts"),
    ("gold", "cg", "CG", "Complete game"),
    ("silver", "w", "W", "Win"),
    ("silver", "hld", "HLD", "Hold"),
    ("silver", "sv", "SV", "Save"),
    ("silver", "hits_bonus_4plus", "4H+", "4+ hits"),
)


def achievement_badges_from_breakdown(
    breakdown: dict[str, float],
) -> list[dict[str, str]]:
    """Milestone badges earned today (diamond → gold → silver order)."""
    out: list[dict[str, str]] = []
    for tier, key, label, title in PP_ACHIEVEMENT_BADGES:
        if float(breakdown.get(key, 0.0)) > 0:
            out.append({"tier": tier, "label": label, "title": title})
    return out


def competition_rank(pp: float, all_pp: list[float]) -> int:
    """1-based rank; higher PP is better."""
    return 1 + sum(1 for x in all_pp if x > pp)


def roster_daily_total(
    assignments: dict[str, int],
    cards_by_id: dict[int, dict[str, Any]],
    lines_by_mlbam: dict[
        int,
        list[tuple[dict | None, dict | None, str | None, str | None]],
    ],
) -> float:
    total = 0.0
    for slot, card_id in assignments.items():
        if slot not in ALL_SLOTS:
            continue
        card = cards_by_id.get(card_id)
        if not card:
            continue
        mlbam = card.get("mlbam_id")
        if mlbam is None:
            continue
        mode = scoring_mode_for_slot(slot)
        raw = lines_by_mlbam.get(int(mlbam), [])
        pairs = [(b, p) for b, p, _ in raw]
        day_pp, _, _, _ = accumulate_daily_lines(pairs, mode=mode)
        total += day_pp
    return round(total, 2)
