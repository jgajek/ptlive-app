export interface StandingsTeam {
  mlb_team_id: number;
  name: string;
  location_name?: string | null;
  team_name?: string | null;
  display_name?: string | null;
  abbreviation: string | null;
  wins: number;
  losses: number;
  gamesPlayed?: number;
  winningPercentage?: string;
  gamesBack: string;
  divisionRank: string;
  leagueRank?: string;
  streak?: { streakType?: string; streakNumber?: number; streakCode?: string };
  streakCode?: string;
  runsScored?: number;
  runsAllowed?: number;
}

export interface StandingsDivision {
  division_id: number;
  division_name: string | null;
  league_short: string | null;
  teams: StandingsTeam[];
}

export interface StandingsLeague {
  league_id: number;
  league_name: string;
  divisions: StandingsDivision[];
}

export interface StandingsResponse {
  season: number;
  leagues: StandingsLeague[];
}

export interface PlayerBattingLine {
  g: number;
  pa?: number;
  ab: number;
  r: number;
  h: number;
  "2b"?: number;
  "3b"?: number;
  hr: number;
  rbi: number;
  bb: number;
  so: number;
  sb: number;
  cs?: number;
  hbp?: number;
  avg: number | null;
  obp?: number | null;
  slg?: number | null;
  ops: number | null;
}

export interface PlayerPitchingLine {
  g: number;
  gs: number;
  ip: string;
  w: number;
  l: number;
  sv: number;
  h: number;
  r: number;
  er: number;
  bb: number;
  so: number;
  hr: number;
  era: number | null;
  whip: number | null;
  fip?: number | null;
  hld?: number;
  bs?: number;
  h9?: number | null;
  hr9?: number | null;
  bb9?: number | null;
  k9?: number | null;
}

export interface RosterPlayer {
  mlbam_id: number;
  full_name: string;
  primary_position_abbr: string | null;
  brefid: string | null;
  bat_side: string | null;
  pitch_hand: string | null;
  jersey_number: string | null;
  roster_position_abbr: string | null;
  roster_status_code: string;
  roster_status_description: string | null;
  injury_note: string | null;
  is_on_injured_list: boolean;
  is_on_active_roster: boolean;
  status_date: string | null;
  batting: PlayerBattingLine | null;
  pitching: PlayerPitchingLine | null;
  /** PT Live card when crosswalked. */
  card_id?: number | null;
  tier?: string | null;
  card_value?: number | null;
  is_two_way?: boolean;
  position_label?: string | null;
  pitcher_subtype?: string | null;
  /** PP totals — same windows as player card performance panel. */
  pp_bat_period?: number;
  pp_sp_period?: number;
  pp_rp_period?: number;
  savant_batter?: RosterSavantBatterStats | null;
  savant_pitcher?: RosterSavantPitcherStats | null;
}

export interface TransactionRow {
  transaction_id: number;
  transaction_date: string;
  effective_date: string | null;
  type_code: string;
  type_desc: string | null;
  description: string;
  mlbam_id: number | null;
  player_name: string | null;
  from_team_abbr: string | null;
  to_team_abbr: string | null;
}

export interface TeamStatRanks {
  hitting?: Record<string, number>;
  pitching?: Record<string, number>;
  fielding?: Record<string, number>;
}

export interface SyncRunSummary {
  id?: string;
  sync_kind?: string;
  season?: number;
  started_at?: string;
  finished_at?: string;
  status?: string;
  rows_teams?: number;
  rows_players?: number;
  rows_roster?: number;
  rows_transactions?: number;
  rows_games?: number;
  rows_boxscores?: number;
  rows_player_lines?: number;
  watermark_date?: string | null;
  rows_batting?: number;
  rows_pitching?: number;
  rows_fielding?: number;
  error_message?: string | null;
  metadata?: Record<string, unknown> | null;
}

export interface MlbHubInventory {
  teams: number;
  players: number;
  roster_rows: number;
  transactions: number;
  games: number;
  boxscores: number;
  standard_stat_rows: number;
}

export interface MlbFetchType {
  id: string;
  label: string;
  description: string;
  sync_kinds: string[];
  cli_hint: string;
  slow?: boolean;
  hub_counts: Record<string, number>;
  last_run?: SyncRunSummary | null;
  last_success_at?: string | null;
  last_status?: string | null;
}

export interface OddsApiPropsSummary {
  total_rows: number;
  batters: number;
  batters_full: number;
  sp: number;
  sp_full: number;
  rp: number;
}

export interface OddsApiGameLinesSummary {
  games: number;
  avg_total_line: number | null;
  max_total_line: number | null;
  min_total_line: number | null;
}

