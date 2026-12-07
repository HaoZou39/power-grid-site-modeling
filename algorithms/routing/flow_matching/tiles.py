"""Bounded CUDA cache of native-resolution FM textures."""

from collections import OrderedDict

import numpy as np
import torch
import torch.nn.functional as F

from modeling.routing.device_memory import require_workspace
from .scene import FlowScene, _patch_mean, _patch_min
from .zone_potential import ZonePotential


# A two-pixel halo supplies the bilinear neighbors at the tile boundary.
_TILE = 1024
_HALO = 2
_CORE = _TILE - 2 * _HALO
_PATCH_TILE_BYTES = 8 * _TILE**2 * 4
_FIELD_TILE_BYTES = 2 * _TILE**2 * 4
_WORKSPACE_BYTES = 512 * 1024**2
_MAX_PATCH_TILES = 8
_MAX_FIELD_TILES = 64
_PATCH_BATCH = 8
_POINT_CHANNELS = {"fields": slice(0, 2), "crossing": slice(1, 2), "dem": slice(3, 4)}


class TiledFlowScene(FlowScene):
    texture_storage = "tiled"

    def __init__(self, problem, rgb, device, gpu_memory_budget_mib):
        self.device = torch.device(device)
        self.height, self.width = problem.dem.shape
        self._validate_rgb(problem, rgb)
        self.problem = problem
        self.rgb = rgb
        self.zone_potential = ZonePotential.from_problem(problem)
        # Steering revisits small point batches at every ODE step. Keep those
        # two fields resident independently of the larger imagery patches.
        self.patch_tiles = OrderedDict()
        self.field_tiles = OrderedDict()
        self.patch_limit = _MAX_PATCH_TILES
        self.field_limit = _MAX_FIELD_TILES
        if self.device.type == "cuda":
            available = require_workspace(self.device, _PATCH_TILE_BYTES + _FIELD_TILE_BYTES + _WORKSPACE_BYTES,
                                          gpu_memory_budget_mib)
            room = available - _WORKSPACE_BYTES
            self.field_limit = min(_MAX_FIELD_TILES, max(1, (room - _PATCH_TILE_BYTES) // (2 * _FIELD_TILE_BYTES)))
            self.patch_limit = min(_MAX_PATCH_TILES, (room - self.field_limit * _FIELD_TILE_BYTES) // _PATCH_TILE_BYTES)
        self.columns = (self.width + _CORE - 1) // _CORE
        self._init_patch_grid()

    def _tile_origin(self, key):
        row, col = divmod(key, self.columns)
        return row * _CORE - _HALO, col * _CORE - _HALO

    @torch.no_grad()
    def _tile(self, key, *, fields):
        tiles, limit = (self.field_tiles, self.field_limit) if fields else (self.patch_tiles, self.patch_limit)
        if key in tiles:
            tiles.move_to_end(key)
            return tiles[key]
        if len(tiles) == limit:
            tiles.popitem(last=False)
        y, x = self._tile_origin(key)
        interior = 0 <= y <= self.height - _TILE and 0 <= x <= self.width - _TILE
        if interior:
            crop = np.s_[y:y + _TILE, x:x + _TILE]
        else:
            iy = np.arange(y, y + _TILE).clip(0, self.height - 1)
            ix = np.arange(x, x + _TILE).clip(0, self.width - 1)
            crop = np.ix_(iy, ix)

        def upload(array):
            return torch.as_tensor(np.array(array[crop], order="C", copy=True), device=self.device)

        problem = self.problem
        tile = torch.empty((1, 2 if fields else 8, _TILE, _TILE), dtype=torch.float32, device=self.device)
        distance = tile[0, 0 if fields else 4]
        if problem.blocked_distance is None:
            distance.fill_(9999.0)
        else:
            distance.copy_(upload(problem.blocked_distance))
        if fields:
            # Match the full-scene 7x7 pool: values outside the scene count as zero.
            y0, y1 = max(0, y - 3), min(self.height, y + _TILE + 3)
            x0, x1 = max(0, x - 3), min(self.width, x + _TILE + 3)
            crossing = torch.as_tensor(np.array(problem.crossing_mask[y0:y1, x0:x1], dtype=np.float32),
                                       device=self.device)[None, None]
            soft = (0.5 * crossing + 0.5 * F.avg_pool2d(crossing, 7, stride=1, padding=3))[0, 0]
            if interior:
                tile[0, 1] = soft[y - y0:y - y0 + _TILE, x - x0:x - x0 + _TILE]
            else:
                ty = torch.as_tensor(iy - y0, device=self.device)
                tx = torch.as_tensor(ix - x0, device=self.device)
                tile[0, 1] = soft[ty[:, None], tx[None, :]]
        else:
            rgb = upload(self.rgb).permute(2, 0, 1).float()
            tile[0, :3] = rgb / 255.0 - 0.5
            tile[0, 3] = upload(problem.dem)
            for channel, mask in enumerate((problem.tower_blocked, problem.crossing_mask, problem.road_control), 5):
                tile[0, channel] = upload(mask)
        tiles[key] = tile
        return tile

    def _pixels(self, grid):
        flat = grid.reshape(-1, 2)
        sizes = flat.new_tensor((self.width, self.height))
        # Match ATen's fused float32 conversion from normalized to pixel coordinates.
        pixel = torch.addcmul(flat.new_tensor(-1.0), flat + 1, sizes) * 0.5
        clipped = torch.minimum(pixel.clamp_min(0), sizes - 1)
        if pixel.requires_grad:
            inside = (pixel > 0) & (pixel < sizes - 1)
            return torch.where(inside, pixel, clipped.detach())
        return clipped

    def _groups(self, pixel):
        coords = (pixel.detach() / _CORE).floor().to(torch.int64)
        keys = coords[:, 1] * self.columns + coords[:, 0]
        ordered, order = torch.sort(keys)
        groups, counts = torch.unique_consecutive(ordered, return_counts=True)
        offset = 0
        for key, count in zip(groups.tolist(), counts.tolist()):
            y, x = self._tile_origin(key)
            yield key, order[offset:offset + count], pixel.new_tensor((x, y))
            offset += count

    @staticmethod
    def _indices(corner, origin):
        x, y = (corner - origin).long().unbind(-1)
        return y * _TILE + x

    @classmethod
    def _neighbors(cls, tile, corner, origin):
        index = cls._indices(corner, origin)
        texture = tile[0].flatten(1)
        return (texture[:, index], texture[:, index + 1],
                texture[:, index + _TILE], texture[:, index + _TILE + 1])

    def _point_values(self, feature, grid):
        # Gather four corner values in tiles, then backpropagate the full point
        # batch together. The gradients are for coordinates, not map textures.
        pixel = self._pixels(grid)
        corner = pixel.detach().floor()
        channels = _POINT_CHANNELS[feature]
        count = channels.stop - channels.start
        neighbors = grid.new_empty((4, count, len(pixel)))
        for key, indices, origin in self._groups(pixel):
            tile = self._tile(key, fields=feature != "dem")
            values = self._neighbors(tile[:, channels], corner[indices], origin)
            neighbors.index_copy_(2, indices, torch.stack(values))
        sampled = _bilinear(pixel, corner, *neighbors.unbind(0))
        return sampled.T.reshape(1, count, *grid.shape[1:3])

    def _patch_values(self, grid):
        pixel = self._pixels(grid)
        values = grid.new_empty((len(pixel), 8))
        for key, indices, origin in self._groups(pixel):
            tile = self._tile(key, fields=False)
            points = pixel[indices]
            corner = points.floor()
            continuous = _bilinear(points, corner, *self._neighbors(tile[:, :5], corner, origin))
            # Preserve round-to-even at categorical edges in global pixel space.
            nearest = self._indices(points.round(), origin)
            masks = tile[0, 5:8].flatten(1)[:, nearest].T
            values.index_copy_(0, indices, torch.cat((continuous, masks), dim=1))
        patches = values.reshape(*grid.shape[:3], 8).permute(0, 3, 1, 2).contiguous()
        return (_patch_mean(patches[:, :3]), _patch_mean(patches[:, 3:4]),
                _patch_mean(patches[:, 5:8]), _patch_min(patches[:, 4:5]))

    @torch.no_grad()
    def extract_patches(self, anchor_a, anchor_b, span_m, *, out_dtype=torch.float32):
        return torch.cat([
            super(TiledFlowScene, self).extract_patches(a, b, span_m, out_dtype=out_dtype)
            for a, b in zip(anchor_a.split(_PATCH_BATCH), anchor_b.split(_PATCH_BATCH))
        ])


def _bilinear(pixel, corner, nw, ne, sw, se):
    # Retain the global pixel fractions, including near scene edges.
    west, north = (corner + 1 - pixel).unbind(-1)
    east, south = (pixel - corner).unbind(-1)
    if pixel.requires_grad:
        return _PointInterpolation.apply(pixel, nw, ne, sw, se, west, north, east, south)
    return _interpolate(nw, ne, sw, se, west, north, east, south)


def _interpolate(nw, ne, sw, se, west, north, east, south):
    value = nw * (west * north)
    value = torch.addcmul(value, ne, east * north)
    value = torch.addcmul(value, sw, west * south)
    value = torch.addcmul(value, se, east * south)
    return value.T


class _PointInterpolation(torch.autograd.Function):
    """Accumulate the coordinate gradient in CUDA grid_sample order."""

    @staticmethod
    def forward(ctx, _pixel, nw, ne, sw, se, west, north, east, south):
        ctx.save_for_backward(nw, ne, sw, se, west, north, east, south)
        return _interpolate(nw, ne, sw, se, west, north, east, south)

    @staticmethod
    def backward(ctx, grad_output):
        nw, ne, sw, se, west, north, east, south = ctx.saved_tensors
        gx = torch.zeros_like(west)
        gy = torch.zeros_like(north)
        for nw_value, ne_value, sw_value, se_value, grad in zip(nw, ne, sw, se, grad_output.T):
            gx = torch.addcmul(gx, -nw_value * north, grad)
            gx = torch.addcmul(gx, ne_value * north, grad)
            gx = torch.addcmul(gx, -sw_value * south, grad)
            gx = torch.addcmul(gx, se_value * south, grad)
            gy = torch.addcmul(gy, -nw_value * west, grad)
            gy = torch.addcmul(gy, -ne_value * east, grad)
            gy = torch.addcmul(gy, sw_value * west, grad)
            gy = torch.addcmul(gy, se_value * east, grad)
        return torch.stack((gx, gy), dim=-1), None, None, None, None, None, None, None, None
