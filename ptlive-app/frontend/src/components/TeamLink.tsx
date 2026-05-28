import { Link, useLocation } from "react-router-dom";
import { linkStateFromHere } from "../utils/navigation";

interface TeamLinkProps {
  teamId?: number | null;
  abbr?: string | null;
  className?: string;
  title?: string;
}

export function TeamLink({ teamId, abbr, className, title }: TeamLinkProps) {
  const location = useLocation();
  const label = abbr ?? "—";

  if (teamId == null) {
    return (
      <span className={className} title={title}>
        {label}
      </span>
    );
  }

  return (
    <Link
      to={`/teams/${teamId}`}
      state={linkStateFromHere(location)}
      className={className ?? "team-link"}
      title={title}
    >
      {label}
    </Link>
  );
}
