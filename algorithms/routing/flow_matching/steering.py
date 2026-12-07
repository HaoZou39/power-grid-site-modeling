"""Frozen midpoint flow integration with late physical steering."""

import torch
import torch.nn.functional as F

from .model import MAX_INTERIOR
from .scene import FlowScene


def canonical_to_world_torch(
    uv: torch.Tensor,
    anchor_a: torch.Tensor,
    anchor_b: torch.Tensor,
) -> torch.Tensor:
    """Differentiable [B, N, 2] canonical-to-world transform, for fixed anchors."""
    delta = anchor_b - anchor_a
    length = torch.linalg.vector_norm(delta, dim=-1, keepdim=True).clamp_min(1.0)
    u_hat = delta / length
    v_hat = torch.stack((-u_hat[:, 1], u_hat[:, 0]), dim=-1)
    center = 0.5 * (anchor_a + anchor_b)
    u = uv[..., 0:1]
    v = uv[..., 1:2]
    return center[:, None, :] + length[:, None, :] * (u * u_hat[:, None, :] + v * v_hat[:, None, :])


def _steering_step(
    scene: FlowScene,
    x_uv: torch.Tensor,
    v_guide: torch.Tensor,
    t_rem: float,
    m: torch.Tensor,
    anchor_a: torch.Tensor,
    anchor_b: torch.Tensor,
    span_m: torch.Tensor,
    *,
    margin_m: float = 4.0,
    max_step_m: float = 5.0,
    n_span_pts: int = 10,
) -> torch.Tensor:
    """One analytical 1-m physics gradient nudge on x_uv using test-time map features only (no GT)."""
    b = len(x_uv)
    dev = x_uv.device
    idx_int = torch.arange(MAX_INTERIOR, device=dev)[None, :]
    mask_int = idx_int < m[:, None]
    mask_int_f = mask_int.float()

    with torch.enable_grad():
        x_hat_var = (x_uv + t_rem * v_guide).detach().requires_grad_(True)
        towers_w = canonical_to_world_torch(x_hat_var, anchor_a, anchor_b)

        chain_w = torch.zeros((b, MAX_INTERIOR + 2, 2), device=dev, dtype=torch.float32)
        chain_w[:, 0] = anchor_a
        chain_w[:, 1:1 + MAX_INTERIOR] = torch.where(mask_int[..., None], towers_w, torch.zeros_like(towers_w))
        rows = torch.arange(b, device=dev)
        chain_w[rows, m + 1] = anchor_b

        p_start = chain_w[:, :-1]
        p_end = chain_w[:, 1:]
        seg_mask = (torch.arange(MAX_INTERIOR + 1, device=dev)[None, :] <= m[:, None]).float()
        seg_len_m = torch.linalg.vector_norm(p_end - p_start, dim=-1)

        alphas = torch.linspace(0.10, 0.90, n_span_pts, device=dev, dtype=torch.float32)[None, None, :, None]
        seg_pts = (p_start[:, :, None, :] + alphas * (p_end - p_start)[:, :, None, :]).reshape(b, (MAX_INTERIOR + 1) * n_span_pts, 2)
        all_pts = torch.cat((towers_w, seg_pts), dim=1)
        clr_all, crs_all, oob_all = scene.sample_world_points(all_pts)

        clr_t = clr_all[:, :MAX_INTERIOR]
        oob_t = oob_all[:, :MAX_INTERIOR]
        loss_clr = ((F.relu(margin_m - clr_t).square() + 25.0 * oob_t) * mask_int_f).sum()
        loss_span = (F.relu(seg_len_m - 0.98 * span_m[:, None]).square() * seg_mask).sum()
        crs_seg = crs_all[:, MAX_INTERIOR:].view(b, MAX_INTERIOR + 1, n_span_pts).mean(dim=-1)
        loss_crs = (seg_len_m * crs_seg * seg_mask).sum()

        # Prioritize hard feasibility (clearance + span) strongly; gentle crossing polish only.
        obj = 1.0 * loss_clr + 0.15 * loss_span + 0.025 * loss_crs
        if scene.zone_potential is not None:
            obj = obj + scene.zone_potential.linearized_loss(chain_w, m, margin_m)
        (grad_uv,) = torch.autograd.grad(obj, x_hat_var)

    # Chain rule: grad_uv = chord_len * R^T * grad_world; factor 0.45 yields exact Newton step on (margin - clr)^2.
    chord_len = torch.linalg.vector_norm(anchor_b - anchor_a, dim=-1).clamp_min(1.0)
    grad_m = grad_uv / chord_len[:, None, None]
    norm_m = torch.linalg.vector_norm(grad_m, dim=-1, keepdim=True)
    step_scale = 0.45 * torch.minimum(
        torch.ones_like(norm_m),
        max_step_m / (0.45 * norm_m.clamp_min(1e-8)),
    )
    delta_uv = (-grad_m * step_scale) / chord_len[:, None, None]
    delta_uv = torch.where(mask_int[..., None], delta_uv, torch.zeros_like(delta_uv))
    return (x_uv + delta_uv).detach()


