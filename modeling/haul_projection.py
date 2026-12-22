"""Exact road contacts for raster gate centres and individual site reports."""

from fractions import Fraction

import numpy as np
from shapely import STRtree, box, linestrings


_MAX_PAIRS = 1_000_000
_MAX_QUERY_BOXES = 16_384
_GATE_RADIUS_M = 2.0  # A 1 m gate centre is at most 1 + sqrt(0.5) m from a road sample.


def _project(points, starts, spans, length_squared):
    numerator = np.sum((points - starts) * spans, axis=-1)
    ratio = np.clip(numerator / np.where(length_squared == 0, 1.0, length_squared), 0.0, 1.0)
    projected = starts + ratio[..., None] * spans
    return np.where((length_squared == 0)[..., None], starts, projected)


def exact_connector(start, segment):
    """Recompute a single ambiguous projection using the binary input coordinates."""
    x, y = (Fraction(float(v)) for v in start)
    ax, ay, bx, by = (Fraction(float(v)) for v in segment)
    dx, dy = bx - ax, by - ay
    norm2 = dx * dx + dy * dy
    dot = (x - ax) * dx + (y - ay) * dy
    t = min(1, max(0, dot / norm2)) if norm2 else 0
    return (x, y), (ax + t * dx, ay + t * dy)


def nearest_on_segments(points: np.ndarray, segments: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Exhaustive projection, with the first road winning ties in rounded distance."""
    contacts = np.empty((len(points), 2), dtype=np.float64)
    edges = np.empty(len(points), dtype=np.int64)
    if not len(points):
        return contacts, edges
    segments = np.asarray(segments, dtype=np.float64)
    starts = segments[:, :2]
    spans = segments[:, 2:] - starts
    length_squared = np.sum(spans * spans, axis=1)
    step = max(1, _MAX_PAIRS // len(segments))
    for offset in range(0, len(points), step):
        batch = points[offset:offset + step, None, :]
        projected = _project(batch, starts, spans, length_squared)
        choice = np.argmin(np.linalg.norm(batch - projected, axis=-1), axis=1)
        contacts[offset:offset + len(batch)] = projected[np.arange(len(batch)), choice]
        edges[offset:offset + len(batch)] = choice
    return contacts, edges


def project_gate_centers(centers: np.ndarray, segments: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Query neighbouring road envelopes, then resolve the exact projected contact."""
    segments = np.asarray(segments, dtype=np.float64)
    if len(centers) <= 1 or len(segments) == 1:
        return nearest_on_segments(centers, segments)
    starts = segments[:, :2]
    spans = segments[:, 2:] - starts
    length_squared = np.sum(spans * spans, axis=1)
    tree = STRtree(linestrings(segments.reshape(-1, 2, 2)))
    # A rounded contact may fall just beyond its segment envelope.
    scale = max(1.0, np.max(np.abs(segments)), np.max(np.abs(centers)))
    inner_radius = _GATE_RADIUS_M - 32 * np.finfo(np.float64).eps * scale
    step = min(_MAX_QUERY_BOXES, max(1, _MAX_PAIRS // len(segments)))
    contacts = np.empty((len(centers), 2), dtype=np.float64)
    edges = np.empty(len(centers), dtype=np.int64)
    for offset in range(0, len(centers), step):
        batch = centers[offset:offset + step]
        x, y = batch.T
        rows, roads = tree.query(box(x - _GATE_RADIUS_M, y - _GATE_RADIUS_M,
                                     x + _GATE_RADIUS_M, y + _GATE_RADIUS_M))
        projected = _project(batch[rows], starts[roads], spans[roads], length_squared[roads])
        distances = np.linalg.norm(batch[rows] - projected, axis=1)
        best = np.full(len(batch), np.inf)
        np.minimum.at(best, rows, distances)
        ties = distances == best[rows]
        choice = np.full(len(batch), len(segments), dtype=np.int64)
        np.minimum.at(choice, rows[ties], roads[ties])
        local = contacts[offset:offset + len(batch)]
        certified = best < inner_radius
        winners = certified[rows] & (roads == choice[rows])
        local[rows[winners]] = projected[winners]
        if not certified.all():
            local[~certified], choice[~certified] = nearest_on_segments(batch[~certified], segments)
        edges[offset:offset + len(batch)] = choice
    return contacts, edges
