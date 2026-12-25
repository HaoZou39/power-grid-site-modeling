"""Read classified CAD areas and align them with an existing scene grid."""
from __future__ import annotations

from collections import Counter
import hashlib
import logging
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

import numpy as np
from shapely.geometry import LineString, Polygon, box, mapping, shape
from shapely.ops import polygonize, split, transform, unary_union

from data_tools.scene_coordinates import projected_to_local, projection

logger = logging.getLogger(__name__)

DWG_DIR = Path(__file__).resolve().parents[1] / "third_party/libredwg"
DWG_BINARIES = {
    "Linux": (
        ("linux-x64/dwg2dxf", "66caaab638014c449173703b695c31312a19e2837aad91bf86b0486f60051e76"),
    ),
    "Windows": (
        ("windows-x64/dwg2dxf.exe", "955f5f2855bc0c5a8bd7a93424ea259ab14405799638b889b2b3c5918c529e3e"),
        ("windows-x64/libredwg-0.dll", "cc86e25e755ac225eadc839eaa232c2f2233c7a1b60fcd77b2cd1915761aef12"),
    ),
}

CAD_CLASSES = {"field": 1, "road": 3, "building": 2, "water": 5}
LAYER_WORDS = {
    "field": ("农田", "耕地", "旱地", "水田", "田块", "farmland", "cropland", "field", "fields"),
    "building": ("建筑", "房屋", "房舍", "building", "buildings", "bldg", "house", "houses"),
    "road": ("道路", "路面", "公路", "街道", "road", "roads", "street", "streets", "highway"),
    "water": ("水体", "水域", "河流", "河道", "湖泊", "池塘", "water", "river", "lake", "pond"),
}
AREA_TYPES = {"LWPOLYLINE", "POLYLINE", "CIRCLE", "ARC", "ELLIPSE", "SPLINE", "HATCH", "MPOLYGON", "SOLID", "TRACE", "3DFACE", "LINE"}
ANNOTATIONS = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION", "LEADER", "MLEADER", "POINT", "VIEWPORT"}


def suggest_layer_kind(name: str) -> str | None:
    words = set(re.findall(r"[a-z]+", name.lower()))
    matches = [kind for kind, keys in LAYER_WORDS.items()
               if any(key in words if key.isascii() else key in name for key in keys)]
    return matches[0] if len(matches) == 1 else None


def _bundled_dwg_converter() -> str:
    system = platform.system()
    files = DWG_BINARIES.get(system)
    if not files or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise ValueError("当前服务未配置 DWG 转换工具，请上传 DXF，或联系维护人员配置后再试")
    executable = DWG_DIR / files[0][0]
    try:
        for name, expected in files:
            with (DWG_DIR / name).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("内置 DWG 转换工具校验失败，请重新获取完整软件包，或上传 DXF")
        # Some ZIP extractors discard Unix executable bits.
        if system == "Linux" and not os.access(executable, os.X_OK):
            executable.chmod(executable.stat().st_mode | 0o100)
    except OSError as exc:
        logger.exception("Cannot access bundled DWG converter")
        raise ValueError("内置 DWG 转换工具缺失或无访问权限，请检查软件包和权限，或上传 DXF") from exc
    return str(executable)


def _dxf_path(source: Path, temporary: Path, converter: str | None) -> tuple[Path, list[str]]:
    if source.suffix.lower() == ".dxf":
        return source, []
    executable = (converter or os.getenv("CAD_DWG_CONVERTER") or shutil.which("dwg2dxf")
                  or _bundled_dwg_converter())
    target = temporary / "drawing.dxf"
    cwd = None
    try:
        if platform.system() == "Windows":
            # The native CLI uses narrow filenames. Pass only ASCII names inside its private directory.
            shutil.copyfile(source, temporary / "input.dwg")
            cwd = temporary
            input_name, output_name = "input.dwg", target.name
        else:
            input_name, output_name = str(source.resolve()), str(target)
        result = subprocess.run([executable, "-o", output_name, input_name], cwd=cwd,
                                capture_output=True, timeout=120, check=False)
    except subprocess.TimeoutExpired as exc:
        logger.exception("DWG conversion timed out: %s; stderr=%r", source, exc.stderr)
        raise ValueError("DWG 转换超时，请在 CAD 软件中将图纸另存为 DXF 后重新导入") from exc
    except OSError as exc:
        logger.exception("DWG converter could not start: %s", source)
        raise ValueError("DWG 转换工具无法启动，请联系维护人员检查，或将图纸另存为 DXF 后重新导入") from exc
    diagnostics = result.stderr.decode("utf-8", errors="replace").strip()
    if diagnostics or result.returncode:
        logger.warning("DWG conversion diagnostics for %s (exit %s):\n%s", source, result.returncode, diagnostics)
    if result.returncode or not target.is_file():
        raise ValueError("DWG 转换失败，请确认原图能在 CAD 软件中打开，并另存为 DXF 后重新导入")
    if not diagnostics:
        return target, []
    if any(term in diagnostics.lower() for term in ("error", "out of bounds", "page_type")):
        message = "图纸部分内容读取异常，区域边界可能不完整。请对照原图核对预览；如有缺失，请将原图另存为 DXF 后重新导入。"
    elif all(re.match(r"Warning: Unstable Class object \d+ (MATERIAL|TABLESTYLE|MLEADERSTYLE)\b", line)
             for line in diagnostics.splitlines() if line.strip()):
        message = "图纸中的部分材质、表格或标注样式未完整转换。请核对预览中的区域边界是否与原图一致。"
    else:
        message = "图纸转换时出现兼容性提示，请核对预览中的区域边界；如有缺失，请将原图另存为 DXF 后重新导入。"
    return target, [message]


