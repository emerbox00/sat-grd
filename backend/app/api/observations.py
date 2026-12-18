from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo
from ..db import get_db
from ..models import Area, DataSource, Evidence, Observation, User, utcnow
from ..schemas import ObservationIn, ObservationOut
from ..security import current_user, writer
from ..services import ledger, preview, storage
from ..services.alerts import evaluate_rules
from ..services.audit import audit
from ..services.indicators import run_analysis
from .common import get_area, hidden_photo, obs_out

router = APIRouter(tags=["observaciones"])


def _source(db: Session, code: str) -> DataSource:
    src = db.scalars(select(DataSource).where(DataSource.code == code)).first()
    if src is None:
        raise HTTPException(422, f"Fuente de datos desconocida: {code}")
    return src


def _validate_obs(body: ObservationIn, allow_future: bool = False) -> None:
    if body.geometry is not None:
        try:
            geo.parse_geometry(body.geometry)
        except geo.GeometryError as exc:
            raise HTTPException(422, f"Geometría de la observación: {exc}") from exc
    if body.kind in ("medicion", "sensor", "inspeccion") and body.value is None and body.geometry is None:
        raise HTTPException(422, "Una medición, inspección o lectura de sensor necesita un valor o una geometría")
    if body.kind == "geometria" and body.geometry is None:
        raise HTTPException(422, "Una observación de tipo geometría necesita 'geometry'")
    if not allow_future and body.acquisition_date > utcnow():
        raise HTTPException(422, "La fecha de adquisición no puede ser futura")


def _reanalyse(db: Session, area: Area, user: User, trigger: str) -> dict:
    run = run_analysis(db, area, trigger, user.id)
    alerts = evaluate_rules(db, area, run, user.name)
    return {"analysis_run_id": run.id, "alerts": [{"id": a.id, "code": a.code, "level": a.level, "status": a.status}
                                                    for a in alerts]}


def add_observation(db: Session, area: Area, user: User, body: ObservationIn, simulated: bool = False,
                    supersedes: Observation | None = None, origin: str = "web", allow_future: bool = False,
                    **extra) -> Observation:
    _validate_obs(body, allow_future)
    src = _source(db, body.source_code)
    data = body.model_dump(exclude={"source_code"})
    if data["geometry"] and data["geometry"].get("type") == "Feature":
        data["geometry"] = data["geometry"]["geometry"]
    obs = Observation(area_id=area.id, source_id=src.id, created_by=user.id, is_simulated=simulated, origin=origin,
                      **data, **extra)
    if supersedes is not None:
        obs.version = supersedes.version + 1
        obs.supersedes_id = supersedes.id
        supersedes.superseded = True
    db.add(obs)
    db.flush()
    if src.last_acquisition_date is None or obs.acquisition_date > src.last_acquisition_date:
        src.last_acquisition_date = obs.acquisition_date
    ledger.record_observation(db, obs)
    audit(db, user, "observacion", obs.id, "corregida" if supersedes else "registrada", area_id=area.id,
          variable=obs.variable, valor=obs.value, fecha_adquisicion=obs.acquisition_date,
          reemplaza=supersedes.id if supersedes else None)
    return obs


