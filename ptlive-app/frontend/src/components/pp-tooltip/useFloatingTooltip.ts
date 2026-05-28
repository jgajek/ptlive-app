import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type RefObject,
} from "react";
import {
  computeFloatingTooltipPosition,
  styleChanged,
  type TooltipAlign,
} from "./position";

export function useFloatingTooltip(
  open: boolean,
  align: TooltipAlign = "end",
) {
  const anchorRef = useRef<HTMLElement | null>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const positionRafRef = useRef<number | null>(null);
  const lastPlacementRef = useRef<"above" | "below">("below");

  const [tooltipStyle, setTooltipStyle] = useState<CSSProperties>({
    position: "fixed",
    visibility: "hidden",
    zIndex: 2000,
  });
  const [placement, setPlacement] = useState<"above" | "below">("below");

  const applyPosition = useCallback(() => {
    const anchor = anchorRef.current;
    const tooltip = tooltipRef.current;
    if (!anchor || !tooltip) return;

    const next = computeFloatingTooltipPosition(
      anchor.getBoundingClientRect(),
      tooltip.getBoundingClientRect(),
      align,
    );
    const nextStyle: CSSProperties = { ...next.style, visibility: "visible" };

    setTooltipStyle((prev) => (styleChanged(prev, nextStyle) ? nextStyle : prev));
    if (lastPlacementRef.current !== next.placement) {
      lastPlacementRef.current = next.placement;
      setPlacement(next.placement);
    }
  }, [align]);

  const schedulePosition = useCallback(() => {
    if (positionRafRef.current != null) return;
    positionRafRef.current = requestAnimationFrame(() => {
      positionRafRef.current = null;
      applyPosition();
    });
  }, [applyPosition]);

  useLayoutEffect(() => {
    if (!open) return;
    schedulePosition();
  }, [open, schedulePosition]);

  useEffect(() => {
    if (!open) return;

    const onScrollOrResize = (event: Event) => {
      const target = event.target;
      if (
        tooltipRef.current &&
        target instanceof Node &&
        tooltipRef.current.contains(target)
      ) {
        return;
      }
      schedulePosition();
    };

    window.addEventListener("scroll", onScrollOrResize, true);
    window.addEventListener("resize", onScrollOrResize);
    return () => {
      window.removeEventListener("scroll", onScrollOrResize, true);
      window.removeEventListener("resize", onScrollOrResize);
      if (positionRafRef.current != null) {
        cancelAnimationFrame(positionRafRef.current);
        positionRafRef.current = null;
      }
    };
  }, [open, schedulePosition]);

  const resetPosition = useCallback(() => {
    setTooltipStyle({ position: "fixed", visibility: "hidden", zIndex: 2000 });
  }, []);

  return {
    anchorRef: anchorRef as RefObject<HTMLElement>,
    tooltipRef,
    tooltipStyle,
    placement,
    schedulePosition,
    resetPosition,
  };
}
