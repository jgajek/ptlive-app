import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import { createPortal } from "react-dom";
import type { PlayerCardSummary } from "../types";
import { cardDetailRows } from "../utils/cardDetailsFormat";

interface CardHomePlateBadgeProps {
  tier: string;
  value: number;
  size?: "sm" | "md" | "lg";
  className?: string;
  /** Override text inside the plate (e.g. "#3" for rank). */
  displayValue?: string;
  title?: string;
  /** When set, hover shows card metadata (detail page). */
  cardDetails?: PlayerCardSummary;
}

const TOOLTIP_GAP = 8;
const VIEWPORT_PAD = 8;
const HOVER_CLOSE_DELAY_MS = 150;

function computeTooltipStyle(
  anchor: DOMRect,
  tooltip: DOMRect,
): { style: CSSProperties; placement: "above" | "below" } {
  const spaceBelow = window.innerHeight - anchor.bottom;
  const spaceAbove = anchor.top;
  const placeAbove = spaceBelow < tooltip.height + TOOLTIP_GAP && spaceAbove >= spaceBelow;

  let top = placeAbove
    ? anchor.top - tooltip.height - TOOLTIP_GAP
    : anchor.bottom + TOOLTIP_GAP;
  let left = anchor.left + anchor.width / 2 - tooltip.width / 2;
  left = Math.max(VIEWPORT_PAD, Math.min(left, window.innerWidth - tooltip.width - VIEWPORT_PAD));
  top = Math.max(VIEWPORT_PAD, Math.min(top, window.innerHeight - tooltip.height - VIEWPORT_PAD));

  return {
    placement: placeAbove ? "above" : "below",
    style: { position: "fixed", top, left, zIndex: 2000, visibility: "visible" },
  };
}

function CardDetailsTooltipBody({ card }: { card: PlayerCardSummary }) {
  const rows = cardDetailRows(card);

  return (
    <>
      <div className="card-details-tooltip-head">Card details</div>
      <table className="player-card-meta-table card-details-tooltip-table">
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              <td className={row.mono ? "player-card-meta-mono" : undefined}>{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** PT Live–style home plate showing card tier (color) and overall score. */
export function CardHomePlateBadge({
  tier,
  value,
  size = "md",
  className,
  displayValue,
  title,
  cardDetails,
}: CardHomePlateBadgeProps) {
  const anchorRef = useRef<HTMLSpanElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const anchorHoverRef = useRef(false);
  const tooltipHoverRef = useRef(false);
  const closeTimerRef = useRef<number | null>(null);
  const [open, setOpen] = useState(false);
  const [tooltipStyle, setTooltipStyle] = useState<CSSProperties>({
    position: "fixed",
    visibility: "hidden",
    zIndex: 2000,
  });
  const [placement, setPlacement] = useState<"above" | "below">("below");

  const tierKey = tier.trim().toLowerCase();
  const classes = [
    "card-home-plate",
    `card-home-plate--${tierKey}`,
    `card-home-plate--${size}`,
    cardDetails ? "card-home-plate--has-details" : null,
    className,
  ]
    .filter(Boolean)
    .join(" ");
  const label = displayValue ?? String(value);
  const simpleTitle = title ?? `${tier} · ${value} overall`;

  const clearCloseTimer = useCallback(() => {
    if (closeTimerRef.current != null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  }, []);

  const scheduleClose = useCallback(() => {
    clearCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      closeTimerRef.current = null;
      if (!anchorHoverRef.current && !tooltipHoverRef.current) {
        setOpen(false);
      }
    }, HOVER_CLOSE_DELAY_MS);
  }, [clearCloseTimer]);

  const showTooltip = useCallback(() => {
    clearCloseTimer();
    setOpen(true);
  }, [clearCloseTimer]);

  useEffect(() => () => clearCloseTimer(), [clearCloseTimer]);

  const applyPosition = useCallback(() => {
    const anchor = anchorRef.current;
    const tooltip = tooltipRef.current;
    if (!anchor || !tooltip) return;
    const next = computeTooltipStyle(
      anchor.getBoundingClientRect(),
      tooltip.getBoundingClientRect(),
    );
    setTooltipStyle(next.style);
    setPlacement(next.placement);
  }, []);

  useLayoutEffect(() => {
    if (!open) return;
    applyPosition();
  }, [open, applyPosition]);

  useEffect(() => {
    if (!open) return;
    const onMove = () => applyPosition();
    window.addEventListener("scroll", onMove, true);
    window.addEventListener("resize", onMove);
    return () => {
      window.removeEventListener("scroll", onMove, true);
      window.removeEventListener("resize", onMove);
    };
  }, [open, applyPosition]);

  const showDetails = Boolean(cardDetails);
  const portal =
    showDetails && open && cardDetails && typeof document !== "undefined"
      ? createPortal(
          <div
            ref={tooltipRef}
            className={`pp-breakdown-tooltip pp-breakdown-tooltip--floating card-details-tooltip pp-breakdown-tooltip--${placement}`}
            style={tooltipStyle}
            role="tooltip"
            onMouseEnter={() => {
              tooltipHoverRef.current = true;
              showTooltip();
            }}
            onMouseLeave={() => {
              tooltipHoverRef.current = false;
              scheduleClose();
            }}
          >
            <CardDetailsTooltipBody card={cardDetails} />
          </div>,
          document.body,
        )
      : null;

  return (
    <>
      <span
        ref={anchorRef}
        className={classes}
        title={showDetails ? undefined : simpleTitle}
        aria-label={title ?? `${tier} tier, ${value} overall`}
        tabIndex={showDetails ? 0 : undefined}
        onMouseEnter={
          showDetails
            ? () => {
                anchorHoverRef.current = true;
                showTooltip();
              }
            : undefined
        }
        onMouseLeave={
          showDetails
            ? () => {
                anchorHoverRef.current = false;
                scheduleClose();
              }
            : undefined
        }
        onFocus={showDetails ? showTooltip : undefined}
        onBlur={
          showDetails
            ? (event) => {
                const next = event.relatedTarget;
                if (next instanceof Node && tooltipRef.current?.contains(next)) return;
                anchorHoverRef.current = false;
                tooltipHoverRef.current = false;
                clearCloseTimer();
                setOpen(false);
              }
            : undefined
        }
      >
        <span className="card-home-plate-shape" aria-hidden>
          <span className="card-home-plate-value">{label}</span>
        </span>
      </span>
      {portal}
    </>
  );
}
