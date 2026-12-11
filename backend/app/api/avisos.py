"""Avisos (contactos, boletines, WhatsApp), eventos ocurridos, calibración de umbrales y mapa de riesgo."""
from __future__ import annotations

from datetime import date as Date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
import re

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (CONTACT_ROLES, EVENT_KINDS, AreaContact, DisasterEvent, Notice, Observation, User, utcnow)
from ..security import current_user, writer
from ..services import calibration, notices
from ..services.audit import audit
from .common import get_area

router = APIRouter(tags=["avisos"])
LEVELS = ("inmediata", "prioritaria", "programada")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


# --------------------------------------------------------------------------- contactos

class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    role: str = "otro"
    email: str | None = Field(None, max_length=254)
    phone: str = Field("", max_length=30)
    min_level: str = "prioritaria"
    consent: bool
    consent_note: str = Field("", max_length=1000)


def _contact_out(c: AreaContact) -> dict:
    return {"id": c.id, "name": c.name, "role": c.role, "email": c.email, "phone": c.phone, "min_level": c.min_level,
            "consent": c.consent, "consent_note": c.consent_note,
            "consent_at": c.consent_at.isoformat() + "Z" if c.consent_at else None, "active": c.active,
            "unsubscribed_at": c.unsubscribed_at.isoformat() + "Z" if c.unsubscribed_at else None}


def _check(body: ContactIn) -> None:
    if body.role not in CONTACT_ROLES:
        raise HTTPException(422, f"Rol desconocido: {body.role}")
    if body.min_level not in LEVELS:
        raise HTTPException(422, f"Nivel desconocido: {body.min_level}")
    if body.email and not EMAIL.fullmatch(body.email.strip()):
        raise HTTPException(422, "El correo no parece válido")
    if not body.email and not body.phone.strip():
        raise HTTPException(422, "Indique un correo o un teléfono")
    if not body.consent:
        raise HTTPException(422, "Sin el consentimiento de la persona no se pueden guardar sus datos para avisarle")


