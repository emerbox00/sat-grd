"""Envío de correos con bandeja de salida.

Cada correo queda guardado en la tabla `notifications` antes de intentar enviarlo, con el resultado del intento:
`enviado`, `no_configurado` (no hay proveedor) o `fallido`. Así nada se pierde en silencio y un administrador puede
ver qué se habría enviado aunque el correo no esté configurado.

Proveedores:
- brevo: API de Brevo por HTTPS (plan gratuito de 300 correos al día). Funciona en Render gratuito, que bloquea los
  puertos SMTP de salida.
- smtp: cualquier servidor SMTP (para instalaciones propias).
- registro: no envía; solo guarda el correo en la bandeja.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Notification, utcnow

log = logging.getLogger("satgrd.correo")
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class MailError(RuntimeError):
    pass


def configured() -> tuple[bool, str]:
    """Si hay un proveedor listo y, si no, qué falta (en palabras para la interfaz)."""
    p = settings.mail_provider
    if p == "registro":
        return False, "No hay proveedor de correo configurado: los avisos quedan solo en la bandeja de salida."
    if not settings.mail_from:
        return False, "Falta MAIL_FROM (la dirección remitente)."
    if p == "brevo" and not settings.brevo_api_key:
        return False, "Falta BREVO_API_KEY."
    if p == "smtp" and not settings.smtp_host:
        return False, "Falta SMTP_HOST."
    if p not in ("brevo", "smtp"):
        return False, f"Proveedor de correo desconocido: {p}"
    return True, f"Proveedor: {p}, remitente {settings.mail_from}"


def _send_brevo(to: str, to_name: str, subject: str, text: str, html: str) -> None:
    body = {"sender": {"name": settings.mail_from_name, "email": settings.mail_from},
            "to": [{"email": to, **({"name": to_name} if to_name else {})}],
            "subject": subject, "textContent": text, **({"htmlContent": html} if html else {})}
    r = httpx.post(BREVO_URL, json=body, headers={"api-key": settings.brevo_api_key or "", "accept": "application/json"},
                   timeout=20)
    if r.status_code >= 300:
        raise MailError(f"Brevo respondió {r.status_code}: {r.text[:300]}")


def _send_smtp(to: str, to_name: str, subject: str, text: str, html: str) -> None:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.mail_from_name, settings.mail_from))
    msg["To"] = formataddr((to_name, to)) if to_name else to
    msg["Subject"] = subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    sec = settings.smtp_security
    ctx = ssl.create_default_context()
    if sec == "ssl":
        s = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20, context=ctx)
    else:
        s = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
    with s:
        if sec == "starttls":
            s.starttls(context=ctx)
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password or "")
        s.send_message(msg)


def send(db: Session, *, org_id: str, to: str, subject: str, text: str, html: str = "", kind: str,
         to_name: str = "", user_id: str | None = None, area_id: str | None = None, period: str = "") -> Notification:
    """Guarda el correo en la bandeja y lo intenta enviar. No lanza excepciones: el resultado queda en `status`."""
    n = Notification(org_id=org_id, area_id=area_id, user_id=user_id, kind=kind, period=period, to_email=to,
                     subject=subject[:300], body_text=text, body_html=html, status="pendiente")
    db.add(n)
    db.flush()
    ok, why = configured()
    if not ok:
        n.status, n.detail = "no_configurado", why
        log.info("Correo no enviado (%s) a %s: %s", why, to, subject)
        return n
    try:
        (_send_brevo if settings.mail_provider == "brevo" else _send_smtp)(to, to_name, subject, text, html)
        n.status, n.sent_at, n.detail = "enviado", utcnow(), f"Enviado por {settings.mail_provider}"
    except Exception as exc:  # noqa: BLE001 - un correo que falla no debe tumbar la tarea que lo envía
        n.status, n.detail = "fallido", f"{type(exc).__name__}: {exc}"[:500]
        log.warning("No se pudo enviar el correo a %s: %s", to, exc)
    return n
