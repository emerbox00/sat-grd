from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ActionPlan, Alert, Area, Observation, User
from ..security import current_user
from ..services.audit import audit
from ..services.indicators import catalog_index, latest_results
from ..services import expediente as exp
from ..services.report import build_expediente_pdf, build_pdf
from .common import get_area

router = APIRouter(tags=["informes y exportación"])


def _csv(rows: list[dict], name: str) -> StreamingResponse:
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue().encode("utf-8-sig")]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/areas/{area_id}/export/observations.csv")
def obs_csv(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id).order_by(Observation.acquisition_date)).all()
    rows = [{"id": o.id, "area": area.code, "variable": o.variable, "tipo": o.kind, "valor": o.value, "unidad": o.unit,
             "incertidumbre": o.uncertainty, "fecha_adquisicion": o.acquisition_date.isoformat(),
             "fecha_procesamiento": o.processing_date.isoformat(), "calidad": o.quality,
             "nubosidad_pct": o.cloud_cover_pct, "resolucion_m": o.spatial_resolution_m, "naturaleza": o.nature,
             "fuente": o.source.code if o.source else "", "metodo": o.method, "version": o.version,
             "reemplaza_a": o.supersedes_id or "", "reemplazada": o.superseded, "simulada": o.is_simulated,
             "tiene_geometria": o.geometry is not None} for o in obs]
    audit(db, user, "exportacion", area.id, "observaciones_csv", area_id=area.id)
    db.commit()
    return _csv(rows, f"{area.code}_observaciones.csv")


@router.get("/areas/{area_id}/export/indicators.csv")
def ind_csv(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    cat = catalog_index()
    rows = [{"indicador": r.indicator_code, "nombre": cat.get(r.indicator_code, {}).get("name", ""),
             "estado": r.status, "valor": r.value, "unidad": r.unit, "incertidumbre": r.uncertainty,
             "valor_referencia": r.reference_value, "naturaleza": r.nature, "metodo": r.method_version,
             "fecha_medicion": r.measured_at.isoformat() if r.measured_at else "",
             "fecha_calculo": r.computed_at.isoformat(), "ejecucion": r.run_id,
             "observaciones_origen": " ".join(r.input_observation_ids or []),
             "detalle": json.dumps(r.details, ensure_ascii=False, default=str)} for r in latest_results(db, area.id)]
    return _csv(rows, f"{area.code}_indicadores.csv")


@router.get("/areas/{area_id}/export/alerts.csv")
def alerts_csv(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = [{"codigo": a.code, "tipo": a.alert_type, "nivel": a.level, "estado": a.status, "titulo": a.title,
             "indicador": a.indicator_code, "valor": a.observed_value, "umbral": a.threshold,
             "referencia": a.reference_value, "unidad": a.unit, "confianza": a.confidence,
             "responsable": a.assignee, "creada": a.created_at.isoformat(), "repeticiones": a.occurrences,
             "evidencias": " ".join(a.evidence_observation_ids or []), "simulada": a.is_simulated}
            for a in db.scalars(select(Alert).where(Alert.area_id == area.id).order_by(Alert.created_at)).all()]
    return _csv(rows, f"{area.code}_alertas.csv")


@router.get("/areas/{area_id}/export/geojson")
def area_geojson(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    feats = [{"type": "Feature", "geometry": area.geometry,
              "properties": {"tipo": "area", "id": area.id, "codigo": area.code, "nombre": area.name,
                             "dominio": area.domain, "crs": area.crs, "crs_metrico": area.metric_crs,
                             "simulada": area.is_simulated}}]
    for o in db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.geometry.isnot(None),
                                                  Observation.superseded.is_(False))).all():
        feats.append({"type": "Feature", "geometry": o.geometry,
                      "properties": {"tipo": "observacion", "id": o.id, "variable": o.variable,
                                     "fecha_adquisicion": o.acquisition_date.isoformat(), "calidad": o.quality,
                                     "simulada": o.is_simulated}})
    body = json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False)
    return Response(body, media_type="application/geo+json",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}.geojson"'})


@router.get("/areas/{area_id}/report.pdf")
def report(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id).order_by(Observation.acquisition_date)).all()
    alerts = db.scalars(select(Alert).where(Alert.area_id == area.id).order_by(Alert.created_at)).all()
    plans = db.scalars(select(ActionPlan).where(ActionPlan.area_id == area.id)).all()
    pdf = build_pdf(area, obs, latest_results(db, area.id), alerts, plans, catalog_index(), user.name)
    audit(db, user, "exportacion", area.id, "informe_pdf", area_id=area.id)
    db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}_informe.pdf"'})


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
    pdf = build_expediente_pdf(exp.build(db, area, user.role))
    audit(db, user, "exportacion", area.id, "expediente_pdf", area_id=area.id)
    db.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}_expediente.pdf"'})


@router.get("/areas/{area_id}/expediente.zip")
def expediente_zip(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    doc = exp.build(db, area, user.role)
    data = exp.build_zip(db, area, user.role, build_expediente_pdf(doc), doc)
    audit(db, user, "exportacion", area.id, "expediente_zip", area_id=area.id)
    db.commit()
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{area.code}_expediente.zip"'})
