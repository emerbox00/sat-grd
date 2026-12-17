"""Registro encadenado de hashes por área.

Regla: hash_n = SHA-256( hash_(n-1) + "\\n" + contenido_n ), con hash_0 = 64 ceros.
`contenido` es JSON canónico (claves ordenadas, sin espacios, UTF-8) guardado
como texto. Quien verifica resume ese mismo texto; no necesita reconstruirlo.

Lo que la cadena permite detectar: que se haya cambiado, borrado, insertado o
reordenado una entrada después de registrada. Lo que no permite detectar por sí
sola: que quien controla el servidor rehaga toda la cadena. Para eso está la
firma del expediente (y, en el futuro, el sellado de tiempo por un tercero).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Area, Evidence, LedgerEntry, Observation, utcnow

GENESIS = "0" * 64
FORMAT = "satgrd-registro/1"


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=_default)


def _default(v):
    if isinstance(v, datetime):
        return iso(v)
    raise TypeError(f"No serializable: {type(v)}")


def iso(dt: datetime | None) -> str | None:
    """UTC con sufijo Z y precisión de milisegundos (igual que JavaScript)."""
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def entry_hash(prev_hash: str, payload: str) -> str:
    return hashlib.sha256(f"{prev_hash}\n{payload}".encode("utf-8")).hexdigest()


def _lock_area(db: Session, area_id: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(Area.id).where(Area.id == area_id).with_for_update())


def append(db: Session, area_id: str, entry_type: str, payload: dict, observation_id: str | None = None,
           evidence_id: str | None = None) -> LedgerEntry:
    _lock_area(db, area_id)
    db.flush()
    last = db.scalars(select(LedgerEntry).where(LedgerEntry.area_id == area_id)
                      .order_by(LedgerEntry.seq.desc()).limit(1)).first()
    seq = (last.seq + 1) if last else 1
    prev = last.entry_hash if last else GENESIS
    body = canonical({"formato": FORMAT, "secuencia": seq, "tipo": entry_type, **payload})
    e = LedgerEntry(area_id=area_id, seq=seq, entry_type=entry_type, observation_id=observation_id,
                    evidence_id=evidence_id, payload=body, prev_hash=prev, entry_hash=entry_hash(prev, body))
    db.add(e)
    db.flush()
    return e


def area_payload(a: Area) -> dict:
    p = {"area_id": a.id, "codigo": a.code, "nombre": a.name, "dominio": a.domain, "geometria": a.geometry,
         "crs": a.crs, "simulada": a.is_simulated}
    if a.hazards:  # solo cuando hay: los registros anteriores a las amenazas no cambian
        p["amenazas"] = list(a.hazards)
    return p


def observation_payload(o: Observation) -> dict:
    return {
        "observacion_id": o.id, "version": o.version, "reemplaza_a": o.supersedes_id,
        "tipo_observacion": o.kind, "variable": o.variable, "valor": o.value, "unidad": o.unit,
        "incertidumbre": o.uncertainty, "geometria": o.geometry, "fecha_captura": iso(o.acquisition_date),
        "fecha_recepcion": iso(o.received_at), "origen": o.origin, "fuente": o.source.code if o.source else None,
        "calidad": o.quality, "naturaleza": o.nature, "metodo": o.method, "notas": o.notes,
        "gps_precision_m": o.gps_accuracy_m, "hash_registro_dispositivo": o.device_record_hash,
        "marcas_integridad": list(o.integrity_flags or []), "simulada": o.is_simulated,
        # Solo si se declaró: así las entradas anteriores conservan su contenido y su hash.
        **({"relacion_autor": o.author_relation} if getattr(o, "author_relation", "") else {}),
        **({"detalles": o.details} if getattr(o, "details", None) else {}),
    }


def evidence_payload(ev: Evidence) -> dict:
    return {"evidencia_id": ev.id, "observacion_id": ev.observation_id, "archivo": ev.filename,
            "tipo_mime": ev.content_type, "bytes": ev.size_bytes, "sha256": ev.sha256,
            "sha256_dispositivo": ev.device_sha256, "hash_coincide": ev.hash_match,
            "fecha_recepcion": iso(ev.created_at)}


def record_area(db: Session, area: Area, entry_type: str = "area_creada") -> LedgerEntry:
    return append(db, area.id, entry_type, {"area": area_payload(area)})


def record_observation(db: Session, o: Observation) -> LedgerEntry:
    db.flush()
    db.refresh(o, ["source"])
    return append(db, o.area_id, "observacion", {"observacion": observation_payload(o)}, observation_id=o.id)


def record_evidence(db: Session, ev: Evidence) -> LedgerEntry:
    db.flush()
    return append(db, ev.area_id, "evidencia", {"evidencia": evidence_payload(ev)},
                  observation_id=ev.observation_id, evidence_id=ev.id)


def entries(db: Session, area_id: str) -> list[LedgerEntry]:
    return list(db.scalars(select(LedgerEntry).where(LedgerEntry.area_id == area_id).order_by(LedgerEntry.seq)))


def verify(items: list[dict]) -> list[str]:
    """Verifica una cadena serializada [{secuencia, contenido, hash_anterior, hash}]. Devuelve problemas."""
    problems, prev = [], GENESIS
    for i, it in enumerate(items, start=1):
        if it["secuencia"] != i:
            problems.append(f"Entrada {i}: la secuencia dice {it['secuencia']} (falta o sobra una entrada)")
        if it["hash_anterior"] != prev:
            problems.append(f"Entrada {i}: no enlaza con la entrada anterior")
        if entry_hash(it["hash_anterior"], it["contenido"]) != it["hash"]:
            problems.append(f"Entrada {i}: su contenido no corresponde a su hash (fue modificado)")
        prev = it["hash"]
    return problems


def backfill(db: Session) -> int:
    """Registra en la cadena áreas, observaciones y evidencias anteriores a ella (marcadas como retroactivas)."""
    n = 0
    for area in db.scalars(select(Area)).all():
        if db.scalar(select(func.count()).select_from(LedgerEntry).where(LedgerEntry.area_id == area.id)):
            continue
        append(db, area.id, "area_creada", {"area": area_payload(area), "registro_retroactivo": True})
        obs = db.scalars(select(Observation).where(Observation.area_id == area.id)
                         .order_by(Observation.created_at)).all()
        for o in obs:
            append(db, area.id, "observacion", {"observacion": observation_payload(o), "registro_retroactivo": True},
                   observation_id=o.id)
            for ev in o.evidence:
                append(db, area.id, "evidencia", {"evidencia": evidence_payload(ev), "registro_retroactivo": True},
                       observation_id=o.id, evidence_id=ev.id)
        n += 1
    return n


def now_iso() -> str:
    return iso(utcnow())
