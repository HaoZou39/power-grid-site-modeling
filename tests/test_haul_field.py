"""Distance-field lookup against TerrainHaulCost. No scene and no search."""

import math
from dataclasses import replace

import numpy as np
import pytest

from modeling.construction_cost import TerrainHaulCost
from modeling.haul_field import build_haul_field, query_exact, query_route


def test_query_exact_propagates_programming_value_errors(monkeypatch):
    import modeling.haul_field as module
    dem, buildable, segments, origin, site = _valley()
    field = build_haul_field(dem, buildable, segments, origin)

    def broken(*args):
        raise ValueError("injected invalid model state")

    monkeypatch.setattr(module, "_measures_at", broken)
    with pytest.raises(ValueError, match="injected invalid model state"):
        query_exact(field, np.array([site]))


def _valley() -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float], tuple[float, float]]:
    dem = np.zeros((6, 6), dtype=np.float64)
    buildable = np.ones((6, 6), dtype=np.uint8)
    segments = np.array([[0.0, 0.5, 5.9, 0.5]], dtype=np.float64)
    origin = (2.5, 0.5)
    site = (2.5, 3.5)
    return dem, buildable, segments, origin, site


def _matches(field_values: np.ndarray, measured: dict[str, float], *, with_origin: bool) -> None:
    if with_origin:
        assert math.isclose(float(field_values[0]), measured["road_m"], rel_tol=0.0, abs_tol=1e-6)
        assert math.isclose(float(field_values[1]), measured["offroad_m"], rel_tol=0.0, abs_tol=1e-6)
        assert math.isclose(float(field_values[2]), measured["access_rise_m"], rel_tol=0.0, abs_tol=1e-6)
    else:
        assert math.isclose(float(field_values[0]), measured["offroad_m"], rel_tol=0.0, abs_tol=1e-6)
        assert math.isclose(float(field_values[1]), measured["access_rise_m"], rel_tol=0.0, abs_tol=1e-6)


def test_flat_center_matches_the_walked_approach() -> None:
    dem, buildable, segments, origin, site = _valley()
    field = build_haul_field(dem, buildable, segments, origin)
    values, blocked = query_exact(field, np.array([site], dtype=np.float64))
    measured = TerrainHaulCost().measures(origin, site, segments, dem=dem, buildable=buildable)
    assert blocked[0] == 0.0
    _matches(values[0], measured, with_origin=True)
    assert math.isclose(measured["offroad_m"], 3.0)
    assert math.isclose(measured["access_rise_m"], 0.0)
    assert math.isclose(measured["road_m"], 0.0)
    assert field.reachable_gate_count == field.gate_count
    assert field.unreachable_gate_count == 0


def test_blocked_cell_keeps_the_longer_approach_and_its_rise() -> None:
    dem, buildable, segments, origin, site = _valley()
    buildable[2, 2] = 0
    field = build_haul_field(dem, buildable, segments, origin)
    values, blocked = query_exact(field, np.array([site], dtype=np.float64))
    measured = TerrainHaulCost().measures(origin, site, segments, dem=dem, buildable=buildable)
    assert blocked[0] == 0.0
    assert measured["offroad_m"] > 3.0
    _matches(values[0], measured, with_origin=True)


def test_rise_stays_separate_from_length() -> None:
    dem, buildable, segments, origin, site = _valley()
    dem[1, 2] = 1.0
    field = build_haul_field(dem, buildable, segments, origin, access_elevation_weight=0.0)
    values, blocked = query_exact(field, np.array([site], dtype=np.float64))
    measured = TerrainHaulCost().measures(origin, site, segments, dem=dem, buildable=buildable)
    assert blocked[0] == 0.0
    assert math.isclose(measured["offroad_m"], 3.0)
    assert measured["access_rise_m"] > 0.0
    _matches(values[0], measured, with_origin=True)


