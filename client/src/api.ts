export type RulesResponse = {
  slots: string[];
  roster_size: number;
  tier_caps: { perfect: number; diamond: number; gold: number };
  tier_export_mapping: Record<string, string>;
  deadlines: {
    submit_minutes_before_first_game: number;
    no_games_lock_et: string;
    leaderboard_update_after_et: string;
  };
  ohtani_bref_ids: string[];
  scoring_module: string;
};

export type LiveCard = {
  brefid: string;
  live_rating: number;
  tier: number;
  card_id: number;
  card_title: string;
  first_name: string;
  last_name: string;
  franchise: string;
  team: string;
  position: string;
  pitcher_role: string;
};

export type LiveCardsResponse = {
  season: number;
  count: number;
  cards: LiveCard[];
};

export type ValidateResponse = {
  ok: boolean;
  errors: string[];
  date: string;
};

export async function fetchRules(): Promise<RulesResponse> {
  const r = await fetch("/api/pt-live/rules");
  if (!r.ok) throw new Error(`Rules ${r.status}`);
  return r.json();
}

export async function fetchLiveCards(season: number): Promise<LiveCardsResponse> {
  const r = await fetch(`/api/cards/live?season=${season}`);
  if (!r.ok) throw new Error(`Cards ${r.status}`);
  return r.json();
}

export async function validateRoster(body: unknown): Promise<ValidateResponse> {
  const r = await fetch("/api/roster/validate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`Validate ${r.status}: ${await r.text()}`);
  return r.json();
}
