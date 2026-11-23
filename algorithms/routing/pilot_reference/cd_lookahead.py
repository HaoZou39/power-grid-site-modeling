"""Corridor-conditioned tower-count and VNS scheduling (research CD-RL policy)."""

import math

import numpy as np
import torch

from modeling.routing.device_memory import require_workspace
from modeling.routing.geometry import DISTANCE_TOL_M
from .tensor_population import _finite_crowding, _polyline_samples, _shape_distance


def corridor_close_rows(shapes, separation, gpu_memory_budget_mib):
    n = len(shapes)
    pair_bytes = (3 * shapes.shape[1] + 4) * shapes.element_size()
    workspace = gpu_memory_budget_mib * 1024**2
    rows = min(n, max(1, workspace // (16 * n * pair_bytes)))
    require_workspace(shapes.device, rows * n * pair_bytes, gpu_memory_budget_mib)
    close_rows = []
    for start in range(0, n, rows):
        distance = _shape_distance(shapes[start:start + rows, None], shapes[None, :])
        close_rows.extend((distance < separation).tolist())
    return close_rows


class CorridorDimensionLookahead:
    def __init__(self, profile):
        self.profile = profile
        self.gamma = profile.history_decay
        self.ucb_alpha = profile.exploration
        self.gamma_mdp = profile.discount
        # Macro-arm state: key -> [discounted_pulls, discounted_reward, discounted_dq_sum, last_q_gap]
        self.corridor_stats: dict[tuple[int, int, int], list[float]] = {}
        self.total_corridor_pulls: float = 0.0
        # Route-level VNS exhaustion memory: route_bytes -> attempts weighted by outcome
        self.route_refinements: dict[bytes, int] = {}
        # Micro-arm state: (corridor_key, K) -> [discounted_count, discounted_quality]
        self.dim_stats: dict[tuple[tuple[int, int, int], int], list[float]] = {}
        self.global_dim_stats: dict[int, list[float]] = {}
        self.total_dim_obs: float = 0.0
        # RL coupling: VNS reward indexed by (corridor_key, K) -> [pulls, reward]
        self.vns_dim_stats: dict[tuple[tuple[int, int, int], int], list[float]] = {}
        # Hint counts (requests, requests for previously observed target states): (corridor_key, K_from, K_to) -> [requests, seen targets]
        self.dim_transitions: dict[tuple[tuple[int, int, int], int, int], list[float]] = {}
        # Cached Bellman value table V_dim[(sig, K)] computed each generation
        self.bellman_v_dim: dict[tuple[tuple[int, int, int], int], float] = {}

    @staticmethod
    def _route_bytes(xy_cpu, counts_cpu, idx: int) -> bytes:
        k = int(counts_cpu[idx])
        if k <= 0:
            return b""
        return xy_cpu[idx, :k].tobytes()

    @staticmethod
    def _corridor_signatures(shapes: torch.Tensor, start, end, sep: float) -> list[tuple[int, int, int]]:
        """Quantize 25%, 50%, 75% lateral offsets in the start->end frame into geometric bins."""
        n = len(shapes)
        if not n:
            return []
        s = shapes.shape[1]
        p0 = shapes.new_tensor(start, dtype=torch.float64)
        p1 = shapes.new_tensor(end, dtype=torch.float64)
        chord = p1 - p0
        base_len = float(torch.linalg.vector_norm(chord).item())
        if base_len <= 1e-6:
            return [(0, 0, 0)] * n
        u = chord / base_len
        normal = torch.stack((-u[1], u[0]))
        q_idx = [max(0, s // 4), max(0, s // 2), max(0, (3 * s) // 4)]
        pts = shapes[:, q_idx, :] - p0[None, None, :]
        lat = (pts * normal[None, None, :]).sum(-1)
        bin_m = max(12.0, 0.5 * float(sep))
        bins = torch.round(lat / bin_m).long().cpu().tolist()
        return [(int(row[0]), int(row[1]), int(row[2])) for row in bins]

    @staticmethod
    def _ideal_and_scale(objectives: torch.Tensor, front_indices: torch.Tensor, problem) -> tuple[torch.Tensor, torch.Tensor]:
        """Compute ideal point and reference scale aligned with [K, L_3D, Theta_bend, C_cross]."""
        obj_f = objectives.index_select(0, front_indices)
        f_min = obj_f.amin(0)
        f_span = obj_f.amax(0) - f_min
        base_len = float(math.hypot(problem.end[0] - problem.start[0], problem.end[1] - problem.start[1]))
        max_span = float(problem.constraints.max_span_m)
        floors = obj_f.new_tensor([1.0, max(0.05 * base_len, 1.0), 0.20, max(0.20 * max_span, 10.0)])
        scale = torch.maximum(f_span, floors)
        return f_min, scale

    def _raw_dim_reward(self, sig: tuple[int, int, int], k_cand: int, log_tot: float) -> tuple[float, float]:
        """Return (immediate_reward, ucb_bonus) for state (sig, k_cand), coupling population quality & VNS yield."""
        loc = self.dim_stats.get((sig, k_cand))
        glob = self.global_dim_stats.get(k_cand)
        n_loc = loc[0] if loc is not None else 0.0
        r_loc = loc[1] if loc is not None else 0.0
        n_glob = glob[0] if glob is not None else 0.0
        r_glob = glob[1] if glob is not None else 0.0
        mean_glob = (r_glob + 0.3) / (n_glob + 1.0)
        mean_loc = (r_loc + 0.5 * mean_glob) / (n_loc + 0.5)
        vns_stat = self.vns_dim_stats.get((sig, k_cand))
        if vns_stat is not None and vns_stat[0] > 0:
            vns_bonus = 0.30 * (vns_stat[1] / (vns_stat[0] + 0.5))
            mean_loc += vns_bonus
        bonus = 0.15 * math.sqrt(log_tot / (1.0 + n_loc + 0.25 * n_glob))
        return mean_loc, bonus

    def _run_bellman_value_iteration(self, bounds, state):
        """Back up independent corridors and adjacent tower counts in float64."""
        low, high = int(bounds.lower), int(bounds.upper)
        if not self.dim_stats or high < low:
            return
        signatures = sorted({sig for sig, _ in self.dim_stats})
        counts = range(low, high + 1)
        shape = (len(signatures), len(counts))
        rewards = np.empty(shape)
        values = np.empty(shape)
        down = np.full(shape, 0.55)
        up = np.full(shape, 0.55)
        log_total = math.log(1.0 + max(1.0, self.total_dim_obs))
        for row, signature in enumerate(signatures):
            for col, count in enumerate(counts):
                reward, bonus = self._raw_dim_reward(signature, count, log_total)
                prior = 0.02 * (high - count) / max(1, high - low)
                rewards[row, col] = reward + prior
                values[row, col] = reward + bonus + prior
                for step, probabilities in ((-1, down), (1, up)):
                    entry = self.dim_transitions.get((signature, count, count + step))
                    if entry is not None:
                        probabilities[row, col] = (entry[1] + 0.5) / (entry[0] + 1.0)

        for _ in range(self.profile.horizon):
            best = np.maximum(values, rewards + self.gamma_mdp * values)
            for src, dst, probabilities in ((slice(1, None), slice(None, -1), down),
                                            (slice(None, -1), slice(1, None), up)):
                p = probabilities[:, src]
                future = p * values[:, dst] + (1.0 - p) * values[:, src]
                best[:, src] = np.maximum(best[:, src], rewards[:, dst] + self.gamma_mdp * future)
            values = best
        self.bellman_v_dim = {(sig, k): value for sig, row in zip(signatures, values.tolist())
                              for k, value in zip(counts, row)}
        state.count("cd_rl_bellman_backups")

    def observe_population(self, population, rank: torch.Tensor, state, bounds=None) -> None:
        """Accumulate feasible-population quality and back up tower-count values."""
        feas = (population.values.violation <= 0).nonzero().flatten()
        front0 = ((population.values.violation <= 0) & (rank == 0)).nonzero().flatten()
        if not len(feas) or not len(front0):
            return
        f_min, scale = self._ideal_and_scale(population.values.objectives, front0, state.problem)
        if len(feas) > self.profile.observation_limit:
            order = torch.argsort(rank.index_select(0, feas), stable=True)[:self.profile.observation_limit]
            feas = feas.index_select(0, order)
        sep = 0.25 * float(state.problem.constraints.max_span_m)
        shapes = _polyline_samples(population.routes.take(feas), state.problem.start, state.problem.end,
                                   self.profile.micro_samples, state.config.gpu_memory_budget_mib)
        sigs = self._corridor_signatures(shapes, state.problem.start, state.problem.end, sep)
        obj_sub = population.values.objectives.index_select(0, feas)
        norm_obj = (obj_sub - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        q_gap = norm_obj.amax(1).cpu().tolist()
        ranks_cpu = rank.index_select(0, feas).cpu().tolist()
        counts_cpu = population.routes.counts.index_select(0, feas).cpu().tolist()

        for v in self.dim_stats.values():
            v[0] *= self.gamma
            v[1] *= self.gamma
        for v in self.global_dim_stats.values():
            v[0] *= self.gamma
            v[1] *= self.gamma

        for sig, k_val, r_val, q_val in zip(sigs, counts_cpu, ranks_cpu, q_gap):
            k_int = int(k_val)
            reward = max(0.0, 1.0 - float(q_val)) * (1.0 if r_val == 0 else 0.5 / (1.0 + float(r_val)))
            entry = self.dim_stats.setdefault((sig, k_int), [0.0, 0.0])
            entry[0] += 1.0
            entry[1] += reward
            g_entry = self.global_dim_stats.setdefault(k_int, [0.0, 0.0])
            g_entry[0] += 1.0
            g_entry[1] += reward
            self.total_dim_obs += 1.0
        state.diagnostics["cd_bandit_dim_arms"] = len(self.dim_stats)
        if bounds is not None:
            self._run_bellman_value_iteration(bounds, state)

    def select_target_counts(self, first, second, default_hint: torch.Tensor, bounds, state,
                             *, forced_target_index: int | None = None) -> torch.Tensor:
        """Choose bounded offspring tower-count hints from quality and lookahead values."""
        n = len(default_hint)
        if not n or bounds.upper <= bounds.lower:
            return default_hint
        hint = default_hint.clone()
        first_ok = first.values.violation <= 0
        second_ok = second.values.violation <= 0
        both_bad = ~first_ok & ~second_ok
        if bool(both_bad.any()):
            coin = torch.rand(n, device=hint.device, generator=state.generator, dtype=torch.float64) < 0.5
            bump = both_bad & coin & (hint < bounds.upper)
            hint = torch.where(bump, hint + 1, hint)

        if not self.global_dim_stats:
            return hint.clamp(bounds.lower, bounds.upper)

        c1, c2 = first.routes.counts, second.routes.counts
        explore_draw = torch.rand(n, device=hint.device, generator=state.generator, dtype=torch.float64)
        active = (c1 != c2) | (explore_draw < 0.25)
        active_rows = active.nonzero().flatten()
        if not len(active_rows):
            return hint.clamp(bounds.lower, bounds.upper)

        sep = 0.25 * float(state.problem.constraints.max_span_m)
        better_second = state.better(first, second)
        chosen_parents = second.routes.where(better_second, first.routes).take(active_rows)
        shapes = _polyline_samples(chosen_parents, state.problem.start, state.problem.end,
                                   self.profile.micro_samples, state.config.gpu_memory_budget_mib)
        sigs = self._corridor_signatures(shapes, state.problem.start, state.problem.end, sep)
        k0_list = hint.index_select(0, active_rows).cpu().tolist()
        k_alt_list = torch.where(better_second, c1, c2).index_select(0, active_rows).cpu().tolist()

        new_k = []
        changed = 0
        log_tot = math.log(1.0 + max(1.0, self.total_dim_obs))
        use_bellman = bool(self.bellman_v_dim)
        for sig, k0, k_alt in zip(sigs, k0_list, k_alt_list):
            k0_i, kalt_i = int(k0), int(k_alt)
            cand_ks = {
                max(bounds.lower, min(bounds.upper, k0_i - 1)),
                max(bounds.lower, min(bounds.upper, k0_i)),
                max(bounds.lower, min(bounds.upper, k0_i + 1)),
                max(bounds.lower, min(bounds.upper, kalt_i)),
            }
            best_k = k0_i
            best_u = -1e9
            for k_cand in sorted(cand_ks):
                mean_loc, bonus = self._raw_dim_reward(sig, k_cand, log_tot)
                ucb = mean_loc + bonus
                if use_bellman:
                    v_next = self.bellman_v_dim.get((sig, k_cand), ucb)
                    tr = self.dim_transitions.get((sig, k0_i, k_cand))
                    p_tr = (tr[1] + 0.5) / (tr[0] + 1.0) if (tr is not None and k_cand != k0_i) else 0.70
                    ucb = 0.50 * ucb + 0.50 * (p_tr * v_next + (1.0 - p_tr) * self.bellman_v_dim.get((sig, k0_i), ucb))
                if k_cand == k0_i:
                    ucb += 0.04
                if ucb > best_u:
                    best_u = ucb
                    best_k = k_cand
            if best_k != k0_i:
                changed += 1
                tr_entry = self.dim_transitions.setdefault((sig, k0_i, best_k), [0.0, 0.0])
                tr_entry[0] += 1.0
                if (sig, best_k) in self.dim_stats:
                    tr_entry[1] += 1.0
            new_k.append(best_k)
        if changed:
            hint[active_rows] = torch.tensor(new_k, device=hint.device, dtype=hint.dtype)
            state.count("cd_bandit_dim_transitions", changed)
        return hint.clamp(bounds.lower, bounds.upper)

    @staticmethod
    def prioritize_shorten(routes, points: torch.Tensor, state) -> tuple[torch.Tensor, torch.Tensor]:
        """Rank internal towers per route for dimension reduction (K -> K-1) by collinearity and span slack."""
        width = routes.xy.shape[1]
        n_routes = len(routes)
        if not width or not n_routes:
            empty = torch.empty((n_routes, 0), device=routes.xy.device, dtype=torch.long)
            return empty, torch.empty((n_routes, 0), device=routes.xy.device, dtype=torch.bool)
        prev_pts = points[:, :-2]
        curr_pts = points[:, 1:-1]
        next_pts = points[:, 2:]
        u1 = curr_pts - prev_pts
        u2 = next_pts - curr_pts
        merged_vec = next_pts - prev_pts
        l1 = torch.linalg.vector_norm(u1, dim=-1)
        l2 = torch.linalg.vector_norm(u2, dim=-1)
        merged_len = torch.linalg.vector_norm(merged_vec, dim=-1)

        max_span = float(state.problem.constraints.max_span_m)
        min_span = 2.0 * float(state.problem.constraints.tower_radius_m)
        cols = torch.arange(width, device=routes.xy.device)[None, :]
        valid_tower = (routes.counts[:, None] > 1) & (cols < routes.counts[:, None])
        span_feasible = (
            valid_tower
            & (merged_len <= max_span + DISTANCE_TOL_M)
            & (merged_len >= min_span - DISTANCE_TOL_M)
        )
        cos_theta = ((u1 * u2).sum(-1) / (l1 * l2 + 1e-8)).clamp(-1.0, 1.0)
        span_slack = (1.0 - merged_len / max(max_span, 1.0)).clamp(0.0, 1.0)
        score = torch.where(span_feasible, cos_theta + 0.25 * span_slack, -torch.inf)
        priority = score.argsort(dim=1, descending=True, stable=True)
        sorted_valid = span_feasible.gather(1, priority)
        return priority, sorted_valid

    def select_elites_and_quotas(self, population, rank: torch.Tensor, crowding: torch.Tensor,
                                 state, limit_evals: int, shape_samples: int = 16):
        """Prioritize corridor representatives and distribute the available VNS evaluations."""
        device = population.ids.device
        core = state.config.pilot.core
        front0 = ((population.values.violation <= 0) & (rank == 0)).nonzero().flatten()
        if not len(front0):
            empty_l = torch.empty(0, device=device, dtype=torch.long)
            empty_b = torch.empty(0, device=device, dtype=torch.bool)
            return empty_l, empty_b, empty_l, {}

        f_min, scale = self._ideal_and_scale(population.values.objectives, front0, state.problem)
        feas = (population.values.violation <= 0).nonzero().flatten()
        obj_feas = population.values.objectives.index_select(0, feas)
        norm_feas = (obj_feas - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        q_gap_feas = norm_feas.amax(1)
        q_mean_feas = norm_feas.mean(1)
        rank_feas = rank.index_select(0, feas)

        # Bound each rank pool separately so a large first front leaves room for secondary corridors.
        r0_mask = rank_feas == 0
        sub_mask = (rank_feas >= 1) & (rank_feas <= 2) & (q_gap_feas <= self.profile.incubation_gap)
        r0_idx = feas.index_select(0, r0_mask.nonzero().flatten())
        if len(r0_idx) > self.profile.front_limit:
            q_r0 = q_mean_feas.index_select(0, r0_mask.nonzero().flatten())
            c_r0 = _finite_crowding(crowding.index_select(0, r0_idx))
            keep_r0 = torch.argsort(q_r0 - 0.05 * c_r0, stable=True)[:self.profile.front_limit]
            r0_idx = r0_idx.index_select(0, keep_r0)
        sub_idx = feas.index_select(0, sub_mask.nonzero().flatten())
        if len(sub_idx) > self.profile.incubation_limit:
            q_sub = q_gap_feas.index_select(0, sub_mask.nonzero().flatten())
            keep_sub = torch.argsort(q_sub, stable=True)[:self.profile.incubation_limit]
            sub_idx = sub_idx.index_select(0, keep_sub)
        pool_idx = torch.cat((r0_idx, sub_idx))
        n_pool = len(pool_idx)
        pool_routes = population.routes.take(pool_idx)
        xy_cpu = pool_routes.xy.detach().cpu().numpy()
        counts_cpu = pool_routes.counts.detach().cpu().numpy()
        route_keys = [self._route_bytes(xy_cpu, counts_cpu, i) for i in range(n_pool)]
        ref_counts = [self.route_refinements.get(k, 0) for k in route_keys]

        sep = float(core.corridor_separation_factor) * float(state.problem.constraints.max_span_m)
        shapes = _polyline_samples(pool_routes, state.problem.start, state.problem.end,
                                   max(2, shape_samples), state.config.gpu_memory_budget_mib)
        sigs = self._corridor_signatures(shapes, state.problem.start, state.problem.end, sep)
        close_rows = corridor_close_rows(shapes, sep, state.config.gpu_memory_budget_mib)

        pool_obj = population.values.objectives.index_select(0, pool_idx)
        pool_norm = (pool_obj - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        pool_q_gap = pool_norm.amax(1).cpu().tolist()
        pool_q_mean = pool_norm.mean(1).cpu().tolist()
        pool_slack = pool_norm[:, 1:4].mean(1).clamp(0.0, 1.5).cpu().tolist()
        pool_rank = rank.index_select(0, pool_idx).cpu().tolist()
        pool_crowd = _finite_crowding(crowding.index_select(0, pool_idx)).cpu().tolist()

        r0_local = [i for i in range(n_pool) if pool_rank[i] == 0]
        boundary_local = []
        if r0_local:
            r0_t = torch.tensor(r0_local, device=device, dtype=torch.long)
            obj_r0 = pool_obj.index_select(0, r0_t)
            min_vals = obj_r0.amin(0)
            for m in range(4):
                tied = (obj_r0[:, m] <= min_vals[m] + 1e-9).nonzero().flatten().cpu().tolist()
                candidates_m = [r0_local[t] for t in tied]
                best_m = min(candidates_m, key=lambda idx: (ref_counts[idx], pool_q_mean[idx]))
                if best_m not in boundary_local:
                    boundary_local.append(best_m)

        seed_order = sorted(
            range(n_pool),
            key=lambda i: (pool_rank[i] > 0, ref_counts[i] > 0, pool_q_mean[i], -pool_crowd[i]),
        )
        clusters: list[list[int]] = []
        cluster_centers: list[int] = []
        for i in seed_order:
            assigned = False
            for c_idx, center in enumerate(cluster_centers):
                if close_rows[i][center]:
                    clusters[c_idx].append(i)
                    assigned = True
                    break
            if not assigned:
                cluster_centers.append(i)
                clusters.append([i])

        log_tot = math.log(1.0 + max(1.0, self.total_corridor_pulls))
        corridor_records = []
        for members in clusters:
            rep = min(members, key=lambda i: (ref_counts[i], pool_rank[i], pool_q_mean[i], -pool_crowd[i]))
            sig = sigs[rep]
            k_rep = int(counts_cpu[rep])
            stats = self.corridor_stats.get(sig, [0.0, 0.0, 0.0, pool_q_gap[rep]])
            n_c, r_c, dq_sum = stats[:3]
            emp_mean = (r_c + 0.35) / (n_c + 1.0)
            q_g = pool_q_gap[rep]
            phi_tau = math.exp(-0.5 * ((q_g - 0.20) / 0.10) ** 2)
            phi_slack = pool_slack[rep]
            ucb_explore = self.ucb_alpha * math.sqrt(log_tot / (1.0 + n_c))

            # Bellman multi-step continuation value V(s') in RL mode:
            # 1. Coupled dimension-chain value V_dim(k_c, K_rep)
            v_dim = self.bellman_v_dim.get((sig, k_rep), 0.5)
            # Extrapolate the observed change in gap over the configured horizon.
            avg_step_dq = (dq_sum + 0.04) / (n_c + 1.0)
            if q_g > self.profile.qualified_gap:
                p_grad = min(1.0, max(0.0, (self.profile.horizon * avg_step_dq) / max(0.02, q_g - self.profile.qualified_gap + 0.02)))
                v_tier_next = 0.85
            elif q_g > self.profile.core_gap:
                p_grad = min(1.0, max(0.0, (self.profile.horizon * avg_step_dq) / max(0.02, q_g - self.profile.core_gap + 0.02)))
                v_tier_next = 1.00
            else:
                p_grad = 0.50
                v_tier_next = 0.90
            bellman_future = self.gamma_mdp * (0.35 * p_grad * v_tier_next + 0.25 * v_dim)

            ucb_score = (
                emp_mean
                + bellman_future
                + 0.30 * phi_tau
                + 0.20 * phi_slack
                + ucb_explore
                - 0.60 * float(ref_counts[rep])
                - 0.12 * float(pool_rank[rep])
            )
            corridor_records.append({
                "rep": rep,
                "sig": sig,
                "k": k_rep,
                "rank": pool_rank[rep],
                "ucb": ucb_score,
                "q_gap": q_g,
                "ref_count": ref_counts[rep],
            })

        max_elites = max(core.local_min_elites, math.ceil(state.config.popsize * core.local_fraction))
        chosen_local: list[int] = list(boundary_local)
        chosen_ucb: dict[int, float] = {}
        max_corridor_ucb = max((c["ucb"] for c in corridor_records), default=1.0)
        for b_idx in boundary_local:
            chosen_ucb[b_idx] = max_corridor_ucb - 0.50 * float(ref_counts[b_idx])

        r0_corridors = sorted(
            [c for c in corridor_records if c["rank"] == 0 and c["rep"] not in chosen_local],
            key=lambda c: c["ucb"],
            reverse=True,
        )
        sec_corridors = sorted(
            [c for c in corridor_records if c["rank"] > 0 and c["rep"] not in chosen_local],
            key=lambda c: c["ucb"],
            reverse=True,
        )
        max_sec_slots = max(1, max_elites // 5)

        for c in r0_corridors:
            if len(chosen_local) >= max_elites - min(len(sec_corridors), max_sec_slots):
                break
            if not any(close_rows[c["rep"]][prev] for prev in chosen_local):
                chosen_local.append(c["rep"])
                chosen_ucb[c["rep"]] = c["ucb"]

        sec_added = 0
        for c in sec_corridors:
            if len(chosen_local) >= max_elites or sec_added >= max_sec_slots:
                break
            if not any(close_rows[c["rep"]][prev] for prev in chosen_local):
                chosen_local.append(c["rep"])
                chosen_ucb[c["rep"]] = c["ucb"]
                sec_added += 1

        remaining_r0 = sorted(
            [i for i in r0_local if i not in chosen_local],
            key=lambda i: (ref_counts[i], -pool_crowd[i], pool_q_mean[i]),
        )
        for i in remaining_r0:
            if len(chosen_local) >= max_elites:
                break
            chosen_local.append(i)
            st = self.corridor_stats.get(sigs[i], [0.0, 0.0, 0.0, 0.25])
            chosen_ucb[i] = (st[1] + 0.30) / (st[0] + 1.0) - 0.60 * float(ref_counts[i])

        limit = min(len(chosen_local), max_elites)
        chosen_local = chosen_local[:limit]
        chosen_t = torch.tensor(chosen_local, device=device, dtype=torch.long)
        priority = pool_idx.index_select(0, chosen_t)
        exhaustive = torch.ones(limit, device=device, dtype=torch.bool)

        ucb_vals = torch.tensor([chosen_ucb[i] for i in chosen_local], device=device, dtype=torch.float64)
        u_min, u_max = float(ucb_vals.min().item()), float(ucb_vals.max().item())
        if u_max > u_min + 1e-8 and limit_evals >= 2 * limit:
            norm_u = (ucb_vals - u_min) / (u_max - u_min)
            weights = self.profile.weight_low + (self.profile.weight_high - self.profile.weight_low) * norm_u
            raw_quota = (weights / weights.sum()) * float(limit_evals)
            quota = torch.floor(raw_quota).long().clamp_min(1)
            rem = int(limit_evals - int(quota.sum().item()))
            if rem > 0:
                frac_order = torch.argsort(raw_quota - quota.double(), descending=True, stable=True)
                quota[frac_order[:rem]] += 1
            elif rem < 0:
                # A very uneven profile can leave many lanes at the one-evaluation minimum.
                while rem < 0:
                    trim = torch.argsort(quota, descending=True, stable=True)
                    trim = trim[quota[trim] > 1][:-rem]
                    quota[trim] -= 1
                    rem += len(trim)
        else:
            quota = torch.full((limit,), limit_evals // max(1, limit), device=device, dtype=torch.long)
            quota[: limit_evals % max(1, limit)] += 1

        meta = {
            "sigs": [sigs[i] for i in chosen_local],
            "ks": [int(counts_cpu[i]) for i in chosen_local],
            "route_keys": [route_keys[i] for i in chosen_local],
            "q_gap_before": [pool_q_gap[i] for i in chosen_local],
            "q_mean_before": [pool_q_mean[i] for i in chosen_local],
            "f_min": f_min,
            "scale": scale,
            "secondary_selected": sec_added,
        }
        state.count("cd_bandit_secondary_elites", sec_added)
        state.diagnostics["cd_bandit_corridor_arms"] = len(self.corridor_stats)
        return priority, exhaustive, quota, meta

    def record_vns_feedback(self, current, candidate, accepted_mask: torch.Tensor, meta: dict, state) -> None:
        """Update corridor and tower-count rewards after exact VNS evaluation."""
        if not meta or not len(current):
            return
        sigs = meta["sigs"]
        ks = meta["ks"]
        route_keys = meta["route_keys"]
        q_gap_before = meta["q_gap_before"]
        q_mean_before = meta["q_mean_before"]
        f_min, scale = meta["f_min"], meta["scale"]

        cand_norm = (candidate.values.objectives - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        q_gap_after = cand_norm.amax(1).cpu().tolist()
        q_mean_after = cand_norm.mean(1).cpu().tolist()
        acc_list = accepted_mask.cpu().tolist()

        for v in self.corridor_stats.values():
            v[0] *= self.gamma
            v[1] *= self.gamma
            v[2] *= self.gamma
        for v in self.vns_dim_stats.values():
            v[0] *= self.gamma
            v[1] *= self.gamma

        for sig, k_val, r_key, acc, qg_b, qm_b, qg_a, qm_a in zip(
            sigs, ks, route_keys, acc_list, q_gap_before, q_mean_before, q_gap_after, q_mean_after
        ):
            if r_key:
                self.route_refinements[r_key] = self.route_refinements.get(r_key, 0) + (1 if acc else 2)
            entry = self.corridor_stats.setdefault(sig, [0.0, 0.0, 0.0, float(qg_b)])
            entry[0] += 1.0
            entry[3] = float(qg_a) if acc else float(qg_b)
            self.total_corridor_pulls += 1.0
            vd_entry = self.vns_dim_stats.setdefault((sig, int(k_val)), [0.0, 0.0])
            vd_entry[0] += 1.0
            if acc:
                dq = max(0.0, float(qm_b) - float(qm_a))
                dq_gap = max(0.0, float(qg_b) - float(qg_a))
                entry[2] += dq_gap
                crossed_tau = 1.0 if (float(qg_b) > self.profile.qualified_gap and float(qg_a) <= self.profile.qualified_gap) else 0.0
                reward = 0.50 + 2.50 * min(dq, 0.50) + 1.00 * crossed_tau
                entry[1] += reward
                vd_entry[1] += reward
                state.count("cd_bandit_positive_rewards")
        state.count("cd_bandit_updates")