def test_elevation_weight_selects_a_flatter_route_but_reports_metrics_separately() -> None:
    dem = np.zeros((6, 7), dtype=np.float64)
    buildable = np.ones((6, 7), dtype=np.uint8)
    segments = np.array([[0.0, 0.5, 6.5, 0.5]], dtype=np.float64)
    site = (3.5, 4.5)
    dem[2, 3] = 5.0

    shortest = build_haul_field(dem, buildable, segments, access_elevation_weight=0.0)
    flatter = build_haul_field(dem, buildable, segments, access_elevation_weight=1.0)
    shortest_values, shortest_blocked = query_exact(shortest, np.asarray([site]))
    flatter_values, flatter_blocked = query_exact(flatter, np.asarray([site]))
    flatter_route = query_route(flatter, site)

    assert shortest_blocked[0] == 0.0 and flatter_blocked[0] == 0.0
    assert shortest_values[0] == pytest.approx([4.0, 10.0])
    assert flatter_values[0] == pytest.approx([5.0, 0.0])
    assert (3.5, 2.5) not in flatter_route["points"]


@pytest.mark.parametrize("weight", [-1.0, math.inf, math.nan])
def test_access_elevation_weight_must_be_finite_and_non_negative(weight: float) -> None:
    dem, buildable, segments, _origin, _site = _valley()
    with pytest.raises(ValueError, match="access_elevation_weight"):
        build_haul_field(dem, buildable, segments, access_elevation_weight=weight)


def test_blocked_row_is_not_a_feasible_objective() -> None:
    dem, buildable, segments, origin, site = _valley()
    buildable[2, :] = 0
    field = build_haul_field(dem, buildable, segments, origin)
    values, blocked = query_exact(field, np.array([site], dtype=np.float64))
    assert blocked[0] == 1.0
    assert np.all(values[0] == 0.0)


@pytest.mark.parametrize("extra_gate", [False, True])
def test_short_connector_cannot_skip_a_blocked_sliver(extra_gate):
    # The only eastern gate crosses a 4.9 cm sliver between the old samples.
    dem = np.zeros((28, 28))
    walkable = np.zeros_like(dem, dtype=bool)
    walkable[11:24, 4:13] = walkable[17, 13:18] = walkable[18, 18] = True
    barriers = np.zeros_like(walkable)
    barriers[18, 17] = barriers[17, 18] = True
    roads = [[18.06, 18.10, 18.30, 18.34], [18.75, 17.50, 18.95, 17.50]]
    if extra_gate:
        roads.append([8.4, .5, 8.6, .5])
        walkable[:11, 8] = True
    field = build_haul_field(dem, walkable, np.array(roads), diagonal=True, connector_blocked=barriers)
    site = (8.5, 17.5)
    values, blocked = query_exact(field, np.array([site]))
    assert field.gate_valid.tolist() == ([True, False] if extra_gate else [False])
    if extra_gate:
        assert blocked[0] == 0 and values[0, 0] == 17.
        assert query_route(field, site)["road_contact"] == (8.5, .5)
    else:
        assert blocked[0] == 1 and not values.any()
        with pytest.raises(ValueError, match="no buildable path"):
            query_route(field, site)


@pytest.mark.parametrize("explicit", [False, True])
def test_direct_road_connector_checks_intermediate_cells_and_contact(explicit):
    dem = np.zeros((24, 24))
    roads = np.array([[17.01, 17.01, 17.03, 17.03], [18.06, 18.10, 18.30, 18.34]])
    site = (17.99, 17.90)
    mask = np.zeros_like(dem, dtype=bool)
    mask[17, 18] = True

    def build():
        return build_haul_field(dem, ~mask, roads, connector_blocked=mask if explicit else None)

    field = build()
    assert field.road_cells[17, 17]
    if not explicit:
        # A field without a dedicated barrier array still has a walkability mask.
        assert query_exact(replace(field, connector_blocked=None), np.array([site]))[1][0] == 1
    assert query_exact(field, np.array([site]))[1][0] == 1
    with pytest.raises(ValueError, match="connector.*blocked"):
        query_route(field, site)
    mask[17, 18] = False
    mask[18, 18] = True
    field = build()
    assert query_exact(field, np.array([site]))[1][0] == int(explicit)
    if not explicit:
        assert query_route(field, site)["road_contact"] == (18.06, 18.10)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("reverse", [False, True])
