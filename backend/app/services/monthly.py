"""Análisis mensual automático de un área y aviso por correo a quienes lo activaron.

Cada mes (desde el día MONTHLY_DAY) el programador revisa las áreas con al menos una suscripción activa:
1. Corre el análisis del pasado solo para lo que falta (las escenas ya analizadas no se repiten), con los análisis
   que el área ya usa o, si no tiene ninguno, los de su tipo.
2. Evalúa si el último valor de cada variable es normal para la época del año (anomalía estacional).
3. Envía a cada observador suscrito un correo con lo nuevo, las anomalías, las alertas y las inspecciones pendientes.
Todo queda en `monthly_runs` y en la bandeja `notifications`, se haya podido enviar el correo o no.
"""
from __future__ import annotations

import html
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (Alert, Area, AreaSubscription, HistoryJob, Inspection, MonthlyRun, Notification, Observation,
                      User, utcnow)
from . import history, mail, seasonal
from .alerts import OPEN

log = logging.getLogger("satgrd.mensual")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
LABELS = {"ndvi_medio": ("verdor (NDVI)", ""), "agua_ha": ("superficie con agua", " ha"),
          "agua_radar_ha": ("agua según el radar", " ha"), "suelo_desnudo_pct": ("suelo desnudo", " %")}
DOMAIN_DEFAULT = {"agricultura": ["verdor", "suelo"], "hidrologia": ["agua", "radar"], "riesgos": ["verdor", "suelo", "quemado"],
                  "urbano": ["construido", "verdor"], "geodinamica": ["verdor", "suelo"], "infraestructura": ["suelo", "verdor"]}


def period_of(d: datetime | date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def period_label(p: str) -> str:
    return f"{MESES[int(p[5:]) - 1]} de {p[:4]}"


def subscribers(db: Session, area_id: str) -> list[User]:
    rows = db.execute(select(User).join(AreaSubscription, AreaSubscription.user_id == User.id)
                      .where(AreaSubscription.area_id == area_id, AreaSubscription.active.is_(True),
                             User.active.is_(True))).scalars().all()
    return [u for u in rows if u.roles & {"observador", "administrador"}]


def due_areas(db: Session, today: date | None = None) -> list[Area]:
    today = today or utcnow().date()
    if today.day < settings.monthly_day:
        return []
    p = period_of(today)
    ids = set(db.scalars(select(AreaSubscription.area_id).where(AreaSubscription.active.is_(True))).all())
    # Un mes que falló se reintenta en una pasada posterior (como mucho cada 6 horas).
    retry_after = utcnow() - timedelta(hours=6)
    done = {r.area_id for r in db.scalars(select(MonthlyRun).where(MonthlyRun.period == p)).all()
            if not (r.status == "fallido" and (r.finished_at or r.started_at) < retry_after)}
    if not ids - done:
        return []
    return list(db.scalars(select(Area).where(Area.id.in_(ids - done), Area.archived.is_(False))).all())


def analyses_for(db: Session, area: Area) -> list[str]:
    """Los análisis que el área ya usa; si no tiene ninguno, los típicos de su categoría."""
    used = set(db.scalars(select(Observation.variable).where(Observation.area_id == area.id,
                                                              Observation.origin.in_(["sentinel2", "sentinel1"]))).all())
    have = sorted(a for a, v in history.VARIABLE.items() if v in used)
    from .amenazas import satellite_for

    wanted = satellite_for(area.hazards or [])  # lo que piden las amenazas del área se analiza siempre
    if wanted:
        return sorted(set(have) | set(wanted))
    return have or sorted(DOMAIN_DEFAULT.get(area.domain, ["verdor", "agua", "suelo"]))


def _since(db: Session, area: Area) -> datetime | None:
    last = db.scalars(select(MonthlyRun).where(MonthlyRun.area_id == area.id, MonthlyRun.status == "terminado")
                      .order_by(MonthlyRun.finished_at.desc()).limit(1)).first()
    return last.finished_at if last else None


def summarize(db: Session, area: Area, since: datetime | None) -> dict:
    from .indicators import is_valid

    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.superseded.is_(False))
                     .order_by(Observation.acquisition_date)).all()
    new = [o for o in obs if o.origin in ("sentinel2", "sentinel1") and (since is None or o.received_at > since)]
    scenes = sorted({o.acquisition_date.date().isoformat() for o in new})
    variables = []
    for var, (label, unit) in LABELS.items():
        pts = [(o.acquisition_date, o.value, o.id) for o in obs if o.variable == var and o.value is not None and is_valid(o)[0]]
        if not pts:
            continue
        rows = seasonal.evaluate(var, pts)
        last = rows[-1]
        variables.append({"variable": var, "etiqueta": label, "unidad": unit, "mes": last["mes"], "valor": last["valor"],
                          "z": last["z"], "clase": last["clase"], "direccion": last["direccion"],
                          "mediana": last["mediana"], "nuevo": any(i in {o.id for o in new} for i in last["ids"]),
                          "frase": seasonal.sentence(label, unit, last, var)})
    alerts = db.scalars(select(Alert).where(Alert.area_id == area.id).order_by(Alert.created_at)).all()
    fresh = [a for a in alerts if since is None or a.created_at > since]
    open_ = [a for a in alerts if a.status in OPEN]
    insp = db.scalars(select(Inspection).where(Inspection.area_id == area.id,
                                               Inspection.status.in_(["pendiente", "con_fotos"]))).all()
    return {"escenas_nuevas": scenes, "observaciones_nuevas": len(new), "variables": variables,
            "alertas_nuevas": [{"codigo": a.code, "titulo": a.title, "nivel": a.level, "id": a.id} for a in fresh],
            "alertas_abiertas": len(open_), "inspecciones_pendientes": len(insp),
            "desde": since.isoformat() if since else None}


