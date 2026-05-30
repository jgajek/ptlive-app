import type {
  BoxscoreRefreshResponse,
  CrosswalkRefreshStartResponse,
  CardPpDetailResponse,
  DailyPpResponse,
  SavantSyncStartResponse,
  MlbSyncStartResponse,
  OddsApiBudgetResponse,
  OddsApiFetchStartResponse,
  OddsApiKeySaveResponse,
  LeaderboardResponse,
  PlayerCardDetailResponse,
  PlayerCardsListResponse,
  ProjectionsMetaResponse,
  BullpensResponse,
  CacheVersionResponse,
  ProbableSpResponse,
  ProjectionsRefreshResponse,
  ProjectionsResponse,
  ProjectionsStatusResponse,
  RosterBuilderResponse,
  RosterOptimizeResponse,
  RosterOptimizerStatus,
  SaveRosterResponse,
  RosterDailyPpResponse,
  StandingsResponse,
  SyncStatusResponse,
  H2hMatchupResponse,
  TeamDetailResponse,
  TheBatxImportResult,
  RotowireImportResult,
} from "../types";
import type { RosterSlot } from "../utils/rosterRules";

const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  const text = await res.text();
  if (!res.ok) {
    let msg = res.statusText;
    if (res.status === 413) {
      msg = "Upload too large for the server (HTTP 413). Retry after rebuilding the web container.";
    }
    if (text) {
      try {
        const body = JSON.parse(text) as {
          detail?: string | { message?: string; violations?: string[] };
        };
        if (body.detail) {
          if (typeof body.detail === "string") {
            msg = body.detail;
          } else if (typeof body.detail === "object" && body.detail.violations?.length) {
            msg = body.detail.violations.join(" · ");
          } else if (typeof body.detail === "object" && body.detail.message) {
            msg = body.detail.message;
          }
        }
      } catch {
        if (text.length < 500) msg = text;
      }
    }
    throw new Error(msg);
  }
  if (!text) {
    return undefined as T;
  }
  return JSON.parse(text) as T;
}

async function get<T>(path: string): Promise<T> {
  return request<T>(path);
}

export function fetchCacheVersion() {
  return get<CacheVersionResponse>("/api/cache/version");
}

export function fetchStandings(season?: number) {
  const q = season ? `?season=${season}` : "";
  return get<StandingsResponse>(`/api/standings${q}`);
}

export function fetchTeamDetail(mlbTeamId: number) {
  return get<TeamDetailResponse>(`/api/teams/${mlbTeamId}`);
}

export interface PlayerCardsQuery {
  season?: number;
  q?: string;
  tier?: string;
  position_label?: string;
  franchise?: string;
  mlb_team_id?: number;
  has_mlbam?: boolean;
}

export function fetchPlayerCards(params: PlayerCardsQuery = {}) {
  const sp = new URLSearchParams();
  if (params.season != null) sp.set("season", String(params.season));
  if (params.q) sp.set("q", params.q);
  if (params.tier) sp.set("tier", params.tier);
  if (params.position_label) sp.set("position_label", params.position_label);
  if (params.franchise) sp.set("franchise", params.franchise);
  if (params.mlb_team_id != null) sp.set("mlb_team_id", String(params.mlb_team_id));
  if (params.has_mlbam != null) sp.set("has_mlbam", String(params.has_mlbam));
  const q = sp.toString();
  return get<PlayerCardsListResponse>(`/api/player-cards${q ? `?${q}` : ""}`);
}

export function fetchPlayerCardDetail(cardId: number, season?: number) {
  const q = season ? `?season=${season}` : "";
  return get<PlayerCardDetailResponse>(`/api/player-cards/${cardId}${q}`);
}

export function fetchPlayerCardByMlbam(mlbamId: number, season?: number) {
  const q = season ? `?season=${season}` : "";
  return get<PlayerCardDetailResponse>(`/api/player-cards/by-mlbam/${mlbamId}${q}`);
}