def test_projected_gate_cannot_cut_corner_in_either_road_direction(dtype, reverse):
    # The perpendicular from (17.5, 17.5) to x+y=36.25 crosses (18, 18).
    a, b = (.03125, 36.21875), (34.53125, 1.71875)
    roads = np.array([[*b, *a] if reverse else [*a, *b]], dtype=dtype)
    mask = np.zeros((40, 40), bool)
    mask[18, 17] = True
    walkable = np.zeros_like(mask)
    walkable[11:21, 4:13] = walkable[17, 13:19] = True
    field = build_haul_field(np.zeros_like(mask, float), walkable, roads, connector_blocked=mask)
    assert field.gate_cells.tolist() == [[17, 17]]
    assert not field.gate_valid[0]
    assert query_exact(field, np.array([[6.5, 17.5]]))[1][0] == 1


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("a,b,cell,blocked", [
    ((.03125, 36.21875), (34.53125, 1.71875), (18, 17), True),
    ((.296875, 35.703125), (35.09375, .90625), (18, 18), True),
    ((.296875, 35.703125), (35.09375, .90625), (18, 17), False),
    # The true line misses the corner by a fraction of a floating-point step.
    ((.03125, 36.21875), (34.53125, np.nextafter(1.71875, 0.)), (18, 17), False),
])
def test_direct_contact_respects_exact_grid_boundaries(a, b, cell, blocked, reverse):
    site = (17.75, 17.75)
    roads = np.array([[*b, *a] if reverse else [*a, *b], [17., 17., 17.125, 17.125]])
    mask = np.zeros((40, 40), bool)
    mask[cell] = True
    field = build_haul_field(np.zeros_like(mask, float), ~mask, roads, connector_blocked=mask)
    assert field.road_cells[17, 17]
    assert query_exact(field, np.array([site]))[1][0] == int(blocked)
    if blocked:
        with pytest.raises(ValueError, match="connector.*blocked"):
            query_route(field, site)
    else:
        assert query_route(field, site)["road_contact"] == pytest.approx((sum(a) / 2,) * 2)


def test_contact_immediately_below_grid_line_stays_in_its_cell_when_stored():
    # The projection is below (18, 18) on both axes but rounds to that vertex.
    roads = np.array([[.296875, 35.703125, 35.09375, np.nextafter(.90625, 0.)],
                      [17., 17., 17.125, 17.125]])
    mask = np.zeros((40, 40), bool)
    mask[18, 18] = True
    field = build_haul_field(np.zeros_like(mask, float), ~mask, roads, connector_blocked=mask)
    route = query_route(field, (17.75, 17.75))
    assert route["road_contact"] == (np.nextafter(18., 0.),) * 2


def test_grid_line_connector_uses_floor_at_edges_and_checks_both_sides_of_a_diagonal():
    from modeling.haul_field import _connector_crosses

    mask = np.zeros((4, 4), dtype=bool)
    mask[1, 2] = True

    def crosses(a, b):
        return _connector_crosses(a, b, mask)

    for start, end in [((1.5, 1.5), (2.5, 2.5)), ((2., 1.), (2., 3.)), ((1., 1.), (2., 1.))]:
        assert crosses(start, end) and crosses(end, start)
    assert not crosses((1., 2.), (3., 2.))
    assert not crosses((1.5, 1.5), (2., 2.))
    assert not crosses((2., 2.), (1.5, 1.5))
    assert crosses((2., 1.), (2., 1.))
    assert not crosses((1., 1.), (1., 1.))
    assert crosses((2.5, 1.5), (4.1, 1.5))
    assert not crosses((-0.1, 1.5), (1.9, 1.5))


def test_road_contact_just_outside_the_grid_still_builds() -> None:
    dem = np.zeros((6, 6), dtype=np.float64)
    buildable = np.ones((6, 6), dtype=np.uint8)
    segments = np.array([[-1.0, 0.5, 5.0, 0.5]], dtype=np.float64)
    field = build_haul_field(dem, buildable, segments)
    values, blocked = query_exact(field, np.array([[2.5, 3.5]], dtype=np.float64))
    assert blocked[0] == 0.0
    assert values[0, 0] > 0.0


