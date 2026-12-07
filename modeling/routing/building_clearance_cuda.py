"""A tower per Triton program. Query packed building rows without expanding pixels."""

import torch
import triton
import triton.language as tl
from triton.language.extra.cuda import libdevice

from .building_clearance import TILE_SLACK


@triton.jit
def _gaps(XY, COUNTS, WORDS, TILES, OUT, H: tl.constexpr, W: tl.constexpr, K,
          R: tl.constexpr, D: tl.constexpr, N: tl.constexpr, SLACK: tl.constexpr):
    i = tl.program_id(0)
    if COUNTS is not None:
        if i % K >= tl.load(COUNTS + i // K):
            tl.store(OUT + i, 0.)
            return
    x = tl.load(XY + 2 * i)
    y = tl.load(XY + 2 * i + 1)
    reach = tl.full((), R + D, tl.float64)
    if (x >= 0) & (x < W * 16) & (y >= 0) & (y < H):
        center = tl.load(TILES + (y.to(tl.int32) // 16) * W + x.to(tl.int32) // 16)
        if center - SLACK >= R + D:
            tl.store(OUT + i, 0.)
            return
        reach = tl.minimum(tl.full((), R + D, tl.float64), center + SLACK + 1)
    left = tl.minimum(W, tl.maximum(0., tl.floor((x - reach - 1) / 16))).to(tl.int32)
    right = tl.minimum(W, tl.maximum(0., tl.floor((x + reach) / 16) + 1)).to(tl.int32)
    top = tl.minimum(H, tl.maximum(0., tl.floor(y - reach) - 1)).to(tl.int32)
    bottom = tl.minimum(H, tl.maximum(0., tl.floor(y + reach) + 1)).to(tl.int32)
    width = tl.maximum(right - left, 1)
    size = (bottom - top) * (right - left)
    best = tl.full((N,), (R + D) * (R + D), tl.float64)
    for start in range(0, tl.cdiv(size, N)):
        lane = start * N + tl.arange(0, N)
        row = top + lane // width
        col = 16 * (left + lane % width)
        bits = tl.load(WORDS + row.to(tl.int64) * W + col // 16, lane < size, other=0)
        split = tl.minimum(16., tl.maximum(0., tl.floor(x) - col)).to(tl.int32)
        lower_mask = (1 << split) - 1
        lo = bits & lower_mask
        hi = bits & ~lower_mask
        # The nearest occupied closed cell on either side of the tower's column.
        end = col + 32 - libdevice.clz(lo)
        begin = col + 31 - libdevice.clz(hi & -hi)
        dx = tl.maximum(0., tl.minimum(tl.where(lo != 0, x - end, float("inf")),
                                       tl.where(hi != 0, begin - x, float("inf"))))
        dy = tl.maximum(0., tl.maximum(row - y, y - row - 1))
        best = tl.minimum(best, dx * dx + dy * dy)
    minimum = tl.min(best, 0)
    gap = tl.where(minimum >= (R + D) * (R + D), D, tl.minimum(D, tl.maximum(0., libdevice.sqrt_rn(minimum) - R)))
    tl.store(OUT + i, D - gap)


def water_hits(xy, words, tiles, radius, setback):
    deficits = xy.new_empty(len(xy))
    if len(xy):
        with torch.cuda.device(xy.device):
            _gaps[(len(xy),)](xy.contiguous(), None, words, tiles, deficits,
                *words.shape, 1, radius, setback, 128, TILE_SLACK, enable_fp_fusion=False)
    return deficits > 0


def route_deficits(xy, counts, words, tiles, radius, target):
    if xy.shape[1] == 0 or words is None:
        return xy.new_zeros(len(xy))
    deficits = xy.new_empty(xy.shape[:2])
    with torch.cuda.device(xy.device):
        _gaps[(deficits.numel(),)](xy.contiguous(), counts.contiguous(), words, tiles, deficits,
            *words.shape, xy.shape[1], radius, target, 128, TILE_SLACK, enable_fp_fusion=False)
    return deficits.amax(dim=1)
