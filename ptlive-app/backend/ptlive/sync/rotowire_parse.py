"""
Parse RotoWire daily MLB projection CSVs and estimate PT Live fantasy points.

Rotowire CSV: row 1 is a banner; row 2 is the header. Duplicate column names
(HR, K, BB) appear twice — use fixed column indices, not DictReader.
"""

from __future__ import annotations

import csv
import io
import math
import unicodedata
from pathlib import Path

from ptlive.roster.scoring import innings_pitch_pp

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

OOTP_LIVE_EXPORT_SP_ROLE_CODES: frozenset[str] = frozenset({"11"})
OOTP_LIVE_EXPORT_RP_ROLE_CODES: frozenset[str] = frozenset({"12", "13"})

RP_SCORING_MAX_IP = 2.5
RP_BULK_IP_THRESHOLD = 3.0
SP_PROJECTION_IP_THRESHOLD = 5.0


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


JOIN_NAME_ALIASES: dict[str, str] = {
    "louie varland": "louis varland",
}


def join_lookup_name(full_name: str) -> str:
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


def _pitcher_role_is_known_rp(pitcher_role: str) -> bool:
    pr = (pitcher_role or "").strip().upper()
    return pr in {"MR", "SU", "CL", "RP", "LR", "LRP", "MRP", "SRP"}


def resolve_is_sp(*, live_pitcher_role: str, ip: float, sv: float, hld: float, w: float) -> bool:
    if ip > SP_PROJECTION_IP_THRESHOLD:
        return True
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
    if k <= 0:
        return 0.0
    n_est = int(round(3.0 * ip + h + bb))
    n = max(n_est, int(math.ceil(k - 1e-12)), 1)
    if n < 10:
        return 0.0
    p = min(1.0, max(0.0, k / n))
    prob_ge_10 = sum(_binom_pmf(n, j, p) for j in range(10, n + 1))
    return 40.0 * prob_ge_10


def _adjust_rp_workload_for_scoring(
    ip: float,
    k: float,
    pit_h: float,
    bb: float,
    er: float,
) -> tuple[float, float, float, float, float]:
    if ip <= 0 or ip <= RP_SCORING_MAX_IP:
        return ip, k, pit_h, bb, er
    scale = RP_SCORING_MAX_IP / ip
    return RP_SCORING_MAX_IP, k * scale, pit_h * scale, bb * scale, er * scale


def reliever_decision_projection_pp(w: float, sv: float, hld: float) -> tuple[float, dict[str, float]]:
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


def projected_pitcher_pp_buckets(
    row: list[str],
    *,
    live_pitcher_role: str = "",
) -> tuple[float, float, bool]:
    if not row_has_pitching(row):
        return 0.0, 0.0, False
    ip = _f(row, I_PIT_IP)
    is_sp = resolve_is_sp(
        live_pitcher_role=live_pitcher_role,
        ip=ip,
        sv=_f(row, I_PIT_SV),
        hld=_f(row, I_PIT_HLD),
        w=_f(row, I_PIT_W),
    )
    if is_sp:
        pp_sp, _ = projected_pitcher_pp(row, is_sp=True)
        return round(pp_sp, 4), 0.0, True
    pp_rp, _ = projected_pitcher_pp(row, is_sp=False)
    return 0.0, round(pp_rp, 4), False


def projected_pitcher_pp(row: list[str], *, is_sp: bool) -> tuple[float, dict[str, float]]:
    ip = _f(row, I_PIT_IP)
    k = _f(row, I_PIT_K)
    pit_h = _f(row, I_PIT_H)
    bb = _f(row, I_PIT_BB)
    er = _f(row, I_PIT_ER)
    w = _f(row, I_PIT_W)
    sv = _f(row, I_PIT_SV)
    hld = _f(row, I_PIT_HLD)
    qs = _f(row, I_PIT_QS)
    if is_sp:
        outs = decimal_ip_to_outs(ip)
        ip_pts = float(innings_pitch_pp(outs))
        parts: dict[str, float] = {
            "innings_trunc": ip_pts,
            "strikeouts": k * 2,
            "walks": bb * -1,
            "earned_runs": er * -2,
            "win": w * 20,
            "quality_start": qs * 5,
            "strikeout_bonus_10plus_expected": expected_sp_strikeout_bonus_10plus_binomial(
                ip=ip, h=pit_h, bb=bb, k=k
            ),
        }
    else:
        w_use, sv_use, hld_use = w, sv, hld
        if ip >= RP_BULK_IP_THRESHOLD:
            w_use = sv_use = hld_use = 0.0
        ip, k, pit_h, bb, er = _adjust_rp_workload_for_scoring(ip, k, pit_h, bb, er)
        outs = decimal_ip_to_outs(ip)
        ip_pts = float(innings_pitch_pp(outs))
        _, dec_parts = reliever_decision_projection_pp(w_use, sv_use, hld_use)
        parts = {
            "innings_trunc": ip_pts,
            "strikeouts": k * 3,
            "walks": bb * -1,
            "earned_runs": er * -2,
            "win": dec_parts["win"],
            "save": dec_parts["save"],
            "hold": dec_parts["hold"],
        }
    return sum(parts.values()), parts


def read_rotowire_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    raw = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(raw) < 3:
        return [], []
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
