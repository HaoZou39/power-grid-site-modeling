import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties, PointerEvent as ReactPointerEvent, RefObject } from "react";

export type PanelPosition = { x: number; y: number };
export type PanelSize = { width: number; height: number };
export type PanelFrame = PanelPosition & PanelSize;

type DraggablePanelOptions = {
  defaultSize: PanelSize;
  minSize: PanelSize;
  initialPosition: (bounds: PanelSize, size: PanelSize) => PanelPosition;
  manageSize?: boolean;
  preserveDesiredSize?: boolean;
  resetKey?: string;
  positionKey?: string;
  margin?: number;
  topInset?: number;
  resizeAnchor?: "left" | "right";
  pinToRight?: boolean;
  dockBottom?: number;
};

const DEFAULT_MARGIN = 8;
const DESKTOP_QUERY = "(min-width: 901px)";

export function clampPanelSize(
  size: PanelSize,
  bounds: PanelSize,
  minimum: PanelSize,
  topInset = 0,
  margin = DEFAULT_MARGIN,
): PanelSize {
  const maxWidth = Math.max(1, bounds.width - margin * 2);
  const maxHeight = Math.max(1, bounds.height - Math.max(topInset, margin) - margin);
  return {
    width: Math.min(Math.max(size.width, Math.min(minimum.width, maxWidth)), maxWidth),
    height: Math.min(Math.max(size.height, Math.min(minimum.height, maxHeight)), maxHeight),
  };
}

export function clampPanelPosition(
  position: PanelPosition,
  size: PanelSize,
  bounds: PanelSize,
  topInset = 0,
  margin = DEFAULT_MARGIN,
): PanelPosition {
  const minY = Math.max(topInset, margin);
  return {
    x: Math.min(Math.max(position.x, margin), Math.max(margin, bounds.width - size.width - margin)),
    y: Math.min(Math.max(position.y, minY), Math.max(minY, bounds.height - size.height - margin)),
  };
}

export function clampPanelFrame(
  frame: PanelFrame,
  bounds: PanelSize,
  minimum: PanelSize,
  topInset = 0,
  margin = DEFAULT_MARGIN,
): PanelFrame {
  const size = clampPanelSize(frame, bounds, minimum, topInset, margin);
  const position = clampPanelPosition(frame, size, bounds, topInset, margin);
  return { ...position, ...size };
}