def _integrate(model, scene, encoded, towers, m, cond, start, end, span, profile, first_step, zone_step):
    dt = 1.0 / profile.ode_steps
    for step in range(first_step, profile.ode_steps):
        t = towers.new_full((len(towers),), step * dt)
        velocity = model.predict_velocity(encoded, towers, m, t, cond)
        midpoint = towers + 0.5 * dt * velocity
        midpoint_time = towers.new_full((len(towers),), (step + 0.5) * dt)
        midpoint_velocity = model.predict_velocity(encoded, midpoint, m, midpoint_time, cond)
        towers = towers + dt * midpoint_velocity
        if step >= profile.steer_start_step:
            towers = _steering_step(scene, towers, midpoint_velocity, max(0.0, 1.0 - (step + 1) * dt),
                                    m, start, end, span, margin_m=4.0, max_step_m=zone_step or 4.0)
    for _ in range(profile.polish_steps):
        towers = _steering_step(scene, towers, torch.zeros_like(towers), 0.0, m, start, end, span,
                                margin_m=3.8, max_step_m=zone_step or 5.0)
    return towers


@torch.no_grad()
def sample_steered(model, scene, patch, counts, conditions, a, b, span_m, profile, generator,
                   *, parent_uv=None, zone_rows=None):
    samples = profile.num_samples
    encoded = tuple(item.repeat_interleave(samples, dim=0) for item in model.encode_map(patch))
    m, cond, start, end = (item.repeat_interleave(samples, dim=0) for item in (counts, conditions, a, b))
    span = start.new_full((len(start),), span_m)
    prior = model.sample_prior(m, generator=generator)
    if parent_uv is None:
        return _integrate(model, scene, encoded, prior, m, cond, start, end, span, profile, 0, None)

    # Split the existing samples between learning a fresh route and retaining the
    # parent's local corridor. Both branches share the original seeded prior draws.
    local = zone_rows.repeat_interleave(samples) & (torch.arange(len(m), device=m.device) % samples % 2 == 0)
    output = torch.empty_like(prior)
    for pick, from_parent in ((~local, False), (local, True)):
        if not bool(pick.any()):
            continue
        subset = tuple(item[pick] for item in encoded)
        x = prior[pick]
        first_step, zone_step = 0, None
        if from_parent:
            # The prior has a straight-chord mean. Keep only its stochastic
            # residual when perturbing a known parent in its final ODE interval.
            slot = torch.arange(1, MAX_INTERIOR + 1, device=m.device)[None, :]
            station = slot / (m[pick, None] + 1) - 0.5
            chord = torch.stack((station, torch.zeros_like(station)), dim=-1)
            noise = (x - chord) * (slot <= m[pick, None])[..., None]
            x = parent_uv.repeat_interleave(samples, dim=0)[pick] + noise / profile.ode_steps
            first_step = profile.ode_steps - 1
            zone_step = span_m / profile.ode_steps
        output[pick] = _integrate(model, scene, subset, x, m[pick], cond[pick], start[pick],
                                  end[pick], span[pick], profile, first_step, zone_step)
    return output
