"""Immutable region geometry and idempotent, scene-scoped edits in the favorites database."""

import hashlib
import json
import math
from pathlib import Path

from shapely.geometry import Polygon

from backend.app.infrastructure.user_state_database import UserStateDatabase
from data_tools.scene_coordinates import local_to_projected, projected_to_local, projection


class RegionConflict(ValueError):
    pass


class SceneRegionRepository(UserStateDatabase):
    def __init__(self, path: str | Path):
        super().__init__(path)
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scene_regions (
                    scene_id TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL,
                    frame_id TEXT NOT NULL, points TEXT NOT NULL, geographic_points TEXT NOT NULL,
                    PRIMARY KEY (scene_id, id)
                );
                CREATE TABLE IF NOT EXISTS scene_region_modes (
                    scene_id TEXT NOT NULL, mode TEXT NOT NULL, PRIMARY KEY (scene_id, mode)
                );
                CREATE TABLE IF NOT EXISTS scene_region_undo (
                    scene_id TEXT NOT NULL, id TEXT NOT NULL, operation_id TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY (scene_id, id)
                );
                CREATE TABLE IF NOT EXISTS scene_region_edits (
                    scene_id TEXT NOT NULL, operation_id TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY (scene_id, operation_id)
                );
            """)

    def list_for_scene(self, scene_id):
        with self._connection() as db:
            rows = db.execute("SELECT * FROM scene_regions WHERE scene_id=? ORDER BY rowid", (scene_id,)).fetchall()
        return [_record(row) for row in rows]

    def apply(self, scene_id, frame, operation_id, add, remove, restore=None):
        payload = json.dumps([frame["frame_id"], add, remove, restore], sort_keys=True, allow_nan=False)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT digest FROM scene_region_edits WHERE scene_id=? AND operation_id=?",
                                  (scene_id, operation_id)).fetchone()
            if previous:
                if previous["digest"] != digest:
                    raise RegionConflict("区域操作已用于另一组修改，请重新载入。")
                return
            ids = [region["id"] for region in add] + list(remove)
            if restore:
                if ids:
                    raise ValueError("撤销擦除须单独提交。")
                original = restore["region"]
                receipt = db.execute("SELECT operation_id, digest FROM scene_region_undo WHERE scene_id=? AND id=?",
                                     (scene_id, original["id"])).fetchone()
                if not receipt or receipt["operation_id"] != restore["operation_id"] or receipt["digest"] != _fingerprint(original):
                    raise RegionConflict("该区域的删除记录已变化，请重新载入。")
                _insert(db, scene_id, original)
            elif not ids or len(set(ids)) != len(ids):
                raise ValueError("区域操作须指定互不重复的区域。")
            transform = projection(frame["crs"], 4326) if add else None
            for region in add:
                points = region["points"]
                polygon = Polygon(points)
                if not polygon.is_valid or polygon.area <= 0:
                    raise ValueError("区域边界须构成有效的非零面积多边形。")
                if any(not (0 <= x <= frame["width"] and 0 <= y <= frame["height"]) for x, y in points):
                    raise ValueError("区域超出当前场景的数据覆盖范围。")
                east, north = zip(*(local_to_projected(frame, x, y) for x, y in points))
                longitude, latitude = transform.transform(east, north, errcheck=True)
                geographic = list(zip(longitude, latitude))
                if not all(math.isfinite(v) for pair in geographic for v in pair):
                    raise ValueError("区域坐标无法转换为经纬度。")
                _insert(db, scene_id, {**region, "frame_id": frame["frame_id"], "geographic_points": geographic})
                mode = "site" if region["kind"] in ("feasible", "exclusion") else "routing"
                db.execute("INSERT OR IGNORE INTO scene_region_modes VALUES (?, ?)", (scene_id, mode))
            for identity in remove:
                if len(ids) == 1:
                    row = db.execute("SELECT * FROM scene_regions WHERE scene_id=? AND id=?", (scene_id, identity)).fetchone()
                    if row:
                        db.execute("INSERT OR REPLACE INTO scene_region_undo VALUES (?, ?, ?, ?)",
                                   (scene_id, identity, operation_id, _fingerprint(_record(row))))
                deleted = db.execute("DELETE FROM scene_regions WHERE scene_id=? AND id=?", (scene_id, identity))
                if not deleted.rowcount:
                    raise RegionConflict("要删除的区域已变化，请重新载入。")
            db.execute("INSERT INTO scene_region_edits VALUES (?, ?, ?)", (scene_id, operation_id, digest))

    def bind(self, scene_id, mode, config, *, refine=False):
        """Freeze the current geometry once, before evaluation or queue admission."""
        from experiments.scene_store import scene_directory, scene_frame_info, scenes_root

        with self._connection() as db:
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM scene_region_modes WHERE scene_id=? AND mode=?", (scene_id, mode)).fetchone():
                return config
            kinds = ("exclusion", "feasible") if mode == "site" else ("no_tower", "no_cross")
            rows = db.execute("SELECT * FROM scene_regions WHERE scene_id=? AND kind IN (?, ?) ORDER BY rowid",
                              (scene_id, *kinds)).fetchall()
        rings = {kind: [] for kind in kinds}
        if rows:
            frame = scene_frame_info(scene_directory(scenes_root(), scene_id))
            if not frame:
                raise ValueError("当前场景缺少区域的网格。")
            transformed = any(row["frame_id"] != frame["frame_id"] for row in rows)
            inverse = projection(4326, frame["crs"]) if transformed else None
            for row in rows:
                rings[row["kind"]].append(_points_in_frame(row, frame, inverse))
        result = dict(config)
        for kind, polygons in rings.items():
            key = kind + "_zones"
            submitted = config.get(key)
            if refine and kind == "feasible":
                if not submitted or len(submitted) != 1:
                    raise ValueError("局部优化需要一个搜索窗口。")
                polygons = _clip_window(submitted[0]["points"], polygons)
            elif submitted is not None:
                given = [zone["points"] for zone in submitted] if mode == "site" else submitted
                if not _same_rings(given, polygons):
                    raise RegionConflict("场景区域已变化，请重新载入后再计算。")
            result[key] = [{"points": p} for p in polygons] if mode == "site" else polygons
        return result

    def delete_for_scene(self, scene_id):
        with self._connection() as db:
            db.execute("DELETE FROM scene_region_modes WHERE scene_id=?", (scene_id,))
            db.execute("DELETE FROM scene_region_edits WHERE scene_id=?", (scene_id,))
            db.execute("DELETE FROM scene_region_undo WHERE scene_id=?", (scene_id,))
            return db.execute("DELETE FROM scene_regions WHERE scene_id=?", (scene_id,)).rowcount


def _points_in_frame(row, frame, inverse):
    if row["frame_id"] == frame["frame_id"]:
        return json.loads(row["points"])
    lon, lat = zip(*json.loads(row["geographic_points"]))
    east, north = inverse.transform(lon, lat, errcheck=True)
    points = []
    width, height = frame["width"], frame["height"]
    for x, y in zip(east, north):
        x, y = projected_to_local(frame, x, y)
        # A vertex on the exact grid edge may round outside during a geographic round trip.
        if not (-1e-6 <= x <= width + 1e-6 and -1e-6 <= y <= height + 1e-6):
            raise ValueError("有区域超出当前场景，请恢复原网格或确认删除该区域。")
        points.append([min(width, max(0, x)), min(height, max(0, y))])
    return points


def _record(row):
    return {"id": row["id"], "kind": row["kind"], "frame_id": row["frame_id"],
            "points": json.loads(row["points"]), "geographic_points": json.loads(row["geographic_points"])}


def _fingerprint(record):
    # Only the digest stays on the server after deletion. Normalize JSON numbers across browser round trips.
    rings = [[[float(x) or 0.0, float(y) or 0.0] for x, y in record[key]] for key in ("points", "geographic_points")]
    return hashlib.sha256(json.dumps([record["id"], record["kind"], record["frame_id"], *rings]).encode()).hexdigest()


def _insert(db, scene_id, record):
    inserted = db.execute("INSERT OR IGNORE INTO scene_regions VALUES (?, ?, ?, ?, ?, ?)",
                          (scene_id, record["id"], record["kind"], record["frame_id"],
                           json.dumps(record["points"]), json.dumps(record["geographic_points"])))
    if not inserted.rowcount:
        raise RegionConflict("区域编号已存在，请重新载入。")
    db.execute("DELETE FROM scene_region_undo WHERE scene_id=? AND id=?", (scene_id, record["id"]))


def _same_rings(given, current):
    # Reprojection through proj4 and PROJ may differ by a few nanometres.
    return len(given) == len(current) and all(
        len(a) == len(b) and all(math.dist(p, q) <= 1e-6 for p, q in zip(a, b))
        for a, b in zip(given, current))


def _clip_window(points, feasible):
    if not feasible:
        return [points]
    window = Polygon(points)
    clipped = []
    for ring in feasible:
        result = Polygon(ring).intersection(window)
        for part in getattr(result, "geoms", [result]):
            if part.geom_type == "Polygon" and part.area:
                clipped.append([list(p) for p in list(part.exterior.coords)[:-1]])
    if not clipped:
        raise ValueError("局部优化窗口与场景可行域没有相交面积。")
    return clipped
