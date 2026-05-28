# Data sources master list

This document inventories **every external feed and derived dataset** used by PT Live (`ptlive-app`), what depends on it, how often to refresh it, and how to see **last update status**.

For H2H matchup math specifically, see [MATCHUP-README.md](./MATCHUP-README.md) and [H2H_MATCHUP.md](./H2H_MATCHUP.md).

---

## Quick reference

| ID | Provider | Type | Primary tables | Typical cadence | Trigger |
| --- | --- | --- | --- | --- | --- |
| `mlb_hub` | [MLB Stats API](https://statsapi.mlb.com) | API pull | `teams`, `players`, `player_roster_status`, `transactions`, `player_season_standard_stats` | 1–2× daily | `make sync`, Sync page → Hub sync |
| `boxscores` | MLB Stats API | API pull | `games`, `player_game_lines` | Every 15–30 min on game days; once after lock overnight | `make sync-boxscores`, Sync page → Boxscores (live) |
| `probable_sp` | MLB Stats API (schedule) | **Live read** (90s cache) | *(none dedicated)*; uses schedule + `games` metadata | On demand when opening Roster / Projections | Automatic on page load |
| `pt_cards` | OOTP export (`pt_card_list.csv`) | Manual upload | `pt_cards`, `pt_card_imports` | When card set changes in OOTP | Sync page → Upload cards |
| `crosswalk` | Chadwick register (pybaseball) + manual rows | Rebuild job | `player_id_crosswalk`, `players` | After card import or when links break | Sync page → Refresh crosswalk |
| `savant` | [Baseball Savant](https://baseballsavant.mlb.com) via pybaseball | API/CSV pull | `savant_player_stats`, `savant_team_stats` | Daily (season stats lag ~1 day) | `make sync-savant`, Sync page → Fetch Savant, or `sync-savant-daily` profile |
| `h2h_grid` | **Derived** from Savant | Batch job | `h2h_matchup_percentiles` | After every successful Savant sync | Auto at end of Savant sync; or `make sync-h2h` |
| `thebatx` | THE BAT X CSV exports | Manual upload | `thebatx_imports`, projection rows | Daily per slate | Sync page → Upload hitter + SP CSVs |
| `thebatx_xw` | THE BAT X `PLAYERID` in CSVs | Rebuild on crosswalk | `thebatx_player_crosswalk` | With crosswalk refresh | Sync page → Refresh crosswalk |
| `rotowire` | RotoWire `mlb-daily-projections-All.csv` | Manual upload | `rotowire_imports`, projection rows | Daily per slate | Sync page → Upload RotoWire CSV |
| `odds_api` | [The Odds API](https://the-odds-api.com) | API pull (credits) | `odds_api_runs`, props + game lines tables | Before lineup lock; re-fetch if lines move | Sync page → Fetch props / game lines |
| `fangraphs` | FanGraphs | *(schema only)* | `fangraphs_team_stats` | **Not wired** | — |

---

## Where each source shows up in the app

| UI / feature | Route or area | Sources used |
| --- | --- | --- |
| Teams & rosters | `/teams`, `/teams/:id` | `mlb_hub`, `savant` (team + player Statcast on roster) |
| Player cards list / detail | `/player-cards`, `/player-cards/:id` | `pt_cards`, `crosswalk`, `mlb_hub` (standard stats), `savant`, `boxscores` (rolling PP) |
| Roster builder | `/roster` | **All slate sources** — see [Roster builder “Data sources” panel](#roster-builder-data-sources-panel) |
| Leaderboard | `/leaderboard` | `pt_cards`, `crosswalk`, `boxscores` (daily PP), `thebatx`, `rotowire`, `odds_api` (expected PP columns in summary) |
| H2H matchup | `/h2h` | `crosswalk`, `savant`, `h2h_grid` |
| Projections hub | `/projections` | `odds_api`, `probable_sp`, bullpen workload (`boxscores` + `mlb_hub`) |
| Sync / ops | `/sync` | Status for all integrations + manual triggers |

---

## How to check “last updated”

### 1. Sync page (recommended)

Open **`/sync`**. Each integration card shows last run, success time, row counts, and integration-specific detail (Savant player counts, Odds API credits, crosswalk gaps, etc.).

### 2. HTTP API

```bash
curl -s http://localhost:8000/api/sync/status | jq .
```

Returns `season` and `integrations[]` with `last_success_at`, `last_status`, and nested stats. MLB hub also exposes per-job `fetch_types` (`hub_full`, `boxscores_live`, …).

Background job flags (while a sync is running):

```bash
curl -s http://localhost:8000/api/sync/jobs | jq .
```

### 3. Roster builder data sources panel

On **`/roster`**, the **Data sources** table lists slate date and relative “updated” time per feed (same backend helper as `build_data_sources()` in `roster_builder_db.py`).

### 4. SQL (Postgres)

```sql
-- Hub sync runs (rosters, transactions, boxscores)
SELECT sync_kind, status, started_at, finished_at
FROM sync_runs ORDER BY started_at DESC LIMIT 10;

-- Savant + other integrations
SELECT source, sync_kind, status, started_at, finished_at,
       rows_batting, rows_pitching, metadata->'h2h_precompute' AS h2h
FROM integration_sync_runs
WHERE source = 'savant'
ORDER BY started_at DESC LIMIT 3;

-- PT card import
SELECT imported_at, cards_seen, cards_added, cards_updated, source_export_date
FROM pt_card_imports ORDER BY imported_at DESC LIMIT 1;

-- Crosswalk
SELECT last_refreshed_at, cards_linked, brefs_missing_crosswalk
FROM (SELECT max(refreshed_at) AS last_refreshed_at FROM player_id_crosswalk_chadwick) c,
     (SELECT count(*) FILTER (WHERE x.brefid IS NOT NULL) AS cards_linked FROM pt_cards c
      JOIN player_id_crosswalk x ON x.brefid = c.brefid WHERE c.season = 2026) t;

-- Savant row freshness (per role)
SELECT role, max(fetched_at) FROM savant_player_stats WHERE season = 2026 GROUP BY role;

-- H2H grid
SELECT max(computed_at), count(*) FROM h2h_matchup_percentiles WHERE season = 2026;

-- Active slate imports
SELECT projection_role, slate_date, imported_at FROM thebatx_imports
WHERE season = 2026 AND superseded_at IS NULL ORDER BY imported_at DESC;
SELECT slate_date, imported_at FROM rotowire_imports
WHERE season = 2026 AND superseded_at IS NULL ORDER BY imported_at DESC;

-- Odds API
SELECT status, finished_at, metadata->'credits_remaining' FROM odds_api_runs
ORDER BY started_at DESC LIMIT 1;
```

---

## Source details

### MLB Hub (`mlb_hub`)

| | |
| --- | --- |
| **What** | Teams, 40-man roster status, IL/active flags, recent transactions, **standard** season batting/pitching lines (Stats API, same family as Savant “Standard” tab). |
| **Tables** | `teams`, `players`, `player_roster_status`, `transactions`, `player_season_standard_stats` |
| **Sync kinds** | `rosters`, `transactions`, `rosters+transactions` (full hub) |
| **Commands** | `make sync` → `docker compose --profile sync run --rm sync --full` |
| **Cadence** | **1–2× per day** (morning + after transaction wire). Transactions use `TRANSACTION_LOOKBACK_DAYS` (default 14). |
| **Depends on** | Nothing (root feed). |
| **Used by** | Teams pages, injury/roster badges on cards, standard stats on card detail, transaction context. |

### Boxscores / PP (`boxscores`)

| | |
| --- | --- |
| **What** | Schedule, final/live boxscores, per-player game lines → **daily & rolling PP** (performance points). |
| **Tables** | `games` (`boxscore_fetched_at`, linescore), `player_game_lines` |
| **Sync kinds** | `boxscores-live` (scoring day → today ET), `boxscores`, `boxscores-season` (backfill from `BOXSCORE_SEASON_START`) |
| **Commands** | `make sync-boxscores` (live window); `make sync-season` (full backfill, slow) |
| **Cadence** | **Every 15–30 minutes** during games; **once** after final games for scoring day. Live sync skips finals fetched within `BOXSCORE_FRESH_MINUTES` (default **20**) unless `--force`. |
| **Depends on** | Hub rosters/players for IDs (soft — lines keyed by `mlbam_id`). |
| **Used by** | Roster builder PP columns, leaderboard, card detail PP windows, bullpen workload, SP qualified games. |

### Probable starters (`probable_sp`)

| | |
| --- | --- |
| **What** | Opposing (and own) probable SP for today’s slate from **schedule hydrate**, not a stored nightly file. |
| **Storage** | In-memory cache (~**90s** TTL) in `probable_matchups.py`; roster builder “last updated” uses `games.updated_at` for the slate date (proxy from boxscore sync). |
| **Cadence** | **Automatic** whenever Roster builder or Projections → Probable SP loads. Re-hit MLB schedule when cache expires. |
| **Depends on** | `crosswalk` (map probables to PT cards), optional `savant` / `h2h_grid` for enriched Opp SP columns. |
| **Used by** | Roster builder hitter pools (Opp SP), SP pool (`is_probable_starter_on_slate`), `/projections` probable tab. |

### PT Live cards (`pt_cards`)

| | |
| --- | --- |
| **What** | OOTP **pt_card_list.csv** — card metadata, tiers, positions, franchise, export date. |
| **Tables** | `pt_cards`, `pt_card_imports` |
| **Commands** | Sync page upload (API `POST /api/sync/pt-cards`) |
| **Cadence** | **When OOTP export changes** (new players, tier changes, live set refresh). |
| **Depends on** | Nothing. |
| **Used by** | Every card-facing feature; without import the app has no game cards. |

### Player ID crosswalk (`crosswalk`)

| | |
| --- | --- |
| **What** | Links `pt_cards.brefid` → `mlbam_id` via **Chadwick register** (pybaseball) plus **manual** rows for ambiguous live cards. Also rebuilds **THE BAT X** `PLAYERID` → MLBAM map. |
| **Tables** | `player_id_crosswalk`, `players`; `thebatx_player_crosswalk` |
| **Commands** | Sync page → **Refresh crosswalk** (`POST /api/sync/crosswalk`) |
| **Cadence** | **After every card import**; occasionally when Savant/MLB stats missing for a linked card. |
| **Depends on** | `pt_cards`; Chadwick data cache (`PYBASEBALL_CACHE` or `data/pybaseball_cache`). |
| **Used by** | Any feature showing MLB stats, Savant, H2H, or optimizer on a card. |

### Baseball Savant (`savant`)

| | |
| --- | --- |
| **What** | Season Statcast leaderboards (player + team): percentiles, expected stats, discipline, etc. Fetched via pybaseball from Savant CSV endpoints (`statcast`, `expected`, `percentile`, …). |
| **Tables** | `savant_player_stats` (`role` = `batter` \| `pitcher`), `savant_team_stats`, `integration_sync_runs` (`source = 'savant'`) |
| **Commands** | `make sync-savant`; optional daemon: `make sync-savant-daily` (`SAVANT_SYNC_INTERVAL_SEC`, default 86400) |
| **Cadence** | **Daily** (overnight). Savant season boards update after MLB’s previous day is final. |
| **Depends on** | MLB team list for team stat join (`fetch_mlb_teams_by_id`). |
| **Used by** | Card detail Statcast panels, team pages, roster Savant columns, H2H side panels, Opp SP Savant in builder. |

### H2H matchup grid (`h2h_grid`) — derived

| | |
| --- | --- |
| **What** | Precomputed Log5 matchup percentiles for all qualified batter×pitcher pairs (~330k rows/season). |
| **Tables** | `h2h_matchup_percentiles` |
| **Commands** | Runs automatically at end of `sync-savant`; manual: `make sync-h2h` |
| **Cadence** | **Whenever Savant player stats refresh**; no separate external API. |
| **Depends on** | `savant` player stats must exist for the season. |
| **Used by** | `/h2h`, roster builder **Opp SP H2H** columns (`opp_sp_h2h_matchup`). |

### THE BAT X (`thebatx`)

| | |
| --- | --- |
| **What** | Daily projection CSVs — separate **hitter** and **SP** files per slate. |
| **Tables** | `thebatx_imports` (+ projection storage; see migrations `20260531000000_thebatx.sql`) |
| **Commands** | Sync page upload (hitter + SP files for slate date) |
| **Cadence** | **Each morning** for today’s slate (before roster decisions). New import supersedes prior rows for that slate/role. |
| **Depends on** | `crosswalk` / `thebatx_xw` for MLBAM linkage; slate date aligned with builder **playing slate**. |
| **Used by** | Roster builder BATX columns, optimizer, leaderboard BATX expected PP. |

### RotoWire (`rotowire`)

| | |
| --- | --- |
| **What** | Daily `mlb-daily-projections-All.csv` — matched to cards by name + franchise. |
| **Tables** | `rotowire_imports` (+ projection rows) |
| **Commands** | Sync page upload |
| **Cadence** | **Daily** with slate; re-import replaces active slate rowset. |
| **Depends on** | `pt_cards` for matching. |
| **Used by** | Roster builder RotoWire PP, optimizer, leaderboard RW expected PP. |

### The Odds API (`odds_api`)

| | |
| --- | --- |
| **What** | Player props and **Vegas game lines** for optimizer / projections. **Costs API credits** per event × markets × regions. |
| **Tables** | `odds_api_runs`, props tables, game lines (see migrations `20260526000000_odds_api.sql`, `20260602000000_odds_api_game_lines.sql`) |
| **Config** | `ODDS_API_KEY` env and/or key stored via Sync page |
| **Commands** | Sync page → fetch props / game lines (`POST /api/sync/odds-api/fetch`) |
| **Cadence** | **Before lineup lock**; again if lines move materially. Not needed on off-days unless testing. |
| **Depends on** | `crosswalk` to map players to props. |
| **Used by** | `/projections` Odds tab, roster builder Vegas + Odds PP, optimizer. |

### FanGraphs (`fangraphs`) — not active

Migration `20260523000000_integrations_fangraphs.sql` created `fangraphs_team_stats`, but **no sync job or API reads it yet**. Safe to ignore until implemented.

---

## Roster builder data sources panel

The builder exposes one row per feed (`build_data_sources`):

| Panel `id` | Label | `slate_date` meaning | `last_updated` source |
| --- | --- | --- | --- |
| `pt_cards` | PT Live cards | — | Latest `pt_card_imports.imported_at` |
| `mlb_roster` | Roster & IL | Scoring day | Latest successful `rosters` / `rosters+transactions` sync |
| `boxscores` | Boxscores / PP | PP window end date | Latest `boxscores*` sync |
| `probable_sp` | Opp SP probables | Active slate / matchup date | `games.updated_at` for that date (proxy) |
| `thebatx_hitters` | THE BAT X (hitters) | Slate date | Active hitter import `imported_at` |
| `thebatx_sp` | THE BAT X (SP) | Slate date | Active SP import `imported_at` |
| `rotowire` | RotoWire | Slate date | Active rotowire import `imported_at` |
| `vegas` | Vegas game lines | Slate date | Latest successful `odds_api` run |
| `savant` | Statcast (Savant) | Season year | Latest successful Savant sync |

---

## Recommended daily operations (game day)

1. **Morning:** `make sync` (rosters/transactions) if overnight moves expected.
2. **Morning:** Upload **THE BAT X** + **RotoWire** for today’s slate (Sync page).
3. **Morning / pre-lock:** **Odds API** fetch for props + game lines.
4. **Ongoing:** `make sync-boxscores` on a timer during games (or Sync → Boxscores live).
5. **Daily:** `make sync-savant` (or keep `sync-savant-daily` running).
6. **After OOTP export:** Upload cards → **Refresh crosswalk**.

---

## Dependency graph

```mermaid
flowchart TB
  subgraph external [External feeds]
    OOTP[OOTP pt_card_list.csv]
    MLB[MLB Stats API]
    SAV[Baseball Savant]
    BATX[THE BAT X CSVs]
    RW[RotoWire CSV]
    ODDS[The Odds API]
    CHAD[Chadwick via pybaseball]
  end

  subgraph storage [Postgres]
    PT[pt_cards]
    XW[player_id_crosswalk]
    HUB[teams / rosters / transactions / standard stats]
    BOX[games / player_game_lines]
    SAVT[savant_player_stats / savant_team_stats]
    H2H[h2h_matchup_percentiles]
    BATXI[thebatx_imports]
    RWI[rotowire_imports]
    ODDSI[odds_api tables]
  end

  OOTP --> PT
  CHAD --> XW
  PT --> XW
  MLB --> HUB
  MLB --> BOX
  MLB --> Probable[Probable SP live schedule]
  SAV --> SAVT
  SAVT --> H2H
  BATX --> BATXI
  BATX --> XW
  RW --> RWI
  ODDS --> ODDSI

  PT --> Roster[Roster builder / Leaderboard]
  XW --> Roster
  HUB --> Roster
  BOX --> Roster
  Probable --> Roster
  SAVT --> Roster
  H2H --> Roster
  BATXI --> Roster
  RWI --> Roster
  ODDSI --> Roster

  SAVT --> H2HPage[H2H matchup page]
  H2H --> H2HPage
```

---

## Environment snapshot (example)

Point-in-time values from a running local stack (**2026-05-27**). Your times will differ.

| Source | Last success (UTC) | Notes |
| --- | --- | --- |
| Hub full | 2026-05-27 13:43 | `rosters+transactions` |
| Boxscores live | 2026-05-27 22:12 | Scoring window |
| PT cards import | 2026-05-21 05:18 | 1062 cards linked |
| Crosswalk refresh | 2026-05-21 06:41 | 0 missing brefids |
| Savant | 2026-05-27 13:47 | 521 batters, 640 pitchers |
| H2H grid | 2026-05-27 13:47 | 333,440 pairs |
| THE BAT X | 2026-05-26 21:44 | Slate 2026-05-26 active |
| RotoWire | 2026-05-27 13:54 | Active slate import |
| Odds API | 2026-05-27 16:34 | Check credits on Sync page |

Refresh this table with:

```bash
curl -s http://localhost:8000/api/sync/status | jq -r '
  .integrations[] | [.id, .last_success_at, .last_status] | @tsv
'
```

---

## Makefile & Docker profiles

| Target / service | Purpose |
| --- | --- |
| `make sync` | Hub: rosters + transactions |
| `make sync-boxscores` | Yesterday + today boxscores |
| `make sync-season` | Season boxscore backfill |
| `make sync-savant` | Savant + H2H precompute |
| `make sync-h2h` | H2H grid only (needs Savant data) |
| `make sync-savant-daily` | Docker profile `sync-daily`: loop every 24h |
| `make migrate` | Apply SQL migrations |
| `make seed` | `up` + `sync` + `sync-boxscores` |

Compose services: `sync`, `sync-savant` (profile `sync`); `sync-savant-daily` (profile `sync-daily`).

---

## Code map

| Concern | Location |
| --- | --- |
| Integration metadata & status | `backend/ptlive/api/integrations_db.py` |
| Sync API routes | `backend/ptlive/api/integrations.py` (`/api/sync/*`) |
| MLB job definitions | `backend/ptlive/api/mlb_sync_jobs.py` |
| Savant sync | `backend/ptlive/sync/savant_sync.py` |
| H2H precompute | `backend/ptlive/h2h/precompute.py` |
| Boxscores | `backend/ptlive/sync/boxscore_sync.py` |
| Crosswalk | `backend/ptlive/sync/crosswalk_sync.py` |
| Builder freshness UI | `backend/ptlive/api/roster_builder_db.py` → `build_data_sources()` |
| Frontend ops UI | `frontend/src/pages/SyncPage.tsx` |
