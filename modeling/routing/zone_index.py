"""Exact queries on the tower and span exclusions of one routing task."""

import math

import numpy as np
import shapely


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

    def span_hit(self, start, end):
        return bool(len(self._spans.query(shapely.LineString((start, end)), predicate="intersects")))

    def span_hits(self, starts, ends):
        hits = np.zeros(len(starts), dtype=bool)
        if len(starts):
            lines = shapely.linestrings(np.stack((starts, ends), axis=1))
            rows, _ = self._spans.query(lines, predicate="intersects")
            hits[rows] = True
        return hits
