import { useEffect, useState } from "react";

/** Re-render on an interval so relative timestamps (e.g. "3m ago") stay current. */
export function useRelativeTimeTick(intervalMs = 1000): number {
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), intervalMs);
    return () => window.clearInterval(id);
  }, [intervalMs]);
  return nowMs;
}
