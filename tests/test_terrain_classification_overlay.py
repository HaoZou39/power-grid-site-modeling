from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
import threading

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.main import create_app
from modeling.routing.terrain_classification import classify_dem_semantic_terrain


MOUNTAIN = np.array([242, 140, 56, 125], dtype=np.uint8)
TRANSPARENT = np.array([0, 0, 0, 0], dtype=np.uint8)


def _write_scene(root, name="demo", shape=(64, 64), slope_ramp=True, landuse=None, with_dem=True):
    scene = root / name
    scene.mkdir(exist_ok=True)
    h, w = shape
    if slope_ramp:
        xs = np.arange(w, dtype=np.float32)
        dem = np.broadcast_to(xs * 0.45, (h, w)).copy()
    else:
        dem = np.zeros((h, w), dtype=np.float32)
    if with_dem:
        np.save(scene / "dem_1m.npy", dem)
    if landuse is None:
        landuse = np.full((h, w), 4, dtype=np.uint8)
    np.save(scene / "landuse_1m.npy", landuse)
    return scene, dem, landuse


def test_terrain_classification_overlay_matches_classifier_and_updates_on_slope_and_landuse(monkeypatch, tmp_path) -> None:
    scene, dem, landuse = _write_scene(tmp_path)
    before = sorted(p.name for p in scene.iterdir())
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))

    r_low = client.get("/api/v1/scenes/demo/terrain-classification-overlay", params={"mountain_slope_deg": 10.0})
    assert r_low.status_code == 200
    assert r_low.headers["content-type"] == "image/png"
    assert r_low.headers["cache-control"] == "no-store"
    px_low = np.asarray(Image.open(BytesIO(r_low.content)).convert("RGBA"))
    expected_low = classify_dem_semantic_terrain(dem, landuse, 10.0)
    assert np.all(px_low[expected_low == 1] == MOUNTAIN)
    assert np.all(px_low[expected_low != 1] == TRANSPARENT)

    r_high = client.get("/api/v1/scenes/demo/terrain-classification-overlay", params={"mountain_slope_deg": 40.0})
    assert r_high.status_code == 200
    px_high = np.asarray(Image.open(BytesIO(r_high.content)).convert("RGBA"))
    assert int((px_high[..., 3] > 0).sum()) < int((px_low[..., 3] > 0).sum())

    water = np.full_like(landuse, 5)
    np.save(scene / "landuse_1m.npy", water)
    r_water = client.get("/api/v1/scenes/demo/terrain-classification-overlay", params={"mountain_slope_deg": 10.0})
    assert r_water.status_code == 200
    px_water = np.asarray(Image.open(BytesIO(r_water.content)).convert("RGBA"))
    assert np.all(px_water == TRANSPARENT)
    assert sorted(p.name for p in scene.iterdir()) == before


def test_terrain_classification_overlay_validation_and_missing_files(monkeypatch, tmp_path) -> None:
    _write_scene(tmp_path, name="no_dem", with_dem=False)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))

    assert client.get("/api/v1/scenes/no_dem/terrain-classification-overlay").status_code == 404
    assert client.get("/api/v1/scenes/missing/terrain-classification-overlay").status_code == 404

    _write_scene(tmp_path, name="valid")
    assert client.get("/api/v1/scenes/valid/terrain-classification-overlay", params={"mountain_slope_deg": -1}).status_code == 422
    assert client.get("/api/v1/scenes/valid/terrain-classification-overlay", params={"mountain_slope_deg": 91}).status_code == 422
    assert client.get("/api/v1/scenes/valid/terrain-classification-overlay", params={"mountain_slope_deg": "abc"}).status_code == 422


def test_terrain_classification_overlay_crops_to_study_domain(monkeypatch, tmp_path) -> None:
    from experiments.scene_files import scene_frame_info

    scene, _, _ = _write_scene(tmp_path, name="utm50", shape=(64, 80))
    metadata = {
        "dem": {
            "reference_crs": "EPSG:32650",
            "target_transform": [1.0, 0.0, 800000.0, 0.0, -1.0, 3050000.0],
            "shape": [64, 80],
        },
    }
    (scene / "data_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    frame = scene_frame_info(scene)
    assert frame is not None
    expected_w, expected_h = frame["study_domain"]["window"][2:]
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))

    response = client.get("/api/v1/scenes/utm50/terrain-classification-overlay", params={"mountain_slope_deg": 15.0})
    assert response.status_code == 200
    assert Image.open(BytesIO(response.content)).size == (expected_w, expected_h)


