"""PILOT's single-tree RRT flow, with continuous metric geometry callbacks.

Source: frozen path_planners.py::_rrt_path and _build_astar_rrt_population.
The coarse-cell rounding, legacy encoding and A* fallback are deliberately absent.
"""

import math
import time

import numpy as np
from numba import njit

from modeling.routing.compiled_geometry import _placeable, span_misses_zones
from modeling.routing.existing_lines import CENTERLINE_RASTER_SLACK_M
from modeling.routing.geometry import DISTANCE_TOL_M
from ..initialization import prune_reference
from .astar import _fma, _length2, _norm2


def corridor_extension_allowed(evaluator, points, target, *, fixed_endpoint=False):
    """Initialization growth: a new tower must be placeable and the step stays within max span."""
    points = np.asarray(points, dtype=float)
    target = np.asarray(target, dtype=float)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 1 or target.shape != (2,):
        raise ValueError("path prefix and target must contain 2D coordinates")
    if not (0 < np.linalg.norm(target - points[-1]) <= evaluator.problem.constraints.max_span_m + DISTANCE_TOL_M):
        return False
    if fixed_endpoint:
        if not np.array_equal(target, evaluator.problem.end):
            raise ValueError("fixed extension must end at the configured connection point")
        return True
    return bool(evaluator.tower_allowed(target))


def _backtrack(nodes, parents, index):
    path = []
    while index >= 0:
        path.append(nodes[index])
        index = parents[index]
    return np.asarray(path[::-1], dtype=float)


def rrt_path(start, end, upper, *, max_iters, goal_bias, min_step, max_step,
             python_rng, numpy_rng, sample_free, extension_allowed, checkpoint=None, stats=None,
             extension_requires_prefix=True):
    # Keep the tree in contiguous storage.  The old list representation rebuilt
    # a NumPy array from every node on every iteration before the nearest-node
    # reduction, which copied the whole tree repeatedly.
    start, end, upper = (np.asarray(value, dtype=float) for value in (start, end, upper))
    nodes = np.empty((max_iters + 2, 2), dtype=float)
    parents = np.empty(max_iters + 2, dtype=np.int64)
    nodes[0] = start
    parents[0] = -1
    node_count = 1
    for iteration in range(max_iters):
        if checkpoint is not None and iteration % 64 == 0:
            checkpoint()
        if stats is not None:
            stats["rrt_iterations"] += 1
        target = end if python_rng.random() < goal_bias else sample_free()
        if target is None:
            continue
        target = np.asarray(target, dtype=float)
        nearest_idx = int(np.argmin(np.sum((nodes[:node_count] - target) ** 2, axis=1)))
        nearest = nodes[nearest_idx]
        direction = target - nearest
        distance = float(np.linalg.norm(direction))
        if distance <= 1e-8:
            continue
        extend = float(numpy_rng.uniform(min_step, max_step))
        new_pt = np.clip(nearest + direction / distance * min(extend, distance), 0, upper)
        if np.linalg.norm(new_pt - nearest) <= 1e-8:
            continue
        # Corridor growth only validates the last edge. Avoid rebuilding the
        # complete parent chain for every attempted node; the full chain is
        # needed only after a route reaches the fixed endpoint.
        prefix = (_backtrack(nodes[:node_count], parents[:node_count], nearest_idx)
                  if extension_requires_prefix else nodes[nearest_idx:nearest_idx + 1])
        if np.array_equal(new_pt, end):
            if extension_allowed(prefix, end, fixed_endpoint=True):
                return np.vstack([prefix, end])
            continue
        if not extension_allowed(prefix, new_pt):
            continue
        nodes[node_count] = new_pt
        parents[node_count] = nearest_idx
        new_idx = node_count
        node_count += 1
        if np.linalg.norm(new_pt - end) <= max_step and extension_allowed(
                np.vstack([prefix, new_pt]), end, fixed_endpoint=True):
            nodes[node_count] = end
            parents[node_count] = new_idx
            node_count += 1
            return _backtrack(nodes[:node_count], parents[:node_count], node_count - 1)
    return None


