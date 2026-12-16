"""Regional planning ice thickness and tower price multipliers."""
from bisect import bisect_right
from dataclasses import dataclass
import math

import numpy as np
from shapely import contains_xy
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from config.routing_engineering import ICING_TOWER_TYPES
from data_tools.scene_coordinates import projection

ICING_EDGES_MM = (0, 5, 10, 15, 20, 30, 40, 50)
UNCLASSIFIED_BAND = len(ICING_EDGES_MM) - 1
REGIONS = ("south", "central")


def icing_price_key(terrain, tower_type):
    return "steel_pipe" if tower_type == "steel_pipe" else f"{terrain}_{tower_type}"


@dataclass(frozen=True)
class IcingProfile:
    version: str
    period: int
    regions: dict[str, BaseGeometry]
    thresholds: dict[str, tuple[float, ...]]
    cost_multipliers: dict[str, list[float]] | None = None

    def tower_record(self, lonlat: tuple[float, float], elevation: float | None) -> dict:
        region = next((name for name in REGIONS if contains_xy(self.regions[name], *lonlat)), None)
        thickness = None
        if region is not None and elevation is not None and math.isfinite(elevation):
            band = bisect_right(self.thresholds[region], elevation)
            thickness = [ICING_EDGES_MM[band], ICING_EDGES_MM[band + 1]]
        return {
            "icing_map_version": self.version, "icing_return_period_years": self.period,
            "icing_region": region, "icing_region_status": "inferred" if region is not None else "needs_review",
            "icing_thickness_mm": thickness, "iced": None,
        }


class SceneIcingCosts:
    """Exact regional price lookup for the scene, shared by optimization and reports."""

    def __init__(self, frame, profile):
        self.transformer = projection(frame.crs, 4326)
        self.origin_x, self.origin_y = frame.transform[2], frame.transform[5]
        self.polygons = [profile.regions[name] for name in REGIONS]
        self.thresholds = np.array([profile.thresholds[name] for name in REGIONS], dtype=np.float64)
        self.rates = np.array([profile.cost_multipliers[key] for key in ICING_TOWER_TYPES], dtype=np.float64)
        self.uniform_region = self._uniform_region(frame)

    def _uniform_region(self, frame):
        west, south, east, north = self.transformer.transform_bounds(
            self.origin_x, self.origin_y - frame.height, self.origin_x + frame.width, self.origin_y,
            densify_pts=21)
        # Keep even one full boundary sampling interval around the reprojected frame.
        # At a region edge use each tower's original floating-point coordinates.
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            return None
        pad = max(east - west, north - south) / 21
        envelope = box(west - pad, south - pad, east + pad, north + pad)
        for region, polygon in enumerate(self.polygons):
            if polygon.contains_properly(envelope):
                return region
        if all(polygon.disjoint(envelope) for polygon in self.polygons):
            return len(REGIONS)
        return None

    def region_ids(self, xy):
        xy = np.asarray(xy, dtype=np.float64)
        shape = xy.shape[:-1]
        if self.uniform_region is not None:
            return np.full(shape, self.uniform_region, dtype=np.uint8)
        coords = xy.reshape(-1, 2)
        lon, lat = self.transformer.transform(self.origin_x + coords[:, 0], self.origin_y - coords[:, 1])
        ids = np.full(len(coords), len(REGIONS), dtype=np.uint8)
        for region, polygon in enumerate(self.polygons):
            ids[contains_xy(polygon, lon, lat)] = region
        return ids.reshape(shape)

    def bands(self, xy, elevations):
        ids = self.region_ids(xy)
        band = np.full(len(ids), UNCLASSIFIED_BAND, dtype=np.intp)
        for region, thresholds in enumerate(self.thresholds):
            selected = ids == region
            band[selected] = np.searchsorted(thresholds, elevations[selected], side="right")
        return band
