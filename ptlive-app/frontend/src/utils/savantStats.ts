export type SavantFormat =
  | "rate"
  | "mph"
  | "num1"
  | "pct"
  | "pct1"
  | "int"
  | "era"
  | "diff"
  | "angle"
  | "dist";

export interface SavantMetricDef {
  key: string;
  label: string;
  format: SavantFormat;
  percentileKey?: string;
  valueKey?: string;
}

export interface SavantSectionDef {
  title: string;
  featured?: boolean;
  metrics: SavantMetricDef[];
}

/** One-row Statcast table column (values only — percentiles live elsewhere). */
export interface StatcastStatColumn {
  key: string;
  label: string;
  format: SavantFormat;
  /** Read a value not stored under `key` (e.g. derived Barrel %). */
  read?: (stats: Record<string, unknown>) => unknown;
}

export const STATCAST_BATTING_COLUMNS: StatcastStatColumn[] = [
  { key: "brl_percent", label: "Barrel%", format: "pct" },
  { key: "brl_pa", label: "Barrel/PA", format: "pct" },
  { key: "avg_hit_speed", label: "EV", format: "num1" },
  { key: "max_hit_speed", label: "Max EV", format: "num1" },
  { key: "avg_hit_angle", label: "LA", format: "num1" },
  { key: "anglesweetspotpercent", label: "Sweet-spot%", format: "pct" },
  { key: "est_ba", label: "xBA", format: "rate" },
  { key: "est_slg", label: "xSLG", format: "rate" },
  { key: "woba", label: "wOBA", format: "rate" },
  { key: "est_woba", label: "xwOBA", format: "rate" },
  { key: "ev95percent", label: "HardHit%", format: "pct" },
];

export const STATCAST_PITCHING_COLUMNS: StatcastStatColumn[] = [
  { key: "brl_percent", label: "Barrel%", format: "pct" },
  { key: "brl_pa", label: "Barrel/PA", format: "pct" },
  { key: "avg_hit_speed", label: "EV", format: "num1" },
  { key: "max_hit_speed", label: "Max EV", format: "num1" },
  { key: "avg_hit_angle", label: "LA", format: "num1" },
  { key: "anglesweetspotpercent", label: "Sweet-spot%", format: "pct" },
  { key: "est_ba", label: "xBA", format: "rate" },
  { key: "est_slg", label: "xSLG", format: "rate" },
  { key: "woba", label: "wOBA", format: "rate" },
  { key: "est_woba", label: "xwOBA", format: "rate" },
  { key: "ev95percent", label: "HardHit%", format: "pct" },
  { key: "era", label: "ERA", format: "era" },
  { key: "xera", label: "xERA", format: "era" },
];

/** Team roster table — expected-stats subset only. */
export const TEAM_ROSTER_STATCAST_BATTING_COLUMNS: StatcastStatColumn[] = [
  { key: "est_woba", label: "xwOBA", format: "rate" },
  { key: "est_ba", label: "xBA", format: "rate" },
  { key: "est_slg", label: "xSLG", format: "rate" },
];

export const TEAM_ROSTER_STATCAST_PITCHING_COLUMNS: StatcastStatColumn[] = [
  { key: "xera", label: "xERA", format: "era" },
];

export interface SavantPercentileMetric {
  label: string;
  percentileKey?: string;
  valueKey?: string;
  format: SavantFormat;
}

