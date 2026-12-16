"""Exact queries on the tower and span exclusions of one routing task."""

import math

import numpy as np
import shapely

from .geometry import DISTANCE_TOL_M, FIELD_BASE_SLACK_M, projection_zone_limits


def clearance_gap(geometry, zone, limit, *, measured=None):
    """An axis separation is a lower bound even when GEOS rounds a parallel gap down."""
    gap = geometry.distance(zone) if measured is None else measured
    if limit - DISTANCE_TOL_M <= gap < limit:
        x0, y0, x1, y1 = geometry.bounds
        a0, b0, a1, b1 = zone.bounds
        return max(gap, a0 - x1, b0 - y1, x0 - a1, y0 - b1)
    return gap


def zone_query_rows(workspace_bytes, zone_count, row_bytes):
    # Worst case: every row has an STRtree pair with every geometry.
    return max(1, workspace_bytes // (row_bytes + 64 * zone_count))


class RouteZoneIndex:
    def __init__(self, tower_zones, existing_lines, span_zones, *, clearance_zones=(), clearance_m=0.):
        self._towers = shapely.STRtree((*tower_zones, *existing_lines))
        self._spans = shapely.STRtree(span_zones)
        self._clearance = shapely.STRtree(clearance_zones) if clearance_zones and clearance_m > 0 else None
        self._limit = clearance_m

    def tower_hit(self, x, y, limit):
        envelope = shapely.box(math.nextafter(x - limit, -math.inf), math.nextafter(y - limit, -math.inf),
                               math.nextafter(x + limit, math.inf), math.nextafter(y + limit, math.inf))
        candidates = self._towers.query(envelope)
        if not len(candidates):
            return False
        point = shapely.Point(x, y)
        return any(point.distance(self._towers.geometries[i]) <= limit for i in candidates)

    def tower_hits(self, xy, limit):
        hits = np.zeros(len(xy), dtype=bool)
        if not len(xy):
            return hits
        # Round search boxes outwards. Only the original geometry decides tangency.
        lo = np.nextafter(xy - limit, -np.inf)
        hi = np.nextafter(xy + limit, np.inf)
        rows, zones = self._towers.query(shapely.box(lo[:, 0], lo[:, 1], hi[:, 0], hi[:, 1]))
        if len(rows):
            points = shapely.points(xy)
            distances = shapely.distance(points[rows], self._towers.geometries.take(zones))
            hits[rows[distances <= limit]] = True
        return hits

    def tower_distances(self, xy, limits, workspace_bytes):
        """Minimum original-geometry distance in each query square, or infinity if empty."""
        result = np.full(len(xy), np.inf)
        tile = zone_query_rows(workspace_bytes, len(self._towers), 256)
        for begin in range(0, len(xy), tile):
            points = xy[begin:begin + tile]
            reach = limits[begin:begin + tile, None]
            lo = np.nextafter(points - reach, -np.inf)
            hi = np.nextafter(points + reach, np.inf)
            rows, zones = self._towers.query(shapely.box(lo[:, 0], lo[:, 1], hi[:, 0], hi[:, 1]))
            if len(rows):
                distances = shapely.distance(shapely.points(points)[rows], self._towers.geometries.take(zones))
                np.minimum.at(result[begin:begin + tile], rows, distances)
        return result

    def limit_clearances(self, xy, margins, radius, workspace_bytes):
        """Apply the tower exclusions to the raster/edge clearance, in metres."""
        result = np.maximum(margins, 0.)
        active = margins > 0
        limits = np.nextafter(margins[active] + radius, np.inf)
        distances = self.tower_distances(xy[active], limits, workspace_bytes)
        result[active] = np.maximum(0., np.minimum(margins[active], distances - radius))
        return result

    def affects_projection(self, xy, reach, radius, frame, score_field, workspace_bytes):
        finite = np.isfinite(xy).all(axis=1)
        points = xy[finite]
        x, y = points.T
        edge = np.minimum(np.minimum(x, y), np.minimum(frame.width - x, frame.height - y))
        clearance = None
        if score_field is not None:
            rows = np.clip(np.floor(y).astype(np.int64), 0, frame.height - 1)
            cols = np.clip(np.floor(x).astype(np.int64), 0, frame.width - 1)
            clearance = score_field[rows, cols].astype(np.float64) + FIELD_BASE_SLACK_M
        limits = projection_zone_limits(np.broadcast_to(reach, len(xy))[finite], radius, edge, clearance)
        affected = ~finite
        affected[finite] = self.tower_distances(points, limits, workspace_bytes) <= limits
        return affected

    def span_hit(self, start, end):
        line = shapely.LineString((start, end))
        if len(self._spans.query(line, predicate="intersects")):
            return True
        if self._clearance is None:
            return False
        candidates = self._clearance.query(line, predicate="dwithin", distance=self._limit)
        return any(clearance_gap(line, self._clearance.geometries[i], self._limit) < self._limit for i in candidates)

    def nearest_span_zone(self, geometry):
        """Nearest polygon of the span tree, with deterministic ties in snapshot order."""
        indices, gaps = self._spans.query_nearest(geometry, return_distance=True)
        if not len(indices):
            return None
        if self._limit - DISTANCE_TOL_M <= gaps[0] < self._limit:
            gap, index = min((clearance_gap(geometry, self._spans.geometries[i], self._limit, measured=float(g)), int(i))
                             for i, g in zip(indices, gaps))
            return index, gap
        return int(indices.min()), float(gaps[0])

    def _add_clearance_hits(self, hits, lines):
        if self._clearance is None:
            return hits
        active = np.flatnonzero(~hits)
        rows, zones = self._clearance.query(lines[active], predicate="dwithin", distance=self._limit)
        if len(rows):
            candidates = active[rows]
            polygons = self._clearance.geometries.take(zones)
            gaps = shapely.distance(lines[candidates], polygons)
            for i in np.flatnonzero((gaps >= self._limit - DISTANCE_TOL_M) & (gaps < self._limit)):
                gaps[i] = clearance_gap(lines[candidates[i]], polygons[i], self._limit, measured=gaps[i])
            hits[candidates[gaps < self._limit]] = True
        return hits

    def span_hits(self, starts, ends):
        hits = np.zeros(len(starts), dtype=bool)
        if not len(starts) or (not len(self._spans) and self._clearance is None):
            return hits
        pairs = np.stack((starts, ends), axis=1)
        if len(pairs) <= len(self._spans) + (len(self._clearance) if self._clearance is not None else 0):
            lines = shapely.linestrings(pairs)
            rows, _ = self._spans.query(lines, predicate="intersects")
            hits[rows] = True
            return self._add_clearance_hits(hits, lines)
        # Keep all four float64 bit patterns, including the order of the endpoints.
        coords = np.ascontiguousarray(pairs.reshape(-1, 4), dtype=np.float64)
        key_type = np.dtype((np.void, coords.itemsize * 4))
        _, first, inverse = np.unique(coords.view(key_type).ravel(), return_index=True, return_inverse=True)
        lines = shapely.linestrings(pairs[first])
        # GEOS can prepare each polygon once for all matching lines in this tile.
        _, rows = shapely.STRtree(lines).query(self._spans.geometries, predicate="intersects")
        unique_hits = np.zeros(len(first), dtype=bool)
        unique_hits[rows] = True
        return self._add_clearance_hits(unique_hits, lines)[inverse]