def test_off_center_site_includes_the_last_segment() -> None:
    dem, buildable, segments, origin, _site = _valley()
    site = (2.7, 3.5)
    field = build_haul_field(dem, buildable, segments)
    values, blocked = query_exact(field, np.array([site], dtype=np.float64))
    measured = TerrainHaulCost().approach(site, segments, dem, buildable)
    assert blocked[0] == 0.0
    assert measured["offroad_m"] > 3.0
    _matches(values[0], measured, with_origin=False)


def _split_roads() -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float]]:
    dem = np.zeros((10, 12), dtype=np.float64)
    buildable = np.ones((10, 12), dtype=np.uint8)
    buildable[4:6, :] = 0
    segments = np.array(
        [[0.0, 1.5, 4.0, 1.5], [7.0, 7.5, 11.5, 7.5]],
        dtype=np.float64,
    )
    return dem, buildable, segments, (1.0, 1.5)


def test_partly_disconnected_gates_are_skipped_and_candidates_stay_blocked() -> None:
    dem, buildable, segments, origin = _split_roads()
    field = build_haul_field(dem, buildable, segments, origin)
    assert 0 < field.reachable_gate_count < field.gate_count
    assert field.unreachable_gate_count == field.gate_count - field.reachable_gate_count

    values, blocked = query_exact(field, np.array([[2.5, 3.5], [8.5, 8.5]], dtype=np.float64))
    assert blocked.tolist() == [0.0, 1.0]
    assert np.isfinite(values[0]).all() and np.all(values[0] >= 0.0)
    assert np.all(values[1] == 0.0)


def test_all_disconnected_gates_report_diagnostic_counts() -> None:
    dem = np.zeros((9, 12), dtype=np.float64)
    buildable = np.zeros((9, 12), dtype=np.uint8)
    buildable[7:, :] = 1
    segments = np.array(
        [[0.0, 1.5, 4.0, 1.5], [7.0, 6.5, 11.5, 6.5]],
        dtype=np.float64,
    )
    with pytest.raises(
        ValueError,
        match=r"total_gates=\d+, reachable_gates=0, unreachable_gates=\d+",
    ):
        build_haul_field(dem, buildable, segments, (1.0, 1.5))

    without_origin = build_haul_field(dem, buildable, segments)
    assert without_origin.gate_count > 0
    assert without_origin.reachable_gate_count == without_origin.gate_count
    assert without_origin.unreachable_gate_count == 0


def test_origin_builds_one_graph_and_runs_one_dijkstra(monkeypatch) -> None:
    from modeling import logistics_cost

    dem, buildable, segments, origin = _split_roads()
    graph_calls = 0
    dijkstra_calls = 0
    real_graph = logistics_cost._build_graph
    real_dijkstra = logistics_cost._dijkstra_all

    def counting_graph(*args, **kwargs):
        nonlocal graph_calls
        graph_calls += 1
        return real_graph(*args, **kwargs)

    def counting_dijkstra(*args, **kwargs):
        nonlocal dijkstra_calls
        dijkstra_calls += 1
        return real_dijkstra(*args, **kwargs)

    monkeypatch.setattr(logistics_cost, "_build_graph", counting_graph)
    monkeypatch.setattr(logistics_cost, "_dijkstra_all", counting_dijkstra)
    build_haul_field(dem, buildable, segments, origin)
    assert graph_calls == 1
    assert dijkstra_calls == 1


