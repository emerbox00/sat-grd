"""Expediente verificable de un área (formato abierto JSON + PDF + ZIP con evidencias)."""
from __future__ import annotations

import hashlib
import json
import threading
import zipfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Area, Evidence, Observation
from . import ledger, signing, storage

FORMAT = "satgrd-expediente"
FORMAT_VERSION = "1.6"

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
    "El sello de tiempo de OpenTimestamps (expediente.json.ots) prueba que expediente.json existía, tal como está, en la "
    "fecha del bloque de Bitcoin que lo confirma. Mientras está pendiente (unas horas después de emitido) solo prueba que "
    "se envió a los calendarios públicos. No prueba que los hechos registrados sean ciertos, solo que el expediente no "
    "se rehízo después de esa fecha.",
    "Los sellos de la cadena (sellos_cadena) prueban que los registros 1 a n ya existían, tal como están, en la fecha del "
    "bloque de Bitcoin que confirma cada sello. Los registros posteriores al último sello confirmado solo quedan "
    "protegidos por la firma y por el sello del expediente. Quien controla el servidor podría quitar los sellos de un "
    "expediente nuevo; por eso conviene guardar o publicar copias de expedientes anteriores, que los conservan.",
    "El timelapse está hecho solo con imágenes registradas en la cadena; no añade datos ni interpola entre fechas.",
    "Las cifras de exposición vienen de OpenStreetMap, que lo construyen voluntarios: son un mínimo, no un censo.",
    "Los registros marcados como simulados son datos de ejemplo y no describen hechos reales.",
]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest(area_id: str, generated: str, n: int, head: str, presentation_sha: str | None = None,
             version: str = FORMAT_VERSION) -> str:
    """Texto que se firma. Desde 1.1 incluye el SHA-256 de la presentación, así que también queda firmada."""
    base = f"{FORMAT}/{version}\narea:{area_id}\ngenerado:{generated}\nentradas:{n}\ncabeza:{head}"
    return base if version == "1.0" else f"{base}\npresentacion:{presentation_sha}"


def presentation(db: Session, area: Area, timelapse: dict | None = None) -> dict:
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
    from .. import geo
    from . import dossier

    place = dossier.place_name(db, area)
    expo = dossier.exposure(db, area)
    part = dossier.participation(list(obs))
    metrics = geo.geodesic_metrics(geo.parse_geometry(area.geometry))
    c = geo.parse_geometry(area.geometry).centroid
    from . import narrative

    resumen = dossier.summary(area, list(obs), coast, list(alerts), place, part, expo)
    return {
        "resumen": resumen,
        "informe": narrative.build(db, area, coast, resumen["comparaciones"], with_coast=False),
        "redaccion_humana": ({"texto": area.report_note, "autor": area.report_note_by,
                              "fecha": ledger.iso(area.report_note_at),
                              "nota": "Escrito por una persona. No sale de las reglas del sistema."}
                             if area.report_note else None),
        "eventos_ocurridos": _events(db, area),
        "identificacion": {"lugar": place, "pais": area.country or None, "localizacion_administrativa": area.admin_location or None,
                           "centro": {"lat": round(c.y, 6), "lon": round(c.x, 6)},
                           "superficie_ha": round(metrics["area_m2"] / 10000, 2) if metrics["area_m2"] else None,
                           "longitud_m": round(metrics["length_m"]) if metrics["length_m"] else None,
                           "tipo_geometria": area.geometry.get("type"), "categoria": area.domain,
                           "amenazas": _hazard_names(area),
                           "tipo_observacion": area.observation_type or None, "finalidad": area.purpose or None,
                           "creada": ledger.iso(area.created_at)},
        "exposicion": expo,
        "contexto": dossier.context(db, area),
        "participacion": part,
        "fuentes": dossier.sources(db, list(obs)),
        "programa": dossier.software(),
        "solicitud": area.petition or None,
        "imagenes": images, "nubosidad_pct": cloud, "validas": valid, "linea_costa": coast,
        "alertas": [{"id": a.id, "codigo": a.code, "titulo": a.title, "nivel": a.level, "estado": a.status,
                     "tipo": a.alert_type, "descripcion": a.description, "valor": a.observed_value,
                     "umbral": a.threshold, "referencia": a.reference_value, "unidad": a.unit,
                     "confianza": a.confidence, "accion_recomendada": a.recommended_action,
                     "creada": ledger.iso(a.created_at)} for a in alerts],
        "timelapse": timelapse,
        "inspecciones": inspections_summary(db, area),
        "nota": "Generada por el servidor al emitir el expediente y cubierta por la firma. Las fotos, valores y "
                "geometrías salen de la cadena de registros.",
    }


