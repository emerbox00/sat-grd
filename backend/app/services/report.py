"""Informe técnico PDF de un área (reportlab)."""
from __future__ import annotations

import io
from collections import defaultdict

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .. import geo
from ..models import utcnow
from .indicators import ENGINE_VERSION

STATUS_LABEL = {"ok": "calculado", "datos_insuficientes": "datos insuficientes", "requiere_validacion": "requiere validación"}


def _fmt(v, nd=4):
    if v is None:
        return "—"
    return f"{v:.{nd}g}" if isinstance(v, float) else str(v)


def _table(data, widths=None):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8), ("FONT", (0, 1), (-1, -1), "Helvetica", 7.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a4d")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b8c4cc")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f7")]),
    ]))
    return t


def _chart(variable: str, pts: list[tuple[float, float]], unit: str) -> Drawing:
    d = Drawing(16 * cm, 5 * cm)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 40, 25, 16 * cm - 60, 5 * cm - 45
    lp.data = [pts]
    lp.lines[0].strokeColor = colors.HexColor("#1f6f8b")
    lp.lines[0].symbol = None
    lp.xValueAxis.labelTextFormat = lambda v: f"{v:.0f}"
    lp.xValueAxis.labels.fontSize = lp.yValueAxis.labels.fontSize = 6
    d.add(lp)
    d.add(String(40, 5 * cm - 12, f"{variable} ({unit}) — eje X: días desde la primera observación", fontSize=7))
    return d


