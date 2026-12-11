"""Exposición: qué y quiénes están dentro o cerca del área, según OpenStreetMap.

Cuenta edificaciones, kilómetros de vía y servicios esenciales (escuelas, centros de salud, bomberos, policía,
puntos de encuentro). Cruza las edificaciones con la ronda hídrica (faja de hasta 30 m paralela al cauce o a la línea
de mareas máximas, literal d del artículo 83 del Decreto-Ley 2811 de 1974) y con la pendiente del terreno.

OpenStreetMap es un mapa colaborativo: donde nadie ha mapeado, faltan edificaciones. Por eso las cifras son un piso,
no un censo, y no se estima población.
"""
from __future__ import annotations

import logging

import httpx
from pyproj import Transformer
from shapely.geometry import LineString, Point, mapping, shape

from ..config import settings
from ..geo import reproject as transform
from .external import ExternalError

log = logging.getLogger("satgrd.exposicion")

NEAR_M = 100          # «alrededor» del área para edificaciones y vías
SERVICES_M = 500      # radio para servicios esenciales
RONDA_M = 30          # faja paralela de la ronda hídrica
STEEP_DEG = 15.0      # ladera empinada para la exposición urbana
MAX_DETAIL_KM2 = 40   # por encima se cuenta sin detalle, para no cargar el servicio público de Overpass
MAX_POINTS = 2000     # edificaciones que se guardan como puntos para el mapa de riesgo

SERVICE_KIND = {
    "school": "Escuela o colegio", "kindergarten": "Jardín infantil", "college": "Instituto", "university": "Universidad",
    "hospital": "Hospital", "clinic": "Centro de salud", "doctors": "Consultorio", "fire_station": "Estación de bomberos",
    "police": "Policía", "townhall": "Alcaldía", "community_centre": "Salón comunal", "social_facility": "Servicio social",
    "assembly_point": "Punto de encuentro", "water_works": "Planta de agua", "wastewater_plant": "Planta de aguas residuales",
}
ROAD_MAIN = {"motorway", "trunk", "primary", "secondary", "tertiary"}


def _query(minx: float, miny: float, maxx: float, maxy: float, detail: bool) -> str:
    bb = f"{miny},{minx},{maxy},{maxx}"
    b = f'(way["building"]({bb});relation["building"]({bb}););' + ("out center qt;" if detail else "out count;")
    return f"""[out:json][timeout:90];
{b}
(nwr["amenity"~"^(school|kindergarten|college|university|hospital|clinic|doctors|fire_station|police|townhall|community_centre|social_facility)$"]({bb});
 nwr["emergency"="assembly_point"]({bb});
 nwr["man_made"~"^(water_works|wastewater_plant)$"]({bb}););
out center tags qt;
way["highway"]({bb});
out tags geom qt;
way["waterway"~"^(river|stream|canal)$"]({bb});
out tags geom qt;
way["natural"="coastline"]({bb});
out geom qt;"""


def fetch(q: str) -> dict:
    """Prueba el servidor configurado y, si falla o pide esperar, los otros servidores públicos de Overpass."""
    from .dossier import OVERPASS

    errors = []
    for url in dict.fromkeys([settings.overpass_url, *OVERPASS]):
        try:
            r = httpx.post(url, data={"data": q}, timeout=120, headers={"User-Agent": settings.nominatim_user_agent})
        except httpx.HTTPError as exc:
            errors.append(f"{url}: {type(exc).__name__}")
            continue
        if r.status_code >= 400:
            errors.append(f"{url}: HTTP {r.status_code}")
            continue
        try:
            return r.json()
        except ValueError:
            errors.append(f"{url}: respuesta no JSON")
    raise ExternalError("OpenStreetMap (Overpass) no respondió: " + "; ".join(errors))


def _metric(geom, crs: str):
    t = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    return transform(t, geom), t


