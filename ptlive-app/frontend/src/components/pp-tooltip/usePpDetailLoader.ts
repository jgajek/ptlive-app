import { useCallback, useRef, useState } from "react";
import { fetchCardPpDetail } from "../../api/client";
import type { CardPpDetailResponse } from "../../types";
import {
  getCachedPpDetail,
  ppDetailCacheKey,
  setCachedPpDetail,
} from "./ppDetailCache";

export function usePpDetailLoader(
  cardId: number,
  slot: string,
  scoringDate?: string,
  gamePk?: number,
) {
  const hoverRef = useRef(false);
  const loadGenRef = useRef(0);
  const [detail, setDetail] = useState<CardPpDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(() => {
    if (!cardId || !slot) return;

    const key = ppDetailCacheKey(cardId, slot, scoringDate, gamePk);
    const cached = getCachedPpDetail(key);
    if (cached) {
      setDetail(cached);
      setLoading(false);
      return;
    }

    const gen = ++loadGenRef.current;
    setLoading(true);
    fetchCardPpDetail(cardId, { slot, date: scoringDate, gamePk })
      .then((d) => {
        if (!hoverRef.current || gen !== loadGenRef.current) return;
        setCachedPpDetail(key, d);
        setDetail(d);
      })
      .catch(() => {
        if (!hoverRef.current || gen !== loadGenRef.current) return;
        setDetail(null);
      })
      .finally(() => {
        if (!hoverRef.current || gen !== loadGenRef.current) return;
        setLoading(false);
      });
  }, [cardId, slot, scoringDate, gamePk]);

  const onOpen = useCallback(() => {
    hoverRef.current = true;
    load();
  }, [load]);

  const onClose = useCallback(() => {
    hoverRef.current = false;
    loadGenRef.current += 1;
    setLoading(false);
  }, []);

  return { detail, loading, onOpen, onClose };
}
