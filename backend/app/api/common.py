from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import geo
from ..models import ActionPlan, Alert, Area, Observation, PublishedCase, User
from ..schemas import AlertOut, AreaOut, ObservationOut, PlanOut
from ..services.alerts import priority
from ..services.indicators import is_valid


def guest_cut(db: Session, area: Area):
    """Hasta cuándo puede ver fotos de campo el acceso de revisión: la última publicación vigente del área, porque
    al publicar alguien confirma que revisó las fotos. None si no hay ninguna."""
    return db.scalar(select(func.max(PublishedCase.published_at)).where(
        PublishedCase.area_id == area.id, PublishedCase.withdrawn_at.is_(None)))


def has_field_photos(db: Session, area: Area) -> bool:
    return db.scalar(select(Observation.id).where(Observation.area_id == area.id,
                                                  Observation.origin == "captura_campo").limit(1)) is not None


def can_see(db: Session, user: User, area: Area | None) -> bool:
    """El acceso de revisión ve las áreas sin fotos de campo y las que tienen un expediente publicado."""
    if area is None or area.org_id != user.org_id:
        return False
    return not user.guest or (not area.archived and (guest_cut(db, area) is not None
                                                     or not has_field_photos(db, area)))


def visible_to(db: Session, user: User, rows: list, area=lambda x: x) -> list:
    if not user.guest:
        return list(rows)
    seen: dict[str, bool] = {}
    out = []
    for r in rows:
        a = area(r)
        if a.id not in seen:
            seen[a.id] = can_see(db, user, a)
        if seen[a.id]:
            out.append(r)
    return out


def hidden_photo(db: Session, user: User, area: Area, o: Observation | None) -> bool:
    """Foto de campo que llegó después de la última publicación: todavía nadie la revisó para hacerla pública."""
    if not user.guest:
        return False
    if o is None:
        return True
    if o.origin != "captura_campo":
        return False
    cut = guest_cut(db, area)
    return cut is None or (o.received_at or o.created_at) > cut


def get_area(db: Session, user: User, area_id: str) -> Area:
    area = db.get(Area, area_id)
    if area is None or area.archived or not can_see(db, user, area):
        raise HTTPException(404, "Área no encontrada")
    return area


def get_alert(db: Session, user: User, alert_id: str) -> Alert:
    a = db.get(Alert, alert_id)
    if a is None or not can_see(db, user, a.area):
        raise HTTPException(404, "Alerta no encontrada")
    return a


def get_plan(db: Session, user: User, plan_id: str) -> ActionPlan:
    p = db.get(ActionPlan, plan_id)
    if p is None:
        raise HTTPException(404, "Plan no encontrado")
    area = db.get(Area, p.area_id)
    if not can_see(db, user, area):
        raise HTTPException(404, "Plan no encontrado")
    return p


def area_out(db: Session, area: Area, detail: bool = False) -> AreaOut:
    out = AreaOut.model_validate(area)
    if detail:
        m = geo.geodesic_metrics(geo.parse_geometry(area.geometry))
        out.metrics = m
        n_obs = db.scalar(select(func.count()).select_from(Observation).where(
            Observation.area_id == area.id, Observation.superseded.is_(False)))
        first_last = db.execute(select(func.min(Observation.acquisition_date), func.max(Observation.acquisition_date))
                                .where(Observation.area_id == area.id, Observation.superseded.is_(False))).one()
        n_alerts = db.scalar(select(func.count()).select_from(Alert).where(
            Alert.area_id == area.id, Alert.status.notin_(["resuelta", "descartada"])))
        out.stats = {"observaciones": n_obs, "primera_adquisicion": first_last[0], "ultima_adquisicion": first_last[1],
                     "alertas_activas": n_alerts}
    return out


def obs_out(o: Observation) -> ObservationOut:
    out = ObservationOut.model_validate(o)
    out.source_code = o.source.code if o.source else None
    ok, why = is_valid(o)
    out.valid, out.invalid_reason = ok, (why or None)
    return out


def alert_out(a: Alert, with_events: bool = False) -> AlertOut:
    out = AlertOut.model_validate(a)
    out.area_name = a.area.name if a.area else None
    out.priority = priority(a)
    if not with_events:
        out.events = []
    return out


def plan_out(db: Session, p: ActionPlan) -> PlanOut:
    out = PlanOut.model_validate(p)
    area = db.get(Area, p.area_id)
    out.area_name = area.name if area else None
    return out