def test_adjusting_slope_reuses_only_the_current_dem_features(tmp_path, monkeypatch):
    import modeling.routing.terrain_classification as tc
    from experiments.scene_overlays import terrain_classification_png

    scene, dem, landuse = _write_scene(tmp_path)
    calls = []
    prepare = tc.prepare_terrain_features

    def count(*args):
        calls.append(1)
        return prepare(*args)

    monkeypatch.setattr(tc, "prepare_terrain_features", count)
    low = terrain_classification_png("demo", 10., tmp_path)
    assert terrain_classification_png("demo", 40., tmp_path) != low
    assert len(calls) == 1
    np.save(scene / "landuse_1m.npy", np.full_like(landuse, 5))
    assert terrain_classification_png("demo", 10., tmp_path) != low
    assert len(calls) == 1
    restored = scene / "restored.npy"
    np.save(restored, landuse)
    restored.replace(scene / "landuse_1m.npy")
    path = scene / "dem_1m.npy"
    old = path.stat()
    np.save(path, np.zeros_like(dem))
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
    flat = terrain_classification_png("demo", 10., tmp_path)
    assert not np.asarray(Image.open(BytesIO(flat))).any()
    assert len(calls) == 2
    other, _, _ = _write_scene(tmp_path, "other")
    assert terrain_classification_png(other.name, 10., tmp_path) == low
    assert len(calls) == 3


def test_preview_rechecks_contents_when_file_attributes_repeat(tmp_path, monkeypatch):
    from pathlib import Path
    from experiments.scene_overlays import terrain_classification_png

    scene, dem, landuse = _write_scene(tmp_path)
    files = {path: path.stat() for path in scene.glob("*.npy")}
    original_stat = Path.stat

    def fixed_stat(path, *args, **kwargs):
        return files.get(path) or original_stat(path, *args, **kwargs)

    def preview():
        return terrain_classification_png(scene.name, 10., tmp_path)

    monkeypatch.setattr(Path, "stat", fixed_stat)
    mountain = preview()
    assert np.asarray(Image.open(BytesIO(mountain))).any()
    np.save(scene / "landuse_1m.npy", np.full_like(landuse, 5))
    assert not np.asarray(Image.open(BytesIO(preview()))).any()
    np.save(scene / "landuse_1m.npy", landuse)
    assert preview() == mountain
    np.save(scene / "dem_1m.npy", np.zeros_like(dem))
    assert not np.asarray(Image.open(BytesIO(preview()))).any()


def test_cached_display_png_matches_original_crop_then_bound(tmp_path):
    from backend.app.api.map_images import bounded_png, study_domain_png
    from experiments.scene_files import scene_frame_info
    from experiments.scene_overlays import terrain_classification_png

    scene, _, _ = _write_scene(tmp_path, shape=(128, 141))
    for easting in (800000., 340000.):
        dem = {"reference_crs": "EPSG:32650", "shape": [128, 141],
               "target_transform": [1., 0., easting, 0., -1., 3050000.]}
        (scene / "data_metadata.json").write_text(json.dumps({"dem": dem}))
        frame = scene_frame_info(scene)
        original = terrain_classification_png(scene.name, 10., tmp_path)
        for limit in (65, 4096):
            expected = bounded_png(study_domain_png(original, frame), limit)
            display = terrain_classification_png(scene.name, 10., tmp_path, max_size_px=limit)
            assert display == expected
            assert terrain_classification_png(scene.name, 10., tmp_path, max_size_px=limit) is display


