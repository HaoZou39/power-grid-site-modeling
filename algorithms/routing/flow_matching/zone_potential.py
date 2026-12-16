"""Analytical gradients of local polygon clearance penalties, in world metres."""

import numpy as np
import shapely
from shapely.geometry.polygon import orient
import torch


def _pivot_displacement(hull, anchor, unit, length, margin):
    """Rotate the movable end just beyond the nearest angular silhouette."""
    normal = np.stack((-unit[:, 1], unit[:, 0]), axis=1)
    along = unit @ hull.T - (unit * anchor).sum(axis=1)[:, None]
    across = normal @ hull.T - (normal * anchor).sum(axis=1)[:, None]
    theta = np.arctan2(across, along)
    # A disk of the steering margin subtends this angle at the fixed pivot.
    pad = np.arcsin(np.minimum(1., margin / np.maximum(np.hypot(along, across), 1e-12)))
    left, right = (theta + pad).max(axis=1), (theta - pad).min(axis=1)
    turn = np.where(np.abs(left) <= np.abs(right), left, right)
    displacement = length[:, None] * ((np.cos(turn) - 1.)[:, None] * unit + np.sin(turn)[:, None] * normal)
    # A backwards turn cannot use this local, forward tangent construction.
    cost = np.where(np.abs(turn) < np.pi / 2, np.square(displacement).sum(axis=1), np.inf)
    return displacement, cost


