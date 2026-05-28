import {
  useCallback,
  useLayoutEffect,
  useMemo,
  useState,
  type FocusEvent,
  type MouseEvent,
  type ReactElement,
} from "react";
import { PpBreakdownContent } from "./PpBreakdownContent";
import { FloatingPpTooltip } from "./FloatingPpTooltip";
import { detailToBreakdownModel } from "./ppBreakdownModel";
import { useFloatingTooltip } from "./useFloatingTooltip";
import { usePpDetailLoader } from "./usePpDetailLoader";

type ElementTag = "td" | "span";
type TooltipAlign = "end" | "center";

export type PpScoreTooltipProps = {
  cardId: number;
  slot: string;
  pp: number;
  scoringDate?: string;
  /** Single-game breakdown (player card performance timeline). */
  gamePk?: number;
  as?: ElementTag;
  className?: string;
  align?: TooltipAlign;
  tabIndex?: number;
};

function mergeHandlers<T extends MouseEvent | FocusEvent>(
  ours: (e: T) => void,
  theirs?: (e: T) => void,
) {
  return (e: T) => {
    ours(e);
    theirs?.(e);
  };
}

export function PpScoreTooltip({
  cardId,
  slot,
  pp,
  scoringDate,
  gamePk,
  as: Tag = "span",
  className,
  align = "end",
  tabIndex = 0,
}: PpScoreTooltipProps): ReactElement {
  const [open, setOpen] = useState(false);
  const { detail, loading, onOpen, onClose } = usePpDetailLoader(
    cardId,
    slot,
    scoringDate,
    gamePk,
  );
  const { anchorRef, tooltipRef, tooltipStyle, placement, schedulePosition, resetPosition } =
    useFloatingTooltip(open, align);

  const breakdownModel = useMemo(
    () => (detail ? detailToBreakdownModel(detail) : null),
    [detail],
  );

  const openTooltip = useCallback(() => {
    setOpen(true);
    onOpen();
  }, [onOpen]);

  const closeTooltip = useCallback(() => {
    setOpen(false);
    onClose();
    resetPosition();
  }, [onClose, resetPosition]);

  useLayoutEffect(() => {
    if (!open) return;
    schedulePosition();
  }, [open, breakdownModel, loading, schedulePosition]);

  const tooltip = (
    <FloatingPpTooltip
      open={open}
      loading={loading}
      hasContent={Boolean(breakdownModel)}
      anchorRef={anchorRef}
      tooltipRef={tooltipRef}
      tooltipStyle={tooltipStyle}
      placement={placement}
    >
      {breakdownModel ? <PpBreakdownContent model={breakdownModel} /> : null}
    </FloatingPpTooltip>
  );

  const display = String(Math.round(pp));
  const baseClass = `pp-breakdown-cell${className ? ` ${className}` : ""}`;

  if (Tag === "td") {
    return (
      <>
        <td
          ref={anchorRef as React.RefObject<HTMLTableCellElement>}
          className={baseClass}
          onMouseEnter={mergeHandlers(openTooltip)}
          onMouseLeave={mergeHandlers(closeTooltip)}
          onFocus={mergeHandlers(openTooltip)}
          onBlur={mergeHandlers(closeTooltip)}
          tabIndex={tabIndex}
        >
          {display}
        </td>
        {tooltip}
      </>
    );
  }

  return (
    <>
      <span
        ref={anchorRef as React.RefObject<HTMLSpanElement>}
        className={baseClass}
        onMouseEnter={mergeHandlers(openTooltip)}
        onMouseLeave={mergeHandlers(closeTooltip)}
        onFocus={mergeHandlers(openTooltip)}
        onBlur={mergeHandlers(closeTooltip)}
        tabIndex={tabIndex}
      >
        {display}
      </span>
      {tooltip}
    </>
  );
}

export function PpBreakdownCell({
  cardId,
  slot,
  pp,
  scoringDate,
}: {
  cardId: number;
  slot: string;
  pp: number;
  scoringDate?: string;
}) {
  return (
    <PpScoreTooltip
      cardId={cardId}
      slot={slot}
      pp={pp}
      scoringDate={scoringDate}
      as="td"
      className="col-num leaderboard-pp"
      align="end"
    />
  );
}
