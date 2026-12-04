"""Unique planar contacts with each existing-line record, independent of its raster buffer."""

import numpy as np
from numba import njit
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import linemerge

# Group nearby segments to reject a whole group before testing individual bounds.
BLOCK = 32
ORIENTATION_ERROR = 8 * np.finfo(np.float64).eps


def _parts(geometry):
    if geometry.is_empty:
        return
    if hasattr(geometry, "geoms"):
        for item in geometry.geoms:
            yield from _parts(item)
    else:
        yield geometry


def _overlap_runs(parts):
    # GEOS nodes the linear intersection at vertices of either input.
    runs = list(_parts(linemerge(MultiLineString(parts))))
    if len(runs) < 3:
        return runs
    endpoints = {}
    for i, run in enumerate(runs):
        coords = run.coords
        for end, adjacent in ((coords[0], coords[1]), (coords[-1], coords[-2])):
            endpoints.setdefault(end, []).append((i, adjacent))
    # line_merge stops at branches. A straight overlap through a junction
    # is still one run when both polylines also share a side branch.
    groups = list(range(len(runs)))
    for end, incident in endpoints.items():
        if len(incident) < 3:
            continue
        for j, (i, before) in enumerate(incident):
            for k, after in incident[j + 1:]:
                if groups[i] != groups[k] and Point(end).intersects(LineString((before, after))):
                    old, new = groups[k], groups[i]
                    groups = [new if group == old else group for group in groups]
    grouped = {}
    for group, run in zip(groups, runs):
        grouped.setdefault(group, []).append(run)
    return [items[0] if len(items) == 1 else linemerge(MultiLineString(items)) for items in grouped.values()]


def _contacts(route, line):
    points, overlaps = [], []
    for part in _parts(route.intersection(line)):
        if part.geom_type == "Point":
            points.append(part)
        else:
            overlaps.append(part)
    if len(overlaps) > 1:
        overlaps = _overlap_runs(overlaps)
    return points, overlaps


def reference_crossings(points, lines, *, markers=False, sources=()):
    route = LineString(points)
    count, locations = 0, []
    for index, line in enumerate(lines):
        singles, overlaps = _contacts(route, line)
        count += len(singles) + len(overlaps)
        if markers:
            singles.extend(part.interpolate(0.5, normalized=True) for part in overlaps)
            source = sources[index] if sources else None
            locations.extend({"x": p.x, "y": p.y, **(source or {})} for p in singles)
    return locations if markers else count


@njit(cache=True)
def _side(ax, ay, bx, by, px, py):
    left, right = (bx - ax) * (py - ay), (by - ay) * (px - ax)
    det = left - right
    error = ORIENTATION_ERROR * (abs(left) + abs(right)) + np.finfo(np.float64).tiny
    return 1 if det > error else (-1 if det < -error else 0)


@njit(cache=True)
def _classify(ax, ay, bx, by, segment):
    cx, cy, dx, dy = segment[4:]
    a, b = _side(ax, ay, bx, by, cx, cy), _side(ax, ay, bx, by, dx, dy)
    c, d = _side(cx, cy, dx, dy, ax, ay), _side(cx, cy, dx, dy, bx, by)
    if a * b > 0 or c * d > 0:
        return 0
    return 1 if a * b < 0 and c * d < 0 else -1


@njit(cache=True)
def _meets(bounds, xmin, ymin, xmax, ymax):
    return xmin <= bounds[2] and ymin <= bounds[3] and xmax >= bounds[0] and ymax >= bounds[1]


@njit(cache=True)
def _route_count(points, segments, blocks, simple):
    total = 0
    inc_x = dec_x = inc_y = dec_y = True
    for i in range(len(points) - 1):
        ax, ay = points[i]
        bx, by = points[i + 1]
        inc_x &= ax < bx
        dec_x &= ax > bx
        inc_y &= ay < by
        dec_y &= ay > by
        xmin, ymin, xmax, ymax = min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)
        for group in range(len(blocks)):
            if not _meets(blocks[group], xmin, ymin, xmax, ymax):
                continue
            for j in range(group * BLOCK, min((group + 1) * BLOCK, len(segments))):
                if _meets(segments[j], xmin, ymin, xmax, ymax):
                    hit = _classify(ax, ay, bx, by, segments[j])
                    if hit < 0:
                        return -1
                    total += hit
    # A strictly monotone route and simple existing lines cannot count a
    # proper intersection twice within one line ID. Otherwise use GEOS.
    if total > 1 and not (simple and (inc_x or dec_x or inc_y or dec_y)):
        return -1
    return total


@njit(cache=True)
def _batch_counts(points, tower_counts, segments, blocks, simple):
    result = np.empty(len(points), dtype=np.int64)
    for i in range(len(points)):
        result[i] = _route_count(points[i, :tower_counts[i] + 2], segments, blocks, simple)
    return result


class LineCrossingIndex:
    def __init__(self, lines):
        self.lines = lines
        self.simple = all(line.is_simple for line in lines)
        coordinates = [np.asarray(part.coords) for line in lines for part in _parts(line)]
        ends = np.concatenate([np.column_stack((p[:-1], p[1:])) for p in coordinates])
        lo = np.minimum(ends[:, :2], ends[:, 2:])
        hi = np.maximum(ends[:, :2], ends[:, 2:])
        centers = (lo + hi) / 2
        axis = np.ptp(centers, axis=0).argmax()
        order = np.argsort(centers[:, axis], kind="stable")
        self.segments = np.column_stack((lo, hi, ends))[order]
        starts = np.arange(0, len(order), BLOCK)
        self.blocks = np.column_stack((np.minimum.reduceat(lo[order], starts, axis=0),
                                       np.maximum.reduceat(hi[order], starts, axis=0)))

    def count(self, points):
        n = _route_count(points, self.segments, self.blocks, self.simple)
        return n if n >= 0 else reference_crossings(points, self.lines)

    def counts(self, points, tower_counts):
        result = _batch_counts(points, tower_counts, self.segments, self.blocks, self.simple)
        for row in np.flatnonzero(result < 0):
            result[row] = reference_crossings(points[row, :tower_counts[row] + 2], self.lines)
        return result

    def may_touch(self, points):
        # A moved span can only change the count where its bounding box
        # touches a group. Also check the old geometry before accepting a move.
        lo, hi = points.min(axis=0), points.max(axis=0)
        return bool(((self.blocks[:, 2:] >= lo) & (self.blocks[:, :2] <= hi)).all(axis=1).any())
