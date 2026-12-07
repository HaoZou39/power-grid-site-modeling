"""Device textures for chord-aligned TETCI input patches and physical steering."""

import numpy as np
import torch
import torch.nn.functional as F

from modeling.routing.device_memory import require_workspace
from .model import FOV_HALF, PATCH_SIZE, SUB_FACTOR
from .zone_potential import ZonePotential


def _patch_mean(values):
    return F.avg_pool2d(values, kernel_size=SUB_FACTOR, stride=SUB_FACTOR)


def _patch_min(values):
    return -F.max_pool2d(-values, kernel_size=SUB_FACTOR, stride=SUB_FACTOR)


class FlowScene:
    texture_storage = "full"

    def __init__(self, problem, rgb, device, gpu_memory_budget_mib):
        self.device = device
        self.height, self.width = problem.dem.shape
        h, w = self.height, self.width

        self._validate_rgb(problem, rgb)
        require_workspace(device, h * w * 56, gpu_memory_budget_mib)
        self.zone_potential = ZonePotential.from_problem(problem)
        crs_t = torch.from_numpy(np.array(problem.crossing_mask, dtype=np.float32, copy=True)).to(device)
        if problem.blocked_distance is None:
            bdist = torch.full((h, w), 9999.0, device=device, dtype=torch.float32)
        else:
            bdist = torch.from_numpy(np.array(problem.blocked_distance, dtype=np.float32, copy=True)).to(device)
        crs_f = crs_t[None, None]
        cross_soft = (0.5 * crs_f + 0.5 * F.avg_pool2d(crs_f, kernel_size=7, stride=1, padding=3))[0, 0]
        self.field_f32 = torch.stack((bdist, cross_soft), dim=0).unsqueeze(0)

        # Store full-scene textures in float32 (~3.5 GB for 9874x9874) because float16 grid_sample
        # coordinates quantize to ~5 m on 10 km maps and shift 1 m obstacle/crossing edges.
        rgb_np = np.asarray(rgb)
        rgb_t = torch.empty((1, 3, h, w), device=device, dtype=torch.float32)
        chunk = 2048
        for y0 in range(0, h, chunk):
            y1 = min(h, y0 + chunk)
            sl = torch.from_numpy(np.array(rgb_np[y0:y1], copy=True)).permute(2, 0, 1).to(device=device, dtype=torch.float32)
            rgb_t[0, :, y0:y1, :] = sl / 255.0 - 0.5
        self.rgb_t = rgb_t

        self.dem_t = torch.from_numpy(np.array(problem.dem, dtype=np.float32, copy=True)).to(device)[None, None]

        blk_t = torch.from_numpy(np.array(problem.tower_blocked, dtype=np.float32, copy=True)).to(device)
        rod_t = torch.from_numpy(np.array(problem.road_control, dtype=np.float32, copy=True)).to(device)
        self.masks_t = torch.stack((blk_t, crs_t, rod_t), dim=0).unsqueeze(0)

        self._init_patch_grid()

    @staticmethod
    def _validate_rgb(problem, rgb):
        if rgb.shape != (*problem.dem.shape, 3) or rgb.dtype != np.uint8:
            raise ValueError("FM-Steer requires a matching 1 m uint8 RGB raster")

    def _init_patch_grid(self):
        device = self.device
        sub_n = PATCH_SIZE * SUB_FACTOR
        lin = torch.linspace(-FOV_HALF + FOV_HALF / sub_n, FOV_HALF - FOV_HALF / sub_n, sub_n,
                             device=device, dtype=torch.float32)
        self.vv, self.uu = torch.meshgrid(lin, lin, indexing="ij")

    def sample_world_points(self, world_xy: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        b, q, _ = world_xy.shape
        gx = 2.0 * world_xy[..., 0] / float(self.width) - 1.0
        gy = 2.0 * world_xy[..., 1] / float(self.height) - 1.0
        oob = F.relu(gx.abs() - 0.995).square() + F.relu(gy.abs() - 0.995).square()
        grid = torch.stack((gx, gy), dim=-1).view(1, -1, 1, 2)
        samp = self._point_values("fields", grid)
        vals = samp.squeeze(0).squeeze(-1).transpose(0, 1).view(b, q, 2)
        return vals[..., 0], vals[..., 1], oob

    @torch.no_grad()
    def sample_crossing_prob(self, pts_xy: torch.Tensor) -> torch.Tensor:
        """Sample smoothed crossing_mask at [N, 2] world points on GPU."""
        gx = 2.0 * pts_xy[:, 0].float() / float(self.width) - 1.0
        gy = 2.0 * pts_xy[:, 1].float() / float(self.height) - 1.0
        grid = torch.stack((gx, gy), dim=-1).view(1, -1, 1, 2)
        samp = self._point_values("crossing", grid)
        return samp.view(-1)

    @torch.no_grad()
    def extract_patches(self, anchor_a: torch.Tensor, anchor_b: torch.Tensor, span_m: float,
                        *, out_dtype: torch.dtype = torch.float32) -> torch.Tensor:
        """Extract [B, 8, 128, 128] canonical multimodal patches directly on GPU."""
        b = len(anchor_a)
        a_f = anchor_a.float()
        b_f = anchor_b.float()
        delta = b_f - a_f
        lengths = torch.linalg.vector_norm(delta, dim=-1, keepdim=True).clamp_min(1.0)
        u_hat = delta / lengths
        v_hat = torch.stack((-u_hat[:, 1], u_hat[:, 0]), dim=-1)
        center = 0.5 * (a_f + b_f)

        # Anchor DEM midpoints using exact pixel-center bilinear convention.
        ab_pts = torch.cat((a_f, b_f), dim=0)
        ab_grid = torch.stack((2.0 * ab_pts[:, 0] / float(self.width) - 1.0,
                               2.0 * ab_pts[:, 1] / float(self.height) - 1.0), dim=-1).view(1, -1, 1, 2)
        ab_dem = self._point_values("dem", ab_grid)
        ab_dem = ab_dem.view(2, b)
        dem_mid = 0.5 * (ab_dem[0] + ab_dem[1])[:, None, None, None]

        cx = center[:, 0:1, None]
        cy = center[:, 1:2, None]
        ll = lengths[:, 0:1, None]
        ux, uy = u_hat[:, 0:1, None], u_hat[:, 1:2, None]
        vx, vy = v_hat[:, 0:1, None], v_hat[:, 1:2, None]

        wx = cx + ll * (self.uu[None] * ux + self.vv[None] * vx)
        wy = cy + ll * (self.uu[None] * uy + self.vv[None] * vy)
        grid_f32 = torch.stack((2.0 * wx / float(self.width) - 1.0,
                                2.0 * wy / float(self.height) - 1.0), dim=-1)

        rgb_p, dem_raw, masks_p, clr_min = self._patch_values(grid_f32)
        dem_p = ((dem_raw - dem_mid) / 100.0).clamp(-3.0, 3.0)
        clr_p = (clr_min / float(span_m)).clamp(0.0, 2.0)

        out = torch.cat((rgb_p, dem_p, masks_p[:, 0:1], clr_p, masks_p[:, 1:2], masks_p[:, 2:3]), dim=1)
        return out.to(dtype=out_dtype)

    def _point_values(self, feature, grid):
        texture = {"fields": self.field_f32, "crossing": self.field_f32[:, 1:2], "dem": self.dem_t}[feature]
        return F.grid_sample(texture, grid, mode="bilinear", padding_mode="border", align_corners=False)

    def _patch_values(self, grid):
        def sample(texture, mode="bilinear"):
            return F.grid_sample(texture.expand(len(grid), -1, -1, -1), grid, mode=mode,
                                 padding_mode="border", align_corners=False)

        rgb = _patch_mean(sample(self.rgb_t))
        dem = _patch_mean(sample(self.dem_t))
        masks = _patch_mean(sample(self.masks_t, "nearest"))
        clearance = _patch_min(sample(self.field_f32[:, 0:1]))
        return rgb, dem, masks, clearance


def make_flow_scene(problem, rgb, device, gpu_memory_budget_mib):
    try:
        require_workspace(device, problem.dem.size * 56, gpu_memory_budget_mib)
    except MemoryError:
        from .tiles import TiledFlowScene

        return TiledFlowScene(problem, rgb, device, gpu_memory_budget_mib)
    return FlowScene(problem, rgb, device, gpu_memory_budget_mib)
