const CORRIDOR_COLORS = ["#e58a3a", "#c85d86", "#7b69b3", "#c5a33e", "#3a9fa2", "#d75a49"] as const;

export function corridorColor(index: number): string {
  return CORRIDOR_COLORS[((index % CORRIDOR_COLORS.length) + CORRIDOR_COLORS.length) % CORRIDOR_COLORS.length];
}
