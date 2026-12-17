"""Metric candidate sites on a chord or along the extension of a neighboring span."""

import math

import numpy as np

from modeling.routing.geometry import DISTANCE_TOL_M, turn_angles
from modeling.routing.pricing import TURN_TOL_RAD


def _distances(low, high, projected, samples):
    grid = low + (high - low) * np.linspace(0, 1, samples)
    return np.hstack((np.clip(projected, low, high), (low + high) / 2, grid))


def _chord_sites(points, span, angle, core):
    edges = points[2:] - points[:-2]
    lengths = np.linalg.norm(edges, axis=1)
    ids = np.flatnonzero((lengths > DISTANCE_TOL_M) & (lengths <= 2 * span))
    length = lengths[ids, None]
    axis = edges[ids] / length
    normal = np.column_stack((-axis[:, 1], axis[:, 0]))
    origin = points[ids]
    projected = ((points[ids + 1] - origin) * axis).sum(axis=1, keepdims=True)
    low, high = np.maximum(0, length - span), np.minimum(length, span)
    s = _distances(low, high, projected, core.straighten_along_samples)

    # atan2(L*h, s*(L-s)-h*h) = angle. Avoid cancellation for small angles.
    reach = np.sqrt(np.maximum(0, span**2 - np.maximum(s, length - s)**2))
    product = s * (length - s)
    sin, cos = math.sin(angle), math.cos(angle)
    root = np.hypot(length * cos, 2 * np.sqrt(product) * sin)
    if cos >= 0:
        width = np.minimum(reach, 2 * product * sin / (root + length * cos))
    else:
        width = np.minimum(reach, (root - length * cos) / (2 * sin))
    lateral = np.linspace(-1, 1, 2 * core.straighten_side_samples + 1) if angle else np.zeros(1)
    center = origin[:, None, :] + s[..., None] * axis[:, None, :]
    offsets = width[..., None] * lateral
    sites = center[:, :, None, :] + offsets[..., None] * normal[:, None, None, :]
    index = np.broadcast_to((ids + 1)[:, None, None], offsets.shape)
    return index.ravel(), sites.reshape(-1, 2)


def _neighbor_sites(points, span, angle, core):
    # Leave a corner in place. Try extending the incoming span to a new adjacent tower.
    pivots = np.flatnonzero(turn_angles(points) > angle + TURN_TOL_RAD) + 1
    fixed = np.repeat(pivots, 2)
    step = np.tile([-1, 1], len(pivots))
    inside = (fixed + step > 0) & (fixed + step < len(points) - 1)
    fixed, step = fixed[inside], step[inside]
    incoming = points[fixed] - points[fixed - step]
    headings = np.arctan2(incoming[:, 1], incoming[:, 0])
    offsets = np.linspace(-angle, angle, 2 * core.straighten_side_samples + 1) if angle else np.zeros(1)
    directions = (headings[:, None] + offsets).ravel()
    axis = np.column_stack((np.cos(directions), np.sin(directions)))
    origin = np.repeat(points[fixed], len(offsets), axis=0)
    index = np.repeat(fixed + step, len(offsets))
    other = np.repeat(points[fixed + 2 * step], len(offsets), axis=0)
    delta = other - origin
    along = (delta * axis).sum(axis=1)
    across = delta[:, 0] * axis[:, 1] - delta[:, 1] * axis[:, 0]
    reach = np.sqrt(np.maximum(0, span**2 - across**2))
    low, high = np.maximum(0, along - reach), np.minimum(span, along + reach)
    valid = (np.abs(across) <= span) & (low <= high)
    projected = ((points[index] - origin) * axis).sum(axis=1)
    s = _distances(low[valid, None], high[valid, None], projected[valid, None], core.straighten_along_samples)
    sites = origin[valid, None] + s[..., None] * axis[valid, None]
    return np.repeat(index[valid], s.shape[1]), sites.reshape(-1, 2)


def straight_sites(points, span, angle, core, *, start_heading=None, end_heading=None):
    center, xy = _chord_sites(points, span, angle, core)
    # A virtual span lets a fixed checkpoint propose a new position for its neighbor only.
    extended = points
    if start_heading is not None:
        extended = np.vstack((points[0] - span * start_heading, extended))
    if end_heading is not None:
        extended = np.vstack((extended, points[-1] + span * end_heading))
    adjacent, neighbors = _neighbor_sites(extended, span, angle, core)
    if extended is not points:
        adjacent -= int(start_heading is not None)
        keep = (adjacent > 0) & (adjacent < len(points) - 1)
        adjacent, neighbors = adjacent[keep], neighbors[keep]
    index = np.concatenate((center, adjacent))
    sites = np.vstack((xy, neighbors))
    moved = np.linalg.norm(sites - points[index], axis=1) > DISTANCE_TOL_M
    _, first = np.unique(np.column_stack((index[moved], sites[moved])), axis=0, return_index=True)
    return index[moved][first], sites[moved][first]