export interface OddsApiStatus {
  has_api_key: boolean;
  api_key_masked: string | null;
  api_key_source: "database" | "environment" | "request" | null;
  has_stored_key?: boolean;
  has_env_key?: boolean;
  stored_key_masked?: string | null;
  env_overridden_by_stored?: boolean;
  prop_date: string;
  props_summary: OddsApiPropsSummary;
  game_lines_summary?: OddsApiGameLinesSummary;
  credits_remaining?: number | null;
  credits_used?: number | null;
  last_run?: SyncRunSummary | null;
  last_success_at?: string | null;
  last_status?: string | null;
}

export interface TheBatxImportSlot {
  import_id?: string;
  slate_key?: string;
  schedule_id?: number | null;
  rows?: number;
  superseded_prior?: number;
}

export interface TheBatxFileImportResult {
  role: "hitter" | "sp";
  status: string;
  message?: string;
  file_checksum?: string;
  slate_date?: string;
  rows_total?: number;
  rows_skipped?: number;
  imports?: TheBatxImportSlot[];
}

export interface TheBatxImportResult {
  status: string;
  season?: number;
  slate_date?: string;
  message?: string;
  files?: TheBatxFileImportResult[];
  crosswalk?: {
    mapped?: number;
    unmapped?: number;
    with_pt_card?: number;
    candidates?: number;
    unmapped_notes?: string[];
  };
}

export interface TheBatxImportSummary {
  id?: string;
  season?: number;
  projection_role?: "hitter" | "sp";
  slate_date?: string;
  slate_key?: string;
  schedule_id?: number | null;
  source_path?: string;
  rows_imported?: number;
  imported_at?: string;
  superseded_at?: string | null;
}

export interface TheBatxCrosswalkStats {
  active_thebat_players?: number;
  mapped?: number;
  unmapped?: number;
  with_pt_card?: number;
  by_source?: Record<string, number>;
  last_refreshed_at?: string | null;
  pct_mapped?: number | null;
  table_missing?: boolean;
}

export interface TheBatxStats {
  active?: Record<
    string,
    { active_imports?: number; active_rows?: number }
  >;
  historical_imports?: number;
  slate_days?: number;
  table_missing?: boolean;
  crosswalk?: TheBatxCrosswalkStats;
}

export interface RotowireImportSummary {
  id?: string;
  season?: number;
  slate_date?: string;
  source_path?: string;
  rows_imported?: number;
  rows_matched?: number;
  imported_at?: string;
  superseded_at?: string | null;
}

export interface RotowireStats {
  active_imports?: number;
  active_rows?: number;
  active_matched?: number;
  historical_imports?: number;
  slate_days?: number;
  table_missing?: boolean;
}

export interface RotowireImportResult {
  status: string;
  season?: number;
  slate_date?: string;
  message?: string;
  import_id?: string;
  rows_total?: number;
  rows_matched?: number;
  rows_unmatched?: number;
  superseded_prior?: number;
}

export interface IntegrationInfo {
  id: string;
  name: string;
  description: string;
  schedule_hint: string;
  docs_url?: string;
  last_run?: SyncRunSummary | null;
  last_success_at?: string | null;
  last_status?: string | null;
  categories?: string[];
  recent_runs?: SyncRunSummary[];
  deferred?: boolean;
  card_stats?: PtCardStats;
  last_import?: PtCardImportSummary;
  crosswalk?: CrosswalkStats;
  hub_inventory?: MlbHubInventory;
  fetch_types?: MlbFetchType[];
  odds_api?: OddsApiStatus;
  savant_stats?: SavantSummary;
  thebatx_stats?: TheBatxStats;
  rotowire_stats?: RotowireStats;
  recent_imports?: TheBatxImportSummary[];
  rotowire_recent_imports?: RotowireImportSummary[];
}

export interface SavantSummary {
  season: number;
  by_role: Record<string, { count: number; last_fetched_at?: string | null }>;
  distinct_players: number;
  table_missing?: boolean;
}

export interface PtCardImportSummary {
  id?: string;
  season?: number;
  source_path?: string;
  file_checksum?: string;
  cards_seen?: number;
  cards_added?: number;
  cards_updated?: number;
  cards_unchanged?: number;
  imported_at?: string;
}

export interface PtCardStats {
  total_cards: number;
  by_tier: Record<string, number>;
  with_mlbam_id: number;
  two_way: number;
  latest_export_date?: string | null;
}

export interface CrosswalkStats {
  chadwick_rows: number;
  manual_rows: number;
  last_refreshed_at?: string | null;
  cards_with_brefid: number;
  cards_linked: number;
  brefs_missing_crosswalk: number;
  table_missing?: boolean;
}

