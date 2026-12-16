from io import BytesIO
import json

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