def read_cad_drawing(source: Path, *, converter: str | None = None, curve_tolerance: float = 0.1) -> dict:
    try:
        import ezdxf
    except ImportError as exc:
        logger.exception("CAD parser dependency is unavailable")
        raise ValueError("当前服务缺少 CAD 读取组件，请联系维护人员安装后重试") from exc
    from ezdxf.addons.geo import proxy
    from ezdxf.xclip import XClip

    if not np.isfinite(curve_tolerance) or curve_tolerance <= 0:
        raise ValueError("CAD 曲线容差必须为有限正数")
    source = Path(source)
    if source.suffix.lower() not in {".dwg", ".dxf"}:
        raise ValueError("CAD 文件必须为 DWG 或 DXF")
    with tempfile.TemporaryDirectory(prefix="cad-read-") as temporary:
        path, warnings = _dxf_path(source, Path(temporary), converter)
        try:
            document = ezdxf.readfile(path)
        except (ezdxf.DXFError, OSError, UnicodeError, ValueError) as exc:
            logger.exception("CAD drawing could not be parsed: %s", source)
            raise ValueError("CAD 文件无法读取，请确认文件能在 CAD 软件中打开，并另存为 DXF 后重新导入") from exc
    layers: dict[str, dict] = {}
    features = []
    linework: dict[str, list] = {}

    def layer_record(name):
        if name not in layers:
            layers[name] = {"name": name, "entity_count": 0, "polygon_count": 0,
                            "open_line_count": 0, "invalid_count": 0, "unsupported_count": 0,
                            "suggested_kind": suggest_layer_kind(name), "entity_types": Counter()}
        return layers[name]

    def add_polygon(name, geometry):
        record = layer_record(name)
        if geometry.is_empty or not geometry.is_valid or not np.isfinite(geometry.bounds).all() or geometry.area <= 0:
            record["invalid_count"] += 1
            return
        for polygon in geometry.geoms if geometry.geom_type == "MultiPolygon" else [geometry]:
            features.append({"layer": name, "geometry": mapping(polygon)})
            record["polygon_count"] += 1

    def visit(entities, inherited="0", depth=0):
        if depth > 32:
            raise ValueError("CAD 块引用嵌套超过 32 层，请展开或修正循环引用")
        for entity in entities:
            name = entity.dxf.layer
            if name == "0":
                name = inherited
            record = layer_record(name)
            kind = entity.dxftype()
            record["entity_count"] += 1
            record["entity_types"][kind] += 1
            if kind == "INSERT":
                if entity.block() is None or entity.block().block.dxf.flags & 12 or XClip(entity).has_clipping_path:
                    record["unsupported_count"] += 1
                    continue
                def skipped(_entity, _reason):
                    record["unsupported_count"] += 1
                for instance in entity.multi_insert() if entity.mcount > 1 else [entity]:
                    visit(instance.virtual_entities(skipped_entity_callback=skipped), name, depth + 1)
                continue
            if kind in ANNOTATIONS:
                continue
            if kind not in AREA_TYPES:
                record["unsupported_count"] += 1
                continue
            try:
                geometry = shape(proxy(entity, distance=curve_tolerance).__geo_interface__)
            except (TypeError, ValueError, ZeroDivisionError):
                record["invalid_count"] += 1
                continue
            if geometry.geom_type in {"Polygon", "MultiPolygon"}:
                add_polygon(name, geometry)
            elif geometry.geom_type in {"LineString", "MultiLineString"}:
                if geometry.is_empty or not geometry.is_valid or not np.isfinite(geometry.bounds).all():
                    record["invalid_count"] += 1
                    continue
                linework.setdefault(name, []).extend(geometry.geoms if geometry.geom_type == "MultiLineString" else [geometry])
    visit(document.modelspace())
    for name, lines in linework.items():
        network = unary_union(lines)
        areas = list(polygonize(network))
        for polygon in areas:
            add_polygon(name, polygon)
        boundary = unary_union([polygon.boundary for polygon in areas]) if areas else None
        layers[name]["open_line_count"] = sum(boundary is None or not boundary.covers(line) for line in lines)
    for record in layers.values():
        record["entity_types"] = dict(record["entity_types"])
    return {"layers": list(layers.values()), "features": features,
            "drawing_units": int(document.header.get("$INSUNITS", 0)), "warnings": warnings}


