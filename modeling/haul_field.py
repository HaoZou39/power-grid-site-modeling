"""一次建好的进站距离场。

使用多源 Dijkstra 按每步水平距离加高程变化惩罚选路。长度和累计高差仍单独记录。
搜索开始时调用 `build_haul_field` 一次，之后用 `query_exact` 查表。
走不通的站址记为不可行，目标值保持 0，不写入哨兵距离。
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, replace
from time import perf_counter

import numpy as np
from numba import njit

from modeling.construction_cost import build_approach_grid, rasterize_road_mask
from modeling.haul_projection import exact_connector, nearest_on_segments as _nearest_on_segments, project_gate_centers
from modeling.logistics_cost import RoadNetwork, RoadOriginRoutes, nearest_road_point


_LOGGER = logging.getLogger("uvicorn.error")

# 查表列顺序。有进货原点时在前面加上沿路长度。引导式多目标搜索的目标名单直接使用这组名字。
HAUL_COLUMNS_WITHOUT_ORIGIN = ("offroad_haul_m", "haul_rise_m")
HAUL_COLUMNS_WITH_ORIGIN = ("road_haul_m",) + HAUL_COLUMNS_WITHOUT_ORIGIN


def _connector_crosses(
    start: tuple[float, float],
    end: tuple[float, float],
    blocked: np.ndarray | None,
    walkable: np.ndarray | None = None,
) -> bool:
    """Walk grid crossings from the site or gate to the road contact."""
    x0, y0 = start
    x1, y1 = end
    dx, dy = x1 - x0, y1 - y0
    col, row = math.floor(x0), math.floor(y0)
    end_col, end_row = math.floor(x1), math.floor(y1)
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    height, width = (walkable if walkable is not None else blocked).shape

    def forbidden(r, c):
        if not (0 <= r < height and 0 <= c < width):
            return False
        # Only the existing road's contact cell can override ordinary land use.
        if blocked is not None and blocked[r, c]:
            return True
        return walkable is not None and (r, c) != (end_row, end_col) and not walkable[r, c]

    while (row, col) != (end_row, end_col):
        if forbidden(row, col):
            return True
        tx = (col + (sx > 0) - x0) / dx if col != end_col else math.inf
        ty = (row + (sy > 0) - y0) / dy if row != end_row else math.inf
        # At an interior grid vertex, apply the same no-corner-cut rule as Dijkstra.
        if tx == ty and 0 < tx < 1 and (forbidden(row, col + sx) or forbidden(row + sy, col)):
            return True
        if tx <= ty:
            col += sx
        if ty <= tx:
            row += sy
    return forbidden(end_row, end_col)


def _ambiguous_projection(start, end, segment) -> bool:
    x0, y0 = start
    x, y = end
    error = 32 * math.ulp(max(1., abs(x0), abs(y0), *map(abs, segment)))
    if abs(x - round(x)) <= error or abs(y - round(y)) <= error:
        return True
    c0, r0, c1, r1 = map(math.floor, (x0, y0, x, y))
    if c0 == c1 or r0 == r1:
        return False
    if abs(c1 - c0) > 1 or abs(r1 - r0) > 1:
        return True
    # Adjacent diagonal cells share one vertex. Only recompute near collinearity.
    vx, vy = max(c0, c1) - x0, max(r0, r1) - y0
    return abs(vx * (y - y0) - vy * (x - x0)) <= 2 * error


def _checked_contact(start, contact, segment, blocked, walkable) -> tuple[float, float] | None:
    start = tuple(map(float, start))
    contact = tuple(map(float, contact))
    x, y = contact
    if _ambiguous_projection(start, contact, segment):
        start, contact = exact_connector(start, segment)
        # A coordinate immediately below an integer may round up when stored.
        x, y = (math.nextafter(float(v), -math.inf) if math.floor(float(v)) > math.floor(v)
                else float(v) for v in contact)
    if _connector_crosses(start, contact, blocked, walkable):
        return None
    return x, y


def access_barrier_mask(
    segments: np.ndarray,
    segment_kinds: np.ndarray | None,
    shape: tuple[int, int],
    connector_blocked: np.ndarray | None = None,
) -> np.ndarray:
    """Combine protected land and surface transport barriers for every connector."""
    blocked = np.zeros(shape, dtype=bool) if connector_blocked is None else np.asarray(connector_blocked, dtype=bool)
    if blocked.shape != shape:
        raise ValueError("connector_blocked must match the scene grid")
    if segment_kinds is not None:
        surface = np.isin(segment_kinds, [1, 2])
        if surface.any():
            blocked = blocked | rasterize_road_mask(np.asarray(segments)[surface], shape, allow_empty=True)
    return blocked


def haul_column_names(include_road_haul: bool) -> tuple[str, ...]:
    """进站目标的列名。顺序与 `query_exact` 的返回列一致。"""

    if include_road_haul:
        return HAUL_COLUMNS_WITH_ORIGIN
    return HAUL_COLUMNS_WITHOUT_ORIGIN


class UnreachableAccess(ValueError):
    """A valid query has no legal connector or origin-reachable road contact."""


@dataclass(frozen=True)
class HaulField:
    """格子中心上的进站长度。没有进货原点时不记录 `road_m`。"""

    dem: np.ndarray
    buildable: np.ndarray
    segments: np.ndarray
    origin: tuple[float, float] | None
    offroad_m: np.ndarray
    access_rise_m: np.ndarray
    road_m: np.ndarray | None
    reachable: np.ndarray
    road_cells: np.ndarray
    segment_kinds: np.ndarray | None = None
    geometry: object | None = None
    access_elevation_weight: float = 1.0
    road_routes: RoadOriginRoutes | None = None
    gate_count: int = 0
    reachable_gate_count: int = 0
    unreachable_gate_count: int = 0
    predecessor: np.ndarray | None = None
    gate_owner: np.ndarray | None = None
    gate_cells: np.ndarray | None = None
    gate_contacts: np.ndarray | None = None
    gate_contact_edges: np.ndarray | None = None
    # Intrinsic connector legality is independent of reachability from the origin.
    gate_valid: np.ndarray | None = None
    gate_reachable: np.ndarray | None = None
    gate_road_m: np.ndarray | None = None
    gate_offroad_m: np.ndarray | None = None
    gate_rise_m: np.ndarray | None = None
    diagonal: bool = False
    access_order: np.ndarray | None = None
    connector_blocked: np.ndarray | None = None


_PREDECESSOR_UNREACHABLE = np.int8(0)
_PREDECESSOR_GATE = np.int8(1)
# Codes 0 and 1 denote an unreachable cell and a gate. Only codes 2–9 are steps.
PREDECESSOR_OFFSETS = ((0, 0), (0, 0), (-1, 0), (1, 0), (0, -1),
                       (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))


def build_haul_field(
    dem: np.ndarray,
    buildable: np.ndarray,
    segments: np.ndarray,
    origin: tuple[float, float] | None = None,
    diagonal: bool = False,
    access_elevation_weight: float = 1.0,
    connector_blocked: np.ndarray | None = None,
    segment_kinds: np.ndarray | None = None,
) -> HaulField:
    """从所有可用进站口做多源 Dijkstra，选择加权代价最低的可建设路径。"""

    started = perf_counter()
    if dem.ndim != 2 or dem.shape != buildable.shape:
        raise ValueError("dem and buildable must be 2D arrays of the same shape")
    if not math.isfinite(access_elevation_weight) or access_elevation_weight < 0:
        raise ValueError("access_elevation_weight must be finite and non-negative")
    height, width = dem.shape
    kinds = np.zeros(len(segments), dtype=np.int8) if segment_kinds is None else np.asarray(segment_kinds)
    if kinds.shape != (len(segments),) or not np.isin(kinds, [0, 1, 2, 3]).all():
        raise ValueError("segment_kinds must align with segments and use codes 0..3")
    access_ids = np.flatnonzero(kinds == 0)
    if not len(access_ids):
        raise ValueError("at least one access road is required")
    connector_blocked = access_barrier_mask(segments, kinds, dem.shape, connector_blocked)
    buildable = np.asarray(buildable, dtype=bool) & ~connector_blocked
    geometry = build_approach_grid(np.asarray(segments)[access_ids], buildable)
    on_road = np.zeros((height, width), dtype=bool)
    for row, col in geometry.road_cells:
        on_road[row, col] = True
    gates = sorted(geometry.gates)
    offroad = np.zeros((height, width), dtype=np.float64)
    rise = np.zeros((height, width), dtype=np.float64)
    selection_cost = np.full((height, width), np.inf, dtype=np.float64)
    road = None if origin is None else np.zeros((height, width), dtype=np.float64)
    reachable = np.zeros((height, width), dtype=bool)
    predecessor = np.zeros((height, width), dtype=np.int8)
    gate_owner = np.full((height, width), -1, dtype=np.int32)
    seeds: list[tuple[int, int]] = []
    centers = np.array([geometry.center(gate) for gate in gates], dtype=np.float64)
    contacts, contact_edges = project_gate_centers(centers, np.asarray(segments)[access_ids])
    contact_edges = access_ids[contact_edges]
    gate_valid = np.zeros(len(gates), dtype=bool)
    gate_reachable = np.zeros(len(gates), dtype=bool)
    gate_road_m = np.zeros(len(gates), dtype=np.float64)
    gate_offroad_m = np.zeros(len(gates), dtype=np.float64)
    gate_rise_m = np.zeros(len(gates), dtype=np.float64)
    routes = None if origin is None else RoadNetwork(segments).routes_from(origin)
    reachable_gate_count = 0
    # 有进货原点时，offroad_m 已加上原点到道路的直线空隙，以便和 TerrainHaulCost.measures 一致。
    # 没有原点时，这张表只是站址走到进站口的长度。
    for gate_index, (gate, center, contact, contact_edge) in enumerate(zip(gates, centers, contacts, contact_edges)):
        # The straight link from a gate to the OSM centreline is new road, not OSM travel.
        contact_point = _checked_contact(center, contact, segments[contact_edge], connector_blocked, buildable)
        if contact_point is None:
            continue
        contacts[gate_index] = contact_point
        gate_valid[gate_index] = True
        route = None
        if routes is not None:
            projection = routes.network.projection_on_edge(contact_point, int(contact_edge))
            if not routes.is_reachable(projection):
                continue
            route = routes.route_to_projection(contact_point, projection)
        step = math.hypot(float(center[0]) - contact_point[0], float(center[1]) - contact_point[1])
        gate_rise = 0.0 if step == 0.0 else abs(geometry.elevation(dem, (float(center[0]), float(center[1]))) - _elevation_on_grid(geometry, dem, contact_point))
        offroad[gate] = step
        rise[gate] = gate_rise
        selection_cost[gate] = step + access_elevation_weight * gate_rise
        if route is not None and road is not None:
            road[gate] = float(route["road_m"])
            offroad[gate] = float(route["offroad_m"]) + step
        reachable[gate] = True
        predecessor[gate] = _PREDECESSOR_GATE
        gate_owner[gate] = gate_index
        gate_reachable[gate_index] = True
        gate_road_m[gate_index] = 0.0 if road is None else road[gate]
        gate_offroad_m[gate_index] = offroad[gate]
        gate_rise_m[gate_index] = rise[gate]
        seeds.append(gate)
        reachable_gate_count += 1
    unreachable_gate_count = len(gates) - reachable_gate_count
    if origin is not None and reachable_gate_count == 0:
        _LOGGER.warning(
            "haul_field.build status=failed elapsed_s=%.3f shape=%sx%s gates=%s reason=no_reachable_gate",
            perf_counter() - started,
            height,
            width,
            len(gates),
        )
        raise ValueError(
            "origin cannot reach any valid road gate "
            f"(total_gates={len(gates)}, reachable_gates=0, unreachable_gates={unreachable_gate_count})"
        )
    access_order = _expand_dijkstra(
        geometry,
        dem,
        on_road,
        offroad,
        rise,
        road,
        reachable,
        predecessor,
        gate_owner,
        seeds,
        selection_cost,
        diagonal=diagonal,
        access_elevation_weight=access_elevation_weight,
    )
    field = HaulField(
        dem=dem,
        buildable=buildable,
        segments=segments,
        origin=None if origin is None else (float(origin[0]), float(origin[1])),
        offroad_m=offroad,
        access_rise_m=rise,
        road_m=road,
        reachable=reachable,
        road_cells=on_road,
        geometry=geometry,
        segment_kinds=kinds,
        access_elevation_weight=access_elevation_weight,
        road_routes=routes,
        gate_count=len(gates),
        reachable_gate_count=reachable_gate_count,
        unreachable_gate_count=unreachable_gate_count,
        predecessor=predecessor,
        gate_owner=gate_owner,
        gate_cells=np.asarray(gates, dtype=np.int32).reshape((-1, 2)),
        gate_contacts=contacts,
        gate_contact_edges=contact_edges.astype(np.int32, copy=False),
        gate_valid=gate_valid,
        gate_reachable=gate_reachable,
        gate_road_m=gate_road_m,
        gate_offroad_m=gate_offroad_m,
        gate_rise_m=gate_rise_m,
        diagonal=diagonal,
        access_order=access_order,
        connector_blocked=connector_blocked,
    )
    _LOGGER.info(
        "haul_field.build status=ok elapsed_s=%.3f shape=%sx%s gates=%s reachable_gates=%s origin=%s diagonal=%s elevation_weight=%s",
        perf_counter() - started,
        height,
        width,
        len(gates),
        reachable_gate_count,
        origin is not None,
        diagonal,
        access_elevation_weight,
    )
    return field


def bind_haul_origin(field: HaulField, routes: RoadOriginRoutes | None) -> HaulField:
    """Reuse the selected Dijkstra paths, preserving each length addition."""
    origin = None if routes is None else routes.origin
    if origin == field.origin:
        return replace(field, road_routes=routes)
    assert field.gate_cells is not None and field.gate_contacts is not None
    assert field.gate_contact_edges is not None and field.gate_reachable is not None
    assert field.gate_valid is not None
    assert field.gate_owner is not None and field.predecessor is not None
    assert field.access_order is not None
    geometry = _geometry(field)
    gate_offroad = np.zeros(field.gate_count, dtype=np.float64)
    gate_road = np.zeros(field.gate_count, dtype=np.float64)
    active = np.zeros(field.gate_count, dtype=bool)
    for index, (cell, contact, edge) in enumerate(zip(field.gate_cells, field.gate_contacts, field.gate_contact_edges)):
        if not field.gate_valid[index]:
            continue
        point = (float(contact[0]), float(contact[1]))
        measured = None
        if routes is not None:
            projection = routes.network.projection_on_edge(point, int(edge))
            if not routes.is_reachable(projection):
                continue
            measured = routes.route_to_projection(point, projection)
        center = geometry.center(tuple(int(value) for value in cell))
        step = math.hypot(center[0] - point[0], center[1] - point[1])
        gate_offroad[index] = step if measured is None else float(measured["offroad_m"]) + step
        gate_road[index] = 0.0 if measured is None else float(measured["road_m"])
        active[index] = True
    if routes is not None and not np.any(active):
        raise ValueError(
            "origin cannot reach any valid road gate "
            f"(total_gates={field.gate_count}, reachable_gates=0, unreachable_gates={field.gate_count})"
        )
    if not np.array_equal(active, field.gate_reachable):
        raise ValueError("cached haul field has a different set of reachable gates")
    offroad = _replay_access_lengths(field.access_order, field.predecessor, field.gate_owner, gate_offroad)
    road = None
    if routes is not None:
        road = np.zeros_like(field.offroad_m)
        road[field.reachable] = gate_road[field.gate_owner[field.reachable]]
    return replace(field, origin=origin, road_routes=routes, offroad_m=offroad, road_m=road,
                   gate_offroad_m=gate_offroad, gate_road_m=gate_road)


@njit
def _replay_access_lengths(order, predecessor, owner, gate_offroad):
    result = np.zeros(predecessor.shape, dtype=np.float64)
    width = predecessor.shape[1]
    for node in order:
        row, col = node // width, node % width
        code = predecessor[row, col]
        if code == 1:
            result[row, col] = gate_offroad[owner[row, col]]
        else:
            dr, dc = PREDECESSOR_OFFSETS[code]
            result[row, col] = result[row + dr, col + dc] + math.sqrt(dr * dr + dc * dc)
    return result


def _expand_dijkstra(
    geometry: object,
    dem: np.ndarray,
    on_road: np.ndarray,
    offroad: np.ndarray,
    rise: np.ndarray,
    road: np.ndarray | None,
    reachable: np.ndarray,
    predecessor: np.ndarray,
    gate_owner: np.ndarray,
    seeds: list[tuple[int, int]],
    selection_cost: np.ndarray,
    *,
    diagonal: bool,
    access_elevation_weight: float,
) -> np.ndarray:
    """按水平长度加逐步高程惩罚排序扩展可建设格子。"""

    return _expand_dijkstra_compiled(
        dem,
        geometry.buildable != 0,
        on_road,
        road,
        offroad,
        rise,
        reachable,
        predecessor,
        gate_owner,
        selection_cost,
        np.asarray(seeds, dtype=np.int64).reshape((-1, 2)),
        diagonal,
        access_elevation_weight,
        np.int32 if dem.size <= np.iinfo(np.int32).max else np.int64,
    )


@njit(inline="always")
def _precedes(cost, node, other_cost, other_node):
    return cost < other_cost or (cost == other_cost and node < other_node)


@njit(inline="always")
def _sift_up(nodes, priorities, positions, slot, node, cost):
    while slot > 0:
        parent = (slot - 1) // 4
        parent_node = nodes[parent]
        parent_cost = priorities[parent]
        if not _precedes(cost, node, parent_cost, parent_node):
            break
        nodes[slot] = parent_node
        priorities[slot] = parent_cost
        positions[parent_node] = slot
        slot = parent
    nodes[slot] = node
    priorities[slot] = cost
    positions[node] = slot


@njit(inline="always")
def _replace_root(nodes, priorities, positions, size):
    node, cost = nodes[size], priorities[size]
    slot = 0
    child = 1
    while child < size:
        best = child
        best_node, best_cost = nodes[child], priorities[child]
        for offset in range(1, 4):
            sibling = child + offset
            if sibling >= size:
                break
            candidate, priority = nodes[sibling], priorities[sibling]
            if _precedes(priority, candidate, best_cost, best_node):
                best = sibling
                best_node, best_cost = candidate, priority
        if not _precedes(best_cost, best_node, cost, node):
            break
        nodes[slot] = best_node
        priorities[slot] = best_cost
        positions[best_node] = slot
        slot = best
        child = 4 * slot + 1
    nodes[slot] = node
    priorities[slot] = cost
    positions[node] = slot


@njit(cache=True, nogil=True)
def _expand_dijkstra_compiled(
    dem: np.ndarray,
    walkable: np.ndarray,
    on_road: np.ndarray,
    road: np.ndarray | None,
    offroad: np.ndarray,
    rise: np.ndarray,
    reachable: np.ndarray,
    predecessor: np.ndarray,
    gate_owner: np.ndarray,
    selection_cost: np.ndarray,
    seeds: np.ndarray,
    diagonal: bool,
    access_elevation_weight: float,
    index_dtype,
) -> np.ndarray:
    height, width = dem.shape
    node_count = height * width
    # Only frontier slots are touched. The position map also marks settled cells.
    heap = np.empty(node_count, dtype=index_dtype)
    priorities = np.empty(node_count, dtype=np.float64)
    positions = np.full(node_count, -1, dtype=index_dtype)
    order = np.empty(node_count, dtype=np.int32)
    heap_size = 0
    settled = 0
    for row, col in seeds:
        node = row * width + col
        _sift_up(heap, priorities, positions, heap_size, node, selection_cost[row, col])
        heap_size += 1

    row_steps = (-1, 1, 0, 0, -1, -1, 1, 1)
    col_steps = (0, 0, -1, 1, -1, 1, -1, 1)
    direction_count = 8 if diagonal else 4
    diagonal_step = math.sqrt(2.0)
    while heap_size > 0:
        node, current_cost = heap[0], priorities[0]
        order[settled] = node
        settled += 1
        positions[node] = -2
        heap_size -= 1
        if heap_size:
            _replace_root(heap, priorities, positions, heap_size)

        row, col = node // width, node % width
        elevation = dem[row, col]
        length = offroad[row, col]
        current_rise = rise[row, col]
        owner = gate_owner[row, col]
        for direction in range(direction_count):
            dr, dc = row_steps[direction], col_steps[direction]
            nr, nc = row + dr, col + dc
            if nr < 0 or nr >= height or nc < 0 or nc >= width:
                continue
            if on_road[nr, nc] or not walkable[nr, nc]:
                continue
            if direction >= 4 and (not walkable[row, nc] or not walkable[nr, col]):
                continue
            neighbor = nr * width + nc
            slot = positions[neighbor]
            if slot == -2:
                continue
            step = diagonal_step if direction >= 4 else 1.0
            rise_step = abs(dem[nr, nc] - elevation)
            cost = current_cost + step + access_elevation_weight * rise_step
            if reachable[nr, nc] and cost >= selection_cost[nr, nc]:
                continue

            selection_cost[nr, nc] = cost
            if road is not None:
                road[nr, nc] = road[row, col]
            offroad[nr, nc] = length + step
            rise[nr, nc] = current_rise + rise_step
            reachable[nr, nc] = True
            predecessor[nr, nc] = _predecessor_code_numba(dr, dc)
            gate_owner[nr, nc] = owner
            if slot == -1:
                slot = heap_size
                heap_size += 1
            _sift_up(heap, priorities, positions, slot, neighbor, cost)
    return order[:settled].copy()


@njit
def _predecessor_code_numba(row_step: int, col_step: int) -> np.int8:
    if row_step == -1:
        return np.int8(3 if col_step == 0 else (9 if col_step == -1 else 8))
    if row_step == 1:
        return np.int8(2 if col_step == 0 else (7 if col_step == -1 else 6))
    return np.int8(5 if col_step == -1 else 4)


def _elevation_on_grid(geometry: object, dem: np.ndarray, point: tuple[float, float]) -> float:
    """读取高程。道路接触点若刚超出网格，改用网格内最近的格子。"""

    height, width = dem.shape
    x = min(max(float(point[0]), 0.0), width - 1e-6)
    y = min(max(float(point[1]), 0.0), height - 1e-6)
    return geometry.elevation(dem, (x, y))


def query_exact(field: HaulField, sites: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """返回进站各列和一个不可行标记。不可行的那一行保持 0。"""

    if sites.ndim != 2 or sites.shape[1] != 2:
        raise ValueError("sites must have shape [N, 2]")
    if not np.isfinite(sites).all():
        raise ValueError("sites must contain finite coordinates")
    names = haul_column_names(field.road_m is not None)
    values = np.zeros((len(sites), len(names)), dtype=np.float64)
    blocked = np.zeros(len(sites), dtype=np.float64)
    for index, site in enumerate(sites):
        point = (float(site[0]), float(site[1]))
        if not (0 <= point[0] < field.dem.shape[1] and 0 <= point[1] < field.dem.shape[0]):
            blocked[index] = 1.0
            continue
        try:
            row = _measures_at(field, point)
        except UnreachableAccess:
            blocked[index] = 1.0
            continue
        if row is None:
            blocked[index] = 1.0
            continue
        values[index] = [row[name] for name in names]
    return values, blocked


def query_route(field: HaulField, site: tuple[float, float]) -> dict[str, object]:
    """Reconstruct the exact path whose metrics are returned by ``query_exact``."""

    site = (float(site[0]), float(site[1]))
    geometry = _geometry(field)
    cell = geometry.cell(site)
    assert cell is not None
    if not field.road_cells[cell] and not geometry.can_walk(cell):
        raise ValueError("site cell is not buildable")
    measured = _measures_at(field, site)
    if measured is None:
        raise ValueError("no buildable path from the site to the road")
    if field.road_cells[cell]:
        approach, gate_index, contact, contact_edge = _route_from_road_cell(field, geometry, site)
    else:
        approach, gate_index, contact, contact_edge = _route_from_predecessors(field, geometry, cell, site)
    slope = _max_slope_deg(field, geometry, approach)
    points = approach
    if field.origin is not None:
        routes = field.road_routes or RoadNetwork(field.segments).routes_from(field.origin)
        projection = routes.network.projection_on_edge(contact, contact_edge)
        road_route = routes.route_to_projection(contact, projection)
        points = _join_points([*road_route["points"], *approach])
    result: dict[str, object] = {
        **measured,
        "access_slope_deg": slope,
        "points": points,
        "gate_index": gate_index,
        "road_contact": contact,
        "road_segment_id": contact_edge,
    }
    return result


def _route_from_road_cell(
    field: HaulField,
    geometry: object,
    site: tuple[float, float],
) -> tuple[list[tuple[float, float]], int | None, tuple[float, float], int]:
    contact, edge = _access_contact(field, site)
    return _dedupe_points([contact, site]), None, contact, edge


def _route_from_predecessors(
    field: HaulField,
    geometry: object,
    cell: tuple[int, int],
    site: tuple[float, float],
) -> tuple[list[tuple[float, float]], int, tuple[float, float], int]:
    if (
        field.predecessor is None
        or field.gate_owner is None
        or field.gate_cells is None
        or field.gate_contacts is None
        or field.gate_contact_edges is None
    ):
        raise ValueError("haul field does not contain route reconstruction data")
    gate_index = int(field.gate_owner[cell])
    if gate_index < 0:
        raise ValueError("no buildable path from the site to the road")
    chain = [cell]
    cursor = cell
    while int(field.predecessor[cursor]) != int(_PREDECESSOR_GATE):
        code = int(field.predecessor[cursor])
        if not 2 <= code < len(PREDECESSOR_OFFSETS):
            raise ValueError("haul field predecessor chain is incomplete")
        delta = PREDECESSOR_OFFSETS[code]
        cursor = cursor[0] + delta[0], cursor[1] + delta[1]
        chain.append(cursor)
        if len(chain) > field.reachable.size:
            raise ValueError("haul field predecessor chain contains a cycle")
    expected_gate = tuple(int(value) for value in field.gate_cells[gate_index])
    if cursor != expected_gate:
        raise ValueError("haul field gate ownership does not match its predecessor chain")
    contact = tuple(float(value) for value in field.gate_contacts[gate_index])
    approach = [contact, *(geometry.center(item) for item in reversed(chain))]
    center = geometry.center(cell)
    if math.hypot(site[0] - center[0], site[1] - center[1]) > 0.05:
        approach.append(site)
    return approach, gate_index, contact, int(field.gate_contact_edges[gate_index])


def _max_slope_deg(field: HaulField, geometry: object, points: list[tuple[float, float]]) -> float:
    steepest = 0.0
    for left, right in zip(points, points[1:]):
        step = math.hypot(right[0] - left[0], right[1] - left[1])
        if step == 0.0:
            continue
        delta = abs(_elevation_on_grid(geometry, field.dem, right) - _elevation_on_grid(geometry, field.dem, left))
        steepest = max(steepest, math.degrees(math.atan(delta / step)))
    return steepest


def _dedupe_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    kept: list[tuple[float, float]] = []
    for point in points:
        normalized = (float(point[0]), float(point[1]))
        if not kept or math.hypot(normalized[0] - kept[-1][0], normalized[1] - kept[-1][1]) > 0.05:
            kept.append(normalized)
    return kept


def _join_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    kept: list[tuple[float, float]] = []
    for point in points:
        normalized = (float(point[0]), float(point[1]))
        if not kept or normalized != kept[-1]:
            kept.append(normalized)
    return kept


def _measures_at(field: HaulField, site: tuple[float, float]) -> dict[str, float] | None:
    geometry = _geometry(field)
    cell = geometry.cell(site)
    assert cell is not None
    if field.road_cells[cell]:
        return _from_road_cell(field, geometry, site)
    if not field.reachable[cell]:
        return None
    center = geometry.center(cell)
    extra = math.hypot(site[0] - center[0], site[1] - center[1])
    offroad = float(field.offroad_m[cell])
    rise = float(field.access_rise_m[cell])
    # 0.05 米沿用折线去重：站址离格子中心不超过 5 厘米时，不再另加最后一段。
    if extra > 0.05:
        offroad += extra
        rise += abs(geometry.elevation(field.dem, site) - geometry.elevation(field.dem, center))
    measured = {"offroad_haul_m": offroad, "haul_rise_m": rise}
    if field.road_m is not None:
        measured["road_haul_m"] = float(field.road_m[cell])
    return measured


def _geometry(field: HaulField):
    if field.geometry is not None:
        return field.geometry
    return build_approach_grid(field.segments[_access_ids(field)], field.buildable)


def _from_road_cell(field: HaulField, geometry: object, site: tuple[float, float]) -> dict[str, float]:
    contact, edge = _access_contact(field, site)
    length, rise, _slope = geometry.measure_polyline(field.dem, [contact, (float(site[0]), float(site[1]))])
    measured = {"offroad_haul_m": length, "haul_rise_m": rise}
    if field.origin is None:
        return measured
    routes = field.road_routes or RoadNetwork(field.segments).routes_from(field.origin)
    projection = routes.network.projection_on_edge(contact, edge)
    if not routes.is_reachable(projection):
        raise UnreachableAccess("access contact is unreachable from the origin")
    route = routes.route_to_projection(contact, projection)
    measured["road_haul_m"] = float(route["road_m"])
    measured["offroad_haul_m"] = float(route["offroad_m"]) + length
    return measured


def _access_ids(field: HaulField) -> np.ndarray:
    return np.arange(len(field.segments)) if field.segment_kinds is None else np.flatnonzero(field.segment_kinds == 0)


def _access_contact(field: HaulField, site: tuple[float, float]) -> tuple[tuple[float, float], int]:
    ids = _access_ids(field)
    contacts, edges = _nearest_on_segments(np.asarray([site], dtype=np.float64), field.segments[ids])
    edge = int(ids[edges[0]])
    contact = _checked_contact(site, contacts[0], field.segments[edge], field.connector_blocked, field.buildable)
    if contact is None:
        raise UnreachableAccess("new access connector crosses blocked cells")
    return contact, edge
