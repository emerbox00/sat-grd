"""Timelapse de un área con los recortes de satélite ya registrados en su cadena.

Cada cuadro es una imagen guardada como evidencia (con su SHA-256 en el registro encadenado), colocada sobre un
marco común según sus coordenadas, con el contorno del área, la orilla de esa fecha si existe, la fecha y la fuente.
No se descarga nada nuevo ni se interpola entre fechas: si un mes no tiene imagen limpia, no hay cuadro.

El resultado es determinista: con los mismos cuadros se obtienen los mismos bytes, así que el SHA-256 del GIF que
va en el expediente se puede volver a calcular.
"""
from __future__ import annotations

import hashlib
import io
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Area, Evidence, Observation
from . import storage

SOURCES = {"optico": ("sentinel2", "Sentinel-2 · Copernicus"), "radar": ("sentinel1", "Sentinel-1 (radar) · Copernicus")}
WIDTH = 640
MAX_FRAMES = 150
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


class TimelapseError(ValueError):
    pass


@dataclass
class Frame:
    when: datetime
    observation_id: str
    evidence_id: str
    sha256: str
    bounds: list[float]
    cloud: float | None
    shoreline: list | None = None


@dataclass
class Result:
    data: bytes
    fmt: str
    frames: list[Frame] = field(default_factory=list)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def frames_for(db: Session, area: Area, source: str = "optico", max_cloud: float = 40.0) -> list[Frame]:
    """Una imagen por fecha, de la fuente pedida, con nubosidad dentro del área hasta `max_cloud` %."""
    from .indicators import is_valid

    if source not in SOURCES:
        raise TimelapseError("Fuente no válida: use optico o radar")
    origin = SOURCES[source][0]
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id, Observation.origin == origin,
                                               Observation.superseded.is_(False))
                     .order_by(Observation.acquisition_date)).all()
    lines = {o.acquisition_date.date(): o.geometry["coordinates"] for o in obs
             if o.variable == "linea_costa" and o.geometry and o.geometry.get("type") == "LineString" and is_valid(o)[0]}
    by_day: dict = {}
    for o in obs:
        ev = next((e for e in o.evidence if e.content_type.startswith("image/")), None)
        if ev is None or not o.image_bounds or not is_valid(o)[0]:
            continue
        if o.cloud_cover_pct is not None and o.cloud_cover_pct > max_cloud:
            continue
        d = o.acquisition_date.date()
        if d not in by_day:
            by_day[d] = Frame(o.acquisition_date, o.id, ev.id, ev.sha256, list(o.image_bounds), o.cloud_cover_pct,
                              lines.get(d))
    frames = [by_day[d] for d in sorted(by_day)]
    if len(frames) > MAX_FRAMES:  # se conservan fechas repartidas a lo largo de toda la serie
        step = len(frames) / MAX_FRAMES
        frames = [frames[int(i * step)] for i in range(MAX_FRAMES - 1)] + [frames[-1]]
    return frames


def _extent(frames: list[Frame], area: Area) -> list[float]:
    xs0, ys0, xs1, ys1 = zip(*(f.bounds for f in frames))
    return [min(xs0), min(ys0), max(xs1), max(ys1)]


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow sin FreeType
        return ImageFont.load_default()


def _label(t: datetime) -> str:
    return f"{t.day} {MONTHS[t.month - 1]} {t.year}"


