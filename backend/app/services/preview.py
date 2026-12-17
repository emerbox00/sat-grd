"""Copia para ver en el navegador de las fotos que los navegadores no muestran (HEIC/HEIF de iPhone, TIFF).

El original no se toca: su hash es el que queda en el registro y el que se verifica. La copia es un JPEG
derivado, se guarda en caché con la huella del original y solo sirve para mirarla en pantalla o en el PDF.
"""
from __future__ import annotations

import io
import logging
import threading

from PIL import Image, ImageOps

from ..config import settings
from . import storage

log = logging.getLogger(__name__)

SHOWN = {"image/jpeg", "image/png", "image/webp", "image/gif"}
CONVERT = {"image/heic", "image/heif", "image/tiff"}
MAX_PX = 2400
# Una conversión a la vez: una foto de 12 MP ocupa unos 40 MB al abrirla, y el servidor gratuito tiene 512 MB.
_ONE = threading.BoundedSemaphore(1)

try:  # HEIC/HEIF de iPhone
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # noqa: BLE001 - sin la librería, las HEIC siguen sin poder mostrarse
    log.warning("pillow-heif no está instalado: las fotos HEIC no se podrán mostrar")


def to_jpeg(data: bytes, max_px: int = MAX_PX, quality: int = 85) -> bytes | None:
    """JPEG derecho (según la orientación EXIF) y de lado máximo max_px. None si no se puede leer."""
    try:
        with _ONE:
            return _to_jpeg(data, max_px, quality)
    except Exception:  # noqa: BLE001
        log.exception("No se pudo convertir la foto para verla")
        return None


def _to_jpeg(data: bytes, max_px: int, quality: int) -> bytes:
    im = Image.open(io.BytesIO(data))
    if im.format == "JPEG":
        im.draft("RGB", (max_px, max_px))  # decodifica ya reducida: mucha menos memoria
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((max_px, max_px))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality)
    return out.getvalue()


def _put(rel: str, content: bytes) -> None:
    p = storage.path_for(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    if settings.files_in_db:
        from ..db import SessionLocal
        from ..models import Blob

        with SessionLocal() as s:
            s.merge(Blob(key=rel, content=content, size_bytes=len(content)))
            s.commit()


MINI_PX = 360


def for_browser(data: bytes, content_type: str, sha256: str, mini: bool = False) -> tuple[bytes, str]:
    """Devuelve (bytes, tipo) que un navegador puede mostrar. Si no se puede convertir, el original.
    Con mini, una miniatura de MINI_PX px para las tiras de fotos (cualquier formato de imagen)."""
    ctype = (content_type or "").split(";")[0].strip().lower()
    if not mini and (ctype in SHOWN or ctype not in CONVERT):
        return data, content_type
    if mini and ctype not in SHOWN | CONVERT:
        return data, content_type
    rel = f"cache/{'mini' if mini else 'vista'}/{sha256}.jpg"
    cached = storage.read(rel)
    if cached:
        return cached, "image/jpeg"
    jpg = to_jpeg(data, max_px=MINI_PX, quality=78) if mini else to_jpeg(data)
    if jpg is None:
        return data, content_type
    try:
        _put(rel, jpg)
    except Exception:  # noqa: BLE001 - la caché es opcional
        log.exception("No se pudo guardar la vista en caché")
    return jpg, "image/jpeg"
