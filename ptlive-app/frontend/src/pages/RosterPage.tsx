import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  fetchBoxscoreRefreshStatus,
  refreshBoxscores,
  saveRosterForSlate,
} from "../api/client";
import { RosterBuilderOptimizer } from "../components/RosterBuilderOptimizer";
import { RosterBuilderSlateBar } from "../components/RosterBuilderSlateBar";
import { RosterCardPoolTable } from "../components/RosterCardPoolTable";
import { useRelativeTimeTick } from "../hooks/useRelativeTimeTick";
import { formatRelativeAgo } from "../utils/formatRefreshTime";
import { formatSlateDateLabel } from "../utils/rosterBuilderSlate";
import { PlayerCardLink } from "../components/PlayerCardLink";
import { RosterPoolPanel } from "../components/RosterDailyPpPanel";
import type { RosterBuilderCard, RosterBuilderResponse } from "../types";
import {
  eligibleForSlot,
  ppForSlot,
  ROSTER_SLOTS,
  assignTierSlots,
  rosterIsSaveable,
  tierViolations,
  wouldRosterAcceptCard,
  type RosterSlot,
} from "../utils/rosterRules";
import {
  computeRosterSummaryMetrics,
  formatSummaryMetric,
} from "../utils/rosterSummaryMetrics";
import {
  clearCachedVersionMemory,
  loadRosterBuilderCached,
} from "../utils/dataCache";
import {
  loadRosterAssignments,
  loadSelectedRosterSlot,
  rosterAssignmentsPayload,
  saveRosterAssignments,
  saveSelectedRosterSlot,
  type RosterAssignments,
} from "../utils/rosterStorage";