@router.get("/areas/{area_id}/observations", response_model=list[ObservationOut])
def list_obs(area_id: str, include_superseded: bool = False, variable: str | None = None,
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    stmt = select(Observation).where(Observation.area_id == area.id)
    if not include_superseded:
        stmt = stmt.where(Observation.superseded.is_(False))
    if variable:
        stmt = stmt.where(Observation.variable == variable)
    return [obs_out(o) for o in db.scalars(stmt.order_by(Observation.acquisition_date)).all()
            if not hidden_photo(db, user, area, o)]


@router.post("/areas/{area_id}/observations", status_code=201)
def create_obs(area_id: str, body: ObservationIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    area = get_area(db, user, area_id)
    obs = add_observation(db, area, user, body)
    result = _reanalyse(db, area, user, "nueva_observacion")
    db.commit()
    db.refresh(obs)
    return {"observation": obs_out(obs), **result}


@router.post("/observations/{obs_id}/correct", status_code=201)
def correct_obs(obs_id: str, body: ObservationIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Corrige una observación creando una versión nueva; la original se conserva."""
    old = db.get(Observation, obs_id)
    if old is None:
        raise HTTPException(404, "Observación no encontrada")
    area = get_area(db, user, old.area_id)
    if old.superseded:
        raise HTTPException(409, "Esta versión ya fue reemplazada; corrija la versión vigente")
    obs = add_observation(db, area, user, body, supersedes=old, origin=old.origin)
    bl = dict(area.baseline or {})
    if bl.get(old.variable) == old.id:
        bl[old.variable] = obs.id
        area.baseline = bl
    result = _reanalyse(db, area, user, "correccion_observacion")
    db.commit()
    db.refresh(obs)
    return {"observation": obs_out(obs), **result}


@router.post("/observations/{obs_id}/evidence", status_code=201)
async def upload_evidence(obs_id: str, file: UploadFile = File(...), user: User = Depends(writer),
                          db: Session = Depends(get_db)):
    obs = db.get(Observation, obs_id)
    if obs is None:
        raise HTTPException(404, "Observación no encontrada")
    area = get_area(db, user, obs.area_id)
    content = await file.read()
    try:
        ext = storage.validate(content, file.content_type or "")
    except storage.UploadError as exc:
        raise HTTPException(422, str(exc)) from exc
    rel, digest = storage.save(area.org_id, area.id, content, ext, db=db)
    ev = Evidence(area_id=area.id, observation_id=obs.id, filename=storage.safe_name(file.filename or ""),
                  content_type=file.content_type, size_bytes=len(content), sha256=digest, storage_path=rel,
                  created_by=user.id)
    db.add(ev)
    db.flush()
    ledger.record_evidence(db, ev)
    audit(db, user, "evidencia", ev.id, "cargada", area_id=area.id, archivo=ev.filename, sha256=digest)
    db.commit()
    return {"id": ev.id, "filename": ev.filename, "sha256": digest, "size_bytes": ev.size_bytes}


@router.get("/evidence/{ev_id}/file")
def download_evidence(ev_id: str, vista: bool = False, mini: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Con vista=1 devuelve una copia que el navegador puede mostrar (las HEIC de iPhone pasan a JPEG).
    Sin vista, el archivo original, el mismo cuya huella queda en el registro."""
    ev = db.get(Evidence, ev_id)
    if ev is None:
        raise HTTPException(404, "Evidencia no encontrada")
    area = get_area(db, user, ev.area_id)  # control de acceso por organización
    if hidden_photo(db, user, area, ev.observation):
        raise HTTPException(404, "Evidencia no encontrada")
    data = storage.read(ev.storage_path)
    if data is None:
        raise HTTPException(410, "El archivo ya no está en el almacenamiento")
    if vista or mini:
        body, ctype = preview.for_browser(data, ev.content_type, ev.sha256, mini=mini)
        return Response(body, media_type=ctype, headers={"Cache-Control": "private, max-age=86400"})
    return FileResponse(storage.path_for(ev.storage_path), media_type=ev.content_type, filename=ev.filename)


CSV_COLUMNS = ["fecha_adquisicion", "variable", "valor", "unidad", "tipo", "calidad", "incertidumbre",
               "nubosidad_pct", "resolucion_m", "naturaleza", "metodo", "notas", "fuente"]


@router.post("/areas/{area_id}/observations/import-csv", status_code=201)
async def import_csv(area_id: str, file: UploadFile = File(...), user: User = Depends(writer),
                     db: Session = Depends(get_db)):
    """Importa mediciones. Columnas obligatorias: fecha_adquisicion, variable, valor."""
    area = get_area(db, user, area_id)
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "El CSV debe estar codificado en UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if text.count(";") > text.count(",") else ",")
    missing = {"fecha_adquisicion", "variable", "valor"} - set(reader.fieldnames or [])
    if missing:
        raise HTTPException(422, f"Faltan columnas: {', '.join(sorted(missing))}")
    errors, created = [], []

    def num(v):
        return float(v.replace(",", ".")) if v not in (None, "") else None

    for i, row in enumerate(reader, start=2):
        try:
            body = ObservationIn(
                kind=row.get("tipo") or "medicion", variable=row["variable"].strip(), value=num(row["valor"]),
                unit=row.get("unidad") or "", acquisition_date=datetime.fromisoformat(row["fecha_adquisicion"].strip()),
                quality=row.get("calidad") or "aceptable", uncertainty=num(row.get("incertidumbre")),
                cloud_cover_pct=num(row.get("nubosidad_pct")), spatial_resolution_m=num(row.get("resolucion_m")),
                nature=row.get("naturaleza") or "observacion_original", method=row.get("metodo") or "importación CSV",
                notes=row.get("notas") or "", source_code=row.get("fuente") or "manual",
            )
            created.append(add_observation(db, area, user, body, origin="csv"))
        except (ValueError, HTTPException) as exc:
            errors.append({"fila": i, "error": getattr(exc, "detail", None) or str(exc)})
    if errors:
        db.rollback()
        raise HTTPException(422, {"mensaje": "No se importó ninguna fila; corrija los errores", "errores": errors})
    if not created:
        raise HTTPException(422, "El CSV no contiene filas")
    result = _reanalyse(db, area, user, "importacion_csv")
    db.commit()
    return {"importadas": len(created), **result}
