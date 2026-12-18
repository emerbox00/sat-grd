"""Anomalías estacionales, sellos de la cadena, timelapse, análisis mensual automático, correos y tareas."""
from __future__ import annotations

import hmac
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import AreaSubscription, MonthlyRun, Notification, Observation, User, utcnow
from ..security import admin_only, current_user, writer
from ..services import anchors, mail, monthly, scheduler, seasonal, timelapse
from ..services.audit import audit
from ..services.indicators import is_valid
from .common import get_area

router = APIRouter(tags=["monitoreo"])


# ------------------------------------------------------------------ anomalías por estacionalidad

@router.get("/areas/{area_id}/anomalias")
def anomalies(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.superseded.is_(False),
                                               Observation.variable.in_(list(seasonal.FLOORS)))
                     .order_by(Observation.acquisition_date)).all()
    out = []
    for var in seasonal.FLOORS:
        pts = [(o.acquisition_date, o.value, o.id) for o in obs if o.variable == var and o.value is not None and is_valid(o)[0]]
        if not pts:
            continue
        label, unit = monthly.LABELS[var]
        rows = seasonal.evaluate(var, pts)
        for r in rows:
            r.pop("ref_ids", None)
        out.append({"variable": var, "etiqueta": label, "unidad": unit.strip(), "indicador": seasonal.INDICATOR[var],
                    "meses": rows, "ultimo": rows[-1], "frase": seasonal.sentence(label, unit, rows[-1], var)})
    return {"metodo": seasonal.METHOD, "umbral_inusual": seasonal.Z_UNUSUAL, "umbral_muy_inusual": seasonal.Z_VERY,
            "variables": out}


# ------------------------------------------------------------------ sellos de la cadena

