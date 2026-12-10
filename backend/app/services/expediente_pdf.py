"""Expediente en PDF: el documento que se lee y se presenta. Reúne lo que antes iba en el informe técnico y lo
que prueba la integridad del expediente, en 17 secciones.

La prueba es expediente.json, firmado y con sello de tiempo; este PDF lo describe con imágenes, tablas y
gráficos, y lleva el código QR y la huella para comprobarlo.
"""
from __future__ import annotations

import io
import json
import math
from collections import Counter
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402
from reportlab.graphics.barcode.qr import QrCodeWidget  # noqa: E402
from reportlab.graphics.shapes import Drawing  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image as RLImage, KeepTogether, Paragraph, SimpleDocTemplate,  # noqa: E402
                                Spacer, Table, TableStyle)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from ..config import settings  # noqa: E402
from ..models import Area, Evidence  # noqa: E402
from . import evolution, storage  # noqa: E402
from .indicators import catalog_index, latest_results  # noqa: E402

INK = colors.HexColor("#14232e")
MUTED = colors.HexColor("#4a5a64")
ACCENT = colors.HexColor("#0e7490")
RED = colors.HexColor("#b42318")
ORIGIN = {"sentinel2": "Sentinel-2 (satélite)", "sentinel1": "Sentinel-1 (radar)", "captura_campo": "Foto de campo",
          "manual": "Carga manual", "demo": "Ejemplo (simulado)"}
REL = {"habitante": "habitante del lugar", "visitante": "visitante del lugar"}
TYPE = {"area": "área", "area_editada": "área editada", "observacion": "observación", "evidencia": "evidencia",
        "retroactivo": "registro anterior a la cadena"}


def _esc(t) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _day(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        d = datetime.fromisoformat(iso.replace("Z", ""))
    except ValueError:
        return iso
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    return f"{d.day} {meses[d.month - 1]} {d.year}"


def _num(v, nd=1) -> str:
    if v is None:
        return "—"
    if isinstance(v, (int,)) or (isinstance(v, float) and v.is_integer() and abs(v) >= 100):
        return f"{int(v):,}".replace(",", ".")
    return f"{v:.{nd}f}".replace(".", ",")


class _S:
    def __init__(self):
        ss = getSampleStyleSheet()
        self.title = ParagraphStyle("t", parent=ss["Title"], fontSize=19, leading=23, alignment=0, textColor=INK)
        self.h1 = ParagraphStyle("h1", parent=ss["Heading2"], fontSize=13, spaceBefore=14, spaceAfter=6, textColor=INK)
        self.h2 = ParagraphStyle("h2", parent=ss["Heading3"], fontSize=10, spaceBefore=8, spaceAfter=3, textColor=INK)
        self.body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12.5, textColor=INK)
        self.lead = ParagraphStyle("l", parent=self.body, fontSize=10.5, leading=15)
        self.small = ParagraphStyle("s", parent=self.body, fontSize=7.6, leading=10, textColor=MUTED)
        self.mono = ParagraphStyle("m", parent=self.small, fontName="Courier", fontSize=6.8, leading=8.5)
        self.cell = ParagraphStyle("c", parent=self.body, fontSize=7.6, leading=9.6)
        self.warn = ParagraphStyle("w", parent=self.body, textColor=RED, fontName="Helvetica-Bold")
        self.big = ParagraphStyle("big", parent=self.body, fontSize=22, leading=25, fontName="Helvetica-Bold",
                                  textColor=ACCENT)


