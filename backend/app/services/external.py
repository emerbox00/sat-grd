"""Consultas a fuentes externas abiertas: clima (Open-Meteo) y relieve (Copernicus DEM GLO-90 vía Open-Meteo).

Toda respuesta incluye la fuente, la licencia y la hora de la consulta. Si la fuente no responde se lanza
ExternalError: nunca se devuelven valores inventados.
"""
from __future__ import annotations

import math
import threading
import time
from datetime import date, datetime, timedelta, timezone

import httpx
from pyproj import Geod
from shapely.geometry import LineString, Point, shape

from ..config import settings

GEOD = Geod(ellps="WGS84")
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
ELEVATION = "https://api.open-meteo.com/v1/elevation"

METEO_ATTRIB = ("Datos meteorológicos de Open-Meteo.com (CC BY 4.0), reanálisis ERA5/ERA5-Land de Copernicus "
                "Climate Change Service y modelos de servicios meteorológicos nacionales")
DEM_ATTRIB = ("Copernicus DEM GLO-90 (2021) © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, "
              "provisto en el marco del programa Copernicus; servido por Open-Meteo.com")


class ExternalError(RuntimeError):
    pass


_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()
TTL_S = 6 * 3600


def _get(url: str, params: dict) -> dict:
    key = url + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < TTL_S:
            return hit[1]
    try:
        r = httpx.get(url, params=params, timeout=settings.external_timeout_s * 2,
                      headers={"User-Agent": settings.nominatim_user_agent})
    except httpx.HTTPError as exc:
        raise ExternalError(f"Sin respuesta de {url}: {type(exc).__name__}") from exc
    if r.status_code >= 400:
        try:
            reason = r.json().get("reason", "")
        except ValueError:
            reason = r.text[:200]
        raise ExternalError(f"{url} respondió HTTP {r.status_code}: {reason}")
    data = r.json()
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[key] = (now, data)
    return data


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- clima

DAILY = ["precipitation_sum", "temperature_2m_max", "temperature_2m_min", "et0_fao_evapotranspiration"]


