"""Población expuesta: cuántas personas viven en el área y alrededor, según WorldPop.

WorldPop (Universidad de Southampton) reparte los censos en celdas de 100 m usando edificaciones, vías y otras
capas. Aquí se suma la población 2020 dentro del área ampliada 100 m y, si hay cauces cerca, en la franja de ronda
de 30 m. La proporción de menores de 5 años y de mayores de 65 sale de las cohortes por edad (celdas de 1 km) en un
recuadro de unos 4 km alrededor, y se aplica a la cifra de 100 m. Es una estimación modelada, no un censo.
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor

import httpx
from shapely.geometry import mapping, shape

from ..config import settings
from ..geo import reproject
from .external import ExternalError

log = logging.getLogger("satgrd.poblacion")

BASE = "https://worldpop.arcgis.com/arcgis/rest/services"
TOTAL = ("WorldPop_Total_Population_100m", "Total Population")
COHORTS = "WorldPop_Population_Cohorts_1km"
Y2020, Y2000 = 1577836800000, 946684800000
UNDER5 = [f"{s} births" for s in ("Male", "Female")] + [f"{s} age 1.00 to 4.99 years" for s in ("Males", "Females")]
OVER65 = [f"{s} age {a} years" for s in ("Males", "Females") for a in ("65.0 to 69.99", "70.0 to 74.99", "75.0 to 79.99")] \
    + [f"{s} over 80 years of age" for s in ("Males", "Females")]
NEAR_M = 100
BOX_DEG = 0.02          # medio lado del recuadro de las cohortes (≈ 2,2 km)
MAX_KM2 = 2500


def _rings(geom) -> list:
    polys = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    out = []
    for p in polys:
        if p.geom_type != "Polygon":
            continue
        out.append([[round(x, 6), round(y, 6)] for x, y in p.exterior.coords])
        out += [[[round(x, 6), round(y, 6)] for x, y in r.coords] for r in p.interiors]
    return out


def zonal_sum(geom, service: str, variable: str, year: int = Y2020) -> float | None:
    """Suma de la capa dentro del polígono (lon/lat)."""
    rings = _rings(geom)
    if not rings:
        return None
    try:
        r = httpx.post(f"{BASE}/{service}/ImageServer/computeStatisticsHistograms", data={
            "geometry": json.dumps({"rings": rings, "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryPolygon", "f": "json",
            "mosaicRule": json.dumps({"multidimensionalDefinition": [
                {"variableName": variable, "dimensionName": "StdTime", "values": [year]}]})},
            timeout=settings.external_timeout_s, headers={"User-Agent": settings.nominatim_user_agent})
        r.raise_for_status()
        j = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ExternalError(f"WorldPop no respondió: {type(exc).__name__}") from exc
    if "error" in j:
        raise ExternalError(f"WorldPop: {j['error'].get('message', 'error')}")
    st = j.get("statistics") or []
    return float(st[0].get("sum") or 0) if st else 0.0


def compute(geometry: dict, crs: str, ronda: dict | None = None, query=None) -> dict:
    from pyproj import Transformer

    g = shape(geometry)
    fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    back = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform
    gm = reproject(fwd, g)
    near_m = gm.buffer(NEAR_M)
    if near_m.area / 1e6 > MAX_KM2:
        return {"aplica": False, "motivo": f"El área supera {MAX_KM2} km²; WorldPop se consulta para áreas menores."}
    near = reproject(back, near_m)
    c = g.centroid
    box = shape({"type": "Polygon", "coordinates": [[
        [c.x - BOX_DEG, c.y - BOX_DEG], [c.x + BOX_DEG, c.y - BOX_DEG], [c.x + BOX_DEG, c.y + BOX_DEG],
        [c.x - BOX_DEG, c.y + BOX_DEG], [c.x - BOX_DEG, c.y - BOX_DEG]]]})
    if near.area > box.area:
        box = near.envelope
    jobs = {"total": (near, *TOTAL, Y2020), "total_2000": (near, *TOTAL, Y2000), "caja": (box, *TOTAL, Y2020)}
    if ronda:
        jobs["ronda"] = (shape(ronda), *TOTAL, Y2020)
    for v in UNDER5 + OVER65:
        jobs[v] = (box, COHORTS, v, Y2020)
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {k: ex.submit(query or zonal_sum, *a) for k, a in jobs.items()}
        res = {k: f.result() for k, f in futs.items()}
    total = res["total"] or 0.0
    caja = res["caja"] or 0.0
    u5 = sum(res[v] or 0 for v in UNDER5)
    o65 = sum(res[v] or 0 for v in OVER65)
    share_u5 = u5 / caja if caja > 50 else None
    share_o65 = o65 / caja if caja > 50 else None
    out = {
        "aplica": True, "anio": 2020, "poblacion": round(total), "poblacion_2000": round(res["total_2000"] or 0),
        "radio_alrededor_m": NEAR_M,
        "poblacion_ronda": round(res["ronda"]) if res.get("ronda") is not None else None,
        "proporcion_menores_5": round(share_u5, 3) if share_u5 is not None else None,
        "proporcion_mayores_65": round(share_o65, 3) if share_o65 is not None else None,
        "menores_5": round(total * share_u5) if share_u5 is not None else None,
        "mayores_65": round(total * share_o65) if share_o65 is not None else None,
        "superficie_km2": round(near_m.area / 1e6, 2),
        "fuente": "WorldPop (Universidad de Southampton), población total 100 m y cohortes por edad 1 km, 2020; "
                  "servicio ArcGIS de WorldPop. CC BY 4.0",
    }
    if out["poblacion_2000"]:
        out["crecimiento_pct"] = round(100 * (total - out["poblacion_2000"]) / out["poblacion_2000"])
    out["densidad_km2"] = round(total / out["superficie_km2"]) if out["superficie_km2"] else None
    return out


def summary(x: dict) -> str:
    from .narrative import n

    if not x.get("aplica", True):
        return x.get("motivo", "WorldPop no aplica para esta área.")
    s = (f"Viven unas {n(x['poblacion'])} personas en el área y {x['radio_alrededor_m']} m alrededor, según el modelo "
         f"WorldPop {x['anio']}")
    if x.get("crecimiento_pct") is not None and x["poblacion_2000"] >= 20:
        s += f" ({'+' if x['crecimiento_pct'] >= 0 else ''}{x['crecimiento_pct']} % desde 2000)"
    s += "."
    if x.get("menores_5") is not None:
        s += f" De ellas, cerca de {n(x['menores_5'])} serían menores de 5 años y {n(x['mayores_65'])} mayores de 65."
    if x.get("poblacion_ronda"):
        s += f" Unas {n(x['poblacion_ronda'])} viven a 30 m o menos de un cauce o de la costa."
    return s
