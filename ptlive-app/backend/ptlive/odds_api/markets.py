"""Markets fetched from The Odds API for PT Live prop storage."""

from __future__ import annotations

BATTER_MARKETS: tuple[str, ...] = (
    "batter_hits",
    "batter_singles",
    "batter_doubles",
    "batter_home_runs",
    "batter_runs_scored",
    "batter_rbis",
    "batter_stolen_bases",
    "batter_walks",
    "batter_total_bases",
)

PITCHER_MARKETS: tuple[str, ...] = (
    "pitcher_strikeouts",
    "pitcher_outs",
    "pitcher_earned_runs",
    "pitcher_walks",
    "pitcher_hits_allowed",
    "pitcher_record_a_win",
)

BATTER_ALT_MARKETS: tuple[str, ...] = (
    "batter_hits_alternate",
    "batter_home_runs_alternate",
)

PITCHER_ALT_MARKETS: tuple[str, ...] = (
    "pitcher_strikeouts_alternate",
)

ALL_PROP_MARKETS = BATTER_MARKETS + PITCHER_MARKETS
ALL_PROP_MARKETS_WITH_ALTS = ALL_PROP_MARKETS + BATTER_ALT_MARKETS + PITCHER_ALT_MARKETS

# Bulk /sports/{sport}/odds — one request for the full slate (cheap vs per-event props).
GAME_LINE_MARKETS: tuple[str, ...] = ("totals", "h2h", "spreads")

BATTER_REQUIRED_MARKETS: frozenset[str] = frozenset({
    "batter_hits",
    "batter_home_runs",
    "batter_runs_scored",
    "batter_rbis",
    "batter_total_bases",
    "batter_walks",
})

SP_REQUIRED_MARKETS: frozenset[str] = frozenset({
    "pitcher_strikeouts",
    "pitcher_outs",
    "pitcher_record_a_win",
    "pitcher_earned_runs",
})

ALT_MARKET_MAP: dict[str, str] = {
    "batter_hits": "batter_hits_alternate",
    "batter_home_runs": "batter_home_runs_alternate",
    "pitcher_strikeouts": "pitcher_strikeouts_alternate",
}