@router.get("/areas/{area_id}/contactos")
def contacts(area_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = db.scalars(select(AreaContact).where(AreaContact.area_id == area.id).order_by(AreaContact.created_at)).all()
    return [_contact_out(c) for c in rows]


@router.post("/areas/{area_id}/contactos", status_code=201)
def add_contact(area_id: str, body: ContactIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    _check(body)
    c = AreaContact(area_id=area.id, name=body.name.strip(), role=body.role, email=(body.email or "").strip().lower(),
                    phone=body.phone.strip(), min_level=body.min_level, consent=True, consent_note=body.consent_note,
                    consent_at=utcnow(), token=notices.new_token(), created_by=user.id)
    db.add(c)
    db.flush()
    audit(db, user, "contacto", c.id, "creado", area_id=area.id, rol=c.role, nivel=c.min_level)
    db.commit()
    return _contact_out(c)


def _get_contact(db: Session, user: User, cid: str) -> AreaContact:
    c = db.get(AreaContact, cid)
    if c is None:
        raise HTTPException(404, "Contacto no encontrado")
    get_area(db, user, c.area_id)
    return c


@router.put("/contactos/{cid}")
def edit_contact(cid: str, body: ContactIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    c = _get_contact(db, user, cid)
    _check(body)
    c.name, c.role, c.email, c.phone = body.name.strip(), body.role, (body.email or "").strip().lower(), body.phone.strip()
    c.min_level, c.consent_note = body.min_level, body.consent_note
    audit(db, user, "contacto", c.id, "editado", area_id=c.area_id)
    db.commit()
    return _contact_out(c)


@router.delete("/contactos/{cid}", status_code=204)
def delete_contact(cid: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Se borran sus datos personales; queda solo el registro de auditoría sin ellos."""
    c = _get_contact(db, user, cid)
    audit(db, user, "contacto", c.id, "eliminado", area_id=c.area_id)
    db.delete(c)
    db.commit()


# --------------------------------------------------------------------------- avisos y boletín

def _notice_out(n: Notice, contacts: list[AreaContact] | None = None) -> dict:
    out = {"id": n.id, "level": n.level, "title": n.title, "trigger": n.trigger, "emails_sent": n.emails_sent,
           "emails_failed": n.emails_failed, "created_at": n.created_at.isoformat() + "Z",
           "url": notices.bulletin_url(n.token), "pdf": notices.bulletin_url(n.token, True)}
    if contacts is not None:
        txt = notices.whatsapp_text(n.bulletin, n.token)
        out["whatsapp_texto"] = txt
        out["whatsapp"] = [{"contacto": c.name, "rol": c.role, "enlace": notices.whatsapp_link(c.phone, txt)}
                           for c in contacts if c.phone and c.active and c.consent]
    return out


@router.get("/areas/{area_id}/avisos")
def area_notices(area_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = db.scalars(select(Notice).where(Notice.area_id == area.id).order_by(Notice.created_at.desc()).limit(50)).all()
    cs = db.scalars(select(AreaContact).where(AreaContact.area_id == area.id)).all()
    from ..services import mail

    ok, why = mail.configured()
    return {"avisos": [_notice_out(n, cs if i == 0 else None) for i, n in enumerate(rows)],
            "correo_configurado": ok, "correo_detalle": why}


@router.get("/areas/{area_id}/boletin/vista")
def preview(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """El boletín como quedaría hoy, sin emitirlo."""
    area = get_area(db, user, area_id)
    return notices.build_bulletin(db, area)


class IssueIn(BaseModel):
    confirm: bool


@router.post("/areas/{area_id}/avisos", status_code=201)
def issue(area_id: str, body: IssueIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Emite el boletín de hoy y lo envía por correo a los contactos que corresponden a su nivel."""
    if not body.confirm:
        raise HTTPException(422, "Confirme el envío")
    area = get_area(db, user, area_id)
    n = notices.issue(db, area, user, "manual")
    audit(db, user, "aviso", n.id, "emitido", area_id=area.id, nivel=n.level, correos=n.emails_sent)
    db.commit()
    cs = db.scalars(select(AreaContact).where(AreaContact.area_id == area.id)).all()
    return _notice_out(n, cs)


def _public_notice(db: Session, token: str) -> Notice:
    n = db.scalars(select(Notice).where(Notice.token == token)).first()
    if n is None:
        raise HTTPException(404, "Boletín no encontrado")
    return n


@router.get("/public/boletin/{token}.pdf")
def bulletin_pdf(token: str, db: Session = Depends(get_db)):
    n = _public_notice(db, token)
    return Response(notices.render_pdf(n.bulletin), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="boletin_{n.created_at:%Y%m%d}.pdf"'})


@router.get("/public/boletin/{token}", response_class=HTMLResponse)
def bulletin_html(token: str, db: Session = Depends(get_db)):
    n = _public_notice(db, token)
    return HTMLResponse(notices.render_html(n.bulletin, n.token))


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><meta name='viewport' "
                        f"content='width=device-width,initial-scale=1'><title>{title}</title><style>body{{font-family:"
                        f"system-ui,sans-serif;max-width:560px;margin:40px auto;padding:0 16px;line-height:1.5}}"
                        f"button{{font-size:1rem;padding:10px 16px}}</style></head><body>{body}</body></html>")


@router.get("/public/avisos/baja/{token}", response_class=HTMLResponse)
def unsubscribe_page(token: str, db: Session = Depends(get_db)):
    c = db.scalars(select(AreaContact).where(AreaContact.token == token)).first()
    if c is None:
        return _page("Enlace no válido", "<h1>Enlace no válido</h1><p>Este enlace ya no existe.</p>")
    if not c.active:
        return _page("Ya no recibe avisos", "<h1>Ya no recibe avisos</h1><p>Sus avisos de esta área ya estaban desactivados.</p>")
    return _page("Dejar de recibir avisos",
                 "<h1>Dejar de recibir avisos</h1><p>Si confirma, no le llegarán más avisos de esta área de SAT-GRD.</p>"
                 "<form method='post'><button type='submit'>Sí, no quiero recibir más avisos</button></form>")


@router.post("/public/avisos/baja/{token}", response_class=HTMLResponse)
def unsubscribe(token: str, db: Session = Depends(get_db)):
    c = db.scalars(select(AreaContact).where(AreaContact.token == token)).first()
    if c is None:
        return _page("Enlace no válido", "<h1>Enlace no válido</h1>")
    c.active, c.unsubscribed_at = False, utcnow()
    db.commit()
    return _page("Listo", "<h1>Listo</h1><p>No recibirá más avisos de esta área.</p>")


# --------------------------------------------------------------------------- eventos ocurridos

class EventIn(BaseModel):
    occurred_on: Date
    kind: str
    description: str = Field("", max_length=4000)
    people: int = Field(0, ge=0)
    families: int = Field(0, ge=0)
    deaths: int = Field(0, ge=0)
    houses_destroyed: int = Field(0, ge=0)
    houses_damaged: int = Field(0, ge=0)


def _event_out(e: DisasterEvent) -> dict:
    return {"id": e.id, "occurred_on": e.occurred_on.isoformat(), "kind": e.kind, "origin": e.origin,
            "status": e.status, "description": e.description, "people": e.people, "families": e.families,
            "deaths": e.deaths, "houses_destroyed": e.houses_destroyed, "houses_damaged": e.houses_damaged,
            "external_code": e.external_code, "reviewed_at": e.reviewed_at.isoformat() + "Z" if e.reviewed_at else None}


@router.get("/areas/{area_id}/eventos")
def events(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = db.scalars(select(DisasterEvent).where(DisasterEvent.area_id == area.id)
                      .order_by(DisasterEvent.occurred_on.desc())).all()
    return [_event_out(e) for e in rows]


@router.post("/areas/{area_id}/eventos", status_code=201)
def add_event(area_id: str, body: EventIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    if body.kind not in EVENT_KINDS:
        raise HTTPException(422, f"Tipo de evento desconocido: {body.kind}")
    if body.occurred_on > utcnow().date():
        raise HTTPException(422, "La fecha no puede ser futura")
    if db.scalars(select(DisasterEvent).where(DisasterEvent.area_id == area.id, DisasterEvent.origin == "comunidad",
                                              DisasterEvent.occurred_on == body.occurred_on,
                                              DisasterEvent.kind == body.kind)).first():
        raise HTTPException(409, "Ya hay un evento de ese tipo en esa fecha")
    # Lo que reporta una persona del equipo queda confirmado: lo vio o lo verificó.
    e = DisasterEvent(area_id=area.id, origin="comunidad", status="confirmado", created_by=user.id,
                      reviewed_by=user.id, reviewed_at=utcnow(), **body.model_dump())
    db.add(e)
    db.flush()
    audit(db, user, "evento", e.id, "registrado", area_id=area.id, tipo=e.kind, fecha=e.occurred_on.isoformat())
    db.commit()
    return _event_out(e)


@router.post("/areas/{area_id}/eventos/ungrd")
def import_ungrd(area_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    try:
        r = calibration.import_ungrd(db, area, user)
    except Exception as exc:  # noqa: BLE001 - la fuente externa puede fallar
        raise HTTPException(502, f"No se pudo consultar la UNGRD: {exc}") from exc
    db.commit()
    return r


class ReviewIn(BaseModel):
    status: str


@router.post("/eventos/{eid}/revision")
def review(eid: str, body: ReviewIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    e = db.get(DisasterEvent, eid)
    if e is None:
        raise HTTPException(404, "Evento no encontrado")
    get_area(db, user, e.area_id)
    if body.status not in ("confirmado", "descartado", "propuesto"):
        raise HTTPException(422, "Estado no válido")
    before = e.status
    e.status, e.reviewed_by, e.reviewed_at = body.status, user.id, utcnow()
    audit(db, user, "evento", e.id, "revisado", area_id=e.area_id, antes=before, despues=body.status)
    db.commit()
    return _event_out(e)


@router.delete("/eventos/{eid}", status_code=204)
def delete_event(eid: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    e = db.get(DisasterEvent, eid)
    if e is None:
        raise HTTPException(404, "Evento no encontrado")
    get_area(db, user, e.area_id)
    if e.origin != "comunidad":
        raise HTTPException(422, "Los eventos de la UNGRD no se borran: se descartan")
    audit(db, user, "evento", e.id, "eliminado", area_id=e.area_id)
    db.delete(e)
    db.commit()


# --------------------------------------------------------------------------- calibración

@router.get("/areas/{area_id}/calibracion")
def calibrate(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    out = calibration.calibrate(db, area)
    db.commit()   # cachés del clima
    return out


class ApplyIn(BaseModel):
    indicator_code: str
    threshold: float = Field(gt=0, lt=100)
    confirm: bool
    reason: str = Field("", max_length=2000)


@router.post("/areas/{area_id}/calibracion/aplicar")
def apply(area_id: str, body: ApplyIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    if not body.confirm:
        raise HTTPException(422, "Confirme el cambio de umbral")
    if body.indicator_code not in (area.indicators or []):
        raise HTTPException(422, "El indicador no está activado para esta área")
    rule = calibration.apply_threshold(db, area, user, body.indicator_code, body.threshold,
                                       body.reason or "Umbral calibrado con los eventos confirmados del área")
    db.commit()
    return {"rule_id": rule.id, "threshold": rule.threshold}


# --------------------------------------------------------------------------- mapa de riesgo

LAYER_VARS = {"agua": "agua_ha", "agua_radar": "agua_radar_ha", "quemado": "area_quemada_ha",
              "suelo": "suelo_desnudo_pct"}


@router.get("/areas/{area_id}/mapa-riesgo")
def risk_map(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Capas para el mapa de riesgo: extensión de agua (la última y la mayor registrada), quemas y suelo desnudo
    detectados por satélite, la franja de ronda hídrica y las edificaciones expuestas como puntos."""
    from ..services.indicators import is_valid

    area = get_area(db, user, area_id)
    layers: dict = {}
    for key, var in LAYER_VARS.items():
        obs = [o for o in db.scalars(select(Observation).where(
            Observation.area_id == area.id, Observation.variable == var, Observation.superseded.is_(False),
            Observation.geometry.isnot(None)).order_by(Observation.acquisition_date)).all() if is_valid(o)[0]]
        if not obs:
            continue

        def item(o):
            return {"fecha": o.acquisition_date.isoformat(), "valor": o.value, "unidad": o.unit, "geometry": o.geometry,
                    "observacion": o.id}
        entry = {"ultima": item(obs[-1]), "registros": len(obs)}
        if var != "suelo_desnudo_pct":
            mx = max(obs, key=lambda o: o.value or 0)
            if mx.id != obs[-1].id:
                entry["maxima"] = item(mx)
        if key == "quemado":
            pos = [o for o in obs if (o.value or 0) > 0]
            entry["ultima"] = item(pos[-1]) if pos else entry["ultima"]
        layers[key] = entry
    ex = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.variable == "exposicion",
                                              Observation.superseded.is_(False))
                    .order_by(Observation.acquisition_date.desc()).limit(1)).first()
    if ex is not None:
        d = ex.details or {}
        layers["edificaciones"] = {"puntos": d.get("puntos_edificaciones") or [], "recortados": d.get("puntos_recortados"),
                                   "fecha": ex.acquisition_date.isoformat(), "ronda_m": d.get("ronda_m"),
                                   "ladera_grados": d.get("ladera_grados")}
        if d.get("franja_ronda"):
            layers["ronda"] = {"geometry": d["franja_ronda"], "ronda_m": d.get("ronda_m")}
        if d.get("servicios"):
            layers["servicios"] = [s for s in d["servicios"] if s.get("lat") is not None]
    return {"area": area.geometry, "capas": layers}
