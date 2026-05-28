import type { RosterBuilderSlate } from "../types";

export function formatSlateDateLabel(iso: string): string {
  const d = new Date(`${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function formatEtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    timeZone: "America/New_York",
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

export function formatCountdown(ms: number): string {
  if (ms <= 0) return "0:00";
  const totalSec = Math.ceil(ms / 1000);
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function slateAdvanceLabel(slate: RosterBuilderSlate): string | null {
  if (!slate.is_next_slate) return null;
  switch (slate.advance_reason) {
    case "past_anchor_cutoff":
    case "past_cutoff":
      return "Today's lineup lock passed — building for the next slate";
    case "slate_complete":
      return "Today's slate is complete — building for the next slate";
    case "no_games":
      return "No games on the scoring slate — using the next scheduled slate";
    case "no_start_times":
      return "Start times unavailable — using the next scheduled slate";
    default:
      return "Building for the next slate";
  }
}

export function msUntilCutoff(slate: RosterBuilderSlate, nowMs: number): number {
  if (!slate.cutoff_at) return 0;
  const cutoff = new Date(slate.cutoff_at).getTime();
  if (Number.isNaN(cutoff)) return 0;
  return Math.max(0, cutoff - nowMs);
}