def inspections_summary(db: Session, area: Area) -> list[dict]:
    from ..models import Inspection
    rows = db.scalars(select(Inspection).where(Inspection.area_id == area.id).order_by(Inspection.created_at)).all()
    return [{"codigo": i.code, "alerta": i.alert.code if i.alert else None, "estado": i.status,
             "resultado": i.outcome or None, "comentario": i.outcome_comment or None,
             "punto": {"lat": i.lat, "lon": i.lon}, "radio_m": i.radius_m, "fotos": list(i.observation_ids or []),
             "solicitada": ledger.iso(i.created_at), "cerrada": ledger.iso(i.closed_at)} for i in rows]


def timelapse_for(db: Session, area: Area):
    """GIF del área para el expediente, o None si no hay al menos dos imágenes de satélite."""
    from . import timelapse
    try:
        return timelapse.build(db, area, "gif")
    except timelapse.TimelapseError:
        return None


def build(db: Session, area: Area, role: str, tl=None) -> dict:
    """`tl` es el resultado de timelapse.build (o None). Su hash y sus cuadros quedan en la presentación firmada."""
    from . import anchors, timelapse

    items = ledger.entries(db, area.id)
    chain = [{"secuencia": e.seq, "tipo": e.entry_type, "contenido": e.payload, "hash_anterior": e.prev_hash,
              "hash": e.entry_hash} for e in items]
    head = items[-1].entry_hash if items else ledger.GENESIS
    generated = ledger.now_iso()
    pres = ledger.canonical(presentation(db, area, timelapse.describe(tl, area) if tl else None))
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
            "metodo": o.method, "incertidumbre": o.uncertainty, "nubosidad_pct": o.cloud_cover_pct,
            "relacion_autor": o.author_relation or None,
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
        "sellos_cadena": [anchors.to_doc(a) for a in anchors.anchors_for(db, area.id)],
        "nota_sellos_cadena": "Cada sello prueba con OpenTimestamps que la cabeza de la cadena (registro «secuencia», hash "
                              "«cabeza») ya existía en la fecha del bloque de Bitcoin que lo confirma. El archivo que se "
                              "sella es «texto»; compruébelo en https://opentimestamps.org con los archivos de la carpeta "
                              "sellos/ del ZIP.",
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
    from . import anchors
    seals = [anchors.check(ch, doc["area"]["id"], s) for s in doc.get("sellos_cadena") or []]
    tl_ok = None
    tl = (json.loads(pres).get("timelapse") if isinstance(pres, str) else None) or None
    if tl and files:
        name = tl["archivo"].split("/")[-1]
        if name in files:
            tl_ok = _sha(files[name]) == tl["sha256"] and all(c["evidencia_sha256"] in registered for c in tl["cuadros"])
    return {"cadena_ok": not problems, "problemas": problems, "firma_ok": sig_ok, "archivos": file_results,
            "evidencias_registradas": len(registered), "sellos_cadena": seals, "timelapse_ok": tl_ok}


def json_bytes(doc: dict) -> bytes:
    return json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")


# Un expediente a la vez: armarlo ocupa buena parte de la memoria del servidor gratuito (512 MB).
ONE = threading.Lock()


