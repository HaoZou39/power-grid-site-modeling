import type { RoutingSolution } from "./routing_result.js";
import { routeArc } from "./route_arc.js";

type XY = { x: number; y: number };

export type CorridorConfig = {
  corridor_max_groups: number;
  corridor_sample_points: number;
  corridor_similarity_percentile: number;
  corridor_similarity_m: number;
};

export type CorridorGroup = {
  id: string;
  member_route_ids: string[];
  representative_route_id: string;
  max_member_distance_m: number;
};

export type CorridorSnapshot = { version: 2; config: CorridorConfig; groups: CorridorGroup[] };

function nearerSegmentDistance(point: XY, start: XY, end: XY, nearest: number): number {
  const dx = end.x - start.x, dy = end.y - start.y;
  const length2 = dx * dx + dy * dy;
  const ratio = length2 === 0 ? 0 : Math.max(0, Math.min(1,
    ((point.x - start.x) * dx + (point.y - start.y) * dy) / length2));
  const x = point.x - (start.x + ratio * dx), y = point.y - (start.y + ratio * dy);
  if (Math.abs(x) >= nearest || Math.abs(y) >= nearest) return nearest;
  return Math.min(nearest, Math.hypot(x, y));
}

function pointToPath(point: XY, path: readonly XY[], sampleIndex: number): number {
  const first = Math.min(sampleIndex, path.length - 2);
  let nearest = nearerSegmentDistance(point, path[first], path[first + 1], Infinity);
  for (let index = 0; index < path.length - 1; index += 1) {
    if (index !== first) nearest = nearerSegmentDistance(point, path[index], path[index + 1], nearest);
  }
  return nearest;
}

function percentile(values: number[], fraction: number): number {
  values.sort((a, b) => a - b);
  const position = (values.length - 1) * fraction;
  const lower = Math.floor(position), upper = Math.ceil(position);
  const weight = position - lower;
  return values[lower] * (1 - weight) + values[upper] * weight;
}

/** Symmetric robust distance ignores a small local detour without depending on tower positions. */
function shapeDistance(a: readonly XY[], b: readonly XY[], fraction: number): number {
  return percentile([
    ...a.map((point, index) => pointToPath(point, b, index)),
    ...b.map((point, index) => pointToPath(point, a, index)),
  ], fraction);
}

function meanPath(geometry: readonly (readonly XY[])[], members: readonly number[]): XY[] {
  return geometry[0].map((_, pointIndex) => {
    let x = 0, y = 0;
    for (const member of members) { x += geometry[member][pointIndex].x; y += geometry[member][pointIndex].y; }
    return { x: x / members.length, y: y / members.length };
  });
}

function assignRoutes(geometry: readonly (readonly XY[])[], prototypes: readonly (readonly XY[])[], fraction: number): number[] {
  return geometry.map((route) => {
    let best = 0, bestDistance = shapeDistance(route, prototypes[0], fraction);
    for (let index = 1; index < prototypes.length; index += 1) {
      const distance = shapeDistance(route, prototypes[index], fraction);
      if (distance < bestDistance) { best = index; bestDistance = distance; }
    }
    return best;
  });
}

function membersByGroup(assignments: readonly number[], count: number): number[][] {
  const groups = Array.from({ length: count }, () => [] as number[]);
  assignments.forEach((group, route) => groups[group].push(route));
  return groups.filter((members) => members.length > 0);
}

function representativeOf(geometry: readonly (readonly XY[])[], members: readonly number[], prototype: readonly XY[], fraction: number): number {
  let representative = members[0], best = shapeDistance(geometry[representative], prototype, fraction);
  for (const member of members.slice(1)) {
    const distance = shapeDistance(geometry[member], prototype, fraction);
    if (distance < best) { representative = member; best = distance; }
  }
  return representative;
}

type WorkingGroup = { members: number[]; representative: number };

function buildGroup(geometry: readonly (readonly XY[])[], members: number[], fraction: number): WorkingGroup {
  const prototype = meanPath(geometry, members);
  return { members, representative: representativeOf(geometry, members, prototype, fraction) };
}

