"""Disparadores y condiciones de cada dominio, consultados en fuentes abiertas y guardados como observaciones.

Cada consulta compara lo de hoy con lo que es habitual en ese mismo lugar, porque «mucho» no significa lo mismo en
La Guajira que en el Chocó:
- lluvia de 3, 7 y 30 días frente a su percentil 95 local (diez años, Open-Meteo);
- racha de días sin lluvia frente a la racha que solo se supera el 5 % de los días;
- balance de agua de 90 días (lluvia menos evapotranspiración) frente a los mismos meses de años anteriores;
- caudal pronosticado del río más grande a 5 km frente a la crecida que se alcanza en promedio cada 2 años (GloFAS);
- altura de ola pronosticada frente a su percentil 95 (oleaje de Open-Meteo, reanálisis ERA5-Ocean);
- focos de calor activos de los satélites VIIRS (NASA FIRMS) en el área y 2 km alrededor;
- exposición: edificaciones, vías y servicios esenciales de OpenStreetMap (una vez al mes);
- pendiente del terreno (una vez, con el modelo de elevación).

Lo que la gente marca en CAPTURAR (señales de campo) también se guarda aquí, agrupado por dominio.
Nada de esto es un pronóstico oficial: sirve para decidir dónde mirar primero.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import threading
from datetime import date, datetime, timedelta

import httpx
import numpy as np
from shapely.geometry import Point, shape
from pyproj import Transformer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, Blob, DataSource, Observation, User, utcnow
from . import ledger
from .audit import audit
from ..geo import reproject as transform
from .external import ARCHIVE, FORECAST, GEOD, ExternalError, _get
from .narrative import fecha, n

log = logging.getLogger("satgrd.amenazas")

FLOOD = "https://flood-api.open-meteo.com/v1/flood"
MARINE = "https://marine-api.open-meteo.com/v1/marine"
FIRMS = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"

WINDOWS = (3, 7, 30)
PERCENTILE = 95
CLIMATE_YEARS = 10
CLIMATE_TTL_DAYS = 30
FLOW_TTL_DAYS = 180
FIRE_BUFFER_M = 2000
EXPOSURE_TTL_DAYS = 30
MARINE_MAX_KM = 50        # más lejos que esto, la celda de mar no representa el área
MIN_RIVER_M3S = 0.5       # por debajo, GloFAS no tiene un río modelado que valga la pena

# Variables guardadas
V = {"lluvia": "lluvia_indice", "caudal": "caudal_indice", "oleaje": "oleaje_indice", "seco": "racha_seca_indice",
     "balance": "balance_hidrico_pct", "fuego": "focos_calor", "exposicion": "exposicion", "pendiente": "pendiente_grados",
     "senales": "senales_campo", "poblacion": "poblacion_expuesta", "nivel_rio": "nivel_rio_percentil",
     "of_deslizamiento": "alerta_ideam_deslizamiento", "of_incendio": "alerta_ideam_incendio",
     "of_hidrologica": "alerta_ideam_hidrologica"}

# Qué indicador pide qué consulta
NEEDS = {
    "pendiente": {"GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "URB-EDIF-LADERA"},
    "lluvia": {"GEO-LLUVIA-ACUM", "HID-LLUVIA-ACUM"},
    "seco": {"RIE-DIAS-SECOS"},
    "balance": {"AGR-BALANCE-HIDRICO"},
    "caudal": {"HID-CAUDAL-PRONOSTICO"},
    "oleaje": {"HID-OLEAJE"},
    "fuego": {"RIE-FOCOS-CALOR"},
    "exposicion": {"EXP-EDIFICACIONES", "EXP-SERVICIOS", "EXP-VIAS", "EXP-EDIF-RONDA", "URB-EDIF-LADERA",
                   "EXP-POBLACION", "EXP-POB-RONDA"},
    "poblacion": {"EXP-POBLACION", "EXP-POB-RONDA"},
    "of_deslizamiento": {"OFI-ALERTA-DESLIZAMIENTO"},
    "of_incendio": {"OFI-ALERTA-INCENDIO"},
    "of_hidrologica": {"OFI-ALERTA-HIDROLOGICA"},
    "nivel_rio": {"OFI-NIVEL-RIO"},
}
ALL_NEEDED = set().union(*NEEDS.values())

# Señales de campo por grupo. Los códigos no se repiten entre grupos.
SIGNAL_GROUPS: dict[str, dict[str, str]] = {
    "deslizamiento": {
        "grietas_suelo": "Grietas nuevas en el suelo", "grietas_obras": "Grietas en muros, vías o andenes",
        "inclinados": "Árboles, postes o cercas inclinados", "agua_brota": "Agua que brota donde antes no salía",
        "escalon": "Hundimiento o escalón en el terreno", "caida_material": "Caída de piedras o tierra",
    },
    "inundacion": {
        "agua_alta": "El agua está más alta de lo normal", "socavacion_orilla": "La orilla se está socavando",
        "cauce_obstruido": "Cauce tapado por basura, palos o sedimento", "agua_en_viviendas": "Agua dentro de casas o calles",
        "erosion_costa": "La playa o la costa retrocede",
        "nivel_bajo": "El río, la quebrada o la ciénaga tiene menos agua de lo normal",
        "cauce_seco": "Tramos del cauce están secos", "peces_muertos": "Peces muertos o agua con mal olor",
        "relleno_orilla": "Rellenos, quemas o cercas que avanzan sobre la orilla",
        "desvio_agua": "Bombeos, canales o desvíos que sacan el agua",
    },
    "incendio": {
        "humo": "Humo o fuego visible", "quema": "Quemas de basura o de potreros",
        "material_seco": "Pasto o rastrojo seco acumulado", "ceniza": "Ceniza o terreno recién quemado",
    },
    "sequia": {
        "cultivo_marchito": "Cultivos marchitos o amarillos", "fuente_seca": "Pozos, jagüeyes o quebradas secas",
        "suelo_reseco": "Suelo reseco y agrietado por falta de agua", "animales_sin_pasto": "Animales sin pasto o sin agua",
        "plaga": "Plagas o enfermedades en el cultivo",
    },
    "ocupacion": {
        "construccion_ladera": "Construcciones nuevas en ladera", "relleno_cauce": "Rellenos o construcciones en la orilla de un cauce",
        "corte_talud": "Cortes de talud para construir", "basura_cauce": "Basuras o escombros en cauces",
        "vertimiento": "Aguas negras vertidas al terreno o al cauce",
    },
    "estructura": {
        "grieta_estructura": "Grietas en la estructura", "socavacion_cimiento": "Socavación en pilas, estribos o cimientos",
        "deformacion": "Deformaciones, hundimientos o desniveles", "acero_expuesto": "Acero expuesto u oxidado",
        "drenaje_tapado": "Drenajes o alcantarillas tapados",
    },
}
SIGNALS = {c: t for g in SIGNAL_GROUPS.values() for c, t in g.items()}
SIGNAL_GROUP_OF = {c: g for g, codes in SIGNAL_GROUPS.items() for c in codes}
SIGNAL_INDICATOR = {"GEO-SENALES-CAMPO": "deslizamiento", "HID-SENALES-CAMPO": "inundacion", "RIE-SENALES-CAMPO": "incendio",
                    "AGR-SENALES-CAMPO": "sequia", "URB-SENALES-CAMPO": "ocupacion", "INF-SENALES-CAMPO": "estructura"}


# --------------------------------------------------------------------------- caché en la base

def _cache_get(db: Session, key: str, ttl_days: int, today: date) -> dict | None:
    b = db.get(Blob, key)
    if b is None:
        return None
    try:
        d = json.loads(b.content.decode())
    except ValueError:
        return None
    return d if (today - date.fromisoformat(d["calculado"])).days < ttl_days else None


def _cache_put(db: Session, key: str, data: dict) -> None:
    raw = json.dumps(data).encode()
    db.merge(Blob(key=key, content=raw, size_bytes=len(raw)))


# --------------------------------------------------------------------------- clima de referencia

def _rolling(vals: list, n: int) -> list[float]:
    out = []
    for i in range(len(vals) - n + 1):
        w = vals[i:i + n]
        if all(v is not None for v in w):
            out.append(float(sum(w)))
    return out


def _streaks(rain: list) -> list[int]:
    """Para cada día, cuántos días seguidos lleva sin lluvia (menos de 1 mm)."""
    out, s = [], 0
    for v in rain:
        if v is None:
            s = 0
            out.append(0)
            continue
        s = s + 1 if v < 1.0 else 0
        out.append(s)
    return out


def climate_reference(db: Session, lat: float, lon: float, today: date | None = None) -> dict:
    """Lo habitual en el punto, a partir de diez años de reanálisis. Se guarda un mes para no repetir la consulta."""
    today = today or utcnow().date()
    key = f"cache/clima_ref/{lat:.2f},{lon:.2f}"
    hit = _cache_get(db, key, CLIMATE_TTL_DAYS, today)
    if hit:
        return hit
    end = today - timedelta(days=6)
    start = end.replace(year=end.year - CLIMATE_YEARS)
    data = _get(ARCHIVE, {"latitude": round(lat, 4), "longitude": round(lon, 4), "start_date": start.isoformat(),
                          "end_date": end.isoformat(), "daily": "precipitation_sum,et0_fao_evapotranspiration",
                          "timezone": "auto"})
    d = data.get("daily") or {}
    times = d.get("time") or []
    rain = d.get("precipitation_sum") or []
    et0 = d.get("et0_fao_evapotranspiration") or [None] * len(rain)
    if sum(v is not None for v in rain) < 365 * 3:
        raise ExternalError("El archivo de lluvia no tiene al menos 3 años de datos para este punto")
    out = {"calculado": today.isoformat(), "desde": start.isoformat(), "hasta": end.isoformat(),
           "percentil": PERCENTILE, "dias": sum(v is not None for v in rain)}
    # En lugares muy secos el percentil puede dar casi cero: se pone un piso para no alarmar por una llovizna.
    out["lluvia"] = {str(n): round(max(float(np.percentile(_rolling(rain, n), PERCENTILE)), 2.0 * n ** 0.5), 1)
                     for n in WINDOWS}
    st = _streaks(rain)
    out["racha_seca_p95"] = max(3, int(np.percentile(st, PERCENTILE)))
    out["racha_seca_max"] = int(max(st))
    bal = [None if (p is None or e is None) else p - e for p, e in zip(rain, et0)]
    by_month: dict[str, list[float]] = {}
    for n in (30, 90):
        for i in range(n - 1, len(bal)):
            w = bal[i - n + 1:i + 1]
            if any(v is None for v in w):
                continue
            by_month.setdefault(f"{n}-{times[i][5:7]}", []).append(round(float(sum(w)), 1))
    out["balance"] = {k: sorted(v) for k, v in by_month.items()}
    _cache_put(db, key, out)
    return out


def recent_weather(lat: float, lon: float) -> dict:
    """Lluvia y evapotranspiración diarias de los últimos 92 días hasta ayer, y pronóstico de hoy y dos días más."""
    data = _get(FORECAST, {"latitude": round(lat, 4), "longitude": round(lon, 4),
                           "daily": "precipitation_sum,et0_fao_evapotranspiration",
                           "past_days": 92, "forecast_days": 3, "timezone": "auto"})
    d = data.get("daily") or {}
    times, rain = d.get("time") or [], d.get("precipitation_sum") or []
    et0 = d.get("et0_fao_evapotranspiration") or [None] * len(rain)
    today = (utcnow() + timedelta(seconds=data.get("utc_offset_seconds") or 0)).date().isoformat()
    rows = list(zip(times, rain, et0))
    return {"hoy": today, "pasado": [(t, r, e) for t, r, e in rows if t < today],
            "pronostico": [(t, r, e) for t, r, e in rows if t >= today]}


# --------------------------------------------------------------------------- lluvia, racha seca y balance

def rain_index(ref: dict, rec: dict) -> dict:
    past = [r for _, r, _ in rec["pasado"]]
    windows = []
    for n in WINDOWS:
        w = past[-n:]
        mm = round(sum(v or 0.0 for v in w), 1) if len(w) == n else None
        t = ref["lluvia"][str(n)]
        windows.append({"dias": n, "mm": mm, "umbral_mm": t, "veces_umbral": round(mm / t, 2) if mm is not None else None})
    valid = [w["veces_umbral"] for w in windows if w["veces_umbral"] is not None]
    fc = [r or 0.0 for _, r, _ in rec["pronostico"]]
    nxt = [v or 0.0 for v in past[-1:]] + fc[:2]
    worst = max((w for w in windows if w["veces_umbral"] is not None), key=lambda w: w["veces_umbral"], default=None)
    return {"indice": max(valid) if valid else None, "ventanas": windows, "ventana_mayor": worst["dias"] if worst else None,
            "pronostico_3_dias_mm": round(sum(fc), 1),
            "pronostico_veces_umbral_3d": round(sum(nxt) / ref["lluvia"]["3"], 2) if len(nxt) == 3 else None,
            "hasta": rec["pasado"][-1][0] if rec["pasado"] else None,
            "umbral": {"percentil": ref["percentil"], "desde": ref["desde"], "hasta": ref["hasta"]},
            "fuente": "Open-Meteo (modelo y reanálisis, celda de 9 a 25 km)"}


def rain_summary(r: dict) -> str:
    parts = [f"{w['dias']} días: {n(w['mm'])} mm (alto aquí: {n(w['umbral_mm'])} mm)" for w in r["ventanas"] if w["mm"] is not None]
    head = ("Lluvia por encima de lo que es alto en este lugar" if (r["indice"] or 0) >= 1
            else "Lluvia dentro de lo habitual para este lugar")
    return f"{head}. " + "; ".join(parts) + f". Pronóstico de los próximos 3 días: {n(r['pronostico_3_dias_mm'])} mm."


def dry_spell(ref: dict, rec: dict) -> dict:
    rain = [r for _, r, _ in rec["pasado"]]
    streak = _streaks(rain)[-1] if rain else 0
    fc_dry = all((r or 0) < 1.0 for _, r, _ in rec["pronostico"])
    return {"dias_sin_lluvia": streak, "racha_alta_dias": ref["racha_seca_p95"], "racha_max_10_anios": ref["racha_seca_max"],
            "indice": round(streak / ref["racha_seca_p95"], 2), "pronostico_sigue_seco": fc_dry,
            "hasta": rec["pasado"][-1][0] if rec["pasado"] else None, "fuente": "Open-Meteo (modelo y reanálisis)"}


def dry_summary(r: dict) -> str:
    s = (f"{r['dias_sin_lluvia']} días seguidos sin lluvia hasta el {fecha(r['hasta'])}; aquí una racha de "
         f"{r['racha_alta_dias']} días ya es larga (solo se supera el 5 % de los días).")
    return s + (" El pronóstico de los próximos días no trae lluvia." if r["pronostico_sigue_seco"] else "")


def water_balance(ref: dict, rec: dict) -> dict | None:
    rows = rec["pasado"]
    if len(rows) < 90:
        return None
    month = rows[-1][0][5:7]
    out = {"hasta": rows[-1][0], "mes": month, "fuente": "Open-Meteo: lluvia menos evapotranspiración de referencia (FAO-56)"}
    for n in (30, 90):
        w = rows[-n:]
        if any(r is None or e is None for _, r, e in w):
            return None
        val = round(sum(r - e for _, r, e in w), 1)
        hist = ref["balance"].get(f"{n}-{month}") or []
        pct = round(100 * sum(1 for h in hist if h <= val) / len(hist)) if hist else None
        out[f"mm_{n}"] = val
        out[f"percentil_{n}"] = pct
        out[f"mediana_{n}"] = round(float(np.median(hist)), 1) if hist else None
    return out


def balance_summary(r: dict) -> str:
    p = r["percentil_90"]
    cls = ("mucho más seco que lo habitual" if p <= 10 else "más seco que lo habitual" if p <= 25 else
           "más húmedo que lo habitual" if p >= 75 else "dentro de lo habitual")
    b = r["mm_90"]
    head = (f"En los últimos 90 días la lluvia quedó {n(abs(b))} mm por debajo de lo que se evaporó y transpiró"
            if b < 0 else f"En los últimos 90 días la lluvia superó en {n(b)} mm lo que se evaporó y transpiró")
    return (f"{head}: {cls} para esta época (percentil {p} frente a los mismos meses de los últimos diez años; "
            f"mediana {n(r['mediana_90'])} mm).")


# --------------------------------------------------------------------------- caudal (GloFAS)

def flow_reference(db: Session, lat: float, lon: float, today: date | None = None) -> dict:
    today = today or utcnow().date()
    key = f"cache/caudal_ref/{lat:.3f},{lon:.3f}"
    hit = _cache_get(db, key, FLOW_TTL_DAYS, today)
    if hit:
        return hit
    data = _get(FLOOD, {"latitude": round(lat, 4), "longitude": round(lon, 4), "daily": "river_discharge",
                        "start_date": "1984-01-01", "end_date": (today - timedelta(days=1)).isoformat()})
    d = data.get("daily") or {}
    times, q = d.get("time") or [], d.get("river_discharge") or []
    years: dict[str, float] = {}
    count: dict[str, int] = {}
    for t, v in zip(times, q):
        if v is None:
            continue
        years[t[:4]] = max(years.get(t[:4], 0.0), v)
        count[t[:4]] = count.get(t[:4], 0) + 1
    full = [m for y, m in years.items() if count[y] >= 330]
    vals = [v for v in q if v is not None]
    out = {"calculado": today.isoformat(), "punto": {"lat": data.get("latitude"), "lon": data.get("longitude")},
           "anios": len(full), "fuente": "GloFAS v4 vía Open-Meteo (Copernicus Emergency Management Service)"}
    if len(full) < 10 or not vals:
        out["aplica"] = False
    else:
        out.update(aplica=float(np.median(full)) >= MIN_RIVER_M3S, q2_m3s=round(float(np.median(full)), 2),
                   p95_m3s=round(float(np.percentile(vals, 95)), 2), media_m3s=round(float(np.mean(vals)), 2),
                   max_registrado_m3s=round(float(max(full)), 2))
    _cache_put(db, key, out)
    return out


def flow_forecast(ref: dict, lat: float, lon: float) -> dict:
    data = _get(FLOOD, {"latitude": round(lat, 4), "longitude": round(lon, 4),
                        "daily": "river_discharge,river_discharge_max", "past_days": 3, "forecast_days": 10})
    d = data.get("daily") or {}
    times = d.get("time") or []
    q, qmax = d.get("river_discharge") or [], d.get("river_discharge_max") or []
    today = utcnow().date().isoformat()
    fut = [(t, v, m) for t, v, m in zip(times, q, qmax or [None] * len(q)) if t >= today][:7]
    now = next((v for t, v in zip(times, q) if t == today), None)
    peak = max(fut, key=lambda x: x[1] or 0, default=None)
    upper = max((m for _, _, m in fut if m is not None), default=None)
    q2 = ref["q2_m3s"]
    return {"hoy_m3s": now, "pico_7d_m3s": peak[1] if peak else None, "pico_fecha": peak[0] if peak else None,
            "escenario_alto_7d_m3s": upper, "q2_m3s": q2, "p95_m3s": ref["p95_m3s"], "media_m3s": ref["media_m3s"],
            "indice": round((peak[1] or 0) / q2, 2) if peak and peak[1] is not None else None,
            "indice_escenario_alto": round(upper / q2, 2) if upper is not None else None,
            "punto_modelo": ref["punto"], "fuente": ref["fuente"]}


def flow_summary(r: dict) -> str:
    s = (f"El caudal pronosticado del río más cercano llega a {n(r['pico_7d_m3s'])} m³/s el {fecha(r['pico_fecha'])}, "
         f"{n(r['indice'], 2)} veces la crecida que se alcanza en promedio cada 2 años ({n(r['q2_m3s'])} m³/s).")
    if r.get("escenario_alto_7d_m3s") is not None:
        s += f" En el escenario más alto del conjunto de pronósticos llegaría a {n(r['escenario_alto_7d_m3s'])} m³/s."
    return s


# --------------------------------------------------------------------------- oleaje

def wave_reference(db: Session, lat: float, lon: float, today: date | None = None) -> dict:
    today = today or utcnow().date()
    key = f"cache/oleaje_ref/{lat:.2f},{lon:.2f}"
    hit = _cache_get(db, key, FLOW_TTL_DAYS, today)
    if hit:
        return hit
    end = today - timedelta(days=6)
    data = _get(MARINE, {"latitude": round(lat, 4), "longitude": round(lon, 4), "daily": "wave_height_max",
                         "start_date": end.replace(year=end.year - CLIMATE_YEARS).isoformat(), "end_date": end.isoformat(),
                         "timezone": "auto"})
    vals = [v for v in (data.get("daily") or {}).get("wave_height_max") or [] if v is not None]
    plat, plon = data.get("latitude"), data.get("longitude")
    dist_km = GEOD.inv(lon, lat, plon, plat)[2] / 1000 if plat is not None else None
    out = {"calculado": today.isoformat(), "punto": {"lat": plat, "lon": plon},
           "distancia_km": round(dist_km, 1) if dist_km is not None else None,
           "fuente": "Open-Meteo Marine: reanálisis ERA5-Ocean (0,5°) y pronóstico de oleaje"}
    if len(vals) < 365 * 3 or dist_km is None or dist_km > MARINE_MAX_KM:
        out["aplica"] = False
    else:
        out.update(aplica=True, p95_m=round(float(np.percentile(vals, 95)), 2), p99_m=round(float(np.percentile(vals, 99)), 2),
                   mediana_m=round(float(np.median(vals)), 2))
    _cache_put(db, key, out)
    return out


def wave_forecast(ref: dict, lat: float, lon: float) -> dict:
    data = _get(MARINE, {"latitude": round(lat, 4), "longitude": round(lon, 4), "daily": "wave_height_max",
                         "forecast_days": 7, "timezone": "auto"})
    d = data.get("daily") or {}
    rows = [(t, v) for t, v in zip(d.get("time") or [], d.get("wave_height_max") or []) if v is not None]
    peak = max(rows, key=lambda x: x[1], default=None)
    return {"pico_m": peak[1] if peak else None, "pico_fecha": peak[0] if peak else None, "p95_m": ref["p95_m"],
            "p99_m": ref["p99_m"], "mediana_m": ref["mediana_m"],
            "indice": round(peak[1] / ref["p95_m"], 2) if peak else None, "punto_modelo": ref["punto"],
            "distancia_km": ref["distancia_km"], "fuente": ref["fuente"]}


def wave_summary(r: dict) -> str:
    return (f"Ola máxima pronosticada para los próximos 7 días: {n(r['pico_m'])} m el {fecha(r['pico_fecha'])}. "
            f"Aquí una ola de {n(r['p95_m'])} m ya es alta (solo se supera el 5 % de los días) y la habitual es de "
            f"{n(r['mediana_m'])} m.")


# --------------------------------------------------------------------------- focos de calor (NASA FIRMS)

def fire_hotspots(geometry: dict, crs: str, getter=None) -> dict:
    if not settings.firms_map_key:
        raise ExternalError("Falta la clave FIRMS_MAP_KEY para consultar focos de calor (es gratuita en NASA FIRMS).")
    g = shape(geometry)
    t = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    gm = transform(t, g)
    zone = gm.buffer(FIRE_BUFFER_M)
    back = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform
    w, s, e, n = transform(back, zone).bounds
    seen, pts = set(), []
    for src in ("VIIRS_NOAA20_NRT", "VIIRS_SNPP_NRT"):
        url = f"{FIRMS}/{settings.firms_map_key}/{src}/{w:.4f},{s:.4f},{e:.4f},{n:.4f}/7"
        try:
            text = getter(url) if getter else httpx.get(url, timeout=60).text
        except httpx.HTTPError as exc:
            raise ExternalError(f"Sin respuesta de NASA FIRMS: {type(exc).__name__}") from exc
        if text.lstrip().lower().startswith(("invalid", "error")):
            raise ExternalError(f"NASA FIRMS no aceptó la consulta: {text.strip()[:120]}")
        for row in csv.DictReader(io.StringIO(text)):
            if row.get("confidence", "").lower() in ("l", "low"):
                continue
            la, lo = float(row["latitude"]), float(row["longitude"])
            k = (round(la, 3), round(lo, 3), row.get("acq_date"))
            if k in seen:
                continue
            seen.add(k)
            p = Point(t(lo, la))
            if not zone.contains(p):
                continue
            pts.append({"lat": la, "lon": lo, "fecha": row.get("acq_date"), "hora": row.get("acq_time"),
                        "frp_mw": float(row["frp"]) if row.get("frp") else None, "satelite": src.split("_")[1],
                        "dentro": gm.contains(p) if gm.area > 0 else gm.distance(p) <= 100,
                        "distancia_m": round(gm.distance(p))})
    pts.sort(key=lambda x: x["distancia_m"])
    return {"focos": len(pts), "dentro": sum(1 for p in pts if p["dentro"]),
            "mas_cercano_m": pts[0]["distancia_m"] if pts else None, "puntos": pts[:40], "dias": 7,
            "radio_m": FIRE_BUFFER_M, "fuente": "NASA FIRMS, VIIRS (NOAA-20 y Suomi-NPP), tiempo casi real, 375 m"}


def fire_summary(r: dict) -> str:
    if not r["focos"]:
        return f"Sin focos de calor detectados en el área ni a {r['radio_m'] // 1000} km alrededor en los últimos 7 días."
    return (f"{r['focos']} focos de calor en los últimos 7 días a {r['radio_m'] // 1000} km o menos del área "
            f"({r['dentro']} dentro). El más cercano está a {n(r['mas_cercano_m'])} m.")


# --------------------------------------------------------------------------- registro

def _source(db: Session, code: str) -> DataSource | None:
    return db.scalars(select(DataSource).where(DataSource.code == code)).first()


def add_obs(db: Session, area: Area, user: User | None, variable: str, value: float | None, unit: str, source: str,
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


def latest(db: Session, area_id: str, variable: str) -> Observation | None:
    return db.scalars(select(Observation).where(Observation.area_id == area_id, Observation.variable == variable,
                                                Observation.superseded.is_(False))
                      .order_by(Observation.acquisition_date.desc()).limit(1)).first()


def center(area: Area) -> tuple[float, float]:
    c = shape(area.geometry).centroid
    return c.y, c.x


def _due(db: Session, area: Area, variable: str, now: datetime, days: int = 1) -> bool:
    last = latest(db, area.id, variable)
    if last is None:
        return True
    return (last.acquisition_date.date() < now.date()) if days == 1 else (now - last.acquisition_date).days >= days


def needs(area: Area) -> set[str]:
    inds = set(area.indicators or [])
    return {k for k, codes in NEEDS.items() if inds & codes}


def update_area(db: Session, area: Area, user: User | None = None, now: datetime | None = None) -> dict:
    """Guarda lo que falte del día para los indicadores del área. Una fuente que falla no detiene a las demás.
    Devuelve {"agregadas": [...], "errores": {...}}."""
    from . import exposure, landslide

    now = now or utcnow()
    want = needs(area)
    added, errors = [], {}
    lat, lon = center(area)
    ref = rec = None

    def climate():
        nonlocal ref, rec
        if ref is None:
            ref = climate_reference(db, lat, lon, now.date())
            rec = recent_weather(lat, lon)
        return ref, rec

    steps = []
    if "pendiente" in want and latest(db, area.id, V["pendiente"]) is None:
        def slope():
            s = landslide.slope_stats(area.geometry)
            add_obs(db, area, user, V["pendiente"], s["media_grados"], "°", "dem",
                    f"Pendiente media sobre {s['puntos']} puntos a {s['separacion_m']} m (diferencias centrales). "
                    f"Máxima {s['max_grados']}°, percentil 90 {s['p90_grados']}°.", s, "medicion_calculada", now)
            return V["pendiente"]
        steps.append(("pendiente", slope))
    if "lluvia" in want and _due(db, area, V["lluvia"], now):
        def rain():
            r = rain_index(*climate())
            if r["indice"] is None:
                return None
            add_obs(db, area, user, V["lluvia"], r["indice"], "× umbral", "meteo", rain_summary(r), r, "estimacion", now)
            return V["lluvia"]
        steps.append(("lluvia", rain))
    if "seco" in want and _due(db, area, V["seco"], now):
        def dry():
            r = dry_spell(*climate())
            add_obs(db, area, user, V["seco"], r["indice"], "× racha alta", "meteo", dry_summary(r), r, "estimacion", now)
            return V["seco"]
        steps.append(("seco", dry))
    if "balance" in want and _due(db, area, V["balance"], now):
        def bal():
            r = water_balance(*climate())
            if r is None or r["percentil_90"] is None:
                return None
            add_obs(db, area, user, V["balance"], r["percentil_90"], "percentil", "meteo", balance_summary(r), r,
                    "estimacion", now)
            return V["balance"]
        steps.append(("balance", bal))
    if "caudal" in want and _due(db, area, V["caudal"], now):
        def flow():
            fr = flow_reference(db, lat, lon, now.date())
            if not fr.get("aplica"):
                add_obs(db, area, user, V["caudal"], None, "× crecida de 2 años", "glofas",
                        "GloFAS no tiene un río modelado de caudal apreciable a 5 km del centro del área.",
                        {"aplica": False, **fr}, "estimacion", now)
                return V["caudal"]
            r = flow_forecast(fr, lat, lon)
            if r["indice"] is None:
                return None
            add_obs(db, area, user, V["caudal"], r["indice"], "× crecida de 2 años", "glofas", flow_summary(r), r,
                    "prediccion", now)
            return V["caudal"]
        steps.append(("caudal", flow))
    if "oleaje" in want and _due(db, area, V["oleaje"], now):
        def waves():
            wr = wave_reference(db, lat, lon, now.date())
            if not wr.get("aplica"):
                add_obs(db, area, user, V["oleaje"], None, "× ola alta", "oleaje",
                        "El área está lejos del mar o el modelo de oleaje no tiene datos cerca.", {"aplica": False, **wr},
                        "estimacion", now)
                return V["oleaje"]
            r = wave_forecast(wr, lat, lon)
            if r["indice"] is None:
                return None
            add_obs(db, area, user, V["oleaje"], r["indice"], "× ola alta", "oleaje", wave_summary(r), r, "prediccion", now)
            return V["oleaje"]
        steps.append(("oleaje", waves))
    if "fuego" in want and _due(db, area, V["fuego"], now):
        def fire():
            r = fire_hotspots(area.geometry, area.metric_crs)
            add_obs(db, area, user, V["fuego"], float(r["focos"]), "focos", "firms", fire_summary(r), r,
                    "observacion_original", now)
            return V["fuego"]
        steps.append(("fuego", fire))
    if "exposicion" in want:
        last = latest(db, area.id, V["exposicion"])
        slope = latest(db, area.id, V["pendiente"])
        stale = last is None or (now - last.acquisition_date).days >= EXPOSURE_TTL_DAYS or (
            slope is not None and last.details and last.details.get("edificaciones_ladera") is None
            and slope.acquisition_date > last.acquisition_date)
        if stale:
            def expo():
                s = latest(db, area.id, V["pendiente"])
                grid = (s.details or {}).get("malla") if s else None
                x = exposure.compute(area.geometry, area.metric_crs, grid)
                val = x["edificaciones_alrededor"] if x["edificaciones_alrededor"] is not None else x.get("edificaciones_rectangulo")
                add_obs(db, area, user, V["exposicion"], float(val or 0), "edificaciones", "osm", exposure.summary(x), x,
                        "observacion_original", now)
                return V["exposicion"]
            steps.append(("exposicion", expo))
    steps += _official_steps(db, area, user, want, now)
    for name, fn in steps:
        try:
            v = fn()
            if v:
                added.append(v)
        except Exception as exc:  # noqa: BLE001 - se informa y se sigue con las demás fuentes
            log.warning("%s de %s falló: %s", name, area.code, exc)
            errors[name] = str(exc)[:300]
    return {"agregadas": added, "errores": errors}


POPULATION_TTL_DAYS = 180


def _official_steps(db: Session, area: Area, user: User | None, want: set[str], now: datetime) -> list:
    """Población (WorldPop) y fuentes oficiales colombianas (IDEAM). Van después de la exposición, que da la ronda."""
    from . import official, population

    steps = []
    if "poblacion" in want:
        last = latest(db, area.id, V["poblacion"])
        if last is None or (now - last.acquisition_date).days >= POPULATION_TTL_DAYS:
            def pop():
                ex = latest(db, area.id, V["exposicion"])
                ronda = (ex.details or {}).get("franja_ronda") if ex else None
                x = population.compute(area.geometry, area.metric_crs, ronda)
                add_obs(db, area, user, V["poblacion"], float(x["poblacion"]) if x.get("aplica") else None, "personas",
                        "worldpop", population.summary(x), x, "estimacion", now)
                return V["poblacion"]
            steps.append(("poblacion", pop))
    kinds = [k for k in ("deslizamiento", "incendio", "hidrologica") if f"of_{k}" in want]
    if not kinds and "nivel_rio" not in want:
        return steps
    place: dict = {}

    def where() -> dict:
        if not place:
            place.update(official.resolve(db, area))
        return place

    for k in kinds:
        var = V[f"of_{k}"]
        if not _due(db, area, var, now):
            continue

        def alert(k=k, var=var):
            pl = where()
            if not pl.get("en_colombia"):
                add_obs(db, area, user, var, None, "nivel", "ideam_alertas",
                        "El área está fuera de Colombia: las alertas del IDEAM no la cubren.", {"aplica": False, **pl},
                        "observacion_original", now)
                return var
            r = official.alert_for(pl, k, official.ideam_alerts(db, k))
            if r is None:
                return None
            add_obs(db, area, user, var, float(r["nivel"]), "nivel", "ideam_alertas", r["resumen"], {**r, "lugar_area": pl},
                    "prediccion", now)
            return var
        steps.append((f"ideam_{k}", alert))
    if "nivel_rio" in want and _due(db, area, V["nivel_rio"], now):
        def level():
            pl = where()
            if not pl.get("en_colombia"):
                add_obs(db, area, user, V["nivel_rio"], None, "percentil", "ideam_niveles",
                        "El área está fuera de Colombia: no hay estaciones del IDEAM.", {"aplica": False}, "observacion_original", now)
                return V["nivel_rio"]
            st = official.nearest_station(pl["lat"], pl["lon"])
            if st is None:
                add_obs(db, area, user, V["nivel_rio"], None, "percentil", "ideam_niveles",
                        f"No hay una estación automática de nivel del IDEAM que haya reportado en los últimos días a "
                        f"{official.STATION_KM} km o menos.", {"aplica": False}, "observacion_original", now)
                return V["nivel_rio"]
            r = official.station_level(db, st)
            if r.get("percentil") is None:
                return None
            add_obs(db, area, user, V["nivel_rio"], float(r["percentil"]), "percentil", "ideam_niveles",
                    official.level_summary(r), r, "observacion_original", now)
            return V["nivel_rio"]
        steps.append(("nivel_rio", level))
    return steps


def record_signals(db: Session, area: Area, user: User, capture: Observation, codes: list[str]) -> Observation | None:
    """Las señales que se marcaron junto a una foto de campo quedan como una observación enlazada a esa foto."""
    codes = [c for c in dict.fromkeys(codes) if c in SIGNALS]
    if not codes:
        return None
    groups = sorted({SIGNAL_GROUP_OF[c] for c in codes})
    return add_obs(db, area, user, V["senales"], float(len(codes)), "señales", "manual",
                   "Señales marcadas en CAPTURAR junto a la foto " + capture.id[:8] + ": "
                   + "; ".join(SIGNALS[c] for c in codes) + ".",
                   {"senales": codes, "grupos": groups, "captura_id": capture.id,
                    "relacion_autor": capture.author_relation or None},
                   "observacion_original", capture.acquisition_date)


def areas_due(db: Session) -> list[Area]:
    rows = db.scalars(select(Area).where(Area.archived.is_(False))).all()
    return [a for a in rows if set(a.indicators or []) & ALL_NEEDED]


def _refresh(db: Session, area: Area) -> dict:
    from .alerts import evaluate_rules
    from .indicators import run_analysis

    user = db.get(User, area.created_by) if area.created_by else None
    r = update_area(db, area, user)
    if r["agregadas"]:
        run = run_analysis(db, area, "datos_diarios", user.id if user else None)
        evaluate_rules(db, area, run, "SAT-GRD")
        try:
            from .notices import check_and_notify
            nt = check_and_notify(db, area)
            if nt is not None:
                r["aviso"] = nt.level
        except Exception:  # noqa: BLE001 - un aviso que falla no deshace los datos del día
            log.exception("No se pudo revisar el aviso de %s", area.code)
    return r


def run_due(db: Session) -> dict:
    """Pasada diaria: los datos del día de cada área que los usa."""
    out = {"areas": 0, "actualizadas": 0, "fallidas": 0, "errores": {}}
    for area in areas_due(db):
        out["areas"] += 1
        try:
            r = _refresh(db, area)
            db.commit()
            if r["agregadas"]:
                out["actualizadas"] += 1
            if r["errores"]:
                out["errores"][area.code] = r["errores"]
        except Exception:  # noqa: BLE001 - un área que falla no detiene a las demás
            db.rollback()
            log.exception("No se pudieron actualizar los datos diarios de %s", area.code)
            out["fallidas"] += 1
    return out


def prepare_in_background(area_id: str) -> None:
    """Al crear o editar un área se consultan sus datos enseguida, sin hacer esperar a quien la guardó."""
    def work():
        from ..db import SessionLocal

        with SessionLocal() as db:
            try:
                area = db.get(Area, area_id)
                if area is not None:
                    _refresh(db, area)
                    db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("Preparación de datos falló para %s", area_id)

    threading.Thread(target=work, name="datos-area", daemon=True).start()
