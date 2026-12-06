"""Conjuntos de datos de un área (CSV y GeoJSON). Los usan la exportación suelta y el anexo del expediente."""
from __future__ import annotations

import csv
import io
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Alert, Area, Observation
from .indicators import catalog_index, latest_results


def to_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def observation_rows(db: Session, area: Area) -> list[dict]:
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id).order_by(Observation.acquisition_date)).all()
    return [{"id": o.id, "area": area.code, "variable": o.variable, "tipo": o.kind, "valor": o.value, "unidad": o.unit,
             "incertidumbre": o.uncertainty, "fecha_adquisicion": o.acquisition_date.isoformat(),
             "fecha_procesamiento": o.processing_date.isoformat(), "calidad": o.quality,
             "nubosidad_pct": o.cloud_cover_pct, "resolucion_m": o.spatial_resolution_m, "naturaleza": o.nature,
             "fuente": o.source.code if o.source else "", "origen": o.origin, "metodo": o.method, "version": o.version,
             "reemplaza_a": o.supersedes_id or "", "reemplazada": o.superseded, "simulada": o.is_simulated,
             "relacion_autor": o.author_relation, "tiene_geometria": o.geometry is not None} for o in obs]


def indicator_rows(db: Session, area: Area) -> list[dict]:
    cat = catalog_index()
    return [{"indicador": r.indicator_code, "nombre": cat.get(r.indicator_code, {}).get("name", ""),
             "estado": r.status, "valor": r.value, "unidad": r.unit, "incertidumbre": r.uncertainty,
             "valor_referencia": r.reference_value, "naturaleza": r.nature, "metodo": r.method_version,
             "fecha_medicion": r.measured_at.isoformat() if r.measured_at else "",
             "fecha_calculo": r.computed_at.isoformat(), "ejecucion": r.run_id,
             "observaciones_origen": " ".join(r.input_observation_ids or []),
             "detalle": json.dumps(r.details, ensure_ascii=False, default=str)} for r in latest_results(db, area.id)]


def alert_rows(db: Session, area: Area) -> list[dict]:
    return [{"codigo": a.code, "tipo": a.alert_type, "nivel": a.level, "estado": a.status, "titulo": a.title,
             "indicador": a.indicator_code, "valor": a.observed_value, "umbral": a.threshold,
             "referencia": a.reference_value, "unidad": a.unit, "confianza": a.confidence,
             "responsable": a.assignee, "creada": a.created_at.isoformat(), "repeticiones": a.occurrences,
             "evidencias": " ".join(a.evidence_observation_ids or []), "simulada": a.is_simulated}
            for a in db.scalars(select(Alert).where(Alert.area_id == area.id).order_by(Alert.created_at)).all()]


def geojson(db: Session, area: Area) -> dict:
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
    return {"type": "FeatureCollection", "features": feats}
