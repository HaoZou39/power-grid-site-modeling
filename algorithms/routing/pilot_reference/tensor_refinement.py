"""Ordered VNS trials, parallel across independent route lanes."""

import torch

from modeling.routing.tensor_types import TowerBatch
from .tensor_variation import _replace


def _trial_geometry(best, base, index, active, sigma, projection, normal, state, rows):
    moved = state.geometry.project(base + sigma[:, None] * normal, projection,
                                   prefer_clearance=state.core.vns_clearance_bias)
    points = state.points(best.routes)
    allowed = active & state.geometry.geometry.spans(points[rows, index], moved)
    allowed &= state.geometry.geometry.spans(moved, points[rows, index + 2])
    candidate = state.geometry.deduplicate(_replace(best.routes, index, moved))
    changed = candidate.counts != best.routes.counts
    changed_allowed = changed & allowed
    if bool(changed_allowed.any()):
        allowed[changed_allowed] &= state.geometry.geometry.paths(candidate.take(changed_allowed))
    return candidate, allowed, changed


def _sequential_position(best, index, position, live, tries, quota, exhaustive, noise, state, window):
    rows = torch.arange(len(best), device=state.device)
    index = index.clamp(0, best.routes.xy.shape[1] - 1)
    base = best.routes.xy[rows, index].clone()
    radius = state.geometry.radii(base)
    reference_radius = radius / state.scale
    projection = reference_radius.round().clamp_min(state.core.projection_min_radius) * state.scale
    sigma = torch.where(exhaustive, torch.full_like(radius, state.core.vns_exhaustive_sigma),
                        torch.full_like(radius, state.core.vns_fast_sigma)) * radius
    local_best = best
    for attempt in range(int(tries[live].max())):
        if not window.remaining:
            break
        active = live & (index < local_best.routes.counts) & (attempt < tries) & (quota > 0)
        if not bool(active.any()):
            continue
        state.count("vns_draws", active.sum())
        normal = (torch.randn((len(best), 2), device=state.device, dtype=torch.float64, generator=state.generator)
                  if noise is None else noise[position, attempt])
        candidate, allowed, _ = _trial_geometry(
            local_best, base, index, active, sigma, projection, normal, state, rows)
        scored = state.score(candidate, window, allowed=allowed, origin="vns")
        accepted = state.better(local_best, scored)
        quota -= (scored.ids >= 0).long()
        state.count("vns_evaluations", (scored.ids >= 0).sum())
        state.count("vns_accepts", accepted.sum())
        local_best = scored.where(accepted, local_best)
    return local_best


def _batched_position(best, index, position, live, tries, quota, exhaustive, noise, state, window):
    """Evaluate independent attempts together, then replay their original acceptance order."""
    rows = torch.arange(len(best), device=state.device)
    index = index.clamp(0, best.routes.xy.shape[1] - 1)
    base = best.routes.xy[rows, index].clone()
    radius = state.geometry.radii(base)
    reference_radius = radius / state.scale
    projection = reference_radius.round().clamp_min(state.core.projection_min_radius) * state.scale
    sigma = torch.where(exhaustive, torch.full_like(radius, state.core.vns_exhaustive_sigma),
                        torch.full_like(radius, state.core.vns_fast_sigma)) * radius
    generator_state = state.generator.get_state() if noise is None else None
    geometry = state.geometry.geometry
    query_names = ("tower_queries", "span_queries", "path_queries", "cpu_rechecks")
    query_state = tuple(getattr(geometry, name) for name in query_names)
    planned_quota = quota.clone()
    remaining = window.remaining
    candidates, selections, draw_counts = [], [], []
    for attempt in range(int(tries[live].max())):
        if not remaining:
            break
        active = live & (attempt < tries) & (planned_quota > 0)
        if not bool(active.any()):
            continue
        normal = (torch.randn((len(best), 2), device=state.device, dtype=torch.float64, generator=state.generator)
                  if noise is None else noise[position, attempt])
        candidate, allowed, changed = _trial_geometry(
            best, base, index, active, sigma, projection, normal, state, rows)
        if bool((changed & allowed).any()):
            if generator_state is not None:
                state.generator.set_state(generator_state)
            for name, value in zip(query_names, query_state):
                setattr(geometry, name, value)
            return _sequential_position(best, index, position, live, tries, quota, exhaustive, noise, state, window)
        selected = allowed.clone()
        count = int(selected.sum())
        if count > remaining:
            positions = selected.nonzero().flatten()
            selected[positions[remaining:]] = False
            count = remaining
        planned_quota -= selected.long()
        remaining -= count
        candidates.append(candidate)
        selections.append(selected)
        draw_counts.append(active.sum())
    if not candidates:
        return best
    for count in draw_counts:
        state.count("vns_draws", count)
    routes = TowerBatch.concatenate(candidates)
    scored = state.score(routes, window, allowed=torch.cat(selections), origin="vns")
    local_best = best
    size = len(best)
    for attempt in range(len(candidates)):
        columns = torch.arange(attempt * size, (attempt + 1) * size, device=state.device)
        trial = scored.take(columns)
        accepted = state.better(local_best, trial)
        quota -= (trial.ids >= 0).long()
        state.count("vns_evaluations", (trial.ids >= 0).sum())
        state.count("vns_accepts", accepted.sum())
        local_best = trial.where(accepted, local_best)
    return local_best


def vns(current, state, window, *, exhaustive=False, indices=None, noise=None, quota=None):
    """`quota` is each lane's own evaluation allowance; lanes never borrow from each other."""
    routes, best = current.routes, current
    width, size = routes.xy.shape[1], len(routes)
    if not width or not window.remaining:
        return current
    quota = (torch.full((size,), window.remaining, device=state.device, dtype=torch.long)
             if quota is None else quota.to(state.device).clone())
    exhaustive = torch.as_tensor(exhaustive, device=state.device).expand(size)
    if indices is None:
        ordered = torch.arange(width, device=state.device).expand(size, -1)
        random = torch.rand((size, width), device=state.device, dtype=torch.float64, generator=state.generator)
        shuffled = random.masked_fill(~routes.valid, torch.inf).argsort(dim=1, stable=True)
        indices = torch.where(exhaustive[:, None], ordered, shuffled)
    rows = torch.arange(size, device=state.device)
    for position in range(indices.shape[1]):
        if not window.remaining:
            break
        index = indices[:, position]
        live = (index >= 0) & (index < best.routes.counts) & (quota > 0)
        live &= exhaustive | (position < state.core.vns_fast_points)
        if not bool(live.any()):
            continue
        selected = index.clamp(0, best.routes.xy.shape[1] - 1)
        reference_radius = state.geometry.radii(best.routes.xy[rows, selected]) / state.scale
        tries = torch.where(exhaustive,
            reference_radius.round().long().clamp_min(state.core.vns_exhaustive_min_tries),
            (state.core.vns_fast_try_factor * reference_radius).round().long().clamp_min(state.core.vns_fast_min_tries))
        best = _batched_position(best, index, position, live, tries, quota, exhaustive, noise, state, window)
    return best
