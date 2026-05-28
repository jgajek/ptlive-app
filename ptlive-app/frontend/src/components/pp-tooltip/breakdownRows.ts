export function showPitchCount(scoringMode: string): boolean {
  return (
    scoringMode === "sp" ||
    scoringMode === "rp_combined" ||
    scoringMode === "overall_pitcher"
  );
}

export function ppVolumeLabel(scoringMode: string): string {
  if (
    scoringMode === "sp" ||
    scoringMode === "rp_combined" ||
    scoringMode === "overall_pitcher"
  ) {
    return "BF";
  }
  return "PA";
}