export interface CacheVersionResponse {
  season: number;
  calendar_day: string;
  player_cards: string;
  roster_builder: string;
}

export interface SyncStatusResponse {
  season: number;
  integrations: IntegrationInfo[];
  mlb_job?: {
    running: boolean;
    job?: string | null;
    last_error?: string | null;
    last_exit_code?: number | null;
  };
  crosswalk_job?: {
    running: boolean;
    last_error?: string | null;
    last_result?: Record<string, unknown> | null;
  };
  odds_api_job?: {
    running: boolean;
    last_error?: string | null;
    last_result?: Record<string, unknown> | null;
  };
  savant_job?: {
    running: boolean;
    last_error?: string | null;
    last_result?: Record<string, unknown> | null;
  };
}

export interface OddsApiKeySaveResponse {
  status: string;
  api_key_masked: string | null;
}

export interface OddsApiFetchStartResponse {
  status: string;
  date_iso?: string | null;
  message?: string;
}

export interface OddsApiBudgetResponse {
  has_api_key: boolean;
  api_key_masked: string | null;
  credits_remaining?: number | null;
  credits_used?: number | null;
  markets_per_event?: number;
  cost_per_event?: number;
  note?: string;
}

export interface CrosswalkRefreshStartResponse {
  status: string;
  message?: string;
}

export interface MlbSyncStartResponse {
  status: string;
  job: string;
  label: string;
  message?: string;
}

export interface SavantSyncStartResponse {
  status: string;
  season: number;
  message?: string;
}

export interface RosterSavantBatterStats {
  est_woba?: number;
  est_ba?: number;
  est_slg?: number;
  pct_xwoba?: number;
  pct_xba?: number;
  pct_xslg?: number;
}

export interface RosterSavantPitcherStats {
  xera?: number;
  k_percent?: number;
  bb_percent?: number;
  brl_percent?: number;
  pct_xera?: number;
  pct_k_percent?: number;
  pct_bb_percent?: number;
  pct_brl_percent?: number;
}

/** H2H effective percentiles vs today's opposing probable SP (roster hitter pool). */
export interface RosterOppSpH2hMatchup {
  pct_xba?: number | null;
  pct_brl_percent?: number | null;
  pct_bb_percent?: number | null;
  pct_k_percent?: number | null;
  rate_pct_xba?: number | null;
  rate_pct_brl_percent?: number | null;
  rate_pct_bb_percent?: number | null;
  rate_pct_k_percent?: number | null;
}

