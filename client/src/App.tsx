import { useCallback, useEffect, useMemo, useState } from "react";
import "./App.css";
import type { LiveCard, RulesResponse } from "./api";
import { fetchLiveCards, fetchRules, validateRoster } from "./api";

const EXAMPLE_ROSTER = `{
  "date": "2026-05-03",
  "picks": []
}`;

export function App() {
  const [rules, setRules] = useState<RulesResponse | null>(null);
  const [rulesErr, setRulesErr] = useState<string | null>(null);
  const [season, setSeason] = useState(2026);
  const [cards, setCards] = useState<LiveCard[]>([]);
  const [cardsMeta, setCardsMeta] = useState<{ count: number; loading: boolean; err: string | null }>({
    count: 0,
    loading: false,
    err: null,
  });
  const [q, setQ] = useState("");
  const [rosterJson, setRosterJson] = useState(EXAMPLE_ROSTER);
  const [valResult, setValResult] = useState<string | null>(null);
  const [valErr, setValErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setRulesErr(null);
    fetchRules()
      .then((d) => {
        if (!cancelled) setRules(d);
      })
      .catch((e: Error) => {
        if (!cancelled) setRulesErr(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const loadCards = useCallback(() => {
    setCardsMeta((m) => ({ ...m, loading: true, err: null }));
    fetchLiveCards(season)
      .then((d) => {
        setCards(d.cards);
        setCardsMeta({ count: d.count, loading: false, err: null });
      })
      .catch((e: Error) => {
        setCards([]);
        setCardsMeta({ count: 0, loading: false, err: e.message });
      });
  }, [season]);

  useEffect(() => {
    loadCards();
  }, [loadCards]);

  const filtered = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return cards;
    return cards.filter(
      (c) =>
        c.brefid.toLowerCase().includes(s) ||
        `${c.first_name} ${c.last_name}`.toLowerCase().includes(s) ||
        c.franchise.toLowerCase().includes(s) ||
        c.card_title.toLowerCase().includes(s)
    );
  }, [cards, q]);

  const onValidate = () => {
    setValErr(null);
    setValResult(null);
    try {
      const body = JSON.parse(rosterJson) as unknown;
      validateRoster(body)
        .then((r) => {
          setValResult(JSON.stringify(r, null, 2));
        })
        .catch((e: Error) => setValErr(e.message));
    } catch (e) {
      setValErr(e instanceof Error ? e.message : "Invalid JSON");
    }
  };

  return (
    <div className="app">
      <h1>PT Live</h1>
      <p className="sub">
        React + Vite SPA — API proxied from <code>/api</code> to <code>127.0.0.1:8765</code>. Start backend:{" "}
        <code>uvicorn ptlive_web.app:app --reload --port 8765</code>
      </p>

      {rulesErr && (
        <div className="panel err">
          Could not load rules: {rulesErr}
        </div>
      )}

      {rules && (
        <section className="panel">
          <h2>Roster rules</h2>
          <div className="meta-grid">
            <div>
              <strong>Roster size</strong>
              <div>{rules.roster_size} slots</div>
            </div>
            <div>
              <strong>Tier caps</strong>
              <div>
                Perfect ≤ {rules.tier_caps.perfect}, Diamond ≤ {rules.tier_caps.diamond}, Gold ≤{" "}
                {rules.tier_caps.gold}
              </div>
            </div>
            <div>
              <strong>Submit</strong>
              <div>
                {rules.deadlines.submit_minutes_before_first_game} min before first game; no games → lock{" "}
                {rules.deadlines.no_games_lock_et} ET
              </div>
            </div>
            <div>
              <strong>Results</strong>
              <div>Leaderboard update after {rules.deadlines.leaderboard_update_after_et} ET</div>
            </div>
          </div>
          <p style={{ margin: "0.75rem 0 0", fontSize: "0.85rem", color: "#9aa0a6" }}>
            Export tier → bucket: <code>{JSON.stringify(rules.tier_export_mapping)}</code>
          </p>
          <div className="slots" style={{ marginTop: "0.75rem" }}>
            {rules.slots.map((s) => (
              <span key={s} className="slot-pill">
                {s}
              </span>
            ))}
          </div>
        </section>
      )}

      <section className="panel">
        <h2>MLB Live cards</h2>
        <div className="controls">
          <label>
            Season
            <input
              type="number"
              value={season}
              min={2024}
              max={2030}
              onChange={(e) => setSeason(Number(e.target.value))}
            />
          </label>
          <button type="button" className="btn btn-secondary" onClick={loadCards} disabled={cardsMeta.loading}>
            {cardsMeta.loading ? "Loading…" : "Reload"}
          </button>
          <label style={{ flex: 1, minWidth: "12rem" }}>
            Filter
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="name, brefid, team…"
              style={{
                marginLeft: "0.35rem",
                flex: 1,
                minWidth: "8rem",
                padding: "0.25rem 0.5rem",
                borderRadius: 6,
                border: "1px solid #2d3a4d",
                background: "#0f1419",
                color: "inherit",
              }}
            />
          </label>
        </div>
        {cardsMeta.err && <p className="err">{cardsMeta.err}</p>}
        {!cardsMeta.err && (
          <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem", color: "#9aa0a6" }}>
            Showing {filtered.length} of {cardsMeta.count} cards
          </p>
        )}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>OVR</th>
                <th>Tier</th>
                <th>Pos</th>
                <th>PR</th>
                <th>Player</th>
                <th>Team</th>
                <th>brefid</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((c) => (
                <tr key={`${c.card_id}-${c.brefid}`}>
                  <td>{c.live_rating}</td>
                  <td>{c.tier}</td>
                  <td>{c.position}</td>
                  <td>{c.pitcher_role}</td>
                  <td>
                    {c.first_name} {c.last_name}
                  </td>
                  <td>{c.franchise}</td>
                  <td>
                    <code>{c.brefid}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h2>Roster JSON check</h2>
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem", color: "#9aa0a6" }}>
          POST body to <code>/api/roster/validate</code> — include all {rules?.roster_size ?? 15} slots with{" "}
          <code>slot</code>, <code>brefid</code>, <code>card_id</code>, <code>live_rating</code>, <code>tier</code>,{" "}
          <code>position</code>, <code>pitcher_role</code>.
        </p>
        <textarea className="roster-json" value={rosterJson} onChange={(e) => setRosterJson(e.target.value)} />
        <div style={{ marginTop: "0.5rem" }}>
          <button type="button" className="btn" onClick={onValidate}>
            Validate
          </button>
        </div>
        {valErr && <p className="err" style={{ marginTop: "0.5rem" }}>{valErr}</p>}
        {valResult && (
          <pre className="ok" style={{ marginTop: "0.75rem", fontSize: "0.8rem", overflow: "auto" }}>
            {valResult}
          </pre>
        )}
      </section>
    </div>
  );
}