def compose(area: Area, user: User, period: str, s: dict, run: MonthlyRun) -> tuple[str, str, str]:
    url = f"{settings.public_url.rstrip('/')}/areas/{area.id}"
    n_al = len(s.get("alertas_nuevas") or [])
    unusual = [v for v in s.get("variables", []) if v["clase"] in ("inusual", "muy_inusual") and v["nuevo"]]
    subject = f"SAT-GRD · {area.name}: análisis de {period_label(period)}"
    if n_al:
        subject += f" · {n_al} alerta{'s' if n_al > 1 else ''} nueva{'s' if n_al > 1 else ''}"
    elif unusual:
        subject += " · cambio inusual para la temporada"
    lines = [f"Hola {user.name},", ""]
    if area.is_simulated:
        lines += ["Atención: esta área es de demostración y sus datos son simulados.", ""]
    if run.status == "omitido":
        lines += [run.message, ""]
    elif run.status == "fallido":
        lines += [f"El análisis automático de {area.name} ({area.code}) no pudo terminar este mes: {run.message}",
                  "Se volverá a intentar el próximo mes; también puede pedirlo desde la página del área.", ""]
    else:
        sc = s.get("escenas_nuevas") or []
        lines.append(f"El análisis mensual automático de {area.name} ({area.code}) revisó las imágenes de satélite "
                     f"disponibles hasta el {utcnow().date().isoformat()}.")
        lines.append(f"Imágenes nuevas analizadas: {len(sc)}" + (f" ({', '.join(sc[:8])}{'…' if len(sc) > 8 else ''})." if sc
                     else ". No hubo imágenes nuevas con el área despejada de nubes."))
        lines.append("")
    if s.get("variables"):
        lines.append("¿Es normal para esta época del año?")
        for v in s["variables"]:
            lines.append(f"- {v['frase']}")
        lines.append("")
    if s.get("alertas_nuevas"):
        lines.append("Alertas nuevas:")
        for a in s["alertas_nuevas"]:
            lines.append(f"- [{a['nivel']}] {a['titulo']} ({a['codigo']})")
        lines.append("")
    lines.append(f"Alertas abiertas en el área: {s.get('alertas_abiertas', 0)}. "
                 f"Inspecciones de campo pendientes: {s.get('inspecciones_pendientes', 0)}.")
    lines += ["", f"Ver el área: {url}", "",
              "Las imágenes muestran qué cambió y cuándo, no por qué. Un valor inusual no es por sí solo un daño: "
              "conviene verificarlo en campo.", "",
              "Recibe este correo porque activó el análisis mensual de esta área. Para dejar de recibirlo, "
              "desactívelo en la página del área."]
    text = "\n".join(lines)
    body = "".join(f"<p>{html.escape(par).replace(chr(10), '<br>')}</p>" for par in text.split("\n\n"))
    body = body.replace(html.escape(url), f'<a href="{html.escape(url)}">{html.escape(url)}</a>')
    page = (f'<div style="font-family:system-ui,Segoe UI,Arial,sans-serif;font-size:15px;line-height:1.5;'
            f'color:#111;max-width:640px">{body}</div>')
    return subject, text, page


