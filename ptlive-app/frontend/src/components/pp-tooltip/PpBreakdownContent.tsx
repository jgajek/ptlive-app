import { useMemo } from "react";
import { PpBreakdownTable } from "./PpBreakdownTable";
import { breakdownRowsFromModel, type PpBreakdownModel } from "./ppBreakdownModel";

export function PpBreakdownContent({ model }: { model: PpBreakdownModel }) {
  const rows = useMemo(() => breakdownRowsFromModel(model), [model]);

  return (
    <>
      <div className="pp-breakdown-tooltip-head">
        {model.playerName ? (
          <span className="pp-breakdown-tooltip-name">{model.playerName}</span>
        ) : null}
        {model.hasLiveGame ? (
          <span className="badge badge-running">LIVE</span>
        ) : null}
        {model.hasLiveGame && model.liveGameLine ? (
          <span className="pp-breakdown-live-score">{model.liveGameLine}</span>
        ) : null}
        {model.spotStartSpScoring ? (
          <span className="badge badge-sp-scoring" title="Spot start">
            SP scoring
          </span>
        ) : null}
        <span className="pp-breakdown-tooltip-meta">{model.metaParts.join(" · ")}</span>
      </div>
      <PpBreakdownTable
        rows={rows}
        breakdown={model.breakdown}
        statCounts={model.statCounts}
        showCountColumn
      />
    </>
  );
}
