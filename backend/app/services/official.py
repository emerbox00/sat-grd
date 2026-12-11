"""Fuentes oficiales colombianas: lo que dicen el IDEAM y la UNGRD sobre el lugar del área.

- Municipio (código DIVIPOLA del DANE) y subzona hidrográfica del IDEAM donde cae el área.
- Alertas diarias del IDEAM (Oficina del Servicio de Pronósticos y Alertas): deslizamientos e incendios por
  municipio, y alertas hidrológicas por subzona hidrográfica.
- Nivel del río en la estación automática del IDEAM más cercana, frente a su propio historial.
- Emergencias reportadas a la UNGRD en el municipio desde 2019 (datos abiertos en datos.gov.co).

Todo se lee de datos abiertos públicos. Las alertas son del IDEAM: SAT-GRD solo las muestra junto a sus propios
datos para que se vea si coinciden.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import math
import unicodedata
from datetime import date, datetime, timedelta

import httpx
import numpy as np
from shapely.geometry import shape
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, Blob, utcnow
from .external import ExternalError

log = logging.getLogger("satgrd.oficial")

SOCRATA = "https://www.datos.gov.co/resource"
IDEAM_OSPA = "https://bart.ideam.gov.co/ospa/DatosAbiertos"
DIVIPOLA = "gdxc-w37w"
SZH = "5kjg-nuda"
LEVEL = "bdmn-sqnh"
UNGRD = (("wwkg-r6te", "divipola"), ("rgre-6ak4", "codificaci_n_segun_divipola"), ("2343-nuqp", "codificaci_n_segun_divipola"))
STATION_KM = 30

LEVEL_TEXT = {"BAJA": 1, "MODERADA": 2, "ALTA": 3}
HYDRO_TEXT = {1: "amarilla", 2: "naranja", 3: "roja"}
SLIDE_TEXT = {1: "baja", 2: "moderada", 3: "alta"}

# Tipos de emergencia de la UNGRD que interesan a SAT-GRD (los accidentes y los incendios de casas no).
UNGRD_KIND = {
    "MOVIMIENTO EN MASA": "deslizamiento", "INUNDACION": "inundacion", "CRECIENTE SUBITA": "creciente",
    "AVENIDA TORRENCIAL": "avenida_torrencial", "INCENDIO FORESTAL": "incendio_forestal", "INCENDIO": "incendio_forestal",
    "VENDAVAL": "vendaval", "SEQUIA": "sequia", "DESABASTECIMIENTO DE AGUA": "sequia", "EROSION": "erosion",
    "EROSION COSTERA": "erosion_costera", "SISMO": "sismo", "COLAPSO ESTRUCTURAL": "colapso_estructural",
    "TORMENTA ELECTRICA": "otro", "GRANIZADA": "otro", "HELADA": "otro", "ACTIVIDAD VOLCANICA": "otro",
}


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").upper()
    s = s.replace(", D.C.", "").replace(" D.C.", "").replace("D.C.", "")
    return " ".join("".join(c if c.isalnum() or c == " " else " " for c in s).split())


def _http(url: str, params: dict | None = None, timeout: float = 90, text: bool = False):
    try:
        r = httpx.get(url, params=params, timeout=timeout, headers={"User-Agent": settings.nominatim_user_agent})
    except httpx.HTTPError as exc:
        raise ExternalError(f"Sin respuesta de {url.split('/')[2]}: {type(exc).__name__}") from exc
    if r.status_code >= 400:
        raise ExternalError(f"{url.split('/')[2]} respondió HTTP {r.status_code}")
    if text:
        r.encoding = r.encoding or "utf-8"
        return r.content.decode("utf-8-sig", errors="replace")
    return r.json()


def _cache(db: Session, key: str, ttl_days: int, build, today: date | None = None):
    today = today or utcnow().date()
    b = db.get(Blob, key)
    if b is not None:
        try:
            d = json.loads(b.content.decode())
            if (today - date.fromisoformat(d["_calculado"])).days < ttl_days:
                return d["dato"]
        except (ValueError, KeyError):
            pass
    dato = build()
    raw = json.dumps({"_calculado": today.isoformat(), "dato": dato}).encode()
    db.merge(Blob(key=key, content=raw, size_bytes=len(raw)))
    db.flush()
    return dato


# --------------------------------------------------------------------------- dónde está el área

def _divipola(db: Session) -> list[dict]:
    return _cache(db, "cache/oficial/divipola", 365, lambda: _http(f"{SOCRATA}/{DIVIPOLA}.json", {"$limit": 5000}))


def _reverse(lat: float, lon: float) -> dict:
    r = _http(f"{settings.nominatim_url.rstrip('/')}/reverse",
              {"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "jsonv2", "zoom": 10, "accept-language": "es"}, timeout=30)
    return r.get("address", {}) if isinstance(r, dict) else {}


def resolve(db: Session, area: Area, reverse=None) -> dict:
    """Municipio (con código DIVIPOLA) y subzona hidrográfica del centro del área. Se guarda un año."""
    c = shape(area.geometry).centroid
    lat, lon = c.y, c.x

    def build():
        out: dict = {"lat": round(lat, 5), "lon": round(lon, 5)}
        rows = _divipola(db)
        ad = {}
        try:
            ad = (reverse or _reverse)(lat, lon)
        except ExternalError as exc:
            log.warning("Nominatim no respondió para %s: %s", area.code, exc)
        local = next((ad[k] for k in ("city", "town", "village", "municipality", "county") if ad.get(k)), "")
        state = ad.get("state", "")
        country = (ad.get("country_code") or "").lower()
        if country and country != "co":
            out["en_colombia"] = False
            return out
        cand = [r for r in rows if norm(r["nom_mpio"]) == norm(local) and (not state or norm(r["dpto"])[:6] == norm(state)[:6])]

        def km(x):
            try:
                return math.hypot(float(x["latitud"].replace(",", ".")) - lat,
                                  (float(x["longitud"].replace(",", ".")) - lon) * math.cos(math.radians(lat))) * 111.0
            except (KeyError, ValueError):
                return 9e9
        if cand:
            r, how = cand[0], "nombre del municipio (OpenStreetMap) y código DIVIPOLA del DANE"
        else:
            # Sin coincidencia por nombre: la cabecera municipal más cercana. Es una aproximación.
            r, how = min(rows, key=km), "cabecera municipal más cercana (aproximado)"
            if km(r) > 60 and country != "co":
                out["en_colombia"] = False
                return out
        out["en_colombia"] = True
        out.update(municipio=r["nom_mpio"], departamento=r["dpto"], cod_dane=r["cod_mpio"].zfill(5), metodo_municipio=how)
        try:
            z = _http(f"{SOCRATA}/{SZH}.json", {"$select": "cod_szh,nom_szh,nom_zh,nom_ah",
                                                 "$where": f"intersects(the_geom, 'POINT ({lon:.5f} {lat:.5f})')"})
            if z:
                out.update(szh_cod=z[0]["cod_szh"], szh_nombre=z[0]["nom_szh"], zh=z[0].get("nom_zh"), ah=z[0].get("nom_ah"))
        except ExternalError as exc:
            log.warning("Subzona hidrográfica no disponible para %s: %s", area.code, exc)
        return out

    return _cache(db, f"cache/oficial/lugar/{lat:.3f},{lon:.3f}", 365, build)


# --------------------------------------------------------------------------- alertas del IDEAM

def _parse_date(s: str) -> str:
    d, m, y = s.strip().split(" ")[0].split("/")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def ideam_alerts(db: Session, kind: str, today: date | None = None, fetch=None) -> dict:
    """Las alertas de los últimos 14 días publicadas por el IDEAM, compactadas: {codigo: [[fecha, nivel], …]}."""
    name = {"deslizamiento": "Deslizamientos", "incendio": "Incendios", "hidrologica": "Hidrologicas"}[kind]
    url = f"{IDEAM_OSPA}/Alertas_{name}/alertas_{name.lower()}.csv"

    def build():
        text = (fetch or (lambda u: _http(u, timeout=120, text=True)))(url)
        rows = list(csv.reader(io.StringIO(text), delimiter=";"))
        head, body = rows[0], rows[1:]
        out: dict[str, list] = {}
        if kind == "hidrologica":
            # Una fila por subzona y una columna por fecha y hora; valores de 0 (sin alerta) a 3 (roja).
            cols = [(i, h) for i, h in enumerate(head) if i >= 3 and h.strip()]
            dated = []
            for i, h in cols:
                h = h.strip()
                try:
                    dt = _parse_date(h) if "/" in h else h[:10]
                except ValueError:
                    continue
                dated.append((i, dt))
            last = sorted({d for _, d in dated})[-14:]
            for r in body:
                code = r[0].strip()
                per_day: dict[str, int] = {}
                for i, d in dated:
                    if d in last and i < len(r) and r[i].strip():
                        try:
                            per_day[d] = max(per_day.get(d, 0), int(float(r[i])))
                        except ValueError:
                            pass
                out[code] = sorted(per_day.items())
            fechas = last
        else:
            hi = {h.strip(): i for i, h in enumerate(head)}
            all_dates = sorted({_parse_date(r[hi["FECHA_EJECUCION"]]) for r in body if len(r) > hi["FECHA_EJECUCION"] and r[hi["FECHA_EJECUCION"]].strip()})
            fechas = all_dates[-14:]
            keep = set(fechas)
            for r in body:
                try:
                    d = _parse_date(r[hi["FECHA_EJECUCION"]])
                except (ValueError, IndexError):
                    continue
                if d not in keep:
                    continue
                code = r[hi["COD_DANE"]].strip().zfill(5)
                lvl = LEVEL_TEXT.get(r[hi["TEXTO_AMENAZA"]].strip().upper(), 0)
                out.setdefault(code, []).append([d, lvl])
        return {"fechas": fechas, "por_codigo": out, "url": url}

    return _cache(db, f"cache/oficial/ideam_{kind}", 1, build, today)


def alert_for(place: dict, kind: str, data: dict) -> dict | None:
    code = place.get("szh_cod") if kind == "hidrologica" else place.get("cod_dane")
    if not code or not data.get("fechas"):
        return None
    hist = dict((d, int(v)) for d, v in data["por_codigo"].get(code, []))
    last = data["fechas"][-1]
    lvl = hist.get(last, 0)
    days14 = [[d, hist.get(d, 0)] for d in data["fechas"]]
    where = (f"la subzona hidrográfica {place.get('szh_nombre')}" if kind == "hidrologica"
             else f"{place.get('municipio', '').title()} ({place.get('departamento', '').title()})")
    names = HYDRO_TEXT if kind == "hidrologica" else SLIDE_TEXT
    what = {"deslizamiento": "por deslizamientos", "incendio": "por incendios de la cobertura vegetal",
            "hidrologica": "hidrológica"}[kind]
    stale = (utcnow().date() - date.fromisoformat(last)).days
    from .narrative import fecha

    txt = (f"El IDEAM tiene alerta {what} {names[lvl]} para {where} en su boletín del {fecha(last)}." if lvl else
           f"El IDEAM no tiene alerta {what} para {where} en su boletín del {fecha(last)}.")
    if stale > 3:
        txt += f" Es el último boletín publicado en datos abiertos ({stale} días atrás)."
    return {"nivel": lvl, "nivel_texto": names.get(lvl, "sin alerta"), "fecha": last, "ultimos_14_dias": days14,
            "dias_con_alerta_14": sum(1 for _, v in days14 if v), "lugar": where, "resumen": txt,
            "fuente": "IDEAM, Oficina del Servicio de Pronósticos y Alertas (datos abiertos)", "url": data.get("url")}


# --------------------------------------------------------------------------- nivel del río (IDEAM)

def nearest_station(lat: float, lon: float) -> dict | None:
    dlat = STATION_KM / 111.0
    dlon = dlat / max(0.2, math.cos(math.radians(lat)))
    since = (utcnow() - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%S")
    rows = _http(f"{SOCRATA}/{LEVEL}.json", {
        "$select": "codigoestacion,nombreestacion,latitud,longitud,municipio,max(fechaobservacion) as ultima",
        "$where": f"latitud between {lat - dlat} and {lat + dlat} and longitud between {lon - dlon} and {lon + dlon} "
                  f"and fechaobservacion > '{since}'",
        "$group": "codigoestacion,nombreestacion,latitud,longitud,municipio", "$limit": 200}, timeout=90)
    best = None
    for r in rows:
        try:
            km = math.hypot(float(r["latitud"]) - lat, (float(r["longitud"]) - lon) * math.cos(math.radians(lat))) * 111.0
        except (KeyError, ValueError):
            continue
        if km <= STATION_KM and (best is None or km < best["distancia_km"]):
            best = {**r, "distancia_km": round(km, 1)}
    return best


def station_level(db: Session, st: dict) -> dict:
    code = st["codigoestacion"]

    def history():
        since = (utcnow() - timedelta(days=3 * 365)).strftime("%Y-%m-%d")
        rows = _http(f"{SOCRATA}/{LEVEL}.json", {
            "$select": "date_trunc_ymd(fechaobservacion) as d, max(valorobservado) as v",
            "$where": f"codigoestacion='{code}' and fechaobservacion > '{since}'", "$group": "d", "$order": "d",
            "$limit": 5000}, timeout=150)
        return [[r["d"][:10], float(r["v"])] for r in rows if r.get("v") not in (None, "")]

    hist = _cache(db, f"cache/oficial/nivel/{code}", 30, history)
    since = (utcnow() - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")
    now = _http(f"{SOCRATA}/{LEVEL}.json", {"$select": "max(valorobservado) as v, max(fechaobservacion) as t",
                                            "$where": f"codigoestacion='{code}' and fechaobservacion > '{since}'"}, timeout=60)
    cur = float(now[0]["v"]) if now and now[0].get("v") not in (None, "") else None
    vals = [v for _, v in hist]
    out = {"estacion": st["nombreestacion"].strip(), "codigo": code, "municipio": st.get("municipio"),
           "distancia_km": st["distancia_km"], "lat": float(st["latitud"]), "lon": float(st["longitud"]),
           "nivel_m": cur, "hora": (now[0].get("t") or "")[:16] if now else None, "dias_historial": len(vals),
           "fuente": "IDEAM, nivel instantáneo de estaciones automáticas (datos abiertos)"}
    if cur is not None and len(vals) >= 180:
        out.update(percentil=round(100 * sum(1 for v in vals if v <= cur) / len(vals)),
                   p95_m=round(float(np.percentile(vals, 95)), 2), max_m=round(max(vals), 2),
                   mediana_m=round(float(np.median(vals)), 2), desde=hist[0][0])
    return out


def level_summary(r: dict) -> str:
    from .narrative import fecha, n

    if r.get("percentil") is None:
        return (f"La estación {r['estacion']} del IDEAM, a {n(r['distancia_km'])} km, marca {n(r['nivel_m'], 2)} m; "
                "todavía no tiene historial suficiente para compararlo.")
    cls = ("más alto que casi todos los días registrados" if r["percentil"] >= 95 else
           "alto para lo habitual" if r["percentil"] >= 80 else "dentro de lo habitual" if r["percentil"] >= 20 else "bajo")
    return (f"La estación {r['estacion']} del IDEAM, a {n(r['distancia_km'])} km, marca {n(r['nivel_m'], 2)} m: {cls} "
            f"(percentil {r['percentil']} de los máximos diarios desde el {fecha(r['desde'])}; el 5 % más alto empieza "
            f"en {n(r['p95_m'], 2)} m).")


# --------------------------------------------------------------------------- emergencias UNGRD

def _num(x) -> int:
    try:
        return int(float(str(x).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def ungrd_events(place: dict, getter=None) -> list[dict]:
    """Emergencias de origen natural reportadas a la UNGRD en el municipio del área, de 2019 en adelante."""
    get = getter or (lambda url, params: _http(url, params, timeout=120))
    mun, dep, code = place.get("municipio", ""), place.get("departamento", ""), place.get("cod_dane", "")
    names = {norm(mun), mun.upper()}
    out, seen = [], set()
    for ds, code_col in UNGRD:
        conds = " OR ".join([f"upper(municipio)='{x.replace(chr(39), '')}'" for x in names if x]
                            + ([f"{code_col}='{int(code)}'", f"{code_col}='{code}'"] if code else []))
        try:
            rows = get(f"{SOCRATA}/{ds}.json", {"$where": f"({conds})", "$limit": 5000, "$order": "fecha"})
        except ExternalError as exc:
            log.warning("UNGRD %s no respondió: %s", ds, exc)
            continue
        for r in rows:
            if norm(r.get("departamento", ""))[:5] != norm(dep)[:5]:
                continue
            kind = UNGRD_KIND.get(norm(r.get("evento", "")))
            if not kind:
                continue
            day = (r.get("fecha") or "")[:10]
            key = (day, kind)
            if not day or key in seen:
                continue
            seen.add(key)
            out.append({"fecha": day, "tipo": kind, "evento_ungrd": r.get("evento"), "codigo": r.get("codigo_emergencia"),
                        "personas": _num(r.get("personas")), "familias": _num(r.get("familias")),
                        "fallecidos": _num(r.get("fallecidos") or r.get("muertos")),
                        "viviendas_destruidas": _num(r.get("viviendas_destruidas") or r.get("viv_destru")),
                        "viviendas_averiadas": _num(r.get("viviendas_averiadas") or r.get("viv_aver")),
                        "descripcion": (r.get("comentarios") or "")[:600]})
    return sorted(out, key=lambda e: e["fecha"])