def test_route_reconstruction_uses_the_field_gate_and_exact_metrics() -> None:
    dem, buildable, segments, origin, site = _valley()
    dem[1, 2] = 2.0
    buildable[2, 2] = 0
    field = build_haul_field(dem, buildable, segments, origin)
    values, blocked = query_exact(field, np.asarray([site], dtype=np.float64))
    route = query_route(field, site)

    assert blocked.tolist() == [0.0]
    assert route["road_haul_m"] == pytest.approx(values[0, 0])
    assert route["offroad_haul_m"] == pytest.approx(values[0, 1])
    assert route["haul_rise_m"] == pytest.approx(values[0, 2])
    gate_index = int(route["gate_index"])
    assert tuple(route["road_contact"]) == pytest.approx(field.gate_contacts[gate_index])
    assert route["road_segment_id"] == int(field.gate_contact_edges[gate_index])
    assert route["points"][0] == origin
    assert route["points"][-1] == site
    length = sum(math.dist(left, right) for left, right in zip(route["points"], route["points"][1:]))
    assert length == pytest.approx(route["road_haul_m"] + route["offroad_haul_m"])
    assert field.gate_road_m[gate_index] == pytest.approx(field.road_m[tuple(field.gate_cells[gate_index])])
    assert field.gate_offroad_m[gate_index] == pytest.approx(field.offroad_m[tuple(field.gate_cells[gate_index])])
    assert field.gate_rise_m[gate_index] == pytest.approx(field.access_rise_m[tuple(field.gate_cells[gate_index])])


def test_route_reconstruction_arrays_use_compact_dtypes() -> None:
    dem, buildable, segments, origin, _site = _valley()
    field = build_haul_field(dem, buildable, segments, origin)
    assert field.predecessor.dtype == np.int8
    assert field.gate_owner.dtype == np.int32
    assert field.gate_cells.dtype == np.int32
    assert field.gate_contact_edges.dtype == np.int32


@pytest.mark.parametrize(
    ("offset", "adds_terminal"),
    [(0.049, False), (0.051, True)],
)
def test_route_reconstruction_keeps_the_existing_five_centimeter_terminal_rule(
    offset: float,
    adds_terminal: bool,
) -> None:
    dem, buildable, segments, _origin, _site = _valley()
    field = build_haul_field(dem, buildable, segments)
    site = (2.5 + offset, 3.5)
    centered, _ = query_exact(field, np.asarray([[2.5, 3.5]], dtype=np.float64))
    values, blocked = query_exact(field, np.asarray([site], dtype=np.float64))
    route = query_route(field, site)

    assert blocked.tolist() == [0.0]
    assert math.isclose(values[0, 0] - centered[0, 0], offset if adds_terminal else 0.0, abs_tol=1e-9)
    assert (route["points"][-1] == site) is adds_terminal


def test_report_reconstructs_the_gate_selected_by_the_shortest_path_field() -> None:
    dem = np.zeros((7, 7), dtype=np.float64)
    buildable = np.ones_like(dem, dtype=np.uint8)
    segments = np.asarray(
        [[0.0, 0.01, 6.9, 0.01], [0.0, 6.01, 6.9, 6.01]],
        dtype=np.float64,
    )
    site = (3.5, 3.5)
    field = build_haul_field(dem, buildable, segments)
    values, blocked = query_exact(field, np.asarray([site], dtype=np.float64))
    route = query_route(field, site)

    assert blocked.tolist() == [0.0]
    assert route["offroad_haul_m"] == pytest.approx(values[0, 0])
    assert int(field.gate_owner[3, 3]) == int(route["gate_index"])
    assert route["offroad_haul_m"] == pytest.approx(2.51)
    assert route["offroad_haul_m"] < 3.49


def _short_road() -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float]]:
    dem = np.zeros((5, 5), dtype=np.float64)
    buildable = np.ones((5, 5), dtype=np.uint8)
    segments = np.array([[0.25, 0.5, 0.75, 0.5]], dtype=np.float64)
    return dem, buildable, segments, (2.5, 2.5)


def _diagonal_steps(points: list[tuple[float, float]]) -> list[float]:
    lengths = []
    for left, right in zip(points, points[1:]):
        dx = abs(right[0] - left[0])
        dy = abs(right[1] - left[1])
        if dx > 0.5 and dy > 0.5:
            lengths.append(math.hypot(right[0] - left[0], right[1] - left[1]))
    return lengths