/** Prototype grouping keeps visually equivalent routes together and scales with the configured group cap. */
export function groupRoutingCorridors(routes: readonly RoutingSolution[], config: CorridorConfig): CorridorSnapshot {
  const { corridor_max_groups: limit, corridor_sample_points: samples,
    corridor_similarity_percentile: fraction, corridor_similarity_m: threshold } = config;
  if (!Number.isInteger(limit) || limit < 1 || !Number.isInteger(samples) || samples < 2
    || !Number.isFinite(fraction) || fraction <= 0 || fraction > 1
    || !Number.isFinite(threshold) || threshold <= 0) throw new Error("线路走廊分组参数无效。");
  if (new Set(routes.map((route) => route.id)).size !== routes.length) throw new Error("线路编号重复，无法分组。");
  const snapshotConfig = { corridor_max_groups: limit, corridor_sample_points: samples,
    corridor_similarity_percentile: fraction, corridor_similarity_m: threshold };
  if (!routes.length) return { version: 2, config: snapshotConfig, groups: [] };

  const geometry = routes.map((route) => {
    const arc = routeArc(route.points);
    return Array.from({ length: samples }, (_, index) => arc.pointAt(index / (samples - 1)));
  });
  const seeds = [0];
  const nearest = geometry.map((route) => shapeDistance(route, geometry[0], fraction));
  while (seeds.length < limit) {
    let farthest = 0;
    for (let index = 1; index < nearest.length; index += 1) if (nearest[index] > nearest[farthest]) farthest = index;
    if (nearest[farthest] <= threshold) break;
    seeds.push(farthest);
    for (let index = 0; index < geometry.length; index += 1) {
      nearest[index] = Math.min(nearest[index], shapeDistance(geometry[index], geometry[farthest], fraction));
    }
  }

  let prototypes = seeds.map((index) => geometry[index]);
  let assignments: number[] = [];
  for (let iteration = 0; iteration < 4; iteration += 1) {
    const next = assignRoutes(geometry, prototypes, fraction);
    const stable = next.length === assignments.length && next.every((group, index) => group === assignments[index]);
    assignments = next;
    const members = membersByGroup(assignments, prototypes.length);
    prototypes = members.map((group) => meanPath(geometry, group));
    if (stable) break;
  }

  let groups = membersByGroup(assignRoutes(geometry, prototypes, fraction), prototypes.length)
    .map((members) => buildGroup(geometry, members, fraction));
  while (groups.length > 1) {
    let best = Infinity, left = -1, right = -1;
    for (let i = 0; i < groups.length; i += 1) for (let j = i + 1; j < groups.length; j += 1) {
      const distance = shapeDistance(geometry[groups[i].representative], geometry[groups[j].representative], fraction);
      if (distance < best) { best = distance; left = i; right = j; }
    }
    if (best > threshold) break;
    groups[left] = buildGroup(geometry, [...groups[left].members, ...groups[right].members].sort((a, b) => a - b), fraction);
    groups.splice(right, 1);
  }

  groups.sort((a, b) => a.members[0] - b.members[0]);
  return { version: 2, config: snapshotConfig, groups: groups.map((group) => {
    let maxDistance = 0;
    for (const member of group.members) {
      maxDistance = Math.max(maxDistance, shapeDistance(geometry[member], geometry[group.representative], fraction));
    }
    return { id: routes[group.members[0]].id, member_route_ids: group.members.map((index) => routes[index].id),
      representative_route_id: routes[group.representative].id, max_member_distance_m: maxDistance };
  }) };
}

/** Remove routes that are gone. An empty corridor is dropped; a lost representative is the first remaining member. */
export function pruneCorridorMembers(snapshot: CorridorSnapshot, ids: readonly string[]): CorridorSnapshot {
  const present = new Set(ids);
  const groups: CorridorGroup[] = [];
  for (const group of snapshot.groups) {
    const members = group.member_route_ids.filter((id) => present.has(id));
    if (!members.length) continue;
    const representative = members.includes(group.representative_route_id) ? group.representative_route_id : members[0];
    groups.push({ ...group, id: members.includes(group.id) ? group.id : representative,
      member_route_ids: members, representative_route_id: representative });
  }
  return { ...snapshot, groups };
}

