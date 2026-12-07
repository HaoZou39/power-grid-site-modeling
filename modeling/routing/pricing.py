"""Tower investment on the actual interior vertices of a horizontal route."""

import math
import numpy as np

TURN_TOL_RAD = 1e-12


def price_towers(pricing, angles, slopes, elevations, *, report=False):
    slopes = np.asarray(slopes)
    mountain = slopes >= pricing.mountain_slope_deg
    turning = angles - math.radians(pricing.straight_turn_limit_deg) > TURN_TOL_RAD
    iced = elevations > pricing.icing_elevation_m
    base = np.asarray(pricing.unit_prices)[2 * mountain + turning]
    valid = np.isfinite(slopes) & np.isfinite(elevations)
    amounts = np.where(valid, base * (1 + iced), np.inf)
    records = []
    if report:
        for i in range(len(angles)):
            records.append({
                "tower_number": i + 1,
                "terrain": ("mountain" if mountain[i] else "flat") if np.isfinite(slopes[i]) else None,
                "tower_type": "turn" if turning[i] else "straight",
                "iced": bool(iced[i]) if np.isfinite(elevations[i]) else None,
                "turn_deg": math.degrees(angles[i]), "max_slope_deg": slopes[i],
                "elevation_m": elevations[i], "base_wan": base[i] if np.isfinite(slopes[i]) else None,
                "investment_wan": amounts[i] if valid[i] else None,
            })
    return float(amounts.sum()), records
