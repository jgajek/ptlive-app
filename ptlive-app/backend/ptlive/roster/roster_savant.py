"""Attach Statcast subsets to roster builder cards."""

from __future__ import annotations

from typing import Any

from ptlive.roster.sp_pool_enrich import _is_sp_card

_BATTER_KEYS = (
    "est_woba",
    "est_ba",
    "est_slg",
    "pct_xwoba",
    "pct_xba",
    "pct_xslg",
)
_PITCHER_KEYS = (
    "xera",
    "k_percent",
    "bb_percent",
    "brl_percent",
    "pct_xera",
    "pct_k_percent",
    "pct_bb_percent",
    "pct_brl_percent",
)


def _pick_stats(stats: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in keys:
        val = stats.get(key)
        if val is not None:
            out[key] = val
    return out


def fetch_savant_by_mlbam(
    conn: Any,
    *,
    season: int,
    role: str,
    mlbam_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not mlbam_ids:
        return {}
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select mlbam_id, stats
                from public.savant_player_stats
                where season = %s and role = %s and mlbam_id = any(%s)
                """,
                (season, role, mlbam_ids),
            )
            out: dict[int, dict[str, Any]] = {}
            keys = _BATTER_KEYS if role == "batter" else _PITCHER_KEYS
            for mlbam_id, stats in cur.fetchall():
                if not isinstance(stats, dict):
                    continue
                picked = _pick_stats(stats, keys)
                if picked:
                    out[int(mlbam_id)] = picked
            return out
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
            return {}
        raise


def _is_hitter_card(card: dict[str, Any]) -> bool:
    pos = str(card.get("position_code") or "").strip()
    return not (pos == "1" and not bool(card.get("is_two_way")))


def attach_builder_savant(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
) -> None:
    """Set savant_batter, savant_pitcher, and opp_probable_sp_savant when data exists."""
    batter_ids: list[int] = []
    pitcher_ids: list[int] = []
    for card in cards:
        mlbam = card.get("mlbam_id")
        if mlbam is not None and _is_hitter_card(card):
            batter_ids.append(int(mlbam))
        pid = card.get("opp_probable_sp_mlbam_id")
        if pid is not None:
            pitcher_ids.append(int(pid))
        if mlbam is not None and _is_sp_card(card):
            pitcher_ids.append(int(mlbam))

    batter_map = fetch_savant_by_mlbam(
        conn, season=season, role="batter", mlbam_ids=list(set(batter_ids))
    )
    pitcher_map = fetch_savant_by_mlbam(
        conn, season=season, role="pitcher", mlbam_ids=list(set(pitcher_ids))
    )

    for card in cards:
        card["savant_batter"] = None
        card["savant_pitcher"] = None
        card["opp_probable_sp_savant"] = None
        mlbam = card.get("mlbam_id")
        if mlbam is not None and _is_hitter_card(card):
            card["savant_batter"] = batter_map.get(int(mlbam))
        if mlbam is not None and _is_sp_card(card):
            card["savant_pitcher"] = pitcher_map.get(int(mlbam))
        pid = card.get("opp_probable_sp_mlbam_id")
        if pid is not None:
            card["opp_probable_sp_savant"] = pitcher_map.get(int(pid))
