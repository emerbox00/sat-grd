"""Traza la línea de costa real de Puerto Colombia con Sentinel-2 (una escena despejada por año).

Uso: python scripts/generar_costa.py  → escribe app/data/costa_puerto_colombia.json y app/data/costa/*.png
Método: NDWI = (B03 − B08)/(B03 + B08) a 10 m; agua = NDWI > 0; la orilla es la curva de nivel NDWI = 0
más larga dentro del área, con el mar conectado al borde norte. Sin corrección de marea.
"""
from __future__ import annotations

import io
import json
import sys
from datetime import date
from pathlib import Path

import httpx
import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy import ndimage
from shapely.geometry import LineString, shape
from shapely.ops import transform as shp_transform
from skimage import measure

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.seed import COSTA_PC, COSTA_PC_BBOX  # noqa: E402
from app.services import sentinel as s  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "app" / "data"
YEARS = range(2017, 2027)


def best_scene(year: int) -> dict | None:
    items = s.search(COSTA_PC, date(year, 1, 1), date(year, 12, 31) if year < 2026 else date(2026, 11, 30), max_cloud=15)
    items = [i for i in items if i["properties"].get("eo:cloud_cover") is not None]
    # Preferir la temporada seca (dic–abr), mar más tranquilo y menos nubes.
    items.sort(key=lambda i: (int(i["properties"]["datetime"][5:7]) not in (1, 2, 3, 4, 12), i["properties"]["eo:cloud_cover"]))
    return items[0] if items else None


def main() -> None:
    (OUT / "costa").mkdir(parents=True, exist_ok=True)
    area = shape(COSTA_PC)
    minx, miny, maxx, maxy = COSTA_PC_BBOX
    res = []
    with httpx.Client(timeout=90, follow_redirects=True) as c:
        for y in YEARS:
            it = best_scene(y)
            if not it:
                print(y, "sin escena despejada"); continue
            p, a = it["properties"], it["assets"]
            epsg = p.get("proj:epsg") or int(str(p.get("proj:code")).split(":")[-1])
            fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
            inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
            bx = shp_transform(fwd, shape({"type": "Polygon", "coordinates": [[[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]]}))
            b = bx.bounds
            g, x0, y0, px = s.read_window(a["green"]["href"], a["green"]["proj:transform"], b, c)
            n, *_ = s.read_window(a["nir"]["href"], a["nir"]["proj:transform"], b, c)
            scl, sx0, sy0, spx = s.read_window(a["scl"]["href"], a["scl"]["proj:transform"], b, c)
            tci, *_ = s.read_window(a["visual"]["href"], a["visual"]["proj:transform"], b, c)
            gb, nb = a["green"]["raster:bands"][0], a["nir"]["raster:bands"][0]
            gr = g * gb["scale"] + gb["offset"]; nr = n * nb["scale"] + nb["offset"]
            ndwi = (gr - nr) / np.where(gr + nr == 0, 1, gr + nr)
            rows, cols = ndwi.shape
            ys = y0 - (np.arange(rows) + .5) * px; xs = x0 + (np.arange(cols) + .5) * px
            si = np.clip(((sy0 - ys) / spx).astype(int), 0, scl.shape[0] - 1)
            sj = np.clip(((xs - sx0) / spx).astype(int), 0, scl.shape[1] - 1)
            cloud = np.isin(scl[np.ix_(si, sj)], [3, 8, 9, 10]).mean() * 100
            water = ndimage.binary_opening(ndwi > 0, iterations=1)
            lab, _ = ndimage.label(water)
            sea_labels = set(np.unique(lab[0, :])) | set(np.unique(lab[:, 0]))
            sea_labels.discard(0)
            sea = np.isin(lab, list(sea_labels))
            sea = ndimage.binary_fill_holes(ndimage.binary_closing(sea, iterations=2))
            contours = measure.find_contours(ndimage.gaussian_filter(sea.astype(float), 1.0), 0.5)
            if not contours:
                print(y, "sin contorno"); continue
            cmax = max(contours, key=len)
            # Se descartan los tramos que siguen el borde de la ventana (no son orilla).
            segs, cur = [], []
            for rr, cc in cmax:
                if rr <= 1.5 or cc <= 1.5 or rr >= rows - 2.5 or cc >= cols - 2.5:
                    if len(cur) > 1:
                        segs.append(cur)
                    cur = []
                else:
                    cur.append(inv(x0 + (cc + .5) * px, y0 - (rr + .5) * px))
            if len(cur) > 1:
                segs.append(cur)
            pts = max(segs, key=len)
            line = LineString(pts).intersection(area)
            if line.geom_type == "MultiLineString":
                line = max(line.geoms, key=lambda l: l.length)
            if line.is_empty or line.geom_type != "LineString":
                print(y, "contorno fuera del área"); continue
            line = line.simplify(0.00003)
            img = Image.fromarray(tci.astype(np.uint8)).resize((cols * 2, rows * 2), Image.NEAREST)
            name = f"costa_{p['datetime'][:10]}.png"
            buf = io.BytesIO(); img.save(buf, "PNG", optimize=True); (OUT / "costa" / name).write_bytes(buf.getvalue())
            res.append({"scene_id": it["id"], "acquired": p["datetime"], "scene_cloud_pct": p.get("eo:cloud_cover"),
                        "cloud_pct_area": round(float(cloud), 1), "line": [[round(x, 6), round(y2, 6)] for x, y2 in line.coords],
                        "image": name, "image_bounds_utm": [x0, y0 - rows * px, x0 + cols * px, y0], "epsg": epsg})
            print(y, it["id"], p["datetime"][:10], p.get("eo:cloud_cover"), len(line.coords), name)
    (OUT / "costa_puerto_colombia.json").write_text(json.dumps({
        "fuente": "Sentinel-2 L2A, colección sentinel-2-c1-l2a de Earth Search (Element 84, AWS Open Data)",
        "metodo": "NDWI (B03−B08)/(B03+B08) a 10 m, agua conectada al mar, curva de nivel 0,5 tras suavizado gaussiano de 1 píxel",
        "imagen_bounds_wgs84": list(COSTA_PC_BBOX), "escenas": res}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
