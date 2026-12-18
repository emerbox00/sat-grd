from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Alert, AlertEvent, Area, User
from ..schemas import AlertOut, AlertStatusIn, AssignIn, CommentIn
from ..security import current_user, writer
from ..services.alerts import OPEN, TransitionError, change_status
from ..services.audit import audit
from .common import alert_out, get_alert, visible_to

router = APIRouter(prefix="/alerts", tags=["alertas"])


@router.get("", response_model=list[AlertOut])
def list_alerts(area_id: str | None = None, status: str | None = None, level: str | None = None,
                only_open: bool = False, q: str | None = None, limit: int | None = None,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Alert).join(Area).where(Area.org_id == user.org_id, Area.archived.is_(False))
    if q and q.strip():
        # Búsqueda por código (AL-…), título o nombre del área.
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Alert.code.ilike(like), Alert.title.ilike(like), Area.name.ilike(like)))
    if area_id:
        stmt = stmt.where(Alert.area_id == area_id)
    if status:
        stmt = stmt.where(Alert.status == status)
    if level:
        stmt = stmt.where(Alert.level == level)
    if only_open:
        stmt = stmt.where(Alert.status.in_(OPEN))
    out = [alert_out(a) for a in visible_to(db, user, db.scalars(stmt).all(), lambda a: a.area)]
    out = sorted(out, key=lambda a: (-a.priority["puntuacion"], -a.created_at.timestamp()))
    return out[: max(1, min(limit, 200))] if limit else out


@router.get("/{alert_id}", response_model=AlertOut)
def get_one(alert_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    out = alert_out(get_alert(db, user, alert_id), with_events=True)
    if user.guest:
        for e in out.events:
            e.user_name = ""
    return out


@router.post("/{alert_id}/status", response_model=AlertOut)
def set_status(alert_id: str, body: AlertStatusIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    a = get_alert(db, user, alert_id)
    prev = a.status
    try:
        change_status(a, body.status, user.id, user.name, body.comment)
    except TransitionError as exc:
        raise HTTPException(409, str(exc)) from exc
    audit(db, user, "alerta", a.id, "estado", area_id=a.area_id, de=prev, a=body.status, comentario=body.comment)
    db.commit()
    return alert_out(a, with_events=True)


@router.post("/{alert_id}/assign", response_model=AlertOut)
def assign(alert_id: str, body: AssignIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    a = get_alert(db, user, alert_id)
    a.events.append(AlertEvent(action="asignacion", user_id=user.id, user_name=user.name,
                               comment=f"Responsable: {body.assignee} (antes: {a.assignee or 'sin asignar'})"))
    a.assignee = body.assignee
    if a.status == "confirmada":
        change_status(a, "asignada", user.id, user.name, f"Asignada a {body.assignee}")
    audit(db, user, "alerta", a.id, "asignada", area_id=a.area_id, responsable=body.assignee)
    db.commit()
    return alert_out(a, with_events=True)


@router.post("/{alert_id}/comments", response_model=AlertOut)
def comment(alert_id: str, body: CommentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_alert(db, user, alert_id)
    a.events.append(AlertEvent(action="comentario", user_id=user.id, user_name=user.name, comment=body.comment))
    db.commit()
    return alert_out(a, with_events=True)