# random.Random 与 RandomState 都是 MT19937；state 为 624 个字加当前位置，两者的 [0, 1) 双精度取法相同。
@njit(cache=True, nogil=True)
def _mt_random(state):
    words = np.empty(2, np.int64)
    for k in range(2):
        if state[624] >= 624:
            for i in range(624):
                y = (state[i] & 0x80000000) | (state[(i + 1) % 624] & 0x7fffffff)
                state[i] = state[(i + 397) % 624] ^ (y >> 1) ^ (0x9908b0df if y & 1 else 0)
            state[624] = 0
        y = state[state[624]]
        state[624] += 1
        y ^= y >> 11
        y ^= (y << 7) & 0x9d2c5680
        y ^= (y << 15) & 0xefc60000
        words[k] = y ^ (y >> 18)
    return ((words[0] >> 5) * 67108864.0 + (words[1] >> 6)) / 9007199254740992.0


@njit(cache=True, nogil=True)
def _extension_allowed(nodes, parents, last, tx, ty, fixed, corridor, max_span, frame_w, frame_h, min_gap,
                       max_turn, blocked_distance, missing_distance, dem, blocked, radius, water):
    """corridor_extension_allowed or RouteEvaluator.extension_allowed for the tree chain ending at `last`."""
    ax, ay = nodes[last, 0], nodes[last, 1]
    if corridor:
        length = _norm2(tx - ax, ty - ay)
        return 0 < length <= max_span and (fixed or _placeable(
            blocked_distance, missing_distance, dem, blocked, tx, ty, radius, water))
    if not (math.isfinite(ax) and math.isfinite(ay) and math.isfinite(tx) and math.isfinite(ty)
            and ax >= 0 and ay >= 0 and tx >= 0 and ty >= 0
            and ax <= frame_w and ay <= frame_h and tx <= frame_w and ty <= frame_h):
        return False
    if not 0 < _length2(tx - ax, ty - ay) <= max_span * max_span:
        return False
    if not fixed:
        if not _placeable(blocked_distance, missing_distance, dem, blocked, tx, ty, radius, water):
            return False
        if min_gap > 0:
            index = last
            while index > 0:
                if _length2(nodes[index, 0] - tx, nodes[index, 1] - ty) < min_gap * min_gap:
                    return False
                index = parents[index]
    if last > 0:
        px, py = ax - nodes[parents[last], 0], ay - nodes[parents[last], 1]
        cx, cy = tx - ax, ty - ay
        tiny = np.finfo(np.float64).tiny
        pn, cn = max(_norm2(px, py), tiny), max(_norm2(cx, cy), tiny)
        px, py, cx, cy = px / pn, py / pn, cx / cn, cy / cn
        if math.atan2(abs(px * cy - py * cx), _fma(py, cy, px * cx)) - max_turn > 1e-12:
            return False
    return True


@njit(cache=True, nogil=True)
def _trace(trace, cursor, code, x, y, accepted, parent_x, parent_y, fixed):
    if trace.shape[0] == 0:
        return
    index = cursor[0]
    if index >= trace.shape[0]:
        return
    trace[index, 0] = code
    trace[index, 1] = x
    trace[index, 2] = y
    trace[index, 3] = accepted
    trace[index, 4] = parent_x
    trace[index, 5] = parent_y
    trace[index, 6] = fixed
    cursor[0] = index + 1