export interface RosterBuilderCard {
  card_id: number;
  brefid: string | null;
  mlbam_id: number | null;
  player_name: string;
  card_value: number;
  tier: string;
  position_code: string;
  position_label: string;
  pitcher_subtype: string | null;
  is_two_way: boolean;
  franchise: string | null;
  mlb_team_id: number | null;
  /** Current MLB team from roster sync (used for probables matchup). */
  mlb_team_abbr: string | null;
  /** Batter side from MLB player bio (R / L / S). */
  bat_side: string | null;
  roster_status_code: string | null;
  roster_status_description: string | null;
  injury_note: string | null;
  is_on_injured_list: boolean;
  is_on_active_roster: boolean;
  pp_bat_1d: number;
  pp_sp_1d: number;
  pp_rp_1d: number;
  pp_pitching_1d: number;
  pp_total_1d: number;
  pp_bat_7d: number;
  pp_sp_7d: number;
  pp_rp_7d: number;
  /** All pitching PP (SP + RP scoring per game); used for RP slot display. */
  pp_pitching_7d: number;
  pp_total_7d: number;
  eligible?: boolean;
  pp_for_slot?: number;
  pp_for_slot_1d?: number;
  has_game_today?: boolean;
  /** MLB probable starter for the builder slate (SP pool filter). */
  is_probable_starter_on_slate?: boolean | null;
  opp_probable_sp_mlbam_id?: number | null;
  opp_probable_sp_name?: string | null;
  /** Opposing probable SP throw hand (R / L). */
  opp_probable_sp_hand?: string | null;
  opp_probable_sp_savant?: RosterSavantPitcherStats | null;
  /** Log5 matchup effective percentiles vs opp probable SP (replaces opp SP Statcast in pool). */
  opp_sp_h2h_matchup?: RosterOppSpH2hMatchup | null;
  savant_batter?: RosterSavantBatterStats | null;
  savant_pitcher?: RosterSavantPitcherStats | null;
  /** Season SP scoring (last 5 starts), same as player card PT Live panel. */
  sp_pp_season?: PpSeasonSummary | null;
  /** Season batter scoring (qualified PA games), same shape as SP season summary. */
  batter_pp_season?: PpSeasonSummary | null;
  /** Season RP scoring (qualified relief appearances). */
  rp_pp_season?: PpSeasonSummary | null;
  rp_season_saves?: number | null;
  rp_season_holds?: number | null;
  /** Builder-slate opponent (e.g. vs TOR, @ PHI) for RP pool. */
  rp_opp_matchup?: string | null;
  /** Opponent team runs per game (season). */
  rp_opp_runs_per_game?: number | null;
  rp_opp_rpg_percentile?: number | null;
  rotowire_pp_bat?: number | null;
  rotowire_pp_sp?: number | null;
  rotowire_pp_rp?: number | null;
  odds_pp_bat?: number | null;
  odds_pp_sp?: number | null;
  odds_pp_rp?: number | null;
  sp_opp_matchup?: string | null;
  sp_opp_abbr?: string | null;
  sp_opp_runs_per_game?: number | null;
  sp_opp_rpg_percentile?: number | null;
  sp_opp_ops?: number | null;
  sp_opp_ops_percentile?: number | null;
  sp_opp_hr?: number | null;
  sp_opp_hr_percentile?: number | null;
  sp_opp_so?: number | null;
  sp_opp_so_percentile?: number | null;
  /** MLB team runs per game (season, from standings). */
  team_runs_per_game?: number | null;
  game_status_today?: string | null;
  /** THE BAT X E[PP] for today's slate (batter scoring; H4+ via Poisson tail). */
  thebatx_pp?: number | null;
  thebatx_in_lineup?: boolean | null;
  thebatx_fpts?: number | null;
  thebatx_hits_bonus_pp?: number | null;
  thebatx_team_abbr?: string | null;
  thebatx_opp_abbr?: string | null;
  thebatx_slate_date?: string | null;
  /** THE BAT X E[PP] for SP1/SP2 (starter scoring, K10+ tail). */
  thebatx_sp_pp?: number | null;
  thebatx_sp_k10_bonus_pp?: number | null;
  thebatx_sp_fpts?: number | null;
  thebatx_sp_team_abbr?: string | null;
  thebatx_sp_opp_abbr?: string | null;
  /** Pitched on slate−1 and slate−2 (avoid for RP). */
  rp_back_to_back?: boolean | null;
  rp_pitched_yesterday?: boolean | null;
  rp_pitched_two_days_ago?: boolean | null;
  /** Not pitched on both of the prior two days. */
  rp_fresh?: boolean | null;
  /** Team win probability (Vegas ML, devigged). */
  team_vegas_p_win?: number | null;
  /** Run line from this team's perspective (negative = favored). */
  team_vegas_spread?: number | null;
  team_vegas_spread_abs?: number | null;
  team_vegas_total?: number | null;
  vegas_slate_date?: string | null;
}

export interface RosterBuilderSpPoolMeta {
  slate_date: string;
  sp_cards: number;
  pp_season_attached: number;
  odds_attached: number;
  probable_starters?: number;
  with_opp_matchup: number;
}

export interface RosterBuilderBatterPoolMeta {
  slate_date: string;
  batter_cards: number;
  pp_season_attached: number;
  odds_attached: number;
}

export interface RosterBuilderRpPoolMeta {
  slate_date: string;
  rp_cards?: number;
  pp_season_attached?: number;
  pitchers_checked: number;
  fresh_relievers: number;
  back_to_back_relievers: number;
  teams_with_vegas: number;
  vegas_games?: number;
}

export interface RosterBuilderTheBatxSpMeta {
  slate_date: string;
  season: number;
  projections_available: boolean;
  mapped_starters: number;
  crosswalk_pool: number;
}

export interface RosterBuilderTheBatxMeta {
  slate_date: string;
  season: number;
  projections_available: boolean;
  mapped_hitters: number;
  in_projected_lineup: number;
  crosswalk_pool: number;
  sp?: RosterBuilderTheBatxSpMeta;
}

export interface RosterBuilderMatchupsMeta {
  matchup_date: string;
  schedule_games: number;
  teams_playing: number;
  probables_announced: number;
  hitters_with_matchup: number;
}

export interface RosterBuilderMeta {
  slots: string[];
  tier_caps: { perfect: number; diamond: number; gold: number };
  field_slots: string[];
  util_slots: string[];
  sp_slots: string[];
  rp_slots: string[];
}

export interface RosterBuilderDataSource {
  id: string;
  label: string;
  slate_date: string | null;
  last_updated: string | null;
}

