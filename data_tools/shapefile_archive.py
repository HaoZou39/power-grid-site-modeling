"""Read one bounded Shapefile archive using its declared CRS and encoding."""

from io import BytesIO
from pathlib import Path
import zipfile

MAX_ZIP_BYTES = 80 * 1024 * 1024
MAX_UNZIP_BYTES = 400 * 1024 * 1024
MAX_ZIP_MEMBERS = 32


class ShapefileImportError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def extract_shapefile_zip(payload: bytes, destination: Path) -> dict[str, Path]:
    if len(payload) > MAX_ZIP_BYTES:
        raise ShapefileImportError("压缩包超过大小限制", 413)
    try:
        with zipfile.ZipFile(BytesIO(payload)) as archive:
            return _extract_members(archive, destination)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as exc:
        raise ShapefileImportError("请上传完整、未加密且压缩方式受支持的 Shapefile ZIP") from exc


def _extract_members(archive: zipfile.ZipFile, destination: Path) -> dict[str, Path]:
    infos = [info for info in archive.infolist() if not info.is_dir()]
    if len(infos) > MAX_ZIP_MEMBERS:
        raise ShapefileImportError(f"压缩包内文件不能超过 {MAX_ZIP_MEMBERS} 个")
    written: dict[str, Path] = {}
    stems = set()
    total = 0
    for info in infos:
        name = info.filename.replace("\\", "/")
        parts = Path(name).parts
        if not parts or name.startswith("/") or any(part in {"", ".", ".."} for part in parts):
            raise ShapefileImportError("压缩包包含不安全路径，已拒绝解压")
        suffix = Path(parts[-1]).suffix.lower()
        if suffix not in {".shp", ".shx", ".dbf", ".prj", ".cpg"}:
            continue
        stems.add(str(Path(name).with_suffix("")).casefold())
        if len(stems) > 1 or suffix.lstrip(".") in written:
            raise ShapefileImportError("压缩包里有多套同类型文件，请只保留一套 Shapefile")
        with archive.open(info) as source:
            blob = source.read(MAX_UNZIP_BYTES - total + 1)
        total += len(blob)
        if total > MAX_UNZIP_BYTES:
            raise ShapefileImportError("解压后的总体积超过限制")
        target = destination / f"source{suffix}"
        target.write_bytes(blob)
        written[suffix.lstrip(".")] = target
    missing = [suffix for suffix in ("shp", "shx", "dbf", "prj") if suffix not in written]
    if missing:
        raise ShapefileImportError(f"压缩包缺少 {', '.join(missing)} 文件")
    return written


def read_sidecars(members: dict[str, Path]) -> tuple[str, str | None]:
    prj_text = members["prj"].read_text(encoding="utf-8", errors="replace").strip()
    if not prj_text:
        raise ShapefileImportError("prj 为空，无法识别源坐标系")
    encoding = None
    if "cpg" in members:
        encoding = members["cpg"].read_text(encoding="ascii", errors="replace").strip() or None
    return prj_text, encoding


def source_crs(prj_text: str):
    from pyproj import CRS
    from pyproj.exceptions import CRSError

    try:
        crs = CRS.from_wkt(prj_text)
    except CRSError as exc:
        raise ShapefileImportError("无法根据 prj 内容识别源坐标系，没有猜测坐标") from exc
    if crs is None:
        raise ShapefileImportError("无法根据 prj 内容识别源坐标系，没有猜测坐标")
    return crs
