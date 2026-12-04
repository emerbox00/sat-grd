"""Contexto ambiental de un área: clima y relieve desde fuentes abiertas, consultados en vivo."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from shapely.geometry import shape
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import current_user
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
