from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..db import get_db
from ..models import Area, User
from ..security import current_user
from ..services.audit import audit
from ..services.indicators import catalog_index, latest_results
from ..services import datasets as ds
from ..services import expediente as exp
from ..services import dossier
from ..services import expediente_pdf as xpdf
from .common import get_area

router = APIRouter(tags=["informes y exportación"])


def _csv(rows: list[dict], name: str) -> StreamingResponse:
    return StreamingResponse(iter([ds.to_csv(rows)]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/areas/{area_id}/export/observations.csv")
def obs_csv(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = ds.observation_rows(db, area)
    audit(db, user, "exportacion", area.id, "observaciones_csv", area_id=area.id)
    db.commit()
    return _csv(rows, f"{area.code}_observaciones.csv")


@router.get("/areas/{area_id}/export/indicators.csv")
def ind_csv(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    return _csv(ds.indicator_rows(db, area), f"{area.code}_indicadores.csv")


@router.get("/areas/{area_id}/export/alerts.csv")
def alerts_csv(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    return _csv(ds.alert_rows(db, area), f"{area.code}_alertas.csv")


@router.get("/areas/{area_id}/export/geojson")
def area_geojson(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    body = json.dumps(ds.geojson(db, area), ensure_ascii=False)
    return Response(body, media_type="application/geo+json",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}.geojson"'})


@router.get("/export/areas.geojson")
def all_areas(user: User = Depends(current_user), db: Session = Depends(get_db)):
    areas = db.scalars(select(Area).where(Area.org_id == user.org_id, Area.archived.is_(False))).all()
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": a.geometry, "properties": {"id": a.id, "codigo": a.code, "nombre": a.name,
                                                                   "dominio": a.domain, "simulada": a.is_simulated}}
        for a in areas]}
    return Response(json.dumps(fc, ensure_ascii=False), media_type="application/geo+json",
                    headers={"Content-Disposition": 'attachment; filename="areas.geojson"'})


@router.get("/areas/{area_id}/expediente.json")
def expediente_json(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    doc = exp.build(db, area, user.role)
    audit(db, user, "exportacion", area.id, "expediente_json", area_id=area.id, cabeza=doc["cadena"]["cabeza"])
    db.commit()
    return Response(json.dumps(doc, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}_expediente.json"'})


@router.get("/areas/{area_id}/expediente.pdf")
def expediente_pdf(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    pdf = xpdf.render(db, area, exp.build(db, area, user.role))
    audit(db, user, "exportacion", area.id, "expediente_pdf", area_id=area.id)
    db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}_expediente.pdf"'})


@router.get("/areas/{area_id}/expediente.zip")
def expediente_zip(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    fd, name = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    path = Path(name)
    try:
        with exp.ONE:
            tl = exp.timelapse_for(db, area)
            doc = exp.build(db, area, user.role, tl)
            ots, info = dossier.timestamp(exp.json_bytes(doc))
            pdf = xpdf.render(db, area, doc, info)
            exp.free_memory()
            exp.write_zip(path, db, area, user.role, pdf, doc, ots, tl)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        exp.free_memory()
    audit(db, user, "exportacion", area.id, "expediente_zip", area_id=area.id, sello=info["estado"])
    db.commit()
    return FileResponse(path, media_type="application/zip", filename=f"{area.code}_expediente.zip",
                        background=BackgroundTask(path.unlink, missing_ok=True))