/** Batting percentile rows — order matches Baseball Savant player page. */
export const SAVANT_BATTING_PERCENTILES: SavantPercentileMetric[] = [
  { label: "xwOBA", percentileKey: "pct_xwoba", valueKey: "est_woba", format: "rate" },
  { label: "xBA", percentileKey: "pct_xba", valueKey: "est_ba", format: "rate" },
  { label: "xSLG", percentileKey: "pct_xslg", valueKey: "est_slg", format: "rate" },
  {
    label: "Avg Exit Velo",
    percentileKey: "pct_exit_velocity",
    valueKey: "avg_hit_speed",
    format: "num1",
  },
  { label: "Barrel %", percentileKey: "pct_brl_percent", valueKey: "brl_percent", format: "pct" },
  {
    label: "Hard-Hit %",
    percentileKey: "pct_hard_hit_percent",
    valueKey: "ev95percent",
    format: "pct",
  },
  {
    label: "LA Sweet-Spot %",
    valueKey: "anglesweetspotpercent",
    format: "pct",
  },
  { label: "Bat Speed", percentileKey: "pct_bat_speed", valueKey: "bat_speed", format: "num1" },
  {
    label: "Squared-Up %",
    percentileKey: "pct_squared_up_rate",
    valueKey: "squared_up_rate",
    format: "pct",
  },
  { label: "Chase %", percentileKey: "pct_chase_percent", valueKey: "chase_percent", format: "pct" },
  { label: "Whiff %", percentileKey: "pct_whiff_percent", valueKey: "whiff_percent", format: "pct" },
  { label: "K %", percentileKey: "pct_k_percent", valueKey: "k_percent", format: "pct" },
  { label: "BB %", percentileKey: "pct_bb_percent", valueKey: "bb_percent", format: "pct" },
];

/** Pitching percentile rows — order matches Baseball Savant player page. */
export const SAVANT_PITCHING_PERCENTILES: SavantPercentileMetric[] = [
  { label: "xERA", percentileKey: "pct_xera", valueKey: "xera", format: "era" },
  { label: "xBA", percentileKey: "pct_xba", valueKey: "est_ba", format: "rate" },
  {
    label: "Fastball Velo",
    percentileKey: "pct_fb_velocity",
    valueKey: "fb_velocity",
    format: "num1",
  },
  {
    label: "Avg Exit Velo",
    percentileKey: "pct_exit_velocity",
    valueKey: "avg_hit_speed",
    format: "num1",
  },
  { label: "Chase %", percentileKey: "pct_chase_percent", valueKey: "chase_percent", format: "pct" },
  { label: "Whiff %", percentileKey: "pct_whiff_percent", valueKey: "whiff_percent", format: "pct" },
  { label: "K %", percentileKey: "pct_k_percent", valueKey: "k_percent", format: "pct" },
  { label: "BB %", percentileKey: "pct_bb_percent", valueKey: "bb_percent", format: "pct" },
  { label: "Barrel %", percentileKey: "pct_brl_percent", valueKey: "brl_percent", format: "pct" },
  {
    label: "Hard-Hit %",
    percentileKey: "pct_hard_hit_percent",
    valueKey: "ev95percent",
    format: "pct",
  },
];

export function savantPercentileBand(pct: number): string {
  if (pct >= 85) return "elite";
  if (pct >= 70) return "plus";
  if (pct >= 55) return "above";
  if (pct >= 45) return "avg";
  if (pct >= 30) return "below";
  return "poor";
}

export function hasSavantPercentileData(
  stats: Record<string, unknown> | undefined | null,
  metrics: SavantPercentileMetric[],
): boolean {
  if (!stats) return false;
  return metrics.some((m) => {
    if (m.percentileKey && stats[m.percentileKey] != null) return true;
    if (m.valueKey && stats[m.valueKey] != null) return true;
    return false;
  });
}

export function savantPercentileValue(
  stats: Record<string, unknown>,
  metric: SavantPercentileMetric,
): string {
  if (!metric.valueKey) return "—";
  const raw = stats[metric.valueKey];
  if (raw == null || raw === "") return "—";
  return formatSavantStat(raw, metric.format);
}

export function savantPercentileRank(
  stats: Record<string, unknown>,
  metric: SavantPercentileMetric,
): number | null {
  if (!metric.percentileKey) return null;
  return num(stats[metric.percentileKey]);
}

export function savantPctRank(
  stats: Record<string, unknown> | null | undefined,
  percentileKey: string,
): number | null {
  if (!stats) return null;
  return num(stats[percentileKey]);
}

export function savantPctBandClass(
  pct: number | null | undefined,
  baseClass = "savant-stat-cell",
): string {
  if (pct == null || !Number.isFinite(pct)) return baseClass;
  return `${baseClass} ${baseClass}--${savantPercentileBand(pct)}`;
}

