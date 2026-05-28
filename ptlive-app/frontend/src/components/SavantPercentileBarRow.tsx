import { savantPercentileBand } from "../utils/savantStats";

function bubbleAnchorClass(percentile: number): string {
  const rounded = Math.round(percentile);
  // Three-digit "100" bubbles sit wider; anchor to the track edge so they do not cover the value column.
  if (rounded >= 96) return "savant-percentile-bubble--anchor-end";
  if (rounded <= 4) return "savant-percentile-bubble--anchor-start";
  return "savant-percentile-bubble--anchor-center";
}

function bubbleLeft(percentile: number): string {
  const rounded = Math.round(percentile);
  if (rounded >= 96) return "100%";
  if (rounded <= 4) return "0%";
  return `${Math.max(0, Math.min(100, percentile))}%`;
}

export function SavantPercentileBarRow({
  label,
  value,
  percentile,
}: {
  label: string;
  value: string;
  percentile: number | null;
}) {
  const showBar = percentile != null;
  const band = percentile != null ? savantPercentileBand(percentile) : "none";
  const clamped = percentile != null ? Math.max(0, Math.min(100, percentile)) : 0;

  if (!showBar && value === "—") return null;

  return (
    <div className="savant-percentile-row">
      <span className="savant-percentile-row-label">{label}</span>
      <div className="savant-percentile-row-bar-col">
        {showBar ? (
          <div className="savant-percentile-track" aria-hidden>
            <div className="savant-percentile-track-mid" />
            <div
              className={`savant-percentile-fill savant-percentile-fill--${band}`}
              style={{ width: `${clamped}%` }}
            />
            <div
              className={`savant-percentile-bubble savant-percentile-bubble--${band} ${bubbleAnchorClass(clamped)}`}
              style={{ left: bubbleLeft(clamped) }}
            >
              {Math.round(clamped)}
            </div>
          </div>
        ) : (
          <div className="savant-percentile-track savant-percentile-track--empty" aria-hidden />
        )}
      </div>
      <span className="savant-percentile-row-value">{value}</span>
    </div>
  );
}
