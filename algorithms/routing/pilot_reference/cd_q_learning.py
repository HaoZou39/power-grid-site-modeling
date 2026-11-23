"""Tabular Q-learning for PILOT tower-count requests and VNS scheduling."""

import math
from collections import deque

import torch

from .cd_lookahead import CorridorDimensionLookahead, corridor_close_rows
from .tensor_population import _finite_crowding, _polyline_samples


class CorridorDimensionQLearner:
    """Two-stage model-free off-policy tabular Q-learner with FIFO experience replay over (corridor c, count k)."""

    SHAPE_SAMPLES = 16

    def __init__(self, profile):
        self.profile = profile
        self.gamma_ql = profile.discount
        self.beta_vns = profile.refinement_weight
        self.alpha_min = profile.min_learning_rate
        self.alpha_replay = profile.replay_learning_rate
        self.replay_sweeps = profile.replay_sweeps
        self.ucb_var = profile.variation_exploration
        self.ucb_vns = profile.refinement_exploration

        # (c, k, a) -> [visit_count, q_val]; (k, a) -> [visit_count, q_val]
        self.q_var: dict[tuple[tuple[int, int, int], int, int], list[float]] = {}
        self.q_pool: dict[tuple[int, int], list[float]] = {}
        self.total_var_updates: float = 0.0

        # (c, k) -> [visit_count, q_val]; c -> [visit_count, q_val]
        self.q_vns: dict[tuple[tuple[int, int, int], int], list[float]] = {}
        self.q_vns_corridor: dict[tuple[int, int, int], list[float]] = {}
        self.total_vns_updates: float = 0.0
        self.route_refinements: dict[bytes, int] = {}

        # Experience entry, including relabeled actions: (c_from, k_from, action_k, r_imm, c_to, k_to, is_feas)
        self.replay_buffer: deque[tuple[tuple[int, int, int], int, int, float, tuple[int, int, int], int, bool]] = (
            deque(maxlen=profile.replay_capacity)
        )
        self.last_f_min: torch.Tensor | None = None
        self.last_scale: torch.Tensor | None = None
        self.last_bounds: tuple[int, int] = (0, 0)
        self._pending_var_ctx: dict | None = None

    @staticmethod
    def _separation(state) -> float:
        return state.core.corridor_separation_factor * state.problem.constraints.max_span_m

    def _signatures(self, shapes: torch.Tensor, state) -> list[tuple[int, int, int]]:
        return CorridorDimensionLookahead._corridor_signatures(
            shapes, state.problem.start, state.problem.end, self._separation(state),
        )

    @staticmethod
    def _parsimony(k_val: int, k_low: int, k_high: int) -> float:
        return 0.02 * float(k_high - k_val) / max(1.0, float(k_high - k_low))

    def _q_pool_hat(self, k_from: int, action_k: int, k_low: int, k_high: int) -> tuple[float, float]:
        prior = 0.35 + self._parsimony(action_k, k_low, k_high)
        entry = self.q_pool.get((k_from, action_k))
        if entry is None:
            return prior, 0.0
        n_p, q_p = entry
        return (n_p * q_p + 0.5 * prior) / (n_p + 0.5), n_p

    def _q_var_hat(self, sig: tuple[int, int, int], k_from: int, action_k: int, k_low: int, k_high: int) -> tuple[float, float, float]:
        q_pool_est, n_pool = self._q_pool_hat(k_from, action_k, k_low, k_high)
        entry = self.q_var.get((sig, k_from, action_k))
        if entry is None:
            return q_pool_est, 0.0, n_pool
        n_loc, q_loc = entry
        return (n_loc * q_loc + 0.5 * q_pool_est) / (n_loc + 0.5), n_loc, n_pool

    def _q_vns_hat(self, sig: tuple[int, int, int], k_val: int) -> tuple[float, float]:
        c_entry = self.q_vns_corridor.get(sig)
        c_est = 0.35 if c_entry is None else (c_entry[0] * c_entry[1] + 0.5 * 0.35) / (c_entry[0] + 0.5)
        s_entry = self.q_vns.get((sig, k_val))
        if s_entry is None:
            return c_est, 0.0
        n_s, q_s = s_entry
        return (n_s * q_s + 0.5 * c_est) / (n_s + 0.5), n_s

    def coupled_value(self, sig: tuple[int, int, int], k_val: int, k_low: int, k_high: int) -> float:
        if self.gamma_ql <= 0.0:
            return 0.0
        kc = max(k_low, min(k_high, int(k_val)))
        neighbors = {max(k_low, min(k_high, kc - 1)), kc, max(k_low, min(k_high, kc + 1))}
        max_q_var = max(self._q_var_hat(sig, kc, a, k_low, k_high)[0] for a in neighbors)
        if self.beta_vns <= 0.0:
            return max_q_var
        q_vns_est, _ = self._q_vns_hat(sig, kc)
        return (1.0 - self.beta_vns) * max_q_var + self.beta_vns * q_vns_est

    def _td_target(self, r_imm: float, next_val: float, is_feas: bool) -> float:
        if not is_feas:
            return 0.0
        if self.gamma_ql <= 0.0:
            return float(r_imm)
        return (1.0 - self.gamma_ql) * float(r_imm) + self.gamma_ql * float(next_val)

    def _td_update(self, table: dict, key, target: float) -> None:
        entry = table.get(key)
        if entry is None:
            table[key] = [1.0, float(target)]
        else:
            n = entry[0] + 1.0
            alpha = max(self.alpha_min, 1.0 / n)
            entry[0] = n
            entry[1] += alpha * (float(target) - entry[1])

    @staticmethod
    def _replay_update(table: dict, key, target: float, alpha: float) -> None:
        entry = table.get(key)
        if entry is not None:
            entry[1] += alpha * (float(target) - entry[1])

    def prioritize_shorten(self, routes, points: torch.Tensor, state) -> tuple[torch.Tensor, torch.Tensor]:
        return CorridorDimensionLookahead.prioritize_shorten(routes, points, state)

    def observe_population(self, population, rank: torch.Tensor, state, bounds=None) -> None:
        """Refresh normalization scale and isotropically warm-start newly discovered corridor-count states."""
        feas = (population.values.violation <= 0).nonzero().flatten()
        front0 = ((population.values.violation <= 0) & (rank == 0)).nonzero().flatten()
        if bounds is not None:
            self.last_bounds = (int(bounds.lower), int(bounds.upper))
        if not len(feas) or not len(front0):
            return
        f_min, scale = CorridorDimensionLookahead._ideal_and_scale(population.values.objectives, front0, state.problem)
        self.last_f_min, self.last_scale = f_min, scale
        if len(feas) > self.profile.observation_limit:
            order = torch.argsort(rank.index_select(0, feas), stable=True)[:self.profile.observation_limit]
            feas = feas.index_select(0, order)
        shapes = _polyline_samples(
            population.routes.take(feas), state.problem.start, state.problem.end,
            self.SHAPE_SAMPLES, state.config.gpu_memory_budget_mib,
        )
        sigs = self._signatures(shapes, state)
        obj_sub = population.values.objectives.index_select(0, feas)
        norm_obj = (obj_sub - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        q_gap = norm_obj.amax(1).cpu().tolist()
        ranks_cpu = rank.index_select(0, feas).cpu().tolist()
        counts_cpu = population.routes.counts.index_select(0, feas).cpu().tolist()
        k_low, k_high = self.last_bounds

        new_state_r: dict[tuple[tuple[int, int, int], int], list[float]] = {}
        for sig, k_val, r_val, q_val in zip(sigs, counts_cpu, ranks_cpu, q_gap):
            k_int = max(k_low, min(k_high, int(k_val)))
            if (sig, k_int, k_int) not in self.q_var:
                r0 = max(0.0, 1.0 - float(q_val)) * (1.0 if r_val == 0 else 0.5 / (1.0 + float(r_val)))
                acc = new_state_r.setdefault((sig, k_int), [0.0, 0.0])
                acc[0] += 1.0
                acc[1] += r0
        for (sig, k_int), (cnt, tot) in new_state_r.items():
            base_q = 0.75 * (tot / cnt)
            for a_cand in {max(k_low, min(k_high, k_int - 1)), k_int, max(k_low, min(k_high, k_int + 1))}:
                init_val = base_q + self._parsimony(a_cand, k_low, k_high)
                if (sig, k_int, a_cand) not in self.q_var:
                    self.q_var[(sig, k_int, a_cand)] = [0.5, init_val]
                if (k_int, a_cand) not in self.q_pool:
                    self.q_pool[(k_int, a_cand)] = [0.5, init_val]
        state.diagnostics["cd_bandit_dim_arms"] = len(self.q_var)

    def select_target_counts(
        self, first, second, default_hint: torch.Tensor, bounds, state, *, forced_target_index: int | None = None
    ) -> torch.Tensor:
        """Stage I: select requested target counts via Upper-Confidence Q-values and stage parent context."""
        self._pending_var_ctx = None
        n = len(default_hint)
        k_low, k_high = int(bounds.lower), int(bounds.upper)
        self.last_bounds = (k_low, k_high)
        if not n or k_high <= k_low:
            return default_hint
        hint = default_hint.clone()
        first_ok = first.values.violation <= 0
        second_ok = second.values.violation <= 0
        both_bad = ~first_ok & ~second_ok
        if bool(both_bad.any()):
            coin = torch.rand(n, device=hint.device, generator=state.generator, dtype=torch.float64) < 0.5
            bump = both_bad & coin & (hint < k_high)
            hint = torch.where(bump, hint + 1, hint)

        if self.last_f_min is None or self.last_scale is None:
            return hint.clamp(k_low, k_high)

        c1, c2 = first.routes.counts, second.routes.counts
        explore_draw = torch.rand(n, device=hint.device, generator=state.generator, dtype=torch.float64)
        active = (c1 != c2) | (explore_draw < 0.25)
        if forced_target_index is not None and 0 <= int(forced_target_index) < n:
            active[int(forced_target_index)] = False
        active_rows = active.nonzero().flatten()
        if not len(active_rows):
            return hint.clamp(k_low, k_high)

        better_second = state.better(first, second)
        chosen_parents = second.where(better_second, first).take(active_rows)
        shapes = _polyline_samples(
            chosen_parents.routes, state.problem.start, state.problem.end,
            self.SHAPE_SAMPLES, state.config.gpu_memory_budget_mib,
        )
        sigs = self._signatures(shapes, state)
        k0_list = chosen_parents.routes.counts.cpu().tolist()
        k_alt_list = torch.where(better_second, c1, c2).index_select(0, active_rows).cpu().tolist()
        p_feas_list = (chosen_parents.values.violation <= 0).cpu().tolist()
        p_norm = (chosen_parents.values.objectives - self.last_f_min[None, :]).clamp_min(0.0) / self.last_scale[None, :]
        p_q_mean_list = p_norm.mean(1).cpu().tolist()

        new_k: list[int] = []
        changed = 0
        log_tot = math.log(1.0 + max(1.0, self.total_var_updates))
        for sig, k0, k_alt in zip(sigs, k0_list, k_alt_list):
            k0_i = max(k_low, min(k_high, int(k0)))
            kalt_i = max(k_low, min(k_high, int(k_alt)))
            cand_ks = {
                max(k_low, min(k_high, k0_i - 1)),
                k0_i,
                max(k_low, min(k_high, k0_i + 1)),
                kalt_i,
            }
            best_k = k0_i
            best_u = -1e9
            for a_cand in sorted(cand_ks):
                q_hat, n_loc, n_pool = self._q_var_hat(sig, k0_i, a_cand, k_low, k_high)
                bonus = self.ucb_var * math.sqrt(log_tot / (1.0 + n_loc + 0.25 * n_pool))
                u_val = q_hat + bonus + (0.015 if a_cand == k0_i else 0.0)
                if u_val > best_u:
                    best_u = u_val
                    best_k = a_cand
            if best_k != k0_i:
                changed += 1
            new_k.append(best_k)

        hint[active_rows] = torch.tensor(new_k, device=hint.device, dtype=hint.dtype)
        if changed:
            state.count("cd_bandit_dim_transitions", changed)
        self._pending_var_ctx = {
            "active_rows": active_rows,
            "sigs": sigs,
            "k0_list": [max(k_low, min(k_high, int(k))) for k in k0_list],
            "a_req_list": new_k,
            "p_feas_list": p_feas_list,
            "p_q_mean_list": p_q_mean_list,
        }
        return hint.clamp(k_low, k_high)

    def record_variation_feedback(self, children, bounds, state, *, since: int) -> None:
        """Update request values from returned offspring and tag relabeling and evaluation reuse."""
        ctx = self._pending_var_ctx
        self._pending_var_ctx = None
        if ctx is None or self.last_f_min is None or self.last_scale is None:
            return
        active_rows = ctx["active_rows"]
        if not len(active_rows) or len(children) <= int(active_rows.max().item()):
            return
        k_low, k_high = int(bounds.lower), int(bounds.upper)
        self.last_bounds = (k_low, k_high)
        sub = children.take(active_rows)
        state.count("cd_ql_requests", len(sub))
        state.count("cd_ql_prior_evaluation_outcomes", ((sub.ids >= 0) & (sub.ids < since)).sum())
        state.count("cd_ql_current_call_outcomes", (sub.ids >= since).sum())
        state.count("cd_ql_unscored_outcomes", (sub.ids < 0).sum())
        c_feas_t = (sub.ids >= 0) & (sub.values.violation <= 0)
        c_feas_list = c_feas_t.cpu().tolist()
        c_counts_list = sub.routes.counts.cpu().tolist()

        feas_local = c_feas_t.nonzero().flatten()
        next_sigs_map: dict[int, tuple[int, int, int]] = {}
        c_q_gap_map: dict[int, float] = {}
        c_q_mean_map: dict[int, float] = {}
        if len(feas_local):
            feas_sub = sub.take(feas_local)
            shapes_next = _polyline_samples(
                feas_sub.routes, state.problem.start, state.problem.end,
                self.SHAPE_SAMPLES, state.config.gpu_memory_budget_mib,
            )
            sigs_next = self._signatures(shapes_next, state)
            norm_next = (feas_sub.values.objectives - self.last_f_min[None, :]).clamp_min(0.0) / self.last_scale[None, :]
            gaps_next = norm_next.amax(1).cpu().tolist()
            means_next = norm_next.mean(1).cpu().tolist()
            for idx_loc, sig_n, g_n, m_n in zip(feas_local.cpu().tolist(), sigs_next, gaps_next, means_next):
                next_sigs_map[idx_loc] = sig_n
                c_q_gap_map[idx_loc] = float(g_n)
                c_q_mean_map[idx_loc] = float(m_n)

        transitions_learned = 0
        relabels = discounted_requests = offpolicy_shortens = 0
        for row_i, (sig, k0, a_req, p_ok, p_qm) in enumerate(
            zip(ctx["sigs"], ctx["k0_list"], ctx["a_req_list"], ctx["p_feas_list"], ctx["p_q_mean_list"])
        ):
            if not c_feas_list[row_i]:
                self._td_update(self.q_var, (sig, k0, a_req), 0.0)
                self._td_update(self.q_pool, (k0, a_req), 0.0)
                self.replay_buffer.append((sig, k0, a_req, 0.0, sig, k0, False))
                self.total_var_updates += 1.0
                transitions_learned += 1
                continue

            sig_next = next_sigs_map[row_i]
            k_next = int(c_counts_list[row_i])
            q_gap_next = c_q_gap_map[row_i]
            q_mean_next = c_q_mean_map[row_i]
            dq_imp = min(0.40, max(0.0, float(p_qm) - q_mean_next)) if p_ok else 0.25
            r_real = min(
                1.20,
                0.75 * max(0.0, 1.0 - q_gap_next)
                + 0.80 * dq_imp
                + 1.5 * self._parsimony(max(k_low, min(k_high, k_next)), k_low, k_high),
            )
            v_next = self.coupled_value(sig_next, k_next, k_low, k_high)

            if k_next == a_req:
                target = self._td_target(r_real, v_next, True)
                self._td_update(self.q_var, (sig, k0, a_req), target)
                self._td_update(self.q_pool, (k0, a_req), target)
                self.replay_buffer.append((sig, k0, a_req, r_real, sig_next, k_next, True))
                self.total_var_updates += 1.0
                transitions_learned += 1
            else:
                if k_low <= k_next <= k_high:
                    relabels += 1
                    target_real = self._td_target(r_real, v_next, True)
                    self._td_update(self.q_var, (sig, k0, k_next), target_real)
                    self._td_update(self.q_pool, (k0, k_next), target_real)
                    self.replay_buffer.append((sig, k0, k_next, r_real, sig_next, k_next, True))
                    self.total_var_updates += 1.0
                    transitions_learned += 1
                    if k_next < k0:
                        offpolicy_shortens += 1
                if a_req != k0:
                    discounted_requests += 1
                    r_miss = 0.15 * r_real
                    target_miss = self._td_target(r_miss, v_next, True)
                    self._td_update(self.q_var, (sig, k0, a_req), target_miss)
                    self._td_update(self.q_pool, (k0, a_req), target_miss)
                    self.replay_buffer.append((sig, k0, a_req, r_miss, sig_next, k_next, True))
                    self.total_var_updates += 1.0
                    transitions_learned += 1

        if transitions_learned:
            state.count("cd_ql_transitions", transitions_learned)
        state.count("cd_ql_relabeled_actions", relabels)
        state.count("cd_ql_discounted_requests", discounted_requests)
        if offpolicy_shortens:
            state.count("cd_ql_offpolicy_shortens", offpolicy_shortens)
        state.diagnostics["cd_bandit_dim_arms"] = len(self.q_var)

    def select_elites_and_quotas(
        self, population, rank: torch.Tensor, crowding: torch.Tensor, state, limit_evals: int, shape_samples: int = 16
    ):
        """Stage II: rank corridor representatives via coupled Q_vns + gamma * V(s) and allocate VNS quotas."""
        device = population.ids.device
        core = state.config.pilot.core
        front0 = ((population.values.violation <= 0) & (rank == 0)).nonzero().flatten()
        if not len(front0):
            empty_l = torch.empty(0, device=device, dtype=torch.long)
            empty_b = torch.empty(0, device=device, dtype=torch.bool)
            return empty_l, empty_b, empty_l, {}

        f_min, scale = CorridorDimensionLookahead._ideal_and_scale(population.values.objectives, front0, state.problem)
        self.last_f_min, self.last_scale = f_min, scale
        feas = (population.values.violation <= 0).nonzero().flatten()
        obj_feas = population.values.objectives.index_select(0, feas)
        norm_feas = (obj_feas - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        q_gap_feas = norm_feas.amax(1)
        q_mean_feas = norm_feas.mean(1)
        rank_feas = rank.index_select(0, feas)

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
        route_keys = [CorridorDimensionLookahead._route_bytes(xy_cpu, counts_cpu, i) for i in range(n_pool)]
        ref_counts = [self.route_refinements.get(k, 0) for k in route_keys]

        shapes = _polyline_samples(
            pool_routes, state.problem.start, state.problem.end,
            self.SHAPE_SAMPLES, state.config.gpu_memory_budget_mib,
        )
        sigs = self._signatures(shapes, state)
        close_rows = corridor_close_rows(shapes, self._separation(state), state.config.gpu_memory_budget_mib)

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

        k_low, k_high = self.last_bounds
        if k_high < k_low:
            k_low, k_high = int(counts_cpu.min(initial=0)), int(counts_cpu.max(initial=0))
        log_tot = math.log(1.0 + max(1.0, self.total_vns_updates))
        corridor_records = []
        for members in clusters:
            rep = min(members, key=lambda i: (ref_counts[i], pool_rank[i], pool_q_mean[i], -pool_crowd[i]))
            sig = sigs[rep]
            k_rep = int(counts_cpu[rep])
            q_vns_est, n_s = self._q_vns_hat(sig, k_rep)
            c_entry = self.q_vns_corridor.get(sig)
            n_c = c_entry[0] if c_entry is not None else 0.0
            v_cont = self.coupled_value(sig, k_rep, k_low, k_high)
            q_backed = (1.0 - self.gamma_ql) * q_vns_est + self.gamma_ql * v_cont
            ucb_explore = self.ucb_vns * math.sqrt(log_tot / (1.0 + n_s + 0.5 * n_c))
            q_g = pool_q_gap[rep]
            phi_tau = math.exp(-0.5 * ((q_g - 0.20) / 0.10) ** 2)
            ucb_score = (
                q_backed
                + ucb_explore
                + 0.30 * phi_tau
                + 0.20 * pool_slack[rep]
                - 0.60 * float(ref_counts[rep])
                - 0.12 * float(pool_rank[rep])
            )
            corridor_records.append({
                "rep": rep,
                "sig": sig,
                "k": k_rep,
                "rank": pool_rank[rep],
                "ucb": ucb_score,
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
            q_est_i, _ = self._q_vns_hat(sigs[i], int(counts_cpu[i]))
            chosen_ucb[i] = q_est_i - 0.60 * float(ref_counts[i])

        limit = min(len(chosen_local), max_elites)
        chosen_local = chosen_local[:limit]
        chosen_t = torch.tensor(chosen_local, device=device, dtype=torch.long)
        priority = pool_idx.index_select(0, chosen_t)
        exhaustive = torch.ones(limit, device=device, dtype=torch.bool)

        ucb_vals = torch.tensor([chosen_ucb[i] for i in chosen_local], device=device, dtype=torch.float64)
        u_min, u_max = float(ucb_vals.min().item()), float(ucb_vals.max().item())
        if u_max > u_min + 1e-8 and limit_evals >= 2 * limit:
            norm_u = (ucb_vals - u_min) / (u_max - u_min)
            low, high = self.profile.weight_low, self.profile.weight_high
            weights = (low + (high - low) * norm_u).clamp(low, high)
            raw_quota = (weights / weights.sum()) * float(limit_evals)
            quota = torch.floor(raw_quota).long().clamp_min(1)
            rem = int(limit_evals - int(quota.sum().item()))
            if rem > 0:
                frac_order = torch.argsort(raw_quota - quota.double(), descending=True, stable=True)
                quota[frac_order[:rem]] += 1
            elif rem < 0:
                trim_order = torch.argsort(quota, descending=True, stable=True)
                for idx_t in trim_order[: -rem]:
                    if quota[idx_t] > 1:
                        quota[idx_t] -= 1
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
        state.diagnostics["cd_bandit_corridor_arms"] = len(self.q_vns)
        return priority, exhaustive, quota, meta

    def _run_experience_replay(self, k_low: int, k_high: int, state) -> None:
        if self.replay_sweeps <= 0 or self.gamma_ql <= 0.0 or not self.replay_buffer:
            return
        unique_next = {(c_to, k_to) for (_, _, _, _, c_to, k_to, is_feas) in self.replay_buffer if is_feas}
        for _ in range(self.replay_sweeps):
            v_snap = {
                (c_to, k_to): self.coupled_value(c_to, k_to, k_low, k_high)
                for (c_to, k_to) in unique_next
            }
            for c_from, k_from, a_act, r_imm, c_to, k_to, is_feas in self.replay_buffer:
                target = self._td_target(r_imm, v_snap.get((c_to, k_to), 0.0) if is_feas else 0.0, is_feas)
                self._replay_update(self.q_var, (c_from, k_from, a_act), target, self.alpha_replay)
                self._replay_update(self.q_pool, (k_from, a_act), target, self.alpha_replay)
            state.count("cd_ql_replay_sweeps")

    def record_vns_feedback(self, current, candidate, accepted_mask: torch.Tensor, meta: dict, state) -> None:
        """Update Q_vns via model-free TD and run H-step experience replay over observed variation transitions."""
        if not meta or not len(current):
            return
        sigs = meta["sigs"]
        ks = meta.get("ks", [0] * len(sigs))
        route_keys = meta["route_keys"]
        q_gap_before = meta["q_gap_before"]
        q_mean_before = meta["q_mean_before"]
        f_min, scale = meta["f_min"], meta["scale"]
        k_low, k_high = self.last_bounds

        cand_norm = (candidate.values.objectives - f_min[None, :]).clamp_min(0.0) / scale[None, :]
        q_gap_after = cand_norm.amax(1).cpu().tolist()
        q_mean_after = cand_norm.mean(1).cpu().tolist()
        cand_feas = (candidate.values.violation <= 0) & accepted_mask
        acc_list = cand_feas.cpu().tolist()
        raw_acc_list = accepted_mask.cpu().tolist()
        cand_counts = candidate.routes.counts.cpu().tolist()

        acc_local = cand_feas.nonzero().flatten()
        post_sigs_map: dict[int, tuple[int, int, int]] = {}
        if len(acc_local):
            acc_sub = candidate.take(acc_local)
            shapes_post = _polyline_samples(
                acc_sub.routes, state.problem.start, state.problem.end,
                self.SHAPE_SAMPLES, state.config.gpu_memory_budget_mib,
            )
            sigs_post = self._signatures(shapes_post, state)
            for idx_loc, sig_p in zip(acc_local.cpu().tolist(), sigs_post):
                post_sigs_map[idx_loc] = sig_p

        for idx_i, (sig, k_val, r_key, ok_acc, raw_acc, qg_b, qm_b, qg_a, qm_a, k_post) in enumerate(
            zip(sigs, ks, route_keys, acc_list, raw_acc_list, q_gap_before, q_mean_before, q_gap_after, q_mean_after, cand_counts)
        ):
            if r_key:
                self.route_refinements[r_key] = self.route_refinements.get(r_key, 0) + (1 if raw_acc else 2)
            self.total_vns_updates += 1.0
            k_pre = int(k_val)
            if ok_acc:
                dq = max(0.0, float(qm_b) - float(qm_a))
                crossed_tau = 1.0 if (float(qg_b) > self.profile.qualified_gap >= float(qg_a)) else 0.0
                r_vns = min(1.25, 0.50 * max(0.0, 1.0 - float(qg_a)) + 2.50 * min(dq, 0.40) + 0.50 * crossed_tau)
                sig_post = post_sigs_map.get(idx_i, sig)
                v_post = self.coupled_value(sig_post, int(k_post), k_low, k_high)
                target = self._td_target(r_vns, v_post, True)
                state.count("cd_bandit_positive_rewards")
            else:
                r_stay = 0.35 * max(0.0, 1.0 - float(qg_b))
                v_stay = self.coupled_value(sig, k_pre, k_low, k_high)
                target = self._td_target(r_stay, v_stay, True)
            self._td_update(self.q_vns, (sig, k_pre), target)
            self._td_update(self.q_vns_corridor, sig, target)

        state.count("cd_bandit_updates")
        state.count("cd_ql_vns_feedback", len(current))
        state.diagnostics["cd_bandit_corridor_arms"] = len(self.q_vns)
        self._run_experience_replay(k_low, k_high, state)