def climate(lat: float, lon: float, start: date, end: date) -> dict:
    """Serie diaria observada (reanálisis) más pronóstico de 7 días para un punto."""
    # El archivo de reanálisis llega con unos 5 días de retraso.
    last_archive = date.today() - timedelta(days=5)
    end_a = min(end, last_archive)
    if start > end_a:
        raise ExternalError("El periodo pedido es más reciente que el último dato disponible del reanálisis")
    if (end_a - start).days > 3660:
        raise ExternalError("El periodo máximo es de 10 años")
    hist = _get(ARCHIVE, {"latitude": round(lat, 4), "longitude": round(lon, 4), "start_date": start.isoformat(),
                          "end_date": end_a.isoformat(), "daily": ",".join(DAILY), "timezone": "auto"})
    d = hist.get("daily") or {}
    days = [{"fecha": t, "lluvia_mm": d["precipitation_sum"][i], "tmax_c": d["temperature_2m_max"][i],
             "tmin_c": d["temperature_2m_min"][i], "et0_mm": d["et0_fao_evapotranspiration"][i]}
            for i, t in enumerate(d.get("time", []))]
    rain = [x["lluvia_mm"] for x in days if x["lluvia_mm"] is not None]
    monthly: dict[str, float] = {}
    for x in days:
        if x["lluvia_mm"] is not None:
            monthly[x["fecha"][:7]] = monthly.get(x["fecha"][:7], 0.0) + x["lluvia_mm"]

    def max_window(n: int) -> dict | None:
        best = None
        for i in range(len(days) - n + 1):
            vals = [days[j]["lluvia_mm"] for j in range(i, i + n)]
            if any(v is None for v in vals):
                continue
            s = sum(vals)
            if best is None or s > best["mm"]:
                best = {"mm": round(s, 1), "desde": days[i]["fecha"], "hasta": days[i + n - 1]["fecha"]}
        return best

    fc = _get(FORECAST, {"latitude": round(lat, 4), "longitude": round(lon, 4), "forecast_days": 7,
                         "daily": "precipitation_sum,precipitation_probability_max,temperature_2m_max",
                         "timezone": "auto"})
    f = fc.get("daily") or {}
    forecast = [{"fecha": t, "lluvia_mm": f["precipitation_sum"][i], "prob_pct": f["precipitation_probability_max"][i],
                 "tmax_c": f["temperature_2m_max"][i]} for i, t in enumerate(f.get("time", []))]
    return {
        "punto": {"lat": hist.get("latitude"), "lon": hist.get("longitude"), "elevacion_celda_m": hist.get("elevation")},
        "periodo": {"desde": start.isoformat(), "hasta": end_a.isoformat()},
        "diario": days,
        "mensual": [{"mes": k, "lluvia_mm": round(v, 1)} for k, v in sorted(monthly.items())],
        "resumen": {
            "lluvia_total_mm": round(sum(rain), 1) if rain else None,
            "dias_con_lluvia": sum(1 for v in rain if v >= 1.0),
            "max_diaria": max(({"mm": x["lluvia_mm"], "fecha": x["fecha"]} for x in days if x["lluvia_mm"] is not None),
                              key=lambda z: z["mm"], default=None),
            "max_3_dias": max_window(3),
            "max_30_dias": max_window(30),
            "dias_sin_dato": sum(1 for x in days if x["lluvia_mm"] is None),
        },
        "pronostico_7_dias": forecast,
        "fuente": "Open-Meteo (archivo histórico y pronóstico)",
        "atribucion": METEO_ATTRIB,
        "limitaciones": ("Valores de una celda de reanálisis de unos 9 a 25 km, no de una estación en el sitio. "
                         "Subestima aguaceros convectivos locales. El último dato del reanálisis tiene unos 5 días "
                         "de retraso; el pronóstico es un modelo y cambia en cada actualización."),
        "consultado_en": _stamp(),
    }


# --------------------------------------------------------------------------- relieve

def _elev_key(lon: float, lat: float) -> str:
    return f"cache/elevacion/{lat:.5f},{lon:.5f}"


def _elev_cache_get(keys: list[str]) -> dict[str, float | None]:
    """La elevación de un punto no cambia: se guarda en la base para no depender del cupo diario del servicio."""
    try:
        from sqlalchemy import select

        from ..db import SessionLocal
        from ..models import Blob

        with SessionLocal() as db:
            rows = db.scalars(select(Blob).where(Blob.key.in_(keys))).all()
            return {r.key: (None if r.content == b"" else float(r.content.decode())) for r in rows}
    except Exception:  # noqa: BLE001 - sin base disponible se consulta el servicio
        return {}


def _elev_cache_put(items: dict[str, float | None]) -> None:
    try:
        from ..db import SessionLocal
        from ..models import Blob

        with SessionLocal() as db:
            for k, v in items.items():
                b = b"" if v is None else repr(v).encode()
                db.merge(Blob(key=k, content=b, size_bytes=len(b)))
            db.commit()
    except Exception:  # noqa: BLE001
        pass


def elevations(points: list[tuple[float, float]]) -> list[float | None]:
    """Elevación (m sobre el geoide EGM2008) para puntos (lon, lat), en lotes de 100. Lo ya consultado sale de la base."""
    keys = [_elev_key(p[0], p[1]) for p in points]
    known = _elev_cache_get(list(dict.fromkeys(keys)))
    todo = [(p, k) for p, k in zip(points, keys) if k not in known]
    fresh: dict[str, float | None] = {}
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]
        data = _get(ELEVATION, {"latitude": ",".join(f"{p[1]:.5f}" for p, _ in chunk),
                                "longitude": ",".join(f"{p[0]:.5f}" for p, _ in chunk)})
        vals = data.get("elevation")
        if not isinstance(vals, list) or len(vals) != len(chunk):
            raise ExternalError("Respuesta de elevación incompleta")
        for (_, k), v in zip(chunk, vals):
            fresh[k] = None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)
    if fresh:
        _elev_cache_put(fresh)
    known.update(fresh)
    return [known[k] for k in keys]


