"""Lightweight spatial Conditional Flow Matching model for variable-count local tower chains."""

from __future__ import annotations

import hashlib
from io import BytesIO
import math
from pathlib import Path
import torch
import torch.nn as nn
import torch.nn.functional as F

FOV_HALF = 0.75
PATCH_SIZE = 128
SUB_FACTOR = 3
TOWER_COUNTS = (2, 3, 4, 5)

MAX_INTERIOR = max(TOWER_COUNTS)  # 5
MAX_TOKENS = MAX_INTERIOR + 2     # [anchor_A, t1..t5, anchor_B]
PRIOR_SIGMA_U = 0.08
PRIOR_SIGMA_V = 0.22


def _sinusoidal_time(t: torch.Tensor, dim: int = 64) -> torch.Tensor:
    half = dim // 2
    freqs = torch.exp(torch.arange(half, device=t.device, dtype=t.dtype) * (-math.log(10000.0) / max(1, half - 1)))
    args = t[:, None] * freqs[None, :] * 100.0
    return torch.cat((args.sin(), args.cos()), dim=-1)


class _ResBlock(nn.Module):
    def __init__(self, in_ch: int, out_ch: int, stride: int = 1):
        super().__init__()
        self.conv1 = nn.Conv2d(in_ch, out_ch, 3, stride=stride, padding=1, bias=False)
        self.norm1 = nn.GroupNorm(min(8, out_ch), out_ch)
        self.conv2 = nn.Conv2d(out_ch, out_ch, 3, stride=1, padding=1, bias=False)
        self.norm2 = nn.GroupNorm(min(8, out_ch), out_ch)
        self.skip = (
            nn.Identity()
            if (in_ch == out_ch and stride == 1)
            else nn.Sequential(nn.Conv2d(in_ch, out_ch, 1, stride=stride, bias=False), nn.GroupNorm(min(8, out_ch), out_ch))
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = F.silu(self.norm1(self.conv1(x)))
        h = self.norm2(self.conv2(h))
        return F.silu(h + self.skip(x))


class MapEncoder(nn.Module):
    """Encodes [B, C, 128, 128] canonical patches into hi/lo spatial grids and a global vector."""

    def __init__(self, in_channels: int, feat_dim: int = 128):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(in_channels + 2, 48, 3, padding=1, bias=False),
            nn.GroupNorm(8, 48),
            nn.SiLU(),
        )
        self.stage1 = _ResBlock(48, 64, stride=2)         # -> [B, 64, 64, 64]
        self.stage2 = _ResBlock(64, feat_dim, stride=2)   # -> [B, D, 32, 32]
        self.stage3 = _ResBlock(feat_dim, feat_dim, stride=2)  # -> [B, D, 16, 16]
        self.stage4 = _ResBlock(feat_dim, feat_dim, stride=1)
        self.hi_proj = nn.Conv2d(64, feat_dim // 2, 1)
        self.lo_proj = nn.Conv2d(feat_dim, feat_dim, 1)
        self.glob_proj = nn.Linear(feat_dim * 2, feat_dim)

    def forward(self, patch: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        b, _, h, w = patch.shape
        lin = torch.linspace(-1.0 + 1.0 / w, 1.0 - 1.0 / w, w, device=patch.device, dtype=patch.dtype)
        vv, uu = torch.meshgrid(lin, lin, indexing="ij")
        coords = torch.stack((uu, vv), dim=0).unsqueeze(0).expand(b, -1, -1, -1)
        x = torch.cat((patch, coords), dim=1)
        h1 = self.stage1(self.stem(x))
        h2 = self.stage2(h1)
        h3 = self.stage4(self.stage3(h2))
        glob = torch.cat((h3.mean(dim=(-2, -1)), h3.amax(dim=(-2, -1))), dim=-1)
        return self.hi_proj(h1), self.lo_proj(h2), F.silu(self.glob_proj(glob))


class _AdaLNBlock(nn.Module):
    def __init__(self, dim: int, n_heads: int = 4):
        super().__init__()
        self.norm1 = nn.LayerNorm(dim, elementwise_affine=False)
        self.attn = nn.MultiheadAttention(dim, n_heads, batch_first=True)
        self.norm2 = nn.LayerNorm(dim, elementwise_affine=False)
        self.ffn = nn.Sequential(nn.Linear(dim, dim * 2), nn.SiLU(), nn.Linear(dim * 2, dim))
        self.mod = nn.Sequential(nn.SiLU(), nn.Linear(dim, dim * 6))
        nn.init.zeros_(self.mod[-1].weight)
        nn.init.zeros_(self.mod[-1].bias)

    def forward(self, x: torch.Tensor, c_emb: torch.Tensor, pad_mask: torch.Tensor) -> torch.Tensor:
        s1, sh1, g1, s2, sh2, g2 = self.mod(c_emb).unsqueeze(1).chunk(6, dim=-1)
        q = self.norm1(x) * (1.0 + s1) + sh1
        attn_out, _ = self.attn(q, q, q, key_padding_mask=pad_mask, need_weights=False)
        x = x + g1 * attn_out
        q2 = self.norm2(x) * (1.0 + s2) + sh2
        return x + g2 * self.ffn(q2)


class LocalRouteFlowModel(nn.Module):
    """Conditional velocity field v(x_t, t | map_patch, cond) over padded [B, 7, 2] chains."""

    def __init__(self, map_channels: int, cond_dim: int = 7, feat_dim: int = 128, n_layers: int = 4):
        super().__init__()
        self.encoder = MapEncoder(map_channels, feat_dim=feat_dim)
        self.time_mlp = nn.Sequential(nn.Linear(64, feat_dim), nn.SiLU(), nn.Linear(feat_dim, feat_dim))
        self.cond_mlp = nn.Sequential(nn.Linear(cond_dim, feat_dim), nn.SiLU(), nn.Linear(feat_dim, feat_dim))

        # Local spatial features sampled at tower node + left-span midpoint + right-span midpoint.
        # Per point: (feat_dim // 2) from f_hi + feat_dim from f_lo = 1.5 * feat_dim.
        sample_dim = 3 * (feat_dim // 2 + feat_dim)
        # Geometric token features: [u, v, du_prev, dv_prev, du_next, dv_next, frac_idx, is_anchor]
        geom_dim = 8
        self.token_in = nn.Sequential(
            nn.Linear(geom_dim + sample_dim + feat_dim, feat_dim),
            nn.SiLU(),
            nn.Linear(feat_dim, feat_dim),
        )
        self.blocks = nn.ModuleList([_AdaLNBlock(feat_dim, n_heads=4) for _ in range(n_layers)])
        self.out_norm = nn.LayerNorm(feat_dim)
        self.out_head = nn.Linear(feat_dim, 2)
        nn.init.zeros_(self.out_head.weight)
        nn.init.zeros_(self.out_head.bias)

    @staticmethod
    def _sample_grid(f_hi: torch.Tensor, f_lo: torch.Tensor, uv: torch.Tensor) -> torch.Tensor:
        # uv: [B, N_pts, 2] in canonical [-FOV_HALF, +FOV_HALF]. u -> col, v -> row.
        grid = (uv / FOV_HALF).clamp(-1.0, 1.0).unsqueeze(2)  # [B, N_pts, 1, 2]
        hi = F.grid_sample(f_hi, grid, mode="bilinear", padding_mode="border", align_corners=False).squeeze(-1)
        lo = F.grid_sample(f_lo, grid, mode="bilinear", padding_mode="border", align_corners=False).squeeze(-1)
        return torch.cat((hi.transpose(1, 2), lo.transpose(1, 2)), dim=-1)  # [B, N_pts, D_hi + D_lo]

    @staticmethod
    def build_chain_tensors(interior_xy: torch.Tensor, m: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Pack [B, MAX_INTERIOR, 2] into [B, MAX_TOKENS, 2] with fixed anchors (-0.5, 0) and (+0.5, 0)."""
        b = len(interior_xy)
        dev, dt = interior_xy.device, interior_xy.dtype
        tokens = torch.zeros((b, MAX_TOKENS, 2), device=dev, dtype=dt)
        valid = torch.zeros((b, MAX_TOKENS), device=dev, dtype=torch.bool)
        interior = torch.zeros((b, MAX_TOKENS), device=dev, dtype=torch.bool)
        tokens[:, 0, 0] = -0.5
        valid[:, 0] = True
        idx = torch.arange(MAX_INTERIOR, device=dev)[None, :]
        mask_m = idx < m[:, None]
        tokens[:, 1:1 + MAX_INTERIOR] = torch.where(mask_m[..., None], interior_xy, torch.zeros_like(interior_xy))
        valid[:, 1:1 + MAX_INTERIOR] = mask_m
        interior[:, 1:1 + MAX_INTERIOR] = mask_m
        rows = torch.arange(b, device=dev)
        end_pos = m + 1
        tokens[rows, end_pos, 0] = 0.5
        valid[rows, end_pos] = True
        return tokens, valid, interior

    @staticmethod
    def sample_prior(m: torch.Tensor, generator: torch.Generator | None = None) -> torch.Tensor:
        """Sample chord-aligned noisy interior coordinates [B, MAX_INTERIOR, 2]."""
        b = len(m)
        dev = m.device
        idx = torch.arange(1, MAX_INTERIOR + 1, device=dev, dtype=torch.float32)[None, :]
        u_base = -0.5 + idx / (m[:, None].float() + 1.0)
        base = torch.stack((u_base, torch.zeros_like(u_base)), dim=-1)
        eps = torch.randn(base.shape, device=dev, dtype=torch.float32, generator=generator)
        noise = torch.stack((eps[..., 0] * PRIOR_SIGMA_U, eps[..., 1] * PRIOR_SIGMA_V), dim=-1)
        mask = idx <= m[:, None]
        return torch.where(mask[..., None], base + noise, torch.zeros_like(base))

    def encode_map(self, patch: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        return self.encoder(patch)

    def predict_velocity(self, encoded: tuple[torch.Tensor, torch.Tensor, torch.Tensor],
                         interior_xy: torch.Tensor, m: torch.Tensor, t: torch.Tensor,
                         cond: torch.Tensor) -> torch.Tensor:
        f_hi, f_lo, f_glob = encoded
        tokens, valid, interior = self.build_chain_tensors(interior_xy, m)
        b = len(tokens)
        dev = tokens.device

        # Compute prev/next neighbor coordinates (clamped to endpoints at boundaries).
        pos = torch.arange(MAX_TOKENS, device=dev)[None, :]
        prev_idx = (pos - 1).clamp_min(0)
        next_idx = torch.minimum(pos + 1, m[:, None] + 1)
        prev_xy = tokens.gather(1, prev_idx[..., None].expand(-1, -1, 2))
        next_xy = tokens.gather(1, next_idx[..., None].expand(-1, -1, 2))
        mid_l = 0.5 * (prev_xy + tokens)
        mid_r = 0.5 * (tokens + next_xy)

        pts_all = torch.cat((tokens, mid_l, mid_r), dim=1)  # [B, 3*MAX_TOKENS, 2]
        sampled = self._sample_grid(f_hi, f_lo, pts_all)
        s_node, s_ml, s_mr = sampled.split(MAX_TOKENS, dim=1)

        frac_idx = (pos.float() / (m[:, None].float() + 1.0)).clamp(0.0, 1.0)
        is_anchor = (valid & ~interior).float()
        geom = torch.cat((tokens, tokens - prev_xy, next_xy - tokens, frac_idx[..., None], is_anchor[..., None]), dim=-1)
        glob_rep = f_glob.unsqueeze(1).expand(-1, MAX_TOKENS, -1)

        h = self.token_in(torch.cat((geom, s_node, s_ml, s_mr, glob_rep), dim=-1))
        c_emb = self.time_mlp(_sinusoidal_time(t)) + self.cond_mlp(cond)
        pad_mask = ~valid
        for blk in self.blocks:
            h = blk(h, c_emb, pad_mask)
        vel = self.out_head(self.out_norm(h))
        vel_int = vel[:, 1:1 + MAX_INTERIOR]
        mask_m = (torch.arange(MAX_INTERIOR, device=dev)[None, :] < m[:, None])[..., None]
        return torch.where(mask_m, vel_int, torch.zeros_like(vel_int))


MODEL_VERSION = "tetci-v3-full-rgb"
MODEL_SHA256 = "42425426a2182314db978236de49ace515dfb338c55aea22388a99ab2c8e1134"


def load_model(device):
    checkpoint = Path(__file__).with_name("fm_steer_v3.pt").read_bytes()
    if hashlib.sha256(checkpoint).hexdigest() != MODEL_SHA256:
        raise ValueError("FM-Steer checkpoint does not match the bundled TETCI v3 SHA-256")
    state = torch.load(BytesIO(checkpoint), map_location="cpu", weights_only=True)
    model = LocalRouteFlowModel(map_channels=8)
    model.load_state_dict(state["ema_state"])
    return model.requires_grad_(False).eval().to(device)
