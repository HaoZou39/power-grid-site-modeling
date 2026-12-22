import json
import math

from fastapi.testclient import TestClient

from backend.app.main import create_app
from data_tools.metric_grid import metric_grid
from data_tools.scene_coordinates import local_to_lonlat
from data_tools.study_domain import study_domain
from experiments.scene_files import preview_scene_frame, scene_display_frame, scene_frame_info
from experiments.scene_store import DEFAULT_SCENE, source_scene_frame_info


def _north_aligned(frame, ring):
    lonlat = [local_to_lonlat(frame, x, y) for x, y in ring]
    assert abs(lonlat[0][1] - lonlat[1][1]) < 1e-9 and abs(lonlat[3][1] - lonlat[2][1]) < 1e-9
    assert abs(lonlat[0][0] - lonlat[3][0]) < 1e-9 and abs(lonlat[1][0] - lonlat[2][0]) < 1e-9


def test_preview_frame_matches_metric_grid_study_domain():
    for lat, lon, side in ((27.5, 120.2, 1800), (27.5, 120.2, 200), (-33.8, 151.2, 1800),
                           (48.8, 2.3, 2000), (27.5, 126.1, 1800)):
        preview = preview_scene_frame(lat, lon, side)
        grid = metric_grid(lat, lon, side)
        expected = scene_display_frame(grid)
        assert preview["crs"] == grid["crs"]
        assert preview["transform"] == grid["transform"]
        assert preview["width"] == side and preview["height"] == side
        assert preview["study_domain"] == expected["study_domain"]
        assert preview["display_frame"] == expected["display_frame"]
        assert preview["study_domain"] == study_domain(grid)
        _north_aligned(grid, preview["study_domain"]["ring"])
        tilt = math.degrees(math.atan2(
            preview["study_domain"]["ring"][1][1] - preview["study_domain"]["ring"][0][1],
            preview["study_domain"]["ring"][1][0] - preview["study_domain"]["ring"][0][0]))
        assert abs(tilt) > 0.05


def test_preview_matches_built_scene_frame_for_the_same_grid(tmp_path):
    grid = metric_grid(27.5, 120.2, 1800)
    scene = tmp_path / "preview-match"
    scene.mkdir()
    (scene / "data_metadata.json").write_text(json.dumps({
        "dem": {"reference_crs": grid["crs"], "target_transform": grid["transform"], "shape": [grid["height"], grid["width"]]},
        "coordinate_units": "utm_grid_m",
    }))
    built = scene_frame_info(scene)
    preview = preview_scene_frame(27.5, 120.2, 1800)
    assert built["crs"] == preview["crs"]
    assert built["transform"] == preview["transform"]
    assert built["study_domain"] == preview["study_domain"]
    assert built["display_frame"] == preview["display_frame"]


def test_unbuilt_default_scene_frame_uses_the_same_study_domain():
    frame = source_scene_frame_info(DEFAULT_SCENE)
    assert frame is not None
    assert frame["study_domain"]["ring"]
    _north_aligned(frame, frame["study_domain"]["ring"])
    assert frame["display_frame"]["crs"] == "EPSG:3857"


def test_scene_preview_api_returns_bounds_without_creating_a_scene(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.get("/api/v1/scene-preview", params={"lat": 27.5, "lon": 120.2, "side_length_m": 1800})
    assert response.status_code == 200
    body = response.json()
    expected = preview_scene_frame(27.5, 120.2, 1800)
    assert body["study_domain"] == expected["study_domain"]
    assert body["crs"] == expected["crs"]
    assert [path.name for path in tmp_path.iterdir() if path.is_dir()] == []
    bad = client.get("/api/v1/scene-preview", params={"lat": 27.5, "lon": 120.2, "side_length_m": 1801})
    assert bad.status_code == 422