def compute(geometry: dict, crs: str, slope_grid: dict | None = None, fetcher=None) -> dict:
    g = shape(geometry)
    gm, t = _metric(g, crs)
    near = gm.buffer(NEAR_M)
    inside = gm if gm.area > 0 else near     # un punto o una línea se toman con su franja de 100 m
    serv_zone = gm.buffer(SERVICES_M)
    # El rectángulo de consulta cubre el radio de servicios.
    back = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform
    minx, miny, maxx, maxy = transform(back, serv_zone).bounds
    km2 = serv_zone.envelope.area / 1e6
    detail = km2 <= MAX_DETAIL_KM2
    data = (fetcher or fetch)(_query(minx, miny, maxx, maxy, detail))
    els = data.get("elements", [])

    out: dict = {"fuente": "OpenStreetMap (Overpass API), © colaboradores de OpenStreetMap, ODbL",
                 "radio_alrededor_m": NEAR_M, "radio_servicios_m": SERVICES_M, "ronda_m": RONDA_M,
                 "detalle": detail, "superficie_consulta_km2": round(km2, 1)}

    # Edificaciones
    bpts, bll = [], []
    for e in els:
        if e.get("tags", {}).get("building") and ("center" in e or e["type"] == "node"):
            c = e.get("center") or {"lon": e["lon"], "lat": e["lat"]}
            bpts.append(Point(t(c["lon"], c["lat"])))
            bll.append((round(c["lon"], 6), round(c["lat"], 6)))
    if detail:
        out["edificaciones_dentro"] = sum(1 for p in bpts if inside.contains(p))
        out["edificaciones_alrededor"] = sum(1 for p in bpts if near.contains(p))
    else:
        cnt = next((e for e in els if e.get("type") == "count"), None)
        total = int((cnt or {}).get("tags", {}).get("total", 0))
        out["edificaciones_dentro"] = None
        out["edificaciones_alrededor"] = None
        out["edificaciones_rectangulo"] = total

    # Servicios esenciales, del más cercano al más lejano
    serv = []
    for e in els:
        tags = e.get("tags", {})
        kind = tags.get("amenity") or tags.get("emergency") or tags.get("man_made")
        if kind not in SERVICE_KIND or tags.get("building") and not tags.get("amenity"):
            continue
        c = e.get("center") or ({"lon": e["lon"], "lat": e["lat"]} if "lon" in e else None)
        if not c:
            continue
        p = Point(t(c["lon"], c["lat"]))
        if not serv_zone.contains(p):
            continue
        serv.append({"tipo": SERVICE_KIND[kind], "nombre": tags.get("name") or "", "distancia_m": round(gm.distance(p)),
                     "lat": round(c["lat"], 6), "lon": round(c["lon"], 6)})
    serv.sort(key=lambda s: s["distancia_m"])
    out["servicios"] = serv[:25]
    out["servicios_total"] = len(serv)

    # Vías dentro del área y su franja
    km_all = km_main = 0.0
    water_lines = []
    for e in els:
        if e.get("type") != "way" or "geometry" not in e:
            continue
        coords = [(pt["lon"], pt["lat"]) for pt in e["geometry"]]
        if len(coords) < 2:
            continue
        line = transform(t, LineString(coords))
        tags = e.get("tags", {})
        if tags.get("highway"):
            L = line.intersection(near).length / 1000
            km_all += L
            if tags["highway"] in ROAD_MAIN:
                km_main += L
        elif tags.get("waterway") or tags.get("natural") == "coastline" or not tags:
            water_lines.append(line)
    out["vias_km"] = round(km_all, 2)
    out["vias_principales_km"] = round(km_main, 2)

    # Ronda hídrica: edificaciones a 30 m o menos de un cauce o de la costa, dentro del área y su franja
    if detail:
        strip = None
        for wl in water_lines:
            b = wl.buffer(RONDA_M)
            strip = b if strip is None else strip.union(b)
        out["cauces_o_costa"] = len(water_lines)
        out["edificaciones_ronda"] = (sum(1 for p in bpts if near.contains(p) and strip.contains(p))
                                      if strip is not None else 0)
        if strip is not None:
            band = strip.intersection(near)
            if not band.is_empty:
                out["franja_ronda"] = mapping(transform(back, band.simplify(4)))
    else:
        out["cauces_o_costa"], out["edificaciones_ronda"] = len(water_lines), None

    # Ladera: la pendiente de cada edificación sale de la celda más cercana de la malla del modelo de elevación
    if detail and slope_grid and bpts:
        pts = [Point(t(lo, la)) for lo, la in zip(slope_grid["lon"], slope_grid["lat"])]
        deg = slope_grid["grados"]

        def steep_of(p, pts=pts, deg=deg):
            i = min(range(len(pts)), key=lambda k: pts[k].distance(p))
            return deg[i] is not None and deg[i] >= STEEP_DEG

        steep = sum(1 for p in bpts if near.contains(p) and steep_of(p))
        out["edificaciones_ladera"] = steep
        out["ladera_grados"] = STEEP_DEG
    else:
        out["edificaciones_ladera"] = None
        steep_of = None

    # Puntos para el mapa de riesgo: cada edificación del área y su franja, con marcas r (ronda) y l (ladera)
    if detail:
        pts = []
        for p, ll in zip(bpts, bll):
            if not near.contains(p):
                continue
            f = ("r" if strip is not None and strip.contains(p) else "") + ("l" if steep_of and steep_of(p) else "")
            pts.append([ll[0], ll[1], f])
        pts.sort(key=lambda x: -len(x[2]))
        out["puntos_edificaciones"] = pts[:MAX_POINTS]
        out["puntos_recortados"] = len(pts) > MAX_POINTS
    return out


def summary(x: dict) -> str:
    if x.get("edificaciones_alrededor") is None:
        b = (f"El área es grande para contar en detalle: el rectángulo de consulta tiene "
             f"{x.get('edificaciones_rectangulo', 0)} edificaciones mapeadas.")
    else:
        b = (f"{x['edificaciones_dentro']} edificaciones mapeadas dentro del área y {x['edificaciones_alrededor']} "
             f"contando {x['radio_alrededor_m']} m alrededor.")
    s = f" {x['servicios_total']} servicios esenciales a {x['radio_servicios_m']} m o menos." if x["servicios_total"] else \
        f" Ningún servicio esencial mapeado a {x['radio_servicios_m']} m o menos."
    v = f" {str(x['vias_km']).replace('.', ',')} km de vías en el área y su franja."
    r = (f" {x['edificaciones_ronda']} edificaciones a {x['ronda_m']} m o menos de un cauce o de la costa."
         if x.get("edificaciones_ronda") else "")
    lad = (f" {x['edificaciones_ladera']} sobre pendientes de {int(x['ladera_grados'])}° o más."
           if x.get("edificaciones_ladera") else "")
    return b + s + v + r + lad + " Fuente: OpenStreetMap; donde no se ha mapeado, faltan edificaciones."