/** Saved members stay together. Ids outside this candidate set are dropped; a partial or duplicated record is not a grouping. */
export function restoreCorridorMembership(value: unknown, routes: readonly RoutingSolution[]): CorridorSnapshot | null {
  if (!value || typeof value !== "object") return null;
  const snapshot = value as Partial<CorridorSnapshot>;
  if (snapshot.version !== 2 || !snapshot.config || !Array.isArray(snapshot.groups)
    || !Number.isInteger(snapshot.config.corridor_max_groups) || !Number.isInteger(snapshot.config.corridor_sample_points)
    || !Number.isFinite(snapshot.config.corridor_similarity_percentile)
    || !Number.isFinite(snapshot.config.corridor_similarity_m)) return null;
  const ids = routes.map((route) => route.id);
  const idSet = new Set(ids);
  if (idSet.size !== ids.length) return null;
  const seen = new Set<string>();
  for (const group of snapshot.groups) {
    if (!group || typeof group.id !== "string" || !Array.isArray(group.member_route_ids)) return null;
    for (const member of group.member_route_ids) {
      if (typeof member !== "string" || !idSet.has(member)) continue;
      if (seen.has(member)) return null;
      seen.add(member);
    }
  }
  if (seen.size !== idSet.size) return null;
  const pruned = pruneCorridorMembers(snapshot as CorridorSnapshot, ids);
  if (new Set(pruned.groups.map((group) => group.id)).size !== pruned.groups.length) return null;
  return pruned;
}

function sampledPath(route: RoutingSolution, samples: number): XY[] {
  const arc = routeArc(route.points);
  return Array.from({ length: samples }, (_, index) => arc.pointAt(index / (samples - 1)));
}

/** Membership stays. The deviation uses the current geometry. */
export function refreshCorridorDistances(snapshot: CorridorSnapshot, routes: readonly RoutingSolution[]): CorridorSnapshot {
  const samples = snapshot.config.corridor_sample_points;
  if (!Number.isInteger(samples) || samples < 2) return snapshot;
  const fraction = snapshot.config.corridor_similarity_percentile;
  const geometry = new Map(routes.map((route) => [route.id, sampledPath(route, samples)]));
  return { ...snapshot, groups: snapshot.groups.map((group) => {
    const representative = geometry.get(group.representative_route_id);
    if (!representative) return group;
    let maxDistance = 0;
    for (const id of group.member_route_ids) {
      const path = geometry.get(id);
      if (path) maxDistance = Math.max(maxDistance, shapeDistance(path, representative, fraction));
    }
    return { ...group, max_member_distance_m: maxDistance };
  }) };
}

export function readCorridorSnapshot(value: unknown, routes: readonly RoutingSolution[]): CorridorSnapshot | null {
  if (!value || typeof value !== "object") return null;
  const snapshot = value as Partial<CorridorSnapshot>;
  if (snapshot.version !== 2 || !Array.isArray(snapshot.groups) || !snapshot.config
    || !Number.isInteger(snapshot.config.corridor_max_groups) || !Number.isInteger(snapshot.config.corridor_sample_points)
    || !Number.isFinite(snapshot.config.corridor_similarity_percentile)
    || !Number.isFinite(snapshot.config.corridor_similarity_m)) return null;
  const ids = routes.map((route) => route.id);
  if (snapshot.groups.some((group) => !group || !Array.isArray(group.member_route_ids)
    || typeof group.id !== "string" || !Number.isFinite(group.max_member_distance_m))) return null;
  const members = snapshot.groups.flatMap((group) => group.member_route_ids);
  if (members.length !== ids.length || new Set(members).size !== ids.length || members.some((id) => !ids.includes(id))
    || new Set(snapshot.groups.map((group) => group.id)).size !== snapshot.groups.length
    || snapshot.groups.some((group) => !group.member_route_ids.includes(group.id)
      || !group.member_route_ids.includes(group.representative_route_id))) return null;
  return snapshot as CorridorSnapshot;
}

export function corridorMapRouteIds(groups: readonly CorridorGroup[], activeIds: readonly string[], selectedId: string | null,
  comparedIds: readonly string[], focusedGroupId: string | null = null): string[] {
  const active = new Set(activeIds);
  if (focusedGroupId) return groups.find((group) => group.id === focusedGroupId)?.member_route_ids.filter((id) => active.has(id)) ?? [];
  const visible = groups.flatMap((group) => {
    const members = group.member_route_ids.filter((id) => active.has(id));
    // Keep a one-route corridor identifiable even when its only row is filtered out.
    if (!members.length) return group.member_route_ids.length === 1 ? group.member_route_ids : [];
    return [selectedId && members.includes(selectedId) ? selectedId
      : members.includes(group.representative_route_id) ? group.representative_route_id
      : activeIds.find((id) => members.includes(id))!];
  });
  for (const id of comparedIds) if (active.has(id) && !visible.includes(id)) visible.push(id);
  return visible;
}
