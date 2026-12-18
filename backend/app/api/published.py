"""Expedientes publicados.

Publicar congela el expediente firmado de un área tal como está en ese momento (ZIP con JSON, PDF y evidencias)
y lo deja disponible sin cuenta para VERIFICAR. La copia no cambia aunque el área siga recibiendo datos.
Retirar un expediente lo saca del listado y del enlace público; el registro de que existió se conserva.
"""
from __future__ import annotations

import io
import json
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import PublishedCase, User, utcnow
from ..security import current_user, writer
from ..services import expediente as exp
from ..services import storage
from ..services.audit import audit
from ..services import dossier
from ..services import expediente_pdf as xpdf
from .common import get_area

router = APIRouter(tags=["expedientes publicados"])


def _ots_key(slug: str) -> str:
    return f"ots/{slug}"


def _save_ots(db: Session, slug: str, ots: bytes) -> None:
    from ..models import Blob
    db.merge(Blob(key=_ots_key(slug), content=ots, size_bytes=len(ots), created_at=datetime.utcnow()))


def _out(p: PublishedCase, private: bool = False) -> dict:
    d = {"slug": p.slug, "area_codigo": p.area_code, "area_nombre": p.area_name, "dominio": p.area_domain,
         "simulado": p.simulated, "generado_en": p.generated_at, "registros": p.entries, "evidencias": p.evidences,
         "cabeza": p.chain_head, "zip_sha256": p.zip_sha256, "bytes": p.zip_bytes, "nota": p.note,
         "publicado_por": p.published_by_name, "publicado_en": p.published_at.isoformat() + "Z",
         "retirado_en": p.withdrawn_at.isoformat() + "Z" if p.withdrawn_at else None}
    if private:
        d.update(id=p.id, area_id=p.area_id, motivo_retiro=p.withdrawn_reason)
    return d


class PublishIn(BaseModel):
    nota: str = Field(default="", max_length=500)
    confirmo_revision: bool = False