@router.get("/areas/{area_id}/sellos")
def seals(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return anchors.stats(db, get_area(db, user, area_id).id)


@router.post("/areas/{area_id}/sellos")
def seal_now(area_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    r = anchors.seal_area(db, area, force=True)
    audit(db, user, "sello", area.id, "solicitado", area_id=area.id, resultado=r.get("estado"))
    db.commit()
    if r["estado"] == "no_disponible":
        raise HTTPException(503, "Ningún calendario de OpenTimestamps respondió; se intentará en la próxima pasada. "
                                 + r.get("detalle", ""))
    return {**r, **anchors.stats(db, area.id)}


# ------------------------------------------------------------------ timelapse

@router.get("/areas/{area_id}/timelapse/info")
def timelapse_info(area_id: str, fuente: str = "optico", max_nubes: float = Query(40, ge=0, le=100),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    try:
        fr = timelapse.frames_for(db, area, fuente, max_nubes)
    except timelapse.TimelapseError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"cuadros": len(fr), "desde": fr[0].when if fr else None, "hasta": fr[-1].when if fr else None,
            "mp4": timelapse.ffmpeg_exe() is not None}


@router.get("/areas/{area_id}/timelapse")
def timelapse_file(area_id: str, formato: str = "gif", fuente: str = "optico", ms: int = Query(700, ge=150, le=3000),
                   max_nubes: float = Query(40, ge=0, le=100), user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    if user.guest and formato != "gif":
        raise HTTPException(403, "El acceso de revisión puede ver el timelapse, pero no preparar videos")
    try:
        r = timelapse.build(db, area, formato, fuente, ms, max_nubes)
    except timelapse.TimelapseError as exc:
        raise HTTPException(422, str(exc)) from exc
    audit(db, user, "exportacion", area.id, f"timelapse_{formato}", area_id=area.id, cuadros=len(r.frames),
          sha256=r.sha256)
    db.commit()
    mime = "image/gif" if formato == "gif" else "video/mp4"
    return Response(r.data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{area.code}_timelapse.{formato}"', "X-SHA256": r.sha256,
        "X-Cuadros": str(len(r.frames))})


# ------------------------------------------------------------------ análisis mensual automático

class MonthlyIn(BaseModel):
    activo: bool


def _monthly_out(db: Session, area, user: User) -> dict:
    sub = db.scalars(select(AreaSubscription).where(AreaSubscription.area_id == area.id,
                                                    AreaSubscription.user_id == user.id)).first()
    runs = db.scalars(select(MonthlyRun).where(MonthlyRun.area_id == area.id)
                      .order_by(MonthlyRun.started_at.desc()).limit(6)).all()
    ok, why = mail.configured()
    mine = db.scalars(select(Notification).where(Notification.area_id == area.id, Notification.user_id == user.id,
                                                 Notification.kind == "informe_mensual")
                      .order_by(Notification.created_at.desc()).limit(1)).first()
    return {"activo": bool(sub and sub.active), "correo": user.email,
            "puede_activar": bool(user.roles & {"observador", "administrador"}),
            "suscriptores": len(monthly.subscribers(db, area.id)), "proxima": monthly.next_run(),
            "dia_del_mes": settings.monthly_day, "correo_configurado": ok, "correo_detalle": why,
            "analisis": monthly.analyses_for(db, area),
            "ejecuciones": [{"id": r.id, "periodo": r.period, "estado": r.status, "mensaje": r.message,
                             "inicio": r.started_at, "fin": r.finished_at,
                             "escenas_nuevas": len((r.summary or {}).get("escenas_nuevas") or []),
                             "alertas_nuevas": len((r.summary or {}).get("alertas_nuevas") or [])} for r in runs],
            "ultimo_aviso": {"asunto": mine.subject, "estado": mine.status, "detalle": mine.detail,
                             "fecha": mine.created_at, "id": mine.id} if mine else None}


@router.get("/areas/{area_id}/mensual")
def monthly_status(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _monthly_out(db, get_area(db, user, area_id), user)


@router.put("/areas/{area_id}/mensual")
def monthly_toggle(area_id: str, body: MonthlyIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    sub = db.scalars(select(AreaSubscription).where(AreaSubscription.area_id == area.id,
                                                    AreaSubscription.user_id == user.id)).first()
    if sub is None:
        sub = AreaSubscription(area_id=area.id, user_id=user.id, active=body.activo)
        db.add(sub)
    else:
        sub.active, sub.updated_at = body.activo, utcnow()
    audit(db, user, "analisis_mensual", area.id, "activado" if body.activo else "desactivado", area_id=area.id,
          correo=user.email)
    db.commit()
    return _monthly_out(db, area, user)


@router.post("/areas/{area_id}/mensual/ejecutar", status_code=202)
def monthly_run_now(area_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Corre ya el análisis del mes en curso (en segundo plano) y envía el aviso a los suscriptores."""
    import threading

    from ..db import SessionLocal

    area = get_area(db, user, area_id)
    if not monthly.subscribers(db, area.id):
        raise HTTPException(409, "Active primero el análisis mensual: el aviso se envía a quienes lo activaron")
    running = db.scalars(select(MonthlyRun).where(MonthlyRun.area_id == area.id, MonthlyRun.status == "en_curso")).first()
    if running and running.started_at > utcnow() - timedelta(hours=3):
        raise HTTPException(409, "Ya hay un análisis mensual en curso para esta área")
    audit(db, user, "analisis_mensual", area.id, "ejecutado_a_mano", area_id=area.id)
    db.commit()

    def work(aid: str) -> None:
        with SessionLocal() as s:
            a = s.get(type(area), aid)
            try:
                monthly.run_area(s, a, manual=True)
            except RuntimeError:
                pass

    threading.Thread(target=work, args=(area.id,), name=f"mensual-{area.code}", daemon=True).start()
    return {"estado": "en_cola"}


# ------------------------------------------------------------------ bandeja de correos

@router.get("/notificaciones")
def notifications(area_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Cada persona ve sus propios avisos; la administración ve los de toda la organización."""
    stmt = select(Notification).where(Notification.org_id == user.org_id)
    if "administrador" not in user.roles:
        stmt = stmt.where(Notification.user_id == user.id)
    if area_id:
        stmt = stmt.where(Notification.area_id == area_id)
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(100)).all()
    return [{"id": n.id, "tipo": n.kind, "periodo": n.period, "para": n.to_email, "asunto": n.subject,
             "texto": n.body_text, "estado": n.status, "detalle": n.detail, "creado": n.created_at,
             "enviado": n.sent_at, "area_id": n.area_id} for n in rows]


@router.post("/notificaciones/prueba")
def test_mail(user: User = Depends(writer), db: Session = Depends(get_db)):
    n = mail.send(db, org_id=user.org_id, to=user.email, to_name=user.name, kind="prueba",
                  subject="SAT-GRD · correo de prueba",
                  text=f"Hola {user.name},\n\nEste es un correo de prueba de {settings.instance_name}. Si lo recibe, los "
                       "avisos del análisis mensual y de las inspecciones le llegarán a esta dirección.", user_id=user.id)
    db.commit()
    return {"estado": n.status, "detalle": n.detail, "para": n.to_email}


# ------------------------------------------------------------------ tareas programadas

@router.post("/tareas/ejecutar", status_code=202)
def run_tasks(x_cron_token: str | None = Header(default=None)):
    """Despierta el servidor y pide una pasada del programador. Requiere CRON_TOKEN configurado."""
    if not settings.cron_token:
        raise HTTPException(503, "CRON_TOKEN no está configurado en el servidor")
    if not x_cron_token or not hmac.compare_digest(x_cron_token, settings.cron_token):
        raise HTTPException(401, "Token no válido")
    started = scheduler.tick_in_background()
    return {"estado": "iniciada" if started else "ya_en_curso"}


@router.get("/tareas/estado")
def tasks_state(_: User = Depends(admin_only)):
    ok, why = mail.configured()
    return {**scheduler.STATE, "programador_activo": settings.scheduler_enabled,
            "intervalo_min": settings.scheduler_interval_min, "cron_configurado": bool(settings.cron_token),
            "correo_configurado": ok, "correo_detalle": why}
