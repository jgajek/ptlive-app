/** Absolute local time plus a short relative suffix for sync cards. */

/** Short relative suffix for headers (e.g. "3m ago"). */
export function formatRelativeAgo(iso: string | null | undefined): string {
  if (!iso) return "Never";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "Never";
    const ms = Date.now() - d.getTime();
    if (ms < 0) return "just now";
    const sec = Math.floor(ms / 1000);
    if (sec < 60) return `${sec}s ago`;
    const min = Math.floor(sec / 60);
    if (min < 60) return `${min}m ago`;
    const hr = Math.floor(min / 60);
    if (hr < 48) return `${hr}h ago`;
    const day = Math.floor(hr / 24);
    return `${day}d ago`;
  } catch {
    return "Never";
  }
}

function relativeAgo(ms: number): string {
  const sec = Math.floor(ms / 1000);
  if (sec < 60) return "just now";
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min} min ago`;
  const hr = Math.floor(min / 60);
  if (hr < 48) return `${hr} h ago`;
  const day = Math.floor(hr / 24);
  if (day < 14) return `${day} d ago`;
  const wk = Math.floor(day / 7);
  return `${wk} wk ago`;
}

export function formatRefreshTime(iso: string | null | undefined): string {
  if (!iso) return "Never";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const abs = d.toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    });
    const ago = relativeAgo(Date.now() - d.getTime());
    return `${abs} (${ago})`;
  } catch {
    return iso;
  }
}
