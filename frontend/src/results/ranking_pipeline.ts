export type RankingDirection = "ascending" | "descending" | "original";

export function comparisonDisabled(evaluatedFeasible: boolean, filtered: boolean, compared: boolean): boolean {
  return !evaluatedFeasible || (filtered && !compared);
}
export type RankingDisplaySort<Key extends string> = { key: Key; direction: RankingDirection } | null;
export type RankingMapMode = "retained" | "top-ten" | "all" | "grouped";
export type RankingStage<Key extends string> = {
  key: Key;
  direction: RankingDirection;
  lower: number;
  upper: number;
  // Absent means a closed bound, so a saved numeric filter stays in force.
  lowerOpen?: boolean;
  upperOpen?: boolean;
};

export const RANKING_SLIDER_STEPS = 1000;

export type RankingRow<T> = {
  item: T;
  sourceIndex: number;
  state: "active" | "filtered" | "unavailable";
  filteredAt: number | null;
};

export type RankingResult<T> = {
  rows: RankingRow<T>[];
  active: RankingRow<T>[];
  retainedByStage: number[];
  filteredByStage: number[];
};

export const RANKING_STAGE_COLORS = [
  "#00d6c7", "#ff9f1a", "#b48aff", "#ff6b8a", "#59a8ff",
  "#a6d94f", "#ff78d1", "#65c8ff", "#e8c547", "#9a86ff",
] as const;

export function rankingStageColor(round: number): string {
  return RANKING_STAGE_COLORS[(round - 1) % RANKING_STAGE_COLORS.length];
}

export function rankThroughThresholds<T, Key extends string>(
  items: readonly T[], stages: readonly RankingStage<Key>[],
  valueOf: (item: T, key: Key) => number | null,
): RankingResult<T> {
  const rows = items.map((item, sourceIndex): RankingRow<T> => ({
    item, sourceIndex, state: "active", filteredAt: null,
  }));
  let active = rows.slice();
  const retainedByStage: number[] = [];
  const filteredByStage: number[] = [];

  stages.forEach((stage, index) => {
    const round = index + 1;
    active.sort((left, right) => {
      const a = valueOf(left.item, stage.key), b = valueOf(right.item, stage.key);
      if (a === null && b === null) return left.sourceIndex - right.sourceIndex;
      if (a === null) return 1;
      if (b === null) return -1;
      if (stage.direction === "original") return left.sourceIndex - right.sourceIndex;
      return (stage.direction === "ascending" ? a - b : b - a) || left.sourceIndex - right.sourceIndex;
    });
    const bounds = appliedBounds(stage, active.map((row) => row.item), valueOf);
    const next: RankingRow<T>[] = [];
    let filteredCount = 0;
    for (const row of active) {
      const value = valueOf(row.item, stage.key);
      if (value === null) {
        row.state = "unavailable";
      } else if (value >= bounds.lower && value <= bounds.upper) {
        next.push(row);
      } else {
        row.state = "filtered";
        row.filteredAt = round;
        filteredCount += 1;
      }
    }
    active = next;
    retainedByStage.push(active.length);
    filteredByStage.push(filteredCount);
  });

  const excluded = rows.filter((row) => row.state === "filtered")
    .sort((a, b) => (a.filteredAt ?? 0) - (b.filteredAt ?? 0) || a.sourceIndex - b.sourceIndex);
  const unavailable = rows.filter((row) => row.state === "unavailable").sort((a, b) => a.sourceIndex - b.sourceIndex);
  return { rows: [...active, ...excluded, ...unavailable], active, retainedByStage, filteredByStage };
}

/** Only final retained rows may fill the normally displayed group. */
export function retainedRankingIds<T>(rows: readonly RankingRow<T>[], idOf: (item: T) => string): string[] {
  return rows.filter((row) => row.state === "active").map(({ item }) => idOf(item));
}

export function rankingMapIds<T>(rows: readonly RankingRow<T>[], idOf: (item: T) => string, mode: RankingMapMode): string[] {
  if (mode === "all") return rows.map((row) => idOf(row.item));
  const ids = retainedRankingIds(rows, idOf);
  return mode === "top-ten" ? ids.slice(0, 10) : ids;
}

/** Sorting a full range is not a filter, even though it creates a round record. */
export function hasRankingFilter<T, Key extends string>(items: readonly T[], stages: readonly RankingStage<Key>[],
  valueOf: (item: T, key: Key) => number | null): boolean {
  return stages.some((stage, index) => {
    const input = rankThroughThresholds(items, stages.slice(0, index), valueOf).active.map((row) => row.item);
    const extent = valueExtent(input, stage.key, valueOf);
    if (!extent) return false;
    const bounds = appliedBounds(stage, input, valueOf);
    return bounds.lower > extent.min || bounds.upper < extent.max;
  });
}

