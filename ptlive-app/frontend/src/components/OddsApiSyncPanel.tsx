import { useEffect, useRef, useState, type ReactNode } from "react";
import type { IntegrationInfo, OddsApiBudgetResponse } from "../types";
import { formatRefreshTime } from "../utils/formatRefreshTime";
import {
  clearOddsApiKey,
  fetchOddsApiBudget,
  saveOddsApiKey,
  triggerOddsApiFetch,
} from "../api/client";

const MIN_KEY_LEN = 8;

function OddsStat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="sync-odds-stat">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

interface OddsApiSyncPanelProps {
  integration: IntegrationInfo;
  fetchBusy: boolean;
  onFetchStarted: () => void;
  onActionMsg: (msg: string) => void;
  onReload: () => void;
}

export function OddsApiSyncPanel({
  integration,
  fetchBusy,
  onFetchStarted,
  onActionMsg,
  onReload,
}: OddsApiSyncPanelProps) {
  const odds = integration.odds_api;
  const summary = odds?.props_summary;
  const gameLines = odds?.game_lines_summary;
  const meta = integration.last_run?.metadata as Record<string, unknown> | undefined;
  const [keyInput, setKeyInput] = useState("");
  const [keyBusy, setKeyBusy] = useState(false);
  const [budgetBusy, setBudgetBusy] = useState(false);
  const [budget, setBudget] = useState<OddsApiBudgetResponse | null>(null);

  const pendingKey = keyInput.trim();
  const canUseApi =
    Boolean(odds?.has_api_key) || pendingKey.length >= MIN_KEY_LEN;

  const apiKeyForRequest = (): string | undefined => {
    if (pendingKey.length >= MIN_KEY_LEN) return pendingKey;
    return undefined;
  };

  const saveKey = () => {
    if (pendingKey.length < MIN_KEY_LEN) {
      onActionMsg(`Enter a valid Odds API key (at least ${MIN_KEY_LEN} characters).`);
      return;
    }
    setKeyBusy(true);
    saveOddsApiKey(pendingKey)
      .then((res) => {
        setKeyInput("");
        onActionMsg(
          `API key saved to database (${res.api_key_masked ?? "configured"}). Fetch will use this key.`,
        );
        onReload();
      })
      .catch((e: Error) => onActionMsg(e.message))
      .finally(() => setKeyBusy(false));
  };

  const removeKey = () => {
    setKeyBusy(true);
    clearOddsApiKey()
      .then(() => {
        onActionMsg("Stored API key cleared. ODDS_API_KEY env still applies if set.");
        onReload();
      })
      .catch((e: Error) => onActionMsg(e.message))
      .finally(() => setKeyBusy(false));
  };

  const checkBudget = () => {
    if (!canUseApi) return;
    setBudgetBusy(true);
    fetchOddsApiBudget({ api_key: apiKeyForRequest() })
      .then((b) => {
        setBudget(b);
        onActionMsg(
          b.credits_remaining != null
            ? `Credits remaining: ${b.credits_remaining}`
            : "Budget check complete.",
        );
      })
      .catch((e: Error) => {
        const msg = e.message.includes("401")
          ? "Invalid Odds API key (401 Unauthorized). Paste your real key and click Save key."
          : e.message;
        onActionMsg(msg);
      })
      .finally(() => setBudgetBusy(false));
  };

  const fetchProps = () => {
    if (!canUseApi || fetchBusy) return;
    const key = apiKeyForRequest();
    onFetchStarted();
    triggerOddsApiFetch(key ? { api_key: key } : undefined)
      .then((res) => onActionMsg(res.message ?? "Odds API fetch started."))
      .catch((e: Error) => onActionMsg(e.message));
  };

  const creditsRemaining =
    meta?.credits_remaining ?? budget?.credits_remaining ?? odds?.credits_remaining;
  const creditsUsed = meta?.credits_used ?? budget?.credits_used ?? odds?.credits_used;

  const wasFetchBusy = useRef(false);

  useEffect(() => {
    if (meta?.credits_remaining == null && meta?.credits_used == null) return;
    setBudget({
      has_api_key: true,
      api_key_masked: odds?.api_key_masked ?? null,
      credits_remaining:
        meta.credits_remaining != null ? Number(meta.credits_remaining) : null,
      credits_used: meta.credits_used != null ? Number(meta.credits_used) : null,
    });
  }, [
    integration.last_run?.finished_at,
    integration.last_status,
    meta?.credits_remaining,
    meta?.credits_used,
    odds?.api_key_masked,
  ]);

  useEffect(() => {
    if (wasFetchBusy.current && !fetchBusy && integration.last_status === "success") {
      const rows =
        meta?.player_rows != null
          ? Number(meta.player_rows)
          : summary?.total_rows;
      const cr = meta?.credits_remaining;
      const gl =
        meta?.game_lines_written != null
          ? Number(meta.game_lines_written)
          : gameLines?.games;
      const parts = [
        rows != null ? `${rows} prop rows stored` : null,
        gl != null ? `${gl} game O/U lines` : null,
        cr != null ? `${Number(cr).toLocaleString()} credits left` : null,
      ].filter(Boolean);
      if (parts.length) onActionMsg(`Fetch complete — ${parts.join(" · ")}.`);
    }
    wasFetchBusy.current = fetchBusy;
  }, [fetchBusy, integration.last_status, meta, summary, onActionMsg]);

  const keyLabel = odds?.has_api_key
    ? odds.api_key_masked ?? "configured"
    : pendingKey.length >= MIN_KEY_LEN
      ? "Entered (not saved)"
      : "—";

  return (
    <>
      <div className="sync-odds-stats">
        <section className="sync-odds-section">
          <h3 className="sync-odds-section-title">API & credits</h3>
          <dl className="sync-odds-grid">
            <OddsStat label="Active key">
              <span className="sync-odds-key-value">{keyLabel}</span>
              {odds?.api_key_source ? (
                <span className="sync-odds-badge">{odds.api_key_source}</span>
              ) : null}
            </OddsStat>
            <OddsStat label="Credits left">
              {creditsRemaining != null ? creditsRemaining.toLocaleString() : "—"}
            </OddsStat>
            <OddsStat label="Credits used">
              {creditsUsed != null ? creditsUsed.toLocaleString() : "—"}
            </OddsStat>
            {odds?.has_env_key ? (
              <OddsStat label="Env key">
                {odds.env_overridden_by_stored ? "Ignored (saved key)" : "Fallback"}
              </OddsStat>
            ) : null}
          </dl>
        </section>

        <section className="sync-odds-section">
          <h3 className="sync-odds-section-title">
            Game lines · {odds?.prop_date ?? "—"}
          </h3>
          <dl className="sync-odds-grid">
            <OddsStat label="Games">
              {gameLines ? gameLines.games.toLocaleString() : "0"}
            </OddsStat>
            <OddsStat label="Avg O/U">
              {gameLines?.avg_total_line != null ? gameLines.avg_total_line : "—"}
            </OddsStat>
            <OddsStat label="High / low O/U">
              {gameLines?.max_total_line != null && gameLines?.min_total_line != null
                ? `${gameLines.max_total_line} / ${gameLines.min_total_line}`
                : "—"}
            </OddsStat>
            {meta?.game_lines_credits != null ? (
              <OddsStat label="Lines fetch cost">
                {String(meta.game_lines_credits)} credits
              </OddsStat>
            ) : null}
          </dl>
        </section>

        <section className="sync-odds-section">
          <h3 className="sync-odds-section-title">
            Props · {odds?.prop_date ?? "—"}
          </h3>
          <dl className="sync-odds-grid">
            <OddsStat label="Rows stored">
              {summary ? summary.total_rows.toLocaleString() : "0"}
            </OddsStat>
            <OddsStat label="Batters full">
              {summary ? `${summary.batters_full} / ${summary.batters}` : "—"}
            </OddsStat>
            <OddsStat label="SP full">
              {summary ? `${summary.sp_full} / ${summary.sp}` : "—"}
            </OddsStat>
            <OddsStat label="RP rows">{summary ? summary.rp : "—"}</OddsStat>
            {meta?.events_fetched != null ? (
              <OddsStat label="Events">
                {String(meta.events_fetched)} / {String(meta.events_listed ?? "—")}
              </OddsStat>
            ) : null}
            <OddsStat label="Last refresh">
              {formatRefreshTime(integration.last_success_at)}
            </OddsStat>
          </dl>
        </section>

        {integration.docs_url ? (
          <p className="sync-odds-docs">
            <a href={integration.docs_url} target="_blank" rel="noreferrer">
              API docs
            </a>
            <span className="sync-hint-inline">
              {" "}
              · Game O/U: ~2 credits/slate · Props: ~17 credits/event with alt lines
            </span>
          </p>
        ) : null}
      </div>

      <div className="sync-actions">
        <div className="sync-odds-key">
          <label className="sync-odds-key-label">
            API token
            <input
              type="password"
              placeholder={odds?.has_api_key ? "Replace stored key…" : "Paste Odds API key"}
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              autoComplete="off"
            />
          </label>
          <div className="sync-actions-row">
            <button
              type="button"
              className="btn-secondary"
              disabled={keyBusy || pendingKey.length < MIN_KEY_LEN}
              onClick={saveKey}
            >
              {keyBusy ? "Saving…" : "Save key"}
            </button>
            {odds?.has_stored_key ? (
              <button
                type="button"
                className="btn-secondary"
                disabled={keyBusy}
                onClick={removeKey}
              >
                Clear stored key
              </button>
            ) : null}
            <button
              type="button"
              className="btn-secondary"
              disabled={budgetBusy || !canUseApi}
              onClick={checkBudget}
            >
              {budgetBusy ? "Checking…" : "Check credits"}
            </button>
          </div>
        </div>

        <button
          type="button"
          className="btn-primary"
          disabled={fetchBusy || !canUseApi}
          onClick={fetchProps}
        >
          {fetchBusy ? "Fetching…" : "Fetch props & game lines"}
        </button>
        {!canUseApi ? (
          <p className="sync-import-label">
            Paste an API key above (or save one, or set <code>ODDS_API_KEY</code> on the API
            container).
          </p>
        ) : (
          <p className="sync-import-label">
            {pendingKey.length >= MIN_KEY_LEN && !odds?.has_api_key
              ? "Key in the field works for Check credits and Fetch; use Save key to persist."
              : `Replaces stored game O/U lines and player props for ${odds?.prop_date ?? "today"}.`}
          </p>
        )}
      </div>

      {integration.last_status === "failed" && integration.last_run?.error_message ? (
        <div className="sync-error-msg">
          <p>
            <strong>Last fetch failed:</strong> {integration.last_run.error_message}
          </p>
          {integration.last_run.error_message.includes("odds_api_") ? (
            <p className="sync-import-label">
              Database tables are missing or out of date. From <code>ptlive-app/</code> run:{" "}
              <code>docker compose build migrate && docker compose run --rm migrate</code>
            </p>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
