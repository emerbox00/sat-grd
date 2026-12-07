"""Sellos OpenTimestamps de la cadena de registros de cada área.

El sello del expediente (expediente.json.ots) solo prueba la fecha en que se emitió el expediente. Quien controla el
servidor podría rehacer toda la cadena antes de emitirlo. Para cerrar ese hueco, una tarea programada sella cada
cierto tiempo la cabeza de la cadena de cada área que cambió: un texto corto con el área, el número del último
registro y su hash. Cuando Bitcoin confirma el sello, queda probado que los registros 1..n ya existían tal como
están en la fecha de ese bloque. Si alguien rehace la cadena después, la cabeza sellada deja de coincidir y el
verificador lo muestra.

Solo se envía a los calendarios públicos el SHA-256 del texto, nunca datos del área.
"""
from __future__ import annotations

import base64
import hashlib
import io
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, LedgerAnchor, LedgerEntry, utcnow
from . import ledger

log = logging.getLogger("satgrd.sellos")
FORMAT = "satgrd-ancla/1"
CALENDARS = (
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://a.pool.eternitywall.com",
)


def anchor_text(area_id: str, seq: int, head: str) -> str:
    """Texto que se sella. Debe coincidir con frontend/src/verify/core.ts:anchorText."""
    return f"{FORMAT}\narea:{area_id}\nsecuencia:{seq}\ncabeza:{head}\n"


def _offline() -> bool:
    import os
    return os.getenv("EXPEDIENTE_EXTERNAL", "1") == "0"


def submit(data: bytes) -> tuple[bytes | None, list[str], list[str]]:
    """Envía el SHA-256 de `data` a los calendarios. Devuelve (archivo .ots, calendarios que respondieron, errores)."""
    if _offline():
        return None, [], ["consulta externa desactivada"]
    try:
        from opentimestamps.calendar import RemoteCalendar
        from opentimestamps.core.op import OpSHA256
        from opentimestamps.core.serialize import StreamSerializationContext
        from opentimestamps.core.timestamp import DetachedTimestampFile
    except ImportError:
        return None, [], ["falta la librería opentimestamps"]
    dtf = DetachedTimestampFile.from_fd(OpSHA256(), io.BytesIO(data))
    ok, errors = [], []
    for url in CALENDARS:
        try:
            ts = RemoteCalendar(url, user_agent=settings.nominatim_user_agent).submit(dtf.timestamp.msg, timeout=10)
            dtf.timestamp.merge(ts)
            ok.append(url)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{url}: {type(exc).__name__}")
    if not ok:
        return None, [], errors
    buf = io.BytesIO()
    dtf.serialize(StreamSerializationContext(buf))
    return buf.getvalue(), ok, errors


# Las pruebas reemplazan esta función para no salir a Internet.
SUBMIT = submit


def _head(db: Session, area_id: str) -> LedgerEntry | None:
    return db.scalars(select(LedgerEntry).where(LedgerEntry.area_id == area_id)
                      .order_by(LedgerEntry.seq.desc()).limit(1)).first()


def last_anchor(db: Session, area_id: str) -> LedgerAnchor | None:
    return db.scalars(select(LedgerAnchor).where(LedgerAnchor.area_id == area_id)
                      .order_by(LedgerAnchor.seq.desc()).limit(1)).first()


def seal_area(db: Session, area: Area, force: bool = False) -> dict:
    """Sella la cabeza actual de la cadena del área si cambió desde el último sello."""
    head = _head(db, area.id)
    if head is None:
        return {"estado": "sin_registros"}
    prev = last_anchor(db, area.id)
    if prev and prev.seq >= head.seq:
        return {"estado": "sin_cambios", "secuencia": prev.seq}
    if prev and not force and prev.requested_at > utcnow() - timedelta(hours=settings.anchor_min_hours):
        return {"estado": "reciente", "secuencia": prev.seq}
    text = anchor_text(area.id, head.seq, head.entry_hash)
    ots, ok, errors = SUBMIT(text.encode("utf-8"))
    if ots is None:
        return {"estado": "no_disponible", "detalle": "; ".join(errors)}
    a = LedgerAnchor(area_id=area.id, seq=head.seq, chain_head=head.entry_hash, anchor_text=text, ots=ots,
                     status="pendiente", calendars=ok)
    db.add(a)
    db.flush()
    return {"estado": "sellado", "secuencia": head.seq, "calendarios": ok}


def seal_all(db: Session) -> dict:
    counts: dict[str, int] = {}
    for area in db.scalars(select(Area).where(Area.archived.is_(False))).all():
        try:
            r = seal_area(db, area)
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
            log.exception("No se pudo sellar la cadena del área %s", area.code)
            r = {"estado": "error"}
        counts[r["estado"]] = counts.get(r["estado"], 0) + 1
    return counts


