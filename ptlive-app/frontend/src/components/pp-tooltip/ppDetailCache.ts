import type { CardPpDetailResponse } from "../../types";

const detailCache = new Map<string, CardPpDetailResponse>();

export function ppDetailCacheKey(
  cardId: number,
  slot: string,
  date?: string,
  gamePk?: number,
) {
  return `${cardId}:${slot}:${date ?? ""}:${gamePk ?? ""}`;
}

export function getCachedPpDetail(key: string): CardPpDetailResponse | undefined {
  return detailCache.get(key);
}

export function setCachedPpDetail(key: string, detail: CardPpDetailResponse) {
  detailCache.set(key, detail);
}

export function clearPpDetailCache() {
  detailCache.clear();
}
