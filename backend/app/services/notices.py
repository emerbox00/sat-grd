"""Avisos: que lo que el sistema detecta llegue a las personas.

Cuando la urgencia del informe del área sube a «prioritaria» o «inmediata», se arma un boletín de una página
(qué pasa, a quiénes afecta, qué hacer, a quién llamar) y se envía por correo a los contactos del área que dieron su
consentimiento. Cada contacto tiene un enlace para dejar de recibirlos. Para WhatsApp se preparan mensajes con el
enlace al boletín que una persona envía desde su teléfono: el sistema no envía mensajes por WhatsApp por su cuenta.
"""
from __future__ import annotations

import html
import io
import logging
import secrets
from datetime import datetime, timedelta
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import NOTICE_LEVELS, Area, AreaContact, Notice, User, utcnow
from . import mail

log = logging.getLogger("satgrd.avisos")

RANK = {"inmediata": 0, "prioritaria": 1, "programada": 2, "seguimiento": 3}
REPEAT_DAYS = {"inmediata": 3, "prioritaria": 14}
LEVEL_TEXT = {"inmediata": "Actuar ya", "prioritaria": "Estar atentos", "programada": "Planear", "normalidad": "Normalidad"}
ROLE_TEXT = {"cmgrd": "Consejo Municipal de Gestión del Riesgo", "jac": "Junta de Acción Comunal", "lider": "Líder comunitario",
             "vecino": "Vecino", "institucion": "Institución", "otro": "Otro"}


def new_token() -> str:
    return secrets.token_urlsafe(24)


def base_url() -> str:
    return (settings.public_url or "").rstrip("/")


def bulletin_url(token: str, pdf: bool = False) -> str:
    return f"{base_url()}/api/public/boletin/{token}" + (".pdf" if pdf else "")


def unsubscribe_url(token: str) -> str:
    return f"{base_url()}/api/public/avisos/baja/{token}"


# --------------------------------------------------------------------------- boletín

def build_bulletin(db: Session, area: Area, report: dict | None = None) -> dict:
    """Una página: lo esencial del informe en frases cortas."""
    from . import dossier, narrative

    rep = report or narrative.build(db, area)
    sec = {s["id"]: s["parrafos"] for s in rep["secciones"]}
    place = dossier.place_name(db, area) or area.admin_location or ""
    recs = [r for r in rep["recomendaciones"] if r["urgencia"] in ("inmediata", "prioritaria")][:4] or rep["recomendaciones"][:2]
    return {
        "area": {"codigo": area.code, "nombre": area.name, "lugar": place, "dominio": area.domain},
        "titulo": rep["titulo"], "urgencia": rep["urgencia"], "plazo": narrative.DEADLINE[rep["urgencia"]],
        "fecha": rep["generado"],
        "que_pasa": [p["texto"] for p in sec.get("hoy", [])[:4]],
        "que_puede_pasar": [p["texto"] for p in sec.get("escenarios", [])[:2]],
        "expuestos": [p["texto"] for p in sec.get("expuestos", [])[:3]],
        "que_hacer": [{"accion": r["accion"], "plazo": r["plazo"], "responsable": r["responsable"]} for r in recs],
        "llamar": ["Línea de emergencias 123", "Bomberos 119", "Consejo Municipal de Gestión del Riesgo (CMGRD) de su municipio"],
        "advertencia": "Boletín generado por SAT-GRD con datos abiertos y reportes de la comunidad. No reemplaza los "
                       "avisos oficiales del IDEAM, la UNGRD ni las instrucciones del CMGRD.",
    }


