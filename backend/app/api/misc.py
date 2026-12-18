from __future__ import annotations

import re
from datetime import timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..adapters.base import CopernicusStacAdapter, get_adapter
from ..config import settings
from ..db import get_db
from ..models import ActionPlan, Alert, Area, DataSource, Observation, User, utcnow
from ..schemas import SourceOut
from ..security import current_user, writer
from ..services.alerts import OPEN
from ..services.audit import audit
from ..services.indicators import latest_results
from .common import alert_out, can_see, get_area, visible_to

router = APIRouter(tags=["general"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "database": db.get_bind().dialect.name}


@router.get("/public/signing-key")
def signing_key():
    """Clave pública de firma de los expedientes (sin autenticación)."""
    from ..services import signing

    return {"algoritmo": "Ed25519", "clave_publica": signing.public_key_b64(), "huella": signing.fingerprint(),
            "instancia": settings.instance_name, "url": settings.public_url, "aviso": settings.demo_notice}


@router.get("/sources", response_model=list[SourceOut])
def sources(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(DataSource).order_by(DataSource.name)).all()


@router.post("/sources/{code}/check", response_model=SourceOut)
def check_source(code: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    src = db.scalars(select(DataSource).where(DataSource.code == code)).first()
    if src is None:
        raise HTTPException(404, "Fuente no encontrada")
    h = get_adapter(src.adapter).health()
    src.last_status, src.last_status_detail, src.last_check_at = h.status, h.detail, utcnow()
    audit(db, user, "fuente", src.id, "verificada", estado=h.status)
    db.commit()
    return src


@router.get("/sources/copernicus/search")
def copernicus_search(area_id: str, date_from: str, date_to: str, collection: str = "sentinel-2-l2a",
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Consulta real al catálogo STAC (Fase 2, experimental). Falla de forma explícita si no hay conexión."""
    area = get_area(db, user, area_id)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_from) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_to):
        raise HTTPException(422, "Fechas en formato AAAA-MM-DD")
    try:
        data = CopernicusStacAdapter().search(area.bbox, date_from, date_to, collection)
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"No se pudo consultar Copernicus STAC: {type(exc).__name__}: {exc}") from exc
    items = [{"id": f.get("id"), "fecha": f.get("properties", {}).get("datetime"),
              "nubosidad": f.get("properties", {}).get("eo:cloud_cover"),
              "plataforma": f.get("properties", {}).get("platform")} for f in data.get("features", [])]
    return {"fuente": settings.copernicus_stac_url, "coleccion": collection, "n": len(items), "items": items}


COORD = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*[,; ]\s*(-?\d+(?:[.,]\d+)?)\s*$")


@router.get("/geocode")
def geocode(q: str, _: User = Depends(current_user)):
    m = COORD.match(q)
    if m:
        lat, lon = (float(x.replace(",", ".")) for x in m.groups())
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise HTTPException(422, "Coordenadas fuera de rango (lat −90..90, lon −180..180)")
        return [{"name": f"Coordenadas {lat:.6f}, {lon:.6f}", "lat": lat, "lon": lon, "bbox": None, "origen": "coordenadas"}]
    try:
        r = httpx.get(f"{settings.nominatim_url.rstrip('/')}/search",
                      params={"q": q, "format": "jsonv2", "limit": 8, "accept-language": "es"},
                      headers={"User-Agent": settings.nominatim_user_agent}, timeout=settings.external_timeout_s)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, f"Servicio de búsqueda geográfica no disponible ({type(exc).__name__}). "
                                 "Puede introducir coordenadas 'lat, lon'.") from exc
    out = []
    for it in r.json():
        bb = it.get("boundingbox")
        out.append({"name": it.get("display_name"), "lat": float(it["lat"]), "lon": float(it["lon"]),
                    "bbox": [float(bb[2]), float(bb[0]), float(bb[3]), float(bb[1])] if bb else None,
                    "origen": "Nominatim/OpenStreetMap"})
    return out


PHOTON_URL = "https://photon.komoot.io/api/"
_SUGGEST_CACHE: dict[str, list] = {}


@router.get("/geocode/sugerencias")
def geocode_suggest(q: str, lat: float | None = None, lon: float | None = None, _: User = Depends(current_user)):
    """Sugerencias de lugares mientras se escribe (Photon, hecho para autocompletar con datos de OpenStreetMap).

    Nominatim no permite autocompletar en su servidor público; por eso «Buscar» sigue usando /geocode y las
    sugerencias salen de aquí. Si Photon no responde, se devuelve una lista vacía y la búsqueda normal sigue."""
    text = q.strip()
    if len(text) < 3:
        return []
    key = f"{text.lower()}|{round(lat, 1) if lat is not None else ''}|{round(lon, 1) if lon is not None else ''}"
    if key in _SUGGEST_CACHE:
        return _SUGGEST_CACHE[key]
    params: dict = {"q": text, "limit": 6}
    if lat is not None and lon is not None:
        params.update(lat=lat, lon=lon)  # da prioridad a lo cercano al mapa que se está viendo
    try:
        r = httpx.get(PHOTON_URL, params=params, headers={"User-Agent": settings.nominatim_user_agent},
                      timeout=min(settings.external_timeout_s, 6))
        r.raise_for_status()
        feats = r.json().get("features", [])
    except (httpx.HTTPError, ValueError):
        return []
    out = []
    for f in feats:
        pr, (x, y) = f.get("properties", {}), f.get("geometry", {}).get("coordinates", [None, None])
        if x is None:
            continue
        where = ", ".join(dict.fromkeys(v for v in (pr.get("city") or pr.get("county"), pr.get("state"), pr.get("country")) if v and v != pr.get("name")))
        ext = pr.get("extent")  # [oeste, norte, este, sur]
        out.append({"name": pr.get("name") or pr.get("street") or "", "detalle": where, "lat": y, "lon": x,
                    "bbox": [ext[0], ext[3], ext[2], ext[1]] if ext and len(ext) == 4 else None,
                    "origen": "Photon/OpenStreetMap"})
    if len(_SUGGEST_CACHE) > 2000:
        _SUGGEST_CACHE.clear()
    _SUGGEST_CACHE[key] = out
    return out


@router.get("/dashboard/summary")
def summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    areas = visible_to(db, user, db.scalars(select(Area).where(Area.org_id == user.org_id,
                                                               Area.archived.is_(False))).all())
    ids = [a.id for a in areas]
    n_obs = db.scalar(select(func.count()).select_from(Observation).where(
        Observation.area_id.in_(ids), Observation.superseded.is_(False))) if ids else 0
    alerts = db.scalars(select(Alert).where(Alert.area_id.in_(ids), Alert.status.in_(OPEN))).all() if ids else []
    by_level = {lv: 0 for lv in ("informativa", "preventiva", "alta", "critica")}
    for a in alerts:
        by_level[a.level] += 1
    changed, pending_insp, stale, insufficient = [], [], [], 0
    for a in areas:
        res = {r.indicator_code: r for r in latest_results(db, a.id)}
        if any(al.area_id == a.id and al.alert_type in ("cambio_fisico", "umbral_superado", "nueva_zona_afectada",
                                                         "deterioro_persistente", "tendencia_anormal",
                                                         "aceleracion_desplazamiento") for al in alerts):
            changed.append(a.id)
        insp = res.get("GES-DIAS-INSPECCION")
        if insp and (insp.status == "datos_insuficientes" or (a.periodicity_days and insp.value and insp.value > a.periodicity_days)):
            pending_insp.append(a.id)
        last = res.get("CAL-DIAS-ULTIMA-OBS")
        if last is None or last.status == "datos_insuficientes" or (
                a.periodicity_days and last.value is not None and last.value > a.periodicity_days):
            stale.append(a.id)
        insufficient += sum(1 for r in res.values() if r.status == "datos_insuficientes")
    plans_pending = db.scalar(select(func.count()).select_from(ActionPlan).where(
        ActionPlan.area_id.in_(ids), ActionPlan.status.in_(["borrador", "propuesto", "aprobado", "en_ejecucion"]))) if ids else 0
    week_ago = utcnow() - timedelta(days=7)
    new_week = sum(1 for a in alerts if a.created_at >= week_ago)
    srcs = db.scalars(select(DataSource)).all()
    top = sorted((alert_out(a) for a in alerts), key=lambda x: -x.priority["puntuacion"])[:8]
    return {
        "areas": len(areas), "areas_simuladas": sum(a.is_simulated for a in areas),
        "observaciones": n_obs, "alertas_activas": by_level, "alertas_nuevas_7d": new_week,
        "areas_con_cambios": len(changed), "areas_inspeccion_pendiente": len(pending_insp),
        "areas_sin_datos_recientes": len(stale), "indicadores_datos_insuficientes": insufficient,
        "planes_pendientes": plans_pending,
        "fuentes": {"total": len(srcs), "conectadas": sum(s.last_status == "conectada" for s in srcs),
                    "sin_verificar": sum(s.last_status == "sin_verificar" for s in srcs)},
        "prioritarias": [t.model_dump() for t in top],
        "ids": {"areas_con_cambios": changed, "areas_inspeccion_pendiente": pending_insp,
                "areas_sin_datos_recientes": stale},
    }


@router.get("/areas/{area_id}/lugar")
def area_place(area_id: str, lang: str = "es", user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Nombre del lugar donde está el área (municipio, región, país), para la barra superior."""
    from ..models import Area
    from ..services import dossier

    area = db.get(Area, area_id)
    if not can_see(db, user, area):
        raise HTTPException(404, "Área no encontrada")
    name = dossier.place_name(db, area, lang)
    db.commit()
    return {"lugar": name}


@router.get("/geo/lugar")
def point_place(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), lang: str = "es",
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Nombre del lugar de un punto (barrio, municipio, región), para CAPTURAR y los sitios nuevos.
    Además dice en qué área de la organización cae el punto, o cuál está a menos de 100 m."""
    from ..api.capture import rank_areas
    from ..services import dossier

    name = dossier.point_name(db, lat, lon, lang)
    db.commit()
    ranked = rank_areas(db, user.org_id, lat, lon, limit=1)
    return {"lugar": name, "area": ranked[0] if ranked and ranked[0]["detectada"] else None}