export interface RosterOptimizerStatus {
  season: number;
  builder_slate_date: string;
  tier_caps: { perfect: number; diamond: number; gold: number };
  rp_max_rating_default: number;
  batx: {
    available: boolean;
    mapped_hitters: number;
    mapped_sp: number;
    slate_date: string | null;
  };
  rotowire: {
    available: boolean;
    slate_date: string | null;
    rows_imported: number | null;
    rows_matched: number | null;
    imported_at: string | null;
  };
  odds: {
    available: boolean;
    mapped_hitters: number;
    mapped_sp: number;
    mapped_rp: number;
    prop_date: string;
  };
}

export interface RosterOptimizeSlot {
  slot: string;
  card_id: number;
  player_name: string;
  tier: string;
  rating: number;
  proj_pp: number;
}

export interface RosterOptimizeResponse {
  projection_source: string;
  slate_date: string;
  rp_max_rating: number | null;
  total_projected_pp: number;
  assignments: Record<string, number>;
  slots: RosterOptimizeSlot[];
  pool?: Record<string, unknown>;
  source?: Record<string, unknown>;
}

export type RosterBuilderSlateAdvanceReason =
  | "past_anchor_cutoff"
  | "past_cutoff"
  | "slate_complete"
  | "no_games"
  | "no_start_times"
  | "no_schedule"
  | null;

export interface RosterBuilderSlate {
  slate_date: string;
  scoring_day: string;
  anchor_day?: string;
  anchor_cutoff_at?: string | null;
  before_anchor_cutoff?: boolean;
  cutoff_minutes: number;
  first_game_start: string | null;
  cutoff_at: string | null;
  first_game_matchup: string | null;
  games_on_slate: number;
  games_remaining?: number;
  server_now: string;
  is_next_slate: boolean;
  advance_reason: RosterBuilderSlateAdvanceReason;
  seconds_until_cutoff?: number;
}

/** Leaderboard playing slate (lags builder by one slate before anchor cutoff). */
export interface ScoringSlate {
  slate_date: string;
  scoring_day: string;
  anchor_day?: string;
  anchor_cutoff_at?: string | null;
  before_anchor_cutoff?: boolean;
  games_on_slate: number;
  games_remaining?: number;
  first_game_start: string | null;
  cutoff_at: string | null;
  first_game_matchup: string | null;
  server_now: string;
  is_next_slate: boolean;
  advance_reason: RosterBuilderSlateAdvanceReason;
}

export interface RosterSummaryMetrics {
  filled_slots: number;
  med_pp_sum: number | null;
  pp_per_game_sum: number | null;
  batx_pp_total: number;
  rotowire_pp_total: number;
  odds_pp_total: number;
}

export interface SavedRosterMeta {
  slate_date: string;
  saved_at: string | null;
  metrics?: RosterSummaryMetrics | null;
}

export interface SaveRosterResponse {
  ok: boolean;
  season?: number;
  slate_date?: string;
  saved_at?: string;
  assignments?: Record<string, number>;
  metrics?: RosterSummaryMetrics;
  violations?: string[];
  filled_slots?: number;
  required_slots?: number;
}

export interface RosterBuilderResponse {
  season: number;
  builder_slate?: RosterBuilderSlate;
  scoring_slate?: ScoringSlate;
  saved_roster?: SavedRosterMeta | null;
  saved_roster_builder?: SavedRosterMeta | null;
  matchups?: RosterBuilderMatchupsMeta;
  thebatx?: RosterBuilderTheBatxMeta;
  sp_pool?: RosterBuilderSpPoolMeta;
  batter_pool?: RosterBuilderBatterPoolMeta;
  rp_pool?: RosterBuilderRpPoolMeta;
  data_sources?: RosterBuilderDataSource[];
  pp_window_days: number;
  pp_window_start: string;
  pp_window_end: string;
  pp_yesterday: string;
  card_count: number;
  cards: RosterBuilderCard[];
  meta: RosterBuilderMeta;
}

export interface DailyPpColumn {
  key: string;
  label: string;
}

export interface DailyPpRow {
  card_id: number;
  player_name: string;
  franchise: string | null;
  tier: string;
  card_value: number;
  position_label: string;
  pitcher_subtype: string | null;
  is_two_way: boolean;
  mlbam_id: number | null;
  pp_total: number;
  breakdown: Record<string, number>;
  games: number;
  has_live_game: boolean;
}

export interface DailyPpResponse {
  date: string;
  slot: string;
  scoring_mode: string;
  columns: DailyPpColumn[];
  rows: DailyPpRow[];
  roster_daily_pp?: number;
}

