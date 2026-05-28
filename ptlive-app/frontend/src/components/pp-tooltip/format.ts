export function formatPpPart(v: number): string {
  const r = Math.round(v * 10) / 10;
  return Number.isInteger(r) ? String(r) : r.toFixed(1);
}

export function statCountValue(
  counts: Record<string, number | string> | undefined,
  key: string,
): number | string | null {
  const raw = counts?.[key];
  if (raw == null || raw === "") return null;
  if (typeof raw === "number" && raw === 0) return null;
  return raw;
}

export function formatStatCount(value: number | string | null): string {
  if (value == null) return "—";
  if (typeof value === "string") return value;
  return Number.isInteger(value) ? String(value) : String(value);
}

export function formatCalendarDay(iso: string): { weekday: string; date: string } {
  const d = new Date(`${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) {
    const [y, m, day] = iso.split("-");
    return { weekday: "—", date: y && m && day ? `${Number(m)}/${Number(day)}` : iso };
  }
  return {
    weekday: d.toLocaleDateString(undefined, { weekday: "short" }),
    date: d.toLocaleDateString(undefined, { month: "numeric", day: "numeric" }),
  };
}
