"""Compare exact diagnostics without changing the engineering violation totals."""

from dataclasses import dataclass
import math

import numpy as np
from shapely.geometry import Point

from .existing_lines import tower_hits_existing_line
from .geometry import DISTANCE_TOL_M


@dataclass(frozen=True)
class ViolationProfile:
    severe_count: int
    locations: int
    worst: float
    total: float
    details: list[dict]

    @property
    def key(self):
        return self.severe_count, self.locations, self.worst, self.total

    @property
    def kinds(self):
        return tuple(sorted({d["kind"] for d in self.details}))


def _blocked_by(evaluator, point):
    p = evaluator.problem
    rows, cols, *_ = evaluator.tower_check(point)
    land = p.landuse[rows, cols]
    reasons = []
    if (land == 2).any():
        reasons.append("building")
    if p.road_control[rows, cols].any():
        reasons.append("road")
    if (land == 5).any():
        reasons.append("water")
    if p.tower_blocked[rows, cols].any() and not reasons:
        reasons.append("land")
    if any(Point(point).distance(z) <= p.constraints.tower_radius_m + DISTANCE_TOL_M for z in p.no_tower_zones):
        reasons.append("zone")
    if tower_hits_existing_line(point, p):
        reasons.append("existing_line")
    return reasons


def _measure(evaluator, route, detail):
    kind = detail["kind"]
    if kind == "blocked":
        reasons = _blocked_by(evaluator, route.towers[detail["tower"] - 1])
        detail["blocked_by"] = reasons
        if reasons or "water_gap_m" not in detail:
            return True, 1.
        gap = detail["water_gap_m"]
    elif kind == "forbidden_crossing":
        return True, 1.
    elif kind == "turn_excess":
        excess = detail["shortfall_deg"] = detail["angle_deg"] - detail["limit_deg"]
        return False, excess / (detail["limit_deg"] or 180.)
    elif kind == "tower_overlap":
        return False, detail["overlap_m"] / (2 * evaluator.problem.constraints.tower_radius_m)
    elif kind == "span_excess":
        excess = detail["shortfall_m"] = detail["length_m"] - detail["limit_m"]
        return False, excess / detail["limit_m"]
    else:
        gap = detail["gap_m"]
    excess = detail["shortfall_m"] = max(0., detail["limit_m"] - gap)
    return kind == "highrise_clearance" and gap == 0, excess / detail["limit_m"] if detail["limit_m"] else 1.


def violation_profile(evaluator, route, report):
    """A single span may hit several exclusions. Count it once at its largest deficit."""
    if (not report.violation_details or not np.isfinite(report.objectives).all()
            or any(report.violations[k] for k in ("invalid_geometry", "invalid_dem_count", "outside_tower_count"))):
        return None
    locations, severe, details = {}, set(), []
    for source in report.violation_details:
        detail = dict(source)
        where = (detail.get("tower"), detail.get("span"), tuple(detail.get("towers", ())), detail.get("endpoint"))
        hard_hit, amount = _measure(evaluator, route, detail)
        if hard_hit:
            severe.add(where)
        detail["severe"] = hard_hit
        details.append(detail)
        locations[where] = max(amount, locations.get(where, 0.))
    return ViolationProfile(len(severe), len(locations), max(locations.values()), math.fsum(locations.values()), details)
