"""Ordered PILOT operators, parallel across independent route lanes."""

import torch

from modeling.routing.geometry import DISTANCE_TOL_M
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.device_memory import require_workspace
from .cd_contextual_q_learning import ContextualDimensionQLearner
from .tensor_repair import sample_routes


def _replace(routes, indices, positions):
    result = routes.clone()
    result.xy[torch.arange(len(routes), device=routes.xy.device), indices] = positions
    return result


def _fold(best, routes, allowed, state, window, name, **comparison):
    candidate = state.score(routes, window, allowed=allowed, origin=name)
    accepted = state.better(best, candidate, **comparison)
    state.count(name + "_evaluations", (candidate.ids >= 0).sum())
    state.count(name + "_accepts", accepted.sum())
    return candidate.where(accepted, best), accepted


def _budgeted(allowed, remaining):
    selected = allowed.clone()
    count = int(selected.sum())
    if count > remaining:
        positions = selected.nonzero().flatten()
        selected[positions[remaining:]] = False
        count = remaining
    return selected, remaining - count


def _fold_trials(current, routes, selections, state, window, name, **comparison):
    if not routes:
        return current
    scored = state.score(TowerBatch.concatenate(routes), window,
                         allowed=torch.cat(selections), origin=name)
    best, size = current, len(current)
    for attempt in range(len(routes)):
        columns = torch.arange(attempt * size, (attempt + 1) * size, device=state.device)
        candidate = scored.take(columns)
        accepted = state.better(best, candidate, **comparison)
        state.count(name + "_evaluations", (candidate.ids >= 0).sum())
        state.count(name + "_accepts", accepted.sum())
        best = candidate.where(accepted, best)
    return best


