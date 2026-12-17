"""Recepción de capturas en campo hechas sin conexión desde la PWA.

El teléfono calcula, en el momento de la captura:
  - sha256 del archivo de foto, tal cual se enviará (sin recomprimir);
  - sha256 del registro canónico (ver `canonical_record`).
El servidor recalcula ambos al recibir. Si no coinciden, la observación se guarda
igual (nunca se descarta evidencia de campo) pero queda marcada.
"""
from __future__ import annotations

import hashlib
import math
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Area, Evidence, LooseCapture, Observation, User, utcnow
from ..schemas import ObservationIn
from ..security import capturer, current_user, sees_contact, sees_people, writer
from ..services import ledger, preview, storage
from ..services.audit import audit
from .common import get_area, obs_out
from .observations import _reanalyse, add_observation

router = APIRouter(tags=["captura en campo"])
UUID_RE = re.compile(r"^[0-9a-fA-F-]{16,64}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def canonical_record(client_uuid: str, area_id: str, captured_at: str, lat: str, lon: str, accuracy: str,
                     photo_sha256: str, note: str, relation: str = "") -> str:
    """Texto que el teléfono resume. Debe coincidir carácter a carácter con frontend/src/capture/record.ts.
    La versión 2 añade si quien toma la foto es habitante o visitante del lugar; la 1 sigue valiendo para
    capturas que quedaron en cola antes del cambio."""
    if relation:
        return "\n".join(["satgrd-captura/2", client_uuid, area_id, captured_at, lat, lon, accuracy, photo_sha256,
                          relation, note])
    return "\n".join(["satgrd-captura/1", client_uuid, area_id, captured_at, lat, lon, accuracy, photo_sha256,
                      note])


RELATIONS = {"": "no declarada", "habitante": "habitante del lugar", "visitante": "visitante del lugar"}


# Distancia que declara quien toma la foto entre el teléfono y lo que fotografía.
DISTANCES = {"": "no declarada", "cerca": "menos de 10 m", "media": "entre 10 y 30 m", "lejos": "más de 30 m"}


def capture_method(distance: str, relation: str = "") -> str:
    m = "Captura en campo con teléfono (PWA)"
    if distance:
        m += f" · distancia declarada al objeto: {DISTANCES[distance]}"
    if relation:
        m += f" · quien la tomó se declara {RELATIONS[relation]}"
    return m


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
    distance: str = Form(""),
    relation: str = Form(""),
    inspection_id: str = Form(""),
    signals: str = Form(""),
    user: User = Depends(capturer),
    db: Session = Depends(get_db),
):
    area = get_area(db, user, area_id)
    from ..services import hazards
    sig = [s for s in signals.split(",") if s]
    if any(s not in hazards.SIGNALS for s in sig):
        raise HTTPException(422, "Señal de campo no reconocida")
    insp = None
    if inspection_id:
        from ..models import Inspection
        insp = db.get(Inspection, inspection_id)
        if insp is None or insp.area_id != area.id:
            raise HTTPException(422, "La inspección no existe o es de otra área")
    if distance not in DISTANCES:
        raise HTTPException(422, "Distancia no válida")
    if relation not in RELATIONS:
        raise HTTPException(422, "La relación con el lugar debe ser habitante o visitante")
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
    record = canonical_record(client_uuid, area.id, captured_at, lat, lon, accuracy, device_sha256, note, relation)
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
        method=capture_method(distance, relation) + (f" · foto para la inspección {insp.code}" if insp else ""),
        notes=note, source_code="manual",
    )
    try:
        obs = add_observation(db, area, user, body, origin="captura_campo", client_uuid=client_uuid,
                              gps_accuracy_m=facc, device_info=device_info[:300], device_record_hash=device_record_hash,
                              integrity_flags=flags, received_at=now, allow_future=True, author_relation=relation)
        rel, digest = storage.save(area.org_id, area.id, content, ext, db=db)
        ev = Evidence(area_id=area.id, observation_id=obs.id, filename=storage.safe_name(file.filename or f"captura{ext}"),
                      content_type=file.content_type, size_bytes=len(content), sha256=digest, storage_path=rel,
                      device_sha256=device_sha256, hash_match=server_sha == device_sha256, created_by=user.id)
        db.add(ev)
        db.flush()
        ledger.record_evidence(db, ev)
        audit(db, user, "captura", obs.id, "recibida", area_id=area.id, hash_coincide=ev.hash_match, marcas=flags)
        if sig:
            hazards.record_signals(db, area, user, obs, sig)
        inspection = None
        if insp is not None:
            from ..services import inspections as insp_svc
            try:
                inspection = {"codigo": insp.code, **insp_svc.attach(db, insp, obs, user)}
            except insp_svc.InspectionError as exc:
                # La foto se guarda igual: nunca se descarta evidencia de campo.
                inspection = {"codigo": insp.code, "error": str(exc)}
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
            "inspeccion": inspection, **result}


