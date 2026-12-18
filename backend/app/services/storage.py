"""Almacenamiento de evidencias en disco local (sustituible por S3/MinIO en fases posteriores)."""
from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path

from ..config import settings

ALLOWED = {
    "image/png": (".png", b"\x89PNG"),
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/webp": (".webp", b"RIFF"),
    "image/tiff": (".tif", None),
    "image/heic": (".heic", None),
    "image/heif": (".heif", None),
    "application/pdf": (".pdf", b"%PDF"),
    "text/csv": (".csv", None),
    "application/geo+json": (".geojson", None),
    "application/json": (".json", None),
}


class UploadError(ValueError):
    pass


def safe_name(name: str) -> str:
    name = Path(name or "archivo").name
    return re.sub(r"[^A-Za-z0-9._ -]", "_", name)[:200] or "archivo"


def validate(content: bytes, content_type: str) -> str:
    if not content:
        raise UploadError("El archivo está vacío")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise UploadError(f"El archivo supera {settings.max_upload_mb} MB")
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype not in ALLOWED:
        raise UploadError(f"Tipo de archivo no permitido: {ctype or 'desconocido'}")
    ext, magic = ALLOWED[ctype]
    if magic and not content.startswith(magic):
        raise UploadError("El contenido no coincide con el tipo declarado")
    if ctype == "image/tiff" and content[:4] not in (b"II*\x00", b"MM\x00*"):
        raise UploadError("El contenido no coincide con el tipo declarado")
    if ctype in ("image/heic", "image/heif") and content[4:8] != b"ftyp":
        raise UploadError("El contenido no coincide con el tipo declarado")
    return ext


def save(org_id: str, area_id: str, content: bytes, ext: str, db=None) -> tuple[str, str]:
    """Guarda en disco y, si FILES_IN_DB=1, también en la base, dentro de la sesión `db` si se da."""
    rel = Path(org_id) / area_id / f"{uuid.uuid4().hex}{ext}"
    dest = settings.storage_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    if settings.files_in_db:
        from ..models import Blob

        if db is not None:
            db.merge(Blob(key=str(rel), content=content, size_bytes=len(content)))
        else:
            from ..db import SessionLocal

            with SessionLocal() as s:
                s.merge(Blob(key=str(rel), content=content, size_bytes=len(content)))
                s.commit()
    return str(rel), hashlib.sha256(content).hexdigest()


def read(rel: str) -> bytes | None:
    """Contenido de una evidencia: del disco si está, si no de la base de datos."""
    p = path_for(rel)
    if p.exists():
        return p.read_bytes()
    from ..db import SessionLocal
    from ..models import Blob

    with SessionLocal() as s:
        b = s.get(Blob, rel)
        if b is None:
            return None
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b.content)  # caché local para las siguientes lecturas
        return b.content


CHUNK = 4 * 1024 * 1024


def _part(rel: str, i: int) -> str:
    return f"{rel}#{i:04d}"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def save_file(org_id: str, area_id: str, src: Path, ext: str, db) -> tuple[str, str]:
    """Como `save`, para archivos grandes: nunca los tiene completos en memoria. En la base van por partes."""
    import shutil

    rel = Path(org_id) / area_id / f"{uuid.uuid4().hex}{ext}"
    dest = settings.storage_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), dest)
    if settings.files_in_db:
        from ..models import Blob

        with open(dest, "rb") as fh:
            i = 0
            while block := fh.read(CHUNK):
                b = Blob(key=_part(str(rel), i), content=block, size_bytes=len(block))
                db.add(b)
                db.flush()
                db.expunge(b)
                i += 1
    return str(rel), file_sha256(dest)


def local_file(rel: str) -> Path | None:
    """Ruta en disco de un archivo guardado; si no está, lo trae de la base (entero o por partes)."""
    p = path_for(rel)
    if p.exists():
        return p
    from sqlalchemy import select

    from ..db import SessionLocal
    from ..models import Blob

    tmp = p.with_name(f"{p.name}.{uuid.uuid4().hex}.tmp")
    p.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as s:
        i = 0
        try:
            with open(tmp, "wb") as fh:
                while (block := s.scalar(select(Blob.content).where(Blob.key == _part(rel, i)))) is not None:
                    fh.write(block)
                    i += 1
                if i == 0:  # guardado entero, antes de que existieran las partes
                    block = s.scalar(select(Blob.content).where(Blob.key == rel))
                    if block is None:
                        return None
                    fh.write(block)
            tmp.replace(p)  # solo aparece con su nombre cuando está completo
        finally:
            tmp.unlink(missing_ok=True)
    return p


def path_for(rel: str) -> Path:
    p = (settings.storage_dir / rel).resolve()
    if settings.storage_dir.resolve() not in p.parents:
        raise UploadError("Ruta de almacenamiento no válida")
    return p


def remove_area(org_id: str, area_id: str, db) -> int:
    """Borra todos los archivos guardados de un área (disco y base). Devuelve cuántos había en la base."""
    import shutil

    from sqlalchemy import delete

    from ..models import Blob

    prefix = str(Path(org_id) / area_id) + "/"
    n = db.execute(delete(Blob).where(Blob.key.startswith(prefix))).rowcount or 0
    d = (settings.storage_dir / org_id / area_id).resolve()
    if settings.storage_dir.resolve() in d.parents and d.exists():
        shutil.rmtree(d, ignore_errors=True)
    return n
