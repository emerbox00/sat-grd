"""Condiciones favorables a deslizamiento (remoción en masa).

No es un pronóstico. Junta tres piezas que el área puede tener:
- la pendiente del terreno (modelo de elevación, se calcula una vez);
- la lluvia acumulada de 3, 7 y 30 días comparada con lo que es alto en ese mismo lugar (cada día);
- las señales que la gente marca en CAPTURAR junto a una foto (grietas, árboles inclinados, agua que brota…).

Los indicadores GEO-PENDIENTE, GEO-LLUVIA-ACUM y GEO-SENALES-CAMPO leen las observaciones que guarda este módulo.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime, timedelta

import numpy as np
from shapely.geometry import Point, shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Area, Blob, DataSource, Observation, User, utcnow
from . import ledger
from .audit import audit
from .external import ARCHIVE, FORECAST, GEOD, ExternalError, _get, elevations

log = logging.getLogger("satgrd.deslizamiento")

IND_SLOPE, IND_RAIN, IND_SIGNALS = "GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "GEO-SENALES-CAMPO"
VAR_SLOPE, VAR_RAIN, VAR_SIGNALS = "pendiente_grados", "lluvia_indice", "senales_deslizamiento"

# Por debajo de esta pendiente máxima el terreno se toma como casi plano. El modelo de 90 m suaviza las laderas,
# así que el umbral es bajo a propósito: es preferible avisar de más que dejar fuera una ladera real.
FLAT_MAX_DEG = 10.0
WINDOWS = (3, 7, 30)
PERCENTILE = 95
THRESHOLD_YEARS = 10
THRESHOLD_TTL_DAYS = 30

SIGNALS = {
    "grietas_suelo": "Grietas nuevas en el suelo",
    "grietas_obras": "Grietas en muros, vías o andenes",
    "inclinados": "Árboles, postes o cercas inclinados",
    "agua_brota": "Agua que brota donde antes no salía",
    "escalon": "Hundimiento o escalón en el terreno",
    "caida_material": "Caída de piedras o tierra",
}


# --------------------------------------------------------------------------- pendiente

def _grid(geom, spacing_m: float = 90.0, max_side: int = 12):
    """Malla regular sobre el área con separación de al menos 90 m (la del modelo de elevación)."""
    minx, miny, maxx, maxy = geom.bounds
    cy = (miny + maxy) / 2
    m_lon = GEOD.inv(minx, cy, minx + 1, cy)[2]
    m_lat = GEOD.inv(minx, miny, minx, miny + 1)[2]
    w, h = (maxx - minx) * m_lon, (maxy - miny) * m_lat
    nx = min(max_side, max(5, int(w / spacing_m) + 1))
    ny = min(max_side, max(5, int(h / spacing_m) + 1))
    # Un área chica se amplía alrededor de su centro para que la malla tenga al menos 5 × 5 puntos a 90 m.
    sx, sy = max(w / (nx - 1) if nx > 1 else 0, spacing_m), max(h / (ny - 1) if ny > 1 else 0, spacing_m)
    cx = (minx + maxx) / 2
    x0, y0 = cx - sx * (nx - 1) / 2 / m_lon, cy - sy * (ny - 1) / 2 / m_lat
    pts = [[(x0 + i * sx / m_lon, y0 + j * sy / m_lat) for i in range(nx)] for j in range(ny)]
    return pts, sx, sy


def slope_stats(geometry: dict) -> dict:
    geom = shape(geometry)
    pts, sx, sy = _grid(geom)
    ny, nx = len(pts), len(pts[0])
    flat = [p for row in pts for p in row]
    z = elevations(flat)
    Z = np.array([np.nan if v is None else v for v in z], dtype=float).reshape(ny, nx)
    if np.isnan(Z).all():
        raise ExternalError("Sin datos de elevación para esta zona (puede ser mar o una tesela no publicada)")
    gy, gx = np.gradient(Z, sy, sx)
    deg = np.degrees(np.arctan(np.hypot(gx, gy)))
    poly = geom.geom_type in ("Polygon", "MultiPolygon")
    # En un polígono grande se usan los puntos de dentro; en uno chico, una línea o un punto, toda la malla.
    inside = np.array([[(not poly) or geom.contains(Point(p)) for p in row] for row in pts])
    sel = deg[inside & ~np.isnan(deg)] if inside.sum() >= 9 else deg[~np.isnan(deg)]
    if sel.size == 0:
        raise ExternalError("No se pudo calcular la pendiente con los datos de elevación disponibles")
    mx = float(np.max(sel))
    return {
        "media_grados": round(float(np.mean(sel)), 1), "p90_grados": round(float(np.percentile(sel, 90)), 1),
        "max_grados": round(mx, 1), "puntos": int(sel.size), "separacion_m": round(min(sx, sy)),
        "aplica": mx >= FLAT_MAX_DEG, "umbral_plano_grados": FLAT_MAX_DEG,
        "fuente": "Copernicus DEM GLO-90 vía Open-Meteo",
    }


# --------------------------------------------------------------------------- lluvia

def _rolling(vals: list[float | None], n: int) -> list[float]:
    out = []
    for i in range(len(vals) - n + 1):
        w = vals[i:i + n]
        if all(v is not None for v in w):
            out.append(float(sum(w)))
    return out


def _cache_get(db: Session, key: str) -> dict | None:
    b = db.get(Blob, key)
    if b is None:
        return None
    try:
        return json.loads(b.content.decode())
    except ValueError:
        return None


def _cache_put(db: Session, key: str, data: dict) -> None:
    raw = json.dumps(data).encode()
    db.merge(Blob(key=key, content=raw, size_bytes=len(raw)))


def thresholds(db: Session, lat: float, lon: float, today: date | None = None) -> dict:
    """Lluvia alta para el lugar: percentil 95 de las sumas de 3, 7 y 30 días de los últimos 10 años.
    Se guarda un mes en la base para no repetir la consulta larga cada día."""
    today = today or utcnow().date()
    key = f"cache/lluvia_umbral/{lat:.2f},{lon:.2f}"
    hit = _cache_get(db, key)
    if hit and (today - date.fromisoformat(hit["calculado"])).days < THRESHOLD_TTL_DAYS:
        return hit
    end = today - timedelta(days=6)
    start = end.replace(year=end.year - THRESHOLD_YEARS)
    data = _get(ARCHIVE, {"latitude": round(lat, 4), "longitude": round(lon, 4), "start_date": start.isoformat(),
                          "end_date": end.isoformat(), "daily": "precipitation_sum", "timezone": "auto"})
    vals = (data.get("daily") or {}).get("precipitation_sum") or []
    if sum(v is not None for v in vals) < 365 * 3:
        raise ExternalError("El archivo de lluvia no tiene al menos 3 años de datos para este punto")
    out = {"calculado": today.isoformat(), "desde": start.isoformat(), "hasta": end.isoformat(),
           "percentil": PERCENTILE, "dias": sum(v is not None for v in vals)}
    for n in WINDOWS:
        sums = _rolling(vals, n)
        # En lugares muy secos el percentil puede dar casi cero: se pone un piso para no alarmar por una llovizna.
        out[str(n)] = round(max(float(np.percentile(sums, PERCENTILE)), 2.0 * n ** 0.5), 1)
    _cache_put(db, key, out)
    return out


def recent_rain(lat: float, lon: float) -> dict:
    """Lluvia diaria de los últimos 31 días hasta ayer y pronóstico de hoy y los dos días siguientes."""
    data = _get(FORECAST, {"latitude": round(lat, 4), "longitude": round(lon, 4), "daily": "precipitation_sum",
                           "past_days": 31, "forecast_days": 3, "timezone": "auto"})
    d = data.get("daily") or {}
    times, vals = d.get("time") or [], d.get("precipitation_sum") or []
    offset = timedelta(seconds=data.get("utc_offset_seconds") or 0)
    today = (utcnow() + offset).date().isoformat()
    past = [(t, v) for t, v in zip(times, vals) if t < today]
    future = [(t, v) for t, v in zip(times, vals) if t >= today]
    return {"hoy": today, "pasado": past, "pronostico": future}


def rain_index(thr: dict, rec: dict) -> dict:
    past = [v for _, v in rec["pasado"]]
    windows = []
    for n in WINDOWS:
        w = past[-n:]
        mm = round(sum(v or 0.0 for v in w), 1) if len(w) == n else None
        t = thr[str(n)]
        windows.append({"dias": n, "mm": mm, "umbral_mm": t, "veces_umbral": round(mm / t, 2) if mm is not None else None})
    valid = [w["veces_umbral"] for w in windows if w["veces_umbral"] is not None]
    fc = [v or 0.0 for _, v in rec["pronostico"]]
    fc3 = round(sum(fc), 1)
    # Lo que llevaría la ventana de 3 días si se cumple el pronóstico de hoy y mañana.
    nxt = [v or 0.0 for v in past[-1:]] + fc[:2]
    fc_ratio = round(sum(nxt) / thr["3"], 2) if len(nxt) == 3 else None
    idx = max(valid) if valid else None
    worst = max((w for w in windows if w["veces_umbral"] is not None), key=lambda w: w["veces_umbral"], default=None)
    return {"indice": idx, "ventanas": windows, "ventana_mayor": worst["dias"] if worst else None,
            "pronostico_3_dias_mm": fc3, "pronostico_veces_umbral_3d": fc_ratio,
            "hasta": rec["pasado"][-1][0] if rec["pasado"] else None,
            "umbral": {"percentil": thr["percentil"], "desde": thr["desde"], "hasta": thr["hasta"]},
            "fuente": "Open-Meteo (modelo y reanálisis, celda de 9 a 25 km)"}


def rain_summary(r: dict) -> str:
    parts = [f"{w['dias']} días: {w['mm']:g} mm (alto aquí: {w['umbral_mm']:g} mm)" for w in r["ventanas"] if w["mm"] is not None]
    head = ("Lluvia por encima de lo que es alto en este lugar" if (r["indice"] or 0) >= 1
            else "Lluvia dentro de lo habitual para este lugar")
    tail = f". Pronóstico de los próximos 3 días: {r['pronostico_3_dias_mm']:g} mm"
    return f"{head}. " + "; ".join(parts) + tail + "."


# --------------------------------------------------------------------------- registro

def _source(db: Session, code: str) -> DataSource | None:
    return db.scalars(select(DataSource).where(DataSource.code == code)).first()


def _add(db: Session, area: Area, user: User | None, variable: str, value: float | None, unit: str, source: str,
         method: str, details: dict, nature: str, when: datetime) -> Observation:
    src = _source(db, source)
    o = Observation(area_id=area.id, source_id=src.id if src else None, created_by=user.id if user else None,
                    kind="medicion", variable=variable, value=value, unit=unit, acquisition_date=when,
                    quality="aceptable", nature=nature, method=method, details=details, origin="sistema")
    db.add(o)
    db.flush()
    if src and (src.last_acquisition_date is None or when > src.last_acquisition_date):
        src.last_acquisition_date = when
    ledger.record_observation(db, o)
    if user:
        audit(db, user, "observacion", o.id, "registrada", area_id=area.id, variable=variable, valor=value)
    return o


def _latest(db: Session, area_id: str, variable: str) -> Observation | None:
    return db.scalars(select(Observation).where(Observation.area_id == area_id, Observation.variable == variable,
                                                Observation.superseded.is_(False))
                      .order_by(Observation.acquisition_date.desc()).limit(1)).first()


def _center(area: Area) -> tuple[float, float]:
    c = shape(area.geometry).centroid
    return c.y, c.x


def update_area(db: Session, area: Area, user: User | None = None, now: datetime | None = None) -> list[str]:
    """Guarda lo que falte del día: la pendiente si no está, la lluvia si no se registró hoy. Devuelve lo agregado."""
    now = now or utcnow()
    inds = set(area.indicators or [])
    added = []
    if inds & {IND_SLOPE, IND_RAIN} and _latest(db, area.id, VAR_SLOPE) is None:
        s = slope_stats(area.geometry)
        _add(db, area, user, VAR_SLOPE, s["media_grados"], "°", "dem",
             f"Pendiente media sobre {s['puntos']} puntos a {s['separacion_m']} m (diferencias centrales). "
             f"Máxima {s['max_grados']}°, percentil 90 {s['p90_grados']}°.", s, "medicion_calculada", now)
        added.append(VAR_SLOPE)
    if IND_RAIN in inds:
        last = _latest(db, area.id, VAR_RAIN)
        if last is None or last.acquisition_date.date() < now.date():
            lat, lon = _center(area)
            r = rain_index(thresholds(db, lat, lon, now.date()), recent_rain(lat, lon))
            if r["indice"] is not None:
                _add(db, area, user, VAR_RAIN, r["indice"], "× umbral", "meteo", rain_summary(r), r, "estimacion", now)
                added.append(VAR_RAIN)
    return added


def record_signals(db: Session, area: Area, user: User, capture: Observation, codes: list[str]) -> Observation | None:
    """Las señales que se marcaron junto a una foto de campo quedan como una observación enlazada a esa foto."""
    codes = [c for c in dict.fromkeys(codes) if c in SIGNALS]
    if not codes:
        return None
    labels = [SIGNALS[c] for c in codes]
    return _add(db, area, user, VAR_SIGNALS, float(len(codes)), "señales", "manual",
                "Señales marcadas en CAPTURAR junto a la foto " + capture.id[:8] + ": " + "; ".join(labels) + ".",
                {"senales": codes, "captura_id": capture.id, "relacion_autor": capture.author_relation or None},
                "observacion_original", capture.acquisition_date)


def areas_due(db: Session) -> list[Area]:
    rows = db.scalars(select(Area).where(Area.archived.is_(False))).all()
    return [a for a in rows if set(a.indicators or []) & {IND_SLOPE, IND_RAIN}]


def run_due(db: Session) -> dict:
    """Pasada diaria: pendiente pendiente y lluvia del día en cada área que tiene estos indicadores."""
    from .alerts import evaluate_rules
    from .indicators import run_analysis

    out = {"areas": 0, "actualizadas": 0, "fallidas": 0}
    for area in areas_due(db):
        out["areas"] += 1
        try:
            user = db.get(User, area.created_by) if area.created_by else None
            if update_area(db, area, user):
                run = run_analysis(db, area, "lluvia_diaria", user.id if user else None)
                evaluate_rules(db, area, run, "SAT-GRD")
                out["actualizadas"] += 1
            db.commit()
        except Exception:  # noqa: BLE001 - un área que falla no detiene a las demás
            db.rollback()
            log.exception("No se pudo actualizar la lluvia o la pendiente de %s", area.code)
            out["fallidas"] += 1
    return out


def prepare_in_background(area_id: str) -> None:
    """Al crear un área con estos indicadores se calcula enseguida, sin hacer esperar a quien la guardó."""
    def work():
        from ..db import SessionLocal
        from .alerts import evaluate_rules
        from .indicators import run_analysis

        with SessionLocal() as db:
            try:
                area = db.get(Area, area_id)
                if area is None:
                    return
                user = db.get(User, area.created_by) if area.created_by else None
                if update_area(db, area, user):
                    run = run_analysis(db, area, "lluvia_diaria", user.id if user else None)
                    evaluate_rules(db, area, run, "SAT-GRD")
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("Preparación de deslizamiento falló para %s", area_id)

    threading.Thread(target=work, name="deslizamiento-area", daemon=True).start()