# ---------------------------------------------------------------- capturas en «sitio nuevo» (sin área)

GROUP_M = 150      # fotos a menos de esta distancia entre sí forman un mismo sitio
SUGGEST_M = 100    # un área existente a menos de esta distancia se sugiere en lugar de crear otra
HALF_SIDE_M = 50   # polígono propuesto: 100 m de lado como mínimo, 50 m de margen alrededor de las fotos


def _meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from pyproj import Geod
    return Geod(ellps="WGS84").inv(lon1, lat1, lon2, lat2)[2]


@router.post("/field-captures", status_code=201)
async def receive_loose_capture(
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
    distance: str = Form(""),
    relation: str = Form(""),
    user: User = Depends(capturer),
    db: Session = Depends(get_db),
):
    """Foto de un sitio que todavía no es un área. Se verifica igual que una captura normal; el registro
    canónico lleva el área vacía porque el teléfono no conocía ninguna."""
    if not UUID_RE.match(client_uuid):
        raise HTTPException(422, "client_uuid no válido")
    if not HEX64.match(device_sha256) or not HEX64.match(device_record_hash):
        raise HTTPException(422, "Los hashes del dispositivo deben ser SHA-256 en hexadecimal (64 caracteres)")
    if distance not in DISTANCES:
        raise HTTPException(422, "Distancia no válida")
    if relation not in RELATIONS:
        raise HTTPException(422, "La relación con el lugar debe ser habitante o visitante")
    existing = db.scalars(select(LooseCapture).where(LooseCapture.client_uuid == client_uuid)).first()
    if existing is not None:
        return {"duplicado": True, "captura": _loose_out(existing)}
    if db.scalars(select(Observation).where(Observation.client_uuid == client_uuid)).first() is not None:
        raise HTTPException(409, "Ese identificador de captura ya existe en un área")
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
    record = canonical_record(client_uuid, "", captured_at, lat, lon, accuracy, device_sha256, note, relation)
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
    rel, digest = storage.save(user.org_id, "sin-area", content, ext, db=db)
    lc = LooseCapture(org_id=user.org_id, created_by=user.id, client_uuid=client_uuid, captured_at=captured,
                      received_at=now, lat=flat, lon=flon, accuracy_m=facc, distance=distance, note=note,
                      filename=storage.safe_name(file.filename or f"captura{ext}"), content_type=file.content_type,
                      size_bytes=len(content), sha256=digest, storage_path=rel, device_sha256=device_sha256,
                      device_record_hash=device_record_hash, device_info=device_info[:300], integrity_flags=flags,
                      author_relation=relation)
    db.add(lc)
    try:
        db.flush()
        audit(db, user, "captura", lc.id, "recibida_sin_area", hash_coincide=server_sha == device_sha256, marcas=flags)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalars(select(LooseCapture).where(LooseCapture.client_uuid == client_uuid)).first()
        if existing is None:
            raise
        return {"duplicado": True, "captura": _loose_out(existing)}
    return {"duplicado": False, "captura": _loose_out(lc), "hash_coincide": server_sha == device_sha256, "marcas": flags}


def _people(db: Session, ids: set) -> dict:
    from ..models import User as U
    ids = {i for i in ids if i}
    return {u.id: u for u in db.scalars(select(U).where(U.id.in_(ids))).all()} if ids else {}


