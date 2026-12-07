"""Frozen A* heap/relaxation flow with explicit metric geometry callbacks."""

import heapq
import math
import time
from functools import lru_cache

import numpy as np
from numba import njit, types
from numba.extending import intrinsic
from numba.typed import Dict, List

from algorithms.common.nsga2 import Individual, select_population
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.compiled_geometry import _placeable
from modeling.routing.existing_lines import CENTERLINE_RASTER_SLACK_M
from modeling.routing.geometry import DISTANCE_TOL_M, sample_dem
from ..postprocess import prune_reference

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))
_DIRECTIONS = np.array(DIRECTIONS, dtype=np.int64)


@intrinsic
def _fma(typingctx, a, b, c):
    def codegen(context, builder, signature, args):
        return builder.fma(*args)
    return types.float64(types.float64, types.float64, types.float64), codegen


# np.linalg.norm 与一维 `@` 走 OpenBLAS ddot，按 fma(y, y, x * x) 链舍入。
# 显式写出融合顺序：fastmath contract 让 LLVM 自选顺序，二维时会选错。
@njit(cache=True, nogil=True)
def _norm3(dx, dy, dz):
    return math.sqrt(_fma(dz, dz, _fma(dy, dy, dx * dx)))


@njit(cache=True, nogil=True)
def _norm2(dx, dy):
    return math.sqrt(_fma(dy, dy, dx * dx))


# RouteEvaluator.span_allowed 在 Python 里逐项相乘，没有 FMA。
@njit(cache=True, nogil=True)
def _length2(dx, dy):
    return dx * dx + dy * dy


@njit(cache=True, nogil=True)
def _segment_meets_bounds(ax, ay, bx, by, bounds):
    lo0 = ax if ax < bx else bx
    hi0 = bx if ax < bx else ax
    lo1 = ay if ay < by else by
    hi1 = by if ay < by else ay
    for index in range(bounds.shape[0]):
        if (hi0 >= bounds[index, 0] and lo0 <= bounds[index, 2]
                and hi1 >= bounds[index, 1] and lo1 <= bounds[index, 3]):
            return True
    return False


@njit(cache=True, nogil=True)
def _astar_kernel(px, py, pz, start, end, hops, corridor, max_span, frame_w, frame_h,
                  blocked_distance, missing_distance, dem, blocked, radius, water,
                  allowed, costs, visited, prev_x, prev_y, heap, exact_nodes, cross_bounds, edge_cache,
                  phase, hold_g, stats):
    """Heap order (f, g, x, y). phase: 0 pop, 1 resume neighbours; 1–4 are x, y, direction, hop."""
    height, width = px.shape
    sx, sy, ex, ey = start[0], start[1], end[0], end[1]
    if phase[7] == 0:
        phase[7] = 1
        costs[sy, sx] = 0.
        heap.append((_norm3(px[sy, sx] - px[ey, ex], py[sy, sx] - py[ey, ex], pz[sy, sx] - pz[ey, ex]),
                     0., sx, sy))
    while True:
        if phase[0] == 0:
            if not len(heap):
                return [(sx, sy)][:0], np.int64(0)
            _, current, x, y = heapq.heappop(heap)
            if visited[y, x]:
                continue
            visited[y, x] = True
            stats[0] += 1
            phase[0], phase[1], phase[2], phase[3], phase[4] = 1, x, y, 0, 1
            hold_g[0] = current
            if x == ex and y == ey:
                path = [(x, y)]
                while prev_x[y, x] >= 0:
                    x, y = prev_x[y, x], prev_y[y, x]
                    path.append((x, y))
                return path[::-1], np.int64(0)
            if stats[0] % 64 == 0:
                return [(sx, sy)][:0], np.int64(1)
        x, y = phase[1], phase[2]
        current = hold_g[0]
        direction, hop = phase[3], phase[4]
        while direction < 8:
            while hop <= hops:
                nx = x + _DIRECTIONS[direction, 0] * hop
                ny = y + _DIRECTIONS[direction, 1] * hop
                if not (0 <= nx < width and 0 <= ny < height):
                    break
                fixed = (nx == sx and ny == sy) or (nx == ex and ny == ey)
                if not fixed:
                    if allowed[ny, nx] < 0:
                        if exact_nodes[ny, nx] != 0:
                            phase[3], phase[4], phase[5], phase[6] = direction, hop, nx, ny
                            return [(sx, sy)][:0], np.int64(2)
                        stats[1] += 1
                        allowed[ny, nx] = _placeable(blocked_distance, missing_distance, dem, blocked,
                                                     px[ny, nx], py[ny, nx], radius, water)
                    if allowed[ny, nx] == 0:
                        hop += 1
                        continue
                ax, ay, bx, by = px[y, x], py[y, x], px[ny, nx], py[ny, nx]
                if corridor:
                    length = _norm2(bx - ax, by - ay)
                    if not (0 < length <= max_span):
                        hop += 1
                        continue
                else:
                    inside = (ax >= 0 and ay >= 0 and bx >= 0 and by >= 0
                              and ax <= frame_w and ay <= frame_h and bx <= frame_w and by <= frame_h)
                    length2 = _length2(bx - ax, by - ay)
                    if not (inside and 0 < length2 <= max_span * max_span):
                        hop += 1
                        continue
                    if _segment_meets_bounds(ax, ay, bx, by, cross_bounds):
                        key = (x, y, nx, ny)
                        if key not in edge_cache:
                            phase[3], phase[4], phase[5], phase[6] = direction, hop, nx, ny
                            return [(sx, sy)][:0], np.int64(3)
                        if edge_cache[key] == 0:
                            hop += 1
                            continue
                tentative = current + _norm3(ax - bx, ay - by, pz[y, x] - pz[ny, nx])
                if tentative + 1e-12 < costs[ny, nx]:
                    costs[ny, nx], prev_x[ny, nx], prev_y[ny, nx] = tentative, x, y
                    heapq.heappush(heap, (tentative + _norm3(bx - px[ey, ex], by - py[ey, ex], pz[ny, nx] - pz[ey, ex]),
                                          tentative, nx, ny))
                hop += 1
            direction += 1
            hop = 1
        phase[0] = 0