export interface RosterDailyPpResponse {
  date: string;
  roster_daily_pp: number;
}

export interface CardPpDetailResponse {
  date: string;
  slot: string;
  player_name: string | null;
  pp_total: number;
  breakdown: Record<string, number>;
  /** Raw stat totals keyed like breakdown (e.g. HR count, IP as "6.1"). */
  stat_counts?: Record<string, number | string>;
  games: number;
  plate_appearances?: number | null;
  pitches_thrown?: number | null;
  has_live_game: boolean;
  /** e.g. ``vs TOR, 3-2 Bot 7`` when the slate game is in progress. */
  live_game_line?: string | null;
  columns: DailyPpColumn[];
  scoring_mode: string;
}

export interface BoxscoreRefreshResponse {
  status: string;
  message?: string;
  running?: boolean;
  last_error?: string | null;
  last_result?: { exit_code?: number; finished_at?: string | null } | null;
  last_updated?: string | null;
}

export interface ProjectionPpBreakdownLine {
  key: string;
  label: string;
  points: number;
  expected?: number | null;
}

export interface ProjectionRow {
  card_id: number;
  player_name: string | null;
  brefid: string | null;
  tier: string | null;
  card_value: number | null;
  position_code: string | null;
  position_label: string | null;
  pitcher_subtype: string | null;
  franchise: string | null;
  mlb_team_abbr: string | null;
  odds_player_name: string;
  event_id: string;
  home_team: string | null;
  away_team: string | null;
  has_required_markets: boolean;
  missing_markets: string[];
  projection_basis: string | null;
  proj_pp_slot: number;
  total_pp: number;
  pp_breakdown: ProjectionPpBreakdownLine[];
}

export interface ProjectionsResponse {
  slot: string;
  prop_date: string;
  season: number;
  include_partial: boolean;
  rows: ProjectionRow[];
  count: number;
}

export interface ProjectionsMetaResponse {
  slots: string[];
  slot_groups: { label: string; slots: string[] }[];
}

export interface ProjectionsStatusResponse {
  prop_date: string;
  last_updated: string | null;
  refresh_running: boolean;
  last_error: string | null;
  last_run_status: string | null;
  props_summary?: OddsApiPropsSummary;
}

export interface ProjectionsRefreshResponse {
  status: string;
  date_iso?: string | null;
  message?: string;
  prop_date: string;
  last_updated: string | null;
  refresh_running: boolean;
  last_error: string | null;
  last_run_status?: string | null;
}

export interface ProbableSpSeasonLine {
  era: number | null;
  fip: number | null;
  gs: number;
  ip: string;
  h9: number | null;
  hr9: number | null;
  bb9: number | null;
  k9: number | null;
}

export interface ProbableSpLastStart {
  game_date: string;
  opponent_abbr: string | null;
  matchup: string;
  decision: string;
  ip: string;
  er: number;
  h: number;
  hr: number;
  bb: number;
  k: number;
  pp: number | null;
}

export interface ProbableSpRow {
  mlbam_id: number | null;
  name: string | null;
  pitch_hand: string | null;
  team_abbr: string;
  opponent_abbr: string | null;
  opponent_hr_per_game: number | null;
  opponent_bb_per_game: number | null;
  opponent_k_per_game: number | null;
  matchup: string;
  side: string;
  game_pk: number;
  game_time_utc: string;
  game_status: string;
  season: ProbableSpSeasonLine | null;
  last_starts: ProbableSpLastStart[];
}

export interface ProbableSpResponse {
  game_date: string;
  season: number;
  schedule_games: number;
  probables_announced: number;
  count: number;
  rows: ProbableSpRow[];
}

export interface BullpenSpSeasonSummary {
  gs: number | null;
  fip: number | null;
  hr9: number | null;
  bb9: number | null;
  k9: number | null;
}

export interface BullpenProbableSp {
  mlbam_id: number;
  name: string | null;
  pitch_hand: string | null;
  season: BullpenSpSeasonSummary | null;
}

export interface BullpenRelieverSeason {
  fip: number | null;
  gs: number;
  g: number;
  ip: string;
  w: number;
  l: number;
  sv: number;
  bs: number;
  hld: number;
  k9: number | null;
  bb9: number | null;
  hr9: number | null;
}

export interface BullpenRelieverPitchCounts {
  yesterday: number | null;
  two_days_ago: number | null;
  three_days_ago: number | null;
}

export interface BullpenReliever {
  mlbam_id: number;
  name: string;
  season: BullpenRelieverSeason;
  pitches: BullpenRelieverPitchCounts;
}

