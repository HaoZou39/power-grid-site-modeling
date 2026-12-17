"""Bound map textures without changing their geographic extent or model inputs."""

from io import BytesIO
from typing import Any

PNG_RESPONSE = {200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}}


def bounded_png(content: bytes, max_size_px: int) -> bytes:
    from PIL import Image
    from PIL.PngImagePlugin import PngImageFile

    # Internal scene PNGs may exceed Image.open's limit; keep its global policy unchanged.
    with PngImageFile(BytesIO(content)) as image:
        if max(image.size) <= max_size_px:
            return content
        image.thumbnail((max_size_px, max_size_px), Image.Resampling.NEAREST)
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


def study_domain_png(content: bytes, frame: dict[str, Any] | None) -> bytes:
    """Crop a full display-grid PNG to the study domain window. ``None`` frames are not cropped."""

    if frame is None:
        return content

    from PIL.PngImagePlugin import PngImageFile
    from data_tools.display_grid import study_domain_image

    with PngImageFile(BytesIO(content)) as image:
        cropped = study_domain_image(image, frame)
        if cropped is image:
            return content
        output = BytesIO()
        cropped.save(output, format="PNG")
        return output.getvalue()