@njit(cache=True, nogil=True)
def _point_needs_exact(x, y, zone_bounds, line_field, radius, cell_slack, line_margin, force_line):
    """True when a box or centerline lower bound cannot prove the tower clear of vector constraints."""
    limit = radius + 1e-9
    for index in range(zone_bounds.shape[0]):
        minx, miny, maxx, maxy = zone_bounds[index, 0], zone_bounds[index, 1], zone_bounds[index, 2], zone_bounds[index, 3]
        dx = minx - x if x < minx else (x - maxx if x > maxx else 0.)
        dy = miny - y if y < miny else (y - maxy if y > maxy else 0.)
        if math.hypot(dx, dy) <= limit:
            return True
    if force_line:
        return True
    height, width = line_field.shape
    if height == 0 or width == 0:
        return False
    row0, col0 = int(math.floor(y - 0.5)), int(math.floor(x - 0.5))
    lower, found = -np.inf, False
    for dr in range(2):
        for dc in range(2):
            row, col = row0 + dr, col0 + dc
            if 0 <= row < height and 0 <= col < width:
                gap = math.hypot(col + 0.5 - x, row + 0.5 - y)
                lower = max(lower, float(line_field[row, col]) - gap - cell_slack)
                found = True
    if not found:
        return True
    return not (lower > limit + line_margin)


@njit(cache=True, nogil=True)
def _span_needs_exact(ax, ay, tx, ty, cross_bounds):
    """True when the segment box meets a no-cross box, including a shared boundary."""
    minx = ax if ax < tx else tx
    maxx = tx if ax < tx else ax
    miny = ay if ay < ty else ty
    maxy = ty if ay < ty else ay
    for index in range(cross_bounds.shape[0]):
        if (maxx >= cross_bounds[index, 0] and minx <= cross_bounds[index, 2]
                and maxy >= cross_bounds[index, 1] and miny <= cross_bounds[index, 3]):
            return True
    return False


@njit(cache=True, nogil=True)
def _steer(nodes, counts, numpy_state, tx, ty, hold, phase_state, min_step, max_step, frame_w, frame_h):
    """Nearest node and clipped step. Returns 0 when this iteration grows no candidate.

    The step length is drawn only after a positive separation, matching rrt_path.
    """
    nearest, best = 0, np.inf
    for index in range(counts[0]):
        value = _length2(nodes[index, 0] - tx, nodes[index, 1] - ty)
        if value < best:
            nearest, best = index, value
    ax, ay = nodes[nearest, 0], nodes[nearest, 1]
    dx, dy = tx - ax, ty - ay
    distance = _norm2(dx, dy)
    if distance <= 1e-8:
        return 0
    extend = min_step + (max_step - min_step) * _mt_random(numpy_state)
    step = min(extend, distance)
    hold[2] = min(max(ax + dx / distance * step, 0.), frame_w)
    hold[3] = min(max(ay + dy / distance * step, 0.), frame_h)
    if _norm2(hold[2] - ax, hold[3] - ay) <= 1e-8:
        return 0
    phase_state[3] = nearest
    return 1


@njit(cache=True, nogil=True)
def _queue_extension(nodes, parents, counts, last, tx, ty, fixed, corridor, max_span, frame_w, frame_h, min_gap,
                     max_turn, blocked_distance, missing_distance, dem, blocked, radius, water, zone_bounds, span_geometry,
                     line_field, cell_slack, line_margin, force_line, phase_state, hold, trace, cursor, waiting):
    """1 pauses for an exact answer, 2 rejects, 3 accepts. Edge checks follow adapter.extension_allowed."""
    ax, ay = nodes[last, 0], nodes[last, 1]
    if not corridor:
        counts[2] += 1
    cross_bounds, span_field, clearance = span_geometry
    span_exact = (not corridor) and _span_needs_exact(ax, ay, tx, ty, cross_bounds)
    tower_exact = (not fixed) and _point_needs_exact(tx, ty, zone_bounds, line_field, radius, cell_slack, line_margin, force_line)
    if not span_exact and not fixed and not _placeable(blocked_distance, missing_distance, dem, blocked, tx, ty, radius, water):
        _trace(trace, cursor, 2, tx, ty, 0, ax, ay, 0)
        return 2
    proven_clear = False
    if span_exact:
        if not _extension_allowed(nodes, parents, last, tx, ty, fixed, corridor, max_span, frame_w, frame_h,
                                  min_gap, max_turn, blocked_distance, missing_distance, dem, blocked, radius, water):
            _trace(trace, cursor, 2, tx, ty, 0, ax, ay, 1 if fixed else 0)
            return 2
        proven_clear = span_misses_zones(span_field, ax, ay, tx, ty, clearance)
        span_exact = not proven_clear
    if span_exact or tower_exact:
        hold[2], hold[3] = tx, ty
        phase_state[0] = waiting
        # Bit 4 means the prefix and span passed and only the target tower needs an exact answer.
        phase_state[6] = int(tower_exact) + 2 * int(span_exact) + 4 * int(proven_clear)
        return 1
    ok = proven_clear or _extension_allowed(nodes, parents, last, tx, ty, fixed, corridor, max_span, frame_w, frame_h, min_gap,
                            max_turn, blocked_distance, missing_distance, dem, blocked, radius, water)
    _trace(trace, cursor, 2, tx, ty, 1 if ok else 0, ax, ay, 1 if fixed else 0)
    return 3 if ok else 2


