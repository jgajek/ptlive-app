"""
Join Rotowire daily MLB projections to MLB Live card rows from pt_card_list,
then estimate PT Live fantasy points from projected counting stats.

Rotowire CSV: row 1 is a banner; row 2 is the header. Duplicate column names
(HR, K, BB) appear twice — use fixed column indices, not DictReader.
"""

from __future__ import annotations

import argparse
import csv
import io
import math
import unicodedata
from pathlib import Path
from typing import Any

from fantasy_mlb.pt_card_export import live_card_rows, read_pt_card_csv
from fantasy_mlb.scoring import innings_pitch_pp

# Rotowire uses ATH for Oakland; OOTP Live uses OAK. Most others align with Franchise.
ROTOWIRE_TEAM_TO_OTP_FRANCHISE: dict[str, str] = {
    "ATH": "OAK",
    "CWS": "CHW",
    "KC": "KCR",
    "LAA": "ANA",
    "MIA": "FLA",
    "NYY": "NYA",
    "SD": "SDP",
    "SF": "SFG",
    "TB": "TBD",
    "WSH": "WSN",
}

# Column indices (0-based) after first 4: Name, Pos, Team, Opp
I_BAT_AB = 4
I_BAT_H = 5
I_BAT_1B = 6
I_BAT_2B = 7
I_BAT_3B = 8
I_BAT_R = 9
I_BAT_HR = 10
I_BAT_RBI = 11
I_BAT_SB = 12
I_BAT_BB = 13
I_BAT_K = 14
I_PIT_IP = 15
I_PIT_H = 16
I_PIT_R = 17
I_PIT_ER = 18
I_PIT_HR = 19
I_PIT_K = 20
I_PIT_BB = 21
I_PIT_W = 22
I_PIT_L = 23
I_PIT_SV = 24
I_PIT_HLD = 25
I_PIT_QS = 26
_NCOL = 27

# ``Pitcher Role`` in pt_card_list exports uses OOTP numeric codes (not "SP"/"MR" text).
OOTP_LIVE_EXPORT_SP_ROLE_CODES: frozenset[str] = frozenset({"11"})
OOTP_LIVE_EXPORT_RP_ROLE_CODES: frozenset[str] = frozenset({"12", "13"})


def rotowire_franchise(rw_team: str) -> str:
    t = (rw_team or "").strip().upper()
    return ROTOWIRE_TEAM_TO_OTP_FRANCHISE.get(t, t)


def normalize_match_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace(".", "").replace("-", " ")
    for suf in (" jr", " sr", " iii", " ii", " iv"):
        if s.endswith(suf):
            s = s[: -len(suf)].strip()
    return " ".join(s.split())


def collapse_middle_initials(normalized: str) -> str:
    """
    Align PT ``FirstName`` + ``LastName`` with Rotowire given-name usage when the only
    difference is middle initials.

    Removes a **run** of single-letter tokens between a multi-character token and another
    multi-character token, e.g. ``jose a ferrer`` / ``jose a b ferrer`` → ``jose ferrer``.

    Names like ``j d martinez`` are unchanged: the run of initials follows a single-letter
    given name, so it is not sandwiched between two longer tokens.
    """
    parts = normalized.split()
    if len(parts) < 3:
        return normalized
    out: list[str] = []
    i = 0
    while i < len(parts):
        if (
            i > 0
            and len(parts[i - 1]) >= 2
            and len(parts[i]) == 1
            and parts[i].isalpha()
        ):
            j = i
            while j < len(parts) and len(parts[j]) == 1 and parts[j].isalpha():
                j += 1
            if j < len(parts) and len(parts[j]) >= 2:
                i = j
                continue
        out.append(parts[i])
        i += 1
    return " ".join(out)


# Map ``normalize_match_name`` output → canonical key when PT Live vs Rotowire spellings differ.
JOIN_NAME_ALIASES: dict[str, str] = {
    "louie varland": "louis varland",
}


def join_lookup_name(full_name: str) -> str:
    """Full player name normalized for Rotowire ↔ Live card dict lookup."""
    n = collapse_middle_initials(normalize_match_name(full_name))
    return JOIN_NAME_ALIASES.get(n, n)


def _f(row: list[str], i: int) -> float:
    if i >= len(row):
        return 0.0
    try:
        return float((row[i] or "").strip() or 0.0)
    except ValueError:
        return 0.0


def row_has_batting(row: list[str]) -> bool:
    return any(_f(row, i) > 0 for i in range(I_BAT_AB, I_PIT_IP))


def row_has_pitching(row: list[str]) -> bool:
    return _f(row, I_PIT_IP) > 0 or any(_f(row, i) > 0 for i in range(I_PIT_IP + 1, _NCOL))


