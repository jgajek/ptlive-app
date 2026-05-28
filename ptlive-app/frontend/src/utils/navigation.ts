import type { Location } from "react-router-dom";

export interface NavigationFromState {
  from?: string;
  fromLabel?: string;
}

const PATH_LABELS: Record<string, string> = {
  "/teams": "MLB Standings",
  "/player-cards": "Card Database",
  "/roster": "Roster",
  "/h2h": "Head-to-Head Matchup",
  "/leaderboard": "Leaderboard",
  "/projections": "Projections",
  "/sync": "Sync",
};

export function currentPath(location: Location): string {
  return `${location.pathname}${location.search}`;
}

export function labelFromPath(path: string): string {
  const base = path.split("?")[0];
  if (PATH_LABELS[base]) return PATH_LABELS[base];
  if (/^\/teams\/\d+$/.test(base)) return "Team";
  if (/^\/player-cards\/\d+$/.test(base)) return "Player card";
  if (/^\/players\/\d+$/.test(base)) return "Player";
  return "Back";
}

export function linkStateFromHere(
  location: Location,
  fromLabel?: string,
): NavigationFromState {
  return {
    from: currentPath(location),
    fromLabel: fromLabel ?? labelFromPath(currentPath(location)),
  };
}

export function resolveBackNavigation(
  location: Location,
  fallbackTo: string,
  fallbackLabel: string,
): { to: string; label: string } {
  const state = location.state as NavigationFromState | null;
  if (state?.from) {
    return {
      to: state.from,
      label: state.fromLabel ?? labelFromPath(state.from),
    };
  }
  return { to: fallbackTo, label: fallbackLabel };
}
