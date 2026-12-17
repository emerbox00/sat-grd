"""Partes del expediente que no salen de la cadena de registros: lugar, exposición, contexto, resumen,
participación, fuentes, versión del programa y sello de tiempo.

Todo lo que consulta servicios externos se guarda en la tabla de blobs para no repetir la consulta y para
respetar los límites de uso de cada servicio. Si un servicio no responde, la sección queda marcada como no
disponible y el expediente lo dice; nunca se inventa un valor.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import os
import time
from datetime import date, datetime, timedelta, timezone

import httpx
from shapely.geometry import LineString, Point, mapping, shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, Blob, DataSource, Observation

log = logging.getLogger("satgrd.expediente")

OVERPASS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
CALENDARS = (
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://a.pool.eternitywall.com",
)
BUFFER_M = 200
VERSION = "0.4.0"


# --------------------------------------------------------------------------- caché en la base

def _cache_get(db: Session, key: str, max_age: timedelta | None = None):
    b = db.get(Blob, key)
    if b is None:
        return None
    if max_age is not None and b.created_at and datetime.utcnow() - b.created_at > max_age:
        return None
    try:
        return json.loads(b.content.decode())
    except ValueError:
        return None


def _cache_put(db: Session, key: str, value) -> None:
    raw = json.dumps(value, ensure_ascii=False).encode()
    db.merge(Blob(key=key, content=raw, size_bytes=len(raw), created_at=datetime.utcnow()))
    db.flush()


def _geom_key(area: Area) -> str:
    return hashlib.sha256(json.dumps(area.geometry, sort_keys=True).encode()).hexdigest()[:16]


def _meters(lat: float) -> tuple[float, float]:
    """Metros por grado de longitud y de latitud a esta latitud."""
    return 111320 * math.cos(math.radians(lat)), 110540


# --------------------------------------------------------------------------- 2. lugar

def _offline() -> bool:
    """En las pruebas automáticas no se consultan servicios externos."""
    return os.getenv("EXPEDIENTE_EXTERNAL", "1") == "0"


def place_name(db: Session, area: Area, lang: str = "es") -> str | None:
    """Municipio, región y país (Nominatim). Si el centro cae en el mar, prueba puntos del borde."""
    if _offline():
        return None
    g = shape(area.geometry)
    c = g.centroid
    lang = "en" if lang == "en" else "es"
    key = f"cache/lugar/{lang}/{c.y:.3f},{c.x:.3f}"
    hit = db.get(Blob, key)
    if hit is not None:
        return hit.content.decode() or None
    ring = list(g.exterior.coords) if g.geom_type == "Polygon" else list(getattr(g, "coords", []))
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
        return None
    db.merge(Blob(key=key, content=name.encode(), size_bytes=len(name.encode())))
    db.flush()
    return name or None


def point_name(db: Session, lat: float, lon: float, lang: str = "es") -> str | None:
    """Barrio o vereda, municipio y región de un punto (Nominatim), con caché de unos 100 m."""
    if _offline():
        return None
    lang = "en" if lang == "en" else "es"
    key = f"cache/punto/{lang}/{lat:.3f},{lon:.3f}"
    hit = db.get(Blob, key)
    if hit is not None:
        return hit.content.decode() or None
    try:
        r = httpx.get(f"{settings.nominatim_url.rstrip('/')}/reverse",
                      params={"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "jsonv2", "zoom": 16,
                              "accept-language": lang},
                      headers={"User-Agent": settings.nominatim_user_agent}, timeout=settings.external_timeout_s)
        r.raise_for_status()
        ad = r.json().get("address", {})
    except (httpx.HTTPError, ValueError):
        return None  # sin respuesta no se guarda nada: se vuelve a intentar la próxima vez
    near = next((ad[k] for k in ("neighbourhood", "suburb", "quarter", "hamlet", "village") if ad.get(k)), None)
    local = next((ad[k] for k in ("city", "town", "municipality", "county") if ad.get(k)), None)
    parts = [p for p in (near, local, ad.get("state") or ad.get("region")) if p]
    name = ", ".join(dict.fromkeys(parts))
    db.merge(Blob(key=key, content=name.encode(), size_bytes=len(name.encode())))
    db.flush()
    return name or None


# --------------------------------------------------------------------------- 8. exposición

AMENITY = {
    "educacion": ("school", "kindergarten", "college", "university"),
    "salud": ("hospital", "clinic", "doctors", "health_post", "pharmacy"),
    "culto_y_comunidad": ("place_of_worship", "community_centre", "social_facility"),
    "emergencias": ("police", "fire_station"),
}


def exposure(db: Session, area: Area) -> dict:
    """Qué hay dentro del área y a menos de 200 m: edificaciones, vías y servicios, según OpenStreetMap."""
    if _offline():
        return {"estado": "no_disponible", "detalle": "Consulta externa desactivada (EXPEDIENTE_EXTERNAL=0)."}
    key = f"cache/exposicion/{area.id}/{_geom_key(area)}"
    hit = _cache_get(db, key, timedelta(days=30))
    if hit is not None:
        return hit
    g = shape(area.geometry)
    lat = g.centroid.y
    mx, my = _meters(lat)
    pad_x, pad_y = BUFFER_M / mx, BUFFER_M / my
    w, s, e, n = g.bounds
    bb = f"{s - pad_y:.6f},{w - pad_x:.6f},{n + pad_y:.6f},{e + pad_x:.6f}"
    amen = "|".join(v for vals in AMENITY.values() for v in vals)
    q = (f"[out:json][timeout:40];("
         f"way[building]({bb});relation[building]({bb});node[building]({bb});"
         f"way[highway]({bb});"
         f"nwr[amenity~\"^({amen})$\"]({bb});"
         f");out center geom qt;")
    data, used, errors = None, None, []
    # Los servidores públicos de Overpass limitan la frecuencia: se prueban todos y, si fallan, una vez más.
    for attempt in range(2):
        for url in OVERPASS:
            try:
                r = httpx.post(url, data={"data": q}, timeout=60,
                               headers={"User-Agent": settings.nominatim_user_agent})
                r.raise_for_status()
                data, used = r.json(), url
                break
            except (httpx.HTTPError, ValueError) as exc:
                errors.append(f"{url}: {type(exc).__name__}")
        if data is not None:
            break
        time.sleep(4)
    if data is None:
        return {"estado": "no_disponible", "detalle": "OpenStreetMap (Overpass) no respondió: " + "; ".join(errors)}

    # Geometría en metros locales para medir distancias y longitudes.
    def to_m(x, y):
        return ((x - g.centroid.x) * mx, (y - g.centroid.y) * my)

    from shapely.ops import transform
    gm = transform(lambda x, y, z=None: to_m(x, y), g)
    buf = gm.buffer(BUFFER_M)
    out = {"edificaciones": {"dentro": 0, "a_200_m": 0}, "vias_m": {"dentro": 0.0, "a_200_m": 0.0},
           "servicios": {k: {"dentro": [], "a_200_m": []} for k in AMENITY}}
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        if "center" in el:
            pt = Point(*to_m(el["center"]["lon"], el["center"]["lat"]))
        elif el.get("type") == "node":
            pt = Point(*to_m(el["lon"], el["lat"]))
        else:
            pt = None
        if "building" in tags and pt is not None:
            if gm.contains(pt):
                out["edificaciones"]["dentro"] += 1
            elif buf.contains(pt):
                out["edificaciones"]["a_200_m"] += 1
        if el.get("type") == "way" and "highway" in tags and el.get("geometry"):
            line = LineString([to_m(p["lon"], p["lat"]) for p in el["geometry"]])
            inside = line.intersection(gm).length
            near = line.intersection(buf).length - inside
            out["vias_m"]["dentro"] += inside
            out["vias_m"]["a_200_m"] += max(0.0, near)
        am = tags.get("amenity")
        if am and pt is not None:
            for k, vals in AMENITY.items():
                if am in vals:
                    label = tags.get("name") or am
                    where = "dentro" if gm.contains(pt) else ("a_200_m" if buf.contains(pt) else None)
                    if where:
                        out["servicios"][k][where].append(label)
    out["vias_m"] = {k: round(v) for k, v in out["vias_m"].items()}
    res = {
        "estado": "ok", **out, "radio_m": BUFFER_M,
        "fuente": "OpenStreetMap (consulta Overpass)", "servidor": used,
        "datos_osm_al": (data.get("osm3s") or {}).get("timestamp_osm_base"),
        "consultado_en": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "licencia": "© colaboradores de OpenStreetMap, datos bajo licencia ODbL",
        "limitaciones": ("OpenStreetMap lo construyen voluntarios: en muchas zonas rurales y barrios populares faltan "
                         "edificaciones o vías. Las cifras son un mínimo, no un censo. Las edificaciones se cuentan "
                         "por su punto central; una vía cuenta por los metros que quedan dentro de cada franja."),
    }
    _cache_put(db, key, res)
    return res


# --------------------------------------------------------------------------- 9. contexto

def context(db: Session, area: Area) -> dict:
    """Lluvia por año desde 2018 (Open-Meteo, reanálisis) y relieve (Copernicus DEM)."""
    from . import external

    if _offline():
        return {"lluvia": {"estado": "no_disponible", "detalle": "Consulta externa desactivada."},
                "relieve": {"estado": "no_disponible", "detalle": "Consulta externa desactivada."}}
    out: dict = {}
    c = shape(area.geometry).centroid
    key = f"cache/contexto/{area.id}/{date.today().isoformat()}"
    hit = _cache_get(db, key)
    if hit is not None:
        return hit
    try:
        start = max(date(2018, 1, 1), date.today() - timedelta(days=3650))
        cl = external.climate(c.y, c.x, start, date.today())
        years: dict[str, float] = {}
        for m in cl["mensual"]:
            years[m["mes"][:4]] = years.get(m["mes"][:4], 0.0) + m["lluvia_mm"]
        r = cl["resumen"]
        out["lluvia"] = {"por_anio_mm": {k: round(v) for k, v in sorted(years.items())},
                         "max_diaria": r.get("max_diaria"), "max_3_dias": r.get("max_3_dias"),
                         "max_30_dias": r.get("max_30_dias"), "periodo": cl["periodo"],
                         "fuente": cl["fuente"], "atribucion": cl["atribucion"], "limitaciones": cl["limitaciones"]}
    except Exception as exc:  # noqa: BLE001
        out["lluvia"] = {"estado": "no_disponible", "detalle": f"Open-Meteo no respondió: {exc}"[:300]}
    try:
        rel = external.relief(area.geometry)
        out["relieve"] = {k: rel.get(k) for k in ("estadisticas", "fuente", "atribucion", "limitaciones") if k in rel}
    except Exception as exc:  # noqa: BLE001
        out["relieve"] = {"estado": "no_disponible", "detalle": f"Relieve no disponible: {exc}"[:300]}
    if all(v.get("estado") != "no_disponible" for v in out.values()):
        _cache_put(db, key, out)
    return out


# --------------------------------------------------------------------------- 10. participación

def participation(obs: list[Observation]) -> dict:
    field = [o for o in obs if o.origin == "captura_campo" and not o.superseded]
    rel = {"habitante": 0, "visitante": 0, "no_declarada": 0}
    for o in field:
        rel[o.author_relation if o.author_relation in rel else "no_declarada"] += 1
    people = {o.created_by for o in field if o.created_by}
    return {"fotos": len(field), "por_relacion": rel, "personas_distintas": len(people),
            "nota": "Sin nombres ni datos de contacto: solo si cada foto la tomó un habitante o un visitante del lugar."}


# --------------------------------------------------------------------------- 11. fuentes y programa

ORIGIN_SOURCE = {"sentinel2": "sentinel2_l2a", "sentinel1": "sentinel1_rtc"}
ATTRIBUTION = {
    "sentinel2": "Contiene datos modificados de Copernicus Sentinel-2 (ESA), servidos por Element 84 Earth Search en AWS Open Data.",
    "sentinel1": "Contiene datos modificados de Copernicus Sentinel-1 (ESA), procesados (RTC) y servidos por Microsoft Planetary Computer.",
    "captura_campo": "Fotos tomadas en el sitio con la aplicación CAPTURAR de SAT-GRD.",
}


def sources(db: Session, obs: list[Observation]) -> list[dict]:
    used: dict[str, int] = {}
    for o in obs:
        if not o.superseded:
            used[o.origin] = used.get(o.origin, 0) + 1
    rows = []
    srcs = {s.code: s for s in db.scalars(select(DataSource)).all()}
    for origin, n in sorted(used.items(), key=lambda x: -x[1]):
        s = srcs.get(ORIGIN_SOURCE.get(origin, ""))
        rows.append({"origen": origin, "registros": n,
                     "fuente": s.name if s else None, "licencia": s.license if s else None,
                     "resolucion": s.spatial_resolution if s else None,
                     "limitaciones": s.limitations if s else None,
                     "atribucion": ATTRIBUTION.get(origin)})
    return rows


def software() -> dict:
    commit = os.getenv("RENDER_GIT_COMMIT") or os.getenv("GIT_COMMIT") or ""
    return {"nombre": "SAT-GRD", "version": VERSION, "commit": commit or None,
            "codigo": "https://github.com/emerbox00/sat-grd" + (f"/tree/{commit}" if commit else ""),
            "licencia": "AGPL 3.0"}


# --------------------------------------------------------------------------- 1. resumen

LABEL = {
    "costa": ("retroceso medio de la orilla", "m"), "agua_ha": ("superficie con agua", "ha"),
    "agua_radar_ha": ("agua según el radar", "ha"), "ndvi_medio": ("verdor (NDVI)", ""),
    "suelo_desnudo_pct": ("suelo desnudo", "%"), "superficie_edificada_ha": ("superficie construida", "ha"),
    "area_quemada_ha": ("área quemada entre imágenes", "ha"),
}
PRIORITY = ("costa", "agua_ha", "ndvi_medio", "suelo_desnudo_pct", "superficie_edificada_ha", "area_quemada_ha",
            "agua_radar_ha")


def _series(obs: list[Observation], coast: dict | None) -> dict[str, list[tuple[datetime, float]]]:
    from .indicators import is_valid

    out: dict[str, list] = {}
    if coast and coast.get("series"):
        out["costa"] = [(datetime.fromisoformat(s["fecha"].replace("Z", "")), s["cambio_medio_m"])
                        for s in coast["series"] if s.get("cambio_medio_m") is not None]
    for o in obs:
        if o.variable in LABEL and o.value is not None and not o.superseded and is_valid(o)[0]:
            out.setdefault(o.variable, []).append((o.acquisition_date, float(o.value)))
    return {k: sorted(v) for k, v in out.items() if len(v) >= 3}


def compare(series: list[tuple[datetime, float]], disp: bool) -> dict:
    """Antes (primeros años con datos, hasta dos) frente al último dato. Igual que «Datos del área» en OBSERVAR."""
    t0, tl = series[0][0], series[-1][0]
    ref_end = t0 + min(timedelta(days=730), max((tl - t0) / 3, timedelta(seconds=1)))
    ref = [v for t, v in series if t <= ref_end] or [series[0][1], series[1][1]]
    if len(ref) < 2:
        ref = [series[0][1], series[1][1]]
    lo, hi, mean = min(ref), max(ref), sum(ref) / len(ref)
    now_t, now = series[-1]
    y0 = series[0][0].year
    y1 = max(t.year for t, v in series if t <= ref_end) if any(t <= ref_end for t, _ in series) else y0
    res = {"antes_periodo": str(y0) if y0 == y1 else f"{y0}–{y1}", "antes_min": round(lo, 3), "antes_max": round(hi, 3),
           "antes_promedio": round(mean, 3), "ahora": round(now, 3), "ahora_fecha": now_t.date().isoformat()}
    if disp:
        normal = max(abs(lo), abs(hi), 2.0)
        res["veces"] = round(abs(now) / normal, 1)
        res["dentro_de_lo_anterior"] = abs(now) <= normal
    else:
        res["cambio_pct"] = round((now - mean) / abs(mean) * 100, 1) if abs(mean) > 1e-6 else None
        res["dentro_de_lo_anterior"] = lo <= now <= hi
    return res


def _n(v: float, nd: int = 1) -> str:
    return f"{v:.{nd}f}".replace(".", ",")


def summary(area: Area, obs: list[Observation], coast: dict | None, alerts: list, place: str | None,
            part: dict, expo: dict) -> dict:
    ser = _series(obs, coast)
    comps = {k: {"variable": k, "nombre": LABEL[k][0], "unidad": LABEL[k][1], **compare(v, k == "costa")}
             for k, v in ser.items()}
    main = next((comps[k] for k in PRIORITY if k in comps), None)
    open_alerts = [a for a in alerts if a.status not in ("cerrada", "descartada")]
    first = min((o.acquisition_date for o in obs), default=None)
    last = max((o.acquisition_date for o in obs), default=None)
    lines = []
    where = f"{area.name}" + (f" ({place})" if place else "")
    if main:
        u = f" {main['unidad']}" if main["unidad"] else ""
        if main["variable"] == "costa":
            lines.append(f"En {where} la orilla está {_n(abs(main['ahora']))} m "
                         f"{'tierra adentro' if main['ahora'] >= 0 else 'mar afuera'} de donde estaba al empezar los "
                         f"registros. En {main['antes_periodo']} se movía hasta "
                         f"{_n(max(abs(main['antes_min']), abs(main['antes_max'])))} m con las temporadas: el cambio "
                         f"actual es {_n(main['veces'])} veces mayor.")
        else:
            pct = f" ({'+' if main['cambio_pct'] >= 0 else '−'}{_n(abs(main['cambio_pct']))} %)" \
                if main.get("cambio_pct") is not None else ""
            nd = 2 if main["variable"] == "ndvi_medio" else 1
            lines.append(f"En {where} el indicador «{main['nombre']}» marca {_n(main['ahora'], nd)}{u} el "
                         f"{main['ahora_fecha']}, frente a un promedio de {_n(main['antes_promedio'], nd)}{u} en "
                         f"{main['antes_periodo']}{pct}.")
    else:
        lines.append(f"{where}: todavía no hay una serie de mediciones suficiente para comparar el antes y el ahora.")
    if open_alerts:
        lv = {}
        for a in open_alerts:
            lv[a.level] = lv.get(a.level, 0) + 1
        lines.append("Hay " + " y ".join(f"{n} alerta{'s' if n > 1 else ''} de nivel {k}" for k, n in lv.items())
                     + " sin cerrar.")
    if part["fotos"]:
        r = part["por_relacion"]
        lines.append(f"La comunidad aportó {part['fotos']} fotos de campo: {r['habitante']} de habitantes del lugar y "
                     f"{r['visitante']} de visitantes.")
    if expo.get("estado") == "ok":
        e = expo["edificaciones"]
        lines.append(f"Según OpenStreetMap hay al menos {e['dentro']} edificaciones dentro del área y {e['a_200_m']} a "
                     f"menos de {expo['radio_m']} m.")
    return {"texto": " ".join(lines), "principal": main, "comparaciones": list(comps.values()),
            "alertas_abiertas": len(open_alerts), "periodo_datos": {
                "desde": first.date().isoformat() if first else None, "hasta": last.date().isoformat() if last else None}}


# --------------------------------------------------------------------------- 15. sello de tiempo

def timestamp(data: bytes) -> tuple[bytes | None, dict]:
    """Sello de tiempo OpenTimestamps del archivo: se envía solo su SHA-256 a calendarios públicos, que lo anclan en
    Bitcoin en unas horas. Devuelve el archivo .ots (pendiente de confirmación) y un resumen."""
    digest = hashlib.sha256(data).hexdigest()
    if _offline():
        return None, {"estado": "no_disponible", "sha256": digest, "detalle": "Consulta externa desactivada."}
    try:
        from opentimestamps.calendar import RemoteCalendar
        from opentimestamps.core.op import OpSHA256
        from opentimestamps.core.serialize import StreamSerializationContext
        from opentimestamps.core.timestamp import DetachedTimestampFile
    except ImportError:
        return None, {"estado": "no_disponible", "sha256": digest, "detalle": "Falta la librería opentimestamps."}
    dtf = DetachedTimestampFile.from_fd(OpSHA256(), io.BytesIO(data))
    ok, errors = [], []
    for url in CALENDARS:
        try:
            ts = RemoteCalendar(url, user_agent=settings.nominatim_user_agent).submit(dtf.timestamp.msg, timeout=10)
            dtf.timestamp.merge(ts)
            ok.append(url)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{url}: {type(exc).__name__}")
    if not ok:
        return None, {"estado": "no_disponible", "sha256": digest,
                      "detalle": "Ningún calendario respondió: " + "; ".join(errors)}
    buf = io.BytesIO()
    dtf.serialize(StreamSerializationContext(buf))
    return buf.getvalue(), {
        "estado": "pendiente", "sha256": digest, "calendarios": ok,
        "solicitado_en": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "detalle": ("El SHA-256 de expediente.json se envió a calendarios públicos de OpenTimestamps. La confirmación "
                    "en Bitcoin llega en unas horas; el archivo expediente.json.ots permite comprobarlo en "
                    "https://opentimestamps.org sin depender de SAT-GRD."),
    }


def upgrade_timestamp(ots: bytes) -> tuple[bytes, bool]:
    """Pide a los calendarios la confirmación en Bitcoin. Devuelve el .ots (actualizado si se pudo) y si ya está
    confirmado."""
    from opentimestamps.calendar import RemoteCalendar
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
    from opentimestamps.core.serialize import StreamDeserializationContext, StreamSerializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    def walk(ts):
        # all_attestations() da (mensaje, atestación); para fusionar la respuesta hace falta el sub-sello mismo.
        for att in ts.attestations:
            yield ts, att
        for sub_ts in ts.ops.values():
            yield from walk(sub_ts)

    dtf = DetachedTimestampFile.deserialize(StreamDeserializationContext(io.BytesIO(ots)))
    changed = False
    for sub, att in list(walk(dtf.timestamp)):
        if isinstance(att, PendingAttestation):
            try:
                upg = RemoteCalendar(att.uri, user_agent=settings.nominatim_user_agent).get_timestamp(sub.msg, timeout=10)
                sub.merge(upg)
                changed = True
            except Exception:  # noqa: BLE001 - todavía no está listo o el calendario no responde
                continue
    done = any(isinstance(a, BitcoinBlockHeaderAttestation) for _, a in dtf.timestamp.all_attestations())
    if not changed:
        return ots, done
    buf = io.BytesIO()
    dtf.serialize(StreamSerializationContext(buf))
    return buf.getvalue(), done


def area_geojson(area: Area) -> dict:
    return {"type": "Feature", "geometry": area.geometry,
            "properties": {"codigo": area.code, "nombre": area.name, "dominio": area.domain}}


__all__ = ["place_name", "exposure", "context", "participation", "sources", "software", "summary", "timestamp",
           "upgrade_timestamp", "area_geojson", "mapping"]
