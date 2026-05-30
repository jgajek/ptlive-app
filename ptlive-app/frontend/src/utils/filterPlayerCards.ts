import type { PlayerCardSummary, PlayerCardsListResponse } from "../types";
import type { PlayerCardsQuery } from "../api/client";

function matchesSearch(card: PlayerCardSummary, q: string): boolean {
  const needle = q.trim().toLowerCase();
  if (!needle) return true;
  const fields = [
    card.player_name,
    card.franchise,
    card.card_title,
  ];
  return fields.some((value) => (value ?? "").toLowerCase().includes(needle));
}

export function filterPlayerCards(
  cards: PlayerCardSummary[],
  params: PlayerCardsQuery = {},
): PlayerCardSummary[] {
  return cards.filter((card) => {
    if (params.q && !matchesSearch(card, params.q)) return false;
    if (params.tier && card.tier !== params.tier.trim().toLowerCase()) return false;
    if (
      params.position_label &&
      card.position_label !== params.position_label.trim()
    ) {
      return false;
    }
    if (params.franchise && card.franchise !== params.franchise.trim()) {
      return false;
    }
    if (
      params.mlb_team_id != null &&
      card.mlb_team_id !== params.mlb_team_id
    ) {
      return false;
    }
    if (params.has_mlbam === true && card.mlbam_id == null) return false;
    if (params.has_mlbam === false && card.mlbam_id != null) return false;
    return true;
  });
}

export function buildFilteredPlayerCardsResponse(
  base: PlayerCardsListResponse,
  params: PlayerCardsQuery = {},
): PlayerCardsListResponse {
  const cards = filterPlayerCards(base.cards, params);
  return {
    ...base,
    count: cards.length,
    cards,
  };
}