def render_html(b: dict, token: str | None = None) -> str:
    e = html.escape
    color = {"inmediata": "#b42318", "prioritaria": "#b54708", "programada": "#175cd3", "seguimiento": "#067647",
             "normalidad": "#067647"}.get(b["urgencia"], "#344054")

    def ul(items):
        return "<ul>" + "".join(f"<li>{e(t)}</li>" for t in items) + "</ul>" if items else ""
    todo = "".join(f"<li><b>{e(r['accion'])}</b><br><span class='m'>{e(r['plazo'].capitalize())} · {e(r['responsable'])}</span></li>"
                   for r in b["que_hacer"])
    pdf = f"<a href='{e(bulletin_url(token, True))}'>Descargar en PDF</a>" if token else ""
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(b['titulo'])} · {e(b['area']['nombre'])}</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:720px;margin:0 auto;padding:16px;color:#101828;line-height:1.45}}
.band{{background:{color};color:#fff;padding:14px 16px;border-radius:10px}}
.band h1{{font-size:1.25rem;margin:0 0 4px}} .band p{{margin:0}}
h2{{font-size:1rem;margin:18px 0 6px;color:{color}}} ul{{padding-left:20px;margin:0}} li{{margin:4px 0}}
.m{{color:#475467;font-size:.9rem}} .call{{background:#f2f4f7;border-radius:10px;padding:10px 14px;margin-top:16px}}
footer{{font-size:.8rem;color:#667085;margin-top:18px}} a{{color:{color}}}
@media print{{a{{display:none}}}}
</style></head><body>
<div class="band"><p>{e(LEVEL_TEXT.get(b['urgencia'], b['urgencia']).upper())} · {e(b['plazo'])}</p>
<h1>{e(b['titulo'])}</h1><p>{e(b['area']['nombre'])}{' · ' + e(b['area']['lugar']) if b['area']['lugar'] else ''}</p></div>
<h2>Qué pasa</h2>{ul(b['que_pasa'])}
<h2>Qué puede pasar</h2>{ul(b['que_puede_pasar'])}
<h2>Quiénes están expuestos</h2>{ul(b['expuestos'])}
<h2>Qué hacer</h2><ul>{todo}</ul>
<div class="call"><b>A quién llamar:</b> {' · '.join(e(x) for x in b['llamar'])}</div>
<footer>{e(b['advertencia'])}<br>Generado el {e(b['fecha'][:16].replace('T', ' '))} UTC. {pdf}</footer>
</body></html>"""


def render_pdf(b: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    e = html.escape
    color = colors.HexColor({"inmediata": "#b42318", "prioritaria": "#b54708", "programada": "#175cd3"}.get(
        b["urgencia"], "#067647"))
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9.5, leading=12.5)
    h = ParagraphStyle("h", parent=ss["Heading3"], textColor=color, spaceBefore=6, spaceAfter=2, fontSize=11)
    band = ParagraphStyle("band", parent=body, textColor=colors.white, fontSize=10)
    bandh = ParagraphStyle("bandh", parent=band, fontSize=14, leading=17, fontName="Helvetica-Bold")
    head = Table([[Paragraph(e(LEVEL_TEXT.get(b["urgencia"], b["urgencia"]).upper() + " · " + b["plazo"]), band)],
                  [Paragraph(e(b["titulo"]), bandh)],
                  [Paragraph(e(b["area"]["nombre"] + (" · " + b["area"]["lugar"] if b["area"]["lugar"] else "")), band)]],
                 colWidths=[17.5 * cm])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), color), ("LEFTPADDING", (0, 0), (-1, -1), 10)]))
    story = [head]
    for title, items in (("Qué pasa", b["que_pasa"]), ("Qué puede pasar", b["que_puede_pasar"]),
                         ("Quiénes están expuestos", b["expuestos"])):
        if items:
            story.append(Paragraph(title, h))
            story += [Paragraph("• " + e(t), body) for t in items]
    story.append(Paragraph("Qué hacer", h))
    for r in b["que_hacer"]:
        story.append(Paragraph(f"• <b>{e(r['accion'])}</b> <font color='#475467'>({e(r['plazo'])}; "
                               f"{e(r['responsable'])})</font>", body))
    story += [Spacer(1, 8), Paragraph("<b>A quién llamar:</b> " + " · ".join(e(x) for x in b["llamar"]), body),
              Spacer(1, 8), Paragraph(f"<font size=7.5 color='#667085'>{e(b['advertencia'])} Generado el "
                                      f"{e(b['fecha'][:16].replace('T', ' '))} UTC.</font>", body)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.4 * cm,
                      bottomMargin=1.4 * cm, title=b["titulo"]).build(story)
    return buf.getvalue()


def whatsapp_text(b: dict, token: str) -> str:
    first = b["que_hacer"][0]["accion"] if b["que_hacer"] else ""
    return (f"⚠ {LEVEL_TEXT.get(b['urgencia'], '')}: {b['titulo']} — {b['area']['nombre']}. {first} "
            f"Boletín: {bulletin_url(token)}")


def whatsapp_link(phone: str, text: str) -> str | None:
    digits = "".join(c for c in phone if c.isdigit())
    if not digits:
        return None
    if len(digits) == 10 and digits.startswith("3"):   # celular colombiano sin indicativo
        digits = "57" + digits
    return f"https://wa.me/{digits}?text={quote(text)}"


# --------------------------------------------------------------------------- emitir

def recipients(db: Session, area: Area, level: str) -> list[AreaContact]:
    rows = db.scalars(select(AreaContact).where(AreaContact.area_id == area.id, AreaContact.active.is_(True),
                                                AreaContact.consent.is_(True))).all()
    if level == "normalidad":
        return rows
    return [c for c in rows if RANK.get(level, 9) <= RANK.get(c.min_level, 1)]


def _email_text(b: dict, c: AreaContact, token: str) -> tuple[str, str]:
    lines = [f"{LEVEL_TEXT.get(b['urgencia'], '')}: {b['titulo']}", f"{b['area']['nombre']} · {b['area']['lugar']}", ""]
    for title, items in (("Qué pasa", b["que_pasa"]), ("Quiénes están expuestos", b["expuestos"])):
        if items:
            lines += [title.upper()] + [f"- {t}" for t in items] + [""]
    if b["que_hacer"]:
        lines += ["QUÉ HACER"] + [f"- {r['accion']} ({r['plazo']}; {r['responsable']})" for r in b["que_hacer"]] + [""]
    lines += ["A quién llamar: " + " · ".join(b["llamar"]), "", f"Boletín completo: {bulletin_url(token)}",
              f"PDF: {bulletin_url(token, True)}", "", b["advertencia"], "",
              f"Recibe este aviso porque aceptó recibir los avisos de esta área en SAT-GRD como "
              f"{ROLE_TEXT.get(c.role, c.role).lower()}. Para dejar de recibirlos: {unsubscribe_url(c.token)}"]
    text = "\n".join(lines)
    page = render_html(b, token).replace(
        "</footer>", f"<br>Recibe este aviso porque aceptó recibir los avisos de esta área. "
                     f"<a href='{html.escape(unsubscribe_url(c.token))}'>Dejar de recibirlos</a></footer>")
    return text, page


def issue(db: Session, area: Area, user: User | None, trigger: str = "automatico", report: dict | None = None,
          level: str | None = None) -> Notice:
    b = build_bulletin(db, area, report)
    if level == "normalidad":
        b.update(urgencia="normalidad", plazo="sin acción urgente",
                 titulo=f"Las condiciones volvieron a lo habitual: {b['titulo'].lower()}")
    token = new_token()
    notice = Notice(area_id=area.id, level=b["urgencia"], title=b["titulo"][:300], bulletin=b, token=token,
                    trigger=trigger, created_by=user.id if user else None)
    db.add(notice)
    db.flush()
    sent = failed = 0
    for c in recipients(db, area, b["urgencia"]):
        if not c.email:
            continue
        text, page = _email_text(b, c, token)
        r = mail.send(db, org_id=area.org_id, to=c.email, to_name=c.name, kind="aviso", area_id=area.id,
                      subject=f"[{LEVEL_TEXT.get(b['urgencia'], '')}] {area.name}: {b['titulo']}"[:300], text=text, html=page)
        if r.status == "enviado":
            sent += 1
        else:
            failed += 1
    notice.emails_sent, notice.emails_failed = sent, failed
    return notice


def last_notice(db: Session, area_id: str) -> Notice | None:
    return db.scalars(select(Notice).where(Notice.area_id == area_id).order_by(Notice.created_at.desc()).limit(1)).first()


def decide(urgency: str, last: Notice | None, now: datetime) -> str | None:
    """Si corresponde emitir un aviso: el nivel a emitir o None."""
    if urgency in ("inmediata", "prioritaria"):
        if last is None or last.level not in NOTICE_LEVELS or RANK[urgency] < RANK.get(last.level, 9):
            return urgency
        if last.level == urgency and now - last.created_at >= timedelta(days=REPEAT_DAYS[urgency]):
            return urgency
        return None
    if last is not None and last.level in ("inmediata", "prioritaria"):
        return "normalidad"
    return None


def check_and_notify(db: Session, area: Area, now: datetime | None = None) -> Notice | None:
    """Pasada automática tras los datos del día: avisa si la urgencia subió (o si volvió a la normalidad)."""
    from . import narrative

    now = now or utcnow()
    rep = narrative.build(db, area, now=now)
    level = decide(rep["urgencia"], last_notice(db, area.id), now)
    if level is None:
        return None
    if not recipients(db, area, rep["urgencia"] if level != "normalidad" else "normalidad"):
        # Sin destinatarios igual se guarda el boletín: queda en el historial de avisos del área.
        log.info("Aviso %s de %s sin contactos con consentimiento", level, area.code)
    return issue(db, area, None, "automatico", rep, level="normalidad" if level == "normalidad" else None)