export function savantPctBandSuffix(
  pct: number | null | undefined,
  prefix: string,
): string {
  if (pct == null || !Number.isFinite(pct)) return prefix;
  return `${prefix} ${prefix}--${savantPercentileBand(pct)}`;
}

/** Continuous blue (0) → red (100) text color for roster pool percentile stats. */
export function percentileColorStyle(
  pct: number | null | undefined,
): { color: string } | undefined {
  if (pct == null || !Number.isFinite(pct)) return undefined;
  const t = Math.max(0, Math.min(100, pct)) / 100;
  const hue = 220 * (1 - t);
  const lightness = 32 + t * 8;
  return { color: `hsl(${hue.toFixed(1)}, 72%, ${lightness.toFixed(1)}%)` };
}

function num(v: unknown): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

export function statcastCellValue(
  stats: Record<string, unknown>,
  col: StatcastStatColumn,
): string {
  const raw = col.read ? col.read(stats) : stats[col.key];
  if (col.format === "int" && (raw === 0 || raw === "0")) return "0";
  return formatSavantStat(raw, col.format);
}

export function hasStatcastValues(stats: Record<string, unknown> | undefined | null): boolean {
  if (!stats) return false;
  const cols = [...STATCAST_BATTING_COLUMNS, ...STATCAST_PITCHING_COLUMNS];
  return cols.some((col) => {
    const raw = col.read ? col.read(stats) : stats[col.key];
    return raw != null && raw !== "";
  });
}

export function savantPercentileTier(pct: number | null): string {
  if (pct == null) return "none";
  if (pct >= 90) return "elite";
  if (pct >= 75) return "plus";
  if (pct >= 50) return "avg";
  if (pct >= 25) return "below";
  return "poor";
}

export function formatSavantStat(value: unknown, format: SavantFormat): string {
  if (value == null || value === "") return "—";
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return String(value);

  switch (format) {
    case "rate":
      return n.toFixed(3).replace(/^0(?=\.)/, "");
    case "mph":
      return `${n.toFixed(1)} mph`;
    case "num1":
      return n.toFixed(1);
    case "pct":
      return `${n.toFixed(1)}%`;
    case "pct1":
      return `${n.toFixed(1)}%`;
    case "int":
      return String(Math.round(n));
    case "era":
      return n.toFixed(2);
    case "diff":
      return (n >= 0 ? "+" : "") + n.toFixed(3);
    case "angle":
      return `${n.toFixed(1)}°`;
    case "dist":
      return `${Math.round(n)} ft`;
    default:
      return String(n);
  }
}

export function savantBatterSections(stats: Record<string, unknown>): SavantSectionDef[] {
  void stats;
  return [
    {
      title: "Percentile ranks",
      featured: true,
      metrics: [
        { key: "xwoba", label: "xwOBA", format: "rate", percentileKey: "pct_xwoba", valueKey: "est_woba" },
        {
          key: "exit_velocity",
          label: "Exit velocity",
          format: "mph",
          percentileKey: "pct_exit_velocity",
          valueKey: "avg_hit_speed",
        },
        { key: "brl", label: "Barrel %", format: "pct", percentileKey: "pct_brl", valueKey: "brl_percent" },
        {
          key: "hard_hit_percent",
          label: "Hard hit %",
          format: "pct",
          percentileKey: "pct_hard_hit_percent",
          valueKey: "ev95percent",
        },
      ],
    },
    {
      title: "Expected vs actual",
      metrics: [
        { key: "est_woba", label: "xwOBA", format: "rate" },
        { key: "woba", label: "wOBA", format: "rate" },
        { key: "est_woba_minus_woba_diff", label: "xwOBA − wOBA", format: "diff" },
        { key: "est_ba", label: "xBA", format: "rate" },
        { key: "ba", label: "BA", format: "rate" },
        { key: "est_slg", label: "xSLG", format: "rate" },
        { key: "slg", label: "SLG", format: "rate" },
      ],
    },
    {
      title: "Contact quality",
      metrics: [
        { key: "avg_hit_speed", label: "Avg exit velo", format: "mph" },
        { key: "max_hit_speed", label: "Max exit velo", format: "mph" },
        { key: "barrels", label: "Barrels", format: "int" },
        { key: "brl_pa", label: "Barrel/PA", format: "pct" },
        { key: "brl_percent", label: "Barrel %", format: "pct" },
        { key: "ev95plus", label: "95+ mph hits", format: "int" },
        { key: "squared_up_rate", label: "Squared up %", format: "pct" },
        { key: "avg_hit_angle", label: "Launch angle", format: "angle" },
        { key: "anglesweetspotpercent", label: "Sweet-spot %", format: "pct" },
      ],
    },
    {
      title: "Plate discipline & athleticism",
      metrics: [
        { key: "k_percent", label: "K%", format: "pct", percentileKey: "pct_k_percent" },
        { key: "bb_percent", label: "BB%", format: "pct", percentileKey: "pct_bb_percent" },
        { key: "chase_percent", label: "Chase%", format: "pct", percentileKey: "pct_chase_percent" },
        { key: "whiff_percent", label: "Whiff%", format: "pct", percentileKey: "pct_whiff_percent" },
        { key: "bat_speed", label: "Bat speed", format: "mph", percentileKey: "pct_bat_speed" },
        { key: "sprint_speed", label: "Sprint speed", format: "mph", percentileKey: "pct_sprint_speed" },
        { key: "arm_strength", label: "Arm strength", format: "mph", percentileKey: "pct_arm_strength" },
      ],
    },
  ];
}

