"""Tower investment on the actual interior vertices of a horizontal route."""

import math
from typing import Literal, get_args

import numpy as np

from .icing import UNCLASSIFIED_BAND

TowerType = Literal["straight", "turn", "steel_pipe"]
TOWER_TYPES = get_args(TowerType)
TURN_TOL_RAD = 1e-12


def checkpoint_prices(problem):
    """Freeze straight and turn alternatives with the same footprint and icing as the whole line."""
    from .geometry import footprint_terrain, sample_dem
    from .terrain_classification import point_terrain_classes

    xy = np.vstack(problem.checkpoint)
    slopes = [footprint_terrain(problem.dem, point, problem.constraints.tower_radius_m)[1] for point in xy]
    classes = (point_terrain_classes(problem.pricing_terrain, xy)
               if problem.terrain_classification_mode == "dem_semantic_fusion" else None)
    height = sample_dem(problem.dem, xy)
    amounts = [tower_costs(problem.tower_pricing, np.zeros(2), slopes, height, xy=xy,
                           icing_limit_m=problem.icing_price_limit_m, icing_costs=problem.icing_costs,
                           terrain_classes=classes, tower_types=[kind, kind])[0]
               for kind in ("straight", "turn")]
    return tuple(zip(*amounts))


def price_towers(pricing, angles, slopes, elevations, *, icing_limit_m=None, icing_costs=None, xy=None,
                 report=False, tower_types=None, terrain_classes=None):
    amounts, records = tower_costs(pricing, angles, slopes, elevations, icing_limit_m=icing_limit_m,
                                   icing_costs=icing_costs, xy=xy, report=report, tower_types=tower_types,
                                   terrain_classes=terrain_classes)
    return float(amounts.sum()), records


def tower_costs(pricing, angles, slopes, elevations, *, icing_limit_m=None, icing_costs=None, xy=None,
                report=False, tower_types=None, terrain_classes=None):
    """Individual prices in input order, also for independent local alternatives."""
    slopes = np.asarray(slopes)
    if terrain_classes is not None:
        classes = np.asarray(terrain_classes, dtype=np.int64)
        mountain = classes == 1
        valid = np.isfinite(slopes) & np.isfinite(elevations) & (classes != 2)
    else:
        classes = None
        mountain = slopes >= pricing.mountain_slope_deg
        valid = np.isfinite(slopes) & np.isfinite(elevations)
    turning = angles - math.radians(pricing.straight_turn_limit_deg) > TURN_TOL_RAD
    iced = elevations > (pricing.icing_elevation_m if icing_limit_m is None else icing_limit_m)
    tower_class = 2 * mountain + turning
    if tower_types is not None:
        if len(tower_types) != len(angles) or any(t is not None and t not in TOWER_TYPES for t in tower_types):
            raise ValueError("人工塔型须与新增塔一一对应。")
        for i, tower_type in enumerate(tower_types):
            if tower_type is not None:
                turning[i] = tower_type == "turn"
                tower_class[i] = 4 if tower_type == "steel_pipe" else 2 * mountain[i] + turning[i]
    base = np.asarray((*pricing.unit_prices, pricing.steel_pipe_wan))[tower_class]
    bands = icing_costs.bands(xy, elevations) if icing_costs is not None else None
    multiplier = 1 + iced if bands is None else icing_costs.rates[tower_class, bands]
    amounts = np.where(valid, base * multiplier, np.inf)
    records = []
    if report:
        for i in range(len(angles)):
            steel = tower_types is not None and tower_types[i] == "steel_pipe"
            has_terrain = bool(np.isfinite(slopes[i]) and (classes is None or classes[i] != 2))
            records.append({
                "tower_number": i + 1,
                "terrain": ("mountain" if mountain[i] else "flat") if has_terrain else None,
                "tower_type": "steel_pipe" if steel else "turn" if turning[i] else "straight",
                "iced": bool(iced[i]) if np.isfinite(elevations[i]) else None,
                "turn_deg": math.degrees(angles[i]), "max_slope_deg": slopes[i],
                "elevation_m": elevations[i], "base_wan": base[i] if steel or has_terrain else None,
                "investment_wan": amounts[i] if valid[i] else None,
            })
            if bands is not None:
                records[-1].update(icing_cost_multiplier=float(multiplier[i]) if valid[i] else None,
                                   icing_cost_provisional=bool(valid[i] and bands[i] == UNCLASSIFIED_BAND), iced=None)
    return amounts, records
