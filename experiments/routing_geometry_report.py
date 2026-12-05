"""Point and line fields shared by evaluated routes and self-contained case files."""

from functools import lru_cache
import math

import numpy as np
from pyproj.exceptions import ProjError

from data_tools.scene_coordinates import local_to_projected, projection
from modeling.routing.geometry import horizontal_tortuosity, sample_dem


@lru_cache(maxsize=16)
def _to_geographic(crs: str):
    return projection(crs, 4326)


def route_geometry_fields(frame: dict, points: list[dict], *, dem=None) -> dict:
    """Use the ordered local points as the sole geometry, including for edited variants."""
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("线路必须至少含有两个接点。")
    try:
        xy = np.asarray([(p["x"], p["y"]) for p in points], dtype=float)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("线路接点缺少有效的局部坐标。") from exc
    if xy.shape != (len(points), 2) or not np.isfinite(xy).all():
        raise ValueError("线路接点必须是有限的二维坐标。")
    try:
        east, north = local_to_projected(frame, *xy.T)
        lon, lat = _to_geographic(frame["crs"]).transform(east, north, errcheck=True)
    except (KeyError, TypeError, ValueError, ProjError) as exc:
        raise ValueError("线路坐标网格无效，无法计算经纬度。") from exc
    elevations = sample_dem(dem, xy) if dem is not None else (p.get("z") for p in points)
    result = []
    for i, (point, longitude, latitude, z) in enumerate(zip(points, lon, lat, elevations, strict=True)):
        role = "start" if i == 0 else "end" if i == len(points) - 1 else "tower"
        if z is not None and (not isinstance(z, (int, float, np.number)) or isinstance(z, bool)):
            raise ValueError("塔位地面海拔必须是米数或空值。")
        result.append({**point, "x": float(xy[i, 0]), "y": float(xy[i, 1]), "role": role,
                       "longitude_deg": float(longitude), "latitude_deg": float(latitude),
                       "z": float(z) if z is not None and math.isfinite(z) else None})
    k = horizontal_tortuosity(xy)
    return {"points": result, "tortuosity_k": k, "tortuosity_status": "invalid" if k is None else "ok"}
