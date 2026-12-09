"""Cambio de la línea de costa por perfiles perpendiculares (método habitual en estudios de erosión costera).

Se trazan perfiles cada `spacing` metros, perpendiculares a la línea base (la primera válida). En cada perfil
se mide la distancia con signo entre la línea base y la línea de cada fecha. El lado del mar se decide con el
modelo de elevación: el lado que queda a cota ≈ 0 m es el mar. Positivo = la orilla entró en tierra (retroceso).
"""
from __future__ import annotations

import math

from pyproj import Transformer
from shapely.geometry import LineString, MultiPoint, Point, shape
from shapely.ops import transform as shp_transform

from . import external


def _metric_epsg(lon: float, lat: float) -> int:
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def sea_side(base_wgs: LineString) -> str | None:
    """'izquierda' o 'derecha' respecto del sentido de la línea base, según el modelo de elevación."""
    mid = base_wgs.interpolate(0.5, normalized=True)
    a = base_wgs.interpolate(0.45, normalized=True)
    b = base_wgs.interpolate(0.55, normalized=True)
    dx, dy = b.x - a.x, b.y - a.y
    n = math.hypot(dx, dy) or 1
    # Se mira a 200, 500 y 900 m de cada lado y se toma la cota más alta. Con una sola distancia, una laguna costera
    # detrás de la barra (cota ≈ 0 m, como el mar) puede hacer que se elija el lado equivocado: más lejos, el
    # terreno sube y el mar no.
    offs = (0.0018, 0.0045, 0.0081)
    pts = [(mid.x - dy / n * o, mid.y + dx / n * o) for o in offs] + [(mid.x + dy / n * o, mid.y - dx / n * o) for o in offs]
    try:
        z = external.elevations(pts)
    except external.ExternalError:
        return None
    zl = [v for v in z[: len(offs)] if v is not None]
    zr = [v for v in z[len(offs):] if v is not None]
    if not zl or not zr:
        return None
    zl, zr = max(zl), max(zr)
    if abs(zl - zr) < 1:
        return None
    return "izquierda" if zl < zr else "derecha"


def analyze(lines: list[tuple[str, str, dict]], spacing: float = 50.0) -> dict:
    """lines: [(fecha_iso, id_observación, geometría LineString WGS84)] ordenadas por fecha."""
    if len(lines) < 2:
        return {"estado": "datos_insuficientes", "series": []}
    base_wgs = shape(lines[0][2])
    c = base_wgs.centroid
    epsg = _metric_epsg(c.x, c.y)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    base = shp_transform(fwd, base_wgs)
    guide = base.simplify(40)
    side = sea_side(base_wgs)
    transects = []
    d = spacing / 2
    while d < guide.length:
        p = guide.interpolate(d)
        p1, p2 = guide.interpolate(max(0, d - 25)), guide.interpolate(min(guide.length, d + 25))
        tx, ty = p2.x - p1.x, p2.y - p1.y
        n = math.hypot(tx, ty) or 1
        nx, ny = -ty / n, tx / n  # normal hacia la izquierda
        transects.append((p, nx, ny, LineString([(p.x - nx * 400, p.y - ny * 400), (p.x + nx * 400, p.y + ny * 400)])))
        d += spacing

    def offsets(line: LineString) -> list[float | None]:
        out = []
        for p, nx, ny, t in transects:
            hit = t.intersection(line)
            pts = [hit] if isinstance(hit, Point) else list(hit.geoms) if isinstance(hit, MultiPoint) else []
            pts = [q for q in pts if isinstance(q, Point)]
            if not pts:
                out.append(None)
                continue
            q = min(pts, key=lambda q: q.distance(p))
            out.append((q.x - p.x) * nx + (q.y - p.y) * ny)  # + = hacia la izquierda
        return out

    ref = offsets(base)
    sign = -1 if side == "izquierda" else 1 if side == "derecha" else None
    series = []
    for fecha, oid, geom in lines:
        cur = offsets(shp_transform(fwd, shape(geom)))
        pairs = [(k, (a - b) * (sign or 1)) for k, (a, b) in enumerate(zip(cur, ref)) if a is not None and b is not None]
        diffs = [x for _, x in pairs]  # con signo conocido: + = retroceso (hacia tierra)
        # Los perfiles de los extremos se excluyen del máximo: ahí la línea puede cortarse por el borde del área.
        inner = [kv for kv in pairs if 3 <= kv[0] < len(transects) - 3] or pairs
        kmax = max(inner, key=lambda kv: kv[1])[0] if inner and sign is not None else None
        if not diffs:
            series.append({"fecha": fecha, "observacion_id": oid, "perfiles": 0})
            continue
        diffs_sorted = sorted(diffs)
        m = len(diffs)
        series.append({
            "fecha": fecha, "observacion_id": oid, "perfiles": m,
            "cambio_medio_m": round(sum(diffs) / m, 1),
            "cambio_mediano_m": round(diffs_sorted[m // 2], 1),
            "retroceso_max_m": round(max(x for _, x in inner), 1) if sign is not None and inner else None,
            "avance_max_m": round(-min(diffs), 1) if sign is not None else None,
            "pct_perfiles_retroceso": round(100 * sum(1 for x in diffs if x > 10) / m) if sign is not None else None,
            "area_neta_ha": round(sum(diffs) * spacing / 1e4, 2) if sign is not None else None,
            "punto_max": [round(c, 6) for c in inv(transects[kmax][0].x, transects[kmax][0].y)] if kmax is not None else None,
            # Distancia de cada perfil, en orden a lo largo de la costa (+ = retroceso). Con ella se dibuja la orilla año por año.
            "perfil_m": [round((a - b) * (sign or 1), 1) if a is not None and b is not None else None for a, b in zip(cur, ref)],
        })
    first, last = lines[0][0], lines[-1][0]
    yrs = max((_years(first, last)), 1e-6)
    last_s = series[-1]
    return {
        "estado": "ok", "lado_mar": side, "con_signo": sign is not None,
        "espaciado_m": spacing, "perfiles": len(transects), "longitud_km": round(guide.length / 1000, 2),
        "linea_base": first,
        "tasa_m_anio": round(last_s.get("cambio_medio_m", 0) / yrs, 2) if last_s.get("perfiles") else None,
        "series": series,
        "metodo": (f"Perfiles perpendiculares cada {spacing:.0f} m sobre la línea base del {first[:10]}; distancia "
                   "con signo hasta la orilla de cada fecha. Lado del mar según el modelo de elevación Copernicus DEM."),
        "limitaciones": ("Sin corrección de marea ni de oleaje: cambios menores de 10 a 15 m pueden deberse a eso. "
                         "Resolución de 10 m de Sentinel-2."),
    }


def _years(a: str, b: str) -> float:
    from datetime import datetime
    da, db = datetime.fromisoformat(a[:19]), datetime.fromisoformat(b[:19])
    return (db - da).days / 365.25
