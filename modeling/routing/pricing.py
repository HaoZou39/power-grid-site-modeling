"""Tower investment on the actual interior vertices of a horizontal route."""

import math
from typing import Literal, get_args

import numpy as np

TowerType = Literal["straight", "turn", "steel_pipe"]
TOWER_TYPES = get_args(TowerType)
TURN_TOL_RAD = 1e-12


def price_towers(pricing, angles, slopes, elevations, *, icing_limit_m=None, report=False, tower_types=None):
    slopes = np.asarray(slopes)
    mountain = slopes >= pricing.mountain_slope_deg
    turning = angles - math.radians(pricing.straight_turn_limit_deg) > TURN_TOL_RAD
    iced = elevations > (pricing.icing_elevation_m if icing_limit_m is None else icing_limit_m)
    prices = np.asarray(pricing.unit_prices, dtype=float)
    base = prices[2 * mountain + turning]
    if tower_types is not None:
        if len(tower_types) != len(angles) or any(t is not None and t not in TOWER_TYPES for t in tower_types):
            raise ValueError("人工塔型须与新增塔一一对应。")
        for i, tower_type in enumerate(tower_types):
            if tower_type is not None:
                turning[i] = tower_type == "turn"
                base[i] = pricing.steel_pipe_wan if tower_type == "steel_pipe" else prices[2 * mountain[i] + turning[i]]
    valid = np.isfinite(slopes) & np.isfinite(elevations)
    amounts = np.where(valid, base * (1 + iced), np.inf)
    records = []
    if report:
        for i in range(len(angles)):
            steel = tower_types is not None and tower_types[i] == "steel_pipe"
            records.append({
                "tower_number": i + 1,
                "terrain": ("mountain" if mountain[i] else "flat") if np.isfinite(slopes[i]) else None,
                "tower_type": "steel_pipe" if steel else "turn" if turning[i] else "straight",
                "iced": bool(iced[i]) if np.isfinite(elevations[i]) else None,
                "turn_deg": math.degrees(angles[i]), "max_slope_deg": slopes[i],
                "elevation_m": elevations[i], "base_wan": base[i] if steel or np.isfinite(slopes[i]) else None,
                "investment_wan": amounts[i] if valid[i] else None,
            })
    return float(amounts.sum()), records
