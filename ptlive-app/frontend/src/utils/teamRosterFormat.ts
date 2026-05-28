export function formatTeamRosterBatSide(code: string | null | undefined): string {
  const c = (code ?? "").trim().toUpperCase();
  if (c === "R" || c === "L" || c === "S") return c;
  return "—";
}

export function formatTeamRosterThrowSide(code: string | null | undefined): string {
  const c = (code ?? "").trim().toUpperCase();
  if (c === "R" || c === "L") return c;
  return "—";
}
