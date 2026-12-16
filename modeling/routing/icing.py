"""Planning ice thickness at individual new tower positions."""
from bisect import bisect_right
from dataclasses import dataclass
import math

from shapely import contains_xy
from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class IcingProfile:
    version: str
    period: int
    regions: dict[str, BaseGeometry]
    thresholds: dict[str, tuple[float, ...]]

    def tower_record(self, lonlat: tuple[float, float], elevation: float | None) -> dict:
        region = next((name for name, area in self.regions.items() if contains_xy(area, *lonlat)), None)
        thickness = None
        if region is not None and elevation is not None and math.isfinite(elevation):
            band = bisect_right(self.thresholds[region], elevation)
            edges = (0, 5, 10, 15, 20, 30, 40, 50)
            thickness = [edges[band], edges[band + 1]]
        return {
            "icing_map_version": self.version, "icing_return_period_years": self.period,
            "icing_region": region, "icing_region_status": "inferred" if region is not None else "needs_review",
            "icing_thickness_mm": thickness, "iced": None,
        }
