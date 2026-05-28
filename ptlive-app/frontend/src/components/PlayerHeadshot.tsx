import { mlbHeadshotUrl } from "../utils/mlbHeadshot";

interface PlayerHeadshotProps {
  mlbamId: number | null | undefined;
  name: string;
  size?: number;
  className?: string;
}

export function PlayerHeadshot({
  mlbamId,
  name,
  size = 180,
  className,
}: PlayerHeadshotProps) {
  return (
    <span
      className={className ? `player-headshot-wrap ${className}` : "player-headshot-wrap"}
      style={{ width: size, height: size }}
      title={name}
    >
      <img
        src={mlbHeadshotUrl(mlbamId, size)}
        alt=""
        className="player-headshot"
        loading="lazy"
      />
    </span>
  );
}
