"""Accumulate sliding-window semantic scores in their original row-major order."""

import os
import tempfile

import numpy as np


DISK_SCORE_BYTES = 1_500_000_000


def finalize_semantic_prediction(logit_sum, weight_sum, chunk_rows: int = 128) -> np.ndarray:
    height, width = weight_sum.shape
    prediction = np.empty((height, width), dtype=np.uint8)
    for start in range(0, height, chunk_rows):
        end = min(start + chunk_rows, height)
        weight = np.maximum(weight_sum[start:end], 1e-6)
        prediction[start:end] = np.argmax(logit_sum[start:end] / weight[..., None], axis=-1)
    return prediction


def count_uncovered_pixels(weight_sum, chunk_rows: int = 512) -> int:
    return sum(int(np.count_nonzero(weight_sum[y:y + chunk_rows] <= 0))
               for y in range(0, len(weight_sum), chunk_rows))


def _add_window(scores, weights, y, x, logits, taper):
    height = min(len(taper), weights.shape[0] - y)
    width = min(len(taper), weights.shape[1] - x)
    region = np.s_[y:y + height, x:x + width]
    weight = taper[:height, :width]
    weights[region] += weight
    scores[region] += logits[:height, :width] * weight[..., None]


def _check_coverage(uncovered):
    if uncovered:
        raise RuntimeError(f"Sliding window bug: {uncovered} pixels never covered")


def _fuse_bands(windows, height, width, classes, taper):
    rows = min(len(taper), height)
    scores = np.zeros((rows, width, classes), dtype=np.float32)
    weights = np.zeros((rows, width), dtype=np.float32)
    prediction = np.empty((height, width), dtype=np.uint8)
    origin = 0
    uncovered = 0

    def finish_until(end):
        nonlocal origin, uncovered
        advance = end - origin
        completed = min(rows, advance)
        if completed:
            uncovered += count_uncovered_pixels(weights[:completed])
            prediction[origin:origin + completed] = finalize_semantic_prediction(scores[:completed], weights[:completed])
        retained = rows - completed
        scores[:retained] = scores[completed:]
        weights[:retained] = weights[completed:]
        scores[retained:] = 0
        weights[retained:] = 0
        uncovered += (advance - completed) * width
        origin = end

    for y, x, logits in windows:
        if y != origin:
            finish_until(y)
        # Limit the band at the bottom of the image for padded input windows.
        valid = min(rows, height - origin)
        _add_window(scores[:valid], weights[:valid], 0, x, logits, taper)
    finish_until(height)
    _check_coverage(uncovered)
    return prediction


def _fuse_full(windows, scores, weights, taper):
    for y, x, logits in windows:
        _add_window(scores, weights, y, x, logits, taper)
    _check_coverage(count_uncovered_pixels(weights))
    return finalize_semantic_prediction(scores, weights)


def fuse_semantic_windows(windows, height, width, classes, taper, *, rolling, scratch_dir=None):
    """Keep either one active window band or the original full accumulators."""
    shape = height, width, classes
    large = height * width * classes * np.dtype(np.float32).itemsize > DISK_SCORE_BYTES
    if not large:
        return _fuse_full(windows, np.zeros(shape, np.float32), np.zeros(shape[:2], np.float32), taper)
    if rolling:
        print("[INFO] Using a rolling band for large-image logits fusion...")
        return _fuse_bands(windows, height, width, classes, taper)
    print("[INFO] Using disk-backed accumulators for large-image logits fusion...")
    with tempfile.TemporaryDirectory(prefix="mask2former_acc_", dir=scratch_dir) as temporary:
        scores = np.memmap(os.path.join(temporary, "logit_sum.dat"), np.float32, mode="w+", shape=shape)
        weights = np.memmap(os.path.join(temporary, "weight_sum.dat"), np.float32, mode="w+", shape=shape[:2])
        scores[:] = 0
        weights[:] = 0
        result = _fuse_full(windows, scores, weights, taper)
        del scores, weights
        return result
