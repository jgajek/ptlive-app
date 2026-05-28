import { useEffect, useState } from "react";
import { fetchPlayerCardByMlbam } from "../api/client";
import type { PlayerCardDetailResponse } from "../types";

export function usePlayerCardDetail(mlbamId: number | null) {
  const [data, setData] = useState<PlayerCardDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (mlbamId == null) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchPlayerCardByMlbam(mlbamId)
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
  }, [mlbamId]);

  return { data, loading, error };
}
