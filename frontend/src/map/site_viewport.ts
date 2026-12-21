/** Screen-space padding that keeps the site frame inside the map area not covered by chrome. */

/** Gap between the site frame and the chrome that covers the map. */
export const SITE_VIEW_CLEARANCE_PX = 12;

/** A panel counts as edge-docked only when it sits this close to a map edge. */
export const DOCK_SLACK_PX = 32;

/** Camera chrome: title, toolbar, left work panel, locate shortcuts, map controls. */
export const CAMERA_CHROME = ".hud-top, .map-toolbar, .hud-panel, .map-quick, .maplibregl-ctrl-bottom-left, .maplibregl-ctrl-bottom-right";

/** Result windows contribute camera padding only while they remain docked to a map edge. */
export const CAMERA_DOCKED_RESULTS = ".site-results, .routing-results";

export type ViewportPadding = { top: number; right: number; bottom: number; left: number };

export type ScreenBox = { left: number; top: number; right: number; bottom: number };

export type ScreenObstruction = {
  box: ScreenBox;
  /** False when the element is in normal flow and does not cover the map. */
  overlays: boolean;
  /** Layout chrome may sit inset from the map edge, such as a toolbar under the title bar. */
  chrome?: boolean;
};

export function measureMapPadding(container: HTMLElement, includeDockedResults = false): ViewportPadding {
  const mapBox = container.getBoundingClientRect();
  const root = container.closest(".map-app") ?? container;
  const chrome = [...root.querySelectorAll<HTMLElement>(CAMERA_CHROME)].map((element) => overlayObstruction(element, true));
  const results = includeDockedResults
    ? [...root.querySelectorAll<HTMLElement>(CAMERA_DOCKED_RESULTS)].map((element) => overlayObstruction(element, false))
    : [];
  return viewportPadding(mapBox, [...chrome, ...results]);
}

function overlayObstruction(element: HTMLElement, chrome: boolean): ScreenObstruction {
  const style = getComputedStyle(element);
  const box = element.getBoundingClientRect();
  return {
    box, chrome,
    overlays: ["absolute", "fixed", "sticky"].includes(style.position)
      && style.display !== "none" && style.visibility !== "hidden" && box.width > 0 && box.height > 0,
  };
}

export function viewportPadding(
  mapBox: ScreenBox,
  obstructions: readonly ScreenObstruction[],
  clearance = SITE_VIEW_CLEARANCE_PX,
): ViewportPadding {
  const fallback = safePadding(mapBox, { top: clearance, right: clearance, bottom: clearance, left: clearance }, clearance);
  const padding: ViewportPadding = { ...fallback };
  for (const item of obstructions) {
    if (!item.overlays) continue;
    const overlap = intersection(mapBox, item.box);
    if (!overlap) continue;
    // Interior windows are not projected onto a whole map edge.
    const edge = obstructionEdge(mapBox, overlap, clearance, item.chrome === true);
    if (!edge) continue;
    if (edge === "top") padding.top = Math.max(padding.top, overlap.bottom - mapBox.top + clearance);
    else if (edge === "bottom") padding.bottom = Math.max(padding.bottom, mapBox.bottom - overlap.top + clearance);
    else if (edge === "left") padding.left = Math.max(padding.left, overlap.right - mapBox.left + clearance);
    else padding.right = Math.max(padding.right, mapBox.right - overlap.left + clearance);
  }
  return safePadding(mapBox, padding, clearance);
}

export function capPadding(mapBox: ScreenBox, padding: ViewportPadding, minInner?: number): ViewportPadding {
  const width = mapBox.right - mapBox.left;
  const height = mapBox.bottom - mapBox.top;
  const maxX = Math.max(0, width - (minInner ?? minInnerPx(width)));
  const maxY = Math.max(0, height - (minInner ?? minInnerPx(height)));
  const [left, right] = capPair(padding.left, padding.right, maxX);
  const [top, bottom] = capPair(padding.top, padding.bottom, maxY);
  return { top, right, bottom, left };
}

export function minInnerPx(size: number): number {
  if (!(size > 0)) return 0;
  return Math.min(size, Math.max(120, Math.round(size * 0.4)));
}

export function paddingFitsMap(mapBox: ScreenBox, padding: ViewportPadding): boolean {
  const width = mapBox.right - mapBox.left;
  const height = mapBox.bottom - mapBox.top;
  return [padding.top, padding.right, padding.bottom, padding.left].every((value) => Number.isFinite(value) && value >= 0)
    && width - padding.left - padding.right >= minInnerPx(width)
    && height - padding.top - padding.bottom >= minInnerPx(height);
}

export function finiteLngLatBounds(bounds: readonly [readonly [number, number], readonly [number, number]]): boolean {
  const west = bounds[0][0], south = bounds[0][1], east = bounds[1][0], north = bounds[1][1];
  return [west, south, east, north].every(Number.isFinite) && east >= west && north >= south;
}

function safePadding(mapBox: ScreenBox, padding: ViewportPadding, clearance: number): ViewportPadding {
  const next = {
    top: Number.isFinite(padding.top) && padding.top >= 0 ? padding.top : clearance,
    right: Number.isFinite(padding.right) && padding.right >= 0 ? padding.right : clearance,
    bottom: Number.isFinite(padding.bottom) && padding.bottom >= 0 ? padding.bottom : clearance,
    left: Number.isFinite(padding.left) && padding.left >= 0 ? padding.left : clearance,
  };
  const capped = capPadding(mapBox, next);
  return paddingFitsMap(mapBox, capped) ? capped : capPadding(mapBox, {
    top: clearance, right: clearance, bottom: clearance, left: clearance,
  });
}

