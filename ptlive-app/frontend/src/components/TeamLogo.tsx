import { useState } from "react";
import { mlbTeamLogoUrl } from "../utils/mlbHeadshot";

interface TeamLogoProps {
  mlbTeamId: number;
  abbreviation?: string | null;
  /** Rendered width/height in px (SVG scales cleanly). */
  size?: number;
  className?: string;
}

export function TeamLogo({
  mlbTeamId,
  abbreviation,
  size = 56,
  className,
}: TeamLogoProps) {
  const [failed, setFailed] = useState(false);
  const abbr = (abbreviation ?? "").trim().toUpperCase() || "—";

  if (failed) {
    return (
      <span
        className={`team-logo team-logo--fallback ${className ?? ""}`.trim()}
        style={{ width: size, height: size }}
        aria-hidden
      >
        {abbr}
      </span>
    );
  }

  return (
    <img
      className={`team-logo ${className ?? ""}`.trim()}
      src={mlbTeamLogoUrl(mlbTeamId)}
      width={size}
      height={size}
      alt=""
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
    />
  );
}