export function savantPitcherSections(stats: Record<string, unknown>): SavantSectionDef[] {
  void stats;
  return [
    {
      title: "Percentile ranks",
      featured: true,
      metrics: [
        { key: "xera", label: "xERA", format: "era", percentileKey: "pct_xera", valueKey: "xera" },
        { key: "k_percent", label: "K%", format: "pct", percentileKey: "pct_k_percent" },
        { key: "whiff_percent", label: "Whiff%", format: "pct", percentileKey: "pct_whiff_percent" },
        {
          key: "exit_velocity",
          label: "Exit velo against",
          format: "mph",
          percentileKey: "pct_exit_velocity",
          valueKey: "avg_hit_speed",
        },
      ],
    },
    {
      title: "Run prevention",
      metrics: [
        { key: "era", label: "ERA", format: "era" },
        { key: "era_minus_xera_diff", label: "ERA − xERA", format: "diff" },
        { key: "woba", label: "wOBA against", format: "rate" },
        { key: "est_woba", label: "xwOBA against", format: "rate" },
        { key: "est_woba_minus_woba_diff", label: "xwOBA − wOBA", format: "diff" },
        { key: "ba", label: "BA against", format: "rate" },
        { key: "est_ba", label: "xBA against", format: "rate" },
      ],
    },
    {
      title: "Contact allowed",
      metrics: [
        { key: "avg_hit_speed", label: "Avg exit velo", format: "mph" },
        { key: "max_hit_speed", label: "Max exit velo", format: "mph" },
        { key: "hard_hit_percent", label: "Hard hit %", format: "pct", valueKey: "ev95percent", percentileKey: "pct_hard_hit_percent" },
        { key: "barrels", label: "Barrels allowed", format: "int" },
        { key: "brl_pa", label: "Barrel/PA", format: "pct" },
        { key: "brl_percent", label: "Barrel %", format: "pct" },
        { key: "avg_hit_angle", label: "Launch angle", format: "angle" },
      ],
    },
    {
      title: "Stuff & command",
      metrics: [
        { key: "bb_percent", label: "BB%", format: "pct", percentileKey: "pct_bb_percent" },
        { key: "chase_percent", label: "Chase%", format: "pct", percentileKey: "pct_chase_percent" },
        { key: "fb_velocity", label: "FB velocity", format: "mph", percentileKey: "pct_fb_velocity" },
        { key: "fb_spin", label: "FB spin", format: "int", percentileKey: "pct_fb_spin" },
        { key: "curve_spin", label: "Curve spin", format: "int", percentileKey: "pct_curve_spin" },
        { key: "pa", label: "PA faced", format: "int" },
      ],
    },
  ];
}