def _block_time(height: int) -> datetime | None:
    """Fecha del bloque según un explorador público. Es informativa: la prueba es el sello, que se comprueba en
    opentimestamps.org sin depender de este dato."""
    if _offline():
        return None
    try:
        with httpx.Client(timeout=10) as c:
            h = c.get(f"https://blockstream.info/api/block-height/{height}").text.strip()
            ts = c.get(f"https://blockstream.info/api/block/{h}").json()["timestamp"]
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).replace(tzinfo=None)
    except Exception:  # noqa: BLE001
        return None


def bitcoin_height(ots: bytes) -> int | None:
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
    from opentimestamps.core.serialize import StreamDeserializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    dtf = DetachedTimestampFile.deserialize(StreamDeserializationContext(io.BytesIO(ots)))
    hs = [a.height for _, a in dtf.timestamp.all_attestations() if isinstance(a, BitcoinBlockHeaderAttestation)]
    return min(hs) if hs else None


# Las pruebas reemplazan esta función (pide la confirmación a los calendarios).
def _upgrade(ots: bytes) -> tuple[bytes, bool]:
    from . import dossier
    return dossier.upgrade_timestamp(ots)


UPGRADE = _upgrade


def upgrade_pending(db: Session, min_age_h: float = 1.0) -> dict:
    """Pide a los calendarios la confirmación en Bitcoin de los sellos pendientes (tardan unas horas)."""
    now = utcnow()
    rows = db.scalars(select(LedgerAnchor).where(LedgerAnchor.status == "pendiente",
                                                 LedgerAnchor.requested_at < now - timedelta(hours=min_age_h))).all()
    counts = {"confirmados": 0, "pendientes": 0}
    for a in rows:
        if a.last_check_at and a.last_check_at > now - timedelta(minutes=50):
            counts["pendientes"] += 1
            continue
        try:
            new, done = UPGRADE(a.ots)
        except Exception as exc:  # noqa: BLE001
            log.info("Sello %s todavía sin confirmar: %s", a.id, exc)
            new, done = a.ots, False
        a.ots, a.last_check_at = new, now
        if done:
            a.status, a.confirmed_at = "confirmado", now
            a.bitcoin_height = bitcoin_height(new)
            if a.bitcoin_height:
                a.bitcoin_time = _block_time(a.bitcoin_height)
            counts["confirmados"] += 1
        else:
            counts["pendientes"] += 1
        db.commit()
    return counts


def anchors_for(db: Session, area_id: str) -> list[LedgerAnchor]:
    return list(db.scalars(select(LedgerAnchor).where(LedgerAnchor.area_id == area_id).order_by(LedgerAnchor.seq)))


def to_doc(a: LedgerAnchor) -> dict:
    """Representación en el expediente. El .ots va en base64 para que el expediente se pueda verificar solo."""
    return {"secuencia": a.seq, "cabeza": a.chain_head, "texto": a.anchor_text,
            "texto_sha256": hashlib.sha256(a.anchor_text.encode("utf-8")).hexdigest(),
            "ots_b64": base64.b64encode(a.ots).decode("ascii"), "estado": a.status,
            "solicitado_en": ledger.iso(a.requested_at), "calendarios": list(a.calendars or []),
            "bloque_bitcoin": a.bitcoin_height, "fecha_bloque_segun_servidor": ledger.iso(a.bitcoin_time)}


def check(doc_chain: list[dict], area_id: str, s: dict) -> dict:
    """Verificación de referencia de un sello de la cadena (la misma lógica que el verificador web)."""
    seq = s.get("secuencia")
    text = s.get("texto", "")
    out = {"secuencia": seq, "ok": False, "confirmado": False, "motivo": ""}
    if not isinstance(seq, int) or seq < 1 or seq > len(doc_chain):
        out["motivo"] = "el sello apunta a un registro que no está en la cadena"
        return out
    if text != anchor_text(area_id, seq, doc_chain[seq - 1]["hash"]):
        out["motivo"] = "la cabeza sellada no coincide con la cadena: se rehízo después de sellarse"
        return out
    ots = base64.b64decode(s.get("ots_b64", ""))
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    magic = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
    if not ots.startswith(magic) or ots[len(magic) + 1] != 0x08 or ots[len(magic) + 2:len(magic) + 34] != digest:
        out["motivo"] = "el archivo de sello no corresponde a este texto"
        return out
    out["ok"] = True
    out["confirmado"] = b"\x05\x88\x96\x0d\x73\xd7\x19\x01" in ots
    return out


def stats(db: Session, area_id: str) -> dict:
    total = db.scalar(select(func.count()).select_from(LedgerEntry).where(LedgerEntry.area_id == area_id)) or 0
    rows = anchors_for(db, area_id)
    conf = [a for a in rows if a.status == "confirmado"]
    return {"registros": total, "sellos": len(rows),
            "ultimo_sellado": rows[-1].seq if rows else 0,
            "ultimo_confirmado": conf[-1].seq if conf else 0,
            "items": [{"secuencia": a.seq, "estado": a.status, "solicitado_en": a.requested_at,
                       "confirmado_en": a.confirmed_at, "bloque_bitcoin": a.bitcoin_height,
                       "fecha_bloque": a.bitcoin_time} for a in rows]}
