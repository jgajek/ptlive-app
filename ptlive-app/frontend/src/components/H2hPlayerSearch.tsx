import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { PlayerCardSummary } from "../types";
import { isHitterPoolCard, isPitcherPoolCard } from "../utils/cardDatabase";
import { loadPlayerCardsCached } from "../utils/dataCache";
import { filterPlayerCards } from "../utils/filterPlayerCards";

export type H2hSearchPool = "hitter" | "pitcher";

interface H2hPlayerSearchProps {
  pool: H2hSearchPool;
  label: string;
  placeholder: string;
  selectedMlbamId: number | null;
  onSelect: (mlbamId: number) => void;
  onClear: () => void;
}

function poolFilter(card: PlayerCardSummary, pool: H2hSearchPool): boolean {
  if (card.mlbam_id == null) return false;
  return pool === "hitter" ? isHitterPoolCard(card) : isPitcherPoolCard(card);
}

export function H2hPlayerSearch({
  pool,
  label,
  placeholder,
  selectedMlbamId,
  onSelect,
  onClear,
}: H2hPlayerSearchProps) {
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [catalog, setCatalog] = useState<PlayerCardSummary[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [selectedLabel, setSelectedLabel] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void loadPlayerCardsCached({
      onCached: (cached) => {
        if (!cancelled) setCatalog(cached.cards);
      },
    })
      .then((fresh) => {
        if (!cancelled) setCatalog(fresh.cards);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setCatalogLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (selectedMlbamId == null) {
      setSelectedLabel(null);
      return;
    }
    const match = catalog.find((c) => c.mlbam_id === selectedMlbamId);
    if (match) setSelectedLabel(match.player_name);
  }, [selectedMlbamId, catalog]);

  const results = useMemo(() => {
    const q = query.trim();
    if (q.length < 2) return [];
    return filterPlayerCards(catalog, { q, has_mlbam: true })
      .filter((c) => poolFilter(c, pool))
      .slice(0, 12);
  }, [catalog, query, pool]);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setOpen(false);
      return;
    }
    setOpen(true);
  }, [query]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const displayValue = useMemo(() => {
    if (open) return query;
    if (selectedLabel) return selectedLabel;
    return query;
  }, [open, query, selectedLabel]);

  const loading = catalogLoading && query.trim().length >= 2;

  const pick = (card: PlayerCardSummary) => {
    if (card.mlbam_id == null) return;
    onSelect(card.mlbam_id);
    setSelectedLabel(card.player_name);
    setQuery("");
    setOpen(false);
  };

  const clear = () => {
    setQuery("");
    setSelectedLabel(null);
    onClear();
  };

  return (
    <div className="h2h-player-search" ref={rootRef}>
      <label className="h2h-player-search-label" htmlFor={`${listId}-input`}>
        {label}
      </label>
      <div className="h2h-player-search-row">
        <input
          id={`${listId}-input`}
          type="search"
          className="h2h-player-search-input"
          placeholder={placeholder}
          value={displayValue}
          onChange={(e) => {
            setQuery(e.target.value);
            if (selectedMlbamId != null) onClear();
            setSelectedLabel(null);
          }}
          onFocus={() => {
            if (results.length > 0) setOpen(true);
          }}
          autoComplete="off"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
        />
        {selectedMlbamId != null ? (
          <button type="button" className="h2h-player-search-clear" onClick={clear}>
            Clear
          </button>
        ) : null}
      </div>
      {open && (loading || results.length > 0) ? (
        <ul id={listId} className="h2h-player-search-results" role="listbox">
          {loading ? (
            <li className="h2h-player-search-hint muted">Searching…</li>
          ) : (
            results.map((card) => (
              <li key={card.card_id}>
                <button
                  type="button"
                  role="option"
                  className="h2h-player-search-option"
                  onClick={() => pick(card)}
                >
                  <span className="h2h-player-search-option-name">{card.player_name}</span>
                  <span className="h2h-player-search-option-meta muted">
                    {card.position_label}
                    {card.pitcher_subtype ? ` · ${card.pitcher_subtype}` : ""}
                    {card.mlb_team_abbr ? ` · ${card.mlb_team_abbr}` : ""}
                  </span>
                </button>
              </li>
            ))
          )}
        </ul>
      ) : null}
      {open && !loading && query.trim().length >= 2 && results.length === 0 ? (
        <p className="h2h-player-search-hint muted">No matches.</p>
      ) : null}
    </div>
  );
}
