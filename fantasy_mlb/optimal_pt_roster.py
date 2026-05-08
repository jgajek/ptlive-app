"""
Greedy optimal roster under PT Live tier caps using Rotowire × Live projection PP.

Slots: C, 1B, …, RF, DH, UTIL1, UTIL2, SP1, SP2, RP1, RP2.
SP/RP slots use SP vs RP scoring rules respectively; batter slots use batting PP.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from fantasy_mlb.rotowire_live_projections import (
    OOTP_LIVE_EXPORT_RP_ROLE_CODES,
    OOTP_LIVE_EXPORT_SP_ROLE_CODES,
    pitch_row_from_joined_csv,
    projected_pitcher_pp,
)

SLOTS: tuple[str, ...] = (
    "C",
    "1B",
    "2B",
    "3B",
    "SS",
    "LF",
    "CF",
    "RF",
    "DH",
    "UTIL1",
    "UTIL2",
    "SP1",
    "SP2",
    "RP1",
    "RP2",
)

SLOT_POS_CODE: dict[str, str] = {
    "C": "2",
    "1B": "3",
    "2B": "4",
    "3B": "5",
    "SS": "6",
    "LF": "7",
    "CF": "8",
    "RF": "9",
}

CAP_PERFECT = 2
CAP_DIAMOND = 3
CAP_GOLD = 4


def tier_name(rating: int) -> str:
    if rating >= 100:
        return "perfect"
    if rating >= 90:
        return "diamond"
    if rating >= 80:
        return "gold"
    if rating >= 70:
        return "silver"
    if rating >= 60:
        return "bronze"
    return "iron"


def tier_counts(roster: dict[str, "Player | None"]) -> tuple[int, int, int]:
    """Counts (perfect, diamond, gold) on roster."""
    per = dia = gol = 0
    for p in roster.values():
        if p is None:
            continue
        r = p.rating
        if r >= 100:
            per += 1
        elif r >= 90:
            dia += 1
        elif r >= 80:
            gol += 1
    return per, dia, gol


def roster_valid(roster: dict[str, "Player | None"]) -> bool:
    per, dia, gol = tier_counts(roster)
    return per <= CAP_PERFECT and dia <= CAP_DIAMOND and gol <= CAP_GOLD


@dataclass(frozen=True)
class Player:
    pid: str
    row: dict[str, str]
    rating: int
    live_position: str
    pitcher_role: str
    pp_bat: float
    pp_sp: float
    pp_rp: float

    @property
    def name(self) -> str:
        return (self.row.get("player_name") or "").strip()


def _pid(row: dict[str, str]) -> str:
    b = (row.get("brefid") or "").strip()
    if b:
        return b
    return f"{row.get('player_name', '')}|{row.get('otp_franchise', '')}"


def _rating(row: dict[str, str]) -> int:
    try:
        return int(float(row.get("live_rating") or 0))
    except ValueError:
        return 0


def pp_for_slot(p: Player, slot: str) -> float:
    if slot in ("SP1", "SP2"):
        return p.pp_sp
    if slot in ("RP1", "RP2"):
        return p.pp_rp
    return p.pp_bat


def eligible_for_slot(p: Player, slot: str) -> bool:
    pos = p.live_position
    pr = (p.pitcher_role or "").strip().upper()
    if slot in ("DH", "UTIL1", "UTIL2"):
        return pos != "1"
    if slot in ("SP1", "SP2"):
        return pos == "1" and pr in OOTP_LIVE_EXPORT_SP_ROLE_CODES
    if slot in ("RP1", "RP2"):
        return pos == "1" and pr in OOTP_LIVE_EXPORT_RP_ROLE_CODES
    return pos == SLOT_POS_CODE.get(slot, "")


def load_players(rows: Iterable[dict[str, str]]) -> list[Player]:
    out: list[Player] = []
    for r in rows:
        if (r.get("live_match") or "").strip().lower() != "yes":
            continue
        row = dict(r)
        live_pos = (row.get("live_position") or "").strip()
        pr = (row.get("live_pitcher_role") or "").strip()
        pp_bat = float(row.get("proj_pp_batting") or 0)
        pp_sp = pp_rp = 0.0
        if live_pos == "1":
            pit = pitch_row_from_joined_csv(row)
            pp_sp, _ = projected_pitcher_pp(pit, is_sp=True)
            pp_rp, _ = projected_pitcher_pp(pit, is_sp=False)
        out.append(
            Player(
                pid=_pid(row),
                row=row,
                rating=_rating(row),
                live_position=live_pos,
                pitcher_role=pr,
                pp_bat=pp_bat,
                pp_sp=pp_sp,
                pp_rp=pp_rp,
            )
        )
    return out


def _fill_empty_slots(roster: dict[str, Player | None], players: list[Player]) -> None:
    used = {p.pid for p in roster.values() if p is not None}
    for slot in SLOTS:
        if roster[slot] is not None:
            continue
        cands = [p for p in players if eligible_for_slot(p, slot) and p.pid not in used]
        cands.sort(key=lambda p: -pp_for_slot(p, slot))
        for pick in cands:
            trial = dict(roster)
            trial[slot] = pick
            if roster_valid(trial):
                roster[slot] = pick
                used.add(pick.pid)
                break


def _initial_roster(players: list[Player]) -> dict[str, Player | None]:
    """Fill each slot with the best sub-gold (<80) eligible player; unique IDs."""
    roster: dict[str, Player | None] = {s: None for s in SLOTS}
    used: set[str] = set()

    def subgold(p: Player) -> bool:
        return p.rating < 80

    def n_subgold(s: str) -> int:
        return sum(1 for p in players if subgold(p) and eligible_for_slot(p, s))

    slot_order = sorted(SLOTS, key=lambda s: (n_subgold(s), s))

    for slot in slot_order:
        cands = [p for p in players if subgold(p) and eligible_for_slot(p, slot) and p.pid not in used]
        cands.sort(key=lambda p: -pp_for_slot(p, slot))
        if not cands:
            cands = [p for p in players if eligible_for_slot(p, slot) and p.pid not in used]
            cands.sort(key=lambda p: -pp_for_slot(p, slot))
        if not cands:
            continue
        pick = cands[0]
        roster[slot] = pick
        used.add(pick.pid)
    return roster


def _total_pp(roster: dict[str, Player | None]) -> float:
    t = 0.0
    for slot, p in roster.items():
        if p is None:
            continue
        t += pp_for_slot(p, slot)
    return t


def roster_total_pp(roster: dict[str, Player | None]) -> float:
    """Sum of projected PP across filled slots (same as ``__TOTAL__`` row in roster CSV)."""
    return _total_pp(roster)


def _best_single_upgrade(
    roster: dict[str, Player | None],
    players: list[Player],
    tier_ok: Callable[[int], bool],
) -> tuple[str, Player] | None:
    """Best positive PP swap for one slot using a new player satisfying tier_ok."""
    used = {p.pid for p in roster.values() if p is not None}
    best_gain = 0.0
    best_move: tuple[str, Player] | None = None

    for slot in SLOTS:
        cur = roster[slot]
        if cur is None:
            continue
        cur_pp = pp_for_slot(cur, slot)
        for newp in players:
            if not tier_ok(newp.rating):
                continue
            if not eligible_for_slot(newp, slot):
                continue
            if newp.pid == cur.pid:
                continue
            if newp.pid in used:
                continue
            gain = pp_for_slot(newp, slot) - cur_pp
            if gain <= 0:
                continue
            trial = dict(roster)
            trial[slot] = newp
            if not roster_valid(trial):
                continue
            if gain > best_gain:
                best_gain = gain
                best_move = (slot, newp)

    return best_move if best_gain > 0 else None


def _run_upgrade_phase(
    roster: dict[str, Player | None],
    players: list[Player],
    tier_ok: Callable[[int], bool],
    max_moves: int,
) -> None:
    for _ in range(max_moves):
        move = _best_single_upgrade(roster, players, tier_ok)
        if move is None:
            break
        slot, newp = move
        roster[slot] = newp


def build_optimal_roster(players: list[Player]) -> dict[str, Player | None]:
    roster = _initial_roster(players)
    _fill_empty_slots(roster, players)
    gold_ok = lambda r: 80 <= r < 90
    dia_ok = lambda r: 90 <= r < 100
    perf_ok = lambda r: r >= 100

    while True:
        before = _total_pp(roster)
        _run_upgrade_phase(roster, players, gold_ok, CAP_GOLD)
        _run_upgrade_phase(roster, players, dia_ok, CAP_DIAMOND)
        _run_upgrade_phase(roster, players, perf_ok, CAP_PERFECT)
        after = _total_pp(roster)
        if after <= before:
            break
    return roster


def write_roster_csv(path: Path, roster: dict[str, Player | None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "slot",
        "player_name",
        "brefid",
        "otp_franchise",
        "live_rating",
        "tier",
        "proj_pp_slot",
        "live_position",
        "rw_team",
        "rw_opp",
    ]
    total = 0.0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for slot in SLOTS:
            p = roster.get(slot)
            if p is None:
                w.writerow(
                    {
                        "slot": slot,
                        "player_name": "",
                        "brefid": "",
                        "otp_franchise": "",
                        "live_rating": "",
                        "tier": "",
                        "proj_pp_slot": "",
                        "live_position": "",
                        "rw_team": "",
                        "rw_opp": "",
                    }
                )
                continue
            pp = pp_for_slot(p, slot)
            total += pp
            w.writerow(
                {
                    "slot": slot,
                    "player_name": p.name,
                    "brefid": (p.row.get("brefid") or "").strip(),
                    "otp_franchise": (p.row.get("otp_franchise") or "").strip(),
                    "live_rating": p.rating,
                    "tier": tier_name(p.rating),
                    "proj_pp_slot": round(pp, 4),
                    "live_position": p.live_position,
                    "rw_team": (p.row.get("rw_team") or "").strip(),
                    "rw_opp": (p.row.get("rw_opp") or "").strip(),
                }
            )
        w.writerow(
            {
                "slot": "__TOTAL__",
                "player_name": "",
                "brefid": "",
                "otp_franchise": "",
                "live_rating": "",
                "tier": "",
                "proj_pp_slot": round(total, 4),
                "live_position": "",
                "rw_team": "",
                "rw_opp": "",
            }
        )


write_optimal_csv = write_roster_csv