def cad_feasible_zones(drawing: dict, source_crs: str, frame: dict) -> dict:
    layers = [layer for layer in drawing["layers"] if any(layer[key] for key in
              ("polygon_count", "invalid_count", "unsupported_count", "open_line_count"))]
    if len(layers) != 1:
        raise ValueError("CAD 必须只有一个有效几何图层，且包含闭合区域")
    name = layers[0]["name"]
    # Share strict CRS and geometry validation with the existing CAD reader.
    rasterize_cad_landuse(drawing, source_crs, {layer["name"]: "field" if layer["name"] == name else "ignore"
                                               for layer in drawing["layers"]}, frame)
    transformer = projection(source_crs, frame["crs"])
    def to_local(x, y, z=None):
        east, north = transformer.transform(x, y)
        return projected_to_local(frame, np.asarray(east), np.asarray(north))
    domain = Polygon(frame["study_domain"]["ring"]).intersection(box(0, 0, frame["width"], frame["height"]))
    geometry = unary_union([transform(to_local, shape(feature["geometry"]))
                            for feature in drawing["features"] if feature["layer"] == name]).intersection(domain)
    if geometry.is_empty or geometry.area <= 0:
        raise ValueError("CAD 区域与当前选址区没有交集，请核对坐标系")
    def polygons(item):
        if item.geom_type == "Polygon":
            if item.interiors:
                # Cut through a hole so ordinary editable rings retain its empty interior.
                y = Polygon(item.interiors[0]).representative_point().y
                left, _, right, _ = item.bounds
                for part in split(item, LineString([(left - 1, y), (right + 1, y)])).geoms:
                    yield from polygons(part)
            else:
                yield item
        elif hasattr(item, "geoms"):
            for part in item.geoms:
                yield from polygons(part)
    zones = [{"points": [[float(x), float(y)] for x, y in polygon.exterior.coords[:-1]]}
             for polygon in polygons(geometry)]
    return {"source_crs": source_crs, "layer_name": name, "feasible_zones": zones,
            "covered_area_m2": float(geometry.area)}


def rasterize_cad_landuse(drawing: dict, source_crs: str, layer_kinds: dict[str, str], frame: dict) -> tuple[np.ndarray, dict]:
    from affine import Affine
    from rasterio.features import rasterize

    if not source_crs.strip():
        raise ValueError("请明确填写 CAD 源坐标系，不按图纸范围猜测坐标系")
    from pyproj import CRS
    from pyproj.exceptions import CRSError
    try:
        transformer = projection(CRS.from_user_input(source_crs), frame["crs"])
    except CRSError as exc:
        raise ValueError("CAD 源坐标系无效，请填写 EPSG 代码或有效 CRS") from exc
    known = {layer["name"]: layer for layer in drawing["layers"]}
    if set(layer_kinds) - set(known):
        raise ValueError("图层映射含 CAD 中不存在的图层")
    for name, layer in known.items():
        selected = layer_kinds.get(name)
        if selected is not None and selected not in {*CAD_CLASSES, "ignore"}:
            raise ValueError(f"图层 {name} 的用地类别无效")
        if selected != "ignore" and any(layer[key] for key in ("polygon_count", "invalid_count", "unsupported_count", "open_line_count")):
            if selected is None:
                raise ValueError(f"请为图层 {name} 指定用地类别或明确忽略")
            if layer["invalid_count"] or layer["unsupported_count"] or layer["open_line_count"]:
                raise ValueError(f"图层 {name} 有无效、未闭合或不支持的图形，请修正或忽略该层")
    affine = Affine(*frame["transform"])
    height, width = int(frame["height"]), int(frame["width"])
    corners = [affine * point for point in ((0, 0), (width, 0), (width, height), (0, height))]
    extent = box(min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners))
    shapes = []
    feature_counts = {}
    for kind, class_id in CAD_CLASSES.items():
        count = 0
        for feature in drawing["features"]:
            if layer_kinds.get(feature["layer"]) != kind:
                continue
            geometry = transform(lambda x, y, z=None: transformer.transform(x, y), shape(feature["geometry"]))
            if not geometry.is_valid or not np.isfinite(geometry.bounds).all():
                raise ValueError(f"图层 {feature['layer']} 投影后几何无效，请核对源坐标系")
            geometry = geometry.intersection(extent)
            if geometry.is_empty or geometry.area <= 0:
                continue
            shapes.append((mapping(geometry), class_id))
            count += 1
        feature_counts[kind] = count
    if not shapes:
        raise ValueError("没有与当前场景相交的可用地物面；请检查图层类别和坐标系，行政边界不能代替建筑、农田等地物")
    result = rasterize(shapes, out_shape=(height, width), transform=affine,
                       fill=-1, dtype="int16", all_touched=True).astype(np.int8)
    counts = {kind: int(np.count_nonzero(result == value)) for kind, value in CAD_CLASSES.items()}
    if not any(counts.values()):
        raise ValueError("CAD 地物未覆盖当前场景的任何栅格")
    return result, {"source_crs": source_crs, "layer_kinds": layer_kinds, "feature_counts": feature_counts,
                    "cell_counts": counts, "covered_area_m2": int(np.count_nonzero(result >= 0))}
