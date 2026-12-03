"""One bounded, read-only raster entry; task endpoints, polygons and existing lines are excluded."""

import threading

RASTER_FIELDS = ("dem", "landuse", "road_control", "tower_blocked", "crossing_mask", "blocked_distance", "missing_distance")


class RoutingRasterCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._key = None
        self._rasters = None
        self._bytes = 0

    def peek(self, key, max_bytes):
        with self._lock:
            if key is not None and max_bytes > 0 and key == self._key and self._bytes <= max_bytes and self._rasters is not None:
                return self._rasters, self._bytes
            return None

    def remember(self, key, max_bytes, rasters):
        """Keep one entry. An entry over the budget replaces nothing and drops the previous one."""

        size = sum(array.nbytes for array in rasters.values() if array is not None)
        with self._lock:
            if key is not None and max_bytes > 0 and size <= max_bytes:
                self._key, self._rasters, self._bytes = key, rasters, size
            else:
                self._key, self._rasters, self._bytes = None, None, 0
            return size

    def get(self, key, max_bytes, build):
        with self._lock:
            if key is not None and max_bytes > 0 and key == self._key and self._bytes <= max_bytes and self._rasters is not None:
                return self._rasters, True, self._bytes
            problem = build()
            rasters = {name: getattr(problem, name) for name in RASTER_FIELDS}
            size = sum(array.nbytes for array in rasters.values() if array is not None)
            if key is not None and max_bytes > 0 and size <= max_bytes:
                self._key, self._rasters, self._bytes = key, rasters, size
            else:
                self._key, self._rasters, self._bytes = None, None, 0
            return rasters, False, size


RASTER_CACHE = RoutingRasterCache()
