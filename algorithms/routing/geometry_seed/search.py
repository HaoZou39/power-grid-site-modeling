"""Time-bounded, preference-diverse corridor proposals for the regular population."""

from functools import lru_cache
from time import perf_counter

import numpy as np

from .map_guide import GeometryGuides, map_samples, resample, scales
from .tube_decoder import GuideTimeout, TubeDecoder


@lru_cache(maxsize=2)
def _warm_kernels(readonly_mask):
    """Compile the geometric kernels once, outside both route and single-guide deadlines."""
    from .edge_search import crossing_distances, search
    from .map_guide import _astar, _crossing_fraction
    from .sampling import _tube_cells

    xy = np.array([[.5, .5], [1.5, .5]])
    mask = np.zeros((2, 2), dtype=bool)
    mask.flags.writeable = not readonly_mask
    first, last = np.array([0]), np.array([1])
    offsets = np.array([0, 1, 1])
    allowed, length, lower = np.ones(1, bool), np.ones(1), np.zeros(2)
    _tube_cells(xy, 1., 1, 2, 2)
    _astar(offsets, last, first, length, allowed, lower)
    _crossing_fraction(xy, first, last, mask, 1)
    crossing_distances(xy, first, last, length, length, mask)
    search(xy, first, last, offsets, np.diff(xy, axis=0), length, length, np.ones((2, 2)),
           allowed, lower, 1., 0., 0.)


def geometry_seeds(problem, settings, seed, checkpoint):
    cfg = settings.routing_geometry_seed
    warm = perf_counter()
    _warm_kernels(not problem.crossing_mask.flags.writeable)
    checkpoint()
    started = perf_counter()
    deadline = started + cfg.max_seconds
    decoder = TubeDecoder(problem, defaults=settings)
    units = scales(problem)
    rng_seed = decoder.settings.seed if seed is None else seed
    distance = settings.routing_global_recovery.distinct_distance_m
    stats = dict(warmup_s=started-warm, batches=0, proposals=0, attempts=0, timeouts=0, duplicates=0,
                 max_seconds=cfg.max_seconds, seconds_per_guide=cfg.seconds_per_guide,
                 by_preference=[0] * len(cfg.weights))
    seen = [[] for _ in cfg.weights]
    routes = {}
    samples = map_samples(decoder, checkpoint=checkpoint, deadline=deadline)
    while perf_counter() < deadline:
        checkpoint()
        try:
            graph = GeometryGuides(decoder, rng_seed + stats["batches"], samples=samples, deadline=deadline)
        except GuideTimeout:
            break
        stats["batches"] += 1
        previous = stats["attempts"]
        for j, weights in enumerate(cfg.weights):
            if perf_counter() >= deadline:
                break
            mode = ("few", "short")[j] if j < 2 else "weighted"
            path = graph.propose(weights, mode=mode, penalize=j >= 2, deadline=deadline)
            if path is None:
                break
            stats["proposals"] += 1
            guide = resample(path, decoder.settings.guide_points)
            if any(np.linalg.norm(guide - old, axis=1).max() < distance for old in seen[j]):
                stats["duplicates"] += 1
                continue
            seen[j].append(guide)
            checkpoint()
            now = perf_counter()
            if now >= deadline:
                break
            cutoff = min(deadline, now + cfg.seconds_per_guide)
            index = stats["attempts"]
            stats["attempts"] += 1
            try:
                result = decoder.decode(guide, weights=weights, scales=units, seed=rng_seed + index,
                                        deadline=cutoff)
            except GuideTimeout:
                stats["timeouts"] += 1
                continue
            if perf_counter() >= cutoff:
                stats["timeouts"] += 1
            elif result is not None:
                stats["by_preference"][j] += 1
                routes.setdefault(result.route.towers.tobytes(), result.route)
        # Rebuilding a complete small graph with the same guides adds no new seeds.
        if len(samples) <= cfg.graph_nodes - 2 and stats["attempts"] == previous:
            break
    elapsed = perf_counter() - started
    stats.update(elapsed_s=elapsed, unique=len(routes), budget_used_up=elapsed >= cfg.max_seconds)
    return list(routes.values()), stats