// Tick 0 on the lower thumb and the last tick on the upper thumb are this round's exact ends and release that side.
export function sliderStepCount(extent: { min: number; max: number }, integer: boolean): number {
  return integer ? Math.max(1, Math.round(extent.max - extent.min)) : RANKING_SLIDER_STEPS;
}

export function sliderTickToBound(tick: number, extent: { min: number; max: number }, steps: number,
  edge: "lower" | "upper", integer: boolean): { value: number; open: boolean } {
  const clamped = Math.max(0, Math.min(steps, tick));
  if (edge === "lower" && clamped <= 0) return { value: extent.min, open: true };
  if (edge === "upper" && clamped >= steps) return { value: extent.max, open: true };
  if (clamped <= 0) return { value: extent.min, open: false };
  if (clamped >= steps) return { value: extent.max, open: false };
  return { value: integer ? extent.min + clamped : extent.min + (extent.max - extent.min) * (clamped / steps), open: false };
}

export function sliderValueToTick(value: number, extent: { min: number; max: number }, steps: number, integer: boolean): number {
  if (steps <= 0 || extent.max === extent.min) return 0;
  const raw = integer ? Math.round(value - extent.min) : Math.round((value - extent.min) / (extent.max - extent.min) * steps);
  return Math.max(0, Math.min(steps, raw));
}

export function commitSliderEdge(current: { lower: number; upper: number; lowerOpen?: boolean; upperOpen?: boolean },
  edge: "lower" | "upper", tick: number, extent: { min: number; max: number }, steps: number, integer: boolean) {
  const bound = sliderTickToBound(tick, extent, steps, edge, integer);
  const lowerNow = current.lowerOpen ? extent.min : current.lower;
  const upperNow = current.upperOpen ? extent.max : current.upper;
  if (edge === "lower") {
    const lower = Math.min(bound.value, upperNow);
    return { lower, upper: upperNow, lowerOpen: bound.open && lower === bound.value, upperOpen: !!current.upperOpen };
  }
  const upper = Math.max(bound.value, lowerNow);
  return { lower: lowerNow, upper, lowerOpen: !!current.lowerOpen, upperOpen: bound.open && upper === bound.value };
}

function appliedBounds<T, Key extends string>(stage: RankingStage<Key>, items: readonly T[],
  valueOf: (item: T, key: Key) => number | null): { lower: number; upper: number } {
  const extent = stage.lowerOpen || stage.upperOpen ? valueExtent(items, stage.key, valueOf) : null;
  return {
    lower: stage.lowerOpen && extent ? extent.min : stage.lower,
    upper: stage.upperOpen && extent ? extent.max : stage.upper,
  };
}

export function valueExtent<T, Key extends string>(items: readonly T[], key: Key,
  valueOf: (item: T, key: Key) => number | null): { min: number; max: number } | null {
  let min = Infinity, max = -Infinity;
  for (const item of items) {
    const value = valueOf(item, key);
    if (value === null) continue;
    min = Math.min(min, value);
    max = Math.max(max, value);
  }
  return min === Infinity ? null : { min, max };
}

export function valueDistribution<T, Key extends string>(items: readonly T[], key: Key,
  valueOf: (item: T, key: Key) => number | null, min: number, max: number, binCount = 24): number[] {
  const bins = Array.from({ length: binCount }, () => 0);
  for (const item of items) {
    const value = valueOf(item, key);
    if (value === null) continue;
    const index = max === min ? 0 : Math.min(binCount - 1, Math.floor((value - min) / (max - min) * binCount));
    bins[index] += 1;
  }
  return bins;
}

export function sortRankingRows<T, Key extends string>(rows: readonly RankingRow<T>[], key: Key | null,
  direction: RankingDirection, valueOf: (item: T, key: Key) => number | null): RankingRow<T>[] {
  const stateOrder = { active: 0, filtered: 1, unavailable: 2 };
  if (key === null) return [...rows];
  return [...rows].sort((a, b) => stateOrder[a.state] - stateOrder[b.state]
    || compareValues(valueOf(a.item, key), valueOf(b.item, key), direction)
    || a.sourceIndex - b.sourceIndex);
}

function compareValues(a: number | null, b: number | null, direction: RankingDirection): number {
  if (a === null && b === null) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  if (direction === "original") return 0;
  return direction === "ascending" ? a - b : b - a;
}

