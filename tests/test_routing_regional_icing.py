from dataclasses import replace
import math

import numpy as np
import pytest
import torch
from pyproj import Transformer
from shapely.geometry import box

from backend.app.api.route_favorites_routes import FavoriteSnapshot
from backend.app.infrastructure.route_favorites import RouteFavoriteRepository
from config.routing_task import RoutingRunConfig
from experiments.route_favorite_snapshot import favorite_snapshot
from experiments.routing_icing import load_icing_regions, task_icing_profile
from experiments.routing_reevaluation import evaluate_submitted_routes
from experiments.save_routing_workspace import _complete_route
from modeling.routing.types import RoutingFrame
from test_routing_context import make_problem
from test_routing_tower_pricing import all_budgets, route


def task(period=None):
    fields = {"experiment_name": "icing", "start": {"lng": 120.65, "lat": 27.999},
              "end": {"lng": 120.689, "lat": 28.155}}
    if period:
        fields.update(voltage_kv=110, icing_return_period_years=period)
    return RoutingRunConfig.model_validate(fields)


@pytest.mark.parametrize("period", [30, 50, 100])
def test_all_threshold_boundaries_and_snapshot(period):
    saved = task(period)
    profile = task_icing_profile(saved)
    expected = {
        "south": {30: (200, 400, 550, 750, 950, 1250), 50: (200, 350, 500, 700, 900, 1200),
                  100: (200, 300, 450, 650, 850, 1150)},
        "central": {30: (100, 300, 400, 650, 900, 1200), 50: (100, 250, 350, 600, 850, 1150),
                    100: (100, 200, 300, 550, 800, 1100)},
    }
    edges = (0, 5, 10, 15, 20, 30, 40, 50)
    for region, point in [("south", (120.650, 27.999)), ("central", (120.689, 28.155))]:
        for i, threshold in enumerate(expected[region][period]):
            for height, band in [(math.nextafter(threshold, -math.inf), i), (threshold, i+1),
                                 (math.nextafter(threshold, math.inf), i+1)]:
                assert profile.tower_record(point, height) == {
                    "icing_region": region, "icing_map_version": saved.icing_map_version, "icing_region_status": "inferred",
                    "icing_return_period_years": period, "icing_thickness_mm": list(edges[band:band+2]), "iced": None}
        assert profile.tower_record(point, None)["icing_thickness_mm"] is None
    frozen = saved.model_dump()
    frozen["icing_thresholds_m"]["south"][str(period)][0] += 10
    replay = task_icing_profile(RoutingRunConfig.model_validate(frozen))
    assert replay.tower_record((120.650, 27.999), 205)["icing_thickness_mm"] == [0, 5]


def test_geographic_coverage_and_uncovered_points():
    profile = task_icing_profile(task(50))
    for expected, point in [
        ("south", (120.416, 27.600)), ("south", (119.720, 27.560)), ("south", (120.13, 27.797)),
        ("central", (120.967, 28.120)), (None, (120.635, 28.033)), (None, (120.6701, 28.03549)),
        (None, (120.868, 27.991)), (None, (121.151, 27.839)), (None, (121.62, 27.90)),
        (None, (120.153, 30.274))]:
        data = profile.tower_record(point, 450)
        assert data["icing_region"] == expected
        assert data["icing_region_status"] == ("inferred" if expected else "needs_review")
        assert (data["icing_thickness_mm"] is None) == (expected is None)
    assert task_icing_profile(task()) is None
    with pytest.raises(ValueError, match="图版"):
        load_icing_regions("missing")


def test_cross_river_revaluation_uses_each_tower_position(tmp_path):
    # A thin WGS84 UTM frame straddles the actual Oujiang channel. The three
    # interior towers have the same DEM height and cross the two planning zones.
    east, north = Transformer.from_crs(4326, 32651, always_xy=True).transform(120.67, 28.04)
    shape = (5200, 12)
    frame = RoutingFrame("EPSG:32651", (1, 0, east-6, 0, -1, north+1300), 12, 5200)
    p = make_problem(dem=np.full(shape, 450.), landuse=np.zeros(shape, dtype=np.int32),
                     start=(6, 100), end=(6, 5000))
    current = task(50)
    cluster = box(1., 1050., 2., 1180.)
    p = replace(p, frame=frame, building_cluster_zones=(cluster,), no_cross_zones=(cluster,),
                building_cluster_ids=("group-1",), highrise_clearance_m=current.highrise_clearance_m, tower_pricing=current.tower_pricing, icing_profile=task_icing_profile(current),
                engineering_rules_version=1)
    points = [{"x": 6., "y": y} for y in (100., 800., 2300., 4100., 5000.)]
    points[3]["tower_type_override"] = "steel_pipe"
    def review(points):
        return evaluate_submitted_routes(p, [{"id": "route", "number": 1, "points": points}])[0][0]
    result = review(points)
    assert _complete_route(result, p.objective_names, None, current)
    incomplete = {**result, "tower_costs": [dict(c) for c in result["tower_costs"]]}
    del incomplete["tower_costs"][1]["icing_thickness_mm"]
    assert not _complete_route(incomplete, p.objective_names, None, current)
    costs = result["tower_costs"]
    assert [(c["icing_region"], c["icing_thickness_mm"]) for c in costs] == [
        ("central", [15, 20]), (None, None), ("south", [10, 15])]
    assert costs[-1]["investment_wan"] == current.steel_pipe_wan
    assert sum(c["base_wan"] for c in costs) == result["objectives"]["tower_investment_wan"]
    snapshot = favorite_snapshot(result, current.model_dump(), {"scene_revision": "v1"})
    archived = FavoriteSnapshot.model_validate(snapshot).model_dump(exclude_unset=True)
    db_path = tmp_path / "favorites.sqlite3"
    gps = [{"lng": p["longitude_deg"], "lat": p["latitude_deg"]} for p in result["points"]]
    favorite = RouteFavoriteRepository(db_path).create("cross-river", gps, snapshot=archived)
    reopened = RouteFavoriteRepository(db_path).detail("cross-river", favorite["id"])["snapshot"]
    assert reopened["report"]["tower_costs"] == costs
    assert reopened["report"]["spans"] == result["spans"]
    assert reopened["parameters"]["icing_thresholds_m"] == current.icing_thresholds_m
    assert reopened["parameters"]["icing_map_version"] == current.icing_map_version
    points[1]["y"] = 3900.
    adjusted = review(points)
    assert adjusted["tower_costs"][0]["icing_region"] == "south"


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_new_and_historical_pricing_across_all_backends(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    p = make_problem(dem=np.full((32, 32), 1200.), start=(2.5, 8.5), end=(26.5, 8.5))
    lines = [route((8.5, 8.5)), route((8.5, 12.5)), route()]
    old = all_budgets(p, lines, device)
    assert old[0].objectives[0] == 2 * p.tower_pricing.flat_straight_wan
    current = task(50)
    p = replace(p, tower_pricing=current.tower_pricing, icing_profile=task_icing_profile(current),
                engineering_rules_version=1)
    new = all_budgets(p, lines, device)
    assert [r.objectives[0] for r in new] == [current.flat_straight_wan, current.flat_turn_wan, 0.]
