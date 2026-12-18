from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ActionPlan, ActionTask, Area, User, utcnow
from ..schemas import PlanIn, PlanOut, PlanStatusIn, PlanUpdate, TaskIn
from ..security import current_user, writer
from ..services.alerts import change_status
from ..services.audit import audit
from .common import get_alert, get_area, get_plan, plan_out, visible_to

router = APIRouter(prefix="/plans", tags=["planes de acción"])

PLAN_TRANSITIONS = {
    "borrador": {"propuesto", "cancelado"},
    "propuesto": {"aprobado", "borrador", "cancelado"},
    "aprobado": {"en_ejecucion", "cancelado"},
    "en_ejecucion": {"completado", "cancelado"},
    "completado": set(),
    "cancelado": {"borrador"},
}
DEFAULT_ACTIONS = ("Inspección en sitio por profesional competente y, según resultados, estudio especializado. "
                   "No hay datos suficientes para recomendar una reparación específica.")


@router.post("", response_model=PlanOut, status_code=201)
def create_plan(body: PlanIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    data = body.model_dump(exclude={"tasks", "alert_id", "area_id"})
    alert = None
    if body.alert_id:
        alert = get_alert(db, user, body.alert_id)
        if alert.status not in ("confirmada", "asignada", "en_intervencion"):
            raise HTTPException(409, "Solo una alerta confirmada puede convertirse en plan de acción")
        area = get_area(db, user, alert.area_id)
        data["problem"] = data["problem"] or alert.description
        data["evidence_summary"] = data["evidence_summary"] or (
            f"Alerta {alert.code}; indicador {alert.indicator_code}; valor {alert.observed_value} {alert.unit}; "
            f"observaciones de origen: {', '.join(alert.evidence_observation_ids or [])}"
        )
        data["priority"] = data["priority"] or alert.level
        data["location"] = alert.location
        data["tracking_indicators"] = data["tracking_indicators"] or ([alert.indicator_code] if alert.indicator_code else [])
    elif body.area_id:
        area = get_area(db, user, body.area_id)
    else:
        raise HTTPException(422, "Indique alert_id o area_id")
    if body.alternative_of_id:
        get_plan(db, user, body.alternative_of_id)
    if data["estimated_cost"] is not None and data["cost_origin"] == "sin_dato":
        raise HTTPException(422, "Declare el origen del coste (introducido, catalogo o estimacion)")
    if not data["recommended_actions"].strip():
        data["recommended_actions"] = DEFAULT_ACTIONS
        data["intervention_type"] = "inspeccion"
    data["priority"] = data["priority"] or "preventiva"
    plan = ActionPlan(code=f"PA-{uuid.uuid4().hex[:8].upper()}", area_id=area.id, alert_id=alert.id if alert else None,
                      created_by=user.id, origin="recomendacion_automatica", **data)
    for t in body.tasks:
        plan.tasks.append(ActionTask(**t.model_dump()))
    db.add(plan)
    db.flush()
    audit(db, user, "plan", plan.id, "creado", area_id=area.id, alerta=alert.code if alert else None)
    db.commit()
    return plan_out(db, plan)


@router.get("", response_model=list[PlanOut])
def list_plans(area_id: str | None = None, status: str | None = None, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    stmt = select(ActionPlan).join(Area, Area.id == ActionPlan.area_id).where(Area.org_id == user.org_id)
    if area_id:
        stmt = stmt.where(ActionPlan.area_id == area_id)
    if status:
        stmt = stmt.where(ActionPlan.status == status)
    return [plan_out(db, p) for p in visible_to(db, user, db.scalars(stmt.order_by(ActionPlan.created_at.desc())).all(),
                                                 lambda p: db.get(Area, p.area_id))]


@router.get("/{plan_id}", response_model=PlanOut)
def get_one(plan_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return plan_out(db, get_plan(db, user, plan_id))


@router.patch("/{plan_id}", response_model=PlanOut)
def edit(plan_id: str, body: PlanUpdate, user: User = Depends(writer), db: Session = Depends(get_db)):
    p = get_plan(db, user, plan_id)
    if p.status in ("completado", "cancelado"):
        raise HTTPException(409, f"Un plan {p.status} no se edita; reábralo o cree una alternativa")
    data = body.model_dump(exclude_unset=True)
    if data.get("estimated_cost") is not None and data.get("cost_origin", p.cost_origin) == "sin_dato":
        raise HTTPException(422, "Declare el origen del coste (introducido, catalogo o estimacion)")
    changes = {k: {"antes": str(getattr(p, k)), "despues": str(v)} for k, v in data.items()}
    for k, v in data.items():
        setattr(p, k, v)
    if p.status == "aprobado" and data:
        p.status, p.origin, p.approved_by, p.approved_at = "propuesto", "recomendacion_automatica", None, None
        changes["aprobacion"] = "revocada por edición; requiere nueva aprobación"
    audit(db, user, "plan", p.id, "editado", area_id=p.area_id, cambios=changes)
    db.commit()
    return plan_out(db, p)


@router.post("/{plan_id}/status", response_model=PlanOut)
def set_status(plan_id: str, body: PlanStatusIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    p = get_plan(db, user, plan_id)
    if body.status not in PLAN_TRANSITIONS[p.status]:
        raise HTTPException(409, f"Transición no permitida: {p.status} → {body.status}")
    if body.status == "aprobado":
        if not p.responsible.strip():
            raise HTTPException(422, "Asigne un responsable antes de aprobar")
        p.origin, p.approved_by, p.approved_at = "decision_profesional", user.name, utcnow()
    if body.status == "completado":
        pending = [t.title for t in p.tasks if not t.done]
        if pending:
            raise HTTPException(409, f"Tareas pendientes: {', '.join(pending)}")
        if not p.closure_criteria.strip():
            raise HTTPException(422, "Defina los criterios de cierre antes de completar")
    prev = p.status
    p.status = body.status
    if body.status == "en_ejecucion" and p.alert_id:
        alert = get_alert(db, user, p.alert_id)
        if alert.status in ("confirmada", "asignada"):
            change_status(alert, "en_intervencion", user.id, user.name, f"Plan {p.code} en ejecución")
    audit(db, user, "plan", p.id, "estado", area_id=p.area_id, de=prev, a=body.status, comentario=body.comment)
    db.commit()
    return plan_out(db, p)


@router.post("/{plan_id}/tasks", response_model=PlanOut, status_code=201)
def add_task(plan_id: str, body: TaskIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    p = get_plan(db, user, plan_id)
    p.tasks.append(ActionTask(**body.model_dump()))
    audit(db, user, "plan", p.id, "tarea_creada", area_id=p.area_id, tarea=body.title)
    db.commit()
    return plan_out(db, p)


@router.post("/{plan_id}/tasks/{task_id}/toggle", response_model=PlanOut)
def toggle_task(plan_id: str, task_id: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    p = get_plan(db, user, plan_id)
    t = next((t for t in p.tasks if t.id == task_id), None)
    if t is None:
        raise HTTPException(404, "Tarea no encontrada")
    t.done = not t.done
    audit(db, user, "plan", p.id, "tarea_estado", area_id=p.area_id, tarea=t.title, hecha=t.done)
    db.commit()
    return plan_out(db, p)


@router.get("/{plan_id}/alternatives")
def alternatives(plan_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_plan(db, user, plan_id)
    root = get_plan(db, user, p.alternative_of_id) if p.alternative_of_id else p
    alts = db.scalars(select(ActionPlan).where(ActionPlan.alternative_of_id == root.id)).all()
    return [{"id": x.id, "code": x.code, "title": x.title, "status": x.status,
             "coste": x.estimated_cost, "moneda": x.cost_currency, "origen_coste": x.cost_origin,
             "duracion_dias": x.estimated_duration_days, "impacto_esperado": x.expected_impact,
             "riesgo_residual": x.residual_risk, "es_original": x.id == root.id} for x in [root, *alts]]
