from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo
from ..db import get_db
from ..models import AlertRule, IndicatorResult, Observation, User
from ..schemas import IndicatorResultOut, RuleIn, RuleOut
from ..security import current_user, writer
from ..services.alerts import evaluate_rules
from ..services.audit import audit
from ..services.indicators import catalog_index, is_valid, latest_results, load_catalog, run_analysis
from .common import get_area

router = APIRouter(tags=["análisis"])


@router.get("/catalog/amenazas")
def hazard_catalog(_: User = Depends(current_user)):
    from ..services import amenazas

    return {"amenazas": amenazas.catalog()}


@router.get("/catalog/indicators")
def catalog(_: User = Depends(current_user)):
    return load_catalog()


@router.post("/areas/{area_id}/analysis")
def run(area_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    r = run_analysis(db, area, "manual", user.id)
    alerts = evaluate_rules(db, area, r, user.name)
    audit(db, user, "analisis", r.id, "ejecutado", area_id=area.id, alertas=[a.code for a in alerts])
    db.commit()
    return {"analysis_run_id": r.id, "results": [IndicatorResultOut.model_validate(x) for x in r.results],
            "alerts": [{"id": a.id, "code": a.code, "level": a.level, "status": a.status} for a in alerts]}


@router.get("/areas/{area_id}/indicators", response_model=list[IndicatorResultOut])
def latest(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return latest_results(db, get_area(db, user, area_id).id)


@router.get("/areas/{area_id}/indicators/{code}/history", response_model=list[IndicatorResultOut])
def ind_history(area_id: str, code: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    rows = db.scalars(select(IndicatorResult).where(IndicatorResult.area_id == area.id,
                                                    IndicatorResult.indicator_code == code)
                      .order_by(IndicatorResult.computed_at)).all()
    seen, out = set(), []
    for r in rows:  # una entrada por combinación de observaciones de entrada
        key = (tuple(r.input_observation_ids or []), r.status, round(r.value, 9) if r.value is not None else None)
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


@router.get("/areas/{area_id}/variables")
def variables(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.superseded.is_(False))
                     .order_by(Observation.acquisition_date)).all()
    out: dict[str, dict] = {}
    for o in obs:
        v = out.setdefault(o.variable, {"variable": o.variable, "unit": o.unit, "n": 0, "numeric": False,
                                        "geometric": False, "images": 0, "points": []})
        v["n"] += 1
        ok, why = is_valid(o)
        if o.value is not None:
            v["numeric"] = True
            v["points"].append({"id": o.id, "fecha": o.acquisition_date, "valor": o.value,
                                "incertidumbre": o.uncertainty, "valida": ok, "motivo": why or None,
                                "simulada": o.is_simulated})
        if o.geometry is not None:
            v["geometric"] = True
        v["images"] += sum(1 for e in o.evidence if e.content_type.startswith("image/"))
    return list(out.values())


@router.get("/areas/{area_id}/compare")
def compare(area_id: str, a: str, b: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Compara dos observaciones y declara las condiciones que limitan la comparación."""
    area = get_area(db, user, area_id)
    oa, ob = db.get(Observation, a), db.get(Observation, b)
    if not oa or not ob or oa.area_id != area.id or ob.area_id != area.id:
        raise HTTPException(404, "Observaciones no encontradas en el área")
    if oa.acquisition_date > ob.acquisition_date:
        oa, ob = ob, oa
    days = (ob.acquisition_date - oa.acquisition_date).total_seconds() / 86400
    warnings = []
    if oa.variable != ob.variable:
        warnings.append(f"Variables distintas ('{oa.variable}' y '{ob.variable}'): la diferencia numérica no es interpretable")
    for o in (oa, ob):
        ok, why = is_valid(o)
        if not ok:
            warnings.append(f"Observación del {o.acquisition_date.date()}: {why}")
    if oa.spatial_resolution_m and ob.spatial_resolution_m and \
            max(oa.spatial_resolution_m, ob.spatial_resolution_m) / min(oa.spatial_resolution_m, ob.spatial_resolution_m) > 1.5:
        warnings.append(f"Resoluciones distintas ({oa.spatial_resolution_m} m y {ob.spatial_resolution_m} m): armonizar antes de concluir")
    d1, d2 = oa.acquisition_date.timetuple().tm_yday, ob.acquisition_date.timetuple().tm_yday
    if min(abs(d1 - d2), 366 - abs(d1 - d2)) > 45:
        warnings.append("Fechas de distinta época del año: posible efecto estacional (vegetación, marea, nivel de agua)")
    out = {"a": a if oa.id == a else b, "b": b if ob.id == b else a, "fecha_a": oa.acquisition_date,
           "fecha_b": ob.acquisition_date, "dias": round(days, 2), "variable_a": oa.variable,
           "variable_b": ob.variable, "advertencias": warnings}
    if oa.value is not None and ob.value is not None:
        out["valor_a"], out["valor_b"] = oa.value, ob.value
        out["diferencia"] = ob.value - oa.value
        out["unidad"] = ob.unit
        if oa.uncertainty is not None and ob.uncertainty is not None:
            out["incertidumbre_diferencia"] = (oa.uncertainty**2 + ob.uncertainty**2) ** 0.5
    if oa.geometry and ob.geometry:
        ga, gb = geo.parse_geometry(oa.geometry), geo.parse_geometry(ob.geometry)
        if ga.geom_type.endswith("Polygon") and gb.geom_type.endswith("Polygon"):
            ma, mb = geo.geodesic_metrics(ga), geo.geodesic_metrics(gb)
            gained = gb.difference(ga)
            lost = ga.difference(gb)
            out["geometria"] = {
                "tipo": "poligonos", "area_a_ha": ma["area_m2"] / 1e4, "area_b_ha": mb["area_m2"] / 1e4,
                "diferencia_ha": (mb["area_m2"] - ma["area_m2"]) / 1e4,
                "ganada_ha": geo.geodesic_metrics(gained)["area_m2"] / 1e4 if not gained.is_empty else 0.0,
                "perdida_ha": geo.geodesic_metrics(lost)["area_m2"] / 1e4 if not lost.is_empty else 0.0,
            }
        elif "LineString" in ga.geom_type and "LineString" in gb.geom_type:
            out["geometria"] = {"tipo": "lineas", "crs_metrico": area.metric_crs,
                                **geo.line_displacement(ga, gb, area.metric_crs)}
    out["evidencias_a"] = [e.id for e in oa.evidence]
    out["evidencias_b"] = [e.id for e in ob.evidence]
    return out


# ----------------------------------------------------------------- reglas

@router.get("/areas/{area_id}/rules", response_model=list[RuleOut])
def rules(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    return db.scalars(select(AlertRule).where(AlertRule.area_id == area.id).order_by(AlertRule.created_at)).all()


@router.get("/areas/{area_id}/rules/suggested")
def suggested(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    cat = catalog_index()
    return [{"indicator_code": c, "indicator_name": cat[c]["name"], "unit": cat[c]["unit"], **cat[c]["suggested_rule"],
             "nota": "Valor orientativo; ajústelo a la normativa y al contexto local"}
            for c in area.indicators if c in cat and cat[c].get("suggested_rule")]


@router.post("/areas/{area_id}/rules", response_model=RuleOut, status_code=201)
def add_rule(area_id: str, body: RuleIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    if body.indicator_code not in catalog_index():
        raise HTTPException(422, f"Indicador desconocido: {body.indicator_code}")
    if body.indicator_code not in area.indicators:
        raise HTTPException(422, "El indicador no está activado para esta área")
    rule = AlertRule(area_id=area.id, created_by=user.id, **body.model_dump())
    db.add(rule)
    db.flush()
    audit(db, user, "regla", rule.id, "creada", area_id=area.id, **body.model_dump())
    db.commit()
    return rule


@router.patch("/rules/{rule_id}", response_model=RuleOut)
def edit_rule(rule_id: str, body: RuleIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regla no encontrada")
    area = get_area(db, user, rule.area_id)
    before = {k: getattr(rule, k) for k in body.model_dump()}
    for k, v in body.model_dump().items():
        setattr(rule, k, v)
    audit(db, user, "regla", rule.id, "editada", area_id=area.id, antes=before, despues=body.model_dump())
    db.commit()
    return rule


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regla no encontrada")
    area = get_area(db, user, rule.area_id)
    rule.enabled = False  # se desactiva para conservar la trazabilidad de alertas previas
    audit(db, user, "regla", rule.id, "desactivada", area_id=area.id)
    db.commit()


@router.get("/areas/{area_id}/informe")
def report(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Informe de cinco partes armado por reglas a partir de los datos del área (el mismo que va al expediente)."""
    from ..services import narrative

    area = get_area(db, user, area_id)
    out = narrative.build(db, area)
    out["redaccion_humana"] = ({"texto": area.report_note, "autor": area.report_note_by,
                                "fecha": area.report_note_at.isoformat() + "Z" if area.report_note_at else None}
                               if area.report_note else None)
    return out


class NoteIn(BaseModel):
    texto: str = Field(default="", max_length=6000)


@router.put("/areas/{area_id}/informe/nota")
def report_note(area_id: str, body: NoteIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Texto propio que acompaña al informe automático. Va al expediente marcado como redacción humana."""
    from ..models import utcnow

    area = get_area(db, user, area_id)
    before = area.report_note
    area.report_note = body.texto.strip()
    area.report_note_by = user.name if area.report_note else None
    area.report_note_at = utcnow() if area.report_note else None
    audit(db, user, "area", area.id, "nota_informe", area_id=area.id, antes=before[:300], despues=area.report_note[:300])
    db.commit()
    return {"texto": area.report_note, "autor": area.report_note_by,
            "fecha": area.report_note_at.isoformat() + "Z" if area.report_note_at else None}
