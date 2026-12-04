"""Index source records by disjoint line part and extract full-resolution scene geometry."""

from collections import Counter
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import struct

import numpy as np
import shapefile
from pyproj.exceptions import ProjError
from shapely import from_wkb, transform
from shapely.geometry import LineString, box, mapping

from .scene_coordinates import local_to_projected, projected_to_local, projection
from .shapefile_archive import read_sidecars, source_crs


def voltage_label(value) -> str:
    values = []
    for item in str(value or "").split(";"):
        try:
            volts = float(item)
        except ValueError:
            continue
        if math.isfinite(volts) and volts > 0:
            values.append(f"{volts / 1000:g}")
    return " / ".join(values) + " kV" if values else "未知"


def build_index(members: dict[str, Path], database: Path) -> dict:
    prj, encoding = read_sidecars(members)
    crs = source_crs(prj)
    to_geo = projection(crs, 4326)
    types = Counter()
    part_count = unknown_voltage = 0
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
            CREATE TABLE records(id INTEGER PRIMARY KEY, power TEXT NOT NULL, attributes TEXT NOT NULL);
            CREATE TABLE parts(id INTEGER PRIMARY KEY, record_id INTEGER NOT NULL, part_no INTEGER NOT NULL, wkb BLOB NOT NULL);
            CREATE VIRTUAL TABLE bounds USING rtree(id, xmin, xmax, ymin, ymax);
        """)
        try:
            with shapefile.Reader(str(members["shp"]), encoding=encoding or "utf-8") as reader:
                if reader.shapeType not in (shapefile.POLYLINE, shapefile.POLYLINEM, shapefile.POLYLINEZ):
                    raise ValueError("共享电力线必须是折线 Shapefile")
                if "power" not in [field[0] for field in reader.fields[1:]]:
                    raise ValueError("电力线属性表缺少 power 字段")
                if reader.numShapes != reader.numRecords:
                    raise ValueError("电力线几何数与属性记录数不一致")
                for idx in range(len(reader)):
                    feature = reader.shapeRecord(idx)
                    if feature is None or feature.record is None:  # Deleted DBF rows retain their physical record number.
                        continue
                    record_id = idx + 1
                    attrs = feature.record.as_dict()
                    power = str(attrs["power"] or "").strip().lower()
                    types[power] += 1
                    unknown_voltage += voltage_label(attrs.get("voltage")) == "未知"
                    db.execute("INSERT INTO records VALUES(?,?,?)",
                               (record_id, power, json.dumps(attrs, ensure_ascii=False, default=str, allow_nan=False)))
                    shape = feature.shape
                    if shape.shapeType != reader.shapeType or not shape.parts:
                        raise ValueError(f"第 {record_id} 条记录缺少有效折线")
                    points = np.asarray(shape.points)
                    xs, ys = to_geo.transform(points[:, 0], points[:, 1], errcheck=True)
                    coords = np.column_stack((xs, ys))
                    if not np.isfinite(coords).all() or np.any(np.abs(coords) > (180, 90)):
                        raise ValueError(f"第 {record_id} 条记录的坐标超出经纬度范围")
                    offsets = [*shape.parts, len(coords)]
                    for part, (a, b) in enumerate(zip(offsets, offsets[1:]), 1):
                        points = coords[a:b]
                        if len(points) < 2 or (np.diff(points, axis=0) == 0).all(axis=1).any():
                            raise ValueError(f"第 {record_id} 条记录的第 {part} 段存在空档或重合顶点")
                        line = LineString(points)
                        xmin, ymin, xmax, ymax = line.bounds
                        part_count += 1
                        db.execute("INSERT INTO parts VALUES(?,?,?,?)", (part_count, record_id, part, line.wkb))
                        db.execute("INSERT INTO bounds VALUES(?,?,?,?,?)", (part_count, xmin, xmax, ymin, ymax))
        except (shapefile.ShapefileException, ProjError, struct.error, LookupError, UnicodeError) as exc:
            raise ValueError(f"无法读取电力线几何或属性表（编码 {encoding or 'UTF-8'}）：{exc}") from exc
        if not part_count:
            raise ValueError("Shapefile 中没有电力线记录")
        db.commit()
    return {"source_crs": crs.to_string(), "records": sum(types.values()), "parts": part_count,
            "types": dict(types), "unknown_voltage": unknown_voltage}


def extract_records(database: Path, frame: dict, reach: float) -> list[dict]:
    if not math.isfinite(reach) or reach < 0:
        raise ValueError("电力线检索距离必须是非负有限值")
    width, height = frame["width"], frame["height"]
    left, top = local_to_projected(frame, -reach, -reach)
    right, bottom = local_to_projected(frame, width + reach, height + reach)
    lon0, lat0, lon1, lat1 = projection(frame["crs"], 4326).transform_bounds(left, bottom, right, top)
    to_scene = projection(4326, frame["crs"])
    domain = box(0, 0, width, height)
    records = {}
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""
            SELECT r.id, r.power, r.attributes, p.part_no, p.wkb
            FROM bounds b JOIN parts p ON p.id=b.id JOIN records r ON r.id=p.record_id
            WHERE b.xmax>=? AND b.xmin<=? AND b.ymax>=? AND b.ymin<=? AND r.power IN ('line','cable')
            ORDER BY r.id, p.part_no
        """, (lon0, lon1, lat0, lat1))
        for identity, power, attributes, part, wkb in rows:
            xs, ys = from_wkb(wkb).xy
            east, north = to_scene.transform(xs, ys)
            x, y = projected_to_local(frame, np.asarray(east), np.asarray(north))
            line = LineString(np.column_stack((x, y)))
            distance = domain.distance(line)
            if distance > (reach if power == "line" else 0):
                continue
            if identity not in records:
                records[identity] = {"record_id": identity, "power": power, "attributes": json.loads(attributes),
                                     "inside": False, "parts": []}
            item = records[identity]
            item["inside"] |= distance == 0
            item["parts"].append({"number": part, "points": list(line.coords)})
    return list(records.values())


def map_features(records: list[dict], source: dict, frame: dict, reach: float) -> list[dict]:
    """Clip map data only. Boundary influences and model centerlines have separate geometries."""
    domain = box(0, 0, frame["width"], frame["height"])
    to_geo = projection(frame["crs"], 4326)

    def geographic(coords):
        east, north = local_to_projected(frame, coords[:, 0], coords[:, 1])
        return np.column_stack(to_geo.transform(east, north))

    features = []
    for record in records:
        attrs = record["attributes"]
        props = {**source, "record_id": record["record_id"], "power": record["power"],
                 "voltage_label": voltage_label(attrs.get("voltage")), "attributes": attrs}
        for part in record["parts"]:
            line = LineString(part["points"])
            center = line.intersection(domain)
            shapes = [("center", center)]
            if record["power"] == "line" and reach > 0 and not domain.covers(line):
                outside = line.difference(domain)
                shapes.append(("edge", outside.buffer(reach).intersection(domain)))
            for kind, geometry in shapes:
                if not geometry.is_empty:
                    features.append({"type": "Feature", "properties": {**props, "part": part["number"], "kind": kind},
                                     "geometry": mapping(transform(geometry, geographic))})
    return features