@njit(cache=True, nogil=True)
def _rrt_kernel(nodes, parents, counts, python_state, numpy_state, phase_state, hold, verdict, stop, end, upper,
                goal_bias, min_step, max_step, free_attempts, corridor, max_span, min_gap, max_turn,
                blocked_distance, missing_distance, dem, blocked, radius, water, zone_bounds, span_geometry, line_field,
                cell_slack, line_margin, force_line, trace, cursor):
    """Continue rrt_path until `stop`, a path, or an exact-check pause.

    phase_state is [phase, iteration, attempt, nearest, new_index, counted_through].
    A non-zero phase is waiting for `verdict` and must resume without drawing new samples.
    Returns the connected node index, or -1, and how many iterations this call started.
    """
    ex, ey, frame_w, frame_h = end[0], end[1], upper[0], upper[1]
    started = 0
    while True:
        phase = phase_state[0]
        if phase == 11 or phase == 12 or phase == 21:
            last = phase_state[3] if phase != 21 else phase_state[4]
            if verdict == 0:
                phase_state[0] = 0
                phase_state[1] += 1
                continue
            if phase == 21 or (phase == 11 and hold[2] == ex and hold[3] == ey):
                phase_state[0] = 0
                return last, started
            new = counts[0]
            nodes[new, 0], nodes[new, 1], parents[new] = hold[2], hold[3], phase_state[3]
            counts[0] = new + 1
            phase_state[4] = new
            if _norm2(hold[2] - ex, hold[3] - ey) <= max_step:
                goal = _queue_extension(nodes, parents, counts, new, ex, ey, True, corridor, max_span, frame_w,
                    frame_h, min_gap, max_turn, blocked_distance, missing_distance, dem, blocked, radius, water,
                    zone_bounds, span_geometry, line_field, cell_slack, line_margin, force_line, phase_state, hold,
                    trace, cursor, 21)
                if goal == 1:
                    return -1, started
                if goal == 3:
                    phase_state[0] = 0
                    return new, started
            phase_state[0] = 0
            phase_state[1] += 1
            continue
        if phase == 2:
            phase_state[0] = 10 if verdict else 1
            if verdict == 0:
                phase_state[2] += 1
            continue
        if phase == 1:
            found = False
            while phase_state[2] < free_attempts:
                tx = frame_w * _mt_random(python_state)
                ty = frame_h * _mt_random(python_state)
                counts[1] += 1
                attempt = phase_state[2]
                if not _placeable(blocked_distance, missing_distance, dem, blocked, tx, ty, radius, water):
                    _trace(trace, cursor, 1, tx, ty, 0, np.nan, np.nan, 0)
                    phase_state[2] = attempt + 1
                    continue
                if _point_needs_exact(tx, ty, zone_bounds, line_field, radius, cell_slack, line_margin, force_line):
                    hold[0], hold[1] = tx, ty
                    phase_state[0] = 2
                    return -1, started
                _trace(trace, cursor, 1, tx, ty, 1, np.nan, np.nan, 0)
                hold[0], hold[1] = tx, ty
                found = True
                break
            if not found:
                phase_state[0] = 0
                phase_state[1] += 1
                continue
            phase_state[0] = 10
            continue
        if phase == 10:
            if _steer(nodes, counts, numpy_state, hold[0], hold[1], hold, phase_state, min_step, max_step, frame_w, frame_h) == 0:
                phase_state[0] = 0
                phase_state[1] += 1
                continue
            fixed = hold[2] == ex and hold[3] == ey
            result = _queue_extension(nodes, parents, counts, phase_state[3], hold[2], hold[3], fixed, corridor,
                max_span, frame_w, frame_h, min_gap, max_turn, blocked_distance, missing_distance, dem, blocked, radius, water,
                zone_bounds, span_geometry, line_field, cell_slack, line_margin, force_line, phase_state, hold, trace,
                cursor, 12 if corridor else 11)
            if result == 1:
                return -1, started
            if result == 2:
                phase_state[0] = 0
                phase_state[1] += 1
                continue
            if fixed:
                phase_state[0] = 0
                return phase_state[3], started
            new = counts[0]
            nodes[new, 0], nodes[new, 1], parents[new] = hold[2], hold[3], phase_state[3]
            counts[0] = new + 1
            phase_state[4] = new
            if _norm2(hold[2] - ex, hold[3] - ey) <= max_step:
                goal = _queue_extension(nodes, parents, counts, new, ex, ey, True, corridor, max_span, frame_w,
                    frame_h, min_gap, max_turn, blocked_distance, missing_distance, dem, blocked, radius, water,
                    zone_bounds, span_geometry, line_field, cell_slack, line_margin, force_line, phase_state, hold,
                    trace, cursor, 21)
                if goal == 1:
                    return -1, started
                if goal == 3:
                    phase_state[0] = 0
                    return new, started
            phase_state[0] = 0
            phase_state[1] += 1
            continue
        if phase_state[1] >= stop:
            return -1, started
        if phase_state[5] == phase_state[1]:
            phase_state[5] = phase_state[1] + 1
            started += 1
        if _mt_random(python_state) < goal_bias:
            hold[0], hold[1] = ex, ey
            phase_state[0] = 10
        else:
            phase_state[2] = 0
            phase_state[0] = 1


