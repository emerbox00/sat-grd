from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete as sa_delete, func, or_, select, text
from sqlalchemy.orm import Session

from .. import geo
from ..db import get_db, is_postgres
from ..models import Alert, Area, AuditLog, Observation, User
from ..schemas import AreaIn, AreaOut, AreaUpdate
from ..security import admin_only, current_user, writer
from ..services import amenazas, ledger
from ..services.audit import audit
from ..services.indicators import catalog_index, default_indicators_for, run_analysis
from .common import area_out, get_area, visible_to

router = APIRouter(prefix="/areas", tags=["áreas"])


def _apply_geometry(area: Area, geojson: dict) -> None:
    try:
        g = geo.parse_geometry(geojson)
    except geo.GeometryError as exc:
        raise HTTPException(422, str(exc)) from exc
    area.geometry = geojson.get("geometry", geojson) if geojson.get("type") == "Feature" else geojson
    area.geometry_type = g.geom_type
    area.metric_crs = geo.metric_crs_for(g)
    area.bbox = geo.bbox(g)


def _check_indicators(codes: list[str]) -> None:
    cat = catalog_index()
    bad = [c for c in codes if c not in cat]
    if bad:
        raise HTTPException(422, f"Indicadores desconocidos: {', '.join(bad)}")


def create_area(db: Session, user: User, body: AreaIn, simulated: bool = False) -> Area:
    area = Area(id=str(uuid.uuid4()), code=f"AR-{uuid.uuid4().hex[:8].upper()}", org_id=user.org_id,
                created_by=user.id, is_simulated=simulated)
    _apply_geometry(area, body.geometry)
    data = body.model_dump(exclude={"geometry"})
    if data["indicators"] is None:
        data["indicators"] = default_indicators_for(body.domain)
    _check_indicators(data["indicators"])
    hz = data.pop("hazards", None) or []
    for k, v in data.items():
        setattr(area, k, v)
    try:
        amenazas.apply(area, hz)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.add(area)
    db.flush()
    ledger.record_area(db, area)
    audit(db, user, "area", area.id, "creada", area_id=area.id, nombre=area.name)
    run_analysis(db, area, "creacion_area", user.id)
    return area


@router.get("", response_model=list[AreaOut])
def list_areas(
    domain: str | None = None,
    q: str | None = None,
    bbox: str | None = Query(None, description="oeste,sur,este,norte en WGS 84"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Area).where(Area.org_id == user.org_id, Area.archived.is_(False))
    if domain:
        stmt = stmt.where(Area.domain == domain)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(Area.name.ilike(like), Area.code.ilike(like), Area.admin_location.ilike(like)))
    areas = visible_to(db, user, db.scalars(stmt.order_by(Area.created_at.desc())).all())
    if bbox:
        try:
            w, s, e, n = (float(x) for x in bbox.split(","))
        except ValueError as exc:
            raise HTTPException(422, "bbox debe tener 4 números: oeste,sur,este,norte") from exc
        if is_postgres(db):
            ids = set(db.execute(text(
                "SELECT id FROM areas WHERE org_id = :o AND geom && ST_MakeEnvelope(:w,:s,:e,:n,4326) "
                "AND ST_Intersects(geom, ST_MakeEnvelope(:w,:s,:e,:n,4326))"
            ), {"o": user.org_id, "w": w, "s": s, "e": e, "n": n}).scalars())
            areas = [a for a in areas if a.id in ids]
        else:
            from shapely.geometry import box

            env = box(w, s, e, n)
            areas = [a for a in areas if geo.parse_geometry(a.geometry).intersects(env)]
    return [area_out(db, a) for a in areas]


class OverlapIn(BaseModel):
    geometry: dict


