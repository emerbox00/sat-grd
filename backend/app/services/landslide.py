"""Pendiente del terreno y constantes de deslizamiento (remoción en masa).

La lluvia, las señales de campo y la actualización diaria viven en hazards.py, que sirve a todos los dominios.
"""
from __future__ import annotations

import numpy as np
from shapely.geometry import Point, shape

from .external import GEOD, ExternalError, elevations

# Por debajo de esta pendiente máxima el terreno se toma como casi plano. El modelo de 90 m suaviza las laderas,
# así que el umbral es bajo a propósito: es preferible avisar de más que dejar fuera una ladera real.
FLAT_MAX_DEG = 10.0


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
    # La malla queda guardada para cruzarla con las edificaciones (exposición en ladera).
    malla = {"lon": [round(p[0], 6) for row in pts for p in row], "lat": [round(p[1], 6) for row in pts for p in row],
             "grados": [None if np.isnan(v) else round(float(v), 1) for v in deg.ravel()]}
    return {
        "malla": malla,
        "media_grados": round(float(np.mean(sel)), 1), "p90_grados": round(float(np.percentile(sel, 90)), 1),
        "max_grados": round(mx, 1), "puntos": int(sel.size), "separacion_m": round(min(sx, sy)),
        "aplica": mx >= FLAT_MAX_DEG, "umbral_plano_grados": FLAT_MAX_DEG,
        "fuente": "Copernicus DEM GLO-90 vía Open-Meteo",
    }
