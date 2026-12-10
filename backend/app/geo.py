"""Utilidades geoespaciales.

Regla: nunca medir en grados. Superficies, perímetros y longitudes se calculan
sobre el elipsoide WGS 84 (pyproj.Geod). Distancias entre geometrías se
calculan en un sistema proyectado local: UTM cuando el área cabe en un huso y
no es polar; en otro caso, una proyección azimutal equivalente de Lambert
centrada en el área.
"""
from __future__ import annotations

from functools import lru_cache

from pyproj import CRS, Geod, Transformer
from shapely import wkt as _wkt  # noqa: F401  (disponible para importaciones futuras)
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform
from shapely.validation import explain_validity

GEOD = Geod(ellps="WGS84")
ALLOWED_TYPES = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}


class GeometryError(ValueError):
    pass


def parse_geometry(geojson: dict) -> BaseGeometry:
    if not isinstance(geojson, dict) or "type" not in geojson:
        raise GeometryError("La geometría debe ser un objeto GeoJSON con 'type' y 'coordinates'")
    if geojson.get("type") == "Feature":
        geojson = geojson.get("geometry") or {}
    if geojson.get("type") not in ALLOWED_TYPES:
        raise GeometryError(f"Tipo de geometría no admitido: {geojson.get('type')}")
    try:
        geom = shape(geojson)
    except Exception as exc:  # shapely lanza tipos variados
        raise GeometryError(f"Coordenadas inválidas: {exc}") from exc
    if geom.is_empty:
        raise GeometryError("La geometría está vacía")
    minx, miny, maxx, maxy = geom.bounds
    if not (-180 <= minx <= 180 and -180 <= maxx <= 180 and -90 <= miny <= 90 and -90 <= maxy <= 90):
        raise GeometryError("Coordenadas fuera de rango WGS 84 (longitud −180..180, latitud −90..90). ¿Invirtió lat/lon?")
    if not geom.is_valid:
        raise GeometryError(f"Geometría inválida: {explain_validity(geom)}")
    return geom


def metric_crs_for(geom: BaseGeometry) -> str:
    minx, miny, maxx, maxy = geom.bounds
    c = geom.centroid
    lon, lat = c.x, c.y
    if (maxx - minx) <= 6 and -80 <= lat <= 84:
        zone = int((lon + 180) // 6) + 1
        zone = min(max(zone, 1), 60)
        return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"
    return f"+proj=laea +lat_0={lat:.6f} +lon_0={lon:.6f} +datum=WGS84 +units=m +no_defs"


@lru_cache(maxsize=256)
def _to_metric(crs: str) -> Transformer:
    return Transformer.from_crs(CRS.from_epsg(4326), CRS.from_user_input(crs), always_xy=True)


def to_metric(geom: BaseGeometry, crs: str) -> BaseGeometry:
    return transform(_to_metric(crs).transform, geom)


def geodesic_metrics(geom: BaseGeometry) -> dict:
    """Superficie (m²), perímetro (m) y longitud (m) geodésicos."""
    gtype = geom.geom_type
    out = {"area_m2": 0.0, "perimeter_m": 0.0, "length_m": 0.0, "method": "geodésico WGS 84 (pyproj.Geod)"}
    if gtype in ("Polygon", "MultiPolygon"):
        area, perim = GEOD.geometry_area_perimeter(geom)
        out["area_m2"] = abs(area)
        out["perimeter_m"] = perim
    elif gtype in ("LineString", "MultiLineString"):
        out["length_m"] = GEOD.geometry_length(geom)
    return out


def bbox(geom: BaseGeometry) -> list[float]:
    return [round(v, 7) for v in geom.bounds]


def representative_point(geom: BaseGeometry) -> dict:
    return mapping(geom.representative_point())


def line_displacement(reference: BaseGeometry, current: BaseGeometry, crs: str, samples: int = 100) -> dict:
    """Distancia entre dos líneas (p. ej., líneas de costa) en metros.

    Muestrea `samples` puntos equiespaciados sobre la línea actual y mide la
    distancia mínima a la línea de referencia en el CRS métrico. Devuelve media,
    máxima (aprox. Hausdorff dirigido) y desviación estándar. No asigna signo
    (erosión/acreción) porque requiere conocer el lado del mar o del cauce.
    """
    ref_m = to_metric(reference, crs)
    cur_m = to_metric(current, crs)
    if cur_m.length == 0:
        raise GeometryError("La línea actual tiene longitud nula")
    dists = []
    for i in range(samples + 1):
        p = cur_m.interpolate(i / samples, normalized=True)
        dists.append(p.distance(ref_m))
    n = len(dists)
    mean = sum(dists) / n
    var = sum((d - mean) ** 2 for d in dists) / max(n - 1, 1)
    return {"mean_m": mean, "max_m": max(dists), "std_m": var**0.5, "samples": n}


def reproject(fn, geom):
    """Reproyecta una geometría completa de una vez con un transformador de pyproj (fn acepta arreglos)."""
    import numpy as np
    import shapely

    return shapely.transform(geom, lambda xy: np.column_stack(fn(xy[:, 0], xy[:, 1])))
