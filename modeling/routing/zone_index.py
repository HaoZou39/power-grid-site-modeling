"""Exact queries on the tower and span exclusions of one routing task."""

import math

import numpy as np
import shapely

from .geometry import FIELD_BASE_SLACK_M, projection_zone_limits


def zone_query_rows(workspace_bytes, zone_count, row_bytes):
    # Worst case: every row has an STRtree pair with every geometry.
    return max(1, workspace_bytes // (row_bytes + 64 * zone_count))


class RouteZoneIndex:
    def __init__(self, tower_zones, existing_lines, span_zones):
        self._towers = shapely.STRtree((*tower_zones, *existing_lines))
        self._spans = shapely.STRtree(span_zones)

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
        return bool(len(self._spans.query(shapely.LineString((start, end)), predicate="intersects")))

    def span_hits(self, starts, ends):
        hits = np.zeros(len(starts), dtype=bool)
        if not len(starts) or not len(self._spans):
            return hits
        pairs = np.stack((starts, ends), axis=1)
        if len(pairs) <= len(self._spans):
            lines = shapely.linestrings(pairs)
            rows, _ = self._spans.query(lines, predicate="intersects")
            hits[rows] = True
            return hits
        # Keep all four float64 bit patterns, including the order of the endpoints.
        coords = np.ascontiguousarray(pairs.reshape(-1, 4), dtype=np.float64)
        key_type = np.dtype((np.void, coords.itemsize * 4))
        _, first, inverse = np.unique(coords.view(key_type).ravel(), return_index=True, return_inverse=True)
        lines = shapely.linestrings(pairs[first])
        # GEOS can prepare each polygon once for all matching lines in this tile.
        _, rows = shapely.STRtree(lines).query(self._spans.geometries, predicate="intersects")
        unique_hits = np.zeros(len(first), dtype=bool)
        unique_hits[rows] = True
        return unique_hits[inverse]
