"""Parse bulk sport /odds JSON into per-game Vegas totals and moneylines."""

from __future__ import annotations

from typing import Any

import statistics

from ptlive.odds_api.parse import american_to_implied, synthesize_under_price
from ptlive.odds_api.pp_compute import devig_over_under


def _parse_totals_market(market: dict[str, Any]) -> tuple[float, float, float] | None:
    over_out: dict[str, Any] | None = None
    under_out: dict[str, Any] | None = None
    for outcome in market.get("outcomes") or []:
        name = (outcome.get("name") or "").strip()
        if name == "Over":
            over_out = outcome
        elif name == "Under":
            under_out = outcome
    if not over_out or over_out.get("point") is None:
        return None
    point = float(over_out["point"])
    over_price = float(over_out["price"])
    if under_out and under_out.get("price") is not None:
        under_price = float(under_out["price"])
    else:
        under_price = synthesize_under_price(over_price)
    return point, over_price, under_price


def _parse_h2h_market(
    market: dict[str, Any], *, home_team: str, away_team: str
) -> tuple[float | None, float | None]:
    home_price: float | None = None
    away_price: float | None = None
    for outcome in market.get("outcomes") or []:
        name = (outcome.get("name") or "").strip()
        price = outcome.get("price")
        if price is None:
            continue
        if name == home_team:
            home_price = float(price)
        elif name == away_team:
            away_price = float(price)
    return home_price, away_price


def _parse_spreads_market(
    market: dict[str, Any], *, home_team: str, away_team: str
) -> tuple[float | None, float | None]:
    home_point: float | None = None
    away_point: float | None = None
    for outcome in market.get("outcomes") or []:
        name = (outcome.get("name") or "").strip()
        point = outcome.get("point")
        if point is None:
            continue
        if name == home_team:
            home_point = float(point)
        elif name == away_team:
            away_point = float(point)
    return home_point, away_point


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    return float(statistics.median(values))


def _consensus_h2h_probs(
    books: list[dict[str, Any]],
) -> tuple[float | None, float | None]:
    home_raw: list[float] = []
    away_raw: list[float] = []
    for bk in books:
        hp = bk.get("h2h_home_price")
        ap = bk.get("h2h_away_price")
        if hp is not None and ap is not None:
            home_raw.append(american_to_implied(float(hp)))
            away_raw.append(american_to_implied(float(ap)))
    if not home_raw:
        return None, None
    p_home = _median(home_raw) or home_raw[0]
    p_away = _median(away_raw) or away_raw[0]
    total = p_home + p_away
    if total <= 0:
        return None, None
    return p_home / total, p_away / total


def parse_event_game_lines(event: dict[str, Any]) -> dict[str, Any] | None:
    """One row dict for odds_api_game_lines, or None if no totals market."""
    event_id = (event.get("id") or "").strip()
    home_team = (event.get("home_team") or "").strip()
    away_team = (event.get("away_team") or "").strip()
    if not event_id or not home_team or not away_team:
        return None

    commence_raw = event.get("commence_time")
    commence_time: str | None = None
    if commence_raw:
        commence_time = str(commence_raw)

    books: list[dict[str, Any]] = []
    for bk in event.get("bookmakers") or []:
        totals_mkt = None
        h2h_mkt = None
        spreads_mkt = None
        for mkt in bk.get("markets") or []:
            key = mkt.get("key")
            if key == "totals":
                totals_mkt = mkt
            elif key == "h2h":
                h2h_mkt = mkt
            elif key == "spreads":
                spreads_mkt = mkt
        if not totals_mkt:
            continue
        parsed = _parse_totals_market(totals_mkt)
        if not parsed:
            continue
        total_line, over_price, under_price = parsed
        h2h_home, h2h_away = (None, None)
        if h2h_mkt:
            h2h_home, h2h_away = _parse_h2h_market(
                h2h_mkt, home_team=home_team, away_team=away_team
            )
        spread_home, spread_away = (None, None)
        if spreads_mkt:
            spread_home, spread_away = _parse_spreads_market(
                spreads_mkt, home_team=home_team, away_team=away_team
            )
        books.append(
            {
                "bookmaker": bk.get("key"),
                "title": bk.get("title"),
                "total_line": total_line,
                "over_price": over_price,
                "under_price": under_price,
                "p_over": round(devig_over_under(over_price, under_price), 5),
                "h2h_home_price": h2h_home,
                "h2h_away_price": h2h_away,
                "spread_home": spread_home,
                "spread_away": spread_away,
            }
        )

    if not books:
        return None

    lines = [b["total_line"] for b in books]
    median_line = float(statistics.median(lines))
    consensus = min(books, key=lambda b: abs(b["total_line"] - median_line))
    p_over = consensus["p_over"]
    p_home_win, p_away_win = _consensus_h2h_probs(books)
    home_spreads = [
        float(b["spread_home"])
        for b in books
        if b.get("spread_home") is not None
    ]
    away_spreads = [
        float(b["spread_away"])
        for b in books
        if b.get("spread_away") is not None
    ]
    home_spread = _median(home_spreads)
    away_spread = _median(away_spreads)

    return {
        "event_id": event_id,
        "home_team": home_team,
        "away_team": away_team,
        "commence_time": commence_time,
        "total_line": median_line,
        "p_over": p_over,
        "p_home_win": round(p_home_win, 5) if p_home_win is not None else None,
        "p_away_win": round(p_away_win, 5) if p_away_win is not None else None,
        "home_spread": home_spread,
        "away_spread": away_spread,
        "books": books,
    }


def parse_sport_game_lines(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for event in events:
        row = parse_event_game_lines(event)
        if row:
            rows.append(row)
    return rows


def attach_team_ids(
    rows: list[dict[str, Any]], *, team_id_by_name: dict[str, int]
) -> None:
    """Set home_mlb_team_id / away_mlb_team_id on each row in place."""
    for row in rows:
        row["home_mlb_team_id"] = team_id_by_name.get(row["home_team"])
        row["away_mlb_team_id"] = team_id_by_name.get(row["away_team"])