def person_out(u, contact: bool) -> dict | None:
    """Quién tomó una foto: el nombre para observador y administración; teléfono y correo solo para administración."""
    if u is None:
        return None
    if not contact:
        return {"nombre": u.name}
    return {"nombre": u.name, "correo": u.email, "telefono": u.phone or None,
            "acepta_contacto": bool(u.contact_consent)}


def _loose_out(c: LooseCapture, people: dict | None = None, contact: bool = False) -> dict:
    extra = {"autor": person_out(people.get(c.created_by), contact)} if people is not None else {}
    return {**extra, "id": c.id, "client_uuid": c.client_uuid, "captured_at": c.captured_at.isoformat() + "Z",
            "received_at": c.received_at.isoformat() + "Z", "lat": c.lat, "lon": c.lon, "accuracy_m": c.accuracy_m,
            "distance": c.distance, "note": c.note, "sha256": c.sha256, "hash_match": c.sha256 == c.device_sha256,
            "integrity_flags": c.integrity_flags, "assigned_area_id": c.assigned_area_id,
            "author_relation": c.author_relation}


def _groups(caps: list[LooseCapture]) -> list[list[LooseCapture]]:
    """Agrupa por cercanía (enlace simple): dos fotos a menos de GROUP_M quedan en el mismo sitio."""
    parent = list(range(len(caps)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(caps)):
        for j in range(i + 1, len(caps)):
            if _meters(caps[i].lat, caps[i].lon, caps[j].lat, caps[j].lon) < GROUP_M:
                parent[find(i)] = find(j)
    out: dict[int, list[LooseCapture]] = {}
    for i, c in enumerate(caps):
        out.setdefault(find(i), []).append(c)
    return sorted(out.values(), key=lambda g: min(c.captured_at for c in g))


def proposed_polygon(points: list[tuple[float, float]]) -> dict:
    """Rectángulo que abarca las fotos con 50 m de margen y al menos 100 m de lado. points: (lat, lon)."""
    lat0 = sum(p[0] for p in points) / len(points)
    m_lat = 111_320.0
    m_lon = 111_320.0 * max(0.01, math.cos(math.radians(lat0)))
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    s, n = min(lats) - HALF_SIDE_M / m_lat, max(lats) + HALF_SIDE_M / m_lat
    w, e = min(lons) - HALF_SIDE_M / m_lon, max(lons) + HALF_SIDE_M / m_lon
    r = lambda v: round(v, 6)  # noqa: E731
    return {"type": "Polygon", "coordinates": [[[r(w), r(s)], [r(e), r(s)], [r(e), r(n)], [r(w), r(n)], [r(w), r(s)]]]}


def rank_areas(db: Session, org_id: str, lat: float, lon: float, limit: int | None = None) -> list[dict]:
    """Áreas de la organización ordenadas por distancia al punto. «dentro» si el punto cae en el área;
    «detectada» si cae dentro o a menos de SUGGEST_M, que es cuando el sistema la propone por sí solo."""
    from pyproj import Transformer
    from shapely.geometry import Point, shape
    from shapely.ops import transform as shp_transform

    fwd = Transformer.from_crs(4326, f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m", always_xy=True).transform
    out = []
    for a in db.scalars(select(Area).where(Area.org_id == org_id, Area.archived.is_(False))).all():
        try:
            g = shp_transform(fwd, shape(a.geometry))
        except Exception:  # noqa: BLE001 - geometría dañada: no se ofrece
            continue
        d = g.distance(Point(0, 0))
        out.append({"id": a.id, "code": a.code, "name": a.name, "domain": a.domain,
                    "distancia_m": round(d, 1), "dentro": d == 0, "detectada": d <= SUGGEST_M})
    out.sort(key=lambda x: x["distancia_m"])
    return out[:limit] if limit else out


def _nearest_area(db: Session, org_id: str, lat: float, lon: float) -> dict | None:
    r = rank_areas(db, org_id, lat, lon, limit=1)
    if not r or not r[0]["detectada"]:
        return None
    return {k: r[0][k] for k in ("id", "code", "name", "distancia_m", "dentro")}


@router.get("/field-captures/loose")
def list_loose(user: User = Depends(current_user), db: Session = Depends(get_db)):
    caps = db.scalars(select(LooseCapture).where(LooseCapture.org_id == user.org_id,
                                                 LooseCapture.assigned_area_id.is_(None))
                      .order_by(LooseCapture.captured_at)).all()
    groups = []
    people = _people(db, {c.created_by for c in caps}) if sees_people(user) else None
    for g in _groups(list(caps)):
        lat = sum(c.lat for c in g) / len(g)
        lon = sum(c.lon for c in g) / len(g)
        groups.append({"capturas": [_loose_out(c, people, sees_contact(user)) for c in g], "centro": [round(lon, 6), round(lat, 6)],
                       "poligono_propuesto": proposed_polygon([(c.lat, c.lon) for c in g]),
                       "area_cercana": _nearest_area(db, user.org_id, lat, lon),
                       "areas": rank_areas(db, user.org_id, lat, lon)})
    return {"grupos": groups, "total": len(caps), "agrupar_m": GROUP_M, "sugerir_m": SUGGEST_M}


@router.get("/field-captures/loose/{cap_id}/file")
def loose_file(cap_id: str, vista: bool = False, mini: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(LooseCapture, cap_id)
    if c is None or c.org_id != user.org_id:
        raise HTTPException(404, "Captura no encontrada")
    data = storage.read(c.storage_path)
    if data is None:
        raise HTTPException(404, "El archivo de la captura no está disponible")
    if vista or mini:
        body, ctype = preview.for_browser(data, c.content_type, c.sha256, mini=mini)
        return Response(body, media_type=ctype, headers={"Cache-Control": "private, max-age=86400"})
    return Response(data, media_type=c.content_type)


class AssignIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    area_id: str


@router.post("/field-captures/loose/assign")
def assign_loose(body: AssignIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Convierte capturas de «sitio nuevo» en observaciones del área. Se conservan hora de captura, hora de
    recepción, hashes del teléfono y marcas de integridad; la evidencia entra al registro encadenado del área."""
    area = get_area(db, user, body.area_id)
    caps = [db.get(LooseCapture, i) for i in dict.fromkeys(body.ids)]
    if any(c is None or c.org_id != user.org_id for c in caps):
        raise HTTPException(404, "Alguna captura no existe")
    if any(c.assigned_area_id for c in caps):
        raise HTTPException(409, "Alguna captura ya fue asignada a un área")
    made = []
    for c in sorted(caps, key=lambda x: x.captured_at):
        obs = add_observation(
            db, area, user,
            ObservationIn(kind="captura_campo", variable="foto_campo", acquisition_date=c.captured_at,
                          geometry={"type": "Point", "coordinates": [c.lon, c.lat]}, quality="aceptable",
                          nature="observacion_original", source_code="manual", notes=c.note,
                          method=capture_method(c.distance, c.author_relation) + " · tomada como «sitio nuevo» y asignada después al área"),
            origin="captura_campo", client_uuid=c.client_uuid, gps_accuracy_m=c.accuracy_m, device_info=c.device_info,
            device_record_hash=c.device_record_hash, integrity_flags=c.integrity_flags, received_at=c.received_at,
            allow_future=True, author_relation=c.author_relation)
        obs.created_by = c.created_by  # la autoría es de quien tomó la foto, no de quien la asignó
        ev = Evidence(area_id=area.id, observation_id=obs.id, filename=c.filename, content_type=c.content_type,
                      size_bytes=c.size_bytes, sha256=c.sha256, storage_path=c.storage_path,
                      device_sha256=c.device_sha256, hash_match=c.sha256 == c.device_sha256, created_by=user.id)
        db.add(ev)
        db.flush()
        ledger.record_evidence(db, ev)
        c.assigned_area_id, c.assigned_observation_id, c.assigned_at = area.id, obs.id, utcnow()
        audit(db, user, "captura", obs.id, "asignada_a_area", area_id=area.id, captura_sin_area=c.id)
        made.append(obs)
    result = _reanalyse(db, area, user, "captura_campo")
    db.commit()
    return {"asignadas": len(made), "observaciones": [o.id for o in made], **result}
