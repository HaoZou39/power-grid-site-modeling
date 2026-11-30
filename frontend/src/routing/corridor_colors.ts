const CORRIDOR_COLORS = ["#3277c8", "#00a38c", "#8250df", "#d07a16", "#d34d70", "#4b8b4b"] as const;

export function corridorColor(index: number): string {
  return CORRIDOR_COLORS[((index % CORRIDOR_COLORS.length) + CORRIDOR_COLORS.length) % CORRIDOR_COLORS.length];
}