def build_pdf(area, observations, results, alerts, plans, catalog, user_name) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.6 * cm, title=f"TERRASCOPE — {area.name}")
    ss = getSampleStyleSheet()
    h1, h2 = ss["Heading1"], ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=8.5, leading=11)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=colors.HexColor("#4a5a64"))
    P = lambda t, s=body: Paragraph(str(t).replace("&", "&amp;").replace("<", "&lt;"), s)  # noqa: E731
    story = []
    now = utcnow()
    story.append(P(f"TERRASCOPE · Informe técnico de área", small))
    story.append(Paragraph(area.name.replace("&", "&amp;"), h1))
    if area.is_simulated:
        story.append(P("ATENCIÓN: esta área contiene DATOS SIMULADOS de demostración. No usar para decisiones.",
                       ParagraphStyle("w", parent=body, textColor=colors.HexColor("#b42318"), fontName="Helvetica-Bold")))
    current = [o for o in observations if not o.superseded]
    dates = [o.acquisition_date for o in current]
    m = geo.geodesic_metrics(geo.parse_geometry(area.geometry))
    story.append(Paragraph("1. Identificación del área", h2))
    story.append(_table([
        ["Campo", "Valor"], ["Código / id", f"{area.code} / {area.id}"], ["Dominio", area.domain],
        ["Geometría", f"{area.geometry_type} · {area.crs} · CRS métrico {area.metric_crs}"],
        ["Superficie / longitud", f"{m['area_m2'] / 1e4:.4f} ha · perímetro {m['perimeter_m']:.1f} m · longitud {m['length_m']:.1f} m (geodésico)"],
        ["Localización", f"{area.country} {area.admin_location}".strip() or "—"],
        ["Responsable", area.responsible or "—"], ["Finalidad", area.purpose or "—"],
    ], [4 * cm, 13 * cm]))
    story.append(Paragraph("2. Periodo analizado", h2))
    story.append(P(f"De {min(dates).date() if dates else '—'} a {max(dates).date() if dates else '—'} "
                   f"(fechas de adquisición; {len(current)} observaciones vigentes, "
                   f"{len(observations) - len(current)} versiones reemplazadas conservadas)."))
    story.append(Paragraph("3. Fuentes consultadas", h2))
    srcs = sorted({o.source.name for o in current if o.source})
    story.append(P(", ".join(srcs) or "Ninguna"))
    story.append(Paragraph("4. Indicadores calculados", h2))
    rows = [["Indicador", "Estado", "Valor", "Incert.", "Ref.", "Naturaleza", "Método"]]
    for r in results:
        rows.append([P(catalog.get(r.indicator_code, {}).get("name", r.indicator_code), small),
                     P(STATUS_LABEL.get(r.status, r.status), small), P(f"{_fmt(r.value)} {r.unit}", small),
                     _fmt(r.uncertainty), _fmt(r.reference_value),
                     P("—" if r.status == "datos_insuficientes" else r.nature.replace("_", " "), small),
                     P(r.method_version.replace("@", " @"), small)])
    story.append(_table(rows, [4.3 * cm, 2.2 * cm, 2.3 * cm, 1.4 * cm, 1.3 * cm, 2.4 * cm, 3.1 * cm]))
    story.append(P(f"Motor de indicadores v{ENGINE_VERSION}. Cada valor se rastrea hasta sus observaciones de origen "
                   "en la exportación CSV de indicadores.", small))
    story.append(KeepTogether([Paragraph("5–7. Cambios detectados, evidencia y comparación temporal", h2),
                               P("Series numéricas vigentes por variable (fechas de adquisición).", small)]))
    series = defaultdict(list)
    for o in current:
        if o.value is not None:
            series[(o.variable, o.unit)].append(o)
    for (var, unit), s in series.items():
        if len(s) >= 2:
            t0 = s[0].acquisition_date
            pts = [((o.acquisition_date - t0).days, o.value) for o in s]
            story.append(KeepTogether([_chart(var, pts, unit),
                                       P(f"{var}: {len(s)} valores; primero {s[0].value:g} ({s[0].acquisition_date.date()}), "
                                         f"último {s[-1].value:g} ({s[-1].acquisition_date.date()}).", small)]))
    if not any(len(s) >= 2 for s in series.values()):
        story.append(P("No hay series numéricas con al menos dos fechas."))
    story.append(Paragraph("8. Alertas", h2))
    if alerts:
        story.append(_table([["Código", "Nivel", "Estado", "Descripción"]] +
                            [[a.code, a.level, a.status, P(a.description, small)] for a in alerts],
                            [2.4 * cm, 2 * cm, 2.4 * cm, 10.2 * cm]))
    else:
        story.append(P("Sin alertas registradas."))
    story.append(Paragraph("9. Incertidumbres y limitaciones", h2))
    lims = sorted({catalog[r.indicator_code]["limitations"] for r in results if r.indicator_code in catalog})
    for lim in lims:
        story.append(P(f"• {lim}"))
    story.append(P("• Los resultados algorítmicos no sustituyen una inspección profesional. Las predicciones y "
                   "estimaciones deben validarse por especialistas."))
    story.append(Paragraph("10–11. Recomendaciones y plan de acción", h2))
    if plans:
        for p in plans:
            cost = f"{p.estimated_cost:g} {p.cost_currency} ({p.cost_origin})" if p.estimated_cost is not None else "sin dato"
            story.append(P(f"{p.code} · {p.title} · estado {p.status} · origen {p.origin} · coste {cost}. "
                           f"Acciones: {p.recommended_actions}"))
    else:
        story.append(P("Sin planes de acción. Ante alertas confirmadas sin datos suficientes, la acción recomendada "
                       "es una inspección o un estudio especializado."))
    story.append(Spacer(1, 10))
    story.append(P(f"12. Generado el {now.isoformat(timespec='seconds')} UTC por {user_name}.", small))
    doc.build(story)
    return buf.getvalue()


ORIGIN_LABEL = {"web": "aplicación web", "csv": "importación CSV", "captura_campo": "captura en campo (teléfono)",
                "demo": "demostración (simulado)"}


