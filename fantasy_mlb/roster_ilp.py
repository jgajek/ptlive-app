"""
Exact maximum projected PP roster via integer linear programming (PuLP + CBC).

Constraints match ``optimal_pt_roster``: one player per slot (unique), eligibility by
OOTP position / role, and caps on perfect / diamond / gold tier counts.
"""

from __future__ import annotations

import pulp

from fantasy_mlb.optimal_pt_roster import (
    CAP_DIAMOND,
    CAP_GOLD,
    CAP_PERFECT,
    Player,
    SLOTS,
    eligible_for_slot,
    pp_for_slot,
)


def solve_ilp_roster(players: list[Player]) -> dict[str, Player | None]:
    """
    Maximize sum of slot PP subject to tier caps and assignment constraints.
    Raises ``RuntimeError`` if infeasible or solver fails.
    """
    if not players:
        raise RuntimeError("ILP: empty player pool.")

    n = len(players)
    slot_list = list(SLOTS)
    m = len(slot_list)

    x: dict[tuple[int, int], pulp.LpVariable] = {}
    for j, slot in enumerate(slot_list):
        for i, p in enumerate(players):
            if eligible_for_slot(p, slot):
                x[i, j] = pulp.LpVariable(f"x_{i}_{j}", cat=pulp.LpBinary)

    prob = pulp.LpProblem("pt_live_roster", pulp.LpMaximize)
    prob += pulp.lpSum(
        x[i, j] * pp_for_slot(players[i], slot_list[j]) for (i, j) in x
    )

    for j, slot in enumerate(slot_list):
        cols = [x[i, j] for i in range(n) if (i, j) in x]
        if not cols:
            raise RuntimeError(f"ILP infeasible: no eligible player for slot {slot}.")
        prob += pulp.lpSum(cols) == 1

    for i in range(n):
        rows = [x[i, j] for j in range(m) if (i, j) in x]
        if rows:
            prob += pulp.lpSum(rows) <= 1

    def is_perfect(pi: int) -> int:
        return 1 if players[pi].rating >= 100 else 0

    def is_diamond(pi: int) -> int:
        r = players[pi].rating
        return 1 if 90 <= r < 100 else 0

    def is_gold(pi: int) -> int:
        r = players[pi].rating
        return 1 if 80 <= r < 90 else 0

    prob += pulp.lpSum(x[i, j] * is_perfect(i) for (i, j) in x) <= CAP_PERFECT
    prob += pulp.lpSum(x[i, j] * is_diamond(i) for (i, j) in x) <= CAP_DIAMOND
    prob += pulp.lpSum(x[i, j] * is_gold(i) for (i, j) in x) <= CAP_GOLD

    prob.solve(pulp.PULP_CBC_CMD(msg=False))

    if prob.status != pulp.LpStatusOptimal:
        raise RuntimeError(f"ILP solver finished with status {pulp.LpStatus[prob.status]}.")

    roster: dict[str, Player | None] = {s: None for s in SLOTS}
    for j, slot in enumerate(slot_list):
        chosen: Player | None = None
        for i in range(n):
            if (i, j) not in x:
                continue
            val = x[i, j].value()
            if val is not None and val > 0.5:
                chosen = players[i]
                break
        roster[slot] = chosen

    if any(roster[s] is None for s in SLOTS):
        raise RuntimeError("ILP: incomplete assignment after solve.")

    return roster