def _node_points(problem, step, width, height, start, end):
    """Cell-centre [x, y, z] per coarse node, with the exact endpoints on their own nodes; arrays are [height, width]."""
    origin_x, origin_y = np.meshgrid(np.arange(width) * step, np.arange(height) * step)
    xy = np.stack([(origin_x + np.minimum(origin_x + step, problem.frame.width)) / 2,
                   (origin_y + np.minimum(origin_y + step, problem.frame.height)) / 2], -1)
    xy[start[1], start[0]], xy[end[1], end[0]] = problem.start, problem.end
    z = sample_dem(problem.dem, xy.reshape(-1, 2)).reshape(height, width)
    return np.ascontiguousarray(xy[..., 0]), np.ascontiguousarray(xy[..., 1]), z


def _centerline_might_hit(field, xs, ys, radius):
    """True where the four-cell lower bound does not prove the tower center clears every centerline."""
    slack = math.sqrt(2) / 2 + 0.05
    row0 = np.floor(ys - 0.5).astype(np.int64)
    col0 = np.floor(xs - 0.5).astype(np.int64)
    height, width = field.shape
    lower = np.full(xs.shape, -np.inf)
    found = np.zeros(xs.shape, dtype=bool)
    for dr in (0, 1):
        for dc in (0, 1):
            row, col = row0 + dr, col0 + dc
            inside = (row >= 0) & (row < height) & (col >= 0) & (col < width)
            rr = np.clip(row, 0, height - 1)
            cc = np.clip(col, 0, width - 1)
            gap = np.hypot(cc + 0.5 - xs, rr + 0.5 - ys)
            lower = np.where(inside, np.maximum(lower, field[rr, cc] - gap - slack), lower)
            found |= inside
    return ~(found & (lower > radius + CENTERLINE_RASTER_SLACK_M))


def _nodes_needing_exact(problem, px, py):
    """Coarse nodes whose disk might meet a no-tower polygon or an existing centerline. No Shapely yet."""
    mask = np.zeros(px.shape, np.int8)
    if not problem.no_tower_zones and not problem.existing_lines:
        return mask
    radius = float(problem.constraints.tower_radius_m) + DISTANCE_TOL_M
    xs, ys = px.reshape(-1), py.reshape(-1)
    unsure = np.zeros(xs.shape, dtype=bool)
    for zone in problem.no_tower_zones:
        minx, miny, maxx, maxy = zone.bounds
        unsure |= (xs + radius >= minx) & (xs - radius <= maxx) & (ys + radius >= miny) & (ys - radius <= maxy)
    field = problem.existing_line_distance
    if problem.existing_lines:
        if getattr(field, "ndim", 0) == 2:
            unsure |= _centerline_might_hit(field, xs, ys, radius)
        else:
            for line in problem.existing_lines:
                minx, miny, maxx, maxy = line.bounds
                gap = np.hypot(np.maximum(np.maximum(minx - xs, 0.0), xs - maxx),
                               np.maximum(np.maximum(miny - ys, 0.0), ys - maxy))
                unsure |= gap <= radius
    mask.ravel()[unsure] = 1
    return mask