def test_simultaneous_display_requests_share_one_render(tmp_path, monkeypatch):
    import modeling.routing.terrain_classification as tc
    from experiments.scene_overlays import terrain_classification_png

    scene, _, _ = _write_scene(tmp_path)
    barrier = threading.Barrier(4)
    renders = []
    classify = tc.classify_terrain_features

    def count(*args):
        renders.append(1)
        return classify(*args)

    def render(_):
        barrier.wait(timeout=5)
        return terrain_classification_png(scene.name, 10., tmp_path, max_size_px=32)

    monkeypatch.setattr(tc, "classify_terrain_features", count)
    with ThreadPoolExecutor(max_workers=barrier.parties) as pool:
        images = list(pool.map(render, range(barrier.parties)))
    assert len(renders) == 1
    assert all(image is images[0] for image in images)


def test_preview_uses_scene_terrain_and_measures_final_image_without_overwriting(tmp_path, monkeypatch):
    scene, _, _ = _write_scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))
    url = f"/api/v1/scenes/{scene.name}"
    saved = {"mountain_slope_deg": 50, "terrain_options": {"relief_factor": 2, "valley_strength": "off"}}
    assert client.put(url + "/routing-engineering", json=saved).status_code == 200

    def get(**params):
        return client.get(url + "/terrain-classification-overlay", params=params)

    values = []
    for response in (get(), get(mountain_slope_deg=15, relief_factor=1, valley_strength="standard"), get()):
        assert response.status_code == 200
        pct = float(response.headers["X-Terrain-Mountain-Percent"])
        assert abs(np.asarray(Image.open(BytesIO(response.content))).mean() * 100 - pct) < 1.e-4
        values.append(pct)
    assert values[0] == values[2] == 0 and values[1] > 0
    assert get(terrain_method="unknown").status_code == 422
    assert get(valley_strength="unknown").status_code == 422
    assert get(relief_factor=0).status_code == 422


def test_valley_preview_cache_switches_profiles_without_rebuilding_dem(tmp_path, monkeypatch):
    from config.routing_engineering import SceneTerrainSettings
    import modeling.routing.terrain_classification as terrain
    from test_routing_terrain_classification import _raised_valley

    scene = tmp_path / "basin"
    scene.mkdir()
    dem, landuse = _raised_valley()
    np.save(scene / "dem_1m.npy", dem)
    np.save(scene / "landuse_1m.npy", landuse)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))
    settings = SceneTerrainSettings.defaults()
    expected = classify_dem_semantic_terrain(dem, landuse, settings.mountain_slope_deg, options=settings.terrain_options)
    prepare = terrain.prepare_terrain_features
    calls = []

    def count(*args):
        calls.append(True)
        return prepare(*args)

    monkeypatch.setattr(terrain, "prepare_terrain_features", count)
    url = "/api/v1/scenes/basin/terrain-classification-overlay"
    legacy = client.get(url, params={"valley_strength": "off"})
    updated = client.get(url)
    assert legacy.content != updated.content
    np.testing.assert_array_equal(np.asarray(Image.open(BytesIO(updated.content))), expected == 1)
    assert legacy.content == client.get(url, params={"valley_strength": "off"}).content
    assert len(calls) == 1


def test_preview_separates_current_terrain_and_historical_valuation(tmp_path, monkeypatch):
    scene = tmp_path / "incline"
    scene.mkdir()
    dem = np.tile(np.arange(1800, dtype=np.float32) * np.tan(np.deg2rad(5.)), (80, 1))
    np.save(scene / "dem_1m.npy", dem)
    np.save(scene / "landuse_1m.npy", np.ones_like(dem, dtype=np.uint8))
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))
    url = "/api/v1/scenes/incline/terrain-classification-overlay"
    same = dict(mountain_slope_deg=15, relief_factor=1, valley_strength="standard")
    legacy = client.get(url, params={**same, "terrain_method": "legacy"})
    current = client.get(url, params=same)
    assert legacy.status_code == current.status_code == 200
    assert float(legacy.headers["X-Terrain-Mountain-Percent"]) > 0
    assert float(current.headers["X-Terrain-Mountain-Percent"]) == 0
    assert client.get(url, params={**same, "terrain_method": "slope_support"}).content == current.content
    assert client.get(url, params={**same, "terrain_method": "legacy"}).content == legacy.content
