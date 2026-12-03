"""Bounded GPU segment tests. Only ambiguous routes return to the GEOS oracle."""

import torch
import triton
import triton.language as tl

from .line_crossings import BLOCK, ORIENTATION_ERROR, reference_crossings


@triton.jit
def _side(ax, ay, bx, by, px, py, ERROR: tl.constexpr):
    left, right = (bx - ax) * (py - ay), (by - ay) * (px - ax)
    det = left - right
    bound = ERROR * (tl.abs(left) + tl.abs(right)) + 2.2250738585072014e-308
    return (det > bound).to(tl.int32) - (det < -bound).to(tl.int32)


@triton.jit
def _counts(POINTS, NS, SEG, BOX, OUT, ROW, N, SIMPLE: tl.constexpr, B: tl.constexpr, ERROR: tl.constexpr):
    row = tl.program_id(0)
    points = POINTS + row * ROW
    count = tl.load(NS + row)
    total = 0
    inc_x, dec_x, inc_y, dec_y = True, True, True, True
    uncertain = False
    for span in range(count + 1):
        ax, ay = tl.load(points + span * 2), tl.load(points + span * 2 + 1)
        bx, by = tl.load(points + span * 2 + 2), tl.load(points + span * 2 + 3)
        inc_x, dec_x = inc_x & (ax < bx), dec_x & (ax > bx)
        inc_y, dec_y = inc_y & (ay < by), dec_y & (ay > by)
        xmin, ymin = tl.minimum(ax, bx), tl.minimum(ay, by)
        xmax, ymax = tl.maximum(ax, bx), tl.maximum(ay, by)
        for group in range(tl.cdiv(N, B)):
            box = BOX + 4 * group
            if ((xmin <= tl.load(box + 2)) & (ymin <= tl.load(box + 3))
                    & (xmax >= tl.load(box)) & (ymax >= tl.load(box + 1))):
                j = group * B + tl.arange(0, B)
                s = SEG + j * 8
                active = (j < N)
                active &= (tl.load(s, j < N, 0.) <= xmax) & (tl.load(s + 1, j < N, 0.) <= ymax)
                active &= (tl.load(s + 2, j < N, 0.) >= xmin) & (tl.load(s + 3, j < N, 0.) >= ymin)
                cx, cy = tl.load(s + 4, active, 0.), tl.load(s + 5, active, 0.)
                dx, dy = tl.load(s + 6, active, 0.), tl.load(s + 7, active, 0.)
                ab = _side(ax, ay, bx, by, cx, cy, ERROR) * _side(ax, ay, bx, by, dx, dy, ERROR)
                cd = _side(cx, cy, dx, dy, ax, ay, ERROR) * _side(cx, cy, dx, dy, bx, by, ERROR)
                touching = active & (ab <= 0) & (cd <= 0) & ((ab == 0) | (cd == 0))
                uncertain |= tl.max(touching.to(tl.int32), 0) != 0
                total += tl.sum((active & (ab < 0) & (cd < 0)).to(tl.int32), 0)
    unique = SIMPLE & (inc_x | dec_x | inc_y | dec_y)
    tl.store(OUT + row, tl.where(uncertain | ((total > 1) & ~unique), -1, total))


class DeviceLineCrossings:
    def __init__(self, index, device):
        self.index = index
        self.segments = torch.as_tensor(index.segments, device=device)
        self.blocks = torch.as_tensor(index.blocks, device=device)

    def counts(self, points, counts):
        result = counts.new_empty(len(counts))
        with torch.cuda.device(points.device):
            _counts[(len(result),)](points, counts.contiguous(), self.segments, self.blocks, result,
                                    points.stride(0), len(self.segments), self.index.simple,
                                    BLOCK, ORIENTATION_ERROR, num_warps=1, enable_fp_fusion=False)
        ambiguous = (result < 0).nonzero().flatten()
        if len(ambiguous):
            rows = points.index_select(0, ambiguous).cpu().numpy()
            lengths = counts.index_select(0, ambiguous).tolist()
            exact = [reference_crossings(row[:n + 2], self.index.lines) for row, n in zip(rows, lengths)]
            result[ambiguous] = result.new_tensor(exact)
        return result