export function fetchH2hMatchup(
  hitterMlbamId: number,
  pitcherMlbamId: number,
  season?: number,
) {
  const sp = new URLSearchParams({
    hitter_mlbam_id: String(hitterMlbamId),
    pitcher_mlbam_id: String(pitcherMlbamId),
  });
  if (season != null) sp.set("season", String(season));
  return get<H2hMatchupResponse>(`/api/h2h/matchup?${sp}`);
}

export function fetchSyncStatus() {
  return get<SyncStatusResponse>("/api/sync/status");
}

export function fetchLeaderboard(options?: {
  assignments?: Record<string, number>;
  use_saved_roster?: boolean;
  date?: string;
}) {
  return request<LeaderboardResponse>("/api/leaderboard", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      assignments: options?.assignments ?? null,
      use_saved_roster: options?.use_saved_roster ?? true,
      date: options?.date ?? null,
    }),
  });
}

export function saveRosterForSlate(
  slateDate: string,
  assignments: Record<string, number>,
) {
  return request<SaveRosterResponse>("/api/roster/builder/saved-roster", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slate_date: slateDate, assignments }),
  });
}

export function fetchProjectionsMeta() {
  return get<ProjectionsMetaResponse>("/api/projections/meta");
}

export function fetchProjectionsStatus() {
  return get<ProjectionsStatusResponse>("/api/projections/status");
}

export function fetchProjections(options: {
  slot: RosterSlot;
  include_partial?: boolean;
  date?: string;
  season?: number;
}) {
  const params = new URLSearchParams();
  params.set("slot", options.slot);
  if (options.include_partial) params.set("include_partial", "true");
  if (options.date) params.set("date", options.date);
  if (options.season != null) params.set("season", String(options.season));
  return get<ProjectionsResponse>(`/api/projections?${params}`);
}

export function fetchProbableSp(options?: { date?: string; season?: number }) {
  const params = new URLSearchParams();
  if (options?.date) params.set("date", options.date);
  if (options?.season != null) params.set("season", String(options.season));
  const q = params.toString();
  return get<ProbableSpResponse>(
    `/api/projections/probable-sp${q ? `?${q}` : ""}`,
  );
}

export function fetchBullpens(options?: { date?: string; season?: number }) {
  const params = new URLSearchParams();
  if (options?.date) params.set("date", options.date);
  if (options?.season != null) params.set("season", String(options.season));
  const q = params.toString();
  return get<BullpensResponse>(
    `/api/projections/bullpens${q ? `?${q}` : ""}`,
  );
}

export function refreshProjections(options?: {
  date_iso?: string;
  include_alts?: boolean;
  api_key?: string;
}) {
  const key = options?.api_key?.trim();
  return request<ProjectionsRefreshResponse>("/api/projections/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      date_iso: options?.date_iso ?? null,
      include_alts: options?.include_alts ?? true,
      ...(key ? { api_key: key } : {}),
    }),
  });
}

export function fetchRosterOptimizerStatus() {
  return get<RosterOptimizerStatus>("/api/roster/builder/optimizer/status");
}

export function optimizeRosterBuilder(options: {
  projection_source: "batx" | "rotowire" | "odds";
  rp_max_rating?: number;
}) {
  return request<RosterOptimizeResponse>(
    "/api/roster/builder/optimize",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        projection_source: options.projection_source,
        rp_max_rating: options.rp_max_rating ?? 79,
      }),
    },
  );
}

export function fetchRosterBuilder(options?: {
  season?: number;
  days?: number;
  slot?: RosterSlot;
}) {
  const params = new URLSearchParams();
  if (options?.season != null) params.set("season", String(options.season));
  if (options?.days != null) params.set("days", String(options.days));
  if (options?.slot) params.set("slot", options.slot);
  const q = params.toString();
  return get<RosterBuilderResponse>(`/api/roster/builder${q ? `?${q}` : ""}`);
}

export function fetchDailyPp(slot: RosterSlot, assignments?: Record<string, number>) {
  return request<DailyPpResponse>("/api/roster/builder/daily-pp", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slot, assignments: assignments ?? null }),
  });
}

export function fetchRosterDailyPp(assignments: Record<string, number>) {
  return request<RosterDailyPpResponse>("/api/roster/builder/roster-daily-pp", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assignments }),
  });
}

