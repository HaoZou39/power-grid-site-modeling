"""Versioned XYZ tile sources and optional disk reuse for configured imagery."""

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


WORLD_IMAGERY_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"


@dataclass(frozen=True)
class TileCache:
    directory: Path

    def path(self, z: int, x: int, y: int) -> Path:
        return self.directory / str(z) / str(x) / f"{y}.tile"

    def store(self, path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".tile-", delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(content)
                handle.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class ImagerySource:
    provider: str
    url_template: str
    identity: str | None = None
    cache: TileCache | None = None


def imagery_source(*, enable_cache: bool = True) -> ImagerySource:
    template = os.environ.get("MASKING_IMAGERY_URL_TEMPLATE", "").strip()
    if not template or template == WORLD_IMAGERY_URL:
        return ImagerySource("esri_world_imagery", WORLD_IMAGERY_URL)
    if not all(token in template for token in ("{z}", "{x}", "{y}")):
        raise ValueError("MASKING_IMAGERY_URL_TEMPLATE requires {z}, {x} and {y}")
    url = urlsplit(template)
    if url.scheme not in {"https", "http"} or not url.netloc:
        raise ValueError("MASKING_IMAGERY_URL_TEMPLATE must be an HTTP(S) URL")
    revision = os.environ.get("MASKING_IMAGERY_VERSION", "").strip()
    digest = hashlib.sha256(f"{template}\n{revision}".encode()).hexdigest()
    cache = None
    if enable_cache and (root := os.environ.get("MASKING_TILE_CACHE_ROOT", "").strip()):
        # Equivalent public World Imagery host aliases also retain the default no-cache policy.
        public_esri = ((url.hostname or "").endswith(".arcgisonline.com")
                       and "/world_imagery/mapserver/tile/" in url.path.lower())
        if not public_esri:
            if not revision:
                raise ValueError("MASKING_IMAGERY_VERSION is required for a tile cache")
            cache = TileCache(Path(root).expanduser().resolve() / digest)
    return ImagerySource("configured_xyz", template, digest, cache)
