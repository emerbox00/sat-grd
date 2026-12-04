"""Expediente verificable de un área (formato abierto JSON + PDF + ZIP con evidencias)."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, Evidence, Observation
from . import ledger, signing, storage

FORMAT = "satgrd-expediente"
FORMAT_VERSION = "1.1"

LIMITS = [
    "Un hash SHA-256 que coincide demuestra que el archivo es idéntico, bit a bit, al que se registró. "
    "No demuestra quién tomó la foto, ni que muestre lo que dice la nota.",
    "La ubicación GPS y la hora de captura las declara el teléfono. Este expediente no prueba que sean verdaderas: "
    "un teléfono puede tener la hora mal configurada o recibir una ubicación falsa.",
    "El hash calculado en el teléfono prueba que el archivo no cambió entre ese cálculo y su llegada al servidor. "
    "Quien controla el teléfono podía cambiar la foto antes de calcularlo.",
    "La fecha de recepción la asigna el servidor. A partir de ese momento, la cadena de registros permite detectar "
    "cualquier cambio, borrado, inserción o reordenamiento posterior.",
    "La firma digital demuestra que el expediente lo emitió la instancia dueña de la clave pública indicada y que no se "
    "editó después. Compare la huella de la clave con la publicada por la organización por un canal independiente.",
    "Sin un sellado de tiempo de un tercero independiente, el administrador del servidor podría rehacer toda la cadena "
    "antes de emitir un expediente. El sellado externo está previsto para una fase posterior.",
    "Los registros marcados como simulados son datos de demostración y no describen hechos reales.",
]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest(area_id: str, generated: str, n: int, head: str, presentation_sha: str | None = None,
             version: str = FORMAT_VERSION) -> str:
    """Texto que se firma. Desde 1.1 incluye el SHA-256 de la presentación, así que también queda firmada."""
    base = f"{FORMAT}/{version}\narea:{area_id}\ngenerado:{generated}\nentradas:{n}\ncabeza:{head}"
    return base if version == "1.0" else f"{base}\npresentacion:{presentation_sha}"


def presentation(db: Session, area: Area) -> dict:
    """Lo que hace falta para mostrar el expediente como en OBSERVAR y que no está en la cadena: dónde va cada
    imagen sobre el mapa, el análisis de la orilla por perfiles y las alertas. Se firma junto con la cadena."""
    from ..models import Alert
    from . import shoreline
    from .indicators import is_valid

    obs = db.scalars(select(Observation).where(Observation.area_id == area.id)
                     .order_by(Observation.acquisition_date)).all()
    images = {o.id: o.image_bounds for o in obs if o.image_bounds}
    cloud = {o.id: o.cloud_cover_pct for o in obs if o.cloud_cover_pct is not None}
    valid = {o.id: is_valid(o)[0] for o in obs}
    lines = [(o.acquisition_date.isoformat(), o.id, o.geometry) for o in obs
             if o.variable == "linea_costa" and not o.superseded and o.geometry
             and o.geometry.get("type") == "LineString" and valid[o.id]]
    coast = None
    if lines:
        try:
            coast = shoreline.analyze(lines)
        except Exception as exc:  # noqa: BLE001 - sin relieve el análisis sigue sin signo
            coast = {"estado": "error", "series": [], "limitaciones": f"No se pudo calcular: {exc}"}
    alerts = db.scalars(select(Alert).where(Alert.area_id == area.id).order_by(Alert.created_at)).all()
    return {
        "imagenes": images, "nubosidad_pct": cloud, "validas": valid, "linea_costa": coast,
        "alertas": [{"id": a.id, "codigo": a.code, "titulo": a.title, "nivel": a.level, "estado": a.status,
                     "creada": ledger.iso(a.created_at)} for a in alerts],
        "nota": "Generada por el servidor al emitir el expediente y cubierta por la firma. Las fotos, valores y "
                "geometrías salen de la cadena de registros.",
    }


def build(db: Session, area: Area, role: str) -> dict:
    items = ledger.entries(db, area.id)
    chain = [{"secuencia": e.seq, "tipo": e.entry_type, "contenido": e.payload, "hash_anterior": e.prev_hash,
              "hash": e.entry_hash} for e in items]
    head = items[-1].entry_hash if items else ledger.GENESIS
    generated = ledger.now_iso()
    pres = ledger.canonical(presentation(db, area))
    msg = manifest(area.id, generated, len(chain), head, _sha(pres.encode("utf-8")))
    obs = db.scalars(select(Observation).where(Observation.area_id == area.id)
                     .order_by(Observation.acquisition_date, Observation.version)).all()
    summary = []
    for o in obs:
        summary.append({
            "observacion_id": o.id, "version": o.version, "reemplaza_a": o.supersedes_id, "reemplazada": o.superseded,
            "tipo": o.kind, "variable": o.variable, "valor": o.value, "unidad": o.unit, "origen": o.origin,
            "fecha_captura": ledger.iso(o.acquisition_date), "fecha_recepcion": ledger.iso(o.received_at),
            "ubicacion": o.geometry, "gps_precision_m": o.gps_accuracy_m, "notas": o.notes,
            "marcas_integridad": o.integrity_flags or [], "simulada": o.is_simulated,
            "evidencias": [{"archivo": e.filename, "sha256": e.sha256, "sha256_dispositivo": e.device_sha256,
                            "hash_coincide": e.hash_match, "bytes": e.size_bytes} for e in o.evidence],
        })
    return {
        "formato": FORMAT, "version_formato": FORMAT_VERSION, "generado_en": generated,
        "generado_por_rol": role,
        "instancia": {"nombre": settings.instance_name, "url": settings.public_url},
        "verificador": settings.verifier_url,
        "area": {"id": area.id, "codigo": area.code, "nombre": area.name, "dominio": area.domain,
                 "geometria": area.geometry, "crs": area.crs, "simulada": area.is_simulated},
        "cadena": {"algoritmo": "SHA-256", "regla": "hash = SHA-256(hash_anterior + '\\n' + contenido); "
                   "la primera entrada enlaza con 64 ceros", "genesis": ledger.GENESIS, "total": len(chain),
                   "cabeza": head, "entradas": chain},
        "firma": {"algoritmo": "Ed25519", "clave_publica": signing.public_key_b64(), "huella": signing.fingerprint(),
                  "mensaje": msg, "firma": signing.sign(msg)},
        "presentacion": pres,
        "nota_presentacion": "Texto JSON canónico. Su SHA-256 va en el mensaje firmado (línea «presentacion:»).",
        "observaciones": summary,
        "nota_observaciones": "Resumen legible. El verificador no lo usa: reconstruye todo desde la cadena firmada.",
        "limites": LIMITS,
        "licencia": "Datos y formato del expediente: CC BY 4.0",
    }


def verify_dict(doc: dict, files: dict[str, bytes] | None = None) -> dict:
    """Verificación de referencia en Python (la misma lógica que el verificador web)."""
    ch = doc["cadena"]["entradas"]
    problems = ledger.verify(ch)
    head = ch[-1]["hash"] if ch else ledger.GENESIS
    f = doc["firma"]
    version = doc.get("version_formato", "1.0")
    pres = doc.get("presentacion")
    expected = manifest(doc["area"]["id"], doc["generado_en"], len(ch), head,
                        _sha(pres.encode("utf-8")) if isinstance(pres, str) else None, version)
    sig_ok = f["mensaje"] == expected and signing.verify(f["mensaje"], f["firma"], f["clave_publica"])
    registered = {}
    for it in ch:
        c = json.loads(it["contenido"])
        if c.get("tipo") == "evidencia":
            registered[c["evidencia"]["sha256"]] = c["evidencia"]
    file_results = {}
    for name, data in (files or {}).items():
        h = _sha(data)
        file_results[name] = {"sha256": h, "registrado": h in registered}
    return {"cadena_ok": not problems, "problemas": problems, "firma_ok": sig_ok, "archivos": file_results,
            "evidencias_registradas": len(registered)}


def build_zip(db: Session, area: Area, role: str, pdf: bytes, doc: dict | None = None) -> bytes:
    """ZIP con expediente.json, el PDF y las evidencias. Si se da `doc`, el PDF y el JSON son el mismo expediente."""
    doc = doc or build(db, area, role)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("expediente.json", json.dumps(doc, ensure_ascii=False, indent=2))
        z.writestr("expediente.pdf", pdf)
        evs = db.scalars(select(Evidence).where(Evidence.area_id == area.id)).all()
        for ev in evs:
            content = storage.read(ev.storage_path)
            if content is not None:
                z.writestr(f"evidencias/{ev.sha256[:12]}_{storage.safe_name(ev.filename)}", content)
        z.writestr("LEEME.txt", (
            f"Expediente SAT-GRD del área {area.code} ({area.name}).\n\n"
            "Para comprobarlo, abra el verificador público y cargue este ZIP completo (o expediente.json y los "
            f"archivos de la carpeta evidencias):\n{settings.verifier_url}\n\n"
            "El verificador trabaja en su navegador: los archivos no se envían a ningún servidor.\n\n"
            "Límites:\n- " + "\n- ".join(LIMITS) + "\n"))
    return buf.getvalue()