export interface BullpenTeamRow {
  mlb_team_id: number;
  abbreviation: string;
  name: string;
  wins: number;
  losses: number;
  record: string;
  streak: string | null;
  runs_per_game: number | null;
  runs_allowed_per_game: number | null;
  matchup: string;
  opponent_abbr: string;
  opponent_record: string;
  opponent_runs_per_game: number | null;
  opponent_runs_allowed_per_game: number | null;
  opponent_streak: string | null;
  game_status: string | null;
  probable_sp: BullpenProbableSp | null;
  /** Odds API P(win) for probable SP, percent (one decimal). */
  probable_sp_earn_win_pct: number | null;
  opponent_probable_sp: BullpenProbableSp | null;
  relievers: BullpenReliever[];
}

export interface BullpensPitchCountDates {
  yesterday: string;
  two_days_ago: string;
  three_days_ago: string;
}

export interface BullpensResponse {
  game_date: string;
  season: number;
  schedule_games: number;
  team_count: number;
  pitch_count_dates: BullpensPitchCountDates;
  teams: BullpenTeamRow[];
}

export interface LeaderboardAchievementBadge {
  tier: string;
  label: string;
  title: string;
}

export interface LeaderboardEntry {
  card_id: number;
  player_name: string | null;
  mlb_team_id: number | null;
  mlb_team_abbr: string | null;
  tier: string | null;
  position_label?: string | null;
  franchise?: string | null;
  pp_today: number;
  rank: number | null;
  achievement_badges?: LeaderboardAchievementBadge[];
}

export interface MyRosterLeaderboardRow {
  slot: string;
  card_id: number;
  player_name: string | null;
  mlb_team_id: number | null;
  mlb_team_abbr: string | null;
  tier: string | null;
  pp_today: number;
  rank: number | null;
  eligible_count: number;
}

export interface LeaderboardResponse {
  season: number;
  date: string;
  slate_date?: string;
  scoring_slate?: ScoringSlate;
  saved_roster?: SavedRosterMeta | null;
  /** Active MLB-mapped cards on teams scheduled today. */
  active_cards_today: number;
  my_roster: MyRosterLeaderboardRow[];
  top_overall: LeaderboardEntry[];
  top_by_slot: Record<string, LeaderboardEntry[]>;
}

export interface TeamRunProfileStatRanks {
  runs_per_game?: number | null;
  runs_scored?: number | null;
  xwoba?: number | null;
  woba?: number | null;
  ops?: number | null;
  obp?: number | null;
  avg?: number | null;
  home_runs?: number | null;
  walks?: number | null;
  strikeouts?: number | null;
  runs_allowed_per_game?: number | null;
  runs_allowed?: number | null;
  xwoba_against?: number | null;
  woba_against?: number | null;
  era?: number | null;
  whip?: number | null;
  k_per_9?: number | null;
  bb_per_9?: number | null;
  hr_per_9?: number | null;
}

export interface TeamRunProduction {
  runs_per_game: number | null;
  runs_scored: number | null;
  xwoba: number | null;
  woba: number | null;
  xba: number | null;
  xslg: number | null;
  ops: string | number | null;
  obp: string | number | null;
  avg: string | number | null;
  home_runs: number | null;
  walks: number | null;
  strikeouts: number | null;
  ranks: TeamRunProfileStatRanks;
}

export interface TeamRunPrevention {
  runs_allowed_per_game: number | null;
  runs_allowed: number | null;
  xwoba_against: number | null;
  woba_against: number | null;
  xba_against: number | null;
  xslg_against: number | null;
  era: string | number | null;
  whip: string | number | null;
  k_per_9: string | number | null;
  bb_per_9: string | number | null;
  hr_per_9: string | number | null;
  ranks: TeamRunProfileStatRanks;
}

export interface TeamRunProfile {
  rank_total: number;
  savant_synced?: boolean;
  run_differential: number | null;
  run_differential_rank: number | null;
  production: TeamRunProduction;
  prevention: TeamRunPrevention;
}

export interface TeamStandingsSnapshot {
  division_rank: string | number | null;
  wins: number | null;
  losses: number | null;
  record: string | null;
  winning_percentage: string | number | null;
  streak: string | null;
}

export interface TeamDetailResponse {
  hub_synced?: boolean;
  stat_ranks?: TeamStatRanks;
  rank_total?: number;
  run_profile?: TeamRunProfile;
  standings?: TeamStandingsSnapshot;
  team: {
    mlb_team_id: number;
    abbreviation: string;
    name: string;
    team_name: string | null;
    location_name: string | null;
    league_id: number | null;
    division_id: number | null;
    division_name: string | null;
    season: number;
  };
  mlb_stats: {
    hitting?: Record<string, unknown>;
    pitching?: Record<string, unknown>;
    fielding?: Record<string, unknown>;
  };
  roster: RosterPlayer[];
  transactions: TransactionRow[];
}

