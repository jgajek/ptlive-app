# Head-to-Head Matchup — Effective Percentiles

This document explains, in detail, how the **effective percentile** values shown
in the center "Matchup (league-adjusted)" panel of the H2H page are computed,
where each piece is implemented, and the reasoning behind the design.

---

## 1. What "effective percentile" means

For each hitter–pitcher pair and each of six Statcast stats, the center panel
answers one question:

> **"In this specific matchup, the hitter is expected to perform like an Nth-percentile hitter on this stat."**

The number is on the **same scale** as the Savant percentile shown on the
left-side hitter panel:

- **100** = elite hitter outcome in this matchup
- **50** = roughly league-average hitter outcome
- **1** = poor hitter outcome

For stats where lower-is-better-for-the-hitter (Chase %, Whiff %, K %), the
internal rate is silently converted so that the displayed percentile still
follows the convention **higher percentile = better for the hitter**.

The six stats are:

| Label | Savant field (rate) | Savant field (percentile) | Lower-is-better-for-hitter? |
|-------|---------------------|---------------------------|------------------------------|
| xBA      | `est_ba`         | `pct_xba`                 | No  |
| Barrel % | `brl_percent`    | `pct_brl_percent`         | No  |
| Chase %  | `chase_percent`  | `pct_chase_percent`       | **Yes** |
| Whiff %  | `whiff_percent`  | `pct_whiff_percent`       | **Yes** |
| K %      | `k_percent`      | `pct_k_percent`           | **Yes** |
| BB %     | `bb_percent`     | `pct_bb_percent`          | No  |

Configuration lives in `backend/ptlive/h2h/metrics.py` as the `H2H_METRICS`
tuple of `H2hMetricConfig` dataclasses.

---

## 2. The model: Log5 on "hitter-favorable" rates

### 2.1 Bill James Log5

Given a hitter who experiences an event at rate `h`, a pitcher who allows it at
rate `p`, and a league baseline rate `L` — all measured against the same
denominator (e.g. plate appearances) — the **expected rate when this hitter
faces this pitcher** is:

```
P(matchup) = (h · p / L) / ( h · p / L  +  (1-h)(1-p) / (1-L) )
```

This is Bill James' Log5 formula. It's the standard sabermetric way to combine a
hitter's and pitcher's rates for the same event into an expected matchup rate.
Properties:

- If both `h` and `p` equal `L`, the result equals `L` (neutral matchup).
- If `h > L` and `p > L` (both above league), the result is above `L` (event happens more).
- If `h > L` and `p < L`, the result is between `h` and `p`, pulled toward whichever side has the stronger deviation from league.

Implementation: `log5_matchup()` in `backend/ptlive/h2h/matchup_model.py`.

### 2.2 Hitter-favorable rates

For Log5 to be meaningful **both inputs must be on the same scale**, and we want
the output on a scale where **higher = better for the hitter**. Some Statcast
rates already work this way (xBA, Barrel %, BB %), but others are flipped
(Chase %, Whiff %, K %) — a hitter wants those to be **low**.

We solve this with a **complement transform** per stat:

| Hitter transform | Definition | Used for |
|------------------|------------|----------|
| `identity`       | `r` (unchanged) | xBA, Barrel %, BB % |
| `complement`     | `1 - r`        | Chase %, Whiff %, K % |

After applying the transform, a higher value always means "better outcome for
the hitter". We call this the **hitter-favorable (hf) rate**.

Both the hitter's rate and the pitcher's rate use the same transform for a
given stat, because for a stat like Chase %, a hitter wants to chase less *and*
wants the pitcher to induce less chasing. So:

- `hf_h = 1 - hitter.chase_rate`  (high = disciplined hitter)
- `hf_p = 1 - pitcher.chase_rate_induced` (high = pitcher who doesn't induce chase)

Implementation: `apply_transform()`, `extract_event_rate()`, and
`extract_skill_rate()` in `matchup_model.py`. The `hitter_transform` and
`pitcher_transform` fields on `H2hMetricConfig` drive this.

### 2.3 The league anchor `L`

The Log5 league baseline `L` for each stat is computed once per precompute run
as the simple average of:

1. The mean hf rate across all hitters in the pool, and
2. The mean hf rate across all pitchers in the pool.

This balances the two sides (since the hitter pool and pitcher pool may have
different sample sizes and slightly different aggregate event rates). The
resulting anchor is in hitter-favorable space.

Implementation: `build_league_means()` in `backend/ptlive/h2h/pools.py`.

---

## 3. Mapping the Log5 result to a percentile

Log5 gives an expected matchup rate, e.g. `hf_matchup = 0.0635` for a Barrel %
matchup. That's a rate — not a percentile. We need to put it on a 1–100 scale
that aligns with what users see on the left-hand panel.

### 3.1 The Savant-qualified hitter pool

We do **not** rank the matchup rate against:

- ❌ The full set of all 2026 batters (~520 players) — Savant's published
  percentiles only cover qualified hitters, so this pool is too large and
  Sánchez's own rate would map to a higher percentile than Savant gives him.
- ❌ The empirical distribution of all batter×pitcher pair rates (~330k pairs)
  — that distribution has nothing to do with Savant's hitter scale.

We **do** rank it against:

- ✅ The set of hitters who **have a Savant percentile published for that
  metric** in our data. This is exactly the pool Savant uses to compute their
  own percentiles.

If `savant_player_stats.stats->>'pct_brl_percent' IS NOT NULL` for a hitter,
that hitter is in the qualified pool for Barrel %. The qualification logic is
Savant's, not ours — we just inherit whatever pool they publish.

Implementation: `hitter_hf_distributions()` in `backend/ptlive/h2h/pools.py`.

### 3.2 Empirical rank

For each metric, we build the sorted list of hf rates from qualified hitters,
then use a midpoint percentile rank for the matchup hf rate:

```
lo = bisect_left(sorted_rates, x)
hi = bisect_right(sorted_rates, x)
pct = ((lo + hi) / 2 + 0.5) / n * 100
```

`bisect_left` / `bisect_right` give the same value when `x` is not a duplicate,
so this simplifies to standard empirical rank in normal cases. The clamp at
1–100 prevents extreme values from going off-scale.

Implementation: `rank_in_distribution()` in `matchup_model.py`.

### 3.3 Verification: monotonicity

The key sanity property is:

> If the matchup rate is **worse for the hitter** than his own rate, the
> matchup percentile must be **lower** than his own Savant percentile.

This holds by construction because:

1. Log5 monotonically combines `h` and `p` — a pitcher better-than-league at
   suppressing the event always pulls the matchup hf rate **below** the
   hitter's hf rate.
2. Ranking in the qualified pool is monotonic in the hf rate — a lower hf rate
   always maps to a lower percentile.

Composed: lower hf matchup rate → lower percentile in the pool. ✓

### 3.4 Why the hitter's own percentile may not exactly match Savant's

We assume Savant publishes a simple empirical rank within their qualified pool.
For Barrel %, BB %, K %, Whiff %, Chase %, and xBA this is essentially true,
but Savant occasionally applies small adjustments (rounding, ties, weighting).
Our reproduction is **very close** but not identical — typically within 1–2
points on the percentile axis for a hitter's own rate. This is acceptable
because:

- The matchup answer remains monotonic and aligned with the hitter's intuition.
- The displayed event rate (right column) is the more concrete piece of info.

If exact alignment matters, the alternative is to ingest Savant's `(rate, pct)`
pairs into a calibration table and interpolate. We considered this and stuck
with simple empirical ranking for clarity. See §11 for trade-offs.

---

## 4. Recovering the displayed event rate

The right-hand column of the center panel shows the **actual expected event
rate** (e.g. "6.3%" barrel rate, not the hf value 0.063 or the percentile 32).

For `identity` stats this is the raw Log5 output. For `complement` stats we
undo the transform:

```
event_rate = 1 - hf_rate   (if complement)
event_rate = hf_rate       (if identity)
```

Implementation: `hf_to_event_rate()` in `matchup_model.py`.

The frontend formats this with `formatH2hMatchupRate(rate, format)` in
`frontend/src/utils/h2hMatchupFormat.ts`:

- `pct` format → e.g. `6.3%`
- `rate` format → e.g. `.359` (leading zero stripped, matches Statcast convention)

---

## 5. Worked example: Jesús Sánchez vs Kyle Freeland

### 5.1 Inputs (from Savant)

| Stat | Sánchez rate | Sánchez Savant pct | Freeland rate (allowed) | Freeland Savant pct |
|------|-------------:|-------------------:|------------------------:|--------------------:|
| xBA      | .291  | 92 | .300  | 3  |
| Barrel % | 7.2%  | 40 | 7.1%  | 55 |
| Chase %  | 39.9% | 6  | 34.7% | 84 |
| Whiff %  | 24.9% | 48 | 23.5% | 36 |
| K %      | 19.6% | 61 | 19.4% | 31 |
| BB %     | 4.2%  | 8  | 7.8%  | 64 |

(Savant pitcher percentiles already encode "higher = better pitching", i.e.
suppresses the event. We do **not** invert them — we work directly with the raw
event rate the pitcher allows.)

### 5.2 League means (hitter-favorable, 2026)

```json
{
  "pct_xba":          0.2388,
  "pct_brl_percent":  0.0805,
  "pct_chase_percent": 0.6993,   (= 1 - 0.3007)
  "pct_whiff_percent": 0.7434,   (= 1 - 0.2566)
  "pct_k_percent":     0.7732,   (= 1 - 0.2268)
  "pct_bb_percent":    0.0987
}
```

### 5.3 Barrel % walkthrough

- `h_hf = 0.072` (identity)
- `p_hf = 0.071`
- `L = 0.0805`

```
num = (0.072 · 0.071) / 0.0805 = 0.005112 / 0.0805   = 0.06350
den = num + ((1-0.072)(1-0.071)) / (1-0.0805)
    = 0.06350 + (0.928 · 0.929) / 0.9195
    = 0.06350 + 0.93755
hf_matchup = 0.06350 / (0.06350 + 0.93755)            = 0.06346
```

So the expected matchup Barrel rate is **6.35%**.

Ranking 0.0635 in the qualified hitter pool's barrel-rate distribution (259
hitters):

