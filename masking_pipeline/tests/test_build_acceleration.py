import io
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
import rasterio
import torch
from PIL import Image

from masking_pipeline import semantic_fusion as fusion
from masking_pipeline import download as imagery, segment
from masking_pipeline.download import download_satellite_geotiff
from masking_pipeline.segment import build_window_starts, make_weight_map
from masking_pipeline.tile_cache import WORLD_IMAGERY_URL, imagery_source


def test_cancel_stalled_download_releases_worker_without_starting_more_tiles(monkeypatch, tmp_path):
    class Cancelled(Exception):
        pass

    pending = threading.Event()
    release = threading.Event()
    started = []

    def tile(_session, _url, _z, x, y, ix, iy, *_):
        started.append((x, y))
        pending.set()
        assert release.wait(5)
        return imagery.TileDownloadResult(ix, iy, True), np.zeros((256, 256, 3), np.uint8)

    def progress(done, total):
        if pending.is_set():
            assert done == 0
            assert total > 2
            release.set()
            raise Cancelled

    monkeypatch.setattr(imagery, "download_one_tile", tile)
    with pytest.raises(Cancelled):
        download_satellite_geotiff(27.5, 120.2, 0.3, output_dir=str(tmp_path), max_workers=1, progress=progress)
    assert len(started) == 1
    assert not list(tmp_path.iterdir())


def test_cancel_inference_at_next_batch(monkeypatch):
    class Cancelled(Exception):
        pass

    batches = []
    reported = []
    time = iter([0.0, 2.0])

    def model():
        batches.append(True)
        return torch.zeros((2, 2, 4, 4))

    def progress(done, total):
        reported.append((done, total))
        if done:
            raise Cancelled

    monkeypatch.setattr(segment, "perf_counter", lambda: next(time))
    monkeypatch.setattr(segment, "build_mask2former_semantic_logits", lambda outputs, **_: outputs)
    with pytest.raises(Cancelled):
        segment.segment_image_mask2former(
            lambda **_: {}, model, Image.new("RGB", (9, 8)), 4, 3, "cpu", 2, batch_size=2, progress=progress,
        )
    assert len(batches) == 1
    assert reported == [(0, 9), (2, 9)]


@pytest.mark.parametrize("height,width,patch,stride", [(23, 27, 8, 3), (16, 5, 8, 4), (5, 3, 8, 4), (10, 10, 1, 1)])
def test_rolling_semantics_match_full_accumulator(monkeypatch, tmp_path, height, width, patch, stride):
    monkeypatch.setattr(fusion, "DISK_SCORE_BYTES", 0)
    taper = make_weight_map(patch)
    coordinates = [(y, x) for y in build_window_starts(height, patch, stride)
                   for x in build_window_starts(width, patch, stride)]
    rng = np.random.default_rng(42)
    windows = []
    for y, x in coordinates:
        logits = rng.random((patch, patch, 4), dtype=np.float32)
        logits[..., 1] = logits[..., 0]
        logits[..., 2] = np.nextafter(logits[..., 0], np.float32(0))
        windows.append((y, x, logits))
    expected = fusion.fuse_semantic_windows(iter(windows), height, width, 4, taper, rolling=False, scratch_dir=tmp_path)
    actual = fusion.fuse_semantic_windows(iter(windows), height, width, 4, taper, rolling=True, scratch_dir=tmp_path)
    np.testing.assert_array_equal(actual, expected)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("rolling", [False, True])
def test_missing_windows_remain_a_coverage_error(monkeypatch, tmp_path, rolling):
    monkeypatch.setattr(fusion, "DISK_SCORE_BYTES", 0)
    windows = [(0, 0, np.zeros((2, 2, 2), dtype=np.float32))]
    with pytest.raises(RuntimeError, match="12 pixels never covered"):
        fusion.fuse_semantic_windows(iter(windows), 4, 4, 2, make_weight_map(2),
                                     rolling=rolling, scratch_dir=tmp_path)


def test_default_world_imagery_never_enables_shared_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("MASKING_TILE_CACHE_ROOT", str(tmp_path))
    monkeypatch.setenv("MASKING_IMAGERY_VERSION", "revision")
    for template in ("", WORLD_IMAGERY_URL, WORLD_IMAGERY_URL.replace("server.", "services.")):
        monkeypatch.setenv("MASKING_IMAGERY_URL_TEMPLATE", template)
        assert imagery_source().cache is None