const SLOT_GROUPS: { label: string; slots: RosterSlot[] }[] = [
  { label: "Field", slots: ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"] },
  { label: "DH / Util", slots: ["DH", "UTIL1", "UTIL2"] },
  { label: "Starters", slots: ["SP1", "SP2"] },
  { label: "Relief", slots: ["RP1", "RP2"] },
];

export function RosterPage() {
  const [data, setData] = useState<RosterBuilderResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedSlot, setSelectedSlot] = useState<RosterSlot | null>(
    () => loadSelectedRosterSlot(),
  );
  const [assignments, setAssignments] = useState<RosterAssignments>({});
  const [boxRefreshing, setBoxRefreshing] = useState(false);
  const [savingRoster, setSavingRoster] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedRosterAt, setSavedRosterAt] = useState<string | null>(null);

  const reloadBuilder = useCallback(
    async (slot: RosterSlot | null, opts?: { refreshBase?: boolean }) => {
      const forceRefresh = opts?.refreshBase ?? data == null;
      const refreshBase = forceRefresh || data == null;
      if (refreshBase) {
        if (forceRefresh) clearCachedVersionMemory();
        const base = await loadRosterBuilderCached({
          days: 7,
          forceRefresh,
          onCached: forceRefresh
            ? undefined
            : (cached) => {
                setData(cached);
                setLoading(false);
              },
        });
        setData(base);
        if (!slot) return base;
        const enriched = await loadRosterBuilderCached({
          days: 7,
          slot,
          forceRefresh,
        });
        setData(enriched);
        return enriched;
      }
      if (slot) {
        const enriched = await loadRosterBuilderCached({
          days: 7,
          slot,
          onCached: (cached) => setData(cached),
        });
        setData(enriched);
        return enriched;
      }
      const base = await loadRosterBuilderCached({ days: 7 });
      setData(base);
      return base;
    },
    [data],
  );

  const selectSlot = useCallback((slot: RosterSlot) => {
    setSelectedSlot(slot);
    saveSelectedRosterSlot(slot);
  }, []);

  const skipSlotEffect = useRef(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    void (async () => {
      try {
        const base = await loadRosterBuilderCached({
          days: 7,
          onCached: (cached) => {
            if (cancelled) return;
            setData(cached);
            setAssignments(loadRosterAssignments(cached.season));
            setLoading(false);
          },
        });
        if (cancelled) return;
        setData(base);
        setAssignments(loadRosterAssignments(base.season));
        setLoading(false);
        if (selectedSlot) {
          const enriched = await loadRosterBuilderCached({
            days: 7,
            slot: selectedSlot,
            onCached: (cached) => {
              if (!cancelled) setData(cached);
            },
          });
          if (!cancelled) setData(enriched);
        }
      } catch (e: unknown) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to load roster builder");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
    // Initial load only; slot changes handled below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (skipSlotEffect.current) {
      skipSlotEffect.current = false;
      return;
    }
    void reloadBuilder(selectedSlot).catch((e: Error) => setError(e.message));
  }, [selectedSlot, reloadBuilder]);

  const builderSlateDate = data?.builder_slate?.slate_date;

  useEffect(() => {
    if (!data) {
      setSavedRosterAt(null);
      return;
    }
    const meta =
      data.saved_roster_builder ??
      (data.saved_roster?.slate_date === builderSlateDate ? data.saved_roster : null);
    setSavedRosterAt(meta?.saved_at ?? null);
  }, [
    data,
    builderSlateDate,
    data?.saved_roster,
    data?.saved_roster_builder,
  ]);

  const saveCurrentRoster = useCallback(
    async (slateDate: string) => {
      setSavingRoster(true);
      setSaveError(null);
      try {
        const result = await saveRosterForSlate(
          slateDate,
          rosterAssignmentsPayload(assignments),
        );
        if (result.saved_at) setSavedRosterAt(result.saved_at);
        return true;
      } catch (e: unknown) {
        setSaveError(e instanceof Error ? e.message : "Failed to save roster");
        return false;
      } finally {
        setSavingRoster(false);
      }
    },
    [assignments],
  );

  const nowMs = useRelativeTimeTick();
  const pastCutoffRefetch = useRef(false);

  const pollBoxRefresh = useCallback(() => {
    const tick = () => {
      fetchBoxscoreRefreshStatus()
        .then((st) => {
          if (st.running) {
            setBoxRefreshing(true);
            window.setTimeout(tick, 2000);
            return;
          }
          setBoxRefreshing(false);
          if (!st.last_error) {
            void reloadBuilder(selectedSlot, { refreshBase: true });
          }
        })
        .catch(() => setBoxRefreshing(false));
    };
    tick();
  }, [reloadBuilder, selectedSlot]);

  const onRefreshBoxscores = useCallback(() => {
    setBoxRefreshing(true);
    refreshBoxscores()
      .then((r) => {
        if (r.status === "running" || r.status === "started") {
          pollBoxRefresh();
          return;
        }
        setBoxRefreshing(false);
        void reloadBuilder(selectedSlot, { refreshBase: true });
      })
      .catch(() => setBoxRefreshing(false));
  }, [pollBoxRefresh, reloadBuilder, selectedSlot]);

  const cardById = useMemo(() => {
    const m = new Map<number, RosterBuilderCard>();
    for (const c of data?.cards ?? []) m.set(c.card_id, c);
    return m;
  }, [data]);

  const usedCardIds = useMemo(() => new Set(Object.values(assignments)), [assignments]);

  const usedBrefids = useMemo(() => {
    const s = new Set<string>();
    for (const id of usedCardIds) {
      const c = cardById.get(id);
      const b = c?.brefid?.trim();
      if (b) s.add(b);
    }
    return s;
  }, [usedCardIds, cardById]);

  const assignedCards = useMemo(() => {
    const out: RosterBuilderCard[] = [];
    for (const slot of ROSTER_SLOTS) {
      const id = assignments[slot];
      if (id == null) continue;
      const c = cardById.get(id);
      if (c) out.push(c);
    }
    return out;
  }, [assignments, cardById]);

  const tierUsage = useMemo(() => assignTierSlots(assignedCards), [assignedCards]);
  const violations = useMemo(() => tierViolations(assignedCards), [assignedCards]);
  const filledCount = assignedCards.length;
  const canSaveRoster = rosterIsSaveable(assignments, assignedCards);

  const playingSlateDate = data?.scoring_slate?.slate_date;
  const slatesDiverged = Boolean(
    playingSlateDate && builderSlateDate && playingSlateDate !== builderSlateDate,
  );
  const saveTargetSlateDate = builderSlateDate ?? playingSlateDate;

  useEffect(() => {
    const slate = data?.builder_slate;
    const anchorCutoff = slate?.anchor_cutoff_at;
    if (!anchorCutoff || !builderSlateDate || !slate.scoring_day) {
      pastCutoffRefetch.current = false;
      return;
    }
    // After anchor cutoff the builder advances to the next calendar day. Only
    // auto-lock while the UI still targets the anchor day; never copy a
    // next-slate lineup onto the leaderboard playing slate.
    if (builderSlateDate !== slate.scoring_day) {
      pastCutoffRefetch.current = false;
      return;
    }
    const cutoffMs = new Date(anchorCutoff).getTime();
    if (Number.isNaN(cutoffMs) || nowMs < cutoffMs) {
      pastCutoffRefetch.current = false;
      return;
    }
    if (pastCutoffRefetch.current) return;
    pastCutoffRefetch.current = true;
    const slateToSave = slate.scoring_day;
    const attemptSave = canSaveRoster
      ? saveCurrentRoster(slateToSave)
      : Promise.resolve(false);
    void attemptSave.finally(() => {
      void reloadBuilder(selectedSlot, { refreshBase: true });
    });
  }, [
    builderSlateDate,
    canSaveRoster,
    data?.builder_slate,
    nowMs,
    reloadBuilder,
    saveCurrentRoster,
    selectedSlot,
  ]);

  const onSaveRoster = useCallback(() => {
    if (!saveTargetSlateDate) return;
    void saveCurrentRoster(saveTargetSlateDate);
  }, [saveCurrentRoster, saveTargetSlateDate]);

  const assignCard = useCallback(
    (slot: RosterSlot, cardId: number) => {
      if (!data) return;
      const card = cardById.get(cardId);
      if (!card) return;
      if (!wouldRosterAcceptCard(assignedCards, card)) return;
      const bref = card?.brefid?.trim();
      setAssignments((prev) => {
        const next: RosterAssignments = { ...prev, [slot]: cardId };
        if (bref) {
          for (const s of ROSTER_SLOTS) {
            if (s === slot) continue;
            const otherId = next[s];
            if (otherId == null) continue;
            const other = cardById.get(otherId);
            if (other?.brefid?.trim() === bref) delete next[s];
          }
        }
        saveRosterAssignments(data.season, next);
        return next;
      });
    },
    [data, cardById, assignedCards],
  );

  const clearSlot = useCallback(
    (slot: RosterSlot) => {
      if (!data) return;
      setAssignments((prev) => {
        const next = { ...prev };
        delete next[slot];
        saveRosterAssignments(data.season, next);
        return next;
      });
    },
    [data],
  );

  const clearAll = useCallback(() => {
    if (!data) return;
    setAssignments({});
    saveRosterAssignments(data.season, {});
  }, [data]);

  const applyOptimizedRoster = useCallback(
    (optimized: RosterAssignments) => {
      if (!data) return;
      setAssignments(optimized);
      saveRosterAssignments(data.season, optimized);
      setSelectedSlot(null);
    },
    [data],
  );

  const eligibleForSelected = useMemo(() => {
    if (!selectedSlot || !data) return [];
    return data.cards
      .filter((c) => {
        if (usedCardIds.has(c.card_id)) return false;
        const b = c.brefid?.trim();
        if (b && usedBrefids.has(b)) return false;
        return eligibleForSlot(c.position_code, c.pitcher_subtype, selectedSlot, {
          isTwoWay: c.is_two_way,
          brefid: c.brefid,
        });
      })
      .map((c) => ({
        ...c,
        pp_for_slot:
          c.pp_for_slot ??
          ppForSlot(
            selectedSlot,
            c.pp_bat_period,
            c.pp_sp_period,
            c.pp_rp_period,
          ),
      }))
  }, [data, selectedSlot, usedCardIds, usedBrefids]);

  const rosterSummary = useMemo(
    () => computeRosterSummaryMetrics(assignments, cardById),
    [assignments, cardById],
  );

  if (loading) return <div className="loading">Loading roster builder…</div>;
  if (error) return <div className="error">Failed to load roster builder: {error}</div>;
  if (!data) return null;

  const hasCards = data.card_count > 0;

  return (
    <div className="roster-builder-page">
      <header className="page-header roster-builder-header">
        <div className="page-header-text">
          <h1>Roster Builder</h1>
          <p>
            {data.season} season · {data.card_count} Live cards · Rolling PP:{" "}
            {data.pp_period_hitter_games} hitter team games /{" "}
            {data.pp_period_pitcher_apps} SP·RP apps (through {data.pp_period_through})
          </p>
        </div>
        <div className="roster-builder-header-actions">
          <button
            type="button"
            className="btn-primary"
            onClick={onSaveRoster}
            disabled={!canSaveRoster || savingRoster || !saveTargetSlateDate}
            title={
              canSaveRoster && saveTargetSlateDate
                ? `Save lineup for slate ${saveTargetSlateDate}`
                : "Fill all slots and fix tier limits to save"
            }
          >
            {savingRoster
              ? "Saving…"
              : saveTargetSlateDate
                ? `Save roster (${saveTargetSlateDate})`
                : "Save roster"}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={onRefreshBoxscores}
            disabled={boxRefreshing}
          >
            {boxRefreshing ? "Refreshing…" : "Refresh boxscores"}
          </button>
        </div>
      </header>

      {saveError ? <div className="error roster-builder-save-error">{saveError}</div> : null}

      {slatesDiverged && playingSlateDate && builderSlateDate ? (
        <p className="roster-builder-slate-diverged-notice" role="status">
          Leaderboard uses <strong>{formatSlateDateLabel(playingSlateDate)}</strong>. The builder
          below is for <strong>{formatSlateDateLabel(builderSlateDate)}</strong>. Use{" "}
          <strong>Save roster</strong> to store your lineup for{" "}
          {formatSlateDateLabel(builderSlateDate)}.
        </p>
      ) : null}

      {savedRosterAt && saveTargetSlateDate ? (
        <p className="roster-builder-saved-notice">
          Saved for slate {formatSlateDateLabel(saveTargetSlateDate)} ·{" "}
          {formatRelativeAgo(savedRosterAt)}
        </p>
      ) : null}

      {data.builder_slate ? (
        <RosterBuilderSlateBar slate={data.builder_slate} nowMs={nowMs} />
      ) : null}

      {hasCards ? <RosterBuilderOptimizer onApply={applyOptimizedRoster} /> : null}

      {!hasCards ? (
        <p className="sync-notice">
          No PT Live cards in the database. On the <Link to="/sync">Sync</Link> page, upload your
          OOTP <code>pt_card_list.csv</code> under <strong>PT Live card database</strong>, then run{" "}
          <code>make sync</code> for injury status and <code>make sync-boxscores</code> for weekly PP.
        </p>
      ) : (
        <div className="section-stack">
          <section
            className={`card roster-builder-summary${violations.length ? " roster-builder-summary--invalid" : ""}`}
            aria-label="Roster summary"
          >
            <header
              className="team-panel-header roster-builder-summary-header"
              role="status"
            >
              <div className="roster-builder-summary-main">
                <h2 className="team-panel-title">My roster</h2>
                <p className="roster-builder-summary-tier">
                  {violations.length > 0 ? (
                    <>
                      <strong>Tier limits exceeded:</strong> {violations.join(" · ")}
                    </>
                  ) : (
                    <>
                      Tier limits OK — Perfect {tierUsage.used.perfect}/{tierUsage.caps.perfect},
                      Diamond {tierUsage.used.diamond}/{tierUsage.caps.diamond}, Gold{" "}
                      {tierUsage.used.gold}/{tierUsage.caps.gold}
                    </>
                  )}
                </p>
              </div>
              <span className="team-panel-meta">
                {filledCount}/{ROSTER_SLOTS.length} slots
              </span>
              <div className="roster-builder-summary-stats">
                <span className="leaderboard-header-stat">
                  <span className="leaderboard-header-stat-label">MED PP</span>
                  <span className="leaderboard-header-stat-value">
                    {formatSummaryMetric(rosterSummary.med_pp_sum)}
                  </span>
                </span>
                <span className="leaderboard-header-stat">
                  <span className="leaderboard-header-stat-label">PP/G</span>
                  <span className="leaderboard-header-stat-value">
                    {formatSummaryMetric(rosterSummary.pp_per_game_sum)}
                  </span>
                </span>
                <span className="leaderboard-header-stat">
                  <span className="leaderboard-header-stat-label">BATX E[PP]</span>
                  <span className="leaderboard-header-stat-value">
                    {formatSummaryMetric(rosterSummary.batx_pp_total)}
                  </span>
                </span>
                <span className="leaderboard-header-stat">
                  <span className="leaderboard-header-stat-label">RW E[PP]</span>
                  <span className="leaderboard-header-stat-value">
                    {formatSummaryMetric(rosterSummary.rotowire_pp_total)}
                  </span>
                </span>
                <span className="leaderboard-header-stat">
                  <span className="leaderboard-header-stat-label">Odds E[PP]</span>
                  <span className="leaderboard-header-stat-value">
                    {formatSummaryMetric(rosterSummary.odds_pp_total)}
                  </span>
                </span>
              </div>
            </header>
          </section>

          <div className="roster-builder-layout">
            <section className="card team-roster-panel roster-slots-panel" aria-label="Roster slots">
              <header className="team-panel-header">
                <h2 className="team-panel-title">Roster slots</h2>
                <button
                  type="button"
                  className="team-panel-header-btn"
                  onClick={clearAll}
                  disabled={filledCount === 0}
                >
                  Clear roster
                </button>
              </header>
              <div className="team-roster-panel-body">
                <p className="roster-slots-hint">
                  Select a slot, then choose an eligible card from the pool.
                </p>
                {SLOT_GROUPS.map((group) => (
                  <div key={group.label} className="roster-slot-group">
                    <h3 className="roster-slot-group-title">{group.label}</h3>
                    <ul className="roster-slot-list">
                      {group.slots.map((slot) => {
                        const cardId = assignments[slot];
                        const card = cardId != null ? cardById.get(cardId) : undefined;
                        const isSelected = selectedSlot === slot;
                        return (
                          <li key={slot}>
                            <button
                              type="button"
                              className={`roster-slot-btn ${isSelected ? "active" : ""} ${card ? "filled" : "empty"}`}
                              onClick={() => selectSlot(slot)}
                            >
                              <span className="roster-slot-label">{slot}</span>
                              {card ? (
                                <span className="roster-slot-card">
                                  <PlayerCardLink
                                    name={card.player_name ?? "—"}
                                    cardId={card.card_id}
                                    mlbamId={card.mlbam_id}
                                    className="roster-slot-name"
                                  />
                                  <span className="roster-slot-meta">
                                    {card.mlb_team_abbr ?? "—"} · {card.tier} {card.card_value}
                                  </span>
                                </span>
                              ) : (
                                <span className="roster-slot-empty">Empty</span>
                              )}
                            </button>
                            {card ? (
                              <button
                                type="button"
                                className="roster-slot-clear"
                                title={`Remove from ${slot}`}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  clearSlot(slot);
                                }}
                              >
                                ×
                              </button>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            </section>

            <RosterPoolPanel
              selectedSlot={selectedSlot}
              eligibleCount={eligibleForSelected.length}
              cardsTab={
                selectedSlot ? (
                  <RosterCardPoolTable
                    selectedSlot={selectedSlot}
                    cards={eligibleForSelected}
                    assignedCards={assignedCards}
                    matchupDate={data.matchups?.matchup_date}
                    scoringSlateDate={data.builder_slate?.slate_date}
                    onAssign={(cardId) => assignCard(selectedSlot, cardId)}
                  />
                ) : null
              }
            />
          </div>
        </div>
      )}
    </div>
  );
}

