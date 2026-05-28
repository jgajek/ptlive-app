"""Aggregate per-player season lines from boxscore JSON stat dicts."""

from __future__ import annotations

from typing import Any


def _ip_to_outs(ip: str | float | int | None) -> int:
    if ip is None or ip == "":
        return 0
    if isinstance(ip, (int, float)):
        whole = int(ip)
        frac = round((ip - whole) * 10)
        return whole * 3 + min(frac, 2)
    s = str(ip).strip()
    if not s or s == "-.--":
        return 0
    if "." in s:
        whole_s, frac_s = s.split(".", 1)
        whole = int(whole_s) if whole_s else 0
        frac = int(frac_s[0]) if frac_s else 0
        return whole * 3 + min(frac, 2)
    return int(s) * 3


def _outs_to_ip(outs: int) -> str:
    if outs <= 0:
        return "0.0"
    whole, rem = divmod(outs, 3)
    return f"{whole}.{rem}"


def _sum_int(stats: dict[str, Any], key: str) -> int:
    v = stats.get(key)
    if v is None or v == "":
        return 0
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def merge_batting(acc: dict[str, Any] | None, row: dict[str, Any]) -> dict[str, Any]:
    if acc is None:
        acc = {
            "g": 0,
            "ab": 0,
            "r": 0,
            "h": 0,
            "doubles": 0,
            "triples": 0,
            "hr": 0,
            "rbi": 0,
            "bb": 0,
            "so": 0,
            "sb": 0,
            "cs": 0,
            "hbp": 0,
            "pa": 0,
        }
    acc["g"] += _sum_int(row, "gamesPlayed") or 1
    acc["ab"] += _sum_int(row, "atBats")
    acc["r"] += _sum_int(row, "runs")
    acc["h"] += _sum_int(row, "hits")
    acc["doubles"] += _sum_int(row, "doubles")
    acc["triples"] += _sum_int(row, "triples")
    acc["hr"] += _sum_int(row, "homeRuns")
    acc["rbi"] += _sum_int(row, "rbi")
    acc["bb"] += _sum_int(row, "baseOnBalls")
    acc["so"] += _sum_int(row, "strikeOuts")
    acc["sb"] += _sum_int(row, "stolenBases")
    acc["cs"] += _sum_int(row, "caughtStealing")
    acc["hbp"] += _sum_int(row, "hitByPitch")
    acc["pa"] += _sum_int(row, "plateAppearances") or _sum_int(row, "atBats")
    return acc


def merge_pitching(acc: dict[str, Any] | None, row: dict[str, Any]) -> dict[str, Any]:
    if acc is None:
        acc = {
            "g": 0,
            "gs": 0,
            "ip_outs": 0,
            "bf": 0,
            "h": 0,
            "r": 0,
            "er": 0,
            "bb": 0,
            "hbp": 0,
            "so": 0,
            "hr": 0,
            "w": 0,
            "l": 0,
            "sv": 0,
            "hld": 0,
            "bs": 0,
        }
    acc["g"] += _sum_int(row, "gamesPlayed") or 1
    acc["gs"] += _sum_int(row, "gamesStarted")
    acc["ip_outs"] += _ip_to_outs(row.get("inningsPitched"))
    acc["bf"] += _sum_int(row, "battersFaced")
    acc["h"] += _sum_int(row, "hits")
    acc["r"] += _sum_int(row, "runs")
    acc["er"] += _sum_int(row, "earnedRuns")
    acc["bb"] += _sum_int(row, "baseOnBalls")
    acc["hbp"] += _sum_int(row, "hitBatsmen")
    acc["so"] += _sum_int(row, "strikeOuts")
    acc["hr"] += _sum_int(row, "homeRuns")
    acc["w"] += _sum_int(row, "wins")
    acc["l"] += _sum_int(row, "losses")
    acc["sv"] += _sum_int(row, "saves")
    acc["hld"] += _sum_int(row, "holds")
    acc["bs"] += _sum_int(row, "blownSaves")
    return acc


def finalize_batting(acc: dict[str, Any]) -> dict[str, Any]:
    ab = acc["ab"]
    h = acc["h"]
    tb = h + acc["doubles"] + 2 * acc["triples"] + 3 * acc["hr"]
    avg = round(h / ab, 3) if ab else None
    hbp = acc.get("hbp", 0)
    pa = acc["pa"]
    obp_num = h + acc["bb"] + hbp
    obp_den = pa if pa else (ab + acc["bb"] + hbp)
    obp = round(obp_num / obp_den, 3) if obp_den else None
    slg = round(tb / ab, 3) if ab else None
    ops = round(obp + slg, 3) if obp is not None and slg is not None else None
    return {
        "g": acc["g"],
        "pa": pa,
        "ab": ab,
        "r": acc["r"],
        "h": h,
        "2b": acc["doubles"],
        "3b": acc["triples"],
        "hr": acc["hr"],
        "rbi": acc["rbi"],
        "bb": acc["bb"],
        "so": acc["so"],
        "sb": acc["sb"],
        "cs": acc["cs"],
        "hbp": hbp,
        "avg": avg,
        "obp": obp,
        "slg": slg,
        "ops": ops,
    }


# Scale FIP to ERA; fixed constant is fine for cross-pitcher comparison on one slate.
_FIP_CONSTANT = 3.10


def _compute_fip(acc: dict[str, Any]) -> float | None:
    ip_outs = acc.get("ip_outs") or 0
    if ip_outs <= 0:
        return None
    inn = ip_outs / 3.0
    raw = (
        (13 * acc.get("hr", 0))
        + (3 * (acc.get("bb", 0) + acc.get("hbp", 0)))
        - (2 * acc.get("so", 0))
    ) / inn
    return round(raw + _FIP_CONSTANT, 2)


def _per9(acc: dict[str, Any], stat_key: str) -> float | None:
    ip_outs = acc.get("ip_outs") or 0
    if ip_outs <= 0:
        return None
    inn = ip_outs / 3.0
    return round(acc[stat_key] * 9 / inn, 2)


def finalize_pitching(acc: dict[str, Any]) -> dict[str, Any]:
    ip = _outs_to_ip(acc["ip_outs"])
    er = acc["er"]
    era = round(er * 27 / acc["ip_outs"], 2) if acc["ip_outs"] else None
    whip = (
        round((acc["bb"] + acc["h"]) / (acc["ip_outs"] / 3), 2)
        if acc["ip_outs"]
        else None
    )
    return {
        "bf": acc["bf"],
        "w": acc["w"],
        "l": acc["l"],
        "era": era,
        "g": acc["g"],
        "gs": acc["gs"],
        "sv": acc["sv"],
        "ip": ip,
        "h": acc["h"],
        "r": acc["r"],
        "er": er,
        "hr": acc["hr"],
        "bb": acc["bb"],
        "so": acc["so"],
        "whip": whip,
        "hld": acc["hld"],
        "bs": acc["bs"],
        "fip": _compute_fip(acc),
        "h9": _per9(acc, "h"),
        "hr9": _per9(acc, "hr"),
        "bb9": _per9(acc, "bb"),
        "k9": _per9(acc, "so"),
    }
