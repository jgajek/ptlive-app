"""Expected PP from stored Odds API prop lines (ported from fantasy_mlb.odds_api)."""

from __future__ import annotations

import math
from typing import Any

from ptlive.odds_api.markets import ALT_MARKET_MAP
from ptlive.odds_api.parse import PropLine, PlayerProps as _BasePlayerProps, american_to_implied

def devig_over_under(over_price: float, under_price: float) -> float:
    """
    Return fair P(Over) after removing vig via the multiplicative method.

    Both prices are American odds (e.g. -218, +180).
    """
    p_over_raw = american_to_implied(over_price)
    p_under_raw = american_to_implied(under_price)
    total = p_over_raw + p_under_raw
    if total <= 0:
        return 0.5
    return p_over_raw / total


def over_under_to_ev(
    point: float,
    over_price: float,
    under_price: float,
) -> float:
    """
    Estimate expected value of a stat from a single O/U line.

    For a 0.5 line: E[X] ≈ P(Over) × E[X | X ≥ 1].
    We use a Poisson model: find λ such that P(X ≥ 1) = P(Over),
    which gives λ = -ln(1 - P(Over)).

    For lines at 1.5, 2.5, etc., we solve for λ via the Poisson CDF.
    """
    p_over = devig_over_under(over_price, under_price)
    p_over = max(0.001, min(0.999, p_over))

    if point == 0.5:
        # P(X >= 1) = 1 - e^{-λ}  →  λ = -ln(1 - p_over)
        lam = -math.log(1.0 - p_over)
        return lam

    # For higher thresholds, solve Poisson CDF numerically.
    # P(X >= point+0.5) = p_over  →  P(X <= floor(point)) = 1 - p_over
    k = int(point)  # e.g. point=1.5 → k=1 → P(X <= 1) = 1 - p_over
    return _poisson_lambda_from_cdf(k, 1.0 - p_over)


def _poisson_cdf(k: int, lam: float) -> float:
    """P(X <= k) for Poisson(λ)."""
    if lam <= 0:
        return 1.0
    total = 0.0
    term = math.exp(-lam)
    total += term
    for i in range(1, k + 1):
        term *= lam / i
        total += term
    return min(total, 1.0)


def _poisson_lambda_from_cdf(k: int, target_cdf: float) -> float:
    """Find λ such that P(X ≤ k) = target_cdf, via bisection."""
    if target_cdf >= 0.999:
        return 0.0
    if target_cdf <= 0.001:
        return 50.0
    lo, hi = 0.0, 50.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if _poisson_cdf(k, mid) > target_cdf:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def poisson_tail_prob(lam: float, k_min: int) -> float:
    """P(X >= k_min) under Poisson(λ)."""
    return 1.0 - _poisson_cdf(k_min - 1, lam)



