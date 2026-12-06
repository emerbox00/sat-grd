from __future__ import annotations

import re
from datetime import timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException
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
from .common import alert_out, get_area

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


@router.get("/dashboard/summary")
def summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    areas = db.scalars(select(Area).where(Area.org_id == user.org_id, Area.archived.is_(False))).all()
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
    """Nombre del lugar donde está el área (municipio, región, país), para la barra superior. Se consulta a
    Nominatim una vez por punto e idioma y se guarda en la base."""
    from shapely.geometry import shape

    from ..models import Area, Blob

    area = db.get(Area, area_id)
    if area is None or area.org_id != user.org_id:
        raise HTTPException(404, "Área no encontrada")
    c = shape(area.geometry).centroid
    lang = "en" if lang == "en" else "es"
    key = f"cache/lugar/{lang}/{c.y:.3f},{c.x:.3f}"
    hit = db.get(Blob, key)
    if hit is not None:
        return {"lugar": hit.content.decode() or None}
    # El centro de un área costera puede caer en el mar, donde Nominatim solo devuelve el país: se prueban
    # también algunos vértices del borde, uno por segundo como pide su política de uso.
    import time

    ring = list(shape(area.geometry).exterior.coords) if area.geometry.get("type") == "Polygon" else []
    tries = [(c.x, c.y)] + ring[:: max(1, len(ring) // 4)][:4]
    best, name = None, ""
    for i, (x, y) in enumerate(tries):
        if i:
            time.sleep(1.1)
        try:
            r = httpx.get(f"{settings.nominatim_url.rstrip('/')}/reverse",
                          params={"lat": f"{y:.5f}", "lon": f"{x:.5f}", "format": "jsonv2", "zoom": 10,
                                  "accept-language": lang},
                          headers={"User-Agent": settings.nominatim_user_agent}, timeout=settings.external_timeout_s)
            r.raise_for_status()
            ad = r.json().get("address", {})
        except (httpx.HTTPError, ValueError):
            continue
        local = next((ad[k] for k in ("city", "town", "village", "municipality", "county", "suburb") if ad.get(k)), None)
        parts = [p for p in (local, ad.get("state") or ad.get("region"), ad.get("country")) if p]
        cand = ", ".join(dict.fromkeys(parts))
        if cand and (best is None or len(parts) > best):
            best, name = len(parts), cand
        if local:
            break
    if best is None:
        return {"lugar": None}  # sin respuesta: no se guarda y se reintenta la próxima vez
    db.merge(Blob(key=key, content=name.encode(), size_bytes=len(name.encode())))
    db.commit()
    return {"lugar": name or None}