/** Positive x moves the box right; positive y moves it down. Uses the full box, not its center. */
export function containShift(box: ScreenBox, view: ScreenBox): { x: number; y: number } {
  return {
    x: containAxis(box.left, box.right, view.left, view.right),
    y: containAxis(box.top, box.bottom, view.top, view.bottom),
  };
}

export function paddedView(width: number, height: number, padding: ViewportPadding): ScreenBox {
  return {
    left: padding.left,
    top: padding.top,
    right: Math.max(padding.left, width - padding.right),
    bottom: Math.max(padding.top, height - padding.bottom),
  };
}

export function screenBounds(points: readonly { x: number; y: number }[]): ScreenBox {
  let left = Infinity;
  let top = Infinity;
  let right = -Infinity;
  let bottom = -Infinity;
  for (const point of points) {
    left = Math.min(left, point.x);
    top = Math.min(top, point.y);
    right = Math.max(right, point.x);
    bottom = Math.max(bottom, point.y);
  }
  return { left, top, right, bottom };
}

/** Cut at the largest longitude gap; keep the first vertex in its original world copy. */
export function continuousLngLatRing(ring: readonly [number, number][]): [number, number][] {
  if (ring.length === 0) return [];
  const normalized = ring.map(([lng]) => lng - 360 * Math.floor(lng / 360));
  const sorted = [...normalized].sort((a, b) => a - b);
  let west = sorted[0];
  let largestGap = sorted[0] + 360 - sorted[sorted.length - 1];
  for (let i = 1; i < sorted.length; i++) {
    const gap = sorted[i] - sorted[i - 1];
    if (gap > largestGap) {
      largestGap = gap;
      west = sorted[i];
    }
  }
  const target = normalized.map((lng) => lng < west ? lng + 360 : lng);
  const shift = 360 * Math.round((ring[0][0] - target[0]) / 360);
  return ring.map(([lng, lat], i) => [lng + 360 * Math.round((target[i] + shift - lng) / 360), lat]);
}

export function siteLngLatBounds(ring: readonly [number, number][]): [[number, number], [number, number]] {
  const lngs = continuousLngLatRing(ring).map((point) => point[0]);
  const lats = ring.map((point) => point[1]);
  return [
    [Math.min(...lngs), Math.min(...lats)],
    [Math.max(...lngs), Math.max(...lats)],
  ];
}

function intersection(a: ScreenBox, b: ScreenBox): ScreenBox | null {
  const left = Math.max(a.left, b.left);
  const top = Math.max(a.top, b.top);
  const right = Math.min(a.right, b.right);
  const bottom = Math.min(a.bottom, b.bottom);
  if (right - left < 1 || bottom - top < 1) return null;
  return { left, top, right, bottom };
}

/** Horizontal chrome such as a stacked toolbar belongs to the nearer of top or bottom. */
function obstructionEdge(
  mapBox: ScreenBox,
  overlap: ScreenBox,
  clearance: number,
  chrome: boolean,
): keyof ViewportPadding | null {
  if (chrome) {
    const mapW = mapBox.right - mapBox.left;
    const mapH = mapBox.bottom - mapBox.top;
    const spanX = overlap.right - overlap.left;
    const spanY = overlap.bottom - overlap.top;
    if (spanX >= mapW * 0.5 && spanX >= spanY) {
      return overlap.top - mapBox.top <= mapBox.bottom - overlap.bottom ? "top" : "bottom";
    }
    if (spanY >= mapH * 0.5 && spanY > spanX) {
      return overlap.left - mapBox.left <= mapBox.right - overlap.right ? "left" : "right";
    }
  }
  return dockedEdge(mapBox, overlap, clearance);
}

/** Docked to the nearest attached edge; a corner panel uses the smaller resulting inset. */
function dockedEdge(mapBox: ScreenBox, overlap: ScreenBox, clearance: number): keyof ViewportPadding | null {
  const gaps: [keyof ViewportPadding, number, number][] = [
    ["top", overlap.top - mapBox.top, overlap.bottom - mapBox.top + clearance],
    ["bottom", mapBox.bottom - overlap.bottom, mapBox.bottom - overlap.top + clearance],
    ["left", overlap.left - mapBox.left, overlap.right - mapBox.left + clearance],
    ["right", mapBox.right - overlap.right, mapBox.right - overlap.left + clearance],
  ];
  const docked = gaps.filter((item) => item[1] <= DOCK_SLACK_PX);
  if (!docked.length) return null;
  return docked.reduce((best, item) => item[1] < best[1] || (item[1] === best[1] && item[2] < best[2]) ? item : best)[0];
}

/** Keeps the larger inset when both sides cannot fit, so the bigger obstruction still clears the frame. */
function capPair(a: number, b: number, maxSum: number): [number, number] {
  if (a + b <= maxSum) return [a, b];
  if (a >= b) {
    const kept = Math.min(a, maxSum);
    return [kept, Math.max(0, maxSum - kept)];
  }
  const kept = Math.min(b, maxSum);
  return [Math.max(0, maxSum - kept), kept];
}

function containAxis(min: number, max: number, viewMin: number, viewMax: number): number {
  const room = viewMax - viewMin;
  if (max - min <= room) {
    if (min < viewMin) return viewMin - min;
    if (max > viewMax) return viewMax - max;
    return 0;
  }
  if (min > viewMin) return viewMin - min;
  if (max < viewMax) return viewMax - max;
  return 0;
}
