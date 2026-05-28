import { Link, useLocation } from "react-router-dom";
import { playerLinkPath } from "../utils/mlbHeadshot";
import { linkStateFromHere } from "../utils/navigation";

interface PlayerCardLinkProps {
  name: string;
  cardId?: number | null;
  mlbamId?: number | null;
  className?: string;
  title?: string;
}

/** Link to a PT player card when card_id or mlbam_id is known; otherwise plain text. */
export function PlayerCardLink({
  name,
  cardId,
  mlbamId,
  className,
  title,
}: PlayerCardLinkProps) {
  const location = useLocation();
  const to = playerLinkPath(cardId, mlbamId);
  if (!to) {
    return (
      <span className={className} title={title}>
        {name}
      </span>
    );
  }
  return (
    <Link
      to={to}
      state={linkStateFromHere(location)}
      className={className ?? "player-card-link"}
      title={title}
    >
      {name}
    </Link>
  );
}