def decimal_ip_to_outs(ip: float) -> int:
    """Rotowire IP is expected innings as a real number (e.g. 5.087), not 5.1 notation."""
    if ip <= 0:
        return 0
    return max(0, int(round(ip * 3)))


def _binom_pmf(n: int, k: int, p: float) -> float:
    if k < 0 or k > n or n < 0:
        return 0.0
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    return math.comb(n, k) * (p**k) * ((1.0 - p) ** (n - k))


def expected_batter_pp_bonuses_ab_multinomial(
    *,
    ab: float,
    exp_hits: float,
    exp_hr: float,
) -> tuple[float, float]:
    """
    Expected PT bonuses from ``score_batter_game`` using AB-multinomial marginals.

    Each AB is an independent trial into {single, double, triple, HR, non-hit}.
    Then total hits H ~ Binomial(n, p_hit) with p_hit = E[H]/AB, and
    HR ~ Binomial(n, p_hr) with p_hr = E[HR]/AB (capped by p_hit).

    Returns (E[4+ hit bonus], E[3+ HR bonus]) with same rules as boxscore scoring:
    hit bonus (hits - 3) * 25 for hits >= 4; HR bonus +100 for HR >= 3.
    """
    n = max(0, int(round(ab)))
    if n <= 0 or ab <= 0:
        return 0.0, 0.0

    p_hit = max(0.0, min(1.0, exp_hits / ab))
    p_hr = max(0.0, min(p_hit, exp_hr / ab))

    exp_hit_bonus = 0.0
    for h in range(4, n + 1):
        exp_hit_bonus += (h - 3) * 25.0 * _binom_pmf(n, h, p_hit)

    p_hr_ge_3 = sum(_binom_pmf(n, k, p_hr) for k in range(3, n + 1))
    exp_hr_bonus = 100.0 * p_hr_ge_3

    return exp_hit_bonus, exp_hr_bonus


def projected_batter_pp(row: list[str]) -> tuple[float, dict[str, float]]:
    """
    Batter PP expectation: linear counting stats plus AB-multinomial bonuses for
    4+ hits and 3+ HR (CS / HBP not in Rotowire export).
    """
    ab = _f(row, I_BAT_AB)
    h = _f(row, I_BAT_H)
    b2 = _f(row, I_BAT_2B)
    b3 = _f(row, I_BAT_3B)
    hr = _f(row, I_BAT_HR)
    oneb = _f(row, I_BAT_1B)
    if h > 0 or b2 > 0 or b3 > 0 or hr > 0:
        singles = max(0.0, h - b2 - b3 - hr)
    else:
        singles = oneb
    r = _f(row, I_BAT_R)
    rbi = _f(row, I_BAT_RBI)
    sb = _f(row, I_BAT_SB)
    bb = _f(row, I_BAT_BB)
    parts = {
        "singles": singles * 4,
        "doubles": b2 * 6,
        "triples": b3 * 10,
        "home_runs": hr * 15,
        "runs": r * 6,
        "rbi": rbi * 6,
        "walks": bb * 3,
        "stolen_bases": sb * 10,
    }
    hb, hrb = expected_batter_pp_bonuses_ab_multinomial(ab=ab, exp_hits=h, exp_hr=hr)
    parts["hits_bonus_4plus_expected"] = hb
    parts["hr_bonus_3plus_expected"] = hrb
    return sum(parts.values()), parts


def _pitcher_role_is_sp(pitcher_role: str) -> bool:
    return (pitcher_role or "").strip().upper() == "SP"


def _pitcher_role_is_known_rp(pitcher_role: str) -> bool:
    pr = (pitcher_role or "").strip().upper()
    return pr in {"MR", "SU", "CL", "RP", "LR", "LRP", "MRP", "SRP"}


def resolve_is_sp(*, live_pitcher_role: str, ip: float, sv: float, hld: float, w: float) -> bool:
    """Prefer OOTP role when set; otherwise infer from projected workload."""
    pr = (live_pitcher_role or "").strip().upper()
    if pr in OOTP_LIVE_EXPORT_SP_ROLE_CODES or pr == "SP":
        return True
    if pr in OOTP_LIVE_EXPORT_RP_ROLE_CODES or _pitcher_role_is_known_rp(live_pitcher_role):
        return False
    return infer_pitcher_role_sp(ip, sv, hld, w)


def infer_pitcher_role_sp(ip: float, sv: float, hld: float, w: float) -> bool:
    if ip >= 3.5:
        return True
    if sv > 0.08 or hld > 0.2:
        return False
    if w > 0.12 and ip >= 2.0:
        return True
    return False