@router.post("/areas/{area_id}/publicaciones", status_code=201)
def publish(area_id: str, body: PublishIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    if not body.confirmo_revision:
        raise HTTPException(422, "Confirme que revisó las fotos y los datos antes de publicarlos")
    area = get_area(db, user, area_id)
    with exp.ONE:
        try:
            return _publish(db, area, body, user)
        finally:
            exp.free_memory()


def _publish(db: Session, area, body: PublishIn, user: User) -> dict:
    day = datetime.utcnow().strftime("%Y%m%d")
    base = f"{area.code}-{day}"
    n = db.query(PublishedCase).filter(PublishedCase.slug.like(f"{base}%")).count()
    slug = base if n == 0 else f"{base}-{n + 1}"
    tl = exp.timelapse_for(db, area)
    doc = exp.build(db, area, user.role, tl)
    ots, info = dossier.timestamp(exp.json_bytes(doc))
    pdf = xpdf.render(db, area, doc, info, slug=slug)
    exp.free_memory()
    if ots:
        _save_ots(db, slug, ots)
    n_ev = sum(1 for e in doc["cadena"]["entradas"] if e["tipo"] == "evidencia")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "expediente.zip"
        exp.write_zip(path, db, area, user.role, pdf, doc, ots, tl)
        size = path.stat().st_size
        rel, digest = storage.save_file(area.org_id, "publicados", path, ".zip", db)
    p = PublishedCase(slug=slug, org_id=area.org_id, area_id=area.id, area_code=area.code, area_name=area.name,
                      area_domain=area.domain, simulated=area.is_simulated, generated_at=doc["generado_en"],
                      entries=len(doc["cadena"]["entradas"]), evidences=n_ev, chain_head=doc["cadena"]["cabeza"],
                      zip_sha256=digest, zip_bytes=size, storage_path=rel, note=body.nota.strip(),
                      published_by=user.id, published_by_name=user.name)
    db.add(p)
    db.flush()
    audit(db, user, "publicacion", p.id, "publicado", area_id=area.id, slug=slug, cabeza=p.chain_head, zip_sha256=digest)
    db.commit()
    return _out(p, private=True)


@router.get("/areas/{area_id}/publicaciones")
def area_publications(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = db.scalars(select(PublishedCase).where(PublishedCase.area_id == area.id)
                      .order_by(PublishedCase.published_at.desc())).all()
    return [_out(p, private=True) for p in rows]


class WithdrawIn(BaseModel):
    motivo: str = Field(min_length=3, max_length=500)


@router.post("/publicaciones/{slug}/retirar")
def withdraw(slug: str, body: WithdrawIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    p = db.scalars(select(PublishedCase).where(PublishedCase.slug == slug)).first()
    if p is None or p.org_id != user.org_id:
        raise HTTPException(404, "Expediente publicado no encontrado")
    if p.withdrawn_at:
        raise HTTPException(409, "Ya estaba retirado")
    p.withdrawn_at, p.withdrawn_reason = utcnow(), body.motivo.strip()
    audit(db, user, "publicacion", p.id, "retirado", area_id=p.area_id, slug=slug, motivo=p.withdrawn_reason)
    db.commit()
    return _out(p, private=True)


# ---------------------------------------------------------------- acceso público, sin cuenta

@router.get("/public/expedientes")
def public_list(q: str = Query("", max_length=100), db: Session = Depends(get_db)):
    stmt = select(PublishedCase).where(PublishedCase.withdrawn_at.is_(None))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(PublishedCase.area_name.ilike(like), PublishedCase.area_code.ilike(like),
                              PublishedCase.slug.ilike(like)))
    rows = db.scalars(stmt.order_by(PublishedCase.published_at.desc()).limit(200)).all()
    return [_out(p) for p in rows]


def _public(db: Session, slug: str) -> PublishedCase:
    p = db.scalars(select(PublishedCase).where(PublishedCase.slug == slug)).first()
    if p is None:
        raise HTTPException(404, "No existe un expediente publicado con ese identificador")
    if p.withdrawn_at:
        raise HTTPException(410, f"Este expediente fue retirado el {p.withdrawn_at:%Y-%m-%d}: {p.withdrawn_reason}")
    return p


@router.get("/public/expedientes/{slug}")
def public_meta(slug: str, db: Session = Depends(get_db)):
    return _out(_public(db, slug))


@router.get("/public/expedientes/{slug}/expediente.zip")
def public_zip(slug: str, db: Session = Depends(get_db)):
    p = _public(db, slug)
    path = storage.local_file(p.storage_path)
    if path is None:
        raise HTTPException(404, "El archivo del expediente no está disponible")
    if storage.file_sha256(path) != p.zip_sha256:
        raise HTTPException(500, "El archivo guardado no coincide con el que se publicó")
    return FileResponse(path, media_type="application/zip", filename=f"{p.slug}_expediente.zip",
                        headers={"Cache-Control": "public, max-age=3600"})


@router.get("/public/expedientes/{slug}/expediente.json.ots")
def public_ots(slug: str, db: Session = Depends(get_db)):
    """Sello de tiempo del expediente publicado. Mientras esté pendiente, como máximo una vez por hora se pide a
    los calendarios la confirmación en Bitcoin y se guarda la versión completa."""
    from ..models import Blob

    p = _public(db, slug)
    b = db.get(Blob, _ots_key(p.slug))
    if b is None:
        raise HTTPException(404, "Este expediente no tiene sello de tiempo")
    data, state = b.content, "pendiente"
    if BITCOIN_TAG in data:
        state = "confirmado"
    elif datetime.utcnow() - (b.created_at or datetime.utcnow()) > timedelta(hours=1):
        try:
            new, done = dossier.upgrade_timestamp(data)
            state = "confirmado" if done else "pendiente"
            _save_ots(db, p.slug, new)
            db.commit()
            data = new
        except Exception:  # noqa: BLE001 - si el calendario falla se entrega el sello que hay
            pass
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{p.slug}_expediente.json.ots"',
                             "X-Sello": state, "Access-Control-Expose-Headers": "X-Sello", "Cache-Control": "no-store"})


BITCOIN_TAG = bytes.fromhex("0588960d73d71901")


def zip_json(data: bytes) -> dict:
    """Para pruebas: el expediente.json dentro de un ZIP publicado."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return json.loads(z.read("expediente.json"))
