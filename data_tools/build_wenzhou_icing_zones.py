"""Build the offline preliminary Wenzhou icing regions from a pinned regional GIS bundle."""
import argparse
import hashlib
import json
from pathlib import Path

import shapefile
from pyproj import CRS, Transformer
from shapely import make_valid, set_precision
from shapely.geometry import LineString, Point, Polygon, box, mapping, shape
from shapely.ops import polygonize, transform, unary_union

from masking_pipeline import osm_pbf

VERSION = "wenzhou-oujiang-v1"
COUNTIES = set("鹿城区 永嘉县 龙湾区 瓯海区 洞头区 乐清市 瑞安市 文成县 平阳县 泰顺县 苍南县 龙港市".split())
CONTROL_POINTS = {"south": (120.650, 27.999), "central": (120.689, 28.155)}
OFFICIAL_PLAN = ("https://zjjcmspublic.oss-cn-hangzhou-zwynet-d01-a.internet.cloud.zj.gov.cn/"
                 "jcms_files/jcms1/web3028/site/attach/0/a91b2bbc392a4ce2a195ee232df82c15.pdf")


def extract_coastlines(pbf, bounds):
    ways = []
    for kind, raw in osm_pbf.iter_file_blobs(str(pbf)):
        if kind != "OSMData" or b"coastline" not in raw:
            continue
        fields = list(osm_pbf.iter_fields(raw))
        strings = osm_pbf._string_table(next(value for n, _, value in fields if n == 1))
        for n, _, group in fields:
            if n != 2:
                continue
            for tag, _, value in osm_pbf.iter_fields(group):
                if tag == 3:
                    record = osm_pbf._parse_way(value, strings)
                    if record and record[1].get("natural") == "coastline":
                        ways.append(record[2])
    nodes = osm_pbf.collect_nodes(str(pbf), {node for refs in ways for node in refs})
    coasts = []
    for refs in ways:
        if all(n in nodes for n in refs):
            coast = LineString([nodes[n] for n in refs])
            if coast.intersects(bounds):
                coasts.append(coast.intersection(bounds))
    return coasts


def build(directory):
    def reader(name):
        path = directory / name
        if CRS.from_wkt(path.with_suffix(".prj").read_text()).to_epsg() != 4326:
            raise ValueError(f"expected WGS84 coordinates in {path}")
        return shapefile.Reader(str(path), encoding=path.with_suffix(".cpg").read_text().strip())

    features = json.loads((directory / "admin_boundaries.geojson").read_bytes())["features"]
    counties = [f for f in features if f["properties"]["name"] in COUNTIES and f["properties"]["admin_level"] == 6
                and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
    if {f["properties"]["name"] for f in counties} != COUNTIES:
        raise ValueError("Missing Wenzhou county polygon")
    city = unary_union([make_valid(shape(f["geometry"])) for f in counties])
    # Clip coastal ways outside the municipal envelope, then partition the land and sea.
    bounds = city.envelope.buffer(.1).envelope
    lines = reader("water_lines.shp")
    named = unary_union([shape(lines.shape(r.oid).__geo_interface__) for r in lines.iterRecords()
                         if r["name"] == "瓯江"])
    polygons = reader("water_polygons.shp")
    main_water = []
    for record in polygons.iterShapeRecords(bbox=city.bounds):
        water = make_valid(shape(record.shape.__geo_interface__))
        if water.intersects(named) and record.record["fclass"] == "riverbank":
            for piece in getattr(water, "geoms", [water]):
                if piece.geom_type == "Polygon":
                    main_water.append(Polygon(piece.exterior))
    # At the estuary, the mapped riverbank ends before the named line. Cover the
    # entire uncertain outlet including branching channels and estuarine islands.
    estuary = box(120.809, 27.935, city.bounds[2]+.1, 28.022)
    water = unary_union(main_water + [estuary])
    coast = extract_coastlines(directory / "zhejiang-261020.osm.pbf", bounds)
    if not main_water or not coast:
        raise ValueError("The riverbank or coastline dataset does not cover Wenzhou")
    cuts = unary_union([bounds.boundary, city.boundary, water.boundary, named, *coast])
    pieces = list(polygonize(cuts))
    forward = Transformer.from_crs(4326, 32651, always_xy=True).transform
    backward = Transformer.from_crs(32651, 4326, always_xy=True).transform
    regions = []
    for region, lonlat in CONTROL_POINTS.items():
        part, = [p for p in pieces if p.contains(Point(lonlat))]
        selected = part.intersection(city).difference(water)
        # Inset before simplifying: retain a conservative strip around GIS
        # boundaries; simplification cannot expand the approved coverage.
        metric = transform(forward, selected)
        inner = metric.buffer(-60).simplify(20).intersection(metric.buffer(-40))
        geom = set_precision(transform(backward, inner), 1.e-7)
        if geom.is_empty:
            raise ValueError(f"empty {region} coverage")
        regions.append({"type": "Feature", "properties": {"region": region}, "geometry": mapping(geom)})
    south, central = (shape(f["geometry"]) for f in regions)
    if not south.disjoint(central):
        raise ValueError("Mainland bank regions were not separated")
    inputs = {}
    for name in ("admin_boundaries.geojson", "zhejiang-261020.osm.pbf", "water_lines", "water_polygons"):
        for path in sorted(directory.glob(name if "." in name else name+".*")):
            with path.open("rb") as stream:
                inputs[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"type": "FeatureCollection", "version": VERSION, "source_sha256": inputs,
            "attribution": "© OpenStreetMap contributors, ODbL 1.0; https://www.openstreetmap.org/copyright",
            "reference": OFFICIAL_PLAN, "features": regions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.source)
    args.output.write_bytes((json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