def run_area(db: Session, area: Area, period: str | None = None, manual: bool = False) -> MonthlyRun:
    """Ejecuta el análisis mensual de un área y avisa a sus suscriptores. Una ejecución por área y mes; con
    `manual` se repite la del mes en curso."""
    period = period or period_of(utcnow())
    run = db.scalars(select(MonthlyRun).where(MonthlyRun.area_id == area.id, MonthlyRun.period == period)).first()
    if run is not None:
        if run.status == "en_curso" and run.started_at > utcnow() - timedelta(hours=3):
            raise RuntimeError("El análisis mensual de esta área ya está en curso")
        if not manual and run.status != "fallido":
            return run
        run.status, run.started_at, run.finished_at, run.message = "en_curso", utcnow(), None, ""
    else:
        run = MonthlyRun(area_id=area.id, period=period, status="en_curso")
        db.add(run)
        try:
            db.commit()
        except IntegrityError:  # otra instancia la tomó al mismo tiempo
            db.rollback()
            return db.scalars(select(MonthlyRun).where(MonthlyRun.area_id == area.id, MonthlyRun.period == period)).one()
    db.commit()
    since = _since(db, area)
    subs = subscribers(db, area.id)
    requester = subs[0] if subs else (db.get(User, area.created_by) if area.created_by else None)
    try:
        if requester is None:
            run.status, run.message = "omitido", "Nadie con rol de observador tiene activado el análisis de esta área."
        elif history.window_km2(area.bbox) > history.MAX_KM2:
            run.status = "omitido"
            run.message = (f"El área mide más de {history.MAX_KM2:g} km² (rectángulo que la contiene): el análisis "
                           "automático todavía no la cubre.")
        else:
            start = (utcnow().date() - timedelta(days=62)).year
            job = HistoryJob(area_id=area.id, requested_by=requester.id, analyses=analyses_for(db, area),
                             start_year=start, total=0)
            db.add(job)
            db.commit()
            run.history_job_id = job.id
            db.commit()
            history.run_job(job.id)
            db.expire_all()
            job = db.get(HistoryJob, job.id)
            run = db.get(MonthlyRun, run.id)
            run.status = "terminado" if job.status == "terminado" else "fallido"
            run.message = job.message
        run.summary = summarize(db, area, since)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log.exception("Análisis mensual de %s falló", area.code)
        run = db.get(MonthlyRun, run.id)
        run.status, run.message = "fallido", f"{type(exc).__name__}: {exc}"[:500]
        run.summary = {}
    run.finished_at = utcnow()
    db.commit()
    for u in subs:
        already = db.scalars(select(Notification).where(Notification.user_id == u.id, Notification.area_id == area.id,
                                                        Notification.kind == "informe_mensual",
                                                        Notification.period == period,
                                                        Notification.status == "enviado")).first()
        if already and not manual:
            continue
        subject, text, page = compose(area, u, period, run.summary or {}, run)
        mail.send(db, org_id=area.org_id, to=u.email, to_name=u.name, subject=subject, text=text, html=page,
                  kind="informe_mensual", user_id=u.id, area_id=area.id, period=period)
    db.commit()
    return run


def run_due(db: Session) -> dict:
    out = {"areas": 0, "terminados": 0, "fallidos": 0, "omitidos": 0}
    for area in due_areas(db):
        out["areas"] += 1
        try:
            r = run_area(db, area)
            key = {"terminado": "terminados", "fallido": "fallidos", "omitido": "omitidos"}.get(r.status)
            if key:
                out[key] += 1
        except Exception:  # noqa: BLE001
            db.rollback()
            log.exception("No se pudo ejecutar el análisis mensual de %s", area.code)
            out["fallidos"] += 1
    return out


def next_run(today: date | None = None) -> date:
    today = today or utcnow().date()
    if today.day < settings.monthly_day:
        return today.replace(day=settings.monthly_day)
    y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    return date(y, m, settings.monthly_day)
