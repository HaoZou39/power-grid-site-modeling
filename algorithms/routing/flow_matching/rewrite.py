"""A local rewrite adapter for the shared PILOT tensor driver and evaluation ledger."""

import math
import time

import numpy as np
import torch

from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from ..strict_seed import eligible
from ..pilot_reference.runtime import Candidate
from ..evaluation_budget import UNBOUNDED
from ..pilot_reference.tensor_population import TensorPopulation, ranked
from ..pilot_reference.tensor_runtime import TensorRunState
from .model import FOV_HALF, MAX_INTERIOR, TOWER_COUNTS, load_model
from .scene import make_flow_scene
from .steering import canonical_to_world_torch, sample_steered
from .zone_windows import ZoneWindowPool, anchor_key


class FlowRewriter:
    def __init__(self, profile, seed, rgb, *, conflicts_only=False):
        self.profile = profile
        self.conflicts_only = conflicts_only
        self.zone_pool = ZoneWindowPool()
        self.seed = seed + 919
        self.rng = np.random.default_rng(self.seed)
        self.rgb = rgb
        self.cache = None
        self.model = None
        self.stats = dict.fromkeys(("fm_rewrite_calls", "fm_targets_selected", "fm_rewrite_candidates",
                                     "fm_rewrite_allowed", "fm_rewrite_feasible", "fm_rewrite_parent_wins",
                                     "fm_rewrite_survivors", "fm_rewrite_ms", "fm_zone_conflict_routes",
                                     "fm_zone_targets_selected", "fm_zone_candidates", "fm_zone_qualified",
                                     "fm_zone_survivors", "fm_zone_partial_crop_targets"), 0)

    @staticmethod
    def _build_cond(m: int, stretch: float, span_m: float, chord_len: float) -> list[float]:
        c = [0.0] * 7
        c[TOWER_COUNTS.index(m)] = 1.0
        c[4] = float(stretch)
        c[5] = float(span_m / 500.0)
        c[6] = float(chord_len / 1000.0)
        return c

    def _window_geometry_valid(
        self, sub_pts: np.ndarray, m: int, span_m: float, *, zone=False
    ) -> tuple[bool, float, float, np.ndarray | None]:
        """Validate canonical crop bounds and compute bottleneck inefficiency score."""
        a, b = sub_pts[0], sub_pts[-1]
        delta = b - a
        chord_len = float(np.hypot(delta[0], delta[1]))
        if chord_len < 120.0:
            return False, 0.0, 0.0, None
        stretch = chord_len / ((m + 1) * span_m)
        if not (0.25 <= stretch <= 0.995):
            return False, 0.0, 0.0, None

        half_extent = FOV_HALF * math.sqrt(2.0) * chord_len + 4.0
        cx, cy = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
        if zone and (np.any(sub_pts < 0) or np.any(sub_pts > [self.rgb.shape[1], self.rgb.shape[0]])):
            return False, 0.0, 0.0, None
        if not zone and (cx - half_extent < 1.0 or cx + half_extent > self.rgb.shape[1] - 1.0
                or cy - half_extent < 1.0 or cy + half_extent > self.rgb.shape[0] - 1.0):
            return False, 0.0, 0.0, None

        u_hat = delta / chord_len
        v_hat = np.array([-u_hat[1], u_hat[0]], dtype=np.float64)
        rel = sub_pts[1:-1] - np.array([cx, cy], dtype=np.float64)
        uv = np.stack(((rel @ u_hat) / chord_len, (rel @ v_hat) / chord_len), axis=-1)
        if np.max(np.abs(uv)) > 0.70:
            return False, 0.0, 0.0, None

        seg = np.diff(sub_pts, axis=0)
        seg_len = np.hypot(seg[:, 0], seg[:, 1])
        path_len = float(seg_len.sum())
        detour = max(0.0, path_len / chord_len - 1.0)
        unit = seg / np.maximum(seg_len[:, None], 1e-8)
        dot = np.clip((unit[:-1] * unit[1:]).sum(axis=1), -1.0, 1.0)
        turns = float(np.arccos(dot).sum())
        score = 3.0 * detour + 0.15 * turns
        return True, stretch, score, uv.astype(np.float32)

    @torch.no_grad()
    def _select_windows(self, population: TensorPopulation, state: TensorRunState) -> list[dict]:
        """Select up to n_targets bottleneck sub-chains across near-feasible and Pareto/near-Pareto routes."""
        zones = self.zone_pool.select(state, self.profile, self.stats, self._window_geometry_valid, self.conflicts_only)
        self.stats["fm_zone_targets_selected"] += len(zones)
        for target in zones:
            half_extent = FOV_HALF * np.abs(target["b"] - target["a"]).sum()
            centre = .5 * (target["a"] + target["b"])
            partial = (centre - half_extent < 0).any() or (centre + half_extent > [self.rgb.shape[1], self.rgb.shape[0]]).any()
            self.stats["fm_zone_partial_crop_targets"] += int(partial)
        if self.conflicts_only or len(zones) >= self.profile.n_targets:
            return zones
        pts_all = state.points(population.routes).detach().cpu().numpy()
        counts = population.routes.counts.detach().cpu().numpy()
        viol = population.values.violation.detach().cpu().numpy()
        rank_t, _ = ranked(population, state.config, state.geometry.geometry.workspace_bytes)
        rank = rank_t.detach().cpu().numpy()
        span_m = float(state.problem.constraints.max_span_m)

        eligible = np.flatnonzero(counts >= 2)
        if not len(eligible):
            return zones

        selected_routes: list[tuple[int, bool, tuple[int, int] | None]] = []  # (route_idx, is_infeas, bad_span_range)
        infeas = eligible[viol[eligible] > 0.0]
        if len(infeas):
            infeas_sorted = infeas[np.argsort(viol[infeas])]
            pool_inf = infeas_sorted[:min(96, len(infeas_sorted))]
            max_turn_rad = math.radians(float(state.problem.constraints.max_turn_deg))
            # Only target infeasible routes whose non-admissible towers/overspans/turns fit inside <=5 interior towers.
            blk_map = np.asarray(state.problem.tower_blocked)
            mh, mw = blk_map.shape
            for r in pool_inf:
                cnt = int(counts[r])
                pts = pts_all[r, :cnt + 2]
                bad_towers = []
                for ti in range(1, cnt + 1):
                    px, py = float(pts[ti, 0]), float(pts[ti, 1])
                    ix, iy = int(np.clip(math.floor(px), 0, mw - 1)), int(np.clip(math.floor(py), 0, mh - 1))
                    if bool(blk_map[iy, ix]):
                        bad_towers.append(ti - 1)  # interior tower index 0..cnt-1
                seg_l = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
                for si in np.flatnonzero(seg_l > span_m):
                    if si > 0:
                        bad_towers.append(int(si - 1))
                    if si < cnt:
                        bad_towers.append(int(si))
                unit = np.diff(pts, axis=0) / np.maximum(seg_l[:, None], 1e-8)
                turns = np.arccos(np.clip((unit[:-1] * unit[1:]).sum(axis=1), -1.0, 1.0))
                for ti in np.flatnonzero(turns > max_turn_rad):
                    bad_towers.append(int(ti))
                if not bad_towers:
                    continue
                lo_t, hi_t = min(bad_towers), max(bad_towers)
                if hi_t - lo_t + 1 <= max(TOWER_COUNTS):
                    selected_routes.append((int(r), True, (lo_t, hi_t)))
                if len(selected_routes) >= 24:
                    break

        feas = eligible[viol[eligible] <= 0.0]
        rem_slots = max(0, self.profile.n_targets * 2 - len(selected_routes))
        if len(feas) and rem_slots > 0:
            r0 = feas[rank[feas] == 0]
            r_other = feas[rank[feas] > 0]
            n_r0 = min(len(r0), rem_slots // 2)
            n_ro = min(len(r_other), rem_slots - n_r0)
            if n_r0 < rem_slots // 2 and len(r_other) > n_ro:
                n_ro = min(len(r_other), rem_slots - n_r0)
            elif n_ro < rem_slots - n_r0 and len(r0) > n_r0:
                n_r0 = min(len(r0), rem_slots - n_ro)
            if n_r0 > 0:
                chosen0 = self.rng.choice(r0, size=n_r0, replace=False)
                selected_routes.extend((int(r), False, None) for r in chosen0)
            if n_ro > 0:
                chosen_o = self.rng.choice(r_other, size=n_ro, replace=False)
                selected_routes.extend((int(r), False, None) for r in chosen_o)

        if not selected_routes:
            return zones

        # Sample candidate windows and batch crossing-mask probe on GPU for bottleneck scoring.
        cand_list: list[dict] = []
        probe_pts: list[np.ndarray] = []
        probe_slices: list[tuple[int, int]] = []

        for r_idx, is_infeas, bad_span in selected_routes:
            cnt = int(counts[r_idx])
            pts = pts_all[r_idx, :cnt + 2]
            valid_ms = [m for m in TOWER_COUNTS if cnt >= m]
            if not valid_ms:
                continue
            best_local = None
            n_trials = 8 if cnt >= 6 else 5
            for _ in range(n_trials):
                if bad_span is not None:
                    lo_t, hi_t = bad_span
                    span_need = hi_t - lo_t + 1
                    ms_ok = [m for m in valid_ms if m >= span_need]
                    if not ms_ok:
                        continue
                    m = int(ms_ok[int(self.rng.integers(0, len(ms_ok)))])
                    s_min = max(0, hi_t - m + 1)
                    s_max = min(cnt - m, lo_t)
                    if s_min > s_max:
                        continue
                    start_i = s_min if s_min == s_max else int(self.rng.integers(s_min, s_max + 1))
                else:
                    m = int(valid_ms[int(self.rng.integers(0, len(valid_ms)))])
                    max_start = cnt - m
                    start_i = 0 if max_start == 0 else int(self.rng.integers(0, max_start + 1))
                sub = pts[start_i:start_i + m + 2]
                ok, stretch, geom_score, uv = self._window_geometry_valid(sub, m, span_m)
                if not ok or uv is None:
                    continue
                if is_infeas:
                    # Prefer sub-chains with overspans or dense towers when rescuing near-feasible routes.
                    seg_l = np.hypot(np.diff(sub[:, 0]), np.diff(sub[:, 1]))
                    overspan = float(np.maximum(0.0, seg_l - span_m).sum())
                    geom_score = geom_score + 0.05 * overspan + 1.0
                if best_local is None or geom_score > best_local["geom_score"]:
                    best_local = {
                        "route_idx": r_idx,
                        "start_i": start_i,
                        "m": m,
                        "a": sub[0].copy(),
                        "b": sub[-1].copy(),
                        "stretch": stretch,
                        "chord_len": float(np.linalg.norm(sub[-1] - sub[0])),
                        "geom_score": geom_score,
                        "sub": sub,
                    }
            if best_local is not None:
                # 5 interior sample points along each segment of the sub-chain to estimate crossing cost.
                sub = best_local["sub"]
                alphas = np.linspace(0.15, 0.85, 5)[:, None]
                seg_pts = (sub[:-1, None, :] * (1.0 - alphas)[None, :, :]
                           + sub[1:, None, :] * alphas[None, :, :]).reshape(-1, 2)
                s0 = sum(len(x) for x in probe_pts)
                probe_pts.append(seg_pts)
                probe_slices.append((s0, s0 + len(seg_pts)))
                cand_list.append(best_local)

        if not cand_list:
            return zones

        self._ensure_scene(state)
        all_probe = torch.from_numpy(np.vstack(probe_pts)).to(self.device, dtype=torch.float32)
        cross_probs = self.cache.sample_crossing_prob(all_probe).detach().cpu().numpy()
        for cand, (s0, s1) in zip(cand_list, probe_slices):
            cand["score"] = cand["geom_score"] + 2.0 * float(cross_probs[s0:s1].mean())

        cand_list.sort(key=lambda d: -d["score"])
        chosen = zones.copy()
        seen_anchors = {anchor_key(t) for t in zones}
        for cand in cand_list:
            key = anchor_key(cand)
            if key in seen_anchors:
                continue
            seen_anchors.add(key)
            chosen.append(cand)
            if len(chosen) >= self.profile.n_targets:
                break
        return chosen

    def _ensure_scene(self, state):
        if self.cache is None:
            self.cache = make_flow_scene(state.problem, self.rgb, state.device, state.config.gpu_memory_budget_mib)
            self.stats["fm_texture_storage"] = self.cache.texture_storage

    def _parents(self, targets, population, state):
        ids = population.ids.tolist() if any("route_idx" in t for t in targets) else ()
        parents = []
        for target in targets:
            index = target["zone_parent_id"] if "zone_parent_id" in target else ids[target["route_idx"]]
            route, ev = state.budget.records[index]
            parents.append(Candidate(route, ev, index))
        return state.from_candidates(parents)

    def _qualified_zones(self, state, clean, allowed, zone_rows):
        indices = (allowed & zone_rows).nonzero().flatten()
        if not len(indices):
            return
        checked = RouteEvaluator(state.problem)
        max_k = load_default_config().routing_result.max_tortuosity
        seen = set()
        valid = []
        for route in clean.take(indices).routes():
            key = route.towers.tobytes()
            accepted = (key not in seen and key not in state.host.candidates and
                        eligible(state.problem, route, checked.evaluate(route), max_k))
            valid.append(accepted)
            if accepted:
                seen.add(key)
        allowed[indices] = torch.as_tensor(valid, device=state.device)

    @torch.no_grad()
    def __call__(self, population, bounds, state, select):
        if not len(population) or not state.budget.remaining:
            return population
        started = time.perf_counter()
        self.device = state.device
        targets = self._select_windows(population, state)
        if not targets:
            self.stats["fm_rewrite_ms"] += (time.perf_counter() - started) * 1000
            return population

        self._ensure_scene(state)
        if self.model is None:
            self.model = load_model(self.device)
            self.gen = torch.Generator(device=self.device).manual_seed(self.seed)
        self.stats["fm_rewrite_calls"] += 1
        self.stats["fm_targets_selected"] += len(targets)
        k = len(targets)
        span_m = float(state.problem.constraints.max_span_m)
        a_t, b_t = (
            torch.as_tensor(np.stack([t[key] for t in targets]), device=self.device, dtype=torch.float32)
            for key in ("a", "b")
        )
        m_t = torch.tensor([t["m"] for t in targets], device=self.device, dtype=torch.long)
        cond = torch.tensor([self._build_cond(t["m"], t["stretch"], span_m, t["chord_len"]) for t in targets],
                            device=self.device, dtype=torch.float32)
        patches = self.cache.extract_patches(a_t, b_t, span_m)
        has_zones = any("zone_parent_id" in t for t in targets)
        guided = {}
        if has_zones:
            uv = np.zeros((k, MAX_INTERIOR, 2), dtype=np.float32)
            for i, t in enumerate(targets):
                if "zone_parent_id" in t:
                    uv[i, :t["m"]] = t["parent_uv"]
            zone_mask = torch.tensor(["zone_parent_id" in t for t in targets], device=self.device)
            guided = {"parent_uv": torch.as_tensor(uv, device=self.device), "zone_rows": zone_mask}
        steer_uv = sample_steered(self.model, self.cache, patches, m_t, cond, a_t, b_t, span_m,
                                  self.profile, self.gen, **guided)
        # Map [K, num_samples, 5, 2] -> [K*num_samples, 5, 2] world coords (float64) and project invalid towers.
        ns = self.profile.num_samples
        uv_flat = steer_uv.reshape(k * ns, MAX_INTERIOR, 2)
        a_rep = a_t.repeat_interleave(ns, dim=0)
        b_rep = b_t.repeat_interleave(ns, dim=0)
        m_rep = m_t.repeat_interleave(ns, dim=0)
        world_xy = canonical_to_world_torch(uv_flat, a_rep, b_rep).double()

        valid_m = torch.arange(MAX_INTERIOR, device=self.device)[None, :] < m_rep[:, None]
        pts_flat = world_xy[valid_m]
        rad_flat = state.geometry.radii(pts_flat)
        proj_rad = ((rad_flat / state.scale).round().clamp_min(state.core.projection_min_radius) * state.scale).clamp_min(self.profile.projection_radius_m)
        world_xy[valid_m] = state.geometry.project(pts_flat, proj_rad, prefer_clearance=state.core.smooth_clearance_bias)

        # Stitch replaced m-tower interior windows cleanly back into full population routes.
        if has_zones:
            source = self._parents(targets, population, state)
            route_idx_rep = torch.arange(k, device=self.device).repeat_interleave(ns)
            zone_rows = zone_mask.repeat_interleave(ns)
            self.stats["fm_zone_candidates"] += int(zone_rows.sum().item())
        else:
            source = population
            route_idx_rep = torch.tensor([t["route_idx"] for t in targets], device=self.device).repeat_interleave(ns)
        start_rep = torch.tensor([t["start_i"] for t in targets], device=self.device, dtype=torch.long).repeat_interleave(ns)

        cand_xy = source.routes.xy[route_idx_rep].clone()
        cand_counts = source.routes.counts[route_idx_rep].clone()
        rows_rep = torch.arange(k * ns, device=self.device, dtype=torch.long)
        col_off = torch.arange(MAX_INTERIOR, device=self.device, dtype=torch.long)
        r_flat = rows_rep[:, None].expand_as(valid_m)[valid_m]
        c_flat = (start_rep[:, None] + col_off[None, :])[valid_m]
        cand_xy[r_flat, c_flat] = world_xy[valid_m]

        clean = state.geometry.deduplicate(TowerBatch(cand_xy, cand_counts))
        in_bounds = (clean.counts >= bounds.lower) & (clean.counts <= bounds.upper)
        allowed = in_bounds & state.geometry.geometry.paths(clean)

        self.stats["fm_rewrite_candidates"] += len(clean)
        self.stats["fm_rewrite_allowed"] += int(allowed.sum().item())

        if has_zones:
            allowed &= ~zone_rows | (cand_counts == clean.counts)
            self._qualified_zones(state, clean, allowed, zone_rows)
        if not bool(allowed.any()):
            self.stats["fm_rewrite_ms"] += (time.perf_counter() - started) * 1000.0
            return population

        fm_window = state.budget.window("fm_rewrite", UNBOUNDED)
        scored = state.score(clean, fm_window, allowed=allowed, origin="fm_rewrite")
        valid = scored.ids >= 0
        if has_zones:
            valid &= ~zone_rows | (scored.values.violation <= 0)
            qualified_zone_ids = scored.ids[valid & zone_rows]
            self.stats["fm_zone_qualified"] += len(qualified_zone_ids)
        valid_idx = valid.nonzero().flatten()
        if not len(valid_idx):
            self.stats["fm_rewrite_ms"] += (time.perf_counter() - started) * 1000.0
            return population

        scored_v = scored.take(valid_idx)
        parents_v = source.take(route_idx_rep[valid_idx])
        self.stats["fm_rewrite_feasible"] += int((scored_v.values.violation <= 0).sum().item())
        self.stats["fm_rewrite_parent_wins"] += int(state.better(parents_v, scored_v).sum().item())

        next_pop = select(TensorPopulation.concatenate([population, scored_v]))
        if has_zones:
            self.stats["fm_zone_survivors"] += int(torch.isin(qualified_zone_ids, next_pop.ids).sum().item())
        survived = torch.isin(next_pop.ids, scored_v.ids)
        self.stats["fm_rewrite_survivors"] += int(survived.sum().item())
        self.stats["fm_rewrite_ms"] += (time.perf_counter() - started) * 1000.0
        return next_pop