def test_diagonal_open_ground_is_shorter_and_keeps_rise_on_that_path() -> None:
    dem, buildable, segments, site = _short_road()
    ortho = build_haul_field(dem, buildable, segments)
    diag = build_haul_field(dem, buildable, segments, diagonal=True)
    ortho_values, ortho_blocked = query_exact(ortho, np.array([site], dtype=np.float64))
    diag_values, diag_blocked = query_exact(diag, np.array([site], dtype=np.float64))
    route = query_route(diag, site)
    steps = _diagonal_steps(route["points"])

    assert ortho_blocked[0] == 0.0 and diag_blocked[0] == 0.0
    assert float(diag_values[0, 0]) < float(ortho_values[0, 0])
    assert steps == pytest.approx([math.sqrt(2)])
    assert float(diag_values[0, 0]) == pytest.approx(0.75 + 1.0 + math.sqrt(2))

    dem[1, 1] = 5.0
    dem[1, 2] = 5.0
    hilly = build_haul_field(dem, buildable, segments, diagonal=True, access_elevation_weight=0.0)
    hilly_values, hilly_blocked = query_exact(hilly, np.array([site], dtype=np.float64))
    assert hilly_blocked[0] == 0.0
    assert float(hilly_values[0, 0]) == pytest.approx(float(diag_values[0, 0]))
    assert float(hilly_values[0, 1]) == pytest.approx(10.0)


def test_diagonal_step_does_not_cut_a_blocked_corner() -> None:
    dem, buildable, segments, site = _short_road()
    buildable[1, 1] = 0
    ortho = build_haul_field(dem, buildable, segments)
    diag = build_haul_field(dem, buildable, segments, diagonal=True)
    ortho_values, _ortho_blocked = query_exact(ortho, np.array([site], dtype=np.float64))
    diag_values, blocked = query_exact(diag, np.array([site], dtype=np.float64))
    route = query_route(diag, site)

    assert blocked[0] == 0.0
    assert float(diag_values[0, 0]) == pytest.approx(float(ortho_values[0, 0]))
    assert float(diag_values[0, 0]) > 0.75 + 1.0 + math.sqrt(2)
    assert _diagonal_steps(route["points"]) == []
    assert (1.5, 1.5) not in route["points"]


def test_dijkstra_prefers_the_lower_cost_gate_with_or_without_diagonal_steps() -> None:
    dem = np.zeros((5, 5), dtype=np.float64)
    buildable = np.ones((5, 5), dtype=np.uint8)
    segments = np.array([[0.4, 0.95, 0.6, 0.95]], dtype=np.float64)
    site = (2.5, 2.5)
    ortho = build_haul_field(dem, buildable, segments)
    diag = build_haul_field(dem, buildable, segments, diagonal=True)
    cell = (2, 2)
    ortho_values, _ortho_blocked = query_exact(ortho, np.array([site], dtype=np.float64))
    diag_values, blocked = query_exact(diag, np.array([site], dtype=np.float64))

    assert float(ortho.gate_offroad_m[0]) > float(ortho.gate_offroad_m[1])
    assert int(ortho.gate_owner[cell]) == 1
    assert int(diag.gate_owner[cell]) == 1
    assert blocked[0] == 0.0
    assert float(diag_values[0, 0]) == pytest.approx(float(diag.gate_offroad_m[1]) + 1.0 + math.sqrt(2))
    assert float(diag_values[0, 0]) < float(ortho_values[0, 0])


@pytest.mark.parametrize("diagonal", [False, True])
def test_equal_cost_gates_keep_row_major_settlement_and_the_first_predecessor(diagonal):
    dem = np.zeros((9, 9), dtype=np.float32)
    segments = np.array([[0.5, 0.5, 8.5, 0.5], [0.5, 8.5, 8.5, 8.5]])
    field = build_haul_field(dem, np.ones_like(dem, dtype=bool), segments, diagonal=diagonal)
    cells = sorted(((r, c) for r in range(1, 8) for c in range(9)),
                   key=lambda cell: (min(cell[0], 8 - cell[0]), *cell))
    np.testing.assert_array_equal(field.access_order, [row * 9 + col for row, col in cells])
    route = query_route(field, (4.5, 4.5))
    assert route["points"] == [(4.5, row + 0.5) for row in range(5)]


