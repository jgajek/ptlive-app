import type { RosterSlot } from "../utils/rosterRules";

interface RosterPoolPanelProps {
  selectedSlot: RosterSlot | null;
  eligibleCount?: number;
  cardsTab: React.ReactNode;
}

export function RosterPoolPanel({
  selectedSlot,
  eligibleCount,
  cardsTab,
}: RosterPoolPanelProps) {
  const title = selectedSlot ? `Eligible for ${selectedSlot}` : "Eligible cards";
  const meta =
    selectedSlot && eligibleCount != null
      ? `${eligibleCount} cards`
      : selectedSlot
        ? null
        : "Select a slot";

  return (
    <section className="card team-roster-panel roster-pool-panel" aria-label="Eligible cards">
      <header className="team-panel-header">
        <h2 className="team-panel-title">{title}</h2>
        {meta ? <span className="team-panel-meta">{meta}</span> : null}
      </header>
      <div className="team-roster-panel-body">
        {!selectedSlot ? (
          <p className="empty-note">Click a roster slot to see eligible cards.</p>
        ) : (
          cardsTab
        )}
      </div>
    </section>
  );
}