def build_expediente_pdf(doc: dict) -> bytes:
    """Versión legible del expediente. La prueba es el JSON firmado; este PDF lo describe."""
    from reportlab.lib.styles import ParagraphStyle as PS

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm,
                            bottomMargin=1.5 * cm, title=f"Expediente {doc['area']['codigo']}")
    ss = getSampleStyleSheet()
    h1, h2 = ss["Heading1"], PS("h2", parent=ss["Heading2"], fontSize=11, spaceBefore=10)
    body = PS("b", parent=ss["BodyText"], fontSize=8.5, leading=11)
    small = PS("s", parent=body, fontSize=7.2, leading=9, textColor=colors.HexColor("#3d4f5c"))
    mono = PS("m", parent=small, fontName="Courier", fontSize=6.6, leading=8)
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    P = lambda t, s=body: Paragraph(esc(t), s)  # noqa: E731
    a, f, ch = doc["area"], doc["firma"], doc["cadena"]
    st = [P("TERRASCOPE · Expediente verificable", small), Paragraph(esc(f"{a['nombre']} ({a['codigo']})"), h1)]
    if a["simulada"]:
        st.append(P("ATENCIÓN: área con DATOS SIMULADOS de demostración. No describe hechos reales.",
                    PS("w", parent=body, textColor=colors.HexColor("#b42318"), fontName="Helvetica-Bold")))
    st.append(_table([
        ["Campo", "Valor"], ["Instancia emisora", P(f"{doc['instancia']['nombre']} — {doc['instancia']['url']}", small)],
        ["Generado (UTC)", doc["generado_en"]], ["Identificador del área", P(a["id"], mono)],
        ["Entradas en la cadena", str(ch["total"])], ["Hash cabeza de la cadena", P(ch["cabeza"], mono)],
        ["Firma", f"{f['algoritmo']} · huella de la clave {f['huella']}"],
        ["Verificador público", P(doc["verificador"], small)],
    ], [4.2 * cm, 13.6 * cm]))
    st.append(Paragraph("Cómo comprobar este expediente", h2))
    st.append(P("Abra el verificador público y cargue el archivo expediente.json (o el ZIP completo) junto con las "
                "fotografías. El verificador recalcula los hashes en su propio navegador, revisa que la cadena de "
                "registros no tenga cortes y comprueba la firma. Compare la huella de la clave con la que publica la "
                "organización emisora por otro medio."))
    st.append(Paragraph("Observaciones registradas", h2))
    rows = [["Captura (declarada)", "Recepción (servidor)", "Origen / variable", "Ubicación", "Versión", "SHA-256 de la evidencia"]]
    for o in doc["observaciones"]:
        loc = "—"
        g = o.get("ubicacion")
        if g and g.get("type") == "Point":
            lon, lat = g["coordinates"]
            loc = f"{lat:.6f}, {lon:.6f}" + (f" ±{o['gps_precision_m']:.0f} m" if o.get("gps_precision_m") else "")
        elif g:
            loc = g.get("type", "—")
        hashes = "\n".join(
            f"{e['sha256']}" + ("" if e["hash_coincide"] in (None, True) else "  ✗ NO COINCIDE con el del teléfono")
            for e in o["evidencias"]) or "sin archivo"
        ver = f"v{o['version']}" + (" (reemplazada)" if o["reemplazada"] else "") + (
            f"\ncorrige {o['reemplaza_a'][:8]}" if o["reemplaza_a"] else "")
        what = f"{ORIGIN_LABEL.get(o['origen'], o['origen'])}\n{o['variable']}" + (
            f" = {o['valor']:g} {o['unidad']}" if o["valor"] is not None else "") + (" · SIMULADA" if o["simulada"] else "")
        if o["marcas_integridad"]:
            what += "\nMARCAS: " + ", ".join(o["marcas_integridad"])
        if o.get("notas"):
            what += f"\nNota: {o['notas'][:160]}"
        rows.append([P(o["fecha_captura"], small), P(o["fecha_recepcion"] or "—", small), P(what, small),
                     P(loc, small), P(ver, small), P(hashes, mono)])
    if len(rows) == 1:
        st.append(P("El área no tiene observaciones."))
    else:
        st.append(_table(rows, [2.6 * cm, 2.6 * cm, 4.3 * cm, 2.9 * cm, 1.7 * cm, 3.7 * cm]))
    st.append(Paragraph("Qué prueba y qué no prueba este expediente", h2))
    for lim in doc["limites"]:
        st.append(P(f"• {lim}"))
    st.append(Paragraph("Firma", h2))
    st.append(P("Mensaje firmado:", small))
    st.append(P(f["mensaje"], mono))
    st.append(P(f"Clave pública (Ed25519, base64): {f['clave_publica']}", mono))
    st.append(P(f"Firma (base64): {f['firma']}", mono))
    st.append(Spacer(1, 6))
    st.append(P(doc["licencia"], small))
    pdf.build(st)
    return buf.getvalue()
