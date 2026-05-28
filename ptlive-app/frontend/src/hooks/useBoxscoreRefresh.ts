import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchBoxscoreRefreshStatus,
  refreshBoxscores,
} from "../api/client";
import type { BoxscoreRefreshResponse } from "../types";

export type BoxscoreAutoRefreshInterval = "never" | "15s" | "1m" | "5m";

export const BOXSCORE_AUTO_REFRESH_MS: Record<
  BoxscoreAutoRefreshInterval,
  number | null
> = {
  never: null,
  "15s": 15_000,
  "1m": 60_000,
  "5m": 300_000,
};

const POLL_MS = 2000;
const AUTO_REFRESH_RETRY_MS = 1000;

function msSinceLastUpdate(lastUpdated: string | null): number | null {
  if (!lastUpdated) return null;
  const t = new Date(lastUpdated).getTime();
  if (Number.isNaN(t)) return null;
  return Date.now() - t;
}

function delayUntilAutoRefresh(
  autoRefreshMs: number,
  lastUpdated: string | null,
): number {
  const elapsed = msSinceLastUpdate(lastUpdated);
  if (elapsed == null) return autoRefreshMs;
  return Math.max(0, autoRefreshMs - elapsed);
}

export function useBoxscoreRefresh(options?: {
  onComplete?: () => void;
  autoRefreshInterval?: BoxscoreAutoRefreshInterval;
}) {
  const [refreshing, setRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const refreshingRef = useRef(false);
  const pollingRef = useRef(false);
  const pollTimerRef = useRef<number | null>(null);
  const autoRefreshTimerRef = useRef<number | null>(null);
  const onCompleteRef = useRef(options?.onComplete);
  onCompleteRef.current = options?.onComplete;

  const clearPollTimer = useCallback(() => {
    if (pollTimerRef.current != null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const clearAutoRefreshTimer = useCallback(() => {
    if (autoRefreshTimerRef.current != null) {
      window.clearTimeout(autoRefreshTimerRef.current);
      autoRefreshTimerRef.current = null;
    }
  }, []);

  const finishRefresh = useCallback(() => {
    const wasRefreshing = refreshingRef.current;
    refreshingRef.current = false;
    pollingRef.current = false;
    clearPollTimer();
    setRefreshing(false);
    if (wasRefreshing) onCompleteRef.current?.();
  }, [clearPollTimer]);

  const applyStatus = useCallback((st: BoxscoreRefreshResponse) => {
    if (st.last_updated) setLastUpdated(st.last_updated);
    if (st.running) {
      if (!refreshingRef.current) {
        refreshingRef.current = true;
        setRefreshing(true);
      }
      return true;
    }
    if (refreshingRef.current) finishRefresh();
    return false;
  }, [finishRefresh]);

  const pollOnce = useRef<() => void>(() => {});
  pollOnce.current = () => {
    if (!pollingRef.current) return;
    fetchBoxscoreRefreshStatus()
      .then((st) => {
        if (!pollingRef.current) return;
        const stillRunning = applyStatus(st);
        if (stillRunning) {
          pollTimerRef.current = window.setTimeout(() => pollOnce.current(), POLL_MS);
        }
      })
      .catch(() => {
        if (pollingRef.current) finishRefresh();
      });
  };

  const startPolling = useCallback(() => {
    if (pollingRef.current) return;
    pollingRef.current = true;
    refreshingRef.current = true;
    setRefreshing(true);
    clearPollTimer();
    pollOnce.current();
  }, [clearPollTimer]);

  const loadStatus = useCallback(async () => {
    const st = await fetchBoxscoreRefreshStatus();
    applyStatus(st);
    return st;
  }, [applyStatus]);

  useEffect(() => {
    loadStatus()
      .then((st) => {
        if (st.running) startPolling();
      })
      .catch(() => {});
  }, [loadStatus, startPolling]);

  useEffect(() => () => clearPollTimer(), [clearPollTimer]);

  const onRefresh = useCallback(() => {
    if (refreshingRef.current || pollingRef.current) {
      fetchBoxscoreRefreshStatus()
        .then((st) => {
          if (st.running) startPolling();
          else if (st.last_updated) setLastUpdated(st.last_updated);
        })
        .catch(() => {});
      return;
    }
    refreshingRef.current = true;
    setRefreshing(true);
    refreshBoxscores()
      .then((r) => {
        if (r.status === "running" || r.status === "started") {
          startPolling();
          return;
        }
        return loadStatus().then((st) => {
          if (!st.running) {
            refreshingRef.current = false;
            setRefreshing(false);
            onCompleteRef.current?.();
          }
        });
      })
      .catch(() => {
        refreshingRef.current = false;
        setRefreshing(false);
        loadStatus().catch(() => {});
      });
  }, [loadStatus, startPolling]);

  const onRefreshRef = useRef(onRefresh);
  onRefreshRef.current = onRefresh;

  const autoRefreshMs =
    BOXSCORE_AUTO_REFRESH_MS[options?.autoRefreshInterval ?? "never"];

  const runAutoRefreshCheck = useRef<() => void>(() => {});

  runAutoRefreshCheck.current = () => {
    if (!autoRefreshMs) return;

    if (refreshingRef.current || pollingRef.current) {
      autoRefreshTimerRef.current = window.setTimeout(
        () => runAutoRefreshCheck.current(),
        AUTO_REFRESH_RETRY_MS,
      );
      return;
    }

    fetchBoxscoreRefreshStatus()
      .then((st) => {
        if (st.last_updated) setLastUpdated(st.last_updated);
        if (st.running) {
          startPolling();
          return;
        }
        const elapsed = msSinceLastUpdate(st.last_updated ?? null);
        if (elapsed == null) {
          autoRefreshTimerRef.current = window.setTimeout(
            () => runAutoRefreshCheck.current(),
            autoRefreshMs,
          );
          return;
        }
        if (elapsed >= autoRefreshMs) {
          onRefreshRef.current();
          return;
        }
        autoRefreshTimerRef.current = window.setTimeout(
          () => runAutoRefreshCheck.current(),
          autoRefreshMs - elapsed,
        );
      })
      .catch(() => {
        autoRefreshTimerRef.current = window.setTimeout(
          () => runAutoRefreshCheck.current(),
          autoRefreshMs,
        );
      });
  };

  useEffect(() => {
    clearAutoRefreshTimer();
    if (!autoRefreshMs) return;

    const delay = delayUntilAutoRefresh(autoRefreshMs, lastUpdated);
    autoRefreshTimerRef.current = window.setTimeout(
      () => runAutoRefreshCheck.current(),
      delay,
    );

    return clearAutoRefreshTimer;
  }, [autoRefreshMs, lastUpdated, clearAutoRefreshTimer]);

  return {
    refreshing,
    lastUpdated,
    onRefresh,
    loadStatus,
  };
}
