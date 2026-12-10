"""Factores del pasado: lo que le ha pasado al lugar en las últimas décadas, más allá de las imágenes.

Cada factor lee un registro abierto y largo, lo compara con lo habitual en el mismo punto y guarda los episodios
fuera de lo común (fecha, magnitud y fuente). Con eso el informe puede decir por qué cambió lo que muestran las
imágenes y, con el tiempo, calibrar los umbrales con eventos reales del lugar.

Factores (y dominios a los que sirven):
- lluvias: aguaceros de 3 días y meses muy lluviosos (todos).
- rachas_secas: rachas largas sin lluvia (riesgos, agricultura).
- sequias: balance de agua de 90 días entre los más secos para la época (agricultura, riesgos).
- calor: olas de calor de 3 días o más y tendencia de la temperatura máxima (agricultura, urbano, riesgos).
- vientos: ráfagas muy fuertes (riesgos, urbano, infraestructura).
- crecientes: crecidas del río por encima de la de 2 años, desde 1984 (hidrología, infraestructura, urbano).
- oleaje: episodios de oleaje alto o mar de leva (hidrología, en la costa).
- sismos: terremotos de magnitud 4,5 o más a 150 km o menos, desde 1980 (geodinámica, infraestructura, urbano).
- enso: fases de El Niño y La Niña (todos; contexto regional, no del punto).
- focos: focos de calor de los últimos 12 meses, NASA FIRMS (riesgos, agricultura).
- cicatrices: posibles cicatrices de deslizamiento o quema en la serie de imágenes del área (geodinámica, riesgos).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, Observation, User, utcnow
from .external import ARCHIVE, ExternalError
from .narrative import fecha, n

log = logging.getLogger("satgrd.pasado")

SINCE = 1980
MAX_EVENTS = 150
USGS = "https://earthquake.usgs.gov/fdsnws/event/1/query"
ONI = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"

FACTORS: dict[str, dict] = {
    "lluvias": {"nombre": "Lluvias extremas", "dominios": ["infraestructura", "geodinamica", "hidrologia", "riesgos", "agricultura", "urbano", "otro"], "fuente": "meteo"},
    "rachas_secas": {"nombre": "Rachas secas largas", "dominios": ["riesgos", "agricultura"], "fuente": "meteo"},
    "sequias": {"nombre": "Sequías", "dominios": ["agricultura", "riesgos"], "fuente": "meteo"},
    "calor": {"nombre": "Calor extremo", "dominios": ["agricultura", "urbano", "riesgos"], "fuente": "meteo"},
    "vientos": {"nombre": "Vientos fuertes", "dominios": ["riesgos", "urbano", "infraestructura"], "fuente": "meteo"},
    "crecientes": {"nombre": "Crecientes del río", "dominios": ["hidrologia", "infraestructura", "urbano"], "fuente": "glofas"},
    "oleaje": {"nombre": "Oleaje alto y mar de leva", "dominios": ["hidrologia"], "fuente": "oleaje"},
    "sismos": {"nombre": "Sismos cercanos", "dominios": ["geodinamica", "infraestructura", "urbano"], "fuente": "usgs_sismos"},
    "enso": {"nombre": "El Niño y La Niña", "dominios": ["infraestructura", "geodinamica", "hidrologia", "riesgos", "agricultura", "urbano", "otro"], "fuente": "noaa_enso"},
    "focos": {"nombre": "Focos de calor del último año", "dominios": ["riesgos", "agricultura"], "fuente": "firms"},
    "cicatrices": {"nombre": "Posibles cicatrices de deslizamiento o quema", "dominios": ["geodinamica", "riesgos"], "fuente": "sentinel2"},
}
KEYS = set(FACTORS)


def defaults_for(domain: str) -> list[str]:
    return sorted(k for k, f in FACTORS.items() if domain in f["dominios"])


def _get(url: str, params: dict | None = None, text: bool = False):
    """Consulta larga (décadas de datos): más tiempo de espera que las consultas diarias."""
    try:
        r = httpx.get(url, params=params, timeout=150, headers={"User-Agent": settings.nominatim_user_agent})
    except httpx.HTTPError as exc:
        raise ExternalError(f"Sin respuesta de {url}: {type(exc).__name__}") from exc
    if r.status_code >= 400:
        raise ExternalError(f"{url} respondió HTTP {r.status_code}: {r.text[:200]}")
    return r.text if text else r.json()


def _episodes(days: list[str], flags: list[bool], vals: list[float | None]) -> list[dict]:
    """Agrupa días seguidos marcados en episodios con inicio, fin, duración y valor máximo."""
    out, cur = [], None
    for t, f, v in zip(days, flags, vals):
        if f:
            if cur is None:
                cur = {"inicio": t, "fin": t, "dias": 0, "pico": v, "pico_fecha": t}
            cur["fin"], cur["dias"] = t, cur["dias"] + 1
            if v is not None and (cur["pico"] is None or v > cur["pico"]):
                cur["pico"], cur["pico_fecha"] = v, t
        elif cur is not None:
            out.append(cur)
            cur = None
    if cur is not None:
        out.append(cur)
    return out


def _by_month_pct(days: list[str], vals: list[float | None], q: float) -> dict[str, float]:
    by: dict[str, list[float]] = {}
    for t, v in zip(days, vals):
        if v is not None:
            by.setdefault(t[5:7], []).append(v)
    return {m: float(np.percentile(v, q)) for m, v in by.items() if len(v) >= 30}


def _top(events: list[dict], key: str = "pico") -> list[dict]:
    """Los más fuertes primero si hay demasiados; después, en orden de fecha."""
    if len(events) > MAX_EVENTS:
        events = sorted(events, key=lambda e: -(e.get(key) or 0))[:MAX_EVENTS]
    return sorted(events, key=lambda e: e["fecha"])


# --------------------------------------------------------------------------- clima diario (Open-Meteo)

def climate_daily(lat: float, lon: float, today: date) -> dict:
    end = today - timedelta(days=6)
    d = _get(ARCHIVE, {"latitude": round(lat, 4), "longitude": round(lon, 4), "start_date": f"{SINCE}-01-01",
                       "end_date": end.isoformat(), "timezone": "auto",
                       "daily": "precipitation_sum,et0_fao_evapotranspiration,temperature_2m_max,wind_gusts_10m_max"})
    daily = d.get("daily") or {}
    if len(daily.get("time") or []) < 365 * 10:
        raise ExternalError("El archivo de clima no tiene al menos 10 años para este punto")
    return daily


def f_lluvias(c: dict) -> dict:
    t, p = c["time"], c["precipitation_sum"]
    p3 = [None] * 2 + [None if any(v is None for v in p[i - 2:i + 1]) else sum(p[i - 2:i + 1]) for i in range(2, len(p))]
    thr = float(np.percentile([v for v in p3 if v is not None], 99.5))
    eps = _episodes(t, [v is not None and v >= thr for v in p3], p3)
    ev = [{"fecha": e["pico_fecha"], "fin": e["fin"], "tipo": "aguacero", "magnitud": round(e["pico"], 1), "unidad": "mm en 3 días",
           "texto": f"Aguacero: {n(e['pico'])} mm en 3 días"} for e in eps]
    # Meses muy lluviosos frente al mismo mes de otros años
    months: dict[str, float] = {}
    for d_, v in zip(t, p):
        if v is not None:
            months[d_[:7]] = months.get(d_[:7], 0.0) + v
    by = {}
    for k, v in months.items():
        by.setdefault(k[5:7], []).append(v)
    p95 = {m: float(np.percentile(v, 95)) for m, v in by.items()}
    wet = [{"fecha": f"{k}-15", "tipo": "mes_lluvioso", "magnitud": round(v, 0), "unidad": "mm en el mes",
            "texto": f"Mes muy lluvioso: {n(v)} mm (lo alto para ese mes aquí: {n(p95[k[5:7]])} mm)"}
           for k, v in months.items() if v >= p95[k[5:7]] and v > 0]
    years = sorted({k[:4] for k in months})
    annual = [{"anio": y, "mm": round(sum(v for k, v in months.items() if k[:4] == y))} for y in years]
    big = max(ev, key=lambda e: e["magnitud"], default=None)
    res = (f"Desde {SINCE} hubo {len(ev)} aguaceros por encima de {n(thr)} mm en 3 días (lo que se supera el 0,5 % de los "
           f"días) y {len(wet)} meses muy lluviosos para su época."
           + (f" El mayor aguacero fue de {n(big['magnitud'])} mm, el {fecha(big['fecha'])}." if big else ""))
    return {"eventos": _top(ev + wet, "magnitud"), "serie_anual": annual, "umbral_3d_mm": round(thr, 1), "resumen": res}


def f_rachas_secas(c: dict) -> dict:
    t, p = c["time"], c["precipitation_sum"]
    streak, s = [], 0
    for v in p:
        s = 0 if v is None or v >= 1 else s + 1
        streak.append(s)
    thr = max(7, int(np.percentile(streak, 99)))
    ev = []
    for i in range(1, len(streak)):
        # Una racha termina el día que llueve; se guarda si llegó al umbral.
        if streak[i] == 0 and streak[i - 1] >= thr:
            ev.append({"fecha": t[i - streak[i - 1]], "fin": t[i - 1], "tipo": "racha_seca", "magnitud": streak[i - 1],
                       "unidad": "días sin lluvia", "texto": f"Racha seca de {streak[i - 1]} días"})
    longest = max(ev, key=lambda e: e["magnitud"], default=None)
    res = (f"Desde {SINCE} hubo {len(ev)} rachas de {thr} días o más sin lluvia." +
           (f" La más larga duró {longest['magnitud']} días y empezó el {fecha(longest['fecha'])}." if longest else ""))
    return {"eventos": _top(ev, "magnitud"), "umbral_dias": thr, "resumen": res}


def f_sequias(c: dict) -> dict:
    t, p, e = c["time"], c["precipitation_sum"], c.get("et0_fao_evapotranspiration") or []
    if not e or all(v is None for v in e):
        raise ExternalError("El archivo no trae evapotranspiración para este punto")
    bal = [None if a is None or b is None else a - b for a, b in zip(p, e)]
    b90 = [None] * 89 + [None if any(v is None for v in bal[i - 89:i + 1]) else sum(bal[i - 89:i + 1]) for i in range(89, len(bal))]
    p10 = _by_month_pct(t, b90, 10)
    flags = [v is not None and t_[5:7] in p10 and v <= p10[t_[5:7]] for t_, v in zip(t, b90)]
    eps = [x for x in _episodes(t, flags, [-v if v is not None else None for v in b90]) if x["dias"] >= 30]
    ev = [{"fecha": x["inicio"], "fin": x["fin"], "tipo": "sequia", "magnitud": x["dias"], "unidad": "días",
           "texto": f"Sequía de {x['dias']} días (balance de 90 días entre el 10 % más seco para la época; "
                    f"déficit máximo de {n(x['pico'])} mm)"} for x in eps]
    longest = max(ev, key=lambda e: e["magnitud"], default=None)
    res = (f"Desde {SINCE} hubo {len(ev)} sequías de un mes o más." +
           (f" La más larga empezó el {fecha(longest['fecha'])} y duró {longest['magnitud']} días." if longest else ""))
    return {"eventos": _top(ev, "magnitud"), "resumen": res}


def f_calor(c: dict) -> dict:
    t, tx = c["time"], c.get("temperature_2m_max") or []
    p99 = _by_month_pct(t, tx, 99)
    flags = [v is not None and t_[5:7] in p99 and v >= p99[t_[5:7]] for t_, v in zip(t, tx)]
    eps = [x for x in _episodes(t, flags, tx) if x["dias"] >= 3]
    ev = [{"fecha": x["inicio"], "fin": x["fin"], "tipo": "ola_calor", "magnitud": round(x["pico"], 1), "unidad": "°C máxima",
           "texto": f"Ola de calor de {x['dias']} días, máxima de {n(x['pico'])} °C"} for x in eps]
    yearly: dict[str, list[float]] = {}
    for t_, v in zip(t, tx):
        if v is not None:
            yearly.setdefault(t_[:4], []).append(v)
    ys = [(int(y), float(np.mean(v))) for y, v in yearly.items() if len(v) >= 330]
    trend = None
    if len(ys) >= 15:
        x = np.array([a for a, _ in ys], float)
        y = np.array([b for _, b in ys])
        trend = round(float(np.polyfit(x, y, 1)[0]) * 10, 2)
    res = (f"Desde {SINCE} hubo {len(ev)} olas de calor de 3 días o más (máximas entre el 1 % más alto para el mes)."
           + (f" La temperatura máxima media del año {'sube' if trend > 0 else 'baja'} {n(abs(trend), 2)} °C por década."
              if trend is not None else ""))
    return {"eventos": _top(ev, "magnitud"), "tendencia_c_decada": trend, "resumen": res}


def f_vientos(c: dict) -> dict:
    t, g = c["time"], c.get("wind_gusts_10m_max") or []
    vals = [v for v in g if v is not None]
    if len(vals) < 365 * 5:
        raise ExternalError("El archivo no trae ráfagas de viento suficientes para este punto")
    thr = float(np.percentile(vals, 99.5))
    eps = _episodes(t, [v is not None and v >= thr for v in g], g)
    ev = [{"fecha": x["pico_fecha"], "fin": x["fin"], "tipo": "viento", "magnitud": round(x["pico"]), "unidad": "km/h",
           "texto": f"Ráfagas de {n(x['pico'])} km/h"} for x in eps]
    top = max(ev, key=lambda e: e["magnitud"], default=None)
    res = (f"Desde {SINCE} hubo {len(ev)} días con ráfagas por encima de {n(thr)} km/h (el 0,5 % más fuerte)."
           + (f" La más fuerte, {n(top['magnitud'])} km/h, el {fecha(top['fecha'])}." if top else ""))
    return {"eventos": _top(ev, "magnitud"), "umbral_kmh": round(thr), "resumen": res}


# --------------------------------------------------------------------------- caudal, oleaje, sismos, ENSO, focos

def f_crecientes(lat: float, lon: float, today: date) -> dict:
    d = _get("https://flood-api.open-meteo.com/v1/flood", {"latitude": round(lat, 4), "longitude": round(lon, 4),
             "daily": "river_discharge", "start_date": "1984-01-01", "end_date": (today - timedelta(days=1)).isoformat()})
    t, q = (d.get("daily") or {}).get("time") or [], (d.get("daily") or {}).get("river_discharge") or []
    ym: dict[str, float] = {}
    for t_, v in zip(t, q):
        if v is not None:
            ym[t_[:4]] = max(ym.get(t_[:4], 0.0), v)
    if len(ym) < 10 or float(np.median(list(ym.values()))) < 0.5:
        return {"eventos": [], "aplica": False, "resumen": "GloFAS no tiene un río modelado de caudal apreciable a 5 km del área."}
    q2 = float(np.median(list(ym.values())))
    eps = _episodes(t, [v is not None and v >= q2 for v in q], q)
    ev = [{"fecha": x["pico_fecha"], "fin": x["fin"], "tipo": "creciente", "magnitud": round(x["pico"], 1), "unidad": "m³/s",
           "texto": f"Creciente de {n(x['pico'])} m³/s ({n(x['pico'] / q2, 2)} veces la de 2 años), {x['dias']} día{'s' if x['dias'] != 1 else ''} por encima"}
          for x in eps]
    top = max(ev, key=lambda e: e["magnitud"], default=None)
    res = (f"Desde 1984 el río superó {len(ev)} veces la crecida de 2 años ({n(q2)} m³/s)."
           + (f" La mayor creciente fue de {n(top['magnitud'])} m³/s, el {fecha(top['fecha'])}." if top else ""))
    return {"eventos": _top(ev, "magnitud"), "q2_m3s": round(q2, 1), "resumen": res}


def f_oleaje(lat: float, lon: float, today: date) -> dict:
    from .external import GEOD

    end = today - timedelta(days=6)
    d = _get("https://marine-api.open-meteo.com/v1/marine", {"latitude": round(lat, 4), "longitude": round(lon, 4),
             "daily": "wave_height_max", "start_date": f"{SINCE}-01-01", "end_date": end.isoformat(), "timezone": "auto"})
    plat, plon = d.get("latitude"), d.get("longitude")
    t, h = (d.get("daily") or {}).get("time") or [], (d.get("daily") or {}).get("wave_height_max") or []
    vals = [v for v in h if v is not None]
    if plat is None or GEOD.inv(lon, lat, plon, plat)[2] / 1000 > 50 or len(vals) < 365 * 5:
        return {"eventos": [], "aplica": False, "resumen": "El área está lejos del mar o el modelo de oleaje no tiene datos cerca."}
    thr = float(np.percentile(vals, 99))
    eps = _episodes(t, [v is not None and v >= thr for v in h], h)
    ev = [{"fecha": x["pico_fecha"], "fin": x["fin"], "tipo": "oleaje", "magnitud": round(x["pico"], 2), "unidad": "m",
           "texto": f"Oleaje alto: olas de {n(x['pico'])} m durante {x['dias']} día{'s' if x['dias'] != 1 else ''}"} for x in eps]
    top = max(ev, key=lambda e: e["magnitud"], default=None)
    res = (f"Desde {SINCE} hubo {len(ev)} episodios con olas de {n(thr)} m o más (el 1 % más alto)."
           + (f" El mayor, {n(top['magnitud'])} m, el {fecha(top['fecha'])}." if top else ""))
    return {"eventos": _top(ev, "magnitud"), "umbral_m": round(thr, 2), "resumen": res}


def f_sismos(lat: float, lon: float, today: date) -> dict:
    d = _get(USGS, {"format": "geojson", "starttime": f"{SINCE}-01-01", "endtime": today.isoformat(),
                    "latitude": round(lat, 4), "longitude": round(lon, 4), "maxradiuskm": 150, "minmagnitude": 4.5,
                    "orderby": "magnitude", "limit": 500})
    from .external import GEOD

    ev = []
    for f in d.get("features", []):
        p, c = f["properties"], f["geometry"]["coordinates"]
        km = GEOD.inv(lon, lat, c[0], c[1])[2] / 1000
        when = datetime.utcfromtimestamp(p["time"] / 1000).date().isoformat()
        ev.append({"fecha": when, "tipo": "sismo", "magnitud": p.get("mag"), "unidad": "magnitud",
                   "distancia_km": round(km), "profundidad_km": round(c[2]) if len(c) > 2 and c[2] is not None else None,
                   "texto": f"Sismo de magnitud {n(p.get('mag'))} a {n(km, 0)} km"
                            + (f", {n(c[2], 0)} km de profundidad" if len(c) > 2 and c[2] is not None else "")})
    top = max(ev, key=lambda e: e["magnitud"] or 0, default=None)
    res = (f"Desde {SINCE} hubo {len(ev)} sismos de magnitud 4,5 o más a 150 km o menos."
           + (f" El mayor fue de magnitud {n(top['magnitud'])}, a {top['distancia_km']} km, el {fecha(top['fecha'])}." if top else ""))
    return {"eventos": _top(ev, "magnitud"), "radio_km": 150, "resumen": res}


SEASON_MONTH = {"DJF": 1, "JFM": 2, "FMA": 3, "MAM": 4, "AMJ": 5, "MJJ": 6, "JJA": 7, "JAS": 8, "ASO": 9, "SON": 10,
                "OND": 11, "NDJ": 12}


def oni_table(text: str) -> list[tuple[str, float]]:
    rows = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4 and parts[0] in SEASON_MONTH:
            rows.append((f"{int(parts[1]):04d}-{SEASON_MONTH[parts[0]]:02d}", float(parts[3])))
    return rows


def f_enso(today: date) -> dict:
    rows = [r for r in oni_table(_get(ONI, text=True)) if r[0] >= f"{SINCE}-01"]
    ev, cur = [], None
    for ym, v in rows + [("9999-99", 0.0)]:
        phase = "nino" if v >= 0.5 else "nina" if v <= -0.5 else None
        if cur and phase != cur["fase"]:
            if cur["meses"] >= 5:
                name = "El Niño" if cur["fase"] == "nino" else "La Niña"
                ev.append({"fecha": cur["inicio"] + "-15", "fin": cur["fin"] + "-15", "tipo": cur["fase"],
                           "magnitud": cur["pico"], "unidad": "°C (ONI)",
                           "texto": f"{name} de {cur['meses']} meses, anomalía máxima de {n(cur['pico'], 1)} °C"})
            cur = None
        if phase and cur is None:
            cur = {"fase": phase, "inicio": ym, "fin": ym, "meses": 0, "pico": v}
        if cur:
            cur["fin"], cur["meses"] = ym, cur["meses"] + 1
            if abs(v) > abs(cur["pico"]):
                cur["pico"] = v
    last = rows[-1] if rows else None
    now = ("El Niño" if last and last[1] >= 0.5 else "La Niña" if last and last[1] <= -0.5 else "neutral") if last else None
    res = (f"Desde {SINCE}: {sum(e['tipo'] == 'nino' for e in ev)} episodios de El Niño y {sum(e['tipo'] == 'nina' for e in ev)} "
           f"de La Niña." + (f" El último trimestre registrado ({last[0]}) está en fase {now} (ONI {n(last[1], 1)} °C)." if last else ""))
    return {"eventos": ev, "fase_actual": now, "oni_actual": last[1] if last else None, "resumen": res}


def f_focos(area: Area, today: date) -> dict:
    from shapely.geometry import Point, shape
    from pyproj import Transformer

    from ..geo import reproject

    if not settings.firms_map_key:
        raise ExternalError("Falta la clave FIRMS_MAP_KEY para consultar focos de calor (es gratuita en NASA FIRMS).")
    t = Transformer.from_crs("EPSG:4326", area.metric_crs, always_xy=True).transform
    gm = reproject(t, shape(area.geometry))
    zone = gm.buffer(2000)
    back = Transformer.from_crs(area.metric_crs, "EPSG:4326", always_xy=True).transform
    w, s, e, nn = reproject(back, zone).bounds
    seen, ev = set(), []
    # 12 meses en tramos de 10 días: el producto estándar (SP) cubre lo viejo y el de tiempo casi real lo reciente.
    for k in range(37):
        end = today - timedelta(days=10 * k)
        for src in ("VIIRS_SNPP_SP", "VIIRS_NOAA20_NRT") if k > 5 else ("VIIRS_NOAA20_NRT", "VIIRS_SNPP_NRT"):
            url = (f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{settings.firms_map_key}/{src}/"
                   f"{w:.4f},{s:.4f},{e:.4f},{nn:.4f}/10/{end - timedelta(days=9)}")
            try:
                txt = _get(url, text=True)
            except ExternalError:
                continue
            for line in txt.splitlines()[1:]:
                c = line.split(",")
                if len(c) < 10 or c[9].lower() in ("l", "low"):
                    continue
                key = (round(float(c[0]), 3), round(float(c[1]), 3), c[5])
                if key in seen or not zone.contains(Point(t(float(c[1]), float(c[0])))):
                    continue
                seen.add(key)
                ev.append({"fecha": c[5], "tipo": "foco", "magnitud": float(c[12]) if len(c) > 12 and c[12] else None,
                           "unidad": "MW", "texto": f"Foco de calor a {n(gm.distance(Point(t(float(c[1]), float(c[0])))), 0)} m"})
    months: dict[str, int] = {}
    for x in ev:
        months[x["fecha"][:7]] = months.get(x["fecha"][:7], 0) + 1
    peak = max(months.items(), key=lambda kv: kv[1], default=None)
    res = (f"En los últimos 12 meses hubo {len(ev)} focos de calor a 2 km o menos del área."
           + (f" El mes con más focos fue {peak[0]} ({peak[1]})." if peak else ""))
    return {"eventos": _top(ev, "magnitud"), "por_mes": months, "resumen": res}


def f_cicatrices(db: Session, area: Area) -> dict:
    """Saltos bruscos entre escenas limpias seguidas: el suelo desnudo sube y el verdor cae a la vez. En geodinámica
    es la huella típica de un deslizamiento; en riesgos, de una quema. Es un indicio a nivel de área, no un mapa."""
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.superseded.is_(False),
                                               Observation.variable.in_(["suelo_desnudo_pct", "ndvi_medio"]))
                     .order_by(Observation.acquisition_date)).all()
    by: dict[str, dict] = {}
    for o in obs:
        by.setdefault(o.acquisition_date.date().isoformat(), {})[o.variable] = o.value
    pts = [(d_, v["suelo_desnudo_pct"], v["ndvi_medio"]) for d_, v in sorted(by.items())
           if v.get("suelo_desnudo_pct") is not None and v.get("ndvi_medio") is not None]
    if len(pts) < 6:
        return {"eventos": [], "resumen": "Hacen falta al menos 6 fechas con verdor y suelo desnudo para buscar cicatrices. "
                                         "Pida esos dos análisis de imágenes."}
    ev = []
    for (d0, s0, v0), (d1, s1, v1) in zip(pts, pts[1:]):
        if s1 - s0 >= 8 and v0 - v1 >= 0.1:
            ev.append({"fecha": d1, "desde": d0, "tipo": "cicatriz", "magnitud": round(s1 - s0, 1), "unidad": "puntos de suelo desnudo",
                       "texto": f"Posible cicatriz: el suelo desnudo subió {n(s1 - s0)} puntos y el verdor bajó {n(v0 - v1, 2)} "
                                f"entre el {fecha(d0)} y el {fecha(d1)}"})
    res = (f"En {len(pts)} fechas con imagen limpia se ven {len(ev)} saltos bruscos de suelo desnudo con caída del verdor."
           if ev else f"En {len(pts)} fechas con imagen limpia no hay saltos bruscos de suelo desnudo con caída del verdor.")
    return {"eventos": ev, "resumen": res}


# --------------------------------------------------------------------------- ejecución

def run(db: Session, area: Area, user: User | None, factors: set[str], progress=None) -> dict:
    """Calcula los factores pedidos y guarda uno por observación (la anterior del mismo factor queda reemplazada)."""
    from .hazards import add_obs, center

    lat, lon = center(area)
    today = utcnow().date()
    clim = None
    counts, errors = {}, {}
    for i, k in enumerate(sorted(factors), 1):
        if progress:
            progress(i, k)
        try:
            if k in ("lluvias", "rachas_secas", "sequias", "calor", "vientos"):
                clim = clim or climate_daily(lat, lon, today)
                r = {"lluvias": f_lluvias, "rachas_secas": f_rachas_secas, "sequias": f_sequias, "calor": f_calor,
                     "vientos": f_vientos}[k](clim)
            elif k == "crecientes":
                r = f_crecientes(lat, lon, today)
            elif k == "oleaje":
                r = f_oleaje(lat, lon, today)
            elif k == "sismos":
                r = f_sismos(lat, lon, today)
            elif k == "enso":
                r = f_enso(today)
            elif k == "focos":
                r = f_focos(area, today)
            else:
                r = f_cicatrices(db, area)
        except Exception as exc:  # noqa: BLE001 - un factor que falla no detiene a los demás
            log.warning("Factor %s de %s falló: %s", k, area.code, exc)
            errors[k] = str(exc)[:300]
            continue
        var = f"pasado_{k}"
        for old in db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.variable == var,
                                                        Observation.superseded.is_(False))):
            old.superseded = True
        r.update(factor=k, nombre=FACTORS[k]["nombre"], dominios=FACTORS[k]["dominios"], desde=SINCE)
        add_obs(db, area, user, var, float(len(r["eventos"])), "eventos", FACTORS[k]["fuente"], r["resumen"], r,
                "observacion_original" if k in ("sismos", "focos") else "estimacion", utcnow())
        counts[k] = len(r["eventos"])
        db.commit()
    return {"eventos": counts, "errores": errors}


def events_between(obs: list[Observation], start: datetime, end: datetime, kinds: set[str] | None = None) -> list[dict]:
    """Eventos guardados por los factores del pasado que caen entre dos fechas (para explicar un cambio)."""
    out = []
    s, e = start.date().isoformat(), end.date().isoformat()
    for o in obs:
        if not o.variable.startswith("pasado_") or o.superseded:
            continue
        for ev in (o.details or {}).get("eventos", []):
            if s <= ev["fecha"][:10] <= e and (kinds is None or ev["tipo"] in kinds):
                out.append({**ev, "factor": o.variable[7:]})
    return sorted(out, key=lambda x: -(x.get("magnitud") or 0))
