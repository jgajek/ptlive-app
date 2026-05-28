"""
Maximum projected PP roster via PuLP (aligned with ``fantasy_mlb.roster_ilp``).

Uses ``ptlive.roster.rules`` for slot eligibility and PP (incl. two-way / Ohtani).
"""

from __future__ import annotations

from dataclasses import dataclass

import pulp

from ptlive.roster.rules import (
    ALL_SLOTS,
    CAP_DIAMOND,
    CAP_GOLD,
    CAP_PERFECT,
    eligible_for_slot,
    pp_for_slot,
)

RP_SLOTS = frozenset({"RP1", "RP2"})


@dataclass(frozen=True)
class OptimizerEntry:
    card_id: int
    pid: str
    player_name: str
    rating: int
    position_code: str
    pitcher_subtype: str | None
    is_two_way: bool
    brefid: str | None
    pp_bat: float
    pp_sp: float
    pp_rp: float

    def pp(self, slot: str) -> float:
        return pp_for_slot(
            slot=slot,
            pp_bat=self.pp_bat,
            pp_sp=self.pp_sp,
            pp_rp=self.pp_rp,
        )

    def eligible(self, slot: str) -> bool:
        return eligible_for_slot(
            position_code=self.position_code,
            pitcher_subtype=self.pitcher_subtype,
            slot=slot,
            is_two_way=self.is_two_way,
            brefid=self.brefid,
        )


def solve_ilp_roster(
    entries: list[OptimizerEntry],
    *,
    rp_max_rating: int | None = None,
    allow_empty_rp_slots: bool = False,
) -> dict[str, OptimizerEntry | None]:
    if not entries:
        raise RuntimeError("ILP: empty player pool.")

    n = len(entries)
    slot_list = list(ALL_SLOTS)
    m = len(slot_list)

    x: dict[tuple[int, int], pulp.LpVariable] = {}
    for j, slot in enumerate(slot_list):
        for i, ent in enumerate(entries):
            if not ent.eligible(slot):
                continue
            if rp_max_rating is not None and slot in RP_SLOTS and ent.rating > rp_max_rating:
                continue
            x[i, j] = pulp.LpVariable(f"x_{i}_{j}", cat=pulp.LpBinary)

    prob = pulp.LpProblem("pt_live_roster", pulp.LpMaximize)
    prob += pulp.lpSum(x[i, j] * entries[i].pp(slot_list[j]) for (i, j) in x)

    for j, slot in enumerate(slot_list):
        cols = [x[i, j] for i in range(n) if (i, j) in x]
        if not cols:
            if allow_empty_rp_slots and slot in RP_SLOTS:
                continue
            raise RuntimeError(f"ILP infeasible: no eligible player for slot {slot}.")
        if allow_empty_rp_slots and slot in RP_SLOTS:
            prob += pulp.lpSum(cols) <= 1
        else:
            prob += pulp.lpSum(cols) == 1

    for i in range(n):
        rows = [x[i, j] for j in range(m) if (i, j) in x]
        if rows:
            prob += pulp.lpSum(rows) <= 1

    pid_groups: dict[str, list[int]] = {}
    for i, ent in enumerate(entries):
        pid_groups.setdefault(ent.pid, []).append(i)
    for indices in pid_groups.values():
        if len(indices) <= 1:
            continue
        group_vars = [x[i, j] for i in indices for j in range(m) if (i, j) in x]
        if group_vars:
            prob += pulp.lpSum(group_vars) <= 1

    def is_perfect(i: int) -> int:
        return 1 if entries[i].rating >= 100 else 0

    def is_diamond(i: int) -> int:
        r = entries[i].rating
        return 1 if 90 <= r < 100 else 0

    def is_gold(i: int) -> int:
        r = entries[i].rating
        return 1 if 80 <= r < 90 else 0

    prob += pulp.lpSum(x[i, j] * is_perfect(i) for (i, j) in x) <= CAP_PERFECT
    prob += pulp.lpSum(x[i, j] * is_diamond(i) for (i, j) in x) <= CAP_DIAMOND
    prob += pulp.lpSum(x[i, j] * is_gold(i) for (i, j) in x) <= CAP_GOLD

    prob.solve(pulp.PULP_CBC_CMD(msg=False))

    if prob.status != pulp.LpStatusOptimal:
        status = pulp.LpStatus.get(prob.status, str(prob.status))
        raise RuntimeError(f"ILP solver finished with status {status}.")

    roster: dict[str, OptimizerEntry | None] = {s: None for s in ALL_SLOTS}
    for j, slot in enumerate(slot_list):
        chosen: OptimizerEntry | None = None
        for i in range(n):
            if (i, j) not in x:
                continue
            val = x[i, j].value()
            if val is not None and val > 0.5:
                chosen = entries[i]
                break
        roster[slot] = chosen

    required_slots = [
        s
        for s in ALL_SLOTS
        if not (allow_empty_rp_slots and s in RP_SLOTS)
    ]
    if any(roster[s] is None for s in required_slots):
        raise RuntimeError("ILP: incomplete assignment after solve.")

    return roster


def roster_projected_total(
    roster: dict[str, OptimizerEntry | None],
) -> float:
    total = 0.0
    for slot, ent in roster.items():
        if ent is None:
            continue
        total += ent.pp(slot)
    return round(total, 2)
