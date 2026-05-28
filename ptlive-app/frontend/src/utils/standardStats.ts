export type StandardStatFormat = "int" | "rate" | "era" | "ip";

export interface StandardStatColumn {
  key: string;
  label: string;
  format: StandardStatFormat;
}

export const STANDARD_BATTING_COLUMNS: StandardStatColumn[] = [
  { key: "g", label: "G", format: "int" },
  { key: "pa", label: "PA", format: "int" },
  { key: "ab", label: "AB", format: "int" },
  { key: "r", label: "R", format: "int" },
  { key: "h", label: "H", format: "int" },
  { key: "2b", label: "2B", format: "int" },
  { key: "3b", label: "3B", format: "int" },
  { key: "hr", label: "HR", format: "int" },
  { key: "rbi", label: "RBI", format: "int" },
  { key: "bb", label: "BB", format: "int" },
  { key: "so", label: "SO", format: "int" },
  { key: "sb", label: "SB", format: "int" },
  { key: "cs", label: "CS", format: "int" },
  { key: "hbp", label: "HBP", format: "int" },
  { key: "avg", label: "AVG", format: "rate" },
  { key: "obp", label: "OBP", format: "rate" },
  { key: "slg", label: "SLG", format: "rate" },
  { key: "ops", label: "OPS", format: "rate" },
];

export const STANDARD_PITCHING_COLUMNS: StandardStatColumn[] = [
  { key: "bf", label: "BF", format: "int" },
  { key: "w", label: "W", format: "int" },
  { key: "l", label: "L", format: "int" },
  { key: "era", label: "ERA", format: "era" },
  { key: "g", label: "G", format: "int" },
  { key: "gs", label: "GS", format: "int" },
  { key: "sv", label: "SV", format: "int" },
  { key: "ip", label: "IP", format: "ip" },
  { key: "h", label: "H", format: "int" },
  { key: "r", label: "R", format: "int" },
  { key: "er", label: "ER", format: "int" },
  { key: "hr", label: "HR", format: "int" },
  { key: "bb", label: "BB", format: "int" },
  { key: "so", label: "SO", format: "int" },
  { key: "whip", label: "WHIP", format: "era" },
];

export function formatStandardStat(value: unknown, format: StandardStatFormat): string {
  if (value == null || value === "") return "—";
  if (format === "ip") return String(value);

  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return String(value);

  switch (format) {
    case "int":
      return String(Math.round(n));
    case "rate":
      return n.toFixed(3).replace(/^0(?=\.)/, "");
    case "era":
      return n.toFixed(2);
    default:
      return String(n);
  }
}

export function hasStandardStats(stats: Record<string, unknown> | undefined | null): boolean {
  if (!stats) return false;
  return Object.values(stats).some((v) => v != null && v !== "" && v !== 0);
}
