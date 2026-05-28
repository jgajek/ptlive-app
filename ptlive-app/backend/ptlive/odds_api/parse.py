"""Parse Odds API event-odds JSON into per-player prop lines."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ptlive.odds_api.markets import (
    BATTER_REQUIRED_MARKETS,
    SP_REQUIRED_MARKETS,
)

ASSUMED_OVERROUND = 1.05


def american_to_implied(price: float) -> float:
    if price >= 100:
        return 100.0 / (price + 100.0)
    return abs(price) / (abs(price) + 100.0)


def synthesize_under_price(over_price: float) -> float:
    """Estimate under price when a book only posts the over side."""
    return _synthesize_under_price(over_price)


def _synthesize_under_price(over_price: float) -> float:
    over_impl = american_to_implied(over_price)
    under_impl = max(0.01, min(0.99, ASSUMED_OVERROUND - over_impl))
    if under_impl >= 0.5:
        return -100.0 * under_impl / (1.0 - under_impl)
    return 100.0 * (1.0 - under_impl) / under_impl


@dataclass
class PropLine:
    player: str
    market: str
    point: float
    over_price: float
    under_price: float
    bookmaker: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "player": self.player,
            "market": self.market,
            "point": self.point,
            "over_price": self.over_price,
            "under_price": self.under_price,
            "bookmaker": self.bookmaker,
        }


@dataclass
class PlayerProps:
    player: str
    event_id: str
    home_team: str
    away_team: str
    lines: dict[str, list[PropLine]] = field(default_factory=dict)

    def has_required_markets(self, required: frozenset[str]) -> bool:
        return all(self.lines.get(m) for m in required)

    def missing_markets(self, required: frozenset[str]) -> list[str]:
        return sorted(m for m in required if not self.lines.get(m))

    def lines_json(self) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for market, lines in self.lines.items():
            out[market] = [ln.to_dict() for ln in lines]
        return out


def parse_event_props(event_data: dict[str, Any]) -> dict[str, PlayerProps]:
    event_id = event_data.get("id", "")
    home = event_data.get("home_team", "")
    away = event_data.get("away_team", "")

    players: dict[str, PlayerProps] = {}

    for bk in event_data.get("bookmakers") or []:
        bk_key = bk.get("key", "")
        for mkt in bk.get("markets") or []:
            mkt_key = mkt.get("key", "")
            by_player_point: dict[tuple[str, float], dict[str, float]] = {}
            for o in mkt.get("outcomes") or []:
                name = o.get("description") or o.get("name", "")
                side = o.get("name", "")
                if side == "Yes":
                    side = "Over"
                elif side == "No":
                    side = "Under"
                raw_point = o.get("point")
                point = float(raw_point) if raw_point is not None else 0.5
                price = float(o.get("price", 0))
                key = (name, point)
                by_player_point.setdefault(key, {})
                by_player_point[key][side] = price

            for (pname, point), sides in by_player_point.items():
                if "Over" in sides and "Under" not in sides:
                    sides["Under"] = _synthesize_under_price(sides["Over"])
                if "Over" not in sides or "Under" not in sides:
                    continue
                if pname not in players:
                    players[pname] = PlayerProps(
                        player=pname,
                        event_id=event_id,
                        home_team=home,
                        away_team=away,
                    )
                line = PropLine(
                    player=pname,
                    market=mkt_key,
                    point=point,
                    over_price=sides["Over"],
                    under_price=sides["Under"],
                    bookmaker=bk_key,
                )
                players[pname].lines.setdefault(mkt_key, []).append(line)

    return players


def player_prop_rows(players: dict[str, PlayerProps]) -> list[dict[str, Any]]:
    """Flatten parsed props into DB-ready rows (one row per player × role)."""
    rows: list[dict[str, Any]] = []
    for pp in players.values():
        is_pitcher = any(m.startswith("pitcher_") for m in pp.lines)
        is_batter = any(m.startswith("batter_") for m in pp.lines)

        base = {
            "player_name": pp.player,
            "event_id": pp.event_id,
            "home_team": pp.home_team,
            "away_team": pp.away_team,
            "lines": pp.lines_json(),
        }

        if is_batter and is_pitcher:
            bat = {**base, "role": "batter"}
            bat["has_required_markets"] = pp.has_required_markets(BATTER_REQUIRED_MARKETS)
            bat["missing_markets"] = pp.missing_markets(BATTER_REQUIRED_MARKETS)
            rows.append(bat)

            is_sp = _is_sp_role(pp)
            pit = {**base, "role": "SP" if is_sp else "RP"}
            if is_sp:
                pit["has_required_markets"] = pp.has_required_markets(SP_REQUIRED_MARKETS)
                pit["missing_markets"] = pp.missing_markets(SP_REQUIRED_MARKETS)
            else:
                pit["has_required_markets"] = False
                pit["missing_markets"] = []
            rows.append(pit)
        elif is_batter:
            row = {**base, "role": "batter"}
            row["has_required_markets"] = pp.has_required_markets(BATTER_REQUIRED_MARKETS)
            row["missing_markets"] = pp.missing_markets(BATTER_REQUIRED_MARKETS)
            rows.append(row)
        elif is_pitcher:
            is_sp = _is_sp_role(pp)
            row = {**base, "role": "SP" if is_sp else "RP"}
            if is_sp:
                row["has_required_markets"] = pp.has_required_markets(SP_REQUIRED_MARKETS)
                row["missing_markets"] = pp.missing_markets(SP_REQUIRED_MARKETS)
            else:
                row["has_required_markets"] = False
                row["missing_markets"] = []
            rows.append(row)
    return rows


def _is_sp_role(pp: PlayerProps) -> bool:
    """Heuristic: projected outs EV >= 12 → starter (matches fantasy_mlb pipeline)."""
    outs_lines = pp.lines.get("pitcher_outs") or []
    if not outs_lines:
        return False
    by_point: dict[float, list[PropLine]] = {}
    for ln in outs_lines:
        by_point.setdefault(ln.point, []).append(ln)
    base_point = min(by_point)
    evs = []
    for ln in by_point[base_point]:
        p_over = american_to_implied(ln.over_price)
        p_under = american_to_implied(ln.under_price)
        total = p_over + p_under
        if total <= 0:
            continue
        fair_over = p_over / total
        evs.append(ln.point * fair_over + (ln.point + 0.5) * (1 - fair_over))
    if not evs:
        return False
    evs.sort()
    n = len(evs)
    median = evs[n // 2] if n % 2 == 1 else (evs[n // 2 - 1] + evs[n // 2]) / 2.0
    return median >= 12.0