def test_closed_diagonal_keeps_the_existing_cache_key(tmp_path) -> None:
    from experiments.haul_field_cache import _cache_key

    dem = np.zeros((2, 2), dtype=np.float64)
    buildable = np.ones((2, 2), dtype=np.uint8)
    segments = np.zeros((1, 4), dtype=np.float64)
    signature = (("dem_1m.npy", 1, 1),)
    plain = _cache_key(tmp_path, signature, "{}", None, dem, buildable, segments)
    closed = _cache_key(tmp_path, signature, "{}", None, dem, buildable, segments, diagonal=False)
    opened = _cache_key(tmp_path, signature, "{}", None, dem, buildable, segments, diagonal=True)
    higher_weight = _cache_key(
        tmp_path,
        signature,
        "{}",
        None,
        dem,
        buildable,
        segments,
        access_elevation_weight=2.0,
    )
    assert plain == closed
    assert opened != closed
    assert higher_weight != closed


def test_concurrent_requests_for_one_key_build_the_field_once(tmp_path, monkeypatch) -> None:
    import threading
    import time

    import experiments.haul_field_cache as cache

    scene = tmp_path / "scene"
    scene.mkdir()
    dem, buildable, segments, _origin, _site = _valley()
    np.save(scene / "dem_1m.npy", dem)
    np.save(scene / "road_segments_local.npy", segments)
    np.save(scene / "road_segment_kind.npy", np.zeros(len(segments), np.int8))
    np.save(scene / "obstacle_mask_1m.npy", (buildable == 0).astype(np.uint8))
    builds = []
    real_build = cache.build_haul_field

    def slow_build(*args, **kwargs):
        builds.append(1)
        time.sleep(0.5)
        return real_build(*args, **kwargs)

    monkeypatch.setattr(cache, "build_haul_field", slow_build)
    statuses = []

    def request():
        result = cache.get_or_build_haul_field(
            scene, dem, buildable.astype(bool), segments, None, None, uses_landuse=False,
        )
        statuses.append(result.status)

    threads = [threading.Thread(target=request) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert len(builds) == 1
    assert sorted(statuses) == ["built", "disk_hit"]


def test_haul_field_cache_round_trips_elevation_weight(tmp_path) -> None:
    from experiments.haul_field_cache import get_or_build_haul_field

    scene = tmp_path / "scene"
    scene.mkdir()
    dem, buildable, segments, _origin, site = _valley()
    np.save(scene / "dem_1m.npy", dem)
    np.save(scene / "road_segments_local.npy", segments)
    np.save(scene / "road_segment_kind.npy", np.zeros(len(np.load(scene / "road_segments_local.npy")), np.int8))
    np.save(scene / "obstacle_mask_1m.npy", (buildable == 0).astype(np.uint8))

    first = get_or_build_haul_field(
        scene,
        dem,
        buildable.astype(bool),
        segments,
        None,
        None,
        uses_landuse=False,
        access_elevation_weight=0.0,
    )
    second = get_or_build_haul_field(
        scene,
        dem,
        buildable.astype(bool),
        segments,
        None,
        None,
        uses_landuse=False,
        access_elevation_weight=0.0,
    )
    changed = get_or_build_haul_field(
        scene,
        dem,
        buildable.astype(bool),
        segments,
        None,
        None,
        uses_landuse=False,
        access_elevation_weight=2.0,
    )

    assert first.status == "built"
    assert second.status == "disk_hit"
    assert first.key == second.key
    assert first.field.access_elevation_weight == 0.0
    assert second.field.access_elevation_weight == 0.0
    assert changed.key != first.key
    first_values, _first_blocked = query_exact(first.field, np.asarray([site]))
    second_values, _second_blocked = query_exact(second.field, np.asarray([site]))
    assert second_values == pytest.approx(first_values)