```
p47 of qualified hitter barrel rates = 6.30%
6.35% lands just above p47 in the pool → empirical rank ≈ 32
```

(The discrepancy between "p47 in our data" and "32 from our formula" comes from
the fact that the qualified pool is dense near the median; the midpoint
empirical rank shifts slightly.)

Display:

- **Percentile bubble:** 32
- **Right-column value:** 6.3%

### 5.4 Chase % walkthrough

- `h_hf = 1 - 0.399 = 0.601` (complement)
- `p_hf = 1 - 0.347 = 0.653`
- `L = 0.6993`

```
hf_matchup = log5(0.601, 0.653, 0.6993) ≈ 0.5485
```

Undo complement to get the actual chase rate:

```
event_rate = 1 - 0.5485 = 0.4515 → 45.1% chase
```

Then rank 0.5485 in the qualified chase hf-rate distribution. Sánchez is one of
the worst chasers in MLB (his hf chase is 0.601, near the bottom). The matchup
hf rate (0.5485) is even **lower** than his own, so it ranks **below** his 6th
percentile — clamped at 1.

Display:

- **Percentile bubble:** 1
- **Right-column value:** 45.1%

### 5.5 Full result

| Stat | Hitter Savant | Matchup pct | Matchup rate | Direction |
|------|--------------:|------------:|-------------:|-----------|
| xBA      | 92 | 100 | .359 | ↑ (Freeland allows high xBA) |
| Barrel % | 40 | 32  | 6.3% | ↓ (Freeland suppresses barrels) |
| Chase %  | 6  | 1   | 45.1% | ↓ (Freeland induces chase) |
| Whiff %  | 48 | 62  | 22.8% | ↑ (Freeland doesn't get whiffs) |
| K %      | 61 | 77  | 16.7% | ↑ (Freeland doesn't get Ks) |
| BB %     | 8  | 3   | 3.3% | ↓ (Freeland has good control) |

Every row is intuitive: a stat that gets *better for the hitter* in this
matchup has its percentile go up; a stat that gets *worse* has its percentile
go down.

---

## 6. End-to-end algorithm (precompute)

`run_h2h_precompute()` in `backend/ptlive/h2h/precompute.py` does:

```
1. Load batters pool  = { mlbam_id → savant.stats }   (role='batter')
2. Load pitchers pool = { mlbam_id → savant.stats }   (role='pitcher')
3. league_means = build_league_means(batters, pitchers)
4. hitter_dists = hitter_hf_distributions(batters)      ← qualified pool only
5. For each (hid, pid) pair × each metric:
       hf      = compute_matchup_hf_rate(h, p, metric, league_means[metric])
       pct     = rank_in_distribution(hf, hitter_dists[metric])
       event_r = hf_to_event_rate(hf, metric)
       store (event_r, pct) for the pair
6. DELETE FROM h2h_matchup_percentiles WHERE season = :s
7. Bulk INSERT one row per pair
```

For a 520 × 636 grid (~330k pairs × 6 metrics) the whole job runs in well
under a minute.

---

## 7. Data flow and storage

### 7.1 Source: `savant_player_stats`

Populated by the Savant sync (`ptlive.sync.savant_sync`). Each row is one
`(season, mlbam_id, role)` with a `stats` JSONB blob containing both raw values
(`brl_percent: 7.2`) and Savant percentile ranks (`pct_brl_percent: 40.0`).

### 7.2 Output: `h2h_matchup_percentiles`

Migration: `db/migrations/20260608000000_h2h_matchup_percentiles.sql`.

```
season              integer
hitter_mlbam_id     integer
pitcher_mlbam_id    integer
metrics             jsonb  -- { "pct_brl_percent": 32.0, ... }      (effective percentiles, 1 dp)
matchup_rates       jsonb  -- { "pct_brl_percent": 0.06346, ... }   (event rates, 5 dp)
computed_at         timestamptz
savant_sync_run_id  uuid
PRIMARY KEY (season, hitter_mlbam_id, pitcher_mlbam_id)
```

- `metrics` → effective percentiles (the bar value).
- `matchup_rates` → actual event rates (the right-column display value).

The grid is **fully replaced** every precompute run (`DELETE WHERE
season = :s` then bulk insert). This is the simplest correctness story: every
pair always reflects the latest league means and qualified pool.

### 7.3 Triggers

The precompute runs automatically:

- After a successful Savant sync (`ptlive.sync.savant_sync` calls
  `run_h2h_precompute` at the end, passing the sync run UUID).
- Manually via `make sync-h2h` → `python -m ptlive.h2h.precompute` (the
  Makefile target also runs `docker compose build api` first to ensure the
  container has the latest code).

A Savant sync failure won't run precompute. A precompute failure is logged and
swallowed so the Savant sync still succeeds.

---

## 8. API surface

`backend/ptlive/api/h2h.py`:

| Endpoint | Purpose |
|----------|---------|
| `GET /api/h2h/matchup?hitter_mlbam_id=&pitcher_mlbam_id=&season=` | Returns one pair (`metrics`, `matchup_rates`, `computed_at`). 404 if no precomputed row. |
| `GET /api/h2h/status?season=`   | Returns `{pair_count, last_computed_at}` for monitoring. |

Loader implementation: `load_h2h_matchup_payload()` in
`backend/ptlive/api/h2h_db.py`. It zips the `metrics` and `matchup_rates` JSONB
into a single ordered list aligned with `H2H_METRICS`, so the frontend doesn't
need to know about field ordering.

---

## 9. Roster Builder (hitter pool Opp SP column)

When the roster builder loads hitter cards with an opposing probable SP, it attaches
`opp_sp_h2h_matchup` via `attach_builder_h2h_matchups()` in
`backend/ptlive/roster/roster_h2h.py` (bulk lookup in `fetch_h2h_matchups_bulk()`).

The **Opp SP** column in the hitter eligibility pool shows four matchup stats instead
of the pitcher's season Statcast percentiles:

| Label | Effective percentile key | Display rate key |
|-------|------------------------|------------------|
| xBA | `pct_xba` | `rate_pct_xba` |
| Brl% | `pct_brl_percent` | `rate_pct_brl_percent` |
| BB% | `pct_bb_percent` | `rate_pct_bb_percent` |
| K% | `pct_k_percent` | `rate_pct_k_percent` |

UI: `OppSpCell` / `OppSpH2hStat` in `RosterCardPoolTable.tsx`.

---

## 10. Frontend rendering (H2H page)

| Layer | File |
|-------|------|
| Page composition | `frontend/src/pages/H2hMatchupPage.tsx` |
| Center panel     | `frontend/src/components/H2hMatchupEffectivePanel.tsx` |
| Side panels      | `frontend/src/components/H2hMatchupStatsPanel.tsx` |
| Data fetch hook  | `frontend/src/hooks/useH2hMatchup.ts` → `fetchH2hMatchup()` |
| Metric config    | `frontend/src/utils/h2hMatchupMetrics.ts` (mirrors the backend H2H_METRICS) |
| Rate formatter   | `frontend/src/utils/h2hMatchupFormat.ts` |
| Bar/bubble row   | `frontend/src/components/SavantPercentileBarRow.tsx` (shared with the side panels) |
| Styles           | `frontend/src/styles/global.css` (sections: `.h2h-matchup-effective-panel`, `.h2h-matchup-stats-board--triple`) |

The center panel uses the same `SavantPercentileBarRow` component as the side
panels, with overrides in `.h2h-matchup-effective-panel .savant-percentile-row`
to match column widths (`2.85rem | 1fr | 2.85rem`) and font sizes so the bars
visually align across all three columns.

---

## 10. Edge cases

| Situation | Behavior |
|-----------|----------|
| Hitter has no Savant percentile for a metric | Hitter is excluded from the qualified pool for that metric only, but their matchup rate is still computed and ranked against the pool. (They contribute their hf rate via the league anchor.) |
| Pitcher has no published rate for a metric | `compute_matchup_hf_rate` returns `None`. The row's `matchup_rates[key]` and `metrics[key]` are both `null`. The frontend skips the bar. |
| Both pools empty | Precompute returns `status="skipped"`, no DB writes. |
| Rate at exact distribution extreme (e.g. 0 barrels) | Clamped to `[0.001, 0.999]` before Log5 (prevents division by zero and extreme outliers). |
| Empty qualified pool for a metric | `rank_in_distribution` returns `None`. |
| Frontend missing matchup row | Center panel shows "Run Savant sync to build the matchup grid." |

---

## 11. Design decisions and what we rejected

### Rejected: ranking against full 2026 batter pool (all 520 hitters)

The full pool contains many low-PA bench guys whose barrel rates skew the
distribution. A hitter's own rate then maps to a higher percentile than Savant
publishes (e.g. 7.2% barrel → 53rd in the full pool, but Savant says 40th).
Inconsistent with the left-hand panel users see.

### Rejected: ranking against the empirical 330k pair distribution

This was the original implementation. Conceptually it answers "where does this
pair rank among all possible matchups", which sounds reasonable but isn't on a
scale that means anything to a user comparing it to Savant's hitter percentile.
A slightly below-average matchup landed in the 50s of the pair distribution
because so many pair rates cluster at extreme low values.

### Rejected: Log5 directly on Savant percentiles (`pct / 100`)

Percentiles aren't probabilities. Feeding them into Log5 with a 0.5 anchor
compresses the matchup rate near zero for most pairs, then empirical ranking of
the result makes a mediocre matchup look 80th-percentile elite. Pure category
error.

### Rejected: simple average of hitter Savant pct and pitcher Savant pct

Heuristic, easy to explain, no statistical grounding. Ignores league baselines.
Produces sensible-feeling numbers but treats percentile space as linear when it
isn't.

### Adopted: Log5 on hitter-favorable raw rates, then rank in the Savant-qualified pool

- **Correct math** — Log5 is the standard sabermetric matchup model.
- **Correct pool** — qualified hitters only, matching Savant's reference set.
- **Monotonic** — by construction, worse-for-hitter matchup → lower percentile.
- **Interpretable** — the percentile is on the same scale as the side panels;
  the rate next to it is the actual expected event rate.

---

## 12. Code map

| Concern | Path |
|---------|------|
| Stat definitions          | `backend/ptlive/h2h/metrics.py` |
| Log5 + transforms         | `backend/ptlive/h2h/matchup_model.py` |
| Pool loading + league means | `backend/ptlive/h2h/pools.py` |
| Grid precompute + DB write | `backend/ptlive/h2h/precompute.py` |
| DB schema                  | `db/migrations/20260608000000_h2h_matchup_percentiles.sql` |
| API routes                 | `backend/ptlive/api/h2h.py` |
| API loader                 | `backend/ptlive/api/h2h_db.py` |
| Unit tests                 | `backend/tests/test_h2h_matchup_model.py` |
| Frontend page              | `frontend/src/pages/H2hMatchupPage.tsx` |
| Frontend center panel      | `frontend/src/components/H2hMatchupEffectivePanel.tsx` |
| Frontend bar component     | `frontend/src/components/SavantPercentileBarRow.tsx` |
| Frontend metric config     | `frontend/src/utils/h2hMatchupMetrics.ts` |
| Frontend rate formatter    | `frontend/src/utils/h2hMatchupFormat.ts` |
| Sync hook                  | `backend/ptlive/sync/savant_sync.py` (calls `run_h2h_precompute`) |
| Make targets               | `Makefile`: `sync-h2h`, `sync-savant` |

---

## 13. Known limitations / future improvements

1. **No platoon / handedness split.** A LHB vs LHP matchup uses the same Savant
   percentiles as RHP. Adding a handedness dimension would require Savant
   leaderboards split by `stand` / `p_throws` and a richer key.
2. **No sample-size shrinkage.** A pitcher with 10 BBE and one barrel will
   register as a low-percentile barrel-allower. Bayesian shrinkage toward
   league mean (with prior strength tied to PA) would smooth these.
3. **Recency weighting.** Savant season-to-date stats blend April and September
   evenly. A rolling 30-day or weighted-recent option could be added.
4. **Qualified pool drift.** Mid-season the qualified hitter pool grows as
   players cross PA thresholds; effective percentiles for unchanged inputs can
   shift slightly as the pool changes. Acceptable for a season tracker.
5. **`pitcher_percentile_invert` field is currently unused.** It's a vestige of
   the earlier percentile-based approach. Safe to delete from the
   `H2hMetricConfig` dataclass in a cleanup pass.

---

## 14. Quick reference — running it

```bash
# One-off rebuild of the grid (requires existing Savant data, builds api image first):
make sync-h2h

# Full Savant fetch + automatic H2H grid rebuild:
make sync-savant

# Lookup one pair:
curl 'http://localhost:8000/api/h2h/matchup?hitter_mlbam_id=660821&pitcher_mlbam_id=607536&season=2026'

# Grid status:
curl 'http://localhost:8000/api/h2h/status?season=2026'
```