@router.post("/superpuestas")
def overlapping_areas(body: OverlapIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Áreas ya creadas que cubren parte del mismo lugar. Se consulta antes de crear una nueva para que las fotos
    y los análisis de un sitio no queden repartidos entre varias áreas."""
    try:
        new = geo.parse_geometry(body.geometry)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(422, "Geometría no válida") from exc
    if new.is_empty or new.area == 0:
        return []
    out = []
    for a in db.scalars(select(Area).where(Area.org_id == user.org_id, Area.archived.is_(False))).all():
        g = geo.parse_geometry(a.geometry)
        if not g.intersects(new):
            continue
        inter = g.intersection(new).area
        share_new, share_old = inter / new.area, inter / g.area if g.area else 0
        if max(share_new, share_old) < 0.05:  # se tocan apenas en el borde
            continue
        out.append({"id": a.id, "code": a.code, "name": a.name, "domain": a.domain,
                    "cubre_nueva_pct": round(100 * share_new), "cubre_existente_pct": round(100 * share_old)})
    return sorted(out, key=lambda x: -max(x["cubre_nueva_pct"], x["cubre_existente_pct"]))


@router.post("", response_model=AreaOut, status_code=201)
def post_area(body: AreaIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = create_area(db, user, body)
    db.commit()
    _prepare_data(area)
    act = _activate(db, area, user, list(area.hazards or [])) if area.hazards else None
    out = area_out(db, area, detail=True)
    out.activacion = act
    return out


def _prepare_data(area: Area) -> None:
    """Si el área usa datos diarios (lluvia, caudal, focos, exposición…), se consultan enseguida en segundo plano
    (no en las pruebas)."""
    from ..config import settings
    from ..services import hazards

    if settings.scheduler_enabled and hazards.needs(area):
        hazards.prepare_in_background(area.id)


def satellite_plan(db: Session, area: Area, new_hazards: list[str]) -> dict:
    """Qué análisis de satélite piden las amenazas y aún no tiene el área, y qué factores del pasado conviene buscar
    para las amenazas recién elegidas. Si el área es demasiado grande para las imágenes, lo dice."""
    from ..models import HistoryJob
    from ..services import history

    used = set(db.scalars(select(Observation.variable).where(Observation.area_id == area.id,
                                                              Observation.origin.in_(["sentinel2", "sentinel1"]))).all())
    want = amenazas.satellite_for(area.hazards or [])
    missing = [k for k in want if history.VARIABLE.get(k) not in used]
    factors = amenazas.factors_for(new_hazards)
    busy = db.scalars(select(HistoryJob).where(HistoryJob.area_id == area.id,
                                               HistoryJob.status.in_(["en_cola", "en_curso"]))).first()
    too_big = history.window_km2(area.bbox) > history.MAX_KM2
    return {"imagenes": [] if too_big else missing, "factores": factors, "ocupada": busy is not None,
            "area_grande": too_big and bool(missing)}


def _activate(db: Session, area: Area, user: User, new_hazards: list[str]) -> dict | None:
    """Al elegir amenazas se lanza solo, en segundo plano, el análisis del pasado con lo que les falta
    (no en las pruebas, igual que los datos diarios)."""
    from datetime import date

    from ..config import settings
    from ..models import HistoryJob
    from ..services import history

    plan = satellite_plan(db, area, new_hazards)
    todo = list(dict.fromkeys([*plan["imagenes"], *plan["factores"]]))
    if not todo or plan["ocupada"] or not settings.scheduler_enabled:
        return {**plan, "lanzado": False}
    job = HistoryJob(area_id=area.id, requested_by=user.id, analyses=sorted(todo), start_year=date.today().year - 5,
                     message="En cola: lo pidió la elección de amenazas")
    db.add(job)
    db.commit()
    history.start(job.id)
    return {**plan, "lanzado": True, "trabajo": job.id}


class ImportIn(BaseModel):
    geojson: dict
    domain: str = "otro"
    name_property: str = "name"


@router.post("/import", response_model=list[AreaOut], status_code=201)
def import_geojson(body: ImportIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    gj = body.geojson
    if gj.get("type") == "FeatureCollection":
        feats = gj.get("features") or []
    elif gj.get("type") == "Feature":
        feats = [gj]
    else:
        feats = [{"type": "Feature", "geometry": gj, "properties": {}}]
    if not feats:
        raise HTTPException(422, "El GeoJSON no contiene entidades")
    if len(feats) > 200:
        raise HTTPException(422, "Máximo 200 entidades por importación")
    created = []
    for i, f in enumerate(feats, 1):
        props = f.get("properties") or {}
        name = str(props.get(body.name_property) or props.get("nombre") or f"Área importada {i}")
        try:
            area = create_area(db, user, AreaIn(name=name[:200], domain=props.get("domain", body.domain),
                                                geometry=f.get("geometry") or {}))
        except HTTPException as exc:
            db.rollback()
            raise HTTPException(422, f"Entidad {i}: {exc.detail}") from exc
        created.append(area)
    db.commit()
    return [area_out(db, a) for a in created]


@router.get("/archivadas")
def archived_areas(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Áreas archivadas, con cuántas fotos de campo reales tiene cada una. La administración ve todas; los demás,
    las que crearon."""
    from ..models import Observation

    q = select(Area).where(Area.org_id == user.org_id, Area.archived.is_(True))
    if "administrador" not in user.roles:
        q = q.where(Area.created_by == user.id)
    rows = db.scalars(q.order_by(Area.name)).all()
    out = []
    for a in rows:
        photos = db.scalar(select(func.count()).select_from(Observation).where(
            Observation.area_id == a.id, Observation.origin == "captura_campo", Observation.superseded.is_(False)))
        real = db.scalar(select(func.count()).select_from(Observation).where(
            Observation.area_id == a.id, Observation.is_simulated.is_(False)))
        out.append({"id": a.id, "code": a.code, "name": a.name, "domain": a.domain, "is_simulated": a.is_simulated,
                    "fotos_campo": photos, "registros_reales": real, "updated_at": a.updated_at})
    return out


@router.get("/{area_id}", response_model=AreaOut)
def get_one(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return area_out(db, get_area(db, user, area_id), detail=True)


@router.patch("/{area_id}", response_model=AreaOut)
def patch_area(area_id: str, body: AreaUpdate, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    data = body.model_dump(exclude_unset=True)
    changes = {}
    if "geometry" in data:
        changes["geometria_anterior"] = area.geometry
        _apply_geometry(area, data.pop("geometry"))
        # La pendiente era de la geometría anterior: se descarta para que se calcule de nuevo.
        for o in db.scalars(select(Observation).where(Observation.area_id == area.id,
                                                      Observation.variable == "pendiente_grados",
                                                      Observation.superseded.is_(False))):
            o.superseded = True
    if "indicators" in data and data["indicators"] is not None:
        _check_indicators(data["indicators"])
    if "domain" in data and data["domain"] != area.domain and "indicators" not in data:
        # Al cambiar de dominio se suman los indicadores propios del nuevo; los que ya tenía se conservan,
        # para no perder la serie de lo que se venía midiendo.
        data["indicators"] = list(dict.fromkeys([*(area.indicators or []), *default_indicators_for(data["domain"])]))
    hz = data.pop("hazards", None)
    for k, v in data.items():
        if getattr(area, k) == v:
            continue
        changes[k] = {"antes": str(getattr(area, k)), "despues": str(v)}
        setattr(area, k, v)
    if hz is not None or "domain" in changes:
        # Las amenazas pertenecen al dominio: si este cambió sin decir cuáles, se quitan las que eran del anterior.
        before = list(area.hazards or [])
        wanted = hz if hz is not None else [c for c in before if amenazas.index().get(c, {}).get("dominio") == area.domain]
        try:
            added = amenazas.apply(area, wanted)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if area.hazards != before:
            changes["hazards"] = {"antes": ", ".join(before), "despues": ", ".join(area.hazards), **added}
    if {"geometria_anterior", "name", "domain", "hazards"} & changes.keys():
        ledger.record_area(db, area, "area_editada")
    audit(db, user, "area", area.id, "editada", area_id=area.id, cambios=changes)
    run_analysis(db, area, "edicion_area", user.id)
    db.commit()
    _prepare_data(area)
    act = None
    if "hazards" in changes:
        added = [c for c in (area.hazards or []) if c not in (changes["hazards"]["antes"] or "").split(", ")]
        act = _activate(db, area, user, added)
    out = area_out(db, area, detail=True)
    out.activacion = act
    return out


@router.post("/{area_id}/restaurar")
def restore_area(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Restaurar un área archivada: quien la creó o la administración."""
    area = db.get(Area, area_id)
    if area is None or area.org_id != user.org_id or not area.archived:
        raise HTTPException(404, "Área archivada no encontrada")
    if "administrador" not in user.roles and area.created_by != user.id:
        raise HTTPException(403, "Solo quien creó el área o la administración pueden restaurarla")
    area.archived = False
    audit(db, user, "area", area.id, "restaurada", area_id=area.id)
    db.commit()
    return {"id": area.id, "restaurada": True}


def _owner(area: Area, user: User) -> None:
    # Archivar y eliminar: solo quien creó el área.
    if area.created_by != user.id:
        raise HTTPException(403, "Solo la persona que creó el área puede archivarla o eliminarla")


@router.post("/{area_id}/archivar")
def archive_area(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Archivar: el área deja de mostrarse en listas y mapas, pero se conserva completa y se puede restaurar."""
    area = get_area(db, user, area_id)
    _owner(area, user)
    area.archived = True
    audit(db, user, "area", area.id, "archivada", area_id=area.id, por="creador")
    db.commit()
    return {"id": area.id, "archivada": True}


def _delete_blockers(db: Session, area: Area) -> list[str]:
    """Razones por las que un área no se puede eliminar para siempre (sí archivar)."""
    from ..models import Evidence, PublishedCase

    out = []
    others = db.scalar(select(func.count()).select_from(Evidence).where(
        Evidence.area_id == area.id, Evidence.created_by.is_not(None), Evidence.created_by != area.created_by))
    if others:
        out.append(f"tiene {others} foto{'s' if others != 1 else ''} de otras personas")
    pub = db.scalar(select(func.count()).select_from(PublishedCase).where(PublishedCase.area_id == area.id))
    if pub:
        out.append("tiene un expediente publicado en VERIFICAR")
    return out


@router.delete("/{area_id}", status_code=204)
def delete_area(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Eliminar para siempre: el área, sus observaciones, fotos, alertas y su cadena. No se puede deshacer.

    No se permite si el área tiene fotos de otras personas o un expediente publicado: esa evidencia no es solo de
    quien creó el área. En ese caso se puede archivar."""
    area = db.get(Area, area_id)
    if area is None or area.org_id != user.org_id:
        raise HTTPException(404, "Área no encontrada")
    _owner(area, user)
    why = _delete_blockers(db, area)
    if why:
        raise HTTPException(409, "No se puede eliminar porque " + " y ".join(why) + ". Puede archivarla.")
    from ..services import storage

    files = storage.remove_area(area.org_id, area.id, db)
    # La bitácora general guarda que existió y quién la eliminó (sin el área, que ya no existe).
    audit(db, user, "area", area.id, "eliminada", org_id=area.org_id, codigo=area.code, nombre=area.name,
          dominio=area.domain, archivos=files)
    aid = area.id
    db.expunge(area)
    # Las tablas del área tienen ON DELETE CASCADE: observaciones, evidencias, alertas, cadena, análisis…
    if is_postgres(db):
        # La cadena es de solo anexión; este permiso vale solo para esta transacción y solo para esta área.
        db.execute(text("SELECT set_config('satgrd.eliminar_area', :a, true)"), {"a": aid})
    db.execute(sa_delete(Area).where(Area.id == aid))
    db.commit()


class BaselineIn(BaseModel):
    variable: str
    observation_id: str


@router.put("/{area_id}/baseline", response_model=AreaOut)
def set_baseline(area_id: str, body: BaselineIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    obs = db.get(Observation, body.observation_id)
    if obs is None or obs.area_id != area.id:
        raise HTTPException(404, "Observación no encontrada en el área")
    if obs.variable != body.variable:
        raise HTTPException(422, f"La observación es de la variable '{obs.variable}', no '{body.variable}'")
    if obs.superseded or obs.quality == "no_valida":
        raise HTTPException(422, "La línea base debe ser una observación vigente y válida")
    bl = dict(area.baseline or {})
    previous = bl.get(body.variable)
    bl[body.variable] = obs.id
    area.baseline = bl
    audit(db, user, "area", area.id, "linea_base", area_id=area.id, variable=body.variable,
          anterior=previous, nueva=obs.id)
    run_analysis(db, area, "cambio_linea_base", user.id)
    db.commit()
    return area_out(db, area, detail=True)


@router.get("/{area_id}/history")
def history(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    logs = db.scalars(select(AuditLog).where(AuditLog.area_id == area.id).order_by(AuditLog.at.desc())).all()
    alerts = db.scalars(select(Alert).where(Alert.area_id == area.id)).all()
    events = [
        {"at": e.at, "tipo": "alerta", "usuario": e.user_name, "accion": e.action, "entidad": a.code,
         "detalle": e.comment or f"{e.from_status or ''} → {e.to_status or ''}"}
        for a in alerts for e in a.events
    ]
    if user.guest:  # sin nombres de personas ni el registro interno, que guarda correos
        return sorted(({**e, "usuario": ""} for e in events), key=lambda x: x["at"], reverse=True)
    events += [{"at": l.at, "tipo": l.entity, "usuario": l.user_name, "accion": l.action, "entidad": l.entity_id,
                "detalle": l.details} for l in logs]
    return sorted(events, key=lambda x: x["at"], reverse=True)