def expected_sp_strikeout_bonus_10plus_binomial(*, ip: float, h: float, bb: float, k: float) -> float:
    """
    Expected ``score_pitcher_game`` +40 bonus when strikeouts >= 10 (SP only).

    Model: strikeouts in the outing ~ Binomial(n, p) with one trial per plate appearance
    against the pitcher. Use ``n ≈ round(3*IP + H + BB)`` as a batters-faced proxy,
    ``p = E[K]/n`` so the mean matches projected K (``n`` raised if needed so ``p <= 1``).
    """
    if k <= 0:
        return 0.0
    n_est = int(round(3.0 * ip + h + bb))
    n = max(n_est, int(math.ceil(k - 1e-12)), 1)
    if n < 10:
        return 0.0
    p = min(1.0, max(0.0, k / n))
    prob_ge_10 = sum(_binom_pmf(n, j, p) for j in range(10, n + 1))
    return 40.0 * prob_ge_10


def reliever_decision_projection_pp(w: float, sv: float, hld: float) -> tuple[float, dict[str, float]]:
    """
    Expected PP from W / SV / HD for a reliever day.

    Rotowire exports fractional ``W``, ``SV``, ``HLD`` as expectations. At most **one**
    of the three can occur in a single appearance, so treat them as shares of one
    decision-mass: scale by ``1 / max(w + sv + hld, 1)`` when the sum exceeds 1.
    """
    w = max(0.0, float(w))
    sv = max(0.0, float(sv))
    hld = max(0.0, float(hld))
    s = w + sv + hld
    if s <= 0.0:
        return 0.0, {"win": 0.0, "save": 0.0, "hold": 0.0}
    scale = 1.0 / max(s, 1.0)
    wn, svn, hldn = w * scale, sv * scale, hld * scale
    parts = {"win": wn * 12.0, "save": svn * 35.0, "hold": hldn * 20.0}
    return sum(parts.values()), parts


def projected_pitcher_pp(row: list[str], *, is_sp: bool) -> tuple[float, dict[str, float]]:
    ip = _f(row, I_PIT_IP)
    outs = decimal_ip_to_outs(ip)
    ip_pts = float(innings_pitch_pp(outs))
    k = _f(row, I_PIT_K)
    pit_h = _f(row, I_PIT_H)
    bb = _f(row, I_PIT_BB)
    er = _f(row, I_PIT_ER)
    w = _f(row, I_PIT_W)
    sv = _f(row, I_PIT_SV)
    hld = _f(row, I_PIT_HLD)
    qs = _f(row, I_PIT_QS)
    parts: dict[str, float] = {"innings_trunc": ip_pts, "strikeouts": 0.0, "walks": bb * -1, "earned_runs": er * -2}
    if is_sp:
        parts["win"] = w * 20
        parts["strikeouts"] = k * 2
        parts["quality_start"] = qs * 5
        parts["strikeout_bonus_10plus_expected"] = expected_sp_strikeout_bonus_10plus_binomial(
            ip=ip, h=pit_h, bb=bb, k=k
        )
    else:
        # RP: Rotowire sometimes projects bulk/openers with starter-like IP but still
        # carries SV/HLD mass from a generic reliever model — not applicable once IP is high.
        w_use, sv_use, hld_use = w, sv, hld
        if ip >= 3.0:
            sv_use, hld_use = 0.0, 0.0
            # SP-style win (5+ IP) is the only decision path here; below 5 IP, ignore projected W.
            if ip < 5.0:
                w_use = 0.0
        _, dec_parts = reliever_decision_projection_pp(w_use, sv_use, hld_use)
        parts["win"] = dec_parts["win"]
        parts["save"] = dec_parts["save"]
        parts["hold"] = dec_parts["hold"]
        parts["strikeouts"] = k * 3
    return sum(parts.values()), parts


def pitch_row_from_joined_csv(d: dict[str, str]) -> list[str]:
    """Rebuild a Rotowire-style pitch slice from ``projections_joined_live`` column names."""
    row = [""] * _NCOL

    def put(idx: int, key: str) -> None:
        v = d.get(key)
        row[idx] = "" if v is None else str(v).strip()

    put(I_PIT_IP, "proj_ip")
    put(I_PIT_ER, "proj_er")
    put(I_PIT_K, "proj_k_pit")
    put(I_PIT_BB, "proj_bb_pit")
    put(I_PIT_W, "proj_w")
    put(I_PIT_SV, "proj_sv")
    put(I_PIT_HLD, "proj_hld")
    put(I_PIT_QS, "proj_qs")
    return row


