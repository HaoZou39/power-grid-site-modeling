from types import SimpleNamespace

import numpy as np
import pytest
import shapely

from algorithms.routing import recovery_corridors as corridors
from test_routing_context import make_problem


def limits(**changes):
    values = dict(grid_steps_m=[8, 4, 2, 1], max_graph_pairs=2_000_000,
                  max_grid_cells=50_000, max_raster_cells=200_000, corridor_band_m=60.)
    return SimpleNamespace(**{**values, **changes})


def test_fine_to_coarse_centrelines_and_interrupted_refinement():
    p = make_problem()
    paths, stats = corridors.find_recovery_corridors(p, 1.5, limits(), lambda: None)
    assert len(paths) == 4
    assert [row['step_m'] for row in stats['levels']] == [8, 4, 2, 1]
    for path in paths:
        np.testing.assert_array_equal(path[[0, -1]], [p.start, p.end])
    pairs = [row['pairs'] for row in stats['levels']]
    assert pairs[1] > pairs[0]
    partial, limited = corridors.find_recovery_corridors(p, 1.5, limits(max_graph_pairs=pairs[0]), lambda: None)
    assert limited['budget'] == 'graph_pairs'
    assert limited['levels'][-1]['pairs'] == pairs[1]
    assert len(partial) == 1
    np.testing.assert_array_equal(partial[0], paths[-1])


def test_over_budget_refinement_continues_inside_the_corridor_band():
    p = make_problem()
    _, full = corridors.find_recovery_corridors(p, 1.5, limits(), lambda: None)
    pairs = [row['pairs'] for row in full['levels']]
    paths, stats = corridors.find_recovery_corridors(
        p, 1.5, limits(max_graph_pairs=pairs[1] - 1, corridor_band_m=3.), lambda: None)
    first, second = stats['levels'][:2]
    assert 'banded' not in first and first['pairs'] == pairs[0]
    assert second['banded'] and second['full_pairs'] == pairs[1] and second['pairs'] < pairs[1]
    assert second['status'] == 'corridor' and all(row['banded'] for row in stats['levels'][1:])
    assert stats['budget'] in {'corridor_band', 'graph_pairs'}
    coarse = shapely.LineString(paths[-1])
    assert (shapely.distance(shapely.points(paths[-2][1:-1]), coarse) <= 3.).all()


def test_empty_band_is_not_reported_as_a_proven_miss():
    p = make_problem(no_cross_zones=[[[14, 0], [17, 0], [17, 20], [14, 20]]])
    _, full = corridors.find_recovery_corridors(p, 1.5, limits(), lambda: None)
    assert full['levels'][-1]['status'] == 'corridor'
    paths, stats = corridors.find_recovery_corridors(
        p, 1.5, limits(max_graph_pairs=full['levels'][0]['pairs'], corridor_band_m=1e-3), lambda: None)
    assert stats['levels'][-1]['status'] == 'no_corridor_in_band' and stats['budget'] == 'corridor_band'
    assert len(paths) == len(stats['levels']) - 1


def test_rejects_large_grid_before_allocating_and_propagates_cancellation(monkeypatch):
    p = make_problem()

    def forbid_allocation(*args):
        pytest.fail('allocated before checking the raster and grid budgets')

    monkeypatch.setattr(corridors, '_CorridorRaster', forbid_allocation)
    for kwargs, expected in [({'max_grid_cells': 1}, 'grid_cells'), ({'max_raster_cells': 1}, 'raster_cells')]:
        paths, stats = corridors.find_recovery_corridors(p, 1.5, limits(**kwargs), lambda: None)
        assert paths == [] and stats['budget'] == expected

    def cancelled():
        raise RuntimeError('cancelled by worker')

    with pytest.raises(RuntimeError, match='cancelled by worker'):
        corridors.find_recovery_corridors(p, 1.5, limits(), cancelled)