def _compiled_astar(state, step, width, height, start, end, hops, corridor):
    problem, evaluator = state.problem, state.evaluator
    px, py, pz = _node_points(problem, step, width, height, start, end)
    blocked_distance, missing_distance = evaluator._distance_fields()
    allowed = np.full(px.shape, -1, np.int8)
    costs = np.full(px.shape, np.inf)
    visited = np.zeros(px.shape, np.bool_)
    prev_x = np.full(px.shape, -1, np.int64)
    prev_y = np.full(px.shape, -1, np.int64)
    heap = List.empty_list(types.Tuple((types.float64, types.float64, types.int64, types.int64)))
    edge_cache = Dict.empty(key_type=types.UniTuple(types.int64, 4), value_type=types.int8)
    phase = np.zeros(8, np.int64)
    hold_g = np.zeros(1, np.float64)
    stats = np.zeros(2, np.int64)
    exact_nodes = _nodes_needing_exact(problem, px, py)
    cross_bounds = np.zeros((0, 4), np.float64)
    if not corridor and problem.no_cross_zones:
        cross_bounds = np.array([zone.bounds for zone in problem.no_cross_zones], np.float64)
    profile = getattr(state.adapter, "astar_profile", None)
    if profile is None:
        profile = {"kernel_s": 0.0, "exact_tower_s": 0.0, "exact_span_s": 0.0,
                   "exact_tower": 0, "exact_span": 0, "calls": 0}
        state.adapter.astar_profile = profile
    profile["calls"] += 1
    state.checkpoint()
    while True:
        started = time.perf_counter()
        path, status = _astar_kernel(
            px, py, pz, np.array(start, np.int64), np.array(end, np.int64), hops, corridor,
            problem.constraints.max_span_m + DISTANCE_TOL_M, float(problem.frame.width), float(problem.frame.height),
            blocked_distance, missing_distance, evaluator._dem, evaluator._blocked, float(problem.constraints.tower_radius_m), problem.water_query,
            allowed, costs, visited, prev_x, prev_y, heap, exact_nodes, cross_bounds,
            edge_cache, phase, hold_g, stats)
        profile["kernel_s"] += time.perf_counter() - started
        if status == 1:
            state.checkpoint()
            continue
        if status == 2:
            started = time.perf_counter()
            allowed[phase[6], phase[5]] = state.adapter.tower_allowed(np.array([px[phase[6], phase[5]], py[phase[6], phase[5]]]))
            profile["exact_tower"] += 1
            profile["exact_tower_s"] += time.perf_counter() - started
            continue
        if status == 3:
            started = time.perf_counter()
            ax, ay = px[phase[2], phase[1]], py[phase[2], phase[1]]
            bx, by = px[phase[6], phase[5]], py[phase[6], phase[5]]
            edge_cache[(phase[1], phase[2], phase[5], phase[6])] = np.int8(
                state.evaluator.span_allowed(np.array([ax, ay]), np.array([bx, by])))
            profile["exact_span"] += 1
            profile["exact_span_s"] += time.perf_counter() - started
            continue
        break
    state.checkpoint()
    state.adapter.node_checks += int(stats[1])
    state.count("astar_expanded_nodes", int(stats[0]))
    return None if not path else np.array([[px[y, x], py[y, x]] for x, y in path])


def astar_grid(shape, start, end, *, allowed, distance, edge_allowed=lambda a, b: True,
               neighbors=None, checkpoint=None, expanded=None):
    height, width = shape
    if not (0 <= start[0] < width and 0 <= start[1] < height and 0 <= end[0] < width and 0 <= end[1] < height):
        return None
    heap = [(distance(start, end), 0., *start)]
    previous, costs, visited = {}, {start: 0.}, set()
    fixed = {start, end}
    while heap:
        _, current, x, y = heapq.heappop(heap)
        node = (x, y)
        if node in visited:
            continue
        visited.add(node)
        if checkpoint is not None and len(visited) % 64 == 0:
            checkpoint()
        if expanded is not None:
            expanded()
        if node == end:
            path = [node]
            while node in previous:
                node = previous[node]
                path.append(node)
            return path[::-1]
        candidates = neighbors(node) if neighbors else ((x + dx, y + dy) for dx, dy in DIRECTIONS)
        for target in candidates:
            nx, ny = target
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            if target not in fixed and not allowed(target):
                continue
            if not edge_allowed(node, target):
                continue
            tentative = current + distance(node, target)
            if tentative + 1e-12 < costs.get(target, math.inf):
                costs[target], previous[target] = tentative, node
                heapq.heappush(heap, (tentative + distance(target, end), tentative, nx, ny))
    return None


