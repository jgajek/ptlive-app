import type { BoxscoreAutoRefreshInterval } from "../hooks/useBoxscoreRefresh";
import { formatRelativeAgo } from "../utils/formatRefreshTime";

interface BoxscoreRefreshControlsProps {
  refreshing: boolean;
  lastUpdated: string | null;
  autoRefreshInterval: BoxscoreAutoRefreshInterval;
  onAutoRefreshChange: (interval: BoxscoreAutoRefreshInterval) => void;
  onRefresh: () => void;
}

export function BoxscoreRefreshControls({
  refreshing,
  lastUpdated,
  autoRefreshInterval,
  onAutoRefreshChange,
  onRefresh,
}: BoxscoreRefreshControlsProps) {
  return (
    <div className="boxscore-refresh-bar">
      <div className="boxscore-refresh-panel">
        <div
          className={`boxscore-refresh-status${refreshing ? " boxscore-refresh-status--active" : ""}`}
          title={lastUpdated ?? undefined}
          aria-live="polite"
          aria-atomic="true"
        >
          <span className="boxscore-refresh-status-label">Updated</span>
          <span className="boxscore-refresh-status-line">
            {refreshing ? "Refreshing…" : formatRelativeAgo(lastUpdated)}
          </span>
        </div>
        <label className="boxscore-refresh-select-wrap">
          <span className="boxscore-refresh-select-label">Auto</span>
          <select
            className="boxscore-refresh-select"
            value={autoRefreshInterval}
            disabled={refreshing}
            aria-label="Auto-refresh interval"
            onChange={(e) =>
              onAutoRefreshChange(e.target.value as BoxscoreAutoRefreshInterval)
            }
          >
            <option value="never">Off</option>
            <option value="15s">15 s</option>
            <option value="1m">1 m</option>
            <option value="5m">5 m</option>
          </select>
        </label>
        <button
          type="button"
          className="boxscore-refresh-btn"
          disabled={refreshing}
          onClick={onRefresh}
        >
          Refresh
        </button>
      </div>
    </div>
  );
}