def test_diagnostics_rerender_existing_masks_without_model(monkeypatch, tmp_path):
    import sys

    from masking_pipeline import run

    segment = sys.modules[run.run_segmentation.__module__]
    paths = run.build_site_paths("test", site_dir=str(tmp_path))
    for folder in ("cache_dir", "previews_dir"):
        Path(paths[folder]).mkdir()
    reference = Path(paths["cache_satellite"])
    with rasterio.open(reference, "w", driver="GTiff", width=5, height=4, count=3, dtype="uint8",
                       transform=rasterio.transform.from_origin(1, 200, 1, 1), crs="EPSG:3857") as image:
        image.write(np.full((3, 4, 5), 120, dtype=np.uint8))
    fine = np.full((4, 5), 7, dtype=np.uint8)
    coarse = np.full((4, 5), 2, dtype=np.uint8)
    np.save(reference.with_name("satellite_epsg3857_openearthmap_fine_mask.npy"), fine)
    np.save(reference.with_name("satellite_epsg3857_routing_coarse_mask.npy"), coarse)
    np.save(paths["cache_coarse"], coarse)
    monkeypatch.setattr(segment, "load_mask2former_remote", lambda *_: pytest.fail("diagnostics loaded the model"))
    monkeypatch.setattr(segment, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(segment, "LOG_DIR", str(tmp_path))
    monkeypatch.setattr(run, "draw_alignment", lambda *args: Path(args[-1]).touch())
    run._render_pipeline_previews(paths, render_fullres=True)
    assert Path(paths["alignment_preview"]).exists()
    assert Path(paths["satellite_preview"]).stat().st_size > 0
    for label, expected in (("openearthmap_fine", fine), ("routing_coarse", coarse)):
        base = reference.with_name(f"satellite_epsg3857_{label}")
        assert base.with_suffix(".png").stat().st_size > 0
        with rasterio.open(base.with_name(base.name + "_mask.tif")) as mask:
            np.testing.assert_array_equal(mask.read(1), expected)


def test_adjacent_downloads_reuse_valid_tiles_and_retry_missing_ones(monkeypatch, tmp_path):
    attempts = {}
    lock = threading.Lock()
    errors = True

    class Tiles(BaseHTTPRequestHandler):
        def do_GET(self):
            with lock:
                attempts[self.path] = attempts.get(self.path, 0) + 1
            z, y, x = [int(value) for value in self.path.split("/")[-3:]]
            if errors and x == 15:
                self.send_error(404)
                return
            buffer = io.BytesIO()
            Image.new("RGB", (256, 256), (z, x, y)).save(buffer, format="PNG")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(buffer.getvalue())

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Tiles)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        monkeypatch.setenv("MASKING_TILE_CACHE_ROOT", str(tmp_path / "shared"))
        monkeypatch.setenv("MASKING_IMAGERY_VERSION", "test-1")
        monkeypatch.setenv("MASKING_IMAGERY_URL_TEMPLATE", f"http://127.0.0.1:{server.server_port}/tiles/{{z}}/{{y}}/{{x}}")
        source = imagery_source()
        # Both views cross the same column boundary, with different crop transforms.
        lon1, lon2 = -11.25, -11.248

        def download(name, lon, *, cache=source.cache):
            return download_satellite_geotiff(4.0, lon, 400, 5, str(tmp_path / name), provider=source.provider,
                                               url_template=source.url_template, save_preview=False, tile_cache=cache)

        with pytest.raises(RuntimeError, match="Incomplete satellite coverage"):
            download("failed", lon1)
        assert not list((tmp_path / "failed").glob("*.tif"))
        errors = False
        first = download("first", lon1)
        assert 0 < first.tiles_from_cache < first.tiles_requested
        adjacent = download("adjacent", lon2)
        assert adjacent.tiles_from_cache == adjacent.tiles_requested == 2
        control = download("control", lon2, cache=None)
        with rasterio.open(adjacent.output_geotiff) as existing, rasterio.open(control.output_geotiff) as fresh:
            assert existing.transform == fresh.transform
            np.testing.assert_array_equal(existing.read(), fresh.read())
        corrupted = next(source.cache.directory.rglob("*.tile"))
        corrupted.write_bytes(b"invalid")
        before = sum(attempts.values())
        with ThreadPoolExecutor(2) as workers:
            list(workers.map(lambda i: download(f"retry-{i}", lon1), range(2)))
        assert corrupted.read_bytes().startswith(b"\x89PNG")
        assert 1 <= sum(attempts.values()) - before <= 2
        monkeypatch.setenv("MASKING_IMAGERY_VERSION", "test-2")
        assert imagery_source().cache.directory != source.cache.directory
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
