"""Equal elite quotas and ordered submission of parallel VNS improvements."""

import torch

from .tensor_population import TensorPopulation, ranked, elite_indices, identity_groups
from .tensor_refinement import vns
from .tensor_variation import encode_candidate


def _encode_improvements(current, candidate, bounds, state):
    routes = encode_candidate(candidate, current.routes.counts, bounds, state)
    width = max(routes.xy.shape[1], candidate.routes.xy.shape[1])
    first, second = routes.padded(width), candidate.routes.padded(width)
    same = (first.counts == second.counts) & ((first.xy == second.xy) | ~first.valid[..., None]).all(-1).all(-1)
    state.count("local_encoded_reuses", same.sum())
    before = len(state.budget.records)
    rescored = state.score(routes, state.budget.window("local_search", int((~same).sum())), allowed=~same,
                           origin="local_encoding")
    state.count("local_encoding_evaluations", len(state.budget.records) - before)
    encoded = candidate.where(same, rescored)
    accepted = state.better(current, encoded)
    state.count("local_encoded_accepts", accepted.sum())
    return encoded, accepted.nonzero().flatten()


def _submissions(current, candidate, bounds, state, start, preserve_improvements):
    if not preserve_improvements:
        encoded, accepted = _encode_improvements(current, candidate, bounds, state)
        return encoded.take(accepted), None

    counts = candidate.routes.counts
    retain = (candidate.ids >= start) & (candidate.values.violation <= 0)
    retain &= (counts >= bounds.lower) & (counts <= bounds.upper)
    kept = retain.nonzero().flatten()
    state.count("local_retained_raw", len(kept))
    pending = (~retain).nonzero().flatten()
    if not len(pending):
        return candidate, retain
    encoded, accepted = _encode_improvements(current.take(pending), candidate.take(pending), bounds, state)
    submitted = torch.cat((kept, pending[accepted]))
    order = submitted.argsort()
    additions = TensorPopulation.concatenate([candidate.take(kept), encoded.take(accepted)]).take(order)
    return additions, retain[submitted[order]]


def refine_population(population, bounds, state, select, *, preserve_improvements=False, bispace_samples=0, controller=None):
    if not state.budget.remaining_for("local_search"):
        return population
    rank, crowd = ranked(population, state.config, state.geometry.geometry.workspace_bytes)
    limit = min(state.budget.remaining_for("local_search"), state.config.pilot.local_budget_factor * state.config.popsize)
    if controller is not None:
        priority, exhaustive, quota, meta = controller.select_elites_and_quotas(
            population, rank, crowd, state, limit, shape_samples=max(16, bispace_samples))
    else:
        priority, exhaustive = (
            elite_indices(population, rank, crowd, state.config, shape_samples=bispace_samples, problem=state.problem)
            if bispace_samples else elite_indices(population, rank, crowd, state.config)
        )
        if not len(priority):
            return population
        # 平分额度，余数按精英优先顺序各加 1；每人含一次编码后评价。
        quota = torch.full((len(priority),), limit // len(priority), device=state.device, dtype=torch.long)
        quota[:limit % len(priority)] += 1
    if not len(priority):
        return population
    state.count("local_calls")
    state.count("local_selected_elites", len(priority))
    start = len(state.budget.records)
    lanes = (quota > 0).nonzero().flatten()
    if not len(lanes):
        return population
    current = population.take(priority[lanes])
    state.count("local_refined_elites", len(lanes))
    candidate = vns(current, state, state.budget.window("local_search", int(quota[lanes].sum() - len(lanes))),
                    exhaustive=exhaustive[lanes], quota=quota[lanes] - 1)
    raw = state.better(current, candidate)
    if controller is not None:
        if len(lanes) < len(priority):
            active = lanes.tolist()
            for key in ("sigs", "ks", "route_keys", "q_gap_before", "q_mean_before"):
                meta[key] = [meta[key][i] for i in active]
        controller.record_vns_feedback(current, candidate, raw, meta, state)
    state.count("local_raw_accepts", raw.sum())
    if not bool(raw.any()):
        state.count("local_evaluations", len(state.budget.records)-start)
        return population
    improved = raw.nonzero().flatten()
    added, retained = _submissions(current.take(improved), candidate.take(improved), bounds, state, start,
                                   preserve_improvements)
    state.count("local_evaluations", len(state.budget.records)-start)
    if not len(added):
        return population
    result = select(TensorPopulation.concatenate([population, added]))
    joined = type(added.routes).concatenate([added.routes, result.routes])
    groups, _ = identity_groups(joined, state.config.gpu_memory_budget_mib)
    survived = (groups[:len(added), None] == groups[None, len(added):]).any(1)
    state.count("local_surviving_proposals", survived.sum())
    if retained is not None:
        state.count("local_retained_survivors", (survived & retained).sum())
    return result
