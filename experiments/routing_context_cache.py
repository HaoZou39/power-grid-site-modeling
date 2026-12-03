"""One bounded, read-only raster entry; task endpoints, polygons and existing lines are excluded."""

import threading

RASTER_FIELDS = ("dem", "landuse", "road_control", "tower_blocked", "crossing_mask", "blocked_distance", "missing_distance")


class RoutingRasterCache:
    def __init__(self):
        # get() uses the same lookup and replacement operations as a disk hit.
        self._lock = threading.RLock()
        self._key = None
        self._rasters = None
        self._bytes = 0
        self._buildings = None

    def peek(self, key, max_bytes):
        with self._lock:
            if key is not None and max_bytes > 0 and key == self._key and self._bytes <= max_bytes and self._rasters is not None:
                if self._buildings is not None and self._buildings.nbytes + self._bytes > max_bytes:
                    self._buildings = None
                return self._rasters, self._bytes
            return None

    def remember(self, key, max_bytes, rasters):
        """Replace the retained rasters and their index together within one memory budget."""

        size = sum(array.nbytes for array in rasters.values() if array is not None)
        with self._lock:
            self._buildings = None
            if key is not None and max_bytes > 0 and size <= max_bytes:
                self._key, self._rasters, self._bytes = key, rasters, size
            else:
                self._key, self._rasters, self._bytes = None, None, 0
            return size

    def get(self, key, max_bytes, build):
        with self._lock:
            found = self.peek(key, max_bytes)
            if found is not None:
                rasters, size = found
                return rasters, True, size
            problem = build()
            rasters = {name: getattr(problem, name) for name in RASTER_FIELDS}
            size = self.remember(key, max_bytes, rasters)
            return rasters, False, size

    def building_index(self, landuse, max_bytes):
        from modeling.routing.building_clearance import BuildingIndex

        with self._lock:
            current = self._rasters is not None and landuse is self._rasters["landuse"]
            if current and self._buildings is not None:
                index = self._buildings
                if self._bytes + index.nbytes > max_bytes:
                    self._buildings = None
                return index
            index = BuildingIndex(landuse)
            if current and self._bytes + index.nbytes <= max_bytes:
                self._buildings = index
            return index


RASTER_CACHE = RoutingRasterCache()
