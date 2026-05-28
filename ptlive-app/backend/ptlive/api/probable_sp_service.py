"""Today's probable starting pitchers with season lines and recent starts."""

from __future__ import annotations

from datetime import date
from typing import Any

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.mlb_api import MlbStatsClient
from ptlive.roster import scoring
from ptlive.roster.probable_matchups import (
    _pitch_hand_code,
    _team_abbr_from_game_slot,
    pitch_hand_by_mlbam,
    resolve_probable_slate,
    season_pitching_by_mlbam,
    team_batting_per_game_by_mlbam,
)


def _decision_label(pitching: dict[str, Any]) -> str:
    if int(pitching.get("wins") or 0) >= 1:
        return "W"
    if int(pitching.get("losses") or 0) >= 1:
        return "L"
    return "ND"


def _last_sp_starts_by_mlbam(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
    limit: int = 5,
) -> dict[int, list[dict[str, Any]]]:
    if not mlbam_ids:
        return {}

    with conn.cursor() as cur:
        cur.execute(
            """
            select
              pgl.mlbam_id,
              pgl.game_date,
              pgl.pitching,
              pgl.team_side,
              away.abbreviation as away_abbr,
              home.abbreviation as home_abbr
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            join public.teams away on away.mlb_team_id = g.away_team_id
            join public.teams home on home.mlb_team_id = g.home_team_id
            where pgl.season = %s
              and pgl.mlbam_id = any(%s)
              and pgl.pitching is not null
              and coalesce((pgl.pitching->>'gamesStarted')::int, 0) >= 1
            order by pgl.mlbam_id, pgl.game_date desc, pgl.game_pk desc
            """,
            (season, mlbam_ids),
        )
        raw = cur.fetchall()

    by_id: dict[int, list[dict[str, Any]]] = {pid: [] for pid in mlbam_ids}
    for mlbam_id, game_date, pitching, team_side, away_abbr, home_abbr in raw:
        pid = int(mlbam_id)
        bucket = by_id.get(pid)
        if bucket is None or len(bucket) >= limit:
            continue
        side = str(team_side or "").lower()
        if side == "home":
            opponent = str(away_abbr or "")
            matchup = f"vs {opponent}" if opponent else "—"
        else:
            opponent = str(home_abbr or "")
            matchup = f"@ {opponent}" if opponent else "—"

        pit_scored = scoring.score_pitcher_game(pitching)
        pp = round(float(pit_scored.points), 1) if pit_scored else None

        bucket.append(
            {
                "game_date": game_date.isoformat()
                if hasattr(game_date, "isoformat")
                else str(game_date),
                "opponent_abbr": opponent or None,
                "matchup": matchup,
                "decision": _decision_label(pitching),
                "ip": str(pitching.get("inningsPitched") or "0"),
                "er": int(pitching.get("earnedRuns") or 0),
                "h": int(pitching.get("hits") or 0),
                "hr": int(pitching.get("homeRuns") or 0),
                "bb": int(pitching.get("baseOnBalls") or 0),
                "k": int(pitching.get("strikeOuts") or 0),
                "pp": pp,
            }
        )
    return by_id


