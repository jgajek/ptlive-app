import type { PlayerCardSummary } from "../types";

export interface CardDetailRow {
  label: string;
  value: string;
  mono?: boolean;
}

export function formatCardExportDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const day = iso.slice(0, 10);
  const parsed = new Date(`${day}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

/** Rows previously shown in the player card detail aside. */
export function cardDetailRows(card: PlayerCardSummary): CardDetailRow[] {
  const rows: CardDetailRow[] = [
    { label: "Card ID", value: String(card.card_id), mono: true },
    { label: "Tier export", value: String(card.tier_export ?? "—") },
    { label: "BRef ID", value: card.brefid ?? "—", mono: true },
    {
      label: "MLBAM ID",
      value: card.mlbam_id != null ? String(card.mlbam_id) : "—",
      mono: true,
    },
    {
      label: "Bats / throws",
      value: `${card.bat_side ?? "—"} / ${card.pitch_hand ?? "—"}`,
    },
    { label: "Two-way", value: card.is_two_way ? "Yes" : "No" },
    {
      label: "Export date",
      value: formatCardExportDate(card.source_export_date) ?? "—",
    },
  ];

  if (card.card_title) {
    rows.push({ label: "Title", value: card.card_title });
  }
  if (card.ootp_team_name) {
    rows.push({ label: "OOTP team", value: card.ootp_team_name });
  }

  return rows;
}