def metric_astar(state, step, *, corridor=False):
    problem = state.problem
    cache_key = ("corridor", step) if corridor else step
    if cache_key in state.planner_paths:
        state.count("astar_cache_hits")
        path = state.planner_paths[cache_key]
        return None if path is None else path.copy()
    width, height = math.ceil(problem.frame.width / step), math.ceil(problem.frame.height / step)
    start = (min(width - 1, int(problem.start[0] // step)), min(height - 1, int(problem.start[1] // step)))
    end = (min(width - 1, int(problem.end[0] // step)), min(height - 1, int(problem.end[1] // step)))
    state.count("astar_attempts")
    if start == end:
        span = float(np.linalg.norm(problem.end - problem.start))
        connected = 0 < span <= problem.constraints.max_span_m + DISTANCE_TOL_M if corridor else state.evaluator.span_allowed(problem.start, problem.end)
        result = np.vstack([problem.start, problem.end]) if connected else None
        state.planner_paths[cache_key] = None if result is None else result.copy()
        state.count("astar_failures" if result is None else "astar_successes")
        return result
    hops = min(max(width, height), math.ceil(problem.constraints.max_span_m / step) + 1)
    # 包围盒和中心线下界只决定要不要暂停。精确判断仍是原来的塔基和档距谓词。
    if type(state.evaluator) is CompiledRouteEvaluator:
        result = _compiled_astar(state, step, width, height, start, end, hops, corridor)
        state.planner_paths[cache_key] = None if result is None else result.copy()
        state.count("astar_failures" if result is None else "astar_successes")
        return result
    points, valid = {}, {}

    def point(node):
        if node not in points:
            if node == start:
                xy = problem.start
            elif node == end:
                xy = problem.end
            else:
                origin = np.array(node) * step
                xy = (origin + np.minimum(origin + step, [problem.frame.width, problem.frame.height])) / 2
            points[node] = np.r_[xy, sample_dem(problem.dem, np.asarray(xy).reshape(1, 2))[0]]
        return points[node]

    def allowed(node):
        if node not in valid:
            valid[node] = state.adapter.tower_allowed(point(node)[:2])
        return valid[node]

    @lru_cache(maxsize=None)
    def distance(a, b):
        return float(np.linalg.norm(point(a) - point(b)))

    def neighbors(node):
        for dx, dy in DIRECTIONS:
            for hop in range(1, hops + 1):
                target = (node[0] + dx * hop, node[1] + dy * hop)
                if not (0 <= target[0] < width and 0 <= target[1] < height):
                    break
                yield target

    def edge_allowed(a, b):
        start_point, end_point = point(a)[:2], point(b)[:2]
        if corridor:
            return 0 < float(np.linalg.norm(end_point - start_point)) <= problem.constraints.max_span_m + DISTANCE_TOL_M
        return state.evaluator.span_allowed(start_point, end_point)

    path = astar_grid((height, width), start, end, allowed=allowed, distance=distance,
        edge_allowed=edge_allowed,
        neighbors=neighbors, checkpoint=state.checkpoint, expanded=lambda: state.count("astar_expanded_nodes"))
    if path is None:
        state.planner_paths[cache_key] = None
        state.count("astar_failures")
        return None
    state.count("astar_successes")
    result = np.array([point(node)[:2] for node in path])
    state.planner_paths[cache_key] = result.copy()
    return result


def append_astar_seeds(initial, state):
    config, bounds = state.config, initial.bounds
    window = state.budget.window("initialization", max(0, config.pilot.initialization_budget_factor * config.popsize
                                                      - len(state.budget.records)))
    added = []
    seen = {route.towers.tobytes() for route, _ in initial.candidates}
    for multiplier in state.core.astar_scales:
        if not window.remaining:
            break
        state.checkpoint("正在生成多尺度 DEM 三维 A* 种子")
        path = metric_astar(state, config.navigation_step_m * multiplier, corridor=True)
        if path is None:
            continue
        candidate = state.score(state.adapter.route(path), window)
        if candidate is None:
            break
        if not candidate.evaluation.is_feasible:
            state.count("astar_infeasible_seeds")
            added.append(candidate)
            continue
        def score(route):
            value = state.score(route, window)
            return None if value is None else value.evaluation
        route, _ = prune_reference(candidate.route, candidate.evaluation, score, state.problem)
        candidate = state.lookup(route)
        if candidate.key in seen:
            state.count("astar_duplicate_seeds")
            continue
        seen.add(candidate.key)
        state.count("astar_unique_feasible_seeds")
        added.append(candidate)
    feasible = [c for c in added if c.evaluation.is_feasible]
    if feasible:
        bounds.upper = bounds.initial_upper = max(bounds.upper, max(len(c.route.towers) for c in feasible))
    if added:
        initial.population = select_population(initial.population + [Individual(c.route.towers, c.evaluation.objectives,
                                                c.evaluation.violation) for c in added], config.popsize)
        initial.candidates.extend((c.route, c.evaluation) for c in added)
