import { useState } from "react";
import { BullpensTab } from "../components/BullpensTab";
import { OddsApiProjectionsTab } from "../components/OddsApiProjectionsTab";
import { ProbableSpTab } from "../components/ProbableSpTab";

type ProjectionsTab = "odds_api" | "probable_sp" | "bullpens";

export function ProjectionsPage() {
  const [tab, setTab] = useState<ProjectionsTab>("odds_api");

  return (
    <div className="projections-page">
      <header className="page-header projections-header">
        <div>
          <h1>Projections</h1>
          <p>
            Odds API expected PP, probable starters, and bullpen workload for
            today&apos;s slate.
          </p>
        </div>
      </header>

      <div className="projections-page-tabs roster-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "odds_api"}
          className={tab === "odds_api" ? "active" : ""}
          onClick={() => setTab("odds_api")}
        >
          Odds API
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "probable_sp"}
          className={tab === "probable_sp" ? "active" : ""}
          onClick={() => setTab("probable_sp")}
        >
          Probable SP
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "bullpens"}
          className={tab === "bullpens" ? "active" : ""}
          onClick={() => setTab("bullpens")}
        >
          Bullpens
        </button>
      </div>

      {tab === "odds_api" ? (
        <OddsApiProjectionsTab />
      ) : tab === "probable_sp" ? (
        <ProbableSpTab />
      ) : (
        <BullpensTab />
      )}
    </div>
  );
}