export function fetchCardPpDetail(
  cardId: number,
  options?: { slot?: string; date?: string; gamePk?: number },
) {
  const params = new URLSearchParams({ card_id: String(cardId) });
  if (options?.slot) params.set("slot", options.slot);
  if (options?.date) params.set("date", options.date);
  if (options?.gamePk != null) params.set("game_pk", String(options.gamePk));
  return get<CardPpDetailResponse>(
    `/api/roster/builder/card-pp-detail?${params.toString()}`,
  );
}

export function refreshBoxscores() {
  return request<BoxscoreRefreshResponse>("/api/roster/builder/refresh-boxscores", {
    method: "POST",
  });
}

export function fetchBoxscoreRefreshStatus() {
  return get<BoxscoreRefreshResponse>("/api/roster/builder/refresh-boxscores/status");
}

export function triggerCrosswalkRefresh() {
  return request<CrosswalkRefreshStartResponse>("/api/sync/crosswalk/refresh", {
    method: "POST",
  });
}

export function triggerMlbSync(
  job: string,
  options?: { force_boxscores?: boolean },
) {
  return request<MlbSyncStartResponse>("/api/sync/mlb", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      job,
      force_boxscores: options?.force_boxscores ?? false,
    }),
  });
}

export function triggerSavantSync(season?: number) {
  return request<SavantSyncStartResponse>("/api/sync/savant", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(season != null ? { season } : {}),
  });
}

export interface PtCardImportResult {
  status: string;
  season?: number;
  import_id?: string;
  message?: string;
  counts?: {
    seen?: number;
    added?: number;
    updated?: number;
    unchanged?: number;
    mlbam_linked?: number;
  };
}

export function importPtCardsCsv(file: File, options?: { season?: number; force?: boolean }) {
  const form = new FormData();
  form.append("file", file);
  if (options?.season != null) form.append("season", String(options.season));
  if (options?.force) form.append("force", "true");
  return request<PtCardImportResult>("/api/sync/pt-cards/import", {
    method: "POST",
    body: form,
  });
}

export function importTheBatxCsv(
  slateDate: string,
  files: { hitter?: File | null; sp?: File | null },
  options?: { season?: number; force?: boolean },
) {
  const form = new FormData();
  form.append("slate_date", slateDate);
  if (files.hitter) form.append("hitter_file", files.hitter);
  if (files.sp) form.append("sp_file", files.sp);
  if (options?.season != null) form.append("season", String(options.season));
  if (options?.force) form.append("force", "true");
  return request<TheBatxImportResult>("/api/sync/thebatx/import", {
    method: "POST",
    body: form,
  });
}

export function importRotowireCsv(
  slateDate: string,
  file: File,
  options?: { season?: number; force?: boolean },
) {
  const form = new FormData();
  form.append("slate_date", slateDate);
  form.append("file", file);
  if (options?.season != null) form.append("season", String(options.season));
  if (options?.force) form.append("force", "true");
  return request<RotowireImportResult>("/api/sync/rotowire/import", {
    method: "POST",
    body: form,
  });
}

export function saveOddsApiKey(apiKey: string) {
  return request<OddsApiKeySaveResponse>("/api/sync/odds-api/key", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export function clearOddsApiKey() {
  return request<{ status: string }>("/api/sync/odds-api/key", { method: "DELETE" });
}

export function fetchOddsApiBudget(options?: { api_key?: string }) {
  const key = options?.api_key?.trim();
  return request<OddsApiBudgetResponse>("/api/sync/odds-api/budget", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(key ? { api_key: key } : {}),
  });
}

export function triggerOddsApiFetch(options?: {
  date_iso?: string;
  include_alts?: boolean;
  api_key?: string;
}) {
  const key = options?.api_key?.trim();
  return request<OddsApiFetchStartResponse>("/api/sync/odds-api/fetch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      date_iso: options?.date_iso ?? null,
      include_alts: options?.include_alts ?? true,
      ...(key ? { api_key: key } : {}),
    }),
  });
}