class PlayerProps(_BasePlayerProps):
    def best_ev(self, market: str) -> float | None:
        """Expected value using the consensus (median) across bookmakers for the lowest available point."""
        lines = self.lines.get(market)
        if not lines:
            return None
        # Group by point, pick the lowest (most informative base line)
        by_point: dict[float, list[PropLine]] = {}
        for ln in lines:
            by_point.setdefault(ln.point, []).append(ln)
        base_point = min(by_point)
        evs = [
            over_under_to_ev(ln.point, ln.over_price, ln.under_price)
            for ln in by_point[base_point]
        ]
        evs.sort()
        n = len(evs)
        if n % 2 == 1:
            return evs[n // 2]
        return (evs[n // 2 - 1] + evs[n // 2]) / 2.0

    def all_points(self, market: str) -> dict[float, float]:
        """Map point → devigged P(Over) using consensus across books for each point level."""
        lines = self.lines.get(market)
        if not lines:
            return {}
        by_point: dict[float, list[PropLine]] = {}
        for ln in lines:
            by_point.setdefault(ln.point, []).append(ln)
        result: dict[float, float] = {}
        for pt, lns in sorted(by_point.items()):
            probs = [devig_over_under(ln.over_price, ln.under_price) for ln in lns]
            probs.sort()
            n = len(probs)
            result[pt] = probs[n // 2] if n % 2 == 1 else (probs[n // 2 - 1] + probs[n // 2]) / 2.0
        return result

    # ── Distribution-free methods using alt lines ────────────────────

    def combined_tail_probs(self, base_market: str) -> dict[int, float]:
        """
        Build {k: P(X >= k)} by merging base + alt market lines.

        Each line at half-integer point p gives P(X >= floor(p)+1).
        Consensus (median) across bookmakers at each point level.
        """
        alt_market = ALT_MARKET_MAP.get(base_market)
        all_lines: list[PropLine] = list(self.lines.get(base_market, []))
        if alt_market:
            all_lines.extend(self.lines.get(alt_market, []))
        if not all_lines:
            return {}

        by_point: dict[float, list[PropLine]] = {}
        for ln in all_lines:
            by_point.setdefault(ln.point, []).append(ln)

        result: dict[int, float] = {}
        prev_p = 1.0
        for pt in sorted(by_point):
            k = int(pt) + 1
            lns = by_point[pt]
            probs = [devig_over_under(ln.over_price, ln.under_price) for ln in lns]
            probs.sort()
            n = len(probs)
            p = probs[n // 2] if n % 2 == 1 else (probs[n // 2 - 1] + probs[n // 2]) / 2.0
            result[k] = max(0.001, min(prev_p, p))
            prev_p = result[k]

        return result

    def has_required_markets(self, required: frozenset[str]) -> bool:
        """True if the player has at least one line for every market in *required*."""
        return all(self.lines.get(m) for m in required)

    def missing_markets(self, required: frozenset[str]) -> list[str]:
        return sorted(m for m in required if not self.lines.get(m))

    def has_alt_lines(self, base_market: str) -> bool:
        alt = ALT_MARKET_MAP.get(base_market)
        return bool(alt and self.lines.get(alt))

    def market_ev(self, base_market: str) -> tuple[float, str]:
        """
        E[X] using distribution-free tail-probability sum when alt lines exist.

        Returns (expected_value, method) where method is "market" or "model".
        Falls back to single-line Poisson when only one point is available.
        """
        tails = self.combined_tail_probs(base_market)
        if not tails:
            return 0.0, "model"
        if len(tails) == 1:
            return self.best_ev(base_market) or 0.0, "model"

        sorted_ks = sorted(tails.keys())
        total = 0.0

        # Below first observed k: interpolate from P(X>=0)=1.0
        first_k = sorted_ks[0]
        for k in range(1, first_k):
            p = 1.0 + (tails[first_k] - 1.0) * k / first_k
            total += max(0.0, min(1.0, p))

        # Known points + linear interpolation across gaps
        for idx, k in enumerate(sorted_ks):
            total += tails[k]
            if idx + 1 < len(sorted_ks):
                next_k = sorted_ks[idx + 1]
                for gap_k in range(k + 1, next_k):
                    frac = (gap_k - k) / (next_k - k)
                    p = tails[k] + (tails[next_k] - tails[k]) * frac
                    total += max(0.0, p)

        # Geometric tail beyond last observed k
        last_k = sorted_ks[-1]
        if len(sorted_ks) >= 2 and tails[sorted_ks[-2]] > 0.001:
            ratio = min(tails[last_k] / tails[sorted_ks[-2]], 0.95)
        else:
            ratio = 0.3
        if 0 < ratio < 1 and tails[last_k] > 0.001:
            total += tails[last_k] * ratio / (1.0 - ratio)

        return total, "market"

    def market_tail_prob(self, base_market: str, k: int) -> tuple[float, str]:
        """
        P(X >= k) from lines when available.

        Returns (probability, method).  Uses direct lookup or interpolation
        from alt lines; falls back to Poisson from single-line EV.
        """
        tails = self.combined_tail_probs(base_market)

        if k in tails:
            return tails[k], "market"

        if not tails or len(tails) < 2:
            ev = self.best_ev(base_market) or 0.0
            if ev <= 0:
                return 0.0, "model"
            return poisson_tail_prob(ev, k), "model"

        sorted_ks = sorted(tails.keys())

        # k below range
        if k < sorted_ks[0]:
            p = 1.0 + (tails[sorted_ks[0]] - 1.0) * k / sorted_ks[0]
            return max(0.0, min(1.0, p)), "market"

        # k above range: geometric extrapolation
        if k > sorted_ks[-1]:
            if tails[sorted_ks[-2]] > 0.001:
                ratio = tails[sorted_ks[-1]] / tails[sorted_ks[-2]]
            else:
                ratio = 0.3
            return max(0.0, tails[sorted_ks[-1]] * (ratio ** (k - sorted_ks[-1]))), "market"

        # k in a gap: linear interpolation
        for i in range(len(sorted_ks) - 1):
            if sorted_ks[i] < k < sorted_ks[i + 1]:
                frac = (k - sorted_ks[i]) / (sorted_ks[i + 1] - sorted_ks[i])
                p = tails[sorted_ks[i]] + (tails[sorted_ks[i + 1]] - tails[sorted_ks[i]]) * frac
                return max(0.0, p), "market"

        return 0.0, "model"


ASSUMED_OVERROUND = 1.05


def _synthesize_under_price(over_price: float) -> float:
    """Estimate Under price when only Over is available, assuming standard vig."""
    over_impl = american_to_implied(over_price)
    under_impl = max(0.01, min(0.99, ASSUMED_OVERROUND - over_impl))
    if under_impl >= 0.5:
        return -100.0 * under_impl / (1.0 - under_impl)
    return 100.0 * (1.0 - under_impl) / under_impl


def parse_event_props(event_data: dict[str, Any]) -> dict[str, PlayerProps]:
    """Parse event-odds JSON into a dict keyed by player name.

    Handles three outcome formats:
    - Over/Under pairs (standard props)
    - Yes/No pairs (e.g. pitcher_record_a_win) → mapped to Over/Under at point 0.5
    - Over-only (e.g. batter_home_runs) → Under synthesized from assumed overround
    """
    event_id = event_data.get("id", "")
    home = event_data.get("home_team", "")
    away = event_data.get("away_team", "")

    players: dict[str, PlayerProps] = {}

    for bk in event_data.get("bookmakers") or []:
        bk_key = bk.get("key", "")
        for mkt in bk.get("markets") or []:
            mkt_key = mkt.get("key", "")
            outcomes = mkt.get("outcomes") or []
            by_player_point: dict[tuple[str, float], dict[str, float]] = {}
            for o in outcomes:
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


# ── PP expected-value computation from props ────────────────────────────


def batter_expected_pp(props: PlayerProps) -> dict[str, Any]:
    """
    Compute expected PP components for a batter from prop lines.

    Uses distribution-free tail-probability sums from alt lines when
    available; falls back to single-line Poisson otherwise.  Sets
    ``projection_basis`` to ``"market"`` / ``"model"`` / ``"mixed"``.
    """
    ev: dict[str, Any] = {}
    methods: set[str] = set()

    def _ev(market: str) -> float:
        v, method = props.market_ev(market)
        methods.add(method)
        return v

    def _ev_simple(market: str) -> float:
        """Markets that never have alt lines — always single-line Poisson."""
        v = props.best_ev(market)
        if v is not None:
            methods.add("model")
            return v
        return 0.0

    e_hits = _ev("batter_hits")
    e_hr = _ev("batter_home_runs")
    e_triples = 0.0
    e_runs = _ev_simple("batter_runs_scored")
    e_rbi = _ev_simple("batter_rbis")
    e_sb = _ev_simple("batter_stolen_bases")
    e_bb = _ev_simple("batter_walks")

    # Use direct singles/doubles markets.  The TB-derived path was disabled
    # because synthesized under-prices on over-only alt lines produce inflated
    # tail distributions, leading to wildly overstated doubles (and zero singles).
    e_singles = _ev_simple("batter_singles")
    e_doubles = _ev_simple("batter_doubles")
    if e_singles == 0.0 and e_hits > 0:
        e_tb_fallback = _ev_simple("batter_total_bases")
        xbh_bases = e_tb_fallback - e_hits - 3.0 * e_hr if e_tb_fallback > 0 else 0.0
        e_doubles = max(0.0, xbh_bases) if xbh_bases > 0 else 0.0
        e_singles = max(0.0, e_hits - e_hr - e_doubles)

    ev["singles_pp"] = e_singles * 4
    ev["doubles_pp"] = e_doubles * 6
    ev["triples_pp"] = e_triples * 10
    ev["home_runs_pp"] = e_hr * 15
    ev["runs_pp"] = e_runs * 6
    ev["rbi_pp"] = e_rbi * 6
    ev["bb_hbp_pp"] = e_bb * 3
    ev["sb_pp"] = e_sb * 10

    # 3+ HR bonus: P(HR >= 3) — only when alt lines provide market data
    if e_hr > 0 and props.has_alt_lines("batter_home_runs"):
        p_hr3, _ = props.market_tail_prob("batter_home_runs", 3)
        ev["hr_bonus_3plus_pp"] = p_hr3 * 100.0
    else:
        ev["hr_bonus_3plus_pp"] = 0.0

    # 4+ hits bonus: E[(H-3) × 25 × 1_{H≥4}] = 25 × sum_{k≥4} P(H≥k)
    if e_hits > 0 and props.has_alt_lines("batter_hits"):
        bonus = 0.0
        for k in range(4, 15):
            p_k, _ = props.market_tail_prob("batter_hits", k)
            if p_k < 0.0001:
                break
            bonus += 25.0 * p_k
        ev["hits_bonus_4plus_pp"] = bonus
    else:
        ev["hits_bonus_4plus_pp"] = 0.0

    e_cs = e_sb * 0.28 if e_sb > 0 else 0.0
    ev["cs_pp"] = e_cs * -2

    ev["total_pp"] = sum(v for k, v in ev.items() if isinstance(v, (int, float)))

    ev["e_hits"] = e_hits
    ev["e_singles"] = e_singles
    ev["e_doubles"] = e_doubles
    ev["e_triples"] = e_triples
    ev["e_hr"] = e_hr
    ev["e_runs"] = e_runs
    ev["e_rbi"] = e_rbi
    ev["e_sb"] = e_sb
    ev["e_bb"] = e_bb

    if methods == {"market"}:
        ev["projection_basis"] = "market"
    elif "market" in methods:
        ev["projection_basis"] = "mixed"
    else:
        ev["projection_basis"] = "model"

    return ev


def _poisson_pmf(lam: float, k: int) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam + k * math.log(lam) - math.lgamma(k + 1))


def pitcher_win_probability(lines_json: dict[str, Any]) -> float | None:
    """Median de-vigged P(win) from ``pitcher_record_a_win`` lines (0–1), or None."""
    raw = lines_json.get("pitcher_record_a_win") or []
    if not raw:
        return None
    probs: list[float] = []
    for ln in raw:
        if not isinstance(ln, dict):
            continue
        over = ln.get("over_price")
        under = ln.get("under_price")
        if over is None or under is None:
            continue
        probs.append(devig_over_under(float(over), float(under)))
    if not probs:
        return None
    probs.sort()
    n = len(probs)
    if n % 2 == 1:
        return probs[n // 2]
    return (probs[n // 2 - 1] + probs[n // 2]) / 2.0


def pitcher_expected_pp(props: PlayerProps, *, is_sp: bool) -> dict[str, Any]:
    """
    Compute expected PP components for a pitcher from prop lines.

    Uses distribution-free tail sums for strikeouts when alt lines are
    available; Poisson fallback otherwise.  Sets ``projection_basis``.
    """
    ev: dict[str, Any] = {}
    methods: set[str] = set()

    e_k, k_method = props.market_ev("pitcher_strikeouts")
    methods.add(k_method)

    def _get(market: str) -> float:
        v = props.best_ev(market)
        if v is not None:
            methods.add("model")
        return v if v is not None else 0.0

    def _ev_or_fallback(market: str) -> float:
        """Use distribution-free market_ev when multiple points exist, Poisson fallback otherwise."""
        v, method = props.market_ev(market)
        if v > 0:
            methods.add(method)
            return v
        return _get(market)

    e_outs = _get("pitcher_outs")
    e_er = _ev_or_fallback("pitcher_earned_runs")
    e_bb = _get("pitcher_walks")

    e_win = pitcher_win_probability(
        {
            "pitcher_record_a_win": [
                {
                    "over_price": ln.over_price,
                    "under_price": ln.under_price,
                }
                for ln in (props.lines.get("pitcher_record_a_win") or [])
                if ln.over_price and ln.under_price
            ]
        }
    ) or 0.0

    ev["innings_pp"] = (e_outs * 4.0) / 3.0 if e_outs > 0 else 0.0

    if is_sp:
        ev["win_pp"] = e_win * 20
        ev["strikeouts_pp"] = e_k * 2
        ev["earned_runs_pp"] = e_er * -2
        ev["bb_hbp_pp"] = e_bb * -1

        # 10+ K bonus: P(K >= 10) — only when alt lines provide market data
        if e_k > 0 and props.has_alt_lines("pitcher_strikeouts"):
            p_k10, _ = props.market_tail_prob("pitcher_strikeouts", 10)
            ev["k_bonus_10plus_pp"] = p_k10 * 40.0
        else:
            ev["k_bonus_10plus_pp"] = 0.0

        # QS: P(outs >= 18 AND ER <= 3) ≈ P(outs >= 18) × P(ER <= 3)
        # Conservative (underestimates) due to negative outs/ER correlation.
        # Only compute when ER has multi-point market data for P(ER <= 3).
        er_tails = props.combined_tail_probs("pitcher_earned_runs")
        if e_outs > 0 and len(er_tails) >= 2:
            p_outs_18, _ = props.market_tail_prob("pitcher_outs", 18)
            p_er_ge4, _ = props.market_tail_prob("pitcher_earned_runs", 4)
            p_qs = p_outs_18 * (1.0 - p_er_ge4)
            ev["qs_pp"] = p_qs * 5.0
        else:
            ev["qs_pp"] = 0.0

        ev["cg_pp"] = 0.0
        ev["shutout_pp"] = 0.0
    else:
        ev["win_pp"] = e_win * 12
        ev["strikeouts_pp"] = e_k * 3
        ev["earned_runs_pp"] = e_er * -2
        ev["bb_hbp_pp"] = e_bb * -1
        ev["save_pp"] = 0.0
        ev["hold_pp"] = 0.0
        ev["blown_save_pp"] = 0.0

    ev["total_pp"] = sum(v for k, v in ev.items() if isinstance(v, (int, float)) and k.endswith("_pp"))

    ev["e_k"] = e_k
    ev["e_outs"] = e_outs
    ev["e_er"] = e_er
    ev["e_bb"] = e_bb
    ev["e_win"] = e_win

    if methods == {"market"}:
        ev["projection_basis"] = "market"
    elif "market" in methods:
        ev["projection_basis"] = "mixed"
    else:
        ev["projection_basis"] = "model"

    return ev



def player_props_from_lines(
    *,
    player: str,
    event_id: str,
    home_team: str,
    away_team: str,
    lines_json: dict[str, list[dict[str, Any]]],
) -> PlayerProps:
    """Rebuild PlayerProps from DB ``lines`` JSONB."""
    pp = PlayerProps(
        player=player,
        event_id=event_id,
        home_team=home_team,
        away_team=away_team,
    )
    for market, raw_lines in (lines_json or {}).items():
        for d in raw_lines or []:
            pp.lines.setdefault(market, []).append(
                PropLine(
                    player=d.get("player") or player,
                    market=d.get("market") or market,
                    point=float(d.get("point", 0.5)),
                    over_price=float(d.get("over_price", 0)),
                    under_price=float(d.get("under_price", 0)),
                    bookmaker=str(d.get("bookmaker") or ""),
                )
            )
    return pp
