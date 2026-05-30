import {
  fetchCacheVersion,
  fetchPlayerCards,
  fetchRosterBuilder,
} from "../api/client";
import type {
  CacheVersionResponse,
  PlayerCardsListResponse,
  RosterBuilderResponse,
} from "../types";
import type { RosterSlot } from "./rosterRules";
import { idbGet, idbSet } from "./indexedDbStore";

/** Bump when cached payload shapes change. */
export const DATA_CACHE_SCHEMA = 1;

interface CacheEnvelope<T> {
  schema: number;
  version: string;
  storedAt: number;
  payload: T;
}

const versionCache: { at: number; value: CacheVersionResponse | null } = {
  at: 0,
  value: null,
};
const VERSION_TTL_MS = 30_000;
const rosterBuilderInflight = new Map<string, Promise<RosterBuilderResponse>>();

async function getCacheVersions(
  forceRefresh = false,
): Promise<CacheVersionResponse> {
  const now = Date.now();
  if (
    !forceRefresh &&
    versionCache.value &&
    now - versionCache.at < VERSION_TTL_MS
  ) {
    return versionCache.value;
  }
  const value = await fetchCacheVersion();
  versionCache.at = now;
  versionCache.value = value;
  return value;
}

function playerCardsCacheKey(season: number): string {
  return `player-cards:v${DATA_CACHE_SCHEMA}:${season}`;
}

function rosterBuilderCacheKey(
  season: number,
  days: number,
  slot?: RosterSlot,
): string {
  const slotPart = slot ?? "base";
  return `roster-builder:v${DATA_CACHE_SCHEMA}:${season}:${days}:${slotPart}`;
}

async function readEnvelope<T>(key: string): Promise<CacheEnvelope<T> | undefined> {
  return idbGet<CacheEnvelope<T>>(key);
}

async function writeEnvelope<T>(
  key: string,
  version: string,
  payload: T,
): Promise<void> {
  await idbSet<CacheEnvelope<T>>(key, {
    schema: DATA_CACHE_SCHEMA,
    version,
    storedAt: Date.now(),
    payload,
  });
}

export interface CachedLoadOptions<T> {
  onCached?: (payload: T) => void;
  forceRefresh?: boolean;
}

export async function loadPlayerCardsCached(
  options: CachedLoadOptions<PlayerCardsListResponse> = {},
): Promise<PlayerCardsListResponse> {
  const versions = await getCacheVersions(options.forceRefresh);
  const season = versions.season;
  const key = playerCardsCacheKey(season);
  const version = versions.player_cards;

  if (!options.forceRefresh) {
    const hit = await readEnvelope<PlayerCardsListResponse>(key);
    if (
      hit &&
      hit.schema === DATA_CACHE_SCHEMA &&
      hit.version === version
    ) {
      options.onCached?.(hit.payload);
    }
  }

  const fresh = await fetchPlayerCards({ season });
  await writeEnvelope(key, version, fresh);
  return fresh;
}

export async function loadRosterBuilderCached(
  options: {
    season?: number;
    days?: number;
    slot?: RosterSlot;
  } & CachedLoadOptions<RosterBuilderResponse> = {},
): Promise<RosterBuilderResponse> {
  const days = options.days ?? 7;
  const versions = await getCacheVersions(options.forceRefresh);
  const season = options.season ?? versions.season;
  const key = rosterBuilderCacheKey(season, days, options.slot);
  const version = versions.roster_builder;
  const inflightKey = `${season}:${days}:${options.slot ?? "base"}:${options.forceRefresh ? "1" : "0"}`;

  if (!options.forceRefresh) {
    const pending = rosterBuilderInflight.get(inflightKey);
    if (pending) {
      return pending;
    }
  }

  const work = (async (): Promise<RosterBuilderResponse> => {
    if (!options.forceRefresh) {
      const hit = await readEnvelope<RosterBuilderResponse>(key);
      if (
        hit &&
        hit.schema === DATA_CACHE_SCHEMA &&
        hit.version === version
      ) {
        options.onCached?.(hit.payload);
      }
    }

    const fresh = await fetchRosterBuilder({
      season,
      days,
      slot: options.slot,
    });
    await writeEnvelope(key, version, fresh);
    return fresh;
  })();

  if (!options.forceRefresh) {
    rosterBuilderInflight.set(inflightKey, work);
  }
  try {
    return await work;
  } finally {
    rosterBuilderInflight.delete(inflightKey);
  }
}

export function clearCachedVersionMemory(): void {
  versionCache.at = 0;
  versionCache.value = null;
}
