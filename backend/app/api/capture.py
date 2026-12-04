"""Recepción de capturas en campo hechas sin conexión desde la PWA.

El teléfono calcula, en el momento de la captura:
  - sha256 del archivo de foto, tal cual se enviará (sin recomprimir);
  - sha256 del registro canónico (ver `canonical_record`).
El servidor recalcula ambos al recibir. Si no coinciden, la observación se guarda
igual (nunca se descarta evidencia de campo) pero queda marcada.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Evidence, Observation, User, utcnow
from ..schemas import ObservationIn
from ..security import writer
from ..services import ledger, storage
from ..services.audit import audit
from .common import get_area, obs_out
from .observations import _reanalyse, add_observation

router = APIRouter(tags=["captura en campo"])
UUID_RE = re.compile(r"^[0-9a-fA-F-]{16,64}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def canonical_record(client_uuid: str, area_id: str, captured_at: str, lat: str, lon: str, accuracy: str,
                     photo_sha256: str, note: str) -> str:
    """Texto que el teléfono resume. Debe coincidir carácter a carácter con frontend/src/capture/record.ts."""
    return "\n".join(["satgrd-captura/1", client_uuid, area_id, captured_at, lat, lon, accuracy, photo_sha256,
                      note])


def _parse_time(s: str) -> datetime:
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(422, "captured_at debe ser una fecha ISO 8601 con zona horaria") from exc
    if dt.tzinfo is None:
        raise HTTPException(422, "captured_at debe incluir zona horaria (p. ej., terminar en Z)")
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


@router.post("/areas/{area_id}/field-captures", status_code=201)
async def receive_capture(
    area_id: str,
    file: UploadFile = File(...),
    client_uuid: str = Form(...),
    captured_at: str = Form(...),
    lat: str = Form(...),
    lon: str = Form(...),
    accuracy: str = Form(""),
    note: str = Form(""),
    device_sha256: str = Form(...),
    device_record_hash: str = Form(...),
    device_info: str = Form(""),
    user: User = Depends(writer),
    db: Session = Depends(get_db),
):
    area = get_area(db, user, area_id)
    if not UUID_RE.match(client_uuid):
        raise HTTPException(422, "client_uuid no válido")
    if not HEX64.match(device_sha256) or not HEX64.match(device_record_hash):
        raise HTTPException(422, "Los hashes del dispositivo deben ser SHA-256 en hexadecimal (64 caracteres)")
    existing = db.scalars(select(Observation).where(Observation.client_uuid == client_uuid)).first()
    if existing is not None:
        if existing.area_id != area.id:
            raise HTTPException(409, "Ese identificador de captura ya existe en otra área")
        return {"duplicado": True, "observation": obs_out(existing)}
    try:
        flat, flon = float(lat), float(lon)
        facc = float(accuracy) if accuracy else None
    except ValueError as exc:
        raise HTTPException(422, "Latitud, longitud y precisión deben ser números") from exc
    if not (-90 <= flat <= 90 and -180 <= flon <= 180):
        raise HTTPException(422, "Coordenadas fuera de rango WGS 84")
    if len(note) > 500:
        raise HTTPException(422, "La nota admite como máximo 500 caracteres")
    captured = _parse_time(captured_at)
    content = await file.read()
    try:
        ext = storage.validate(content, file.content_type or "")
    except storage.UploadError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(422, "La captura en campo debe ser una fotografía")

    server_sha = hashlib.sha256(content).hexdigest()
    record = canonical_record(client_uuid, area.id, captured_at, lat, lon, accuracy, device_sha256, note)
    flags = []
    if server_sha != device_sha256:
        flags.append("hash_archivo_no_coincide")
    if hashlib.sha256(record.encode("utf-8")).hexdigest() != device_record_hash:
        flags.append("hash_registro_no_coincide")
    now = utcnow()
    if captured > now + timedelta(seconds=settings.clock_skew_tolerance_s):
        flags.append("hora_dispositivo_en_el_futuro")
    if facc is None:
        flags.append("sin_precision_gps")

    body = ObservationIn(
        kind="captura_campo", variable="foto_campo", acquisition_date=captured,
        geometry={"type": "Point", "coordinates": [flon, flat]}, quality="aceptable", nature="observacion_original",
        method="Captura en campo con teléfono (PWA)", notes=note, source_code="manual",
    )
    try:
        obs = add_observation(db, area, user, body, origin="captura_campo", client_uuid=client_uuid,
                              gps_accuracy_m=facc, device_info=device_info[:300], device_record_hash=device_record_hash,
                              integrity_flags=flags, received_at=now, allow_future=True)
        rel, digest = storage.save(area.org_id, area.id, content, ext, db=db)
        ev = Evidence(area_id=area.id, observation_id=obs.id, filename=storage.safe_name(file.filename or f"captura{ext}"),
                      content_type=file.content_type, size_bytes=len(content), sha256=digest, storage_path=rel,
                      device_sha256=device_sha256, hash_match=server_sha == device_sha256, created_by=user.id)
        db.add(ev)
        db.flush()
        ledger.record_evidence(db, ev)
        audit(db, user, "captura", obs.id, "recibida", area_id=area.id, hash_coincide=ev.hash_match, marcas=flags)
        result = _reanalyse(db, area, user, "captura_campo")
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalars(select(Observation).where(Observation.client_uuid == client_uuid)).first()
        if existing is None:
            raise
        return {"duplicado": True, "observation": obs_out(existing)}
    db.refresh(obs)
    return {"duplicado": False, "observation": obs_out(obs), "hash_coincide": ev.hash_match, "marcas": flags,
            **result}