def _table(data, widths, header=True, zebra=True):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    st = [("FONT", (0, 0), (-1, -1), "Helvetica", 7.6), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c3ced6")),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        st += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.8), ("BACKGROUND", (0, 0), (-1, 0), INK),
               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    if zebra:
        st.append(("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, colors.HexColor("#f2f5f7")]))
    t.setStyle(TableStyle(st))
    return t


def _png(fig, width_cm: float) -> RLImage:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    w, h = Image.open(buf).size
    buf.seek(0)
    return RLImage(buf, width=width_cm * cm, height=width_cm * cm * h / w)


def _thumb(data: bytes, max_px=900) -> io.BytesIO | None:
    try:
        im = Image.open(io.BytesIO(data))
        im = im.convert("RGB")
        im.thumbnail((max_px, max_px))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=72)
        out.seek(0)
        return out
    except Exception:  # noqa: BLE001 - formatos que no se pueden leer (p. ej. HEIC) quedan sin miniatura
        return None


def _rl_img(buf: io.BytesIO, width_cm: float) -> RLImage:
    w, h = Image.open(buf).size
    buf.seek(0)
    return RLImage(buf, width=width_cm * cm, height=width_cm * cm * h / w)


def _ring(geom: dict) -> list[list[tuple[float, float]]]:
    t = geom.get("type")
    if t == "Polygon":
        return [geom["coordinates"][0]]
    if t == "MultiPolygon":
        return [p[0] for p in geom["coordinates"]]
    if t == "LineString":
        return [geom["coordinates"]]
    if t == "Point":
        return [[geom["coordinates"]]]
    return []


def _decorate(ax, ext, lat):
    """Flecha de norte y barra de escala en metros."""
    w, e, s, n = ext
    width_m = (e - w) * 111320 * math.cos(math.radians(lat))
    units = [10, 20, 50, 100, 200, 250, 500, 1000, 2000, 5000]
    u = min(units, key=lambda x: abs(x - width_m * 0.22))
    du = u / (111320 * math.cos(math.radians(lat)))
    x0, y0 = w + (e - w) * 0.05, s + (n - s) * 0.06
    ax.plot([x0, x0 + du], [y0, y0], color="white", lw=4, solid_capstyle="butt")
    ax.plot([x0, x0 + du], [y0, y0], color="black", lw=2, solid_capstyle="butt")
    ax.text(x0 + du / 2, y0 + (n - s) * 0.03, f"{u // 1000} km" if u >= 1000 else f"{u} m", ha="center",
            fontsize=7, color="black", bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
    ax.annotate("N", xy=(e - (e - w) * 0.06, n - (n - s) * 0.08), xytext=(e - (e - w) * 0.06, n - (n - s) * 0.26),
                ha="center", fontsize=8, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1.5),
                bbox=dict(boxstyle="circle,pad=0.2", fc="white", ec="none", alpha=0.85))


def _map(area_geom: dict, img: bytes | None, bounds: list | None, lines=(), points=(), title=None, focus=None):
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    rings = _ring(area_geom)
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    if bounds:
        w, s, e, n = bounds
    else:
        w, e, s, n = min(xs), max(xs), min(ys), max(ys)
        pad = max(e - w, n - s) * 0.15 or 0.002
        w, e, s, n = w - pad, e + pad, s - pad, n + pad
    lat = (s + n) / 2
    if img is not None:
        try:
            ax.imshow(Image.open(io.BytesIO(img)).convert("RGB"), extent=[w, e, s, n], interpolation="bilinear")
        except Exception:  # noqa: BLE001
            pass
    for r in rings:
        if len(r) > 1:
            ax.plot([p[0] for p in r], [p[1] for p in r], color="#facc15", lw=1.6, label="área")
    for coords, color, label, style in lines:
        ax.plot([p[0] for p in coords], [p[1] for p in coords], color=color, lw=2, ls=style, label=label)
    for x, y in points:
        ax.plot(x, y, "o", ms=5, mfc="#f97316", mec="white", mew=1)
    if focus:
        ax.plot(focus[0], focus[1], "o", ms=16, mfc="none", mec="#ef4444", mew=2.2)
    ax.set_xlim(w, e)
    ax.set_ylim(s, n)
    ax.set_aspect(1 / math.cos(math.radians(lat)))
    ax.tick_params(labelsize=6)
    ax.ticklabel_format(useOffset=False)
    _decorate(ax, (w, e, s, n), lat)
    handles, labels = ax.get_legend_handles_labels()
    uniq = dict(zip(labels, handles))
    if uniq:
        ax.legend(uniq.values(), uniq.keys(), fontsize=6.5, loc="lower right", framealpha=0.85)
    if title:
        ax.set_title(title, fontsize=8.5)
    return fig


def render(db: Session, area: Area, doc: dict, ots_info: dict | None = None, slug: str | None = None) -> bytes:
    S = _S()
    P = lambda t, s=S.body: Paragraph(_esc(t), s)  # noqa: E731
    pres = json.loads(doc["presentacion"]) if isinstance(doc.get("presentacion"), str) else (doc.get("presentacion") or {})
    a, f, ch = doc["area"], doc["firma"], doc["cadena"]
    res = pres.get("resumen") or {}
    ident = pres.get("identificacion") or {}
    expo = pres.get("exposicion") or {}
    ctx = pres.get("contexto") or {}
    part = pres.get("participacion") or {}
    images = pres.get("imagenes") or {}
    coast = pres.get("linea_costa") or {}
    obs = doc["observaciones"]
    evs = {e.sha256: e for e in db.scalars(select(Evidence).where(Evidence.area_id == area.id)).all()}

    def file(sha):
        e = evs.get(sha)
        return storage.read(e.storage_path) if e else None

    def first_img(o):
        for e in o["evidencias"]:
            data = file(e["sha256"])
            if data:
                return data
        return None

    verify_url = (f"{settings.verifier_url}?expediente={slug}" if slug else settings.verifier_url)
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm, topMargin=1.5 * cm,
                            bottomMargin=1.6 * cm, title=f"Expediente {a['codigo']} · {a['nombre']}",
                            author="SAT-GRD", subject="Expediente verificable")
    W = A4[0] - 3.4 * cm

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(1.7 * cm, 1.0 * cm, f"SAT-GRD · Expediente {a['codigo']} · generado {doc['generado_en']} UTC")
        canvas.drawRightString(A4[0] - 1.7 * cm, 1.0 * cm, f"Página {canvas.getPageNumber()} · huella de la clave {f['huella']}")
        canvas.restoreState()

    st: list = []
    H = lambda n, t: st.append(Paragraph(f"{n}. {_esc(t)}", S.h1))  # noqa: E731

    # ------------------------------------------------------------------ portada y 1. resumen
    st.append(P("SAT-GRD · Sistema de monitoreo del territorio con datos verificables", S.small))
    st.append(Paragraph(_esc(f"Expediente del área «{a['nombre']}»"), S.title))
    st.append(P(f"Código {a['codigo']} · {ident.get('lugar') or 'lugar sin nombre registrado'} · generado el "
                f"{_day(doc['generado_en'])}", S.small))
    if a.get("simulada"):
        st.append(Spacer(1, 4))
        st.append(P("ATENCIÓN: esta área contiene DATOS SIMULADOS de ejemplo. No describe hechos reales.", S.warn))
    st.append(Spacer(1, 8))
    H(1, "Resumen para quien decide")
    main = res.get("principal")
    if main:
        if main["variable"] == "costa":
            big = f"{_num(main.get('veces'))} veces más que en {main['antes_periodo']}"
        elif main.get("cambio_pct") is not None:
            big = f"{main['cambio_pct']:+.1f} % frente a {main['antes_periodo']}".replace(".", ",")
        else:
            big = f"{_num(main['ahora'], 2)} {main['unidad']}"
        if main.get("dentro_de_lo_anterior"):
            big = f"Sin cambio notable frente a {main['antes_periodo']}"
        st.append(P(big, S.big))
        st.append(P(f"Indicador principal: {main['nombre']}.", S.small))
        st.append(Spacer(1, 4))
    st.append(P(res.get("texto") or "Sin datos suficientes para un resumen.", S.lead))
    pd_ = res.get("periodo_datos") or {}
    kv = [["Periodo con datos", f"{_day(pd_.get('desde'))} a {_day(pd_.get('hasta'))}"],
          ["Alertas abiertas", str(res.get("alertas_abiertas", 0))],
          ["Fotos de campo", f"{part.get('fotos', 0)} ({(part.get('por_relacion') or {}).get('habitante', 0)} de habitantes)"],
          ["Registros en la cadena", f"{ch['total']} · firmados con Ed25519"],
          ["Sello de tiempo", (ots_info or {}).get("estado", "incluido en el ZIP del expediente").replace("pendiente", "solicitado, pendiente de confirmación en Bitcoin")]]
    st.append(Spacer(1, 6))
    st.append(_table([[P(k, S.cell), P(v, S.cell)] for k, v in kv], [4.5 * cm, W - 4.5 * cm], header=False))
    st.append(P("Este resumen se calcula con los datos del propio expediente. «Antes» es lo medido en los primeros "
                "años con datos del mismo sitio; no quiere decir que entonces el lugar estuviera bien.", S.small))

    # Informe de cinco partes (reglas fijas sobre los datos; firmado con la presentación)
    inf = pres.get("informe")
    if inf:
        st.append(Spacer(1, 8))
        st.append(Paragraph(_esc(inf.get("titulo", "Informe del área")), S.h1))
        st.append(P(f"Urgencia general: {inf.get('urgencia')}. {inf.get('metodo', '')}", S.small))
        for sec in inf.get("secciones", []):
            st.append(Paragraph(_esc(sec["titulo"]), S.h2))
            if sec["id"] == "recomendaciones":
                rows = [["Acción", "Urgencia y plazo", "Responsable", "Por qué"]]
                for r in inf.get("recomendaciones", []):
                    rows.append([P(r["accion"], S.cell), P(f"{r['urgencia'].capitalize()}, {r['plazo']}", S.cell),
                                 P(r["responsable"], S.cell), P(r["porque"], S.cell)])
                st.append(_table(rows, [0.38 * W, 0.17 * W, 0.2 * W, 0.25 * W]))
                continue
            for p in sec["parrafos"]:
                ref = f" <font color='#6b7a86' size='6.5'>[{', '.join(p['indicadores'])}]</font>" if p.get("indicadores") else ""
                st.append(Paragraph(_esc(p["texto"]) + ref, S.body))
                st.append(Spacer(1, 2))
        st.append(P(inf.get("advertencia", ""), S.small))
    hum = pres.get("redaccion_humana")
    if hum:
        st.append(Paragraph("Nota de quien administra el área", S.h2))
        st.append(P(hum["texto"], S.body))
        st.append(P(f"Escrita por {hum.get('autor') or 'sin nombre'} el {_day(hum.get('fecha'))}. "
                    f"{hum.get('nota', '')}", S.small))

    # ------------------------------------------------------------------ 2. identificación
    H(2, "Identificación del área")
    rows = [["Nombre", a["nombre"]], ["Código", a["codigo"]], ["Lugar", ident.get("lugar") or "—"],
            ["Localización administrativa", ident.get("localizacion_administrativa") or "—"],
            ["Centro (lat, lon)", f"{ident.get('centro', {}).get('lat')}, {ident.get('centro', {}).get('lon')}"],
            ["Superficie", f"{_num(ident.get('superficie_ha'), 2)} ha" if ident.get("superficie_ha") else "—"],
            ["Geometría", f"{ident.get('tipo_geometria')} · {a.get('crs', 'EPSG:4326')}"],
            ["Categoría", ident.get("categoria") or "—"], ["Qué se observa", ident.get("tipo_observacion") or "—"],
            ["Finalidad", ident.get("finalidad") or "—"], ["Creada", _day(ident.get("creada"))],
            ["Identificador", a["id"]]]
    st.append(_table([[P(k, S.cell), P(v, S.cell)] for k, v in rows], [4.5 * cm, W - 4.5 * cm], header=False))
    sat = [o for o in obs if o["origen"] in ("sentinel2", "sentinel1") and o["observacion_id"] in images
           and not o["reemplazada"]]
    sat.sort(key=lambda o: o["fecha_captura"])
    last_sat = sat[-1] if sat else None
    pts = [o["ubicacion"]["coordinates"] for o in obs if o["origen"] == "captura_campo" and o.get("ubicacion")
           and o["ubicacion"].get("type") == "Point"]
    fig = _map(a["geometria"], first_img(last_sat) if last_sat else None,
               images.get(last_sat["observacion_id"]) if last_sat else None, points=pts,
               title=("Contorno del área sobre la imagen satelital del " + _day(last_sat["fecha_captura"])) if last_sat
               else "Contorno del área (sin imagen satelital guardada)")
    st.append(Spacer(1, 6))
    st.append(_png(fig, 15.5))
    st.append(P("Amarillo: contorno del área. Puntos naranjas: dónde se tomaron las fotos de campo. Coordenadas en grados "
                "WGS 84.", S.small))

    # ------------------------------------------------------------------ 3. cronología
    H(3, "Cronología de los hechos")
    events = []
    for o in obs:
        if o["reemplazada"]:
            continue
        if o["origen"] == "captura_campo":
            events.append((o["fecha_captura"], "Foto de campo",
                           (o.get("notas") or "sin nota") + (f" · {REL.get(o.get('relacion_autor'), 'relación no declarada')}")))
        elif o["valor"] is not None:
            events.append((o["fecha_captura"], ORIGIN.get(o["origen"], o["origen"]),
                           f"{o['variable']} = {_num(o['valor'], 2)} {o['unidad'] or ''}".strip()))
    for al in pres.get("alertas") or []:
        events.append((al["creada"], f"Alerta {al['nivel']}", f"{al['codigo']} · {al['titulo']} ({al['estado']})"))
    events.sort(key=lambda x: x[0])
    # Las mediciones satelitales del mismo día van juntas para que la tabla se pueda leer.
    grouped: list = []
    for t, k, d in events:
        if grouped and grouped[-1][0][:10] == t[:10] and grouped[-1][1] == k and k != "Foto de campo":
            grouped[-1][2] += f"; {d}"
        else:
            grouped.append([t, k, d])
    if grouped:
        rows = [["Fecha", "Tipo", "Qué se registró"]] + [[P(_day(t), S.cell), P(k, S.cell), P(d[:400], S.cell)]
                                                          for t, k, d in grouped[:400]]
        st.append(_table(rows, [2.6 * cm, 3.4 * cm, W - 6 * cm]))
        if len(grouped) > 400:
            st.append(P(f"Se muestran 400 de {len(grouped)} hechos; la lista completa está en datos/observaciones.csv.", S.small))
    else:
        st.append(P("Sin hechos registrados todavía."))

    # ------------------------------------------------------------------ 4. evidencia satelital
    H(4, "Evidencia satelital: antes y ahora")
    if len(sat) >= 2:
        first, last = sat[0], sat[-1]
        cl = {o["observacion_id"]: o for o in obs if o["variable"] == "linea_costa" and o.get("ubicacion")}
        lines_first = [(cl[first["observacion_id"]]["ubicacion"]["coordinates"], "#22d3ee", "orilla de entonces", "-")] \
            if first["observacion_id"] in cl else []
        lines_last = [(cl[last["observacion_id"]]["ubicacion"]["coordinates"], "#22d3ee", "orilla de ahora", "-")] \
            if last["observacion_id"] in cl else []
        if lines_first and lines_last:
            lines_last.append((lines_first[0][0], "white", "orilla de entonces", "--"))
        focus = None
        ser = coast.get("series") or []
        if ser and ser[-1].get("punto_max"):
            focus = ser[-1]["punto_max"]
        f1 = _png(_map(a["geometria"], first_img(first), images.get(first["observacion_id"]), lines=lines_first,
                       title=f"Antes · {_day(first['fecha_captura'])}"), W / cm / 2 - 0.2)
        f2 = _png(_map(a["geometria"], first_img(last), images.get(last["observacion_id"]), lines=lines_last,
                       focus=focus, title=f"Ahora · {_day(last['fecha_captura'])}"), W / cm / 2 - 0.2)
        st.append(Table([[f1, f2]], colWidths=[W / 2, W / 2]))
        cap = (f"Imágenes {ORIGIN.get(first['origen'])} del {_day(first['fecha_captura'])} "
               f"(nubosidad {_num(first.get('nubosidad_pct'))} %) y del {_day(last['fecha_captura'])} "
               f"(nubosidad {_num(last.get('nubosidad_pct'))} %). ")
        if focus:
            cap += "El círculo rojo marca la zona donde la orilla más avanzó."
        st.append(P(cap, S.small))
        st.append(P(f"Hay {len(sat)} imágenes satelitales firmadas en este expediente, una por mes con dato utilizable. "
                    "Cada una conserva el identificador de la escena original y su recorte en color verdadero.", S.body))
    elif sat:
        st.append(_png(_map(a["geometria"], first_img(sat[0]), images.get(sat[0]["observacion_id"]),
                            title=_day(sat[0]["fecha_captura"])), 12))
        st.append(P("Solo hay una imagen satelital: todavía no se puede comparar el antes y el ahora.", S.small))
    else:
        st.append(P("El área no tiene imágenes satelitales guardadas. Se pueden pedir con «Análisis del pasado» en OBSERVAR."))

    # ------------------------------------------------------------------ 5. evidencia de campo
    H(5, "Evidencia de campo")
    field = [o for o in obs if o["origen"] == "captura_campo" and not o["reemplazada"]]
    if not field:
        st.append(P("Todavía no hay fotos tomadas en el sitio."))
    for o in field:
        img = None
        for e in o["evidencias"]:
            data = file(e["sha256"])
            if data and (t := _thumb(data)):
                img = _rl_img(t, 6.2)
                break
        loc = "—"
        g = o.get("ubicacion")
        if g and g.get("type") == "Point":
            loc = f"{g['coordinates'][1]:.6f}, {g['coordinates'][0]:.6f}" + (
                f" (±{o['gps_precision_m']:.0f} m)" if o.get("gps_precision_m") else "")
        hashes = "<br/>".join(f"{e['sha256']}" + ("" if e["hash_coincide"] in (None, True) else " · NO COINCIDE")
                              for e in o["evidencias"]) or "sin archivo"
        meta = [
            f"<b>Tomada (declarada por el teléfono):</b> {_esc(o['fecha_captura'])}",
            f"<b>Recibida por el servidor:</b> {_esc(o['fecha_recepcion'] or '—')}",
            f"<b>Ubicación declarada:</b> {_esc(loc)}",
            f"<b>Quién la tomó:</b> una persona que se declara {_esc(REL.get(o.get('relacion_autor'), 'sin declarar si es habitante o visitante'))}",
            f"<b>Método:</b> {_esc(o.get('metodo') or '—')}",
            f"<b>Nota:</b> {_esc(o.get('notas') or '—')}",
            f"<b>Marcas de integridad:</b> {_esc(', '.join(o['marcas_integridad']) or 'ninguna')}",
            f"<b>SHA-256:</b> <font face='Courier' size='6.5'>{hashes}</font>",
        ]
        cellp = Paragraph("<br/>".join(meta), S.cell)
        st.append(KeepTogether([Table([[img or P("Sin miniatura", S.small), cellp]], colWidths=[6.6 * cm, W - 6.6 * cm],
                                      style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                                        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#c3ced6")),
                                                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])), Spacer(1, 4)]))

    # ------------------------------------------------------------------ 6. mediciones e indicadores
    H(6, "Mediciones e indicadores")
    comps = res.get("comparaciones") or []
    if comps:
        rows = [["Indicador", "Antes (periodo)", "Antes: rango", "Ahora", "Fecha", "Cambio"]]
        for c in comps:
            u = f" {c['unidad']}" if c["unidad"] else ""
            if c["variable"] == "costa":
                chg = f"{_num(c.get('veces'))} veces el vaivén de antes"
            elif c.get("cambio_pct") is not None:
                chg = f"{c['cambio_pct']:+.1f} %".replace(".", ",")
            else:
                chg = "—"
            if c.get("dentro_de_lo_anterior"):
                chg += " · dentro del rango de antes"
            rows.append([P(c["nombre"], S.cell), c["antes_periodo"], f"{_num(c['antes_min'], 2)} a {_num(c['antes_max'], 2)}{u}",
                         f"{_num(c['ahora'], 2)}{u}", _day(c["ahora_fecha"]), P(chg, S.cell)])
        st.append(_table(rows, [4 * cm, 2.4 * cm, 3.3 * cm, 2.3 * cm, 2.2 * cm, W - 14.2 * cm]))
    main_var = (main or {}).get("variable")
    if main_var:
        if main_var == "costa":
            pts_ = [(s["fecha"], s["cambio_medio_m"]) for s in coast.get("series", []) if s.get("cambio_medio_m") is not None]
        else:
            pts_ = [(o["fecha_captura"], o["valor"]) for o in obs if o["variable"] == main_var and o["valor"] is not None
                    and not o["reemplazada"]]
        pts_.sort()
        prof = evolution.profiles_by_year(coast) if main_var == "costa" else None
        if prof and len(prof["years"]) >= 2:
            # Evolución de la orilla año por año: la misma gráfica de OBSERVAR y VERIFICAR.
            st.append(Paragraph("Evolución de la orilla, año por año", S.h2))
            # Escala real, como en un plano: un metro hacia el mar mide lo mismo que un metro a lo largo de la costa.
            x1 = prof["x"][-1] + prof["spacing"] / 2
            fr = evolution.plot_frame([v for yr in prof["years"] for v in yr["y"] if v is not None], x1, 1, 920)
            fig, ax = plt.subplots(figsize=(7.4, 1.6 + 6.4 * fr["h"] / 920))
            last_y = prof["years"][-1]["year"]
            for i, yr in enumerate(prof["years"]):
                xs_ = [x for x, v in zip(prof["x"], yr["y"]) if v is not None]
                ys_ = [v if v is not None else float("nan") for v in yr["y"]]
                ax.plot(prof["x"], ys_, color="#111111" if yr["year"] == last_y else evolution.year_color(i, len(prof["years"])),
                        lw=2.2 if yr["year"] == last_y else 1.2, label=f"{yr['year']} ({yr['n']})")
            ax.axhline(0, color="#64748b", lw=1, ls="--")
            ax.set_xlim(0, x1)
            ax.set_ylim(fr["lo"], fr["hi"])
            ax.set_aspect("equal", adjustable="box")
            clipped = fr["clipped"]
            ax.set_xlabel("Distancia a lo largo de la costa (m) · escala vertical igual a la horizontal (1:1)", fontsize=7)
            ax.set_ylabel("m · arriba = hacia el mar" if prof["signed"] else "distancia (m)", fontsize=7)
            ax.tick_params(labelsize=6.5)
            ax.grid(alpha=0.25)
            ax.legend(fontsize=6, ncol=min(len(prof["years"]), 9), loc="lower center", bbox_to_anchor=(0.5, 1.02), frameon=False)
            st.append(_png(fig, 16.5))
            st.append(P(f"Cada curva es la posición de la orilla en ese año respecto de la línea del {_day(prof['base'])}, "
                        f"medida en {len(prof['x'])} perfiles cada {_num(prof['spacing'], 0)} m (mediana de las imágenes "
                        "del año; entre paréntesis, cuántas imágenes). Arriba es hacia el mar: una curva por debajo de la "
                        "anterior quiere decir que la orilla entró en tierra. Diferencias menores de 10 a 15 m pueden "
                        "deberse a la marea o al oleaje."
                        " La gráfica está a escala real: la distancia vertical y la horizontal se dibujan igual, como en un plano."
                        + (" Algunos perfiles se salen del marco (suele pasar junto a la boca de un río o una obra)."
                           if clipped else ""), S.small))
        if len(pts_) >= 3:
            fig, ax = plt.subplots(figsize=(7.2, 2.6))
            xs = [datetime.fromisoformat(t.replace("Z", "")) for t, _ in pts_]
            ys = [v for _, v in pts_]
            flip = main_var == "costa"  # como en la gráfica de arriba: arriba es hacia el mar
            if flip:
                ys = [-v for v in ys]
            ax.plot(xs, ys, color="#94a3b8", lw=0.8, marker="o", ms=2.2, alpha=0.8, label="cada imagen")
            yy = evolution.yearly(list(zip(xs, ys)))
            if len(yy) >= 2:
                mids = [datetime(y["year"], 7, 1) for y in yy]
                ax.vlines(mids, [y["lo"] for y in yy], [y["hi"] for y in yy], color="#0e7490", lw=5, alpha=0.2)
                ax.plot(mids, [y["med"] for y in yy], color="#0e7490", lw=2, marker="o", ms=4, label="mediana del año")
            band = (-main["antes_max"], -main["antes_min"]) if flip else (main["antes_min"], main["antes_max"])
            ax.axhspan(*band, color="#94a3b8", alpha=0.25, label=f"rango de antes ({main['antes_periodo']})")
            ax.set_ylabel("posición media de la orilla (m) · arriba = hacia el mar" if flip else
                          f"{main['nombre']} ({main['unidad']})" if main["unidad"] else main["nombre"], fontsize=7)
            ax.tick_params(labelsize=6.5)
            ax.grid(alpha=0.25)
            ax.legend(fontsize=6.5, loc="best")
            st.append(Spacer(1, 6))
            st.append(_png(fig, 16.5))
    results = latest_results(db, area.id)
    if results:
        cat = catalog_index()
        st.append(Paragraph("Indicadores calculados", S.h2))
        rows = [["Indicador", "Estado", "Valor", "Incertidumbre", "Naturaleza", "Método"]]
        for r in results:
            rows.append([P(cat.get(r.indicator_code, {}).get("name", r.indicator_code), S.cell),
                         P(r.status.replace("_", " "), S.cell), P(f"{_num(r.value, 3)} {r.unit or ''}".strip(), S.cell),
                         _num(r.uncertainty, 3), P((r.nature or "").replace("_", " "), S.cell),
                         P((r.method_version or "").replace("_", " "), S.mono)])
        st.append(_table(rows, [4.8 * cm, 2.5 * cm, 2.6 * cm, 1.9 * cm, 2.5 * cm, W - 14.3 * cm]))
        st.append(P("Cada valor está en datos/indicadores.csv con los identificadores de las observaciones de las que sale.", S.small))
    if not comps and not results:
        st.append(P("Todavía no hay mediciones suficientes."))

    # ------------------------------------------------------------------ 7. alertas
    H(7, "Alertas")
    al = pres.get("alertas") or []
    if al:
        rows = [["Código", "Nivel", "Estado", "Creada", "Qué la activó"]]
        for x in al:
            why = x.get("descripcion") or x["titulo"]
            if x.get("valor") is not None and x.get("umbral") is not None:
                why += f" · valor {_num(x['valor'], 2)} {x.get('unidad') or ''} frente al umbral {_num(x['umbral'], 2)}"
            rows.append([x["codigo"], x["nivel"], x["estado"], _day(x["creada"]), P(why[:500], S.cell)])
        st.append(_table(rows, [2.6 * cm, 1.8 * cm, 2.1 * cm, 2.3 * cm, W - 8.8 * cm]))
    else:
        st.append(P("No se han generado alertas en esta área."))

    # ------------------------------------------------------------------ 8. exposición
    H(8, "Exposición: qué hay en riesgo")
    if expo.get("estado") == "ok":
        e, v, sv = expo["edificaciones"], expo["vias_m"], expo["servicios"]
        names = {"educacion": "Educación", "salud": "Salud", "culto_y_comunidad": "Culto y comunidad", "emergencias": "Emergencias"}
        rows = [["Elemento", "Dentro del área", f"A menos de {expo['radio_m']} m"],
                ["Edificaciones", _num(e["dentro"], 0), _num(e["a_200_m"], 0)],
                ["Vías (metros)", _num(v["dentro"], 0), _num(v["a_200_m"], 0)]]
        for k, lab in names.items():
            d, n = sv[k]["dentro"], sv[k]["a_200_m"]
            rows.append([lab, P(f"{len(d)}" + (f": {', '.join(d[:6])}" if d else ""), S.cell),
                         P(f"{len(n)}" + (f": {', '.join(n[:6])}" if n else ""), S.cell)])
        st.append(_table(rows, [4 * cm, (W - 4 * cm) / 2, (W - 4 * cm) / 2]))
        st.append(P(f"{expo['fuente']}, consultado el {_day(expo.get('consultado_en'))}. {expo['licencia']}. {expo['limitaciones']}", S.small))
    else:
        st.append(P("No se pudo consultar OpenStreetMap al emitir este expediente. " + (expo.get("detalle") or ""), S.body))

    # ------------------------------------------------------------------ 9. contexto
    H(9, "Contexto: lluvia y relieve")
    rain = ctx.get("lluvia") or {}
    if rain.get("por_anio_mm"):
        yrs = rain["por_anio_mm"]
        fig, ax = plt.subplots(figsize=(7.2, 2.2))
        ax.bar(list(yrs.keys()), list(yrs.values()), color="#38bdf8")
        ax.set_ylabel("lluvia (mm/año)", fontsize=7)
        ax.tick_params(labelsize=6.5)
        ax.grid(axis="y", alpha=0.25)
        st.append(_png(fig, 16))
        lines = []
        if rain.get("max_diaria"):
            lines.append(f"día más lluvioso: {_num(rain['max_diaria']['mm'])} mm el {_day(rain['max_diaria']['fecha'])}")
        if rain.get("max_3_dias"):
            lines.append(f"tres días más lluviosos: {_num(rain['max_3_dias']['mm'])} mm desde el {_day(rain['max_3_dias']['desde'])}")
        st.append(P("Lluvia anual en el punto central del área. " + ("; ".join(lines) + "." if lines else ""), S.body))
        st.append(P(f"{rain.get('fuente')}. {rain.get('atribucion') or ''} {rain.get('limitaciones') or ''} "
                    "El año en curso está incompleto.", S.small))
    else:
        st.append(P("Lluvia: " + (rain.get("detalle") or "sin datos al emitir el expediente.")))
    rel = ctx.get("relieve") or {}
    if rel.get("estadisticas"):
        e = rel["estadisticas"]
        st.append(P(f"Relieve: elevación entre {_num(e['min_m'])} y {_num(e['max_m'])} m (media {_num(e['media_m'])} m), "
                    f"desnivel {_num(e['desnivel_m'])} m"
                    + (f", pendiente media del perfil {_num(e['pendiente_media_perfil_pct'])} %" if e.get("pendiente_media_perfil_pct") is not None else "")
                    + "."))
        st.append(P(f"{rel.get('fuente')}. {rel.get('limitaciones') or ''}", S.small))
    else:
        st.append(P("Relieve: " + (rel.get("detalle") or "sin datos al emitir el expediente.")))

    # ------------------------------------------------------------------ 10. participación
    H(10, "Participación de la comunidad")
    r = part.get("por_relacion") or {}
    st.append(_table([["Fotos de campo", "De habitantes del lugar", "De visitantes", "Sin declarar", "Personas distintas"],
                      [str(part.get("fotos", 0)), str(r.get("habitante", 0)), str(r.get("visitante", 0)),
                       str(r.get("no_declarada", 0)), str(part.get("personas_distintas", 0))]],
                     [W / 5] * 5))
    st.append(P("El expediente no lleva nombres ni datos de contacto de quienes tomaron las fotos; solo si cada una la "
                "tomó un habitante o un visitante del lugar, según lo declaró la persona.", S.small))

    # ------------------------------------------------------------------ 11. fuentes
    H(11, "Fuentes, métodos y licencias")
    src = pres.get("fuentes") or []
    if src:
        rows = [["Origen", "Registros", "Fuente y atribución", "Licencia"]]
        for s_ in src:
            rows.append([ORIGIN.get(s_["origen"], s_["origen"]), str(s_["registros"]),
                         P((s_.get("fuente") or "") + (" · " if s_.get("fuente") and s_.get("atribucion") else "") + (s_.get("atribucion") or ""), S.cell),
                         P(s_.get("licencia") or "—", S.cell)])
        st.append(_table(rows, [3.3 * cm, 1.8 * cm, W - 9.1 * cm, 4 * cm]))
    methods = sorted({o.get("metodo") for o in obs if o.get("metodo") and o["origen"] != "captura_campo"})
    if methods:
        st.append(Paragraph("Métodos usados", S.h2))
        for m in methods[:25]:
            st.append(P(f"• {m}", S.small))
    prog = pres.get("programa") or {}
    st.append(P(f"Programa: {prog.get('nombre')} {prog.get('version')}" + (f", commit {prog['commit'][:12]}" if prog.get("commit") else "")
                + f" · código abierto ({prog.get('licencia')}): {prog.get('codigo')}", S.small))
    st.append(P(f"Datos y formato del expediente: {doc.get('licencia', 'CC BY 4.0')}.", S.small))

    # ------------------------------------------------------------------ 12. limitaciones
    H(12, "Limitaciones: lo que este expediente no prueba")
    for lim in doc["limites"]:
        st.append(P(f"• {lim}"))
    for s_ in src:
        if s_.get("limitaciones"):
            st.append(P(f"• {ORIGIN.get(s_['origen'], s_['origen'])}: {s_['limitaciones']}"))
    st.append(P("• Los resultados de los algoritmos no reemplazan una inspección profesional en el terreno."))

    # ------------------------------------------------------------------ 13. cadena de custodia
    H(13, "Cadena de custodia")
    types = Counter(e["tipo"] for e in ch["entradas"])
    st.append(P(f"El expediente tiene {ch['total']} registros encadenados: cada uno incluye el SHA-256 del anterior, de modo "
                "que cambiar, borrar o reordenar cualquiera rompe la cadena desde ese punto. Por tipo: "
                + ", ".join(f"{TYPE.get(k, k)} {n}" for k, n in types.most_common()) + "."))
    st.append(P(f"Primer enlace: {ch['genesis']}", S.mono))
    st.append(P(f"Cabeza de la cadena: {ch['cabeza']}", S.mono))
    rows = [["#", "Tipo", "Fecha", "Hash"]]
    for e in ch["entradas"][:300]:
        try:
            c = json.loads(e["contenido"])
            when = (c.get("fecha_recepcion") or c.get("fecha_captura") or (c.get("evidencia") or {}).get("fecha_recepcion")
                    or "")
        except ValueError:
            when = ""
        rows.append([str(e["secuencia"]), TYPE.get(e["tipo"], e["tipo"]), _day(when) if when else "—",
                     P(e["hash"], S.mono)])
    st.append(_table(rows, [1 * cm, 4 * cm, 2.6 * cm, W - 7.6 * cm]))
    if ch["total"] > 300:
        st.append(P(f"Se muestran 300 de {ch['total']} registros; todos están en expediente.json.", S.small))

    # ------------------------------------------------------------------ 14. cómo verificarlo
    H(14, "Cómo comprobar este expediente")
    qr = QrCodeWidget(verify_url)
    b = qr.getBounds()
    size = 3.6 * cm
    dr = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    dr.add(qr)
    steps = Paragraph(
        "<b>1.</b> Abra VERIFICAR con el código QR o en " + _esc(verify_url) + ". "
        + ("El expediente publicado se abre y se comprueba solo. " if slug else "Cargue el ZIP completo del expediente. ")
        + "<br/><b>2.</b> VERIFICAR recalcula en su propio navegador el SHA-256 de cada foto, revisa que la cadena no "
          "tenga cortes y comprueba la firma Ed25519. No envía archivos a ningún servidor."
          "<br/><b>3.</b> Compare la huella de la clave con la que la organización publica por otro medio: "
        + f"<b>{_esc(f['huella'])}</b>."
          "<br/><b>4.</b> Para comprobarlo sin SAT-GRD: el formato está documentado y el código del verificador es "
          "abierto; cualquier programa que calcule SHA-256 y verifique Ed25519 obtiene el mismo resultado.",
        S.body)
    st.append(Table([[dr, steps]], colWidths=[4.2 * cm, W - 4.2 * cm],
                    style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])))
    st.append(Paragraph("Firma", S.h2))
    st.append(P("Mensaje firmado:", S.small))
    st.append(P(f["mensaje"], S.mono))
    st.append(P(f"Clave pública Ed25519 (base64): {f['clave_publica']}", S.mono))
    st.append(P(f"Firma (base64): {f['firma']}", S.mono))

    # ------------------------------------------------------------------ 15. sello de tiempo
    H(15, "Sello de tiempo independiente")
    oi = ots_info or {}
    if oi.get("estado") == "pendiente":
        st.append(P("El SHA-256 de expediente.json se envió a calendarios públicos de OpenTimestamps el "
                    f"{_day(oi.get('solicitado_en'))}. En unas horas queda anclado en un bloque de Bitcoin; desde entonces "
                    "nadie, tampoco quien administra SAT-GRD, puede presentar este expediente como si se hubiera hecho "
                    "en otra fecha."))
        st.append(P(f"SHA-256 sellado: {oi.get('sha256')}", S.mono))
        st.append(P("Calendarios: " + ", ".join(oi.get("calendarios") or []), S.small))
        st.append(P("Para comprobarlo: cargue expediente.json y expediente.json.ots (están en el ZIP) en "
                    "https://opentimestamps.org.", S.body))
    elif oi.get("estado") == "no_disponible":
        st.append(P("No se pudo obtener el sello al emitir este expediente: " + (oi.get("detalle") or ""), S.body))
    else:
        st.append(P("El sello de tiempo va en el ZIP del expediente (expediente.json.ots), porque sella el archivo "
                    "expediente.json exacto que lo acompaña. Este PDF suelto no lo incluye.", S.body))

    seals = doc.get("sellos_cadena") or []
    st.append(Paragraph("Sellos de la cadena de registros", S.h2))
    if seals:
        conf = [x for x in seals if x["estado"] == "confirmado"]
        total = len(doc["cadena"]["entradas"])
        if conf:
            last = conf[-1]
            when = f" (bloque {last['bloque_bitcoin']}" + (f", {_day(last['fecha_bloque_segun_servidor'])}" if last.get("fecha_bloque_segun_servidor") else "") + ")" if last.get("bloque_bitcoin") else ""
            st.append(P(f"Los registros 1 a {last['secuencia']} de {total} están sellados y confirmados en Bitcoin{when}. "
                        "Desde esa fecha nadie, tampoco quien administra SAT-GRD, puede rehacerlos sin que se note."))
        else:
            st.append(P(f"Hay {len(seals)} sello(s) de la cadena enviados a OpenTimestamps; la confirmación en Bitcoin "
                        "estaba pendiente al emitir este expediente."))
        if seals[-1]["secuencia"] < total:
            st.append(P(f"Los registros {seals[-1]['secuencia'] + 1} a {total} son posteriores al último sello: quedan "
                        "protegidos por la firma y el sello del expediente.", S.small))
        st.append(_table([["Hasta el registro", "Solicitado", "Estado", "Bloque"]] + [
            [str(x["secuencia"]), _day(x["solicitado_en"]), "confirmado" if x["estado"] == "confirmado" else "pendiente",
             str(x["bloque_bitcoin"] or "—")] for x in seals], [3.2 * cm, 4 * cm, 3.5 * cm, W - 10.7 * cm]))
        st.append(P("Cada sello está en el ZIP como sellos/cadena-NNNNNN.txt y su .ots; se comprueban en "
                    "https://opentimestamps.org.", S.small))
    else:
        st.append(P("La cadena de esta área todavía no tiene sellos propios. Se sellan solos una vez al día cuando "
                    "hay registros nuevos.", S.body))

    # ------------------------------------------------------------------ 16. lo que se solicita
    H(16, "Lo que se solicita")
    if pres.get("solicitud"):
        for par in pres["solicitud"].split("\n"):
            if par.strip():
                st.append(P(par.strip(), S.lead))
        st.append(P("Texto escrito por quien observa el área en SAT-GRD y firmado con el resto del expediente.", S.small))
    else:
        st.append(P("No se registró una solicitud para esta área.", S.body))

    # ------------------------------------------------------------------ 17. anexos
    H(17, "Anexos de datos")
    rows = [["Archivo (en el ZIP)", "Contenido"],
            ["expediente.json", "El expediente completo y firmado: cadena de registros, presentación, firma y límites."],
            ["expediente.json.ots", "Sello de tiempo OpenTimestamps de expediente.json."],
            ["expediente.pdf", "Este documento."],
            ["datos/observaciones.csv", "Todas las observaciones con valor, fecha, origen, método y versión."],
            ["datos/indicadores.csv", "Indicadores calculados con las observaciones de las que salen."],
            ["datos/alertas.csv", "Alertas con su valor, umbral y estado."],
            ["datos/area.geojson", "Contorno del área y geometrías de las observaciones (WGS 84)."],
            ["evidencias/", f"Las {len(evs)} fotos e imágenes originales, con su SHA-256 al inicio del nombre."],
            ["sellos/", "Sellos OpenTimestamps de la cabeza de la cadena (texto sellado y su .ots)."]]
    if pres.get("timelapse"):
        t = pres["timelapse"]
        rows.append([t["archivo"], f"Timelapse de {len(t['cuadros'])} imágenes de satélite registradas "
                                    f"({_day(t['cuadros'][0]['fecha'])} a {_day(t['cuadros'][-1]['fecha'])}). "
                                    f"SHA-256 {t['sha256'][:16]}…"])
    st.append(_table([rows[0]] + [[P(x, S.cell), P(y, S.cell)] for x, y in rows[1:]], [5 * cm, W - 5 * cm]))
    st.append(Spacer(1, 8))
    st.append(P(f"Expediente emitido por {doc['instancia']['nombre']} ({doc['instancia']['url']}) el "
                f"{doc['generado_en']} UTC, formato {doc['formato']} {doc['version_formato']}.", S.small))
    pdf.build(st, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
