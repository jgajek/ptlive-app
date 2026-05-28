# H2H Matchup — effective percentile grid (Phase 2)

## Overview

Head-to-head matchup **effective percentiles** are precomputed for every qualified
`(hitter_mlbam_id, pitcher_mlbam_id)` pair in a season. Each of six stats gets an
effective percentile (1–100) that says **"this matchup is expected to play like an Nth-percentile hitter on that stat"** — same scale as the left-panel Savant hitter percentile.

## Effective percentile (Log5 ranked in hitter pool)

For each pair and stat:

1. **Log5** combines the hitter's and pitcher's raw event rates with a league anchor:
   `P(matchup) = (h·p / L) / (h·p / L + (1-h)(1-p) / (1-L))`
   on a hitter-favorable scale (higher = better for the batter).
2. The Log5 output is **ranked within the Savant-qualified hitter pool** for that metric
   (hitters who have a published Savant percentile, which is exactly the population Savant
   ranks against). Same scale as the left-panel Savant percentile.
3. The actual displayed event rate (e.g. "6.4% barrel") is recovered by undoing the hitter transform for "lower-is-better-for-hitter" stats (chase, whiff, K).

Example — Sánchez (7.2% barrel, 40th Savant) vs Freeland (suppresses barrels):
- Log5 expected barrel rate ≈ 6.3%
- 6.3% ranks at ~31st in the qualified pool → effective Barrel **~31**, lower than the hitter's 40 (monotonic).

For "hitter wants lower" stats (chase, whiff, K), `extract_skill_rate` complements the raw rate first so the Log5 output stays on a hitter-favorable scale, and `hf_to_event_rate` flips it back for display.

## Stats (same label both sides)

All six stats use **Log5 on raw rates** with a league anchor. The hitter-favorable transform per stat:

| Stat | Hitter-favorable transform | Lower-is-better-for-hitter? |
|------|----------------------------|----------------------------|
| xBA | identity | No |
| Barrel % | identity | No |
| BB % | identity | No |
| Chase % | complement | Yes |
| Whiff % | complement | Yes |
| K % | complement | Yes |

## Pipeline

1. **Savant sync** upserts `savant_player_stats` (batters + pitchers).
2. **H2H precompute** (`ptlive.h2h.precompute`):
   - Load pools from DB.
   - For each pair and stat: Log5 expected rate, then rank within the hitter pool distribution.
   - Store actual event rate + effective percentile (1–100).
   - Replace season partition in `h2h_matchup_percentiles`.
3. **UI** calls `GET /api/h2h/matchup?hitter_mlbam_id=&pitcher_mlbam_id=&season=`.

Savant sync runs precompute automatically after a successful player upsert (failure is logged; Savant still succeeds).

## Commands

```bash
make migrate              # applies 20260608000000_h2h_matchup_percentiles.sql
make sync-savant          # Savant fetch + H2H grid rebuild
make sync-h2h             # grid only (needs existing Savant data)
```

## API

- `GET /api/h2h/matchup` — lookup one pair (404 if grid not built).
- `GET /api/h2h/status` — pair count and `last_computed_at` for a season.

## Code map

| Path | Role |
|------|------|
| `backend/ptlive/h2h/metrics.py` | Stat config |
| `backend/ptlive/h2h/matchup_model.py` | Log5 + transforms |
| `backend/ptlive/h2h/pools.py` | Load Savant pools + league means |
| `backend/ptlive/h2h/precompute.py` | Grid + DB upsert |
| `backend/ptlive/api/h2h.py` | REST routes |
| `backend/tests/test_h2h_matchup_model.py` | Unit tests |
| `frontend/src/hooks/useH2hMatchup.ts` | Middle panel fetch |

## Future improvements

- Qualify pool to PT Live `has_mlbam` cards only.
- Platoon / handedness adjustments.
- Shrinkage for small samples.
- Sync page: show grid status + manual “Rebuild H2H” button.
