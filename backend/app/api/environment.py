"""Contexto ambiental de un área: clima y relieve desde fuentes abiertas, consultados en vivo."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from shapely.geometry import shape
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import current_user, writer
from ..services import external
from .common import get_area

router = APIRouter(tags=["contexto ambiental"])


def _parse(d: str | None, default: date) -> date:
    if not d:
        return default
    try:
        return date.fromisoformat(d)
    except ValueError as exc:
        raise HTTPException(422, "Fechas en formato AAAA-MM-DD") from exc


@router.get("/areas/{area_id}/clima")
def area_climate(area_id: str, desde: str | None = None, hasta: str | None = None,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    end = _parse(hasta, date.today())
    start = _parse(desde, end - timedelta(days=365))
    if start >= end:
        raise HTTPException(422, "La fecha inicial debe ser anterior a la final")
    c = shape(area.geometry).centroid
    try:
        return external.climate(c.y, c.x, start, end)
    except external.ExternalError as exc:
        raise HTTPException(502, f"No se pudo obtener el clima: {exc}") from exc


@router.get("/areas/{area_id}/relieve")
def area_relief(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    try:
        return external.relief(area.geometry)
    except external.ExternalError as exc:
        raise HTTPException(502, f"No se pudo obtener el relieve: {exc}") from exc


@router.get("/areas/{area_id}/linea-costa")
def area_shoreline(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Cambio con signo de la línea de costa por perfiles perpendiculares, para cada fecha observada."""
    from sqlalchemy import select

    from ..models import Observation
    from ..services import shoreline
    from ..services.indicators import is_valid

    area = get_area(db, user, area_id)
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.variable == "linea_costa",
                                               Observation.superseded.is_(False))
                     .order_by(Observation.acquisition_date)).all()
    lines = [(o.acquisition_date.isoformat(), o.id, o.geometry) for o in obs
             if o.geometry and o.geometry.get("type") == "LineString" and is_valid(o)[0]]
    return shoreline.analyze(lines)


class HistoryIn(BaseModel):
    desde_anio: int = Field(ge=2017, le=2100)
    analisis: list[str] = Field(min_length=1)


def _job_out(j) -> dict:
    return {"id": j.id, "estado": j.status, "avance": j.progress, "total": j.total, "mensaje": j.message,
            "analisis": j.analyses, "desde_anio": j.start_year, "resumen": j.summary,
            "creado": j.created_at.isoformat() + "Z", "terminado": j.finished_at.isoformat() + "Z" if j.finished_at else None}


@router.post("/areas/{area_id}/historico", status_code=202)
def start_history(area_id: str, body: HistoryIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Lanza el análisis del pasado con Sentinel-2. Corre en segundo plano; consulte su avance con GET."""
    from sqlalchemy import select

    from ..models import HistoryJob
    from ..services import history

    area = get_area(db, user, area_id)
    bad = set(body.analisis) - history.ANALYSES
    if bad:
        raise HTTPException(422, f"Análisis desconocidos: {', '.join(sorted(bad))}")
    km2 = history.window_km2(area.bbox)
    # El límite de tamaño es de las imágenes; los registros del pasado se leen en un punto y sirven para cualquier área.
    if km2 > history.MAX_KM2 and set(body.analisis) & history.IMAGES:
        raise HTTPException(422, f"El área ocupa {km2:.1f} km² (rectángulo que la contiene). El análisis del pasado "
                                 f"admite hasta {history.MAX_KM2:.0f} km²: divida el área o dibújela más ajustada.")
    if body.desde_anio > date.today().year:
        raise HTTPException(422, "El año inicial no puede ser futuro")
    busy = db.scalars(select(HistoryJob).where(HistoryJob.area_id == area.id,
                                               HistoryJob.status.in_(["en_cola", "en_curso"]))).first()
    if busy:
        raise HTTPException(409, "Ya hay un análisis en curso para esta área")
    job = HistoryJob(area_id=area.id, requested_by=user.id, analyses=sorted(set(body.analisis)),
                     start_year=body.desde_anio, message="En cola")
    db.add(job)
    db.commit()
    history.start(job.id)
    return _job_out(job)


def _suggested_factors(area) -> list[str]:
    from ..services.amenazas import factors_for
    from ..services.past_factors import defaults_for

    return sorted(factors_for(area.hazards or [])) or defaults_for(area.domain)


def _suggested_images(area) -> list[str]:
    from ..services.amenazas import satellite_for

    return satellite_for(area.hazards or [])


@router.get("/areas/{area_id}/historico")
def list_history(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from sqlalchemy import select

    from ..models import HistoryJob

    area = get_area(db, user, area_id)
    jobs = db.scalars(select(HistoryJob).where(HistoryJob.area_id == area.id)
                      .order_by(HistoryJob.created_at.desc()).limit(10)).all()
    from ..services import history
    from ..config import settings
    from ..services.past_factors import FACTORS, defaults_for
    return {"max_km2": history.MAX_KM2, "km2": round(history.window_km2(area.bbox), 2), "trabajos": [_job_out(j) for j in jobs],
            "factores": {k: {"nombre": f["nombre"], "dominios": f["dominios"]} for k, f in FACTORS.items()},
            "factores_sugeridos": _suggested_factors(area),
            "imagenes_sugeridas": _suggested_images(area),
            "firms": bool(settings.firms_map_key)}
