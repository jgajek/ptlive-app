import { useEffect, useId, useMemo, useRef, useState } from "react";
import { fetchPlayerCards } from "../api/client";
import type { PlayerCardSummary } from "../types";
import { isHitterPoolCard, isPitcherPoolCard } from "../utils/cardDatabase";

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
  const [results, setResults] = useState<PlayerCardSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [selectedLabel, setSelectedLabel] = useState<string | null>(null);

  useEffect(() => {
    if (selectedMlbamId == null) {
      setSelectedLabel(null);
      return;
    }
    let cancelled = false;
    fetchPlayerCards({ has_mlbam: true })
      .then((data) => {
        if (cancelled) return;
        const match = data.cards.find((c) => c.mlbam_id === selectedMlbamId);
        if (match) setSelectedLabel(match.player_name);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [selectedMlbamId]);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      fetchPlayerCards({ q, has_mlbam: true })
        .then((data) => {
          if (cancelled) return;
          const filtered = data.cards.filter((c) => poolFilter(c, pool)).slice(0, 12);
          setResults(filtered);
          setOpen(true);
        })
        .catch(() => {
          if (!cancelled) setResults([]);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, pool]);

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

  const pick = (card: PlayerCardSummary) => {
    if (card.mlbam_id == null) return;
    onSelect(card.mlbam_id);
    setSelectedLabel(card.player_name);
    setQuery("");
    setResults([]);
    setOpen(false);
  };

  const clear = () => {
    setQuery("");
    setResults([]);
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