def _profile_line(geom) -> LineString:
    if geom.geom_type == "LineString":
        return geom
    if geom.geom_type == "MultiLineString":
        return max(geom.geoms, key=lambda g: g.length)
    if geom.geom_type == "Point":
        x, y = geom.x, geom.y
        return LineString([(x - 0.01, y), (x + 0.01, y)])
    minx, miny, maxx, maxy = geom.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    if (maxx - minx) * math.cos(math.radians(cy)) >= (maxy - miny):
        return LineString([(minx, cy), (maxx, cy)])
    return LineString([(cx, miny), (cx, maxy)])


def relief(geometry: dict) -> dict:
    geom = shape(geometry)
    # Perfil: 80 puntos a lo largo del eje principal.
    line = _profile_line(geom)
    n = 80
    pts = [line.interpolate(i / (n - 1), normalized=True) for i in range(n)]
    coords = [(p.x, p.y) for p in pts]
    dist = [0.0]
    for a, b in zip(coords, coords[1:]):
        dist.append(dist[-1] + GEOD.inv(a[0], a[1], b[0], b[1])[2])
    # Malla: hasta 10 x 10 puntos dentro del área (o sobre el corredor).
    minx, miny, maxx, maxy = geom.bounds
    pad = 0.0 if geom.geom_type in ("Polygon", "MultiPolygon") else 0.002
    minx, miny, maxx, maxy = minx - pad, miny - pad, maxx + pad, maxy + pad
    k = 10
    grid = [(minx + (maxx - minx) * (i + .5) / k, miny + (maxy - miny) * (j + .5) / k) for j in range(k) for i in range(k)]
    inside = [g for g in grid if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.contains(Point(g))] or grid
    zs = elevations(coords + inside)
    prof_z, grid_z = zs[:n], zs[n:]
    valid = [z for z in grid_z + prof_z if z is not None]
    if not valid:
        raise ExternalError("Sin datos de elevación para esta zona (puede ser mar o una tesela no publicada)")
    slopes = []
    for i in range(1, n):
        if prof_z[i] is not None and prof_z[i - 1] is not None and dist[i] > dist[i - 1]:
            slopes.append(abs(prof_z[i] - prof_z[i - 1]) / (dist[i] - dist[i - 1]) * 100)
    spacing = (dist[-1] / (n - 1)) if n > 1 else 0
    return {
        "estadisticas": {"min_m": round(min(valid), 1), "max_m": round(max(valid), 1),
                         "media_m": round(sum(valid) / len(valid), 1), "desnivel_m": round(max(valid) - min(valid), 1),
                         "pendiente_media_perfil_pct": round(sum(slopes) / len(slopes), 1) if slopes else None,
                         "pendiente_max_perfil_pct": round(max(slopes), 1) if slopes else None,
                         "puntos_muestreados": len(valid)},
        "perfil": [{"distancia_m": round(d, 1), "elevacion_m": z, "lon": round(c[0], 6), "lat": round(c[1], 6)}
                   for d, z, c in zip(dist, prof_z, coords)],
        "perfil_eje": "línea del corredor" if geom.geom_type in ("LineString", "MultiLineString") else "eje mayor del área",
        "espaciado_perfil_m": round(spacing, 1),
        "fuente": "Copernicus DEM GLO-90 vía Open-Meteo",
        "atribucion": DEM_ATTRIB,
        "limitaciones": ("Modelo digital de superficie de 90 m: incluye copas de árboles y edificios, y no resuelve "
                         "obras pequeñas, taludes ni cauces estrechos. Alturas sobre el geoide EGM2008. Para diseño o "
                         "estabilidad se requiere levantamiento topográfico o LiDAR."),
        "consultado_en": _stamp(),
    }