class ZonePotential:
    def __init__(self, tower_zones, span_zones, radius):
        self.radius = radius
        self.towers = shapely.union_all(tower_zones)
        shapely.prepare(self.towers)
        self.tower_tree = shapely.STRtree(shapely.get_parts(self.towers))
        if tower_zones:
            # CCW shells and CW holes both put free space on the right of an edge.
            rings = shapely.get_rings([orient(p) for p in self.tower_tree.geometries])
            xy, ring = shapely.get_coordinates(rings, return_index=True)
            valid = (ring[:-1] == ring[1:]) & (xy[:-1] != xy[1:]).any(axis=1)
            self.edge_start, self.edge_end = xy[:-1][valid], xy[1:][valid]
            self.edges = shapely.STRtree(shapely.linestrings(np.stack((self.edge_start, self.edge_end), axis=1)))
        self.spans = shapely.STRtree(shapely.get_parts(shapely.union_all(span_zones)))
        # Extrema along any span normal lie on the convex hull. Actual contact
        # is always queried on the original polygon, including holes.
        self.hulls = [np.asarray(p.convex_hull.exterior.coords)[:-1] for p in self.spans.geometries]

    @classmethod
    def from_problem(cls, problem):
        if problem.no_tower_zones or problem.no_cross_zones:
            span_zones = getattr(problem, "span_guidance_zones", problem.no_cross_zones)
            return cls(problem.no_tower_zones, span_zones, problem.constraints.tower_radius_m)
        return None

    def _tower_gradient(self, xy, margin):
        result = np.zeros_like(xy)
        rows = np.unique(self.tower_tree.query(shapely.points(xy), predicate="dwithin", distance=margin)[0])
        if not len(rows):
            return result
        points = xy[rows]
        nearest = self.edges.nearest(shapely.points(points))
        a = self.edge_start[nearest]
        edge = self.edge_end[nearest] - a
        t = ((points - a) * edge).sum(axis=1) / np.square(edge).sum(axis=1)
        closest = a + np.clip(t, 0., 1.)[:, None] * edge
        displacement = points - closest
        distance = np.linalg.norm(displacement, axis=1)
        sign = np.where(shapely.contains_xy(self.towers, points[:, 0], points[:, 1]), -1., 1.)
        outward = np.stack((edge[:, 1], -edge[:, 0]), axis=1) / np.linalg.norm(edge, axis=1)[:, None]
        away = distance > 0.
        outward[away] = displacement[away] * (sign[away] / distance[away])[:, None]
        result[rows] = -2. * (margin - sign * distance).clip(min=0.)[:, None] * outward
        return result

    def _span_gradients(self, starts, ends, move_start, move_end, margin):
        grad_a, grad_b = np.zeros_like(starts), np.zeros_like(ends)
        delta = ends - starts
        length = np.linalg.norm(delta, axis=1)
        valid = np.flatnonzero(length > 0.)
        lines = shapely.linestrings(np.stack((starts[valid], ends[valid]), axis=1))
        rows, zones = self.spans.query(lines, predicate="dwithin", distance=margin)
        if not len(rows):
            return grad_a, grad_b
        lines, polygons = lines[rows], self.spans.geometries[zones]
        rows = valid[rows]
        hit = shapely.intersects(lines, polygons)

        if (~hit).any():
            ids = rows[~hit]
            segment = shapely.shortest_line(polygons[~hit], lines[~hit])
            near = shapely.get_coordinates(segment).reshape(-1, 2, 2)
            away = near[:, 1] - near[:, 0]
            distance = np.linalg.norm(away, axis=1)
            force = (-2. * (margin - distance).clip(min=0.) / distance)[:, None] * away
            t = (((near[:, 1] - starts[ids]) * delta[ids]).sum(axis=1) / np.square(length[ids])).clip(0., 1.)
            np.add.at(grad_a, ids, (1. - t[:, None]) * force)
            np.add.at(grad_b, ids, t[:, None] * force)

        # For an actual crossing, pushing toward the nearest entry/exit edge
        # can slide a tower along the line and leave the whole span crossing.
        # Compare translation of both towers against pivoting either movable
        # end; the alternatives are measured in squared metres of tower motion.
        for zone in np.unique(zones[hit]):
            ids = rows[hit & (zones == zone)]
            unit = delta[ids] / length[ids, None]
            normal = np.stack((-unit[:, 1], unit[:, 0]), axis=1)
            origin = (starts[ids] * normal).sum(axis=1)
            support = normal @ self.hulls[zone].T
            left = support.max(axis=1) - origin
            right = origin - support.min(axis=1)
            side = np.where(left <= right, 1., -1.)
            shift = (margin + np.minimum(left, right).clip(min=0.))[:, None] * side[:, None] * normal
            translate = move_start[ids] & move_end[ids]
            cost = np.where(translate, 2 * np.square(shift).sum(axis=1), np.inf)
            shift_a = np.where(move_start[ids, None], shift, 0.)
            shift_b = np.where(move_end[ids, None], shift, 0.)
            for fix_start in (True, False):
                anchor, direction = (starts[ids], unit) if fix_start else (ends[ids], -unit)
                pivot, pivot_cost = _pivot_displacement(self.hulls[zone], anchor, direction, length[ids], margin)
                allowed = move_end[ids] if fix_start else move_start[ids]
                better = allowed & (pivot_cost < cost)
                cost[better] = pivot_cost[better]
                shift_a[better] = 0. if fix_start else pivot[better]
                shift_b[better] = pivot[better] if fix_start else 0.
            np.add.at(grad_a, ids, -2. * shift_a)
            np.add.at(grad_b, ids, -2. * shift_b)
        return grad_a, grad_b

    def linearized_loss(self, chain, counts, margin):
        """Differentiate the local energy with detached boundaries and escape directions."""
        xy = chain.detach().cpu().numpy().astype(np.float64)
        m = counts.detach().cpu().numpy()
        grad = np.zeros_like(xy)
        slots = np.arange(xy.shape[1])[None, :]
        finite = np.isfinite(xy).all(axis=2)
        if len(self.tower_tree):
            rows, cols = np.nonzero((slots > 0) & (slots <= m[:, None]) & finite)
            grad[rows, cols] = self._tower_gradient(xy[rows, cols], self.radius + margin)
        if len(self.spans):
            rows, cols = np.nonzero((slots[:, :-1] <= m[:, None]) & finite[:, :-1] & finite[:, 1:])
            a, b = self._span_gradients(xy[rows, cols], xy[rows, cols + 1], cols > 0, cols < m[rows], margin)
            grad[rows, cols] += a
            grad[rows, cols + 1] += b
        return (chain * torch.as_tensor(grad, dtype=chain.dtype, device=chain.device)).sum()
