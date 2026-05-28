import type { StandingsTeam } from "../types";

/** MLB API returns e.g. ".688" or 0.688 */
export function formatWinPct(pct: string | number | undefined | null): string {
  if (pct === null || pct === undefined || pct === "") return "—";
  const s = String(pct).trim();
  if (s.startsWith(".")) return s;
  const n = Number(s);
  if (Number.isNaN(n)) return s;
  return n >= 1 ? n.toFixed(3) : n.toFixed(3).replace(/^0/, "");
}

function ordinalSuffix(n: number): string {
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return "th";
  switch (n % 10) {
    case 1:
      return "st";
    case 2:
      return "nd";
    case 3:
      return "rd";
    default:
      return "th";
  }
}

export function formatOrdinalRank(rank: string | number | null | undefined): string | null {
  if (rank === null || rank === undefined || rank === "") return null;
  const n = Number(String(rank).trim());
  if (!Number.isFinite(n) || n < 1) return null;
  return `${Math.trunc(n)}${ordinalSuffix(Math.trunc(n))}`;
}

/** e.g. "2nd AL East" */
export function formatDivisionStanding(
  rank: string | number | null | undefined,
  divisionName: string | null | undefined,
): string | null {
  const ord = formatOrdinalRank(rank);
  const div = (divisionName ?? "").trim();
  if (ord && div) return `${ord} ${div}`;
  if (ord) return ord;
  if (div) return div;
  return null;
}

export function formatStreak(team: StandingsTeam): string {
  const code = team.streakCode ?? team.streak?.streakCode;
  if (code) return code;
  const st = team.streak;
  if (!st?.streakNumber) return "—";
  const letter = st.streakType?.toLowerCase().startsWith("w") ? "W" : "L";
  return `${letter}${st.streakNumber}`;
}
