"""Device candidates and neutral PILOT selection, identities and survival."""

from dataclasses import dataclass
import math

import torch

from algorithms.common.tensor_nsga2 import nondominated_rank, crowding_distance
from modeling.routing.device_memory import require_workspace
from modeling.routing.tensor_types import TowerBatch, TensorEvaluationBatch
from ..selection import tensor_order


@dataclass
class TensorPopulation:
    routes: TowerBatch
    values: TensorEvaluationBatch
    ids: torch.Tensor

    def __len__(self):
        return len(self.routes)

    def take(self, indices):
        return TensorPopulation(self.routes.take(indices), self.values.take(indices), self.ids[indices])

    def where(self, selected, other):
        return TensorPopulation(self.routes.where(selected, other.routes), self.values.where(selected, other.values),
                                torch.where(selected, self.ids, other.ids))

    @classmethod
    def concatenate(cls, populations):
        return cls(TowerBatch.concatenate([p.routes for p in populations]),
                   TensorEvaluationBatch.concatenate([p.values for p in populations]),
                   torch.cat([p.ids for p in populations]))


def better(current, candidate, core, *, target=None, margin=0.):
    first, second = current.values, candidate.values
    first_ok, second_ok = first.violation <= 0, second.violation <= 0
    accepted = (second.objectives <= first.objectives + core.dominance_tolerance).all(-1)
    accepted &= (second.objectives < first.objectives - core.dominance_tolerance).any(-1)
    if target is not None:
        targeted = second.objectives[:, target] < first.objectives[:, target] - margin
        targeted &= (second.objectives <= first.objectives + core.weak_tolerance).all(-1)
        accepted |= targeted
    accepted = torch.where(~first_ok & ~second_ok,
                           second.violation < first.violation - core.cv_tolerance, accepted)
    return torch.where(first_ok != second_ok, second_ok, accepted) & (candidate.ids >= 0)