def test_edge_budget_skips_polygon_rasterization(monkeypatch):
    p = make_problem(no_cross_zones=[[[8, 2], [18, 2], [18, 14], [8, 14]]])

    def forbidden(*args):
        pytest.fail('large graph entered polygon rasterization')

    monkeypatch.setattr(corridors._CorridorRaster, 'forbidden_core', forbidden)
    paths, stats = corridors.find_recovery_corridors(p, 1.5, limits(max_graph_pairs=1), lambda: None)
    assert not paths and stats['budget'] == 'graph_pairs'


def test_cancellation_after_first_edge_batch_stops_before_shortest_path(monkeypatch):
    original = corridors._edge_weights
    batches = 0

    def process_batch(*args):
        nonlocal batches
        batches += 1
        return original(*args)

    def cancel_after_batch():
        if batches:
            raise RuntimeError('cancelled during the graph search')

    def unexpected_shortest_path(*args, **kwargs):
        pytest.fail('continued to shortest-path search after cancellation')

    monkeypatch.setattr(corridors, '_edge_weights', process_batch)
    monkeypatch.setattr(corridors, 'dijkstra', unexpected_shortest_path)
    with pytest.raises(RuntimeError, match='cancelled during the graph search'):
        corridors.find_recovery_corridors(make_problem(), 1.5, limits(grid_steps_m=[2]), cancel_after_batch)
    assert batches == 1


def test_cropped_core_matches_pixelwise_exact_geometry_at_every_resolution():
    polygon = shapely.Polygon([(7, 7), (52, 7), (52, 50), (7, 50)],
                              holes=[[(18, 18), (28, 18), (28, 28), (18, 28)]])
    p = SimpleNamespace(tower_blocked=np.zeros((65, 90), bool), no_cross_zones=[polygon],
                        no_tower_zones=[])
    raster = corridors._CorridorRaster(p, np.array([12, 9]), np.array([72, 57]))
    yy, xx = np.mgrid[9:57, 12:72]
    for step in [8, 4, 2, 1]:
        core, _ = raster.forbidden_core(step, lambda: None)
        half = (step + 1) / 2 + 1e-5
        squares = shapely.box(xx + .5 - half, yy + .5 - half, xx + .5 + half, yy + .5 + half)
        np.testing.assert_array_equal(core, shapely.covers(polygon, squares))


def test_short_route_uses_local_raster_on_large_frame(monkeypatch):
    # A global center must keep the same grid lattice after cropping around endpoints.
    p = make_problem()
    shift = np.array([480., 352.])
    big = SimpleNamespace(start=p.start + shift, end=p.end + shift, frame=SimpleNamespace(width=1100, height=950),
                          constraints=p.constraints, no_tower_zones=[], no_cross_zones=[shapely.box(492, 355, 498, 364)],
                          tower_blocked=np.zeros((950, 1100), dtype=bool))
    local_paths, stats = corridors.find_recovery_corridors(big, 1.5, limits(max_raster_cells=95_000), lambda: None)
    assert local_paths and not stats['budget']

    def full_frame(problem, cap, step):
        size = np.array([problem.frame.width, problem.frame.height])
        return np.zeros(2, int), np.ceil(size / step).astype(int)

    monkeypatch.setattr(corridors, '_grid_window', full_frame)
    unrestricted = limits(max_raster_cells=big.tower_blocked.size)
    full_paths, full_stats = corridors.find_recovery_corridors(big, 1.5, unrestricted, lambda: None)
    assert full_stats == stats
    for local, full in zip(local_paths, full_paths, strict=True):
        np.testing.assert_array_equal(local, full)


def test_no_corridor_diagnostic_is_distinct_from_exhausting_resources():
    p = make_problem(no_cross_zones=[[[0, 0], [32, 0], [32, 32], [0, 32]]])
    paths, stats = corridors.find_recovery_corridors(p, 1.25, limits(grid_steps_m=[2]), lambda: None)
    assert paths == []
    assert stats['levels'][-1]['status'] == 'no_corridor'
    assert stats['budget'] is None