def crossover(first, second, state, window, *, active=None):
    a, b = first.routes, second.routes
    best = second.where(state.better(first, second), first)
    if not len(a) or not a.xy.shape[1] or not b.xy.shape[1]:
        return best
    active = torch.ones(len(a), device=a.xy.device, dtype=torch.bool) if active is None else active.clone()
    active &= (a.counts > 0) & (b.counts > 0)
    # Only the nearest point in B for each A point is needed. Tile the A axis.
    require_workspace(a.xy.device, len(a) * (a.xy.shape[1] + b.xy.shape[1]) * 128,
                      state.config.gpu_memory_budget_mib)
    nearest, distance = torch.zeros_like(a.counts[:, None].expand(-1, a.xy.shape[1])), a.xy.new_empty(a.xy.shape[:2])
    tile = max(1, state.geometry.geometry.workspace_bytes // max(1, len(a) * b.xy.shape[1] * 32))
    for start in range(0, a.xy.shape[1], tile):
        squared = (a.xy[:, start:start + tile, None] - b.xy[:, None]).square().sum(-1)
        squared.masked_fill_(~b.valid[:, None], torch.inf)
        distance[:, start:start + tile], nearest[:, start:start + tile] = squared.min(-1)
    distance.masked_fill_(~a.valid, torch.inf)
    pairs = distance.argsort(dim=1, stable=True)
    rows = torch.arange(len(a), device=a.xy.device)
    for trial in range(min(a.xy.shape[1], max(1, state.core.crossover_max_pairs))):
        if not window.remaining or not bool(active.any()):
            break
        i = pairs[:, trial]
        j = nearest[rows, i]
        live = active & (trial < a.counts)
        state.count("crossover_pairs", live.sum())
        live &= state.geometry.geometry.spans(a.xy[rows, i], b.xy[rows, j])
        improved = torch.zeros_like(live)
        for left, right, li, ri in ((a, b, i, j), (b, a, j, i)):
            width = left.xy.shape[1] + right.xy.shape[1]
            require_workspace(a.xy.device, len(a) * max(1, width) * 64, state.config.gpu_memory_budget_mib)
            # 未入选的行不参与本次拼接。其下标可能落在有效塔之外，塔数会变成负数，
            # connected_points 随后会把终点写到起点上。
            counts = torch.where(live, li + 1 + right.counts - ri, torch.zeros_like(li))
            columns = torch.arange(width, device=a.xy.device)[None].expand(len(a), -1)
            prefix = columns <= li[:, None]
            lidx = columns.clamp_max(left.xy.shape[1] - 1)
            ridx = (ri[:, None] + columns - li[:, None] - 1).clamp(0, right.xy.shape[1] - 1)
            xy = torch.where(prefix[..., None], left.xy.gather(1, lidx[..., None].expand(-1, -1, 2)),
                             right.xy.gather(1, ridx[..., None].expand(-1, -1, 2)))
            raw = TowerBatch(xy, counts)
            state.count("crossover_raw_candidates", live.sum())
            clean = state.geometry.sanitize(raw)
            allowed = live & state.geometry.geometry.paths(clean, selected=live)
            best, accepted = _fold(best, clean, allowed, state, window, "crossover")
            improved |= accepted
        active &= ~improved
    return best


def mutate(current, state, window, *, active=None, indices=None, proposals=None):
    routes = current.routes
    if not routes.xy.shape[1] or not window.remaining:
        return current
    rows = torch.arange(len(routes), device=routes.xy.device)
    if indices is None:
        indices = (torch.rand(len(routes), device=rows.device, generator=state.generator, dtype=torch.float64)
                   * routes.counts).long()
    active = routes.counts > 0 if active is None else active & (routes.counts > 0)
    base = routes.xy[rows, indices]
    radius = state.geometry.radii(base)
    projection = (radius / state.scale).round().clamp_min(state.core.projection_min_radius) * state.scale
    points = state.points(routes)
    geometry = state.geometry.geometry
    reusable = geometry.stable_paths(routes, active)
    candidates, selections = [], []
    remaining = window.remaining
    for attempt in range(max(1, state.core.mutation_tries)):
        if not remaining or not bool(active.any()):
            break
        if proposals is None:
            draw = torch.rand((len(routes), 2), device=rows.device, dtype=torch.float64, generator=state.generator)
            angle = draw[:, 0] * (2 * torch.pi)
            distance = (state.core.mutation_min_fraction + draw[:, 1] * (1 - state.core.mutation_min_fraction)) * radius
            moved = base + distance[:, None] * torch.stack((angle.cos(), angle.sin()), -1)
        else:
            moved = proposals[attempt]
        state.count("mutation_draws", active.sum())
        moved = state.geometry.project(moved, projection, prefer_clearance=state.core.mutation_clearance_bias)
        allowed = active & geometry.spans(points[rows, indices], moved)
        allowed &= geometry.spans(moved, points[rows, indices + 2])
        candidate = state.geometry.deduplicate(_replace(routes, indices, moved))
        allowed = geometry.paths_after_move(candidate, indices, allowed, reusable & (candidate.counts == routes.counts))
        selected, remaining = _budgeted(allowed, remaining)
        candidates.append(candidate)
        selections.append(selected)
    return _fold_trials(current, candidates, selections, state, window, "mutation")


def _merge_adjacent_towers(routes, points, best, state, window, *, active, max_pairs):
    geometry = state.geometry.geometry
    maximum = state.problem.constraints.max_span_m + DISTANCE_TOL_M
    n_routes, width = routes.xy.shape[:2]
    if width < 2 or not window.remaining:
        return best
    if not bool(active.any()):
        return best
    device = routes.xy.device
    left, first, second, right = points[:, :-3], points[:, 1:-2], points[:, 2:-1], points[:, 3:]
    pair_cols = torch.arange(width - 1, device=device)[None, :]
    d_sl = torch.linalg.vector_norm(second - left, dim=-1)
    d_rf = torch.linalg.vector_norm(right - first, dim=-1)
    d_rl = torch.linalg.vector_norm(right - left, dim=-1)
    eligible = (routes.counts[:, None] > pair_cols + 1) & (d_sl > maximum) & (d_rf > maximum) & (d_rl <= 2 * maximum)
    eligible &= active[:, None]
    if not bool(eligible.any()):
        return best

    l1 = torch.linalg.vector_norm(first - left, dim=-1)
    l2 = torch.linalg.vector_norm(second - first, dim=-1)
    l3 = torch.linalg.vector_norm(right - second, dim=-1)
    detour = ((l1 + l2 + l3 - d_rl) / d_rl.clamp_min(1.0)).clamp(0.0, 2.0)
    span_slack = (1.0 - d_rl / max(2.0 * maximum, 1.0)).clamp(0.0, 1.0)
    score = (span_slack - 0.5 * detour).masked_fill(~eligible, -torch.inf)
    priority = score.argsort(dim=1, descending=True, stable=True)
    sorted_eligible = eligible.gather(1, priority)
    cols_w = torch.arange(width, device=device)[None, :]
    counts = (routes.counts - 1).clamp_min(0)
    pair_limit = min(width - 1, max_pairs)
    for pos in range(pair_limit):
        if not window.remaining:
            break
        lanes = sorted_eligible[:, pos].nonzero().flatten()
        if not len(lanes):
            break
        state.count("merge_pairs_eligible", len(lanes))
        idx_pos = priority[:, pos]
        idx_l = idx_pos[lanes]
        left_l = points[lanes, idx_l]
        first_l = points[lanes, idx_l + 1]
        second_l = points[lanes, idx_l + 2]
        right_l = points[lanes, idx_l + 3]
        kept = (cols_w + (cols_w > idx_pos[:, None])).clamp_max(width - 1)
        prior = None
        for a_l, b_l in ((first_l, second_l), (left_l, right_l)):
            if not window.remaining:
                break
            center = (a_l + b_l) * 0.5
            merged = state.geometry.project(center, state.core.resample_radius * state.scale)
            live = torch.ones(len(lanes), dtype=torch.bool, device=device)
            if prior is not None:
                live &= (merged != prior).any(1)
            prior = merged
            live &= geometry.spans(left_l, merged) & geometry.spans(merged, right_l)
            act_rows = lanes[live]
            if not len(act_rows):
                continue
            xy = routes.xy.gather(1, kept[..., None].expand(-1, -1, 2))
            xy[act_rows, idx_pos[act_rows]] = merged[live]
            candidate = TowerBatch(xy, counts)
            allowed = torch.zeros(n_routes, dtype=torch.bool, device=device)
            allowed[act_rows] = geometry.paths(candidate.take(act_rows))
            best, _ = _fold(best, candidate, allowed, state, window, "merge_pairs", target=1,
                            margin=state.core.shorten_margin * state.scale)
    return best


def shorten(current, state, window, *, controller=None, merge_active=None, merged_out=None):
    routes, best = current.routes, current
    width = routes.xy.shape[1]
    points = state.points(routes)
    rows = torch.arange(len(routes), device=routes.xy.device)
    if controller is not None and width > 0:
        priority, sorted_valid = controller.prioritize_shorten(routes, points, state)
        columns = torch.arange(width, device=rows.device)[None, :]
        max_pos = min(width, controller.profile.shorten_limit)
        for pos in range(max_pos):
            if not window.remaining:
                break
            valid_pos = sorted_valid[:, pos]
            if not bool(valid_pos.any()):
                break
            index = priority[:, pos]
            allowed = valid_pos & state.geometry.geometry.spans(points[rows, index], points[rows, index + 2])
            if not bool(allowed.any()):
                continue
            source = (columns + (columns >= index[:, None])).clamp_max(max(0, width - 1))
            xy = routes.xy.gather(1, source[..., None].expand(-1, -1, 2))
            candidate = TowerBatch(xy, (routes.counts - 1).clamp_min(0))
            best, _ = _fold(best, candidate, allowed, state, window, "shorten", target=1,
                            margin=state.core.shorten_margin * state.scale)
        if merge_active is not None:
            result = _merge_adjacent_towers(routes, points, best, state, window, active=merge_active,
                                            max_pairs=controller.profile.merge_pair_limit)
            merged_out.copy_((result.ids != best.ids) & (result.routes.counts < routes.counts))
            return result
        return best
    candidates, selections = [], []
    remaining = window.remaining
    for index in range(width):
        if not remaining:
            break
        allowed = (routes.counts > 1) & (routes.counts > index)
        allowed &= state.geometry.geometry.spans(points[:, index], points[:, index + 2])
        columns = torch.arange(width, device=rows.device)
        source = (columns + (columns >= index)).clamp_max(max(0, width - 1))
        candidate = TowerBatch(routes.xy[:, source], (routes.counts - 1).clamp_min(0))
        selected, remaining = _budgeted(allowed, remaining)
        candidates.append(candidate)
        selections.append(selected)
    return _fold_trials(current, candidates, selections, state, window, "shorten", target=1,
                        margin=state.core.shorten_margin * state.scale)


def smooth(current, state, window):
    routes = current.routes
    if not routes.xy.shape[1]:
        return current
    points = state.points(routes)
    normalized = points / state.scale
    a, b = normalized[:, 1:-1] - normalized[:, :-2], normalized[:, 2:] - normalized[:, 1:-1]
    denominator = torch.linalg.vector_norm(a, dim=-1) * torch.linalg.vector_norm(b, dim=-1) + 1e-8
    angles = ((a * b).sum(-1) / denominator).clamp(-1, 1).acos().masked_fill(~routes.valid, -torch.inf)
    priority = angles.argsort(dim=1, descending=True, stable=True)
    rows = torch.arange(len(routes), device=routes.xy.device)
    geometry = state.geometry.geometry
    reusable = geometry.stable_paths(routes, routes.counts > 0)
    candidates, selections = [], []
    remaining = window.remaining
    for position in range(min(routes.xy.shape[1], state.core.smooth_max_points)):
        index = priority[:, position]
        previous, center, following = points[rows, index], points[rows, index + 1], points[rows, index + 2]
        radius = state.geometry.radii(center)
        projection = (radius / state.scale).round().clamp_min(state.core.projection_min_radius) * state.scale
        for moved in (previous + state.core.smooth_previous_fraction * (center - previous),
                      center + state.core.smooth_next_fraction * (following - center)):
            if not remaining:
                return _fold_trials(current, candidates, selections, state, window, "smooth", target=2,
                                    margin=state.core.smooth_margin)
            moved = state.geometry.project(moved, projection, prefer_clearance=state.core.smooth_clearance_bias)
            candidate = state.geometry.deduplicate(_replace(routes, index, moved))
            allowed = geometry.paths_after_move(candidate, index, position < routes.counts,
                                                reusable & (candidate.counts == routes.counts))
            selected, remaining = _budgeted(allowed, remaining)
            candidates.append(candidate)
            selections.append(selected)
    return _fold_trials(current, candidates, selections, state, window, "smooth", target=2,
                        margin=state.core.smooth_margin)


def encode_candidate(best, hint, bounds, state):
    clean = state.geometry.sanitize(best.routes)
    desired = hint.clamp(bounds.lower, bounds.upper)
    route = sample_routes(clean, desired, state.geometry, state.generator)
    bad = ~state.geometry.geometry.paths(route)
    if bool(bad.any()):
        natural = clean.counts[bad].clamp(bounds.lower, bounds.upper)
        replacement = sample_routes(clean.take(bad), natural, state.geometry, state.generator)
        width = max(route.xy.shape[1], replacement.xy.shape[1])
        route = route.padded(width)
        route.xy[bad], route.counts[bad] = replacement.padded(width).xy, replacement.counts
    return route


def _finish_encoded_offspring(best, first, hint, bounds, state, window, since):
    routes = encode_candidate(best, hint, bounds, state)
    reused = state.reuse(routes, since)
    state.count("evaluated_offspring_reuses", (reused.ids >= 0).sum())
    before = len(state.budget.records)
    scored = state.score(routes, window, allowed=reused.ids < 0, origin="offspring_encoding")
    state.count("offspring_encoding_evaluations", len(state.budget.records) - before)
    complete = reused.where(reused.ids >= 0, scored)
    valid = (best.routes.counts >= bounds.lower) & (best.routes.counts <= bounds.upper)
    fallback = best.where(valid, first)
    return complete.where(complete.ids >= 0, fallback)


def offspring(first, second, bounds, state, window, *, target_count=None, preserve_shortens=False, forced_target_index=None, controller=None):
    since = len(state.budget.records)
    best = second.where(state.better(first, second), first)
    hint = best.routes.counts.clone() if target_count is None else target_count
    if controller is not None:
        forced = hint[forced_target_index].clone() if forced_target_index is not None else None
        hint = controller.select_target_counts(first, second, hint, bounds, state,
                                               forced_target_index=forced_target_index)
        if forced is not None:
            hint[forced_target_index] = forced
    mechanisms = state.config.pilot.enabled_mechanisms
    for name, probability, operation in (("nearby_crossover", state.core.crossover_probability, crossover),
                                          ("path_mutation", state.core.mutation_probability, mutate)):
        if name not in mechanisms:
            continue
        active = torch.rand(len(best), device=state.device, generator=state.generator, dtype=torch.float64) < probability
        state.count("crossover_calls" if name == "nearby_crossover" else "mutation_calls", active.sum())
        candidate = operation(first, second, state, window, active=active) if name == "nearby_crossover" else operation(best, state, window, active=active)
        best = candidate.where(state.better(best, candidate), best)
    contextual = isinstance(controller, ContextualDimensionQLearner)
    merge_mask = controller.merge_mask() if contextual else None
    merged = torch.zeros_like(best.ids, dtype=torch.bool) if contextual else None
    shortened = None
    for name, operation in (("shorten", shorten), ("smooth", smooth)):
        if name in mechanisms:
            state.count(name + "_calls", len(best))
            if name == "shorten" and controller is not None:
                merge_active = merge_mask & (best.routes.counts > hint) if merge_mask is not None else None
                candidate = shorten(best, state, window, controller=controller,
                                    merge_active=merge_active, merged_out=merged)
            else:
                candidate = operation(best, state, window)
            accepted = state.better(best, candidate)
            if preserve_shortens and name == "shorten":
                shortened = accepted & (candidate.routes.counts < best.routes.counts)
            if merged is not None:
                if name == "shorten":
                    merged &= accepted
                else:
                    merged &= (~accepted) | (candidate.routes.counts == best.routes.counts)
            best = candidate.where(accepted, best)
    if controller is not None:
        aligned = best.routes.counts == hint
        shortened = aligned if shortened is None else shortened | aligned
    if shortened is None:
        return _finish_encoded_offspring(best, first, hint, bounds, state, window, since)

    counts = best.routes.counts
    retain = shortened & (best.ids >= since) & (best.values.violations == 0).all(1)
    retain &= (counts >= bounds.lower) & (counts <= bounds.upper)
    if forced_target_index is not None:
        state.count("shorten_forced_targets")
        retain[forced_target_index] = False
    kept = retain.nonzero().flatten()
    state.count("shorten_retained_offspring", len(kept))
    if not len(kept):
        children = _finish_encoded_offspring(best, first, hint, bounds, state, window, since)
    elif len(kept) == len(best):
        children = best
    else:
        remaining = (~retain).nonzero().flatten()
        encoded = _finish_encoded_offspring(best.take(remaining), first.take(remaining), hint[remaining],
                                            bounds, state, window, since)
        order = torch.cat((kept, remaining)).argsort()
        children = type(best).concatenate([best.take(kept), encoded]).take(order)
    if contextual:
        controller.record_variation_feedback(children, bounds, state, merged_mask=merged & retain)
    else:
        feedback = getattr(controller, "record_variation_feedback", None)
        if feedback is not None:
            feedback(children, bounds, state, since=since)
    return children
