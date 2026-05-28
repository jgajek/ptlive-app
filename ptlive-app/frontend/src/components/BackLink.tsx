import { Link, useLocation } from "react-router-dom";
import { resolveBackNavigation } from "../utils/navigation";

interface BackLinkProps {
  fallbackTo: string;
  fallbackLabel: string;
  className?: string;
}

export function BackLink({ fallbackTo, fallbackLabel, className }: BackLinkProps) {
  const location = useLocation();
  const { to, label } = resolveBackNavigation(location, fallbackTo, fallbackLabel);

  return (
    <Link to={to} className={className ?? "back-link"}>
      ← {label}
    </Link>
  );
}