def render_frames(db: Session, area: Area, frames: list[Frame], source: str = "optico",
                  palette: bool = False) -> tuple[list[Image.Image], list[Frame]]:
    """Devuelve los cuadros y las imágenes que de verdad entraron (las que faltan o no coinciden se omiten).
    Con `palette` cada cuadro se reduce de una vez a la paleta del GIF, que ocupa la tercera parte de memoria."""
    if len(frames) < 2:
        raise TimelapseError("Hacen falta al menos dos imágenes de satélite guardadas para armar un timelapse")
    x0, y0, x1, y1 = _extent(frames, area)
    lat = (y0 + y1) / 2
    aspect = ((y1 - y0)) / max(1e-12, (x1 - x0) * math.cos(math.radians(lat)))
    W = WIDTH
    H = max(120, min(int(round(W * aspect)), 900))
    H += H % 2  # el video H.264 exige dimensiones pares
    px = lambda lon, la: ((lon - x0) / (x1 - x0) * W, (y1 - la) / (y1 - y0) * H)  # noqa: E731
    outline = []
    g = area.geometry or {}
    polys = [g["coordinates"]] if g.get("type") == "Polygon" else g.get("coordinates", []) if g.get("type") == "MultiPolygon" else []
    for poly in polys:
        outline.append([px(lo, la) for lo, la in poly[0]])
    big, small = _font(max(16, W // 26)), _font(max(11, W // 52))
    credit = SOURCES[source][1]
    out, used = [], []
    for f in frames:
        ev = db.get(Evidence, f.evidence_id)
        raw = storage.read(ev.storage_path) if ev else None
        if raw is None or hashlib.sha256(raw).hexdigest() != f.sha256:
            continue  # imagen faltante o alterada: no entra al timelapse
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        a0, b0 = px(f.bounds[0], f.bounds[3])
        a1, b1 = px(f.bounds[2], f.bounds[1])
        box = (int(round(a0)), int(round(b0)), max(int(round(a0)) + 1, int(round(a1))), max(int(round(b0)) + 1, int(round(b1))))
        canvas = Image.new("RGB", (W, H), (14, 18, 24))
        canvas.paste(im.resize((box[2] - box[0], box[3] - box[1]), Image.BILINEAR), box[:2])
        d = ImageDraw.Draw(canvas)
        for ring in outline:
            d.line(ring, fill=(250, 204, 21), width=2)
        if f.shoreline:
            d.line([px(lo, la) for lo, la in f.shoreline], fill=(56, 189, 248), width=3)
        # Franja inferior con la fecha y la fuente; franja superior con el área.
        d.rectangle([0, H - big.size - 18, W, H], fill=(0, 0, 0))
        d.text((10, H - big.size - 12), _label(f.when), font=big, fill=(255, 255, 255))
        cw = d.textlength(credit, font=small)
        d.text((W - cw - 10, H - small.size - 10), credit, font=small, fill=(200, 200, 200))
        title = f"{area.code} · {area.name}"[:70] + ("  [datos de ejemplo]" if area.is_simulated else "")
        d.rectangle([0, 0, W, small.size + 10], fill=(0, 0, 0))
        d.text((8, 4), title, font=small, fill=(230, 230, 230))
        out.append(_palette(canvas) if palette else canvas)
        used.append(f)
    if len(out) < 2:
        raise TimelapseError("Menos de dos imágenes disponibles con su huella intacta")
    return out, used


def _palette(im: Image.Image) -> Image.Image:
    return im if im.mode == "P" else im.convert("P", palette=Image.ADAPTIVE, colors=255, dither=Image.Dither.NONE)


def to_gif(images: list[Image.Image], ms: int = 700) -> bytes:
    pal = [_palette(im) for im in images]
    buf = io.BytesIO()
    durations = [ms] * (len(pal) - 1) + [ms * 3]
    pal[0].save(buf, "GIF", save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=False,
                disposal=1)
    return buf.getvalue()


def ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        from shutil import which
        return which("ffmpeg")


def to_mp4(images: list[Image.Image], ms: int = 700) -> bytes:
    exe = ffmpeg_exe()
    if not exe:
        raise TimelapseError("El servidor no tiene ffmpeg: descargue el GIF")
    fps = 1000 / ms
    with tempfile.TemporaryDirectory() as tmp:
        frames = images + [images[-1]] * 2  # el último cuadro se queda un poco más
        for i, im in enumerate(frames):
            im.save(os.path.join(tmp, f"f{i:04d}.png"))
        out = os.path.join(tmp, "out.mp4")
        cmd = [exe, "-y", "-loglevel", "error", "-framerate", f"{fps:.4f}", "-i", os.path.join(tmp, "f%04d.png"),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "25",
               "-movflags", "+faststart", out]
        p = subprocess.run(cmd, capture_output=True, timeout=180)
        if p.returncode != 0:
            raise TimelapseError(f"ffmpeg falló: {p.stderr.decode(errors='ignore')[:300]}")
        with open(out, "rb") as fh:
            return fh.read()


def build(db: Session, area: Area, fmt: str = "gif", source: str = "optico", ms: int = 700,
          max_cloud: float = 40.0) -> Result:
    if fmt not in ("gif", "mp4"):
        raise TimelapseError("Formato no válido: use gif o mp4")
    ms = max(150, min(int(ms), 3000))
    frames = frames_for(db, area, source, max_cloud)
    images, used = render_frames(db, area, frames, source, palette=fmt == "gif")
    data = to_gif(images, ms) if fmt == "gif" else to_mp4(images, ms)
    return Result(data, fmt, used)


def describe(r: Result, area: Area, source: str = "optico") -> dict:
    """Metadatos para el expediente: el hash del archivo y de dónde sale cada cuadro."""
    from . import ledger
    return {"archivo": f"timelapse/timelapse_{area.code}.{r.fmt}", "formato": r.fmt, "sha256": r.sha256,
            "bytes": len(r.data), "fuente": SOURCES[source][1],
            "cuadros": [{"fecha": ledger.iso(f.when), "observacion_id": f.observation_id, "evidencia_sha256": f.sha256}
                        for f in r.frames],
            "nota": "Animación hecha solo con imágenes registradas en la cadena (cada cuadro indica el SHA-256 de su "
                    "imagen). No añade datos: muestra en orden lo que ya está en el expediente."}