def ranked(population, config, workspace_bytes):
    size = len(population)
    if not bool((population.ids >= 0).all()):
        raise ValueError("selection requires fully evaluated candidates")
    tile = max(1, workspace_bytes // 8)
    require_workspace(population.ids.device, min(tile, size * size) * 8, config.gpu_memory_budget_mib)
    rank = nondominated_rank(population.values.objectives, population.values.violation, tile_pairs=tile)
    crowding = crowding_distance(population.values.objectives, rank)
    return rank, crowding


def _polyline_samples(routes, start, end, samples, budget_mib):
    from modeling.routing.geometry import DISTANCE_TOL_M
    from modeling.routing.tensor_types import connected_points

    if not len(routes):
        return routes.xy.new_empty((0, samples, 2))
    safe = torch.where(routes.valid[..., None], routes.xy, 0)
    points = connected_points(safe, routes.counts, safe.new_tensor(start.copy()), safe.new_tensor(end.copy()))
    sizes = routes.counts + 2
    require_workspace(points.device, len(points) * max(1, points.shape[1] + samples) * 96, budget_mib)
    lengths = torch.linalg.vector_norm(points[:, 1:] - points[:, :-1], dim=-1)
    spans = torch.arange(lengths.shape[1], device=points.device)[None, :] < sizes[:, None] - 1
    cumulative = torch.cat((lengths.new_zeros((len(points), 1)), torch.where(spans, lengths, 0).cumsum(1)), 1)
    locations = torch.arange(1, samples + 1, device=points.device)[None, :] * (cumulative[:, -1] / (samples + 1))[:, None]
    right = torch.searchsorted(cumulative.contiguous(), locations.contiguous(), right=True).clamp_min(1)
    right = right.minimum((sizes[:, None] - 1).clamp_min(1))
    left = right - 1
    a = points.gather(1, left[..., None].expand(-1, -1, 2))
    b = points.gather(1, right[..., None].expand(-1, -1, 2))
    lower, upper = cumulative.gather(1, left), cumulative.gather(1, right)
    ratio = (locations - lower) / (upper - lower).clamp_min(torch.finfo(points.dtype).tiny)
    sampled = a + ratio[..., None] * (b - a)
    return torch.where((cumulative[:, -1] <= DISTANCE_TOL_M)[:, None, None], points[:, :1], sampled)


def _shape_distance(a, b):
    return (a - b).square_().sum(-1).mean(-1).sqrt_()


def _corridor_partition(shapes, order, separation, forced_leaders=1):
    """Assign to the closest earlier representative, visiting routes in priority order."""
    ordered = shapes[order]
    nearest = shapes.new_full((len(order),), torch.inf)
    cluster = torch.zeros_like(order)
    leaders = []
    i = 0
    while i < len(order):
        cluster[i] = len(leaders)
        leaders.append(i)
        tail = slice(i + 1, None)
        distances = _shape_distance(ordered[tail], ordered[i])
        closer = distances < nearest[tail]
        cluster[tail].masked_fill_(closer, len(leaders) - 1)
        nearest[tail] = torch.where(closer, distances, nearest[tail])
        if i + 1 < forced_leaders:
            i += 1
        else:
            uncovered = (nearest[tail] >= separation).nonzero().flatten()
            if not len(uncovered):
                break
            i += 1 + int(uncovered[0])
    original_cluster = torch.empty_like(order)
    original_cluster[order] = cluster
    return order[leaders], original_cluster


def _front_shape_scores(shapes, representatives, cluster, budget_mib):
    # One RMS pair needs two coordinates and their squared norm at each station.
    n = len(shapes)
    pair_bytes = (3 * shapes.shape[1] + 4) * shapes.element_size()
    workspace = min(64 * 1024**2, int(budget_mib * 1024**2) // 16)
    rows = min(n, max(1, workspace // (n * pair_bytes)))
    require_workspace(shapes.device, rows * n * pair_bytes, budget_mib)
    score = shapes.new_empty(n)
    sizes = torch.bincount(cluster)
    is_leader = torch.zeros_like(cluster, dtype=torch.bool)
    is_leader[representatives] = True
    for start in range(0, n, rows):
        tile = slice(start, start + rows)
        d = _shape_distance(shapes[tile, None], shapes[None, :])
        nearest = d.masked_fill(~(d > 1e-9), torch.inf).amin(1)
        nearest.masked_fill_(~torch.isfinite(nearest), 0.)
        leader_score = nearest
        if len(representatives) > 1:
            inter = d.masked_fill_(cluster[tile, None] == cluster[None, :], torch.inf).amin(1)
            leader_score = torch.where(torch.isfinite(inter), inter, nearest)
        score[tile] = torch.where(is_leader[tile], leader_score, nearest / sizes[cluster[tile]])
    return score


def _split_front_crowding(routes, objective_crowding, problem, samples, config):
    shapes = _polyline_samples(routes, problem.start, problem.end, samples, config.gpu_memory_budget_mib)
    separation = config.pilot.core.corridor_separation_factor * problem.constraints.max_span_m
    order = torch.argsort(-_finite_crowding(objective_crowding), stable=True)
    representatives, cluster = _corridor_partition(shapes, order, separation)
    shape = _front_shape_scores(shapes, representatives, cluster, config.gpu_memory_budget_mib)
    finite = torch.isfinite(objective_crowding)
    positive = finite & (objective_crowding > 0)
    obj_mean = objective_crowding[positive].mean() if bool(positive.any()) else objective_crowding.new_tensor(1.)
    positive_shape = shape > 0
    shape_mean = shape[positive_shape].mean() if bool(positive_shape.any()) else shape.new_tensor(1.)
    objective = torch.where(finite, objective_crowding / obj_mean.clamp_min(1e-12), torch.inf)
    return torch.maximum(objective, shape / shape_mean.clamp_min(1e-12))


def _finite_crowding(values):
    return torch.nan_to_num(values, nan=-1., posinf=1e9)


def tournament(population, rank, crowding, contenders, coins, core):
    a, b = contenders.unbind(-1)
    cv = population.values.violation
    first_ok, second_ok = cv[a] <= 0, cv[b] <= 0
    ca, cb = _finite_crowding(crowding[a]), _finite_crowding(crowding[b])
    choose_a = torch.where(ca > cb + core.crowding_tolerance, True,
                           torch.where(cb > ca + core.crowding_tolerance, False, coins < .5))
    choose_a = torch.where(rank[a] != rank[b], rank[a] < rank[b], choose_a)
    choose_a = torch.where(~first_ok & ~second_ok, ~(cv[b] < cv[a] - core.cv_tolerance), choose_a)
    choose_a = torch.where(first_ok != second_ok, first_ok, choose_a)
    return torch.where(choose_a, a, b)


def _draw_contenders(size, shape, device, generator):
    first = torch.randint(size, shape, device=device, generator=generator)
    other = torch.randint(size - 1, shape, device=device, generator=generator)
    second = other + (other >= first)
    return torch.stack((first, second), -1), torch.rand(shape, device=device, generator=generator, dtype=torch.float64)


def parent_pairs(population, count, rank, crowding, config, generator, *, distinct):
    if not len(population):
        raise ValueError("PILOT parent selection requires a population")
    device, core = population.ids.device, config.pilot.core
    retries = torch.zeros(count, device=device, dtype=torch.long)
    if len(population) == 1:
        return torch.zeros((count, 2), device=device, dtype=torch.long), retries
    contenders, coins = _draw_contenders(len(population), (count, 2), device, generator)
    result = tournament(population, rank, crowding, contenders, coins, core)
    if distinct:
        for _ in range(core.parent_retries):
            pending = result[:, 0] == result[:, 1]
            if not bool(pending.any()):
                break
            contenders, coins = _draw_contenders(len(population), (count,), device, generator)
            replacement = tournament(population, rank, crowding, contenders, coins, core)
            result[:, 1] = torch.where(pending, replacement, result[:, 1])
            retries += pending.long()
    return result, retries


def identity_groups(routes, budget_mib):
    width = routes.xy.shape[1]
    require_workspace(routes.xy.device, len(routes) * (2 * width + 1) * 32, budget_mib)
    safe = torch.where(routes.valid[..., None], routes.xy, 0)
    bits = safe.reshape(len(routes), 2 * width).view(torch.int64)
    keys = torch.cat((routes.counts[:, None], bits), 1)
    unique, inverse = torch.unique(keys, dim=0, return_inverse=True)
    return inverse, len(unique)


def deduplicated_indices(population, config):
    require_workspace(population.ids.device, len(population) * 256, config.gpu_memory_budget_mib)
    groups, count = identity_groups(population.routes, config.gpu_memory_budget_mib)
    size, cv = len(population), population.values.violation
    rows = torch.arange(size, device=groups.device)
    first = torch.full((count,), size, device=groups.device, dtype=torch.long)
    first.scatter_reduce_(0, groups, rows, reduce="amin")
    feasible = torch.full_like(first, size)
    feasible.scatter_reduce_(0, groups, torch.where(cv <= 0, rows, size), reduce="amin")
    representatives = torch.where(feasible < size, feasible, first)
    low, high = cv.new_full((count,), torch.inf), cv.new_full((count,), -torch.inf)
    low.scatter_reduce_(0, groups, cv, reduce="amin")
    high.scatter_reduce_(0, groups, cv, reduce="amax")
    # Identical evaluated routes normally share CV. Preserve non-transitive
    # tolerance comparisons if injected/corrected records differ within a group.
    difficult = ((feasible == size) & (low < high - config.pilot.core.cv_tolerance)).nonzero().flatten()
    if len(difficult):
        order = groups.argsort(stable=True)
        lengths = torch.bincount(groups, minlength=count)
        starts = lengths.cumsum(0) - lengths
        best = representatives[difficult]
        for offset in range(1, int(lengths[difficult].max())):
            candidate = order[(starts[difficult] + offset).clamp_max(size - 1)]
            replace = (lengths[difficult] > offset) & (cv[candidate] < cv[best] - config.pilot.core.cv_tolerance)
            best = torch.where(replace, candidate, best)
        representatives[difficult] = best
    return representatives.sort().values


def select_population(population, size, config, workspace_bytes, diagnostics, *, deduplicate,
                      shape_samples=0, problem=None):
    if deduplicate:
        unique = deduplicated_indices(population, config)
        if len(unique) >= size:
            diagnostics["population_duplicates_removed"] = diagnostics.get("population_duplicates_removed", 0) + len(population) - len(unique)
            population = population.take(unique)
        else:
            # Unlike the original PILOT rollback, every distinct route survives;
            # ranked duplicates only fill the remaining slots.
            diagnostics["population_dedup_fills"] = diagnostics.get("population_dedup_fills", 0) + 1
            rank, distance = ranked(population, config, workspace_bytes)
            order = tensor_order(rank, distance, len(population))
            representative = torch.zeros(len(population), dtype=torch.bool, device=order.device)
            representative[unique] = True
            kept = representative[order]
            return population.take(torch.cat((order[kept], order[~kept]))[:size])
    rank, distance = ranked(population, config, workspace_bytes)
    if shape_samples and problem is not None and len(population) > size:
        order = torch.argsort(rank, stable=True)
        cutoff_rank = rank[order[size - 1]]
        crit = (rank == cutoff_rank).nonzero().flatten()
        n_before = int((rank < cutoff_rank).sum())
        if len(crit) > size - n_before and len(crit) > 2:
            distance[crit] = _split_front_crowding(population.routes.take(crit), distance[crit], problem,
                                                   shape_samples, config)
            diagnostics["bispace_selection_calls"] = diagnostics.get("bispace_selection_calls", 0) + 1
    return population.take(tensor_order(rank, distance, size))


def apportion_elite_quotas(weights: torch.Tensor, budget: int) -> torch.Tensor:
    """Apportion a positive weighted budget with one evaluation reserved per elite."""
    if budget < len(weights):
        raise ValueError("weighted elite budget must cover every lane")
    total = weights.sum()
    if not bool(torch.isfinite(total)):
        weights = weights / weights.max()
        total = weights.sum()
    raw = (weights / total) * float(budget)
    quota = raw.floor().long().clamp_min(1)
    remaining = budget - int(quota.sum().item())
    if remaining > 0:
        order = torch.argsort(raw - quota.double(), descending=True, stable=True)
        quota[order[:remaining]] += 1
    # A strongly concentrated weight can leave multiple lanes at the minimum.
    while remaining < 0:
        order = torch.argsort(quota, descending=True, stable=True)
        trim = order[quota[order] > 1][:-remaining]
        quota[trim] -= 1
        remaining += len(trim)
    return quota


def elite_indices(population, rank, crowding, config, *, shape_samples=0, problem=None):
    front = ((population.values.violation <= 0) & (rank == 0)).nonzero().flatten()
    if not len(front):
        return front, torch.empty(0, device=front.device, dtype=torch.bool)
    core = config.pilot.core
    boundary = torch.unique(front[population.values.objectives[front].argmin(0)])
    pool = front[(front[:, None] != boundary[None, :]).all(1)]
    corridor_reps = torch.empty(0, device=front.device, dtype=torch.long)
    if shape_samples and problem is not None and len(pool):
        sep = core.corridor_separation_factor * problem.constraints.max_span_m
        shapes = _polyline_samples(population.routes.take(front), problem.start, problem.end,
                                   shape_samples, config.gpu_memory_budget_mib)
        is_bound = (front[:, None] == boundary[None, :]).any(1)
        mandatory = is_bound.nonzero().flatten()
        pool_local_t = (~is_bound).nonzero().flatten()
        obj_f = population.values.objectives.index_select(0, front)
        f_min = obj_f.amin(0)
        f_span = torch.where(obj_f.amax(0) > f_min, obj_f.amax(0) - f_min, 1.0)
        norm_sum = ((obj_f - f_min) / f_span).sum(1)
        c_order = torch.argsort(-_finite_crowding(crowding.index_select(0, front)[pool_local_t]), stable=True)
        p_sorted = pool_local_t.index_select(0, c_order)
        s_order = torch.argsort(norm_sum.index_select(0, p_sorted), stable=True)
        order = torch.cat((mandatory, p_sorted.index_select(0, s_order)))
        chosen, _ = _corridor_partition(shapes, order, sep, forced_leaders=len(mandatory))
        corridor_reps = front[chosen[len(mandatory):]]
        is_bound[chosen] = True
        pool = front[~is_bound]
    count = min(len(pool), max(core.sparse_min_elites, math.ceil(core.sparse_fraction * len(front))))
    sparse = pool[torch.argsort(-_finite_crowding(crowding[pool]), stable=True)[:count]]
    priority = torch.cat((boundary, corridor_reps, sparse))
    exhaustive_count = len(priority)
    if core.local_include_rest:
        selected = torch.zeros_like(rank, dtype=torch.bool)
        selected[priority] = True
        rest = front[~selected[front]]
        priority = torch.cat((priority, rest))
    limit = min(len(priority), max(core.local_min_elites, math.ceil(config.popsize * core.local_fraction)))
    return priority[:limit], torch.arange(limit, device=front.device) < exhaustive_count


def inherited_survival(previous, counts, current, budget_mib):
    if previous is None:
        return torch.zeros(len(current), device=current.xy.device, dtype=torch.long)
    width = max(previous.xy.shape[1], current.xy.shape[1])
    require_workspace(current.xy.device, (len(previous) + len(current)) * max(1, width) * 64, budget_mib)
    joined = TowerBatch.concatenate([previous, current])
    groups, size = identity_groups(joined, budget_mib)
    history = torch.zeros(size, device=groups.device, dtype=torch.long)
    history.scatter_reduce_(0, groups[:len(previous)], counts, reduce="amax")
    return history[groups[len(previous):]]


def updated_survival(previous, counts, current, budget_mib):
    return inherited_survival(previous, counts, current, budget_mib) + 1
