import type { LngLat, SiteFrame } from "../map/site_frame.js";
import type { RoutingSolution } from "./routing_result.js";

export const FAVORITE_ROUTE_PREFIX = "favorite-route:";
export type RouteFavorite = { id: string; scene_id: string; points: LngLat[]; created_at: string; experiment_id?: string | null; route_id?: string | null; geometry_hash?: string | null; updated_at?: string | null };
export function favoriteGeometry(route: RoutingSolution, frame: SiteFrame): LngLat[] {
  return route.points.map((point) => frame.localToLngLat(point));
}
export function sameFavoriteGeometry(a: readonly LngLat[], b: readonly LngLat[]): boolean {
  return a.length === b.length && a.every((point, i) => Math.abs(point.lng - b[i].lng) < 1e-9 && Math.abs(point.lat - b[i].lat) < 1e-9);
}
export function localFavorite(favorite: RouteFavorite, frame: SiteFrame) {
  const points = favorite.points.map((point) => frame.lngLatToLocal(point));
  return { id: FAVORITE_ROUTE_PREFIX + favorite.id, points, outside: points.some((point) => !frame.inside(point)) };
}
