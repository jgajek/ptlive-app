import { useCallback, useEffect, useState } from "react";
import {
  fetchRosterOptimizerStatus,
  optimizeRosterBuilder,
} from "../api/client";
import type {
  RosterOptimizeResponse,
  RosterOptimizerStatus,
} from "../types";
import { formatSlateDateLabel } from "../utils/rosterBuilderSlate";
import { ROSTER_SLOTS } from "../utils/rosterRules";
import type { RosterAssignments } from "../utils/rosterStorage";

type ProjectionSource = "batx" | "rotowire" | "odds";

function projectionSourceLabel(src: string): string {
  if (src === "batx") return "THE BAT X";
  if (src === "rotowire") return "RotoWire";
  if (src === "odds") return "Odds";
  return src.toUpperCase();
}

interface RosterBuilderOptimizerProps {
  onApply: (assignments: RosterAssignments) => void;
}

export function RosterBuilderOptimizer({ onApply }: RosterBuilderOptimizerProps) {
  const [status, setStatus] = useState<RosterOptimizerStatus | null>(null);
  const [source, setSource] = useState<ProjectionSource>("batx");
  const [rpMaxRating, setRpMaxRating] = useState(79);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RosterOptimizeResponse | null>(null);

  useEffect(() => {
    fetchRosterOptimizerStatus()
      .then((s) => {
        setStatus(s);
        if (!s.batx.available) {
          if (s.odds?.available) setSource("odds");
          else if (s.rotowire.available) setSource("rotowire");
        }
      })
      .catch(() => setStatus(null));
  }, []);

  const runOptimize = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await optimizeRosterBuilder({
        projection_source: source,
        rp_max_rating: rpMaxRating,
      });
      setResult(res);
    } catch (e) {
      setResult(null);
      setError(e instanceof Error ? e.message : "Optimization failed");
    } finally {
      setLoading(false);
    }
  }, [source, rpMaxRating]);

  const sourceReady =
    source === "batx"
      ? status?.batx.available
      : source === "odds"
        ? status?.odds?.available
        : status?.rotowire.available;

  return (
    <section className="card roster-builder-optimizer" aria-label="Lineup optimizer">
      <header className="team-panel-header roster-builder-optimizer-header">
        <div>
          <h2 className="team-panel-title">Lineup optimizer</h2>
          <p className="roster-builder-optimizer-sub">
            Maximize projected PP under Live PT tier caps (15 slots, eligibility, tier
            limits).
            {source === "odds" ? (
              <>
                {" "}
                Odds mode may leave RP1/RP2 empty when reliever props are missing.
              </>
            ) : null}
          </p>
        </div>
      </header>

      <div className="roster-builder-optimizer-body">
        <fieldset className="roster-builder-optimizer-sources">
          <legend className="roster-builder-optimizer-legend">Projections</legend>
          <label className="roster-builder-optimizer-radio">
            <input
              type="radio"
              name="optimizer-source"
              value="batx"
              checked={source === "batx"}
              onChange={() => setSource("batx")}
              disabled={status != null && !status.batx.available}
            />
            <span>
              THE BAT X
              {status ? (
                <span className="muted roster-builder-optimizer-hint">
                  {" "}
                  · {status.batx.mapped_hitters} hitters, {status.batx.mapped_sp} SP
                  {status.batx.slate_date
                    ? ` · ${formatSlateDateLabel(status.batx.slate_date)}`
                    : ""}
                </span>
              ) : null}
            </span>
          </label>
          <label className="roster-builder-optimizer-radio">
            <input
              type="radio"
              name="optimizer-source"
              value="rotowire"
              checked={source === "rotowire"}
              onChange={() => setSource("rotowire")}
              disabled={status != null && !status.rotowire.available}
            />
            <span>
              RotoWire
              {status?.rotowire.available ? (
                <span className="muted roster-builder-optimizer-hint">
                  {" "}
                  · {status.rotowire.rows_matched ?? 0} cards
                  {status.rotowire.slate_date
                    ? ` · ${formatSlateDateLabel(status.rotowire.slate_date)}`
                    : ""}
                </span>
              ) : (
                <span className="muted roster-builder-optimizer-hint">
                  {" "}
                  · upload on Sync
                </span>
              )}
            </span>
          </label>
          <label className="roster-builder-optimizer-radio">
            <input
              type="radio"
              name="optimizer-source"
              value="odds"
              checked={source === "odds"}
              onChange={() => setSource("odds")}
              disabled={status != null && !status.odds?.available}
            />
            <span>
              Odds
              {status?.odds ? (
                <span className="muted roster-builder-optimizer-hint">
                  {" "}
                  · {status.odds.mapped_hitters} hitters, {status.odds.mapped_sp} SP
                  {status.odds.mapped_rp > 0 ? `, ${status.odds.mapped_rp} RP` : ""}
                  {status.odds.prop_date
                    ? ` · ${formatSlateDateLabel(status.odds.prop_date)}`
                    : ""}
                </span>
              ) : null}
              {status != null && !status.odds?.available ? (
                <span className="muted roster-builder-optimizer-hint">
                  {" "}
                  · fetch on Sync
                </span>
              ) : null}
            </span>
          </label>
        </fieldset>

        <label className="roster-builder-optimizer-rp">
          RP max rating
          <input
            type="number"
            min={1}
            max={120}
            value={rpMaxRating}
            onChange={(e) => setRpMaxRating(Number(e.target.value) || 79)}
          />
          <span className="muted roster-builder-optimizer-hint">
            Silver (79) or below in RP slots frees premium tiers elsewhere.
          </span>
        </label>

        <div className="roster-builder-optimizer-actions">
          <button
            type="button"
            className="btn-primary"
            onClick={runOptimize}
            disabled={loading || sourceReady === false}
          >
            {loading ? "Optimizing…" : "Run optimizer"}
          </button>
          {result ? (
            <button
              type="button"
              className="btn-secondary"
              onClick={() => onApply(result.assignments)}
            >
              Apply to roster
            </button>
          ) : null}
        </div>

        {error ? <div className="error roster-builder-optimizer-error">{error}</div> : null}

        {result ? (
          <div className="roster-builder-optimizer-result">
            <p className="roster-builder-optimizer-total">
              <strong>{result.total_projected_pp.toFixed(1)}</strong> projected PP ·{" "}
              {projectionSourceLabel(result.projection_source)} · slate{" "}
              {formatSlateDateLabel(result.slate_date)}
            </p>
            <div className="roster-builder-optimizer-slots-wrap">
              <table className="roster-builder-optimizer-table">
                <thead>
                  <tr>
                    <th scope="col">Slot</th>
                    <th scope="col">Player</th>
                    <th scope="col" className="col-num">
                      PP
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {ROSTER_SLOTS.map((slot) => {
                    const row = result.slots.find((s) => s.slot === slot);
                    return (
                      <tr key={slot}>
                        <th scope="row">{slot}</th>
                        <td>{row?.player_name ?? "—"}</td>
                        <td className="col-num">
                          {row != null ? row.proj_pp.toFixed(1) : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