export function clampPanelResize(
  frame: PanelFrame,
  bounds: PanelSize,
  minimum: PanelSize,
  margin = DEFAULT_MARGIN,
): PanelFrame {
  const maxWidth = Math.max(1, bounds.width - frame.x - margin);
  const maxHeight = Math.max(1, bounds.height - frame.y - margin);
  return {
    ...frame,
    width: Math.min(Math.max(frame.width, Math.min(minimum.width, maxWidth)), maxWidth),
    height: Math.min(Math.max(frame.height, Math.min(minimum.height, maxHeight)), maxHeight),
  };
}
export function useDraggablePanel<T extends HTMLElement>(
  panelRef: RefObject<T | null>,
  {
    defaultSize,
    minSize,
    initialPosition,
    manageSize = true,
    preserveDesiredSize = false,
    resetKey = "",
    positionKey = "",
    margin = DEFAULT_MARGIN,
    topInset = 0,
    resizeAnchor = "right",
    pinToRight = false,
    dockBottom,
  }: DraggablePanelOptions,
) {
  const [desktop, setDesktop] = useState(() => (
    typeof window === "undefined" || window.matchMedia(DESKTOP_QUERY).matches
  ));
  const [frame, setFrameState] = useState<PanelFrame | null>(null);
  const [dragging, setDragging] = useState(false);
  const [resizing, setResizing] = useState(false);
  const frameRef = useRef(frame);
  const desiredRef = useRef<PanelFrame | null>(null);
  const initialPositionRef = useRef(initialPosition);
  initialPositionRef.current = initialPosition;
  const manuallyPositioned = useRef(false);
  const lastResetKey = useRef(resetKey);
  const lastPositionKey = useRef(positionKey);
  const gesture = useRef<{
    kind: "move" | "resize";
    pointerId: number;
    clientX: number;
    clientY: number;
    frame: PanelFrame;
  } | null>(null);

  const commitDisplayed = useCallback((next: PanelFrame) => {
    const current = frameRef.current;
    if (
      current
      && current.x === next.x
      && current.y === next.y
      && current.width === next.width
      && current.height === next.height
    ) return;
    frameRef.current = next;
    setFrameState(next);
  }, []);
  const boundsFor = useCallback((node: HTMLElement): PanelSize => {
    const parent = node.offsetParent;
    if (parent instanceof HTMLElement) {
      return {
        width: parent.clientWidth || window.innerWidth,
        height: parent.clientHeight || window.innerHeight,
      };
    }
    return { width: window.innerWidth, height: window.innerHeight };
  }, []);
  const displayDesired = useCallback((desired: PanelFrame, node: HTMLElement) => {
    const bounds = boundsFor(node);
    const next = clampPanelFrame(desired, bounds, minSize, topInset, margin);
    if (pinToRight && !manuallyPositioned.current) {
      next.x = Math.max(margin, bounds.width - next.width - margin);
    }
    commitDisplayed(next);
  }, [boundsFor, commitDisplayed, margin, minSize.height, minSize.width, pinToRight, topInset]);
  const setFrame = useCallback((next: PanelFrame) => {
    if (!preserveDesiredSize) {
      commitDisplayed(next);
      return;
    }
    desiredRef.current = next;
    const node = panelRef.current;
    if (node && node.getClientRects().length > 0) displayDesired(next, node);
    else commitDisplayed(next);
  }, [commitDisplayed, displayDesired, panelRef, preserveDesiredSize]);
  const getFrame = useCallback(() => frameRef.current, []);
  const getDesiredFrame = useCallback(() => (
    preserveDesiredSize ? desiredRef.current ?? frameRef.current : frameRef.current
  ), [preserveDesiredSize]);

  const defaultFrame = useCallback((node: HTMLElement, size?: PanelSize): PanelFrame => {
    const bounds = boundsFor(node);
    const rect = node.getBoundingClientRect();
    const initialSize = size ?? (manageSize
      ? defaultSize
      : { width: rect.width, height: rect.height });
    const constrainedSize = clampPanelSize(initialSize, bounds, minSize, topInset, margin);
    const position = clampPanelPosition(
      initialPositionRef.current(bounds, constrainedSize),
      constrainedSize,
      bounds,
      topInset,
      margin,
    );
    return { ...position, ...constrainedSize };
  }, [
    boundsFor,
    defaultSize.height,
    defaultSize.width,
    margin,
    manageSize,
    minSize.height,
    minSize.width,
    topInset,
  ]);

  const captureFrame = useCallback((): PanelFrame | null => {
    const node = panelRef.current;
    if (!node) return null;
    const rect = node.getBoundingClientRect();
    const bounds = boundsFor(node);
    const next = clampPanelFrame(
      {
        x: node.offsetLeft,
        y: node.offsetTop,
        width: rect.width,
        height: rect.height,
      },
      bounds,
      minSize,
      topInset,
      margin,
    );
    if (preserveDesiredSize) desiredRef.current = next;
    commitDisplayed(next);
    return next;
  }, [
    boundsFor,
    commitDisplayed,
    margin,
    minSize.height,
    minSize.width,
    panelRef,
    preserveDesiredSize,
    topInset,
  ]);

  const keepInBounds = useCallback(() => {
    const node = panelRef.current;
    // display:none reports an empty box; measuring it would collapse a closed panel.
    if (!node || !desktop || node.getClientRects().length === 0) return;
    if (preserveDesiredSize) {
      const desired = desiredRef.current ?? frameRef.current ?? captureFrame();
      if (!desired) return;
      desiredRef.current = desired;
      displayDesired(desired, node);
      return;
    }
    const current = frameRef.current ?? captureFrame();
    if (!current) return;
    const rect = node.getBoundingClientRect();
    const measured = manageSize
      ? current
      : { ...current, width: rect.width, height: rect.height };
    const bounds = boundsFor(node);
    const next = clampPanelFrame(measured, bounds, minSize, topInset, margin);
    if (pinToRight && !manuallyPositioned.current) {
      next.x = Math.max(margin, bounds.width - next.width - margin);
    }
    commitDisplayed(next);
  }, [
    boundsFor,
    captureFrame,
    commitDisplayed,
    desktop,
    displayDesired,
    margin,
    manageSize,
    minSize.height,
    minSize.width,
    panelRef,
    pinToRight,
    preserveDesiredSize,
    topInset,
  ]);

  useEffect(() => {
    const media = window.matchMedia(DESKTOP_QUERY);
    const update = () => setDesktop(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useLayoutEffect(() => {
    const node = panelRef.current;
    if (!node || !desktop || node.getClientRects().length === 0) return;
    const reset = frameRef.current === null || lastResetKey.current !== resetKey;
    const positionChanged = lastPositionKey.current !== positionKey;
    // Switching a right-docked view restores docking even after a manual drag.
    if (positionChanged && pinToRight) manuallyPositioned.current = false;
    const reposition = positionChanged && !manuallyPositioned.current;
    if (reset) {
      manuallyPositioned.current = false;
      const created = defaultFrame(node);
      if (preserveDesiredSize) desiredRef.current = { ...created, width: defaultSize.width, height: defaultSize.height };
      setFrame(preserveDesiredSize ? desiredRef.current! : created);
    } else if (reposition) {
      const current = preserveDesiredSize ? desiredRef.current ?? frameRef.current : frameRef.current;
      if (current) {
        const placed = defaultFrame(
          node,
          manageSize || preserveDesiredSize ? { width: current.width, height: current.height } : undefined,
        );
        setFrame(preserveDesiredSize ? { ...placed, width: current.width, height: current.height } : placed);
      }
    } else {
      keepInBounds();
    }
    lastResetKey.current = resetKey;
    lastPositionKey.current = positionKey;
  }, [defaultFrame, defaultSize.height, defaultSize.width, desktop, keepInBounds, manageSize, panelRef, pinToRight, positionKey, preserveDesiredSize, resetKey, setFrame]);

  useLayoutEffect(() => {
    const node = panelRef.current;
    if (!node || !desktop) return;
    const parent = node.offsetParent;
    window.addEventListener("resize", keepInBounds);
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(keepInBounds);
    if (parent instanceof HTMLElement) observer?.observe(parent);
    // Also watch the panel so leaving display:none can restore a frame that was never measured.
    observer?.observe(node);
    return () => {
      window.removeEventListener("resize", keepInBounds);
      observer?.disconnect();
    };
  }, [desktop, keepInBounds, panelRef, positionKey]);

  function begin(kind: "move" | "resize", event: ReactPointerEvent<HTMLElement>) {
    if (!desktop || !event.isPrimary || event.button !== 0) return;
    if (
      kind === "move"
      && (event.target as HTMLElement).closest("button, a, input, select, textarea, [data-panel-drag-ignore]")
    ) return;
    const current = dockBottom !== undefined ? captureFrame() : frameRef.current ?? captureFrame();
    if (!current) return;
    event.preventDefault();
    event.stopPropagation();
    if (kind === "move") manuallyPositioned.current = true;
    gesture.current = {
      kind,
      pointerId: event.pointerId,
      clientX: event.clientX,
      clientY: event.clientY,
      frame: current,
    };
    setDragging(kind === "move");
    setResizing(kind === "resize");
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      gesture.current = null;
      setDragging(false);
      setResizing(false);
    }
  }

  function follow(event: ReactPointerEvent<HTMLElement>) {
    const active = gesture.current;
    const node = panelRef.current;
    if (!active || !node || active.pointerId !== event.pointerId) return;
    event.preventDefault();
    event.stopPropagation();
    const dx = event.clientX - active.clientX;
    const dy = event.clientY - active.clientY;
    const bounds = boundsFor(node);
    if (active.kind === "move") {
      const desired = preserveDesiredSize ? desiredRef.current ?? active.frame : active.frame;
      const moved = { ...desired, x: active.frame.x + dx, y: active.frame.y + dy };
      if (preserveDesiredSize) {
        const visible = clampPanelSize(desired, bounds, minSize, topInset, margin);
        setFrame({ ...clampPanelPosition(moved, visible, bounds, topInset, margin), width: desired.width, height: desired.height });
        return;
      }
      setFrame(clampPanelFrame(moved, bounds, minSize, topInset, margin));
      return;
    }
    if (resizeAnchor === "left") {
      const right = active.frame.x + active.frame.width;
      const maxWidth = Math.max(1, right - margin);
      const width = Math.min(
        Math.max(active.frame.width - dx, Math.min(minSize.width, maxWidth)),
        maxWidth,
      );
      const height = clampPanelResize(
        { ...active.frame, width, height: active.frame.height + dy },
        bounds,
        minSize,
        margin,
      ).height;
      setFrame({ ...active.frame, x: right - width, width, height });
      return;
    }
    setFrame(clampPanelResize(
      { ...active.frame, width: active.frame.width + dx, height: active.frame.height + dy },
      bounds,
      minSize,
      margin,
    ));
  }

  function end(event: ReactPointerEvent<HTMLElement>) {
    const active = gesture.current;
    if (!active || active.pointerId !== event.pointerId) return;
    event.preventDefault();
    event.stopPropagation();
    gesture.current = null;
    setDragging(false);
    setResizing(false);
    try {
      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
        event.currentTarget.releasePointerCapture(event.pointerId);
      }
    } catch {
      // Pointer capture can already be gone after cancel/lost capture.
    }
  }

  const pinnedToRight = pinToRight && !manuallyPositioned.current;
  const bottom = pinnedToRight && !resizing ? dockBottom : undefined;
  const style: CSSProperties | undefined = desktop && frame
    ? {
        position: "absolute",
        left: pinnedToRight ? "auto" : frame.x,
        top: bottom === undefined ? frame.y : "auto",
        right: pinnedToRight ? margin : "auto",
        bottom: bottom ?? "auto",
        ...(manageSize ? { width: frame.width, height: frame.height } : {}),
        margin: 0,
      }
    : undefined;

  return {
    frame,
    getFrame,
    getDesiredFrame,
    setFrame,
    desktop,
    style,
    dragging,
    resizing,
    dragHandleProps: {
      onPointerDown: (event: ReactPointerEvent<HTMLElement>) => begin("move", event),
      onPointerMove: follow,
      onPointerUp: end,
      onPointerCancel: end,
      onLostPointerCapture: end,
    },
    resizeHandleProps: {
      onPointerDown: (event: ReactPointerEvent<HTMLElement>) => begin("resize", event),
      onPointerMove: follow,
      onPointerUp: end,
      onPointerCancel: end,
      onLostPointerCapture: end,
    },
  };
}
