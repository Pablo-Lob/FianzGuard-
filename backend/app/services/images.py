"""Validación por magic bytes, saneado sin EXIF y miniaturas (ADR-0004)."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

from PIL import Image, ImageOps

from app.errors import ApiError

logger = logging.getLogger(__name__)

THUMB_SIDE = 800
MAX_PIXELS = 50_000_000
SIGNATURE_MAX_SIZE = (2000, 1000)
FORMATS = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}
SAVE_OPTIONS = {"JPEG": {"quality": 92}, "PNG": {"compress_level": 4}, "WEBP": {"quality": 90, "method": 3}}


@dataclass(frozen=True, slots=True)
class CleanImage:
    data: bytes
    thumb: bytes
    mime: str
    extension: str
    width: int
    height: int


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _invalid(message: str) -> ApiError:
    return ApiError(400, "INVALID_FILE", message)


def _decode(data: bytes, fmt: str, max_size: tuple[int, int] | None) -> Image.Image:
    try:
        source = Image.open(io.BytesIO(data), formats=[fmt])
        if source.width * source.height > MAX_PIXELS:
            raise _invalid("La imagen tiene demasiados píxeles.")
        if max_size and (source.width > max_size[0] or source.height > max_size[1]):
            raise _invalid("La imagen es demasiado grande.")
        source.load()
        return ImageOps.exif_transpose(source)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        logger.warning("Imagen %s ilegible", fmt, exc_info=True)
        raise _invalid("No se puede leer la imagen.") from exc


def _encode(image: Image.Image, fmt: str, **options) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, fmt, **options)
    return buffer.getvalue()


def make_thumbnail(image: Image.Image) -> bytes:
    """JPEG de 800 px como máximo (las transparencias, sobre blanco)."""
    thumb = image.copy()
    thumb.thumbnail((THUMB_SIDE, THUMB_SIDE))
    if thumb.mode == "RGBA":
        background = Image.new("RGB", thumb.size, "white")
        background.paste(thumb, mask=thumb.getchannel("A"))
        thumb = background
    return _encode(thumb.convert("RGB"), "JPEG", quality=80)


def process_image(data: bytes, max_size: tuple[int, int] | None = None) -> CleanImage:
    fmt = sniff(data)
    if fmt is None:
        raise _invalid("Solo se admiten fotos JPEG, PNG o WebP.")
    image = _decode(data, fmt, max_size)
    has_alpha = fmt != "JPEG" and (image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")
    image.info.clear()  # EXIF, GPS, XMP, ICC y comentarios
    mime, extension = FORMATS[fmt]
    return CleanImage(_encode(image, fmt, **SAVE_OPTIONS[fmt]), make_thumbnail(image), mime, extension, *image.size)