def build_live_lookup(rows: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """Key: (join_lookup_name(first+last), franchise)."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        key = (join_lookup_name(f"{r['first_name']} {r['last_name']}"), (r["franchise"] or "").strip())
        out[key] = r
    return out


def read_rotowire_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    raw = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(raw) < 3:
        return [], []
    # Skip banner line 0; line 1 is header
    reader = csv.reader(io.StringIO("\n".join(raw[1:])))
    header = next(reader)
    body = []
    for row in reader:
        if not row or not (row[0] or "").strip():
            continue
        while len(row) < _NCOL:
            row.append("")
        body.append(row[:_NCOL])
    return header, body


def join_and_score(
    *,
    rotowire_path: Path,
    card_path: Path,
    season: int,
) -> list[dict[str, Any]]:
    _, rw_rows = read_rotowire_rows(rotowire_path)
    _, cards = read_pt_card_csv(card_path)
    live = live_card_rows(cards, season=season)
    lu = build_live_lookup(live)

    out_rows: list[dict[str, Any]] = []
    for row in rw_rows:
        name = (row[0] or "").strip()
        pos_rw = (row[1] or "").strip()
        team_rw = (row[2] or "").strip()
        opp = (row[3] or "").strip()
        fr = rotowire_franchise(team_rw)
        key = (join_lookup_name(name), fr)
        card = lu.get(key)

        match = card is not None
        live_rating = card["live_rating"] if card else ""
        live_position = (card or {}).get("position", "") or ""
        live_pitcher_role = (card or {}).get("pitcher_role", "") or ""
        brefid = (card or {}).get("brefid", "") or ""
        card_id = (card or {}).get("card_id", "") or ""

        is_sp = False
        if row_has_pitching(row):
            is_sp = resolve_is_sp(
                live_pitcher_role=str(live_pitcher_role) if match else "",
                ip=_f(row, I_PIT_IP),
                sv=_f(row, I_PIT_SV),
                hld=_f(row, I_PIT_HLD),
                w=_f(row, I_PIT_W),
            )

        pp_bat, _ = projected_batter_pp(row) if row_has_batting(row) else (0.0, {})
        pp_pit, _ = projected_pitcher_pp(row, is_sp=is_sp) if row_has_pitching(row) else (0.0, {})

        role_used = ""
        if row_has_pitching(row):
            role_used = "SP" if is_sp else "RP"

        out_rows.append(
            {
                "player_name": name,
                "rw_pos": pos_rw,
                "rw_team": team_rw,
                "rw_opp": opp,
                "otp_franchise": fr,
                "live_match": "yes" if match else "no",
                "live_rating": live_rating,
                "live_position": live_position,
                "live_pitcher_role": live_pitcher_role,
                "pitcher_role_used": role_used,
                "brefid": brefid,
                "card_id": card_id,
                "proj_ab": _f(row, I_BAT_AB),
                "proj_h": _f(row, I_BAT_H),
                "proj_2b": _f(row, I_BAT_2B),
                "proj_3b": _f(row, I_BAT_3B),
                "proj_hr_bat": _f(row, I_BAT_HR),
                "proj_r": _f(row, I_BAT_R),
                "proj_rbi": _f(row, I_BAT_RBI),
                "proj_sb": _f(row, I_BAT_SB),
                "proj_bb_bat": _f(row, I_BAT_BB),
                "proj_ip": _f(row, I_PIT_IP),
                "proj_er": _f(row, I_PIT_ER),
                "proj_k_pit": _f(row, I_PIT_K),
                "proj_bb_pit": _f(row, I_PIT_BB),
                "proj_w": _f(row, I_PIT_W),
                "proj_sv": _f(row, I_PIT_SV),
                "proj_hld": _f(row, I_PIT_HLD),
                "proj_qs": _f(row, I_PIT_QS),
                "proj_pp_batting": round(pp_bat, 4),
                "proj_pp_pitching": round(pp_pit, 4),
                "proj_pp_total": round(pp_bat + pp_pit, 4),
            }
        )
    return out_rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Join Rotowire projections to MLB Live cards and estimate PT Live PP.")
    ap.add_argument("--rotowire", type=Path, default=Path("data/mlb-daily-projections-All.csv"))
    ap.add_argument("--cards", type=Path, default=Path("data/pt_card_list.csv"))
    ap.add_argument("--output", type=Path, default=Path("data/projections_joined_live.csv"))
    ap.add_argument("--season", type=int, default=2026)
    args = ap.parse_args(argv)

    rows = join_and_score(rotowire_path=args.rotowire, card_path=args.cards, season=args.season)
    if not rows:
        print("No projection rows; check input paths.")
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with args.output.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    matched = sum(1 for r in rows if r["live_match"] == "yes")
    print(f"Wrote {len(rows)} rows to {args.output} ({matched} matched to Live cards).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