def _exact_resume(evaluator, nodes, parents, phase_state, hold, end, trace, cursor):
    """Answer one paused check with the same predicate rrt_path would call, then record it."""
    phase = int(phase_state[0])
    back = 0.0
    if phase == 2:
        point = hold[:2].copy()
        started = time.perf_counter()
        ok = bool(evaluator.tower_allowed(point))
        elapsed = time.perf_counter() - started
        _trace(trace, cursor, 1, point[0], point[1], 1.0 if ok else 0.0, np.nan, np.nan, 0.0)
        return ok, "tower", elapsed, back
    if phase == 12 or phase_state[6] & 4:
        parent = nodes[int(phase_state[3])]
        started = time.perf_counter()
        if phase == 12:
            ok = corridor_extension_allowed(evaluator, parent.reshape(1, 2), hold[2:4].copy(), fixed_endpoint=False)
        else:
            ok = bool(evaluator.tower_allowed(hold[2:4]))
        elapsed = time.perf_counter() - started
        _trace(trace, cursor, 2, hold[2], hold[3], 1.0 if ok else 0.0, parent[0], parent[1], 0.0)
        return ok, "tower", elapsed, back
    last = int(phase_state[3] if phase == 11 else phase_state[4])
    fixed = phase == 21 or (hold[2] == end[0] and hold[3] == end[1])
    target = np.asarray(end if fixed else hold[2:4], dtype=float)
    started = time.perf_counter()
    prefix = _backtrack(nodes, parents, last)
    back = time.perf_counter() - started
    started = time.perf_counter()
    ok = bool(evaluator.extension_allowed(prefix, target, fixed_endpoint=fixed))
    elapsed = time.perf_counter() - started
    parent = nodes[last]
    _trace(trace, cursor, 2, float(target[0]), float(target[1]), 1.0 if ok else 0.0, parent[0], parent[1], 1.0 if fixed else 0.0)
    return ok, "extension", elapsed, back


