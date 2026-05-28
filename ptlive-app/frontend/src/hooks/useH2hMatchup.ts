import { useEffect, useState } from "react";
import { fetchH2hMatchup } from "../api/client";
import type { H2hMatchupResponse } from "../types";

export function useH2hMatchup(
  hitterMlbamId: number | null,
  pitcherMlbamId: number | null,
  season?: number,
) {
  const [data, setData] = useState<H2hMatchupResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (hitterMlbamId == null || pitcherMlbamId == null) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchH2hMatchup(hitterMlbamId, pitcherMlbamId, season)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((e: Error) => {
        if (!cancelled) {
          setData(null);
          setError(e.message);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [hitterMlbamId, pitcherMlbamId, season]);

  return { data, loading, error };
}
