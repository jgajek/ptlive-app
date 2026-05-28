/** Compact MLB-style bio fragments for player card headers. */

export interface PlayerBioCardFields {
  position_code: string;
  bat_side: string | null;
  pitch_hand: string | null;
  is_two_way: boolean;
  birth_date?: string | null;
  height?: string | null;
  weight_pounds?: number | null;
}

function sideCode(code: string | null | undefined): string | null {
  const c = (code ?? "").trim().toUpperCase();
  if (c === "R" || c === "L" || c === "S") return c;
  return null;
}

export function formatHandednessSegments(card: PlayerBioCardFields): string[] {
  const bat = sideCode(card.bat_side);
  const hand = sideCode(card.pitch_hand);
  const isPitcher = card.position_code === "1";
  const segments: string[] = [];

  if (card.is_two_way) {
    if (bat && hand) {
      segments.push(`Bats/Throws: ${bat}/${hand}`);
    } else {
      if (bat) segments.push(`Bats ${bat}`);
      if (hand) segments.push(`Throws ${hand}`);
    }
    return segments;
  }

  if (isPitcher) {
    if (hand) segments.push(`Throws ${hand}`);
  } else if (bat) {
    segments.push(`Bats ${bat}`);
  }

  return segments;
}

export function formatPlayerAge(
  birthDate: string | null | undefined,
  asOf: Date = new Date(),
): string | null {
  if (!birthDate) return null;
  const born = new Date(`${birthDate}T12:00:00`);
  if (Number.isNaN(born.getTime())) return null;

  let age = asOf.getFullYear() - born.getFullYear();
  const monthDelta = asOf.getMonth() - born.getMonth();
  if (monthDelta < 0 || (monthDelta === 0 && asOf.getDate() < born.getDate())) {
    age -= 1;
  }
  if (age < 0 || age > 120) return null;
  return `Age ${age}`;
}

export function formatPlayerWeight(weightPounds: number | null | undefined): string | null {
  if (weightPounds == null || !Number.isFinite(weightPounds) || weightPounds <= 0) {
    return null;
  }
  return `${Math.round(weightPounds)} lb`;
}

export function formatPlayerHeight(height: string | null | undefined): string | null {
  const h = (height ?? "").trim();
  return h || null;
}

export function buildPlayerBioLine(card: PlayerBioCardFields): string | null {
  const parts = [
    ...formatHandednessSegments(card),
    formatPlayerHeight(card.height),
    formatPlayerWeight(card.weight_pounds),
    formatPlayerAge(card.birth_date),
  ].filter(Boolean) as string[];

  return parts.length ? parts.join(" · ") : null;
}
