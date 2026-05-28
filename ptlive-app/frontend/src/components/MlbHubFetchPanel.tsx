import type { MlbFetchType, SyncRunSummary } from "../types";
import { formatRefreshTime } from "../utils/formatRefreshTime";

const HUB_COUNT_LABELS: Record<string, string> = {
  teams: "teams",
  players: "players",
  roster_rows: "roster",
  transactions: "transactions",
  games: "games",
  boxscores: "games w/ boxscore",
  player_game_lines: "player lines",
  standard_stat_rows: "standard stat rows",
};

function formatHubCounts(counts: Record<string, number>): string {
  const parts = Object.entries(counts).map(
    ([k, n]) => `${HUB_COUNT_LABELS[k] ?? k} ${n.toLocaleString()}`,
  );
  return parts.length ? parts.join(", ") : "—";
}

function formatRunCounts(run: SyncRunSummary | null | undefined): string {
  if (!run) return "—";
  const parts: string[] = [];
  if (run.rows_teams != null) parts.push(`teams ${run.rows_teams}`);
  if (run.rows_players != null) parts.push(`players ${run.rows_players}`);
  if (run.rows_roster != null) parts.push(`roster ${run.rows_roster}`);
  if (run.rows_transactions != null) parts.push(`tx ${run.rows_transactions}`);
  if (run.rows_games != null) parts.push(`games ${run.rows_games}`);
  if (run.rows_boxscores != null) parts.push(`fetched ${run.rows_boxscores}`);
  if (run.rows_player_lines != null) parts.push(`lines ${run.rows_player_lines}`);
  return parts.length ? parts.join(", ") : "—";
}

function statusBadge(status: string | null | undefined, running?: boolean) {
  if (running) return <span className="sync-badge sync-badge-running">Running</span>;
  if (!status) return <span className="sync-badge sync-badge-muted">No runs</span>;
  const s = status.toLowerCase();
  if (s === "success") return <span className="sync-badge sync-badge-ok">Success</span>;
  if (s === "running") return <span className="sync-badge sync-badge-running">Running</span>;
  if (s === "failed") return <span className="sync-badge sync-badge-fail">Failed</span>;
  return <span className="sync-badge sync-badge-muted">{status}</span>;
}

export function MlbHubFetchPanel({
  fetchTypes,
  onRun,
  busyJob,
  runningJob,
}: {
  fetchTypes: MlbFetchType[];
  onRun: (jobId: string) => void;
  busyJob: string | null;
  runningJob: string | null;
}) {
  const anyRunning = runningJob != null;

  return (
    <div className="mlb-fetch-panel">
      <table className="data-table mlb-fetch-table">
        <thead>
          <tr>
            <th>Fetch type</th>
            <th>In Hub</th>
            <th>Last refresh</th>
            <th>Last run</th>
            <th className="mlb-fetch-action-col">Run</th>
          </tr>
        </thead>
        <tbody>
          {fetchTypes.map((ft) => {
            const isRunning = runningJob === ft.id;
            const disabled = anyRunning && !isRunning;
            return (
              <tr key={ft.id}>
                <td>
                  <div className="mlb-fetch-label">{ft.label}</div>
                  {ft.description ? (
                    <p className="mlb-fetch-desc">{ft.description}</p>
                  ) : null}
                  {ft.cli_hint ? (
                    <code className="sync-hint">{ft.cli_hint}</code>
                  ) : null}
                </td>
                <td className="mlb-fetch-counts">{formatHubCounts(ft.hub_counts)}</td>
                <td>
                  <div>{formatRefreshTime(ft.last_success_at)}</div>
                  <div className="mlb-fetch-status">{statusBadge(ft.last_status, isRunning)}</div>
                </td>
                <td className="mlb-fetch-last-run">
                  {ft.last_run?.sync_kind ? (
                    <span className="mlb-fetch-kind">{ft.last_run.sync_kind}</span>
                  ) : null}
                  <div>{formatRunCounts(ft.last_run)}</div>
                  {ft.last_run?.error_message ? (
                    <span className="mlb-fetch-run-error" title={ft.last_run.error_message}>
                      {ft.last_run.error_message.slice(0, 60)}
                      {ft.last_run.error_message.length > 60 ? "…" : ""}
                    </span>
                  ) : null}
                </td>
                <td className="mlb-fetch-action-col">
                  <button
                    type="button"
                    className="btn-primary btn-sm"
                    disabled={disabled || (busyJob === ft.id && !isRunning)}
                    onClick={() => {
                      if (ft.slow) {
                        const ok = window.confirm(
                          `${ft.label} can take a long time and many MLB API calls. Continue?`,
                        );
                        if (!ok) return;
                      }
                      onRun(ft.id);
                    }}
                  >
                    {isRunning ? "Running…" : "Run now"}
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