def compiled_rrt_path(adapter, upper, *, max_iters, goal_bias, min_step, max_step, free_attempts, corridor,
                      checkpoint=None, stats=None, trace=None):
    """rrt_path compiled. A box or centerline bound only skips an exact check; it never accepts a vector hit."""
    problem, evaluator = adapter.problem, adapter.evaluator
    constraints = problem.constraints
    blocked_distance, missing_distance = evaluator._distance_fields()
    version, words, gauss = adapter.python_rng.getstate()
    python_state = np.array(words, np.int64)
    name, keys, position, has_gauss, cached = adapter.numpy_rng.get_state()
    numpy_state = np.append(keys.astype(np.int64), position)
    nodes = np.empty((max_iters + 2, 2), dtype=float)
    parents = np.empty(max_iters + 2, dtype=np.int64)
    nodes[0], parents[0] = problem.start, -1
    counts = np.array([1, 0, 0], np.int64)
    # phase, iteration, free-sample attempt, nearest, inserted node, next uncounted iteration, pause reason
    phase_state = np.zeros(7, np.int64)
    hold = np.empty(4, dtype=float)
    zone_bounds = np.array([zone.bounds for zone in problem.no_tower_zones], dtype=np.float64).reshape(-1, 4)
    cross_bounds = np.empty((0, 4), np.float64) if corridor else problem.span_exclusion_bounds
    # A polygon-only distance field cannot certify the clearance to an existing wire.
    span_field = problem.span_zone_distance if not corridor and not problem.check_parallel_lines else None
    # An enclosing disk widened by the cluster setback is safe for the entire raw polygon union.
    clearance = problem.highrise_clearance_m if problem.building_cluster_zones else 0.
    span_geometry = (cross_bounds, np.empty((0, 0), np.float32) if span_field is None else span_field, clearance)
    field = problem.existing_line_distance
    force_line = bool(problem.existing_lines) and not (getattr(field, "ndim", 0) == 2)
    line_field = np.zeros((0, 0), np.float32) if force_line or getattr(field, "ndim", 0) != 2 else np.asarray(field)
    cell_slack = math.sqrt(2) / 2 + 0.05
    line_margin = CENTERLINE_RASTER_SLACK_M
    if trace is None:
        trace = np.zeros((0, 7), dtype=float)
    cursor = np.zeros(1, np.int64)
    found, verdict, started_total = -1, 0, 0
    profile = adapter.rrt_profile
    profile["calls"] += 1
    try:
        while phase_state[0] != 0 or phase_state[1] < max_iters:
            if phase_state[0] == 0 and checkpoint is not None and int(phase_state[1]) % 64 == 0:
                checkpoint()
            stop = min((int(phase_state[1]) // 64) * 64 + 64, max_iters)
            started_at = time.perf_counter()
            found, started = _rrt_kernel(
                nodes, parents, counts, python_state, numpy_state, phase_state, hold, verdict, stop,
                np.asarray(problem.end, dtype=float), np.asarray(upper, dtype=float), goal_bias, min_step, max_step,
                free_attempts, corridor, constraints.max_span_m + DISTANCE_TOL_M,
                2 * constraints.tower_radius_m - DISTANCE_TOL_M, math.radians(constraints.max_turn_deg),
                blocked_distance, missing_distance, evaluator._dem, evaluator._blocked, float(constraints.tower_radius_m), problem.water_query,
                zone_bounds, span_geometry, line_field, cell_slack, line_margin, force_line, trace, cursor)
            profile["kernel_s"] += time.perf_counter() - started_at
            started_total += int(started)
            if phase_state[0] == 0:
                if found >= 0:
                    break
                verdict = 0
                continue
            ok, kind, elapsed, back = _exact_resume(evaluator, nodes, parents, phase_state, hold, problem.end, trace, cursor)
            profile["backtrack_s"] += back
            reason = 1 if kind == "tower" else int(phase_state[6])
            if reason & 1:
                profile["exact_tower"] += 1
            if reason & 2:
                profile["exact_extension"] += 1
            if reason & 2:
                profile["exact_extension_s"] += elapsed
            elif reason & 1:
                profile["exact_tower_s"] += elapsed
            verdict = 1 if ok else 0
    finally:
        adapter.python_rng.setstate((version, tuple(int(word) for word in python_state), gauss))
        adapter.numpy_rng.set_state((name, numpy_state[:624].astype(np.uint32), int(numpy_state[624]), has_gauss, cached))
        adapter.node_checks += int(counts[1])
        adapter.edge_checks += int(counts[2])
        if stats is not None:
            stats["rrt_iterations"] += started_total
    if found < 0:
        return None
    started_at = time.perf_counter()
    path = np.vstack([_backtrack(nodes, parents, found), problem.end])
    profile["backtrack_s"] += time.perf_counter() - started_at
    return path


def append_rrt_seeds(initial, adapter, config, window, *, checkpoint=None):
    """Add bounded, fully evaluated unique seeds without old fixed-count encoding."""
    cfg, problem = config.pilot, adapter.problem
    upper = np.array([problem.frame.width, problem.frame.height], dtype=float)
    limit = problem.constraints.max_span_m
    stats = {name: 0 for name in ("rrt_attempts", "rrt_iterations", "rrt_successes",
        "rrt_unique_feasible_seeds", "rrt_duplicate_seeds", "rrt_infeasible_seeds")}
    stats.update(rrt_removed_towers=0, rrt_towers_before=[], rrt_towers_after=[])
    target = min(max(config.popsize - len(initial.routes), 0),
                 max(cfg.rrt_seed_min, min(cfg.rrt_seed_max, config.popsize // cfg.rrt_population_divisor)))
    attempts = max(target * cfg.rrt_attempt_factor, cfg.rrt_min_attempts)
    seen = {route.towers.tobytes() for route in initial.routes}

    def sample_free():
        for _ in range(cfg.rrt_free_sample_attempts):
            point = np.array([adapter.python_rng.uniform(0, size) for size in upper])
            if adapter.tower_allowed(point):
                return point
        return None

    while stats["rrt_unique_feasible_seeds"] < target and stats["rrt_attempts"] < attempts:
        capped = window.budget.total_limit is not None and len(window.budget.records) >= window.budget.total_limit
        if window.used >= window.limit or capped:
            break
        stats["rrt_attempts"] += 1
        path = rrt_path(problem.start, problem.end, upper,
            max_iters=cfg.rrt_iterations_per_span * (initial.lower + 1), goal_bias=cfg.rrt_goal_bias,
            min_step=cfg.rrt_min_step_ratio * limit, max_step=limit,
            python_rng=adapter.python_rng, numpy_rng=adapter.numpy_rng, sample_free=sample_free,
            extension_allowed=lambda path, target, fixed_endpoint=False: corridor_extension_allowed(
                adapter.evaluator, path, target, fixed_endpoint=fixed_endpoint),
            checkpoint=checkpoint, stats=stats, extension_requires_prefix=False)
        if path is None:
            continue
        stats["rrt_successes"] += 1
        route = adapter.route(path)
        signature = route.towers.tobytes()
        if signature in seen:
            stats["rrt_duplicate_seeds"] += 1
            continue
        seen.add(signature)
        checked = window.evaluate(route)
        if checked is None:
            break
        if not checked.is_feasible:
            stats["rrt_infeasible_seeds"] += 1
            continue
        before = len(route.towers)
        if cfg.initialization_mode != "legacy":
            route, checked = prune_reference(route, checked, window.evaluate, problem)
            signature = route.towers.tobytes()
            if signature in {item.towers.tobytes() for item in initial.routes}:
                stats["rrt_duplicate_seeds"] += 1
                continue
        stats["rrt_removed_towers"] += before - len(route.towers)
        stats["rrt_towers_before"].append(before)
        stats["rrt_towers_after"].append(len(route.towers))
        initial.routes.append(route)
        initial.upper = max(initial.upper, len(route.towers))
        initial.valid_references += 1
        stats["rrt_unique_feasible_seeds"] += 1
    return {**stats, "node_checks": adapter.node_checks, "edge_checks": adapter.edge_checks}
