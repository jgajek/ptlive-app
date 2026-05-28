import { createPortal } from "react-dom";
import type { CSSProperties, ReactNode, RefObject } from "react";

export function FloatingPpTooltip({
  open,
  loading,
  hasContent,
  tooltipRef,
  tooltipStyle,
  placement,
  onTooltipMouseEnter,
  onTooltipMouseLeave,
  children,
}: {
  open: boolean;
  loading?: boolean;
  hasContent: boolean;
  anchorRef?: RefObject<HTMLElement>;
  tooltipRef: RefObject<HTMLDivElement | null>;
  tooltipStyle: CSSProperties;
  placement: "above" | "below";
  onTooltipMouseEnter?: () => void;
  onTooltipMouseLeave?: () => void;
  children: ReactNode;
}) {
  const show = open && (loading || hasContent);
  if (!show || typeof document === "undefined") return null;

  return createPortal(
    <div
      ref={tooltipRef}
      className={`pp-breakdown-tooltip pp-breakdown-tooltip--floating pp-breakdown-tooltip--${placement}${
        loading && !hasContent ? " pp-breakdown-tooltip--loading" : ""
      }`}
      style={tooltipStyle}
      role="tooltip"
      onMouseEnter={onTooltipMouseEnter}
      onMouseLeave={onTooltipMouseLeave}
    >
      {loading && !hasContent ? "Loading…" : children}
    </div>,
    document.body,
  );
}