export interface PlayerCardSummary {
  card_id: number;
  brefid: string | null;
  mlbam_id: number | null;
  player_name: string;
  bat_side: string | null;
  pitch_hand: string | null;
  birth_date: string | null;
  height: string | null;
  weight_pounds: number | null;
  primary_position_abbr: string | null;
  card_value: number;
  tier: string;
  tier_export: number | null;
  position_code: string;
  position_label: string;
  pitcher_subtype: string | null;
  is_two_way: boolean;
  franchise: string | null;
  ootp_team_name: string | null;
  card_title: string | null;
  source_export_date: string | null;
  mlb_team_id: number | null;
  mlb_team_abbr: string | null;
  mlb_team_name: string | null;
  roster_status_code: string | null;
  roster_status_description: string | null;
  injury_note: string | null;
  is_on_injured_list: boolean;
  is_on_active_roster: boolean;
  batter_pp_season?: PpSeasonSummary | null;
  sp_pp_season?: PpSeasonSummary | null;
  rp_pp_season?: PpSeasonSummary | null;
}

export interface PlayerCardsFilterMeta {
  tiers: string[];
  positions: string[];
  teams: { mlb_team_id: number; name: string; abbreviation: string }[];
}

export interface PlayerCardsListResponse {
  season: number;
  total_count: number;
  count: number;
  cards: PlayerCardSummary[];
  filters: PlayerCardsFilterMeta;
}

export interface PlayerCardPpSummary {
  pp_bat_1d?: number;
  pp_sp_1d?: number;
  pp_rp_1d?: number;
  pp_pitching_1d?: number;
  pp_total_1d?: number;
  pp_bat_7d?: number;
  pp_sp_7d?: number;
  pp_rp_7d?: number;
  pp_pitching_7d?: number;
  pp_total_7d?: number;
}

export interface SavantRoleStats {
  role: "batter" | "pitcher";
  stats: Record<string, unknown>;
}

export interface SavantPlayerStats {
  season?: number;
  fetched_at?: string | null;
  batter?: SavantRoleStats | null;
  pitcher?: SavantRoleStats | null;
  table_missing?: boolean;
}

export interface MlbSeasonStats {
  batting?: Record<string, unknown>;
  pitching?: Record<string, unknown>;
}

export interface PpGameLogEntry {
  game_pk: number;
  game_date: string;
  scheduled_instant?: string | null;
  opponent_abbr?: string | null;
  opponent_name?: string | null;
  matchup?: string | null;
  opp_sp_name?: string | null;
  opp_sp_mlbam_id?: number | null;
  pp_total: number;
  breakdown: Record<string, number>;
  stat_counts?: Record<string, number | string>;
  columns: DailyPpColumn[];
  scoring_mode: string;
  plate_appearances?: number | null;
  pitches_thrown?: number | null;
  has_live_game: boolean;
  did_not_play?: boolean;
}

export interface PpSeasonSummary {
  mean_pp: number | null;
  median_pp: number | null;
  max_pp: number | null;
  total_pp?: number | null;
  pp_per_game: number | null;
  qualified_games: number;
}

export interface PpGameLog {
  view: string;
  mode: string;
  limit: number;
  games: PpGameLogEntry[];
  period_total: number;
  game_count: number;
  season_summary?: PpSeasonSummary;
}

export interface PlayerPpPerformance {
  kind: "hitter" | "sp" | "rp" | "two_way";
  default_view: string;
  available_views: string[];
  hitter?: PpGameLog;
  sp?: PpGameLog;
  rp?: PpGameLog;
}

export interface PlayerCardDetailResponse {
  season: number;
  pp_window_end: string;
  pp_yesterday: string;
  card: PlayerCardSummary;
  savant_stats: SavantPlayerStats;
  mlb_season_stats?: MlbSeasonStats;
  pp: PlayerCardPpSummary;
  pp_performance?: PlayerPpPerformance;
}

export interface H2hMatchupMetricRow {
  key: string;
  label: string;
  effective_percentile: number | null;
  matchup_rate: number | null;
}

export interface H2hMatchupResponse {
  season: number;
  hitter_mlbam_id: number;
  pitcher_mlbam_id: number;
  computed_at: string | null;
  savant_sync_run_id: string | null;
  metrics: H2hMatchupMetricRow[];
}