def free_memory() -> None:
    """Devuelve al sistema la memoria liberada (glibc la retiene); en otros sistemas no hace nada."""
    import ctypes
    import gc

    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def write_zip(dest: Path, db: Session, area: Area, role: str, pdf: bytes, doc: dict | None = None,
              ots: bytes | None = None, tl=None) -> None:
    """ZIP con expediente.json, su sello de tiempo, el PDF, los datos en CSV y GeoJSON, las evidencias, los sellos
    de la cadena y el timelapse (si `tl` se pasó también a `build`). Se escribe en disco, no en memoria."""
    import base64

    from . import datasets as ds

    doc = doc or build(db, area, role, tl)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("expediente.json", json_bytes(doc))
        if ots:
            z.writestr("expediente.json.ots", ots)
        z.writestr("expediente.pdf", pdf)
        z.writestr("datos/observaciones.csv", ds.to_csv(ds.observation_rows(db, area)))
        z.writestr("datos/indicadores.csv", ds.to_csv(ds.indicator_rows(db, area)))
        z.writestr("datos/alertas.csv", ds.to_csv(ds.alert_rows(db, area)))
        z.writestr("datos/area.geojson", json.dumps(ds.geojson(db, area), ensure_ascii=False))
        evs = db.scalars(select(Evidence).where(Evidence.area_id == area.id)).all()
        for ev in evs:
            content = storage.read(ev.storage_path)
            if content is not None:
                z.writestr(f"evidencias/{ev.sha256[:12]}_{storage.safe_name(ev.filename)}", content)
        for s_ in doc.get("sellos_cadena") or []:
            z.writestr(f"sellos/cadena-{s_['secuencia']:06d}.txt", s_["texto"])
            z.writestr(f"sellos/cadena-{s_['secuencia']:06d}.txt.ots", base64.b64decode(s_["ots_b64"]))
        if tl is not None:
            z.writestr(f"timelapse/timelapse_{area.code}.{tl.fmt}", tl.data)
        z.writestr("LEEME.txt", (
            f"Expediente SAT-GRD del área {area.code} ({area.name}).\n\n"
            "Para comprobarlo, abra el verificador público y cargue este ZIP completo (o expediente.json y los "
            f"archivos de la carpeta evidencias):\n{settings.verifier_url}\n\n"
            "El verificador trabaja en su navegador: los archivos no se envían a ningún servidor.\n\n"
            "Sello de tiempo: cargue expediente.json y expediente.json.ots en https://opentimestamps.org para comprobar "
            "la fecha en Bitcoin sin depender de SAT-GRD.\n\n"
            "Sellos de la cadena: cada par sellos/cadena-NNNNNN.txt y .txt.ots prueba que los registros 1 a NNNNNN ya "
            "existían en la fecha del bloque de Bitcoin que lo confirma. También se comprueban en "
            "https://opentimestamps.org.\n\n"
            "Timelapse: carpeta timelapse/. Su SHA-256 y el de cada imagen que lo forma están en la presentación "
            "firmada; el verificador los comprueba si carga el ZIP completo.\n\n"
            "Datos para volver a calcular: carpeta datos/ (CSV y GeoJSON).\n\n"
            "Límites:\n- " + "\n- ".join(LIMITS) + "\n"))


def _events(db: Session, area: Area) -> list[dict]:
    """Eventos confirmados del área (comunidad o UNGRD). Los descartados y los propuestos no se incluyen."""
    from ..models import DisasterEvent

    rows = db.scalars(select(DisasterEvent).where(DisasterEvent.area_id == area.id, DisasterEvent.status == "confirmado")
                      .order_by(DisasterEvent.occurred_on)).all()
    return [{"fecha": e.occurred_on.isoformat(), "tipo": e.kind, "origen": e.origin, "descripcion": e.description,
             "personas": e.people, "familias": e.families, "fallecidos": e.deaths,
             "viviendas_destruidas": e.houses_destroyed, "viviendas_averiadas": e.houses_damaged,
             "codigo_externo": e.external_code or None} for e in rows]


def _hazard_names(area) -> list[str]:
    from .amenazas import index

    idx = index()
    return [idx[c]["nombre"] for c in (area.hazards or []) if c in idx]
