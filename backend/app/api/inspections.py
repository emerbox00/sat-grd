"""Inspecciones de campo: se piden desde una alerta, se atienden en CAPTURAR y se cierran en OBSERVAR."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Area, Inspection, Observation, User
from ..security import current_user, writer
from ..services import inspections as svc
from ..services import ledger, mail
from ..services.audit import audit
from .common import can_see, get_alert, hidden_photo, visible_to

router = APIRouter(tags=["inspecciones"])


class InspectionIn(BaseModel):
    instructions: str = Field(default="", max_length=1000)
    radius_m: float = Field(default=100, ge=10, le=5000)
    assignee_id: str | None = None
    due_date: datetime | None = None
    lat: float | None = None
    lon: float | None = None


class ResolveIn(BaseModel):
    outcome: str
    comment: str = Field(default="", max_length=2000)


class CancelIn(BaseModel):
    reason: str = Field(default="", max_length=1000)


def out(db: Session, i: Inspection, with_photos: bool = False) -> dict:
    people = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(
        [x for x in (i.assignee_id, i.created_by, i.closed_by) if x]))).all()}
    d = {"id": i.id, "code": i.code, "area_id": i.area_id, "area_name": i.area.name if i.area else None,
         "area_code": i.area.code if i.area else None, "alert_id": i.alert_id,
         "alert_code": i.alert.code if i.alert else None, "alert_title": i.alert.title if i.alert else None,
         "alert_level": i.alert.level if i.alert else None, "status": i.status, "instructions": i.instructions,
         "lat": i.lat, "lon": i.lon, "radius_m": i.radius_m, "assignee_id": i.assignee_id,
         "assignee_name": people.get(i.assignee_id) if i.assignee_id else None, "due_date": i.due_date,
         "observation_ids": list(i.observation_ids or []), "photo_checks": list(i.photo_checks or []),
         "outcome": i.outcome or None, "outcome_comment": i.outcome_comment or None, "is_simulated": i.is_simulated,
         "created_at": i.created_at, "created_by_name": people.get(i.created_by), "closed_at": i.closed_at,
         "closed_by_name": people.get(i.closed_by) if i.closed_by else None}
    if with_photos and i.observation_ids:
        obs = db.scalars(select(Observation).where(Observation.id.in_(i.observation_ids))).all()
        d["photos"] = [{"observation_id": o.id, "acquisition_date": o.acquisition_date, "received_at": o.received_at,
                        "note": o.notes, "geometry": o.geometry, "gps_accuracy_m": o.gps_accuracy_m,
                        "integrity_flags": o.integrity_flags or [],
                        "evidence": [{"id": e.id, "filename": e.filename, "sha256": e.sha256, "hash_match": e.hash_match,
                                      "content_type": e.content_type} for e in o.evidence]}
                       for o in sorted(obs, key=lambda o: o.acquisition_date)]
    return d


def _masked(user: User, d: dict) -> dict:
    """El acceso de revisión no ve nombres de personas."""
    if user.guest:
        d.update(assignee_id=None, assignee_name=None, created_by_name=None, closed_by_name=None)
    return d


def get_inspection(db: Session, user: User, iid: str) -> Inspection:
    i = db.get(Inspection, iid)
    if i is None or not can_see(db, user, i.area):
        raise HTTPException(404, "Inspección no encontrada")
    return i


def _notify_assignee(db: Session, i: Inspection, assignee: User, by: User) -> None:
    url = f"{settings.public_url.rstrip('/')}/captura"
    text = (f"Hola {assignee.name},\n\n{by.name} le pidió una inspección de campo en {i.area.name} ({i.area.code}).\n\n"
            f"Alerta: {i.alert.title if i.alert else '—'}\n"
            f"Punto: {i.lat:.6f}, {i.lon:.6f} (radio de {i.radius_m:g} m)\n"
            + (f"Fecha límite: {i.due_date.date().isoformat()}\n" if i.due_date else "")
            + (f"Instrucciones: {i.instructions}\n" if i.instructions else "")
            + f"\nAbra CAPTURAR, elija la inspección {i.code} y tome las fotos desde el sitio: {url}\n\n"
              "Vaya solo si es seguro hacerlo.")
    mail.send(db, org_id=i.area.org_id, to=assignee.email, to_name=assignee.name, kind="inspeccion",
              subject=f"SAT-GRD · Inspección {i.code} en {i.area.name}", text=text, user_id=assignee.id,
              area_id=i.area_id)


@router.post("/alerts/{alert_id}/inspections", status_code=201)
def request_inspection(alert_id: str, body: InspectionIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    alert = get_alert(db, user, alert_id)
    assignee = None
    if body.assignee_id:
        assignee = db.get(User, body.assignee_id)
        if assignee is None or assignee.org_id != user.org_id or not assignee.active:
            raise HTTPException(422, "La persona asignada no existe en su organización")
        if not assignee.roles & {"capturador", "administrador"}:
            raise HTTPException(422, "La persona asignada necesita el rol de capturador para tomar las fotos")
    try:
        i = svc.create(db, alert, user, body.instructions, body.radius_m, assignee, body.due_date, body.lat, body.lon)
    except svc.InspectionError as exc:
        raise HTTPException(409, str(exc)) from exc
    audit(db, user, "inspeccion", i.id, "solicitada", area_id=i.area_id, alerta=alert.code,
          asignada=assignee.email if assignee else None)
    if assignee is not None and assignee.id != user.id:
        _notify_assignee(db, i, assignee, user)
    db.commit()
    return out(db, i)


@router.get("/inspections")
def list_inspections(area_id: str | None = None, alert_id: str | None = None, status: str | None = None,
                     mine: bool = False, open_only: bool = False, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """`mine`: las asignadas a quien consulta o sin asignar (lo que CAPTURAR le ofrece)."""
    stmt = select(Inspection).join(Area).where(Area.org_id == user.org_id, Area.archived.is_(False))
    if area_id:
        stmt = stmt.where(Inspection.area_id == area_id)
    if alert_id:
        stmt = stmt.where(Inspection.alert_id == alert_id)
    if status:
        stmt = stmt.where(Inspection.status == status)
    if open_only:
        stmt = stmt.where(Inspection.status.in_(["pendiente", "con_fotos"]))
    if mine:
        stmt = stmt.where(or_(Inspection.assignee_id == user.id, Inspection.assignee_id.is_(None)))
    rows = db.scalars(stmt.order_by(Inspection.created_at.desc())).all()
    return [_masked(user, out(db, i)) for i in visible_to(db, user, rows, lambda i: i.area)]


@router.get("/inspections/{iid}")
def get_one(iid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    i = get_inspection(db, user, iid)
    d = _masked(user, out(db, i, with_photos=True))
    if user.guest and d.get("photos"):
        hide = {o.id for o in db.scalars(select(Observation).where(Observation.id.in_(i.observation_ids))).all()
                if hidden_photo(db, user, i.area, o)}
        d["photos"] = [p for p in d["photos"] if p["observation_id"] not in hide]
    return d


@router.post("/inspections/{iid}/resolve")
def resolve(iid: str, body: ResolveIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    i = get_inspection(db, user, iid)
    try:
        svc.resolve(db, i, user, body.outcome, body.comment)
    except svc.InspectionError as exc:
        raise HTTPException(409, str(exc)) from exc
    audit(db, user, "inspeccion", i.id, "resuelta", area_id=i.area_id, resultado=body.outcome)
    db.commit()
    return out(db, i, with_photos=True)


@router.post("/inspections/{iid}/cancel")
def cancel(iid: str, body: CancelIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    i = get_inspection(db, user, iid)
    try:
        svc.cancel(db, i, user, body.reason)
    except svc.InspectionError as exc:
        raise HTTPException(409, str(exc)) from exc
    audit(db, user, "inspeccion", i.id, "cancelada", area_id=i.area_id)
    db.commit()
    return out(db, i)


@router.get("/inspectors")
def inspectors(user: User = Depends(writer), db: Session = Depends(get_db)):
    """Personas de la organización que pueden atender una inspección (rol de capturador)."""
    rows = db.scalars(select(User).where(User.org_id == user.org_id, User.active.is_(True)).order_by(User.name)).all()
    return [{"id": u.id, "name": u.name} for u in rows if u.roles & {"capturador", "administrador"}]


__all__ = ["router", "get_inspection", "ledger"]