def list_probable_starters(
    cfg: AppConfig,
    *,
    game_date: date | None = None,
    season: int | None = None,
) -> dict[str, Any]:
    yr = season or cfg.mlb_season
    client = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.2)
    if game_date is not None:
        from ptlive.roster.probable_matchups import schedule_games_with_probables

        day = game_date
        games = schedule_games_with_probables(client, date_iso=day.isoformat())
    else:
        day, games = resolve_probable_slate(cfg, client=client)
    date_iso = day.isoformat()

    entries: list[dict[str, Any]] = []
    for game in games:
        teams = game.get("teams") or {}
        away = teams.get("away") or {}
        home = teams.get("home") or {}
        away_abbr = _team_abbr_from_game_slot(away)
        home_abbr = _team_abbr_from_game_slot(home)
        status = (game.get("status") or {}).get("detailedState") or ""
        game_time = game.get("gameDate") or ""

        for side, slot, opp_slot, team_abbr, opp_abbr, matchup in (
            (
                "away",
                away,
                home,
                away_abbr,
                home_abbr,
                f"@ {home_abbr}" if home_abbr else "—",
            ),
            (
                "home",
                home,
                away,
                home_abbr,
                away_abbr,
                f"vs {away_abbr}" if away_abbr else "—",
            ),
        ):
            if not team_abbr:
                continue
            prob = slot.get("probablePitcher") or {}
            pid = prob.get("id")
            name = str(prob.get("fullName") or "").strip() or None
            opp_tid = int((opp_slot.get("team") or {})["id"])
            entries.append(
                {
                    "mlbam_id": int(pid) if pid is not None else None,
                    "name": name,
                    "pitch_hand": _pitch_hand_code(prob),
                    "team_abbr": team_abbr,
                    "opponent_abbr": opp_abbr or None,
                    "opponent_mlb_team_id": opp_tid,
                    "matchup": matchup,
                    "side": side,
                    "game_pk": int(game["gamePk"]),
                    "game_time_utc": game_time,
                    "game_status": status,
                }
            )

    entries.sort(
        key=lambda e: (e.get("game_time_utc") or "", e.get("team_abbr") or "")
    )

    ids = [int(e["mlbam_id"]) for e in entries if e.get("mlbam_id") is not None]
    with pg.connection(cfg) as conn:
        season_by_id = season_pitching_by_mlbam(conn, season=yr)
        last_by_id = _last_sp_starts_by_mlbam(conn, season=yr, mlbam_ids=ids)
        hand_by_id = pitch_hand_by_mlbam(conn, ids)
        opp_batting_pg = team_batting_per_game_by_mlbam(conn, season=yr)

    rows: list[dict[str, Any]] = []
    for e in entries:
        pid = e.get("mlbam_id")
        season_line = season_by_id.get(int(pid)) if pid is not None else None
        hand = (
            hand_by_id.get(int(pid)) if pid is not None else None
        ) or e.get("pitch_hand")
        opp_tid = e.get("opponent_mlb_team_id")
        opp_line = (
            opp_batting_pg.get(int(opp_tid)) if opp_tid is not None else None
        )
        rows.append(
            {
                **e,
                "pitch_hand": hand,
                "opponent_hr_per_game": (
                    opp_line.get("hr_per_game") if opp_line else None
                ),
                "opponent_bb_per_game": (
                    opp_line.get("bb_per_game") if opp_line else None
                ),
                "opponent_k_per_game": (
                    opp_line.get("k_per_game") if opp_line else None
                ),
                "season": (
                    {
                        "era": season_line.get("era"),
                        "fip": season_line.get("fip"),
                        "gs": season_line.get("gs"),
                        "ip": season_line.get("ip"),
                        "h9": season_line.get("h9"),
                        "hr9": season_line.get("hr9"),
                        "bb9": season_line.get("bb9"),
                        "k9": season_line.get("k9"),
                    }
                    if season_line
                    else None
                ),
                "last_starts": last_by_id.get(int(pid), []) if pid is not None else [],
            }
        )

    announced = sum(1 for r in rows if r.get("mlbam_id") is not None)

    def _sort_key(row: dict[str, Any]) -> tuple:
        season = row.get("season") or {}
        fip = season.get("fip")
        if fip is None:
            return (1, float("inf"), row.get("game_time_utc") or "", row.get("team_abbr") or "")
        return (0, float(fip), row.get("game_time_utc") or "", row.get("team_abbr") or "")

    rows.sort(key=_sort_key)

    return {
        "game_date": date_iso,
        "season": yr,
        "schedule_games": len(games),
        "probables_announced": announced,
        "count": len(rows),
        "rows": rows,
    }
