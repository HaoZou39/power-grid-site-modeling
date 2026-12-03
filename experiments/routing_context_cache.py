"""One bounded, read-only raster entry; task endpoints, polygons and existing lines are excluded."""

import threading

RASTER_FIELDS = ("dem", "landuse", "road_control", "tower_blocked", "crossing_mask", "blocked_distance", "missing_distance")


class RoutingRasterCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._key = None
        self._rasters = None
        self._bytes = 0
        self._buildings = None

    def get(self, key, max_bytes, build):
        with self._lock:
            if key is not None and max_bytes > 0 and key == self._key and self._bytes <= max_bytes:
                if self._buildings is not None and self._buildings.nbytes + self._bytes > max_bytes:
                    self._buildings = None
                return self._rasters, True, self._bytes
            self._buildings = None
            problem = build()
            rasters = {name: getattr(problem, name) for name in RASTER_FIELDS}
            size = sum(array.nbytes for array in rasters.values() if array is not None)
            if key is not None and size <= max_bytes:
                self._key, self._rasters, self._bytes = key, rasters, size
            else:
                self._key, self._rasters, self._bytes = None, None, 0
            return rasters, False, size

    def building_index(self, landuse, max_bytes):
        from modeling.routing.building_clearance import BuildingIndex

        with self._lock:
            current = self._rasters is not None and landuse is self._rasters["landuse"]
            if current and self._buildings is not None:
                return self._buildings
            index = BuildingIndex(landuse)
            if current and self._bytes + index.nbytes <= max_bytes:
                self._buildings = index
            return index


RASTER_CACHE = RoutingRasterCache()
