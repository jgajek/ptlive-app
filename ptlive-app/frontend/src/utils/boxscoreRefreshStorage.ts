import type { BoxscoreAutoRefreshInterval } from "../hooks/useBoxscoreRefresh";

const STORAGE_KEY = "ptlive-boxscore-auto-refresh";

const VALID: BoxscoreAutoRefreshInterval[] = ["never", "15s", "1m", "5m"];

export function loadBoxscoreAutoRefresh(): BoxscoreAutoRefreshInterval {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw && VALID.includes(raw as BoxscoreAutoRefreshInterval)) {
      return raw as BoxscoreAutoRefreshInterval;
    }
  } catch {
    /* ignore */
  }
  return "never";
}

export function saveBoxscoreAutoRefresh(
  interval: BoxscoreAutoRefreshInterval,
): void {
  try {
    localStorage.setItem(STORAGE_KEY, interval);
  } catch {
    /* ignore */
  }
}
