import type { CSSProperties } from "react";

export const TOOLTIP_GAP = 6;
export const VIEWPORT_PAD = 8;

export type TooltipAlign = "end" | "center";

export function computeFloatingTooltipPosition(
  anchor: DOMRect,
  tooltip: DOMRect,
  align: TooltipAlign = "end",
): { style: CSSProperties; placement: "above" | "below" } {
  const spaceBelow = window.innerHeight - anchor.bottom;
  const spaceAbove = anchor.top;
  const placeAbove =
    spaceBelow < tooltip.height + TOOLTIP_GAP && spaceAbove >= spaceBelow;

  let top = placeAbove
    ? anchor.top - tooltip.height - TOOLTIP_GAP
    : anchor.bottom + TOOLTIP_GAP;

  let left =
    align === "center"
      ? anchor.left + anchor.width / 2 - tooltip.width / 2
      : anchor.right - tooltip.width;

  left = Math.max(
    VIEWPORT_PAD,
    Math.min(left, window.innerWidth - tooltip.width - VIEWPORT_PAD),
  );
  top = Math.max(
    VIEWPORT_PAD,
    Math.min(top, window.innerHeight - tooltip.height - VIEWPORT_PAD),
  );

  return {
    placement: placeAbove ? "above" : "below",
    style: {
      position: "fixed",
      top,
      left,
      zIndex: 2000,
    },
  };
}

export function styleChanged(a: CSSProperties, b: CSSProperties): boolean {
  return a.top !== b.top || a.left !== b.left || a.visibility !== b.visibility;
}
