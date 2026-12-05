"""Agua de la laguna y verdor del manglar en la Ciénaga de los Manatíes, en las mismas escenas de la línea de costa.

Uso: python scripts/generar_costa.py manaties   (primero: elige las escenas y traza la barra)
     python scripts/generar_manaties.py         (después: agrega agua y verdor a app/data/costa_manaties.json)

Para cada escena, dentro de la zona del humedal (detrás de la barra de playa):
- agua_ha: píxeles con NDWI > 0 o MNDWI > 0,1 que NO están conectados al mar, a 10 m (1 píxel = 0,01 ha).
- ndvi_medio: NDVI medio sobre una máscara FIJA, la vegetación densa de 2018 (NDVI > 0,6). Si el manglar
  se seca, el verdor de esa misma superficie baja.
- vegetacion_densa_ha: superficie con NDVI > 0,6 en la escena.
Sin corrección de nivel del agua ni de estación: la serie usa escenas de temporada seca cuando las hay.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import httpx
import numpy as np
import shapely
from pyproj import Transformer
from scipy import ndimage
from shapely.geometry import shape
from shapely.ops import transform as shp_transform

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.seed import COSTA_MAN, COSTA_MAN_BBOX  # noqa: E402
from app.services import sentinel as s  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "app" / "data" / "costa_manaties.json"
# Laguna y manglar detrás de la barra, de Punta Roca hacia el oriente.
HUMEDAL = {"type": "Polygon", "coordinates": [[[-74.9145, 11.0400], [-74.8975, 11.0400], [-74.8975, 11.0436],
                                                [-74.9145, 11.0446], [-74.9145, 11.0400]]]}


def bands(it: dict, c: httpx.Client):
    a = it["assets"]
    p = it["properties"]
    epsg = p.get("proj:epsg") or int(str(p.get("proj:code")).split(":")[-1])
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    minx, miny, maxx, maxy = COSTA_MAN_BBOX
    x1, y1 = fwd(minx, miny)
    x2, y2 = fwd(maxx, maxy)
    b = (x1, y1, x2, y2)
    out = {}
    for k in ("green", "red", "nir", "swir16"):
        arr, x0, y0, px = s.read_window(a[k]["href"], a[k]["proj:transform"], b, c)
        bd = a[k]["raster:bands"][0]
        out[k] = (arr * bd["scale"] + bd["offset"], x0, y0, px)
    g, x0, y0, px = out["green"]
    rows, cols = g.shape
    ys = y0 - (np.arange(rows) + .5) * px
    xs = x0 + (np.arange(cols) + .5) * px
    w, wx0, wy0, wpx = out["swir16"]
    wi = np.clip(((wy0 - ys) / wpx).astype(int), 0, w.shape[0] - 1)
    wj = np.clip(((xs - wx0) / wpx).astype(int), 0, w.shape[1] - 1)
    sw = w[np.ix_(wi, wj)]
    XX, YY = np.meshgrid(xs, ys)
    hum = shapely.contains_xy(shp_transform(fwd, shape(HUMEDAL)), XX, YY)
    area = shapely.contains_xy(shp_transform(fwd, shape(COSTA_MAN)), XX, YY)
    return g, out["red"][0], out["nir"][0], sw, hum, area


def main() -> None:
    d = json.loads(DATA.read_text(encoding="utf-8"))
    base_mask = None
    with httpx.Client(timeout=90, follow_redirects=True) as c:
        for e in d["escenas"]:
            day = date.fromisoformat(e["acquired"][:10])
            it = next(i for i in s.search(COSTA_MAN, day, day, max_cloud=100) if i["id"] == e["scene_id"])
            g, r, n, sw, hum, area = bands(it, c)
            ndwi = (g - n) / np.where(g + n == 0, 1, g + n)
            mndwi = (g - sw) / np.where(g + sw == 0, 1, g + sw)
            ndvi = (n - r) / np.where(n + r == 0, 1, n + r)
            water = (ndwi > 0) | (mndwi > 0.1)
            lab, _ = ndimage.label(water)
            sea = np.isin(lab, list(set(np.unique(lab[0, :])) - {0}))
            lagoon = water & ~sea & hum
            dense = (ndvi > 0.6) & hum & ~sea
            if base_mask is None:
                base_mask = dense.copy()  # vegetación densa de la primera escena (2018)
            e["agua_ha"] = round(float(lagoon.sum()) * 0.01, 2)
            e["vegetacion_densa_ha"] = round(float(dense.sum()) * 0.01, 2)
            e["ndvi_medio"] = round(float(ndvi[base_mask].mean()), 3)
            e["ndvi_pixeles"] = int(base_mask.sum())
            print(e["acquired"][:10], "agua", e["agua_ha"], "ha · veg densa", e["vegetacion_densa_ha"], "ha · NDVI manglar 2018",
                  e["ndvi_medio"])
    d["humedal"] = HUMEDAL
    d["metodo_cobertura"] = ("Agua: NDWI (B03−B08) > 0 o MNDWI (B03−B11) > 0,1, sin conexión con el mar, dentro de la zona "
                             "del humedal. Verdor: NDVI (B08−B04)/(B08+B04) medio sobre la vegetación densa de la primera "
                             "escena (NDVI > 0,6). Sentinel-2 L2A a 10 m.")
    DATA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
