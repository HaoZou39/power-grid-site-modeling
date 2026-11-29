"""Online contextual tower-count TD learner for PILOT tensor evolution."""

import math

import torch

from algorithms.common.tensor_nsga2 import nondominated_rank
from config.project_config import PilotContextualQLearningConfig
from modeling.routing.geometry import DISTANCE_TOL_M
from .cd_lookahead import CorridorDimensionLookahead


class ContextualDimensionQLearner:
    """GPU-vectorized 5-action contextual Ridge TD Q-learner with post-selection Pareto survival credit."""

    FEAT_DIM = 12
    NUM_ACTIONS = 5  # 0: keep k0, 1: shorten (k0-1), 2: step_up (k0+1), 3: adopt_alt (k1), 4: merge_down (k0-1)

    def __init__(self, profile: PilotContextualQLearningConfig, *, credit_requested_action=False):
        self.profile = profile
        self.credit_requested_action = credit_requested_action

        self.A: torch.Tensor | None = None
        self.b: torch.Tensor | None = None
        self._reg_eye: torch.Tensor | None = None
        self._prior_b: torch.Tensor | None = None

        self._pop_ids: torch.Tensor | None = None
        self._pop_rank: torch.Tensor | None = None
        self._max_rank: int = 1
        self._ready: bool = False
        self._pending_var_ctx: dict | None = None
        self._pending_children: dict | None = None
        self.total_updates: int = 0

    def _ensure_model(self, device: torch.device) -> None:
        if self.A is not None and self.A.device == device:
            return
        eye = torch.eye(self.FEAT_DIM, device=device, dtype=torch.float64)
        self._reg_eye = self.profile.ridge * eye
        self.A = self._reg_eye.unsqueeze(0).expand(self.NUM_ACTIONS, -1, -1).clone()
        prior_b = torch.zeros(self.FEAT_DIM, device=device, dtype=torch.float64)
        prior_b[0] = self.profile.ridge * self.profile.prior_value
        self._prior_b = prior_b
        self.b = prior_b.unsqueeze(0).expand(self.NUM_ACTIONS, -1).clone()

    def clear_pending(self) -> None:
        self._pending_var_ctx = None
        self._pending_children = None

    def merge_mask(self) -> torch.Tensor | None:
        return None if self._pending_var_ctx is None else self._pending_var_ctx.get("merge_mask")

    def prioritize_shorten(self, routes, points: torch.Tensor, state) -> tuple[torch.Tensor, torch.Tensor]:
        return CorridorDimensionLookahead.prioritize_shorten(routes, points, state)

    def observe_population(self, population, rank: torch.Tensor, state, bounds=None) -> None:
        self._ensure_model(population.ids.device)
        self._pop_ids = population.ids
        self._pop_rank = rank
        self._max_rank = max(1, int(rank.max().item())) if len(rank) else 1
        if bool(((population.values.violation <= 0) & (rank == 0)).any()):
            self._ready = True
        state.diagnostics["cd_bandit_dim_arms"] = self.NUM_ACTIONS

    @staticmethod
    def _polyline_geom_stats(
        routes, pts: torch.Tensor, state,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        device = routes.xy.device
        m, width = len(routes), routes.xy.shape[1]
        counts = routes.counts
        lengths = torch.linalg.vector_norm(pts[:, 1:] - pts[:, :-1], dim=-1)
        max_span = max(1.0, float(state.problem.constraints.max_span_m))
        min_span = 2.0 * float(state.problem.constraints.tower_radius_m)

        span_cols = torch.arange(lengths.shape[1], device=device)[None, :]
        valid_span = span_cols < (counts[:, None] + 1)
        span_max_ratio = (lengths / max_span).masked_fill(~valid_span, 0.0).amax(dim=1).clamp(0.0, 1.5)

        if width > 0:
            prev_pts, curr_pts, next_pts = pts[:, :-2], pts[:, 1:-1], pts[:, 2:]
            cols = torch.arange(width, device=device)[None, :]
            valid_int = cols < counts[:, None]
            valid_merge = (counts[:, None] > 1) & valid_int
            merged_len = torch.linalg.vector_norm(next_pts - prev_pts, dim=-1)
            # Single-tower deletion is legal only when the resulting span satisfies both [2r, max_span].
            valid_single_min = valid_merge & (merged_len >= min_span - DISTANCE_TOL_M)
            min_merge_ratio = (merged_len / max_span).masked_fill(~valid_single_min, 2.0).amin(dim=1).clamp(0.0, 2.0)
            has_single_shorten = (valid_single_min & (merged_len <= max_span + DISTANCE_TOL_M)).any(dim=1)

            u1 = curr_pts - prev_pts
            u2 = next_pts - curr_pts
            l1 = torch.linalg.vector_norm(u1, dim=-1)
            l2 = torch.linalg.vector_norm(u2, dim=-1)
            cos_t = ((u1 * u2).sum(-1) / (l1 * l2).clamp_min(1e-8)).clamp(-1.0, 1.0)
            angles = cos_t.acos().masked_fill(~valid_int, 0.0)
            max_defl = max(1e-3, math.radians(float(state.problem.constraints.max_turn_deg)))
            mean_turn_norm = (angles.sum(dim=1) / counts.clamp_min(1).double() / max_defl).clamp(0.0, 1.5)

            p0 = pts.new_tensor(state.problem.start.copy())
            p1 = pts.new_tensor(state.problem.end.copy())
            chord = p1 - p0
            base_len_t = float(torch.linalg.vector_norm(chord).clamp_min(1.0).item())
            u_chord = chord / base_len_t
            normal = torch.stack((-u_chord[1], u_chord[0]))
            lat = ((curr_pts - p0[None, None, :]) * normal[None, None, :]).sum(-1).abs()
            max_lat_ratio = (lat.masked_fill(~valid_int, 0.0).amax(dim=1) / base_len_t).clamp(0.0, 1.5)
        else:
            min_merge_ratio = torch.full((m,), 2.0, device=device, dtype=torch.float64)
            has_single_shorten = torch.zeros(m, device=device, dtype=torch.bool)
            mean_turn_norm = torch.zeros(m, device=device, dtype=torch.float64)
            max_lat_ratio = torch.zeros(m, device=device, dtype=torch.float64)

        return span_max_ratio, min_merge_ratio, mean_turn_norm, max_lat_ratio, has_single_shorten

    def _extract_features(
        self,
        chosen,
        k0: torch.Tensor,
        k_alt: torch.Tensor,
        bounds,
        state,
        *,
        pop_ids: torch.Tensor | None = None,
        pop_rank: torch.Tensor | None = None,
        max_rank: int | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        device = k0.device
        m = len(k0)
        k_low, k_high = int(bounds.lower), int(bounds.upper)
        k_span = float(max(1, k_high - k_low))
        pts = state.points(chosen.routes)  # [m, W+2, 2]
        span_max_ratio, min_merge_ratio, mean_turn_norm, max_lat_ratio, has_single_shorten = (
            self._polyline_geom_stats(chosen.routes, pts, state)
        )

        width = chosen.routes.xy.shape[1]
        if width >= 2:
            left, first, second, right = pts[:, :-3], pts[:, 1:-2], pts[:, 2:-1], pts[:, 3:]
            pair_cols = torch.arange(width - 1, device=device)[None, :]
            maximum = float(state.problem.constraints.max_span_m) + DISTANCE_TOL_M
            d_sl = torch.linalg.vector_norm(second - left, dim=-1)
            d_rf = torch.linalg.vector_norm(right - first, dim=-1)
            d_rl = torch.linalg.vector_norm(right - left, dim=-1)
            pair_elig = (
                (chosen.routes.counts[:, None] > pair_cols + 1)
                & (d_sl > maximum)
                & (d_rf > maximum)
                & (d_rl <= 2.0 * maximum)
            )
            has_merge_pair = pair_elig.any(dim=1)
            min_pair_merge_ratio = (
                (d_rl / max(2.0 * float(state.problem.constraints.max_span_m), 1.0))
                .masked_fill(~pair_elig, 2.0)
                .amin(dim=1)
                .clamp(0.0, 2.0)
            )
        else:
            has_merge_pair = torch.zeros(m, device=device, dtype=torch.bool)
            min_pair_merge_ratio = torch.full((m,), 2.0, device=device, dtype=torch.float64)

        base_len = max(1.0, float(math.hypot(state.problem.end[0] - state.problem.start[0],
                                             state.problem.end[1] - state.problem.start[1])))
        norm_k = (k0.double() - float(k_low)) / k_span
        delta_k_alt = (k_alt.double() - k0.double()).clamp(-4.0, 4.0) / 4.0
        cross_ratio = (chosen.values.objectives[:, 3] / base_len).clamp(0.0, 1.0)
        detour_ratio = (chosen.values.objectives[:, 1] / base_len - 1.0).clamp(0.0, 2.0)
        parent_feas = (chosen.values.violation <= 0).double()

        ref_ids = self._pop_ids if pop_ids is None else pop_ids
        ref_rank = self._pop_rank if pop_rank is None else pop_rank
        ref_max = self._max_rank if max_rank is None else max(1, int(max_rank))
        if ref_ids is not None and ref_rank is not None and len(ref_ids):
            eq = chosen.ids[:, None] == ref_ids[None, :]
            has_match = eq.any(dim=1)
            match_idx = eq.long().argmax(dim=1)
            raw_rank = torch.where(has_match, ref_rank[match_idx].double(), float(ref_max))
            parent_rank_norm = (raw_rank / float(ref_max)).clamp(0.0, 1.0)
        else:
            parent_rank_norm = torch.ones(m, device=device, dtype=torch.float64)

        phi = torch.stack((
            torch.ones(m, device=device, dtype=torch.float64),
            norm_k,
            delta_k_alt,
            span_max_ratio,
            min_merge_ratio,
            min_pair_merge_ratio,
            mean_turn_norm,
            cross_ratio,
            detour_ratio,
            parent_feas,
            parent_rank_norm,
            max_lat_ratio,
        ), dim=1)
        return phi, has_merge_pair, has_single_shorten

    def select_target_counts(
        self, first, second, default_hint: torch.Tensor, bounds, state, *, forced_target_index: int | None = None
    ) -> torch.Tensor:
        self.clear_pending()
        n = len(default_hint)
        k_low, k_high = int(bounds.lower), int(bounds.upper)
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

        if not self._ready:
            return hint.clamp(k_low, k_high)

        active = torch.ones(n, device=hint.device, dtype=torch.bool)
        if forced_target_index is not None and 0 <= int(forced_target_index) < n:
            active[int(forced_target_index)] = False
        active_rows = active.nonzero().flatten()
        if not len(active_rows):
            return hint.clamp(k_low, k_high)

        self._ensure_model(hint.device)
        since = len(state.budget.records)
        c1, c2 = first.routes.counts, second.routes.counts
        better_second = state.better(first, second)
        chosen = second.where(better_second, first).take(active_rows)
        k0 = chosen.routes.counts.clamp(k_low, k_high)
        k_alt = torch.where(better_second, c1, c2).index_select(0, active_rows).clamp(k_low, k_high)

        phi, has_merge_pair, has_single_shorten = self._extract_features(chosen, k0, k_alt, bounds, state)  # [M, d]
        k_down = (k0 - 1).clamp(k_low, k_high)
        k_up = (k0 + 1).clamp(k_low, k_high)
        cand_k = torch.stack((k0, k_down, k_up, k_alt, k_down), dim=1)

        valid_act = torch.ones((len(active_rows), self.NUM_ACTIONS), device=hint.device, dtype=torch.bool)
        valid_act[:, 1] = k_down < k0
        valid_act[:, 2] = k_up > k0
        valid_act[:, 3] = (k_alt != k0) & (k_alt != k_down) & (k_alt != k_up)
        # Gate merge_down to cases where no legal single-tower deletion exists.
        valid_act[:, 4] = (k_down < k0) & (~has_single_shorten) & has_merge_pair

        if self.total_updates == 0:
            scores = torch.rand((len(active_rows), self.NUM_ACTIONS), device=hint.device,
                                generator=state.generator, dtype=torch.float64)
            best_act = scores.masked_fill(~valid_act, -torch.inf).argmax(dim=1)
        else:
            theta = torch.linalg.solve(self.A, self.b.unsqueeze(-1)).squeeze(-1)  # [5, d]
            mean = torch.einsum("ad,md->ma", theta, phi)
            a_inv_phi = torch.linalg.solve(self.A, phi.T.unsqueeze(0).expand(self.NUM_ACTIONS, -1, -1))
            var = (phi.T.unsqueeze(0) * a_inv_phi).sum(dim=1).clamp_min(0.0).T
            tie = 1e-6 * torch.rand((len(active_rows), self.NUM_ACTIONS), device=hint.device,
                                    generator=state.generator, dtype=torch.float64)
            ucb = (mean + self.profile.exploration * var.sqrt() + tie).masked_fill(~valid_act, -torch.inf)
            best_act = ucb.argmax(dim=1)

        k_req = cand_k.gather(1, best_act[:, None]).squeeze(1).to(hint.dtype)
        changed = int((k_req != k0.to(hint.dtype)).sum().item())
        hint[active_rows] = k_req
        if changed:
            state.count("cd_bandit_dim_transitions", changed)

        merge_mask = torch.zeros(n, device=hint.device, dtype=torch.bool)
        wants_merge = best_act == 4
        merge_mask[active_rows] = wants_merge
        if bool(wants_merge.any()):
            state.count("cd_ctx_merge_requests", int(wants_merge.sum().item()))

        self._pending_var_ctx = {
            "since": since,
            "active_rows": active_rows,
            "phi": phi,
            "k0": k0,
            "k_alt": k_alt,
            "a_req": best_act,
            "k_req": k_req,
            "parent_obj": chosen.values.objectives,
            "parent_viol": chosen.values.violation,
            "merge_mask": merge_mask,
        }
        return hint.clamp(k_low, k_high)

    def record_variation_feedback(self, children, bounds, state, *, merged_mask: torch.Tensor | None = None) -> None:
        ctx = self._pending_var_ctx
        if ctx is None:
            return
        active_rows = ctx["active_rows"]
        if len(active_rows) and len(children) > int(active_rows.max().item()):
            sub = children.take(active_rows)
            merged = (
                torch.zeros(len(active_rows), device=sub.ids.device, dtype=torch.bool)
                if merged_mask is None
                else merged_mask.index_select(0, active_rows).bool()
            )
            self._pending_children = {
                "pop": sub,
                "merged": merged,
            }
        else:
            self._pending_var_ctx = None
            self._pending_children = None

    def record_selection_feedback(self, next_population, bounds, state) -> None:
        """Update 5-action dim/merge Ridge TD Q-learner post-selection."""
        ctx = self._pending_var_ctx
        child = self._pending_children
        self.clear_pending()
        if ctx is None or child is None:
            return

        self._ensure_model(next_population.ids.device)
        tol = float(state.core.dominance_tolerance)
        next_feas_mask = next_population.values.violation <= 0
        has_next_feas = bool(next_feas_mask.any())
        if has_next_feas:
            next_feas_obj = next_population.values.objectives[next_feas_mask]
            ext_vals = next_feas_obj.amin(dim=0)
        else:
            next_feas_obj = None
            ext_vals = None

        k_low, k_high = int(bounds.lower), int(bounds.upper)
        c_pop = child["pop"]
        c_ids = c_pop.ids
        c_counts = c_pop.routes.counts
        c_obj = c_pop.values.objectives
        c_viol = c_pop.values.violation
        child_from_merge = child["merged"]
        since = int(ctx["since"])

        valid_update = (c_ids >= since) & (c_counts >= k_low) & (c_counts <= k_high)
        if not bool(valid_update.any()):
            return
        c_feas = valid_update & (c_viol <= 0)
        survived = c_feas & (c_ids[:, None] == next_population.ids[None, :]).any(dim=1)
        if has_next_feas:
            dom_by_next = (
                (next_feas_obj[None, :, :] <= c_obj[:, None, :] + tol).all(dim=-1)
                & (next_feas_obj[None, :, :] < c_obj[:, None, :] - tol).any(dim=-1)
            ).any(dim=1)
            is_front0 = survived & (~dom_by_next)
            is_extreme = survived & (c_obj <= ext_vals[None, :] + 1e-9).any(dim=1)
        else:
            is_front0 = torch.zeros_like(survived)
            is_extreme = torch.zeros_like(survived)

        p_obj = ctx["parent_obj"]
        p_ok = ctx["parent_viol"] <= 0
        dom_parent = (c_obj <= p_obj + tol).all(dim=-1) & (c_obj < p_obj - tol).any(dim=-1)
        better_than_p = c_feas & torch.where(p_ok, dom_parent, torch.ones_like(c_feas))

        reward = torch.zeros(len(c_ids), device=c_ids.device, dtype=torch.float64)
        eliminated = c_feas & (~survived)
        reward = torch.where(eliminated, torch.where(better_than_p, 0.10, 0.05), reward)
        surv_reward = (
            0.40
            + 0.30 * is_front0.double()
            + 0.20 * better_than_p.double()
            + 0.10 * is_extreme.double()
        )
        reward = torch.where(survived, surv_reward, reward)

        boot_mask = survived
        v_next = torch.zeros(len(c_ids), device=c_ids.device, dtype=torch.float64)
        boot_active = valid_update & boot_mask
        n_boot = int(boot_active.sum().item())
        if self.profile.discount > 0.0 and n_boot:
            theta_boot = torch.linalg.solve(self.A, self.b.unsqueeze(-1)).squeeze(-1)
            tile = max(1, state.geometry.geometry.workspace_bytes // 8)
            next_rank = nondominated_rank(
                next_population.values.objectives, next_population.values.violation, tile_pairs=tile,
            )
            max_next_rank = max(1, int(next_rank.max().item())) if len(next_rank) else 1
            boot_idx = boot_active.nonzero().flatten()
            boot_pop = c_pop.take(boot_idx)
            boot_k = c_counts.index_select(0, boot_idx).clamp(k_low, k_high)
            phi_next, has_mp_next, has_ss_next = self._extract_features(
                boot_pop, boot_k, boot_k, bounds, state,
                pop_ids=next_population.ids, pop_rank=next_rank, max_rank=max_next_rank,
            )
            k_down_next = (boot_k - 1).clamp(k_low, k_high)
            k_up_next = (boot_k + 1).clamp(k_low, k_high)
            valid_act_next = torch.ones((n_boot, self.NUM_ACTIONS), device=c_ids.device, dtype=torch.bool)
            valid_act_next[:, 1] = k_down_next < boot_k
            valid_act_next[:, 2] = k_up_next > boot_k
            valid_act_next[:, 3] = False  # mate k_alt is unknown prior to next pairing
            valid_act_next[:, 4] = (k_down_next < boot_k) & (~has_ss_next) & has_mp_next
            q_next = torch.einsum("ad,md->ma", theta_boot, phi_next).clamp(0.0, 1.0)
            v_boot = q_next.masked_fill(~valid_act_next, -torch.inf).max(dim=1).values.clamp(0.0, 1.0)
            v_next[boot_idx] = v_boot

        target = (1.0 - self.profile.discount) * reward + self.profile.discount * boot_mask.double() * v_next

        k0 = ctx["k0"]
        k_alt = ctx["k_alt"]
        a_req = ctx["a_req"]
        k_req = ctx["k_req"].long()
        a_real = a_req
        if not self.credit_requested_action:
            a_real = a_req.clone()
            # Credit action 4 only when _merge_adjacent_towers actually produced k0-1;
            # single-tower/crossover reductions relabel off-policy to action 1, and failed merges pay 0.0 on action 4.
            realized_step_down = c_feas & (c_counts < k0)
            kept_merge = realized_step_down & (a_req == 4) & child_from_merge & (c_counts == k0 - 1)
            a_real = torch.where(realized_step_down & (~kept_merge), torch.ones_like(a_real), a_real)
            a_real = torch.where(kept_merge, torch.full_like(a_real, 4), a_real)
            a_real = torch.where(c_feas & (c_counts > k0), torch.full_like(a_real, 2), a_real)
            a_real = torch.where(c_feas & (c_counts == k0), torch.zeros_like(a_real), a_real)
            is_alt = c_feas & (c_counts == k_alt) & (k_alt != k0) & (c_counts != k0 - 1) & (c_counts != k0 + 1)
            a_real = torch.where(is_alt, torch.full_like(a_real, 3), a_real)
            merge_failed = (a_req == 4) & c_feas & (~child_from_merge) & (c_counts >= k0)
            a_real = torch.where(merge_failed, torch.full_like(a_real, 4), a_real)
            target = torch.where(merge_failed, torch.zeros_like(target), target)

        phi = ctx["phi"]
        for act in range(self.NUM_ACTIONS):
            mask_a = valid_update & (a_real == act)
            self.A[act] = self.profile.history_decay * self.A[act] + (1.0 - self.profile.history_decay) * self._reg_eye
            self.b[act] = self.profile.history_decay * self.b[act] + (1.0 - self.profile.history_decay) * self._prior_b
            if bool(mask_a.any()):
                x_a = phi[mask_a]
                y_a = target[mask_a]
                self.A[act] = self.A[act] + x_a.T @ x_a
                self.b[act] = self.b[act] + x_a.T @ y_a

        learned = int(valid_update.sum().item())
        offpolicy_shortens = int((valid_update & c_feas & (c_counts != k_req) & (c_counts < k0)).sum().item())
        survivors_count = int(survived.sum().item())
        merge_accepts = int((valid_update & c_feas & child_from_merge & (c_counts == k0 - 1)).sum().item())
        merge_failed_n = int(
            (valid_update & (a_req == 4) & ((~c_feas) | ((~child_from_merge) & (c_counts >= k0)))).sum().item()
        )
        self.total_updates += learned
        state.count("cd_bandit_updates")
        if learned:
            state.count("cd_ql_transitions", learned)
        if offpolicy_shortens:
            state.count("cd_ql_offpolicy_shortens", offpolicy_shortens)
        if survivors_count:
            state.count("cd_ctx_survivors", survivors_count)
        if merge_accepts:
            state.count("cd_ctx_merge_accepts", merge_accepts)
        if merge_failed_n:
            state.count("cd_ctx_merge_failed", merge_failed_n)
        if self.profile.discount > 0.0 and n_boot:
            state.count("cd_ctx_td_bootstraps", n_boot)
