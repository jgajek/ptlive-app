"""Name and franchise matching for manual crosswalk rows."""

from __future__ import annotations

import unicodedata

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

_OTP_FRANCHISE_ALIASES: dict[str, frozenset[str]] = {
    "ARI": frozenset({"ARI", "AZ"}),
}

# MLB Stats API / THE BAT X / Rotowire abbrev variants.
_MLB_ABBREV_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"ATH", "OAK"}),
    frozenset({"KC", "KCR"}),
    frozenset({"CHW", "CWS"}),
    frozenset({"LAA", "ANA"}),
    frozenset({"MIA", "FLA"}),
    frozenset({"NYY", "NYA"}),
    frozenset({"SD", "SDP"}),
    frozenset({"SF", "SFG"}),
    frozenset({"TB", "TBD", "TBR"}),
    frozenset({"WSH", "WSN", "WAS"}),
    frozenset({"AZ", "ARI"}),
)


def _abbrev_group(abbr: str) -> frozenset[str] | None:
    u = abbr.upper().strip()
    for group in _MLB_ABBREV_GROUPS:
        if u in group:
            return group
    return None


def mlb_abbrev_matches(abbrev_a: str | None, abbrev_b: str | None) -> bool:
    """True when two team codes refer to the same MLB club."""
    if not abbrev_a or not abbrev_b:
        return False
    a = abbrev_a.upper().strip()
    b = abbrev_b.upper().strip()
    if a == b:
        return True
    ga = _abbrev_group(a)
    gb = _abbrev_group(b)
    if ga is not None and ga == gb:
        return True
    return otp_franchise_matches_team_abbrev(a, b) or otp_franchise_matches_team_abbrev(b, a)


def normalize_match_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace(".", "").replace("-", " ")
    for suf in (" jr", " sr", " iii", " ii", " iv"):
        if s.endswith(suf):
            s = s[: -len(suf)].strip()
    return " ".join(s.split())


def otp_franchise_matches_team_abbrev(franchise: str | None, abbrev: str | None) -> bool:
    if not franchise or not abbrev:
        return False
    otp = franchise.upper().strip()
    abbr = abbrev.upper().strip()
    if otp == abbr:
        return True
    if abbr in _OTP_FRANCHISE_ALIASES.get(otp, frozenset()):
        return True
    for mlb_abbr, otp_code in ROTOWIRE_TEAM_TO_OTP_FRANCHISE.items():
        if otp == otp_code.upper() and abbr == mlb_abbr.upper():
            return True
    return False
