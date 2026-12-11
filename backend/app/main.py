from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .api import (alerts, analysis, areas, auth, avisos, capture, environment, exports, inspections, misc, monitoring,
                  observations, plans, published)
from .config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("satgrd")

app = FastAPI(
    title="SAT-GRD API",
    version="0.1.0",
    description="Plataforma de monitoreo geoespacial, infraestructural y territorial — Fase 1.",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errs = [{"campo": ".".join(str(x) for x in e["loc"][1:]), "mensaje": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Datos de entrada no válidos", "errores": errs})


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Error no controlado en %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Error interno; consulte el registro del servidor"})


for r in (auth, areas, observations, capture, environment, analysis, alerts, inspections, monitoring, plans, exports,
          misc, published, avisos):
    app.include_router(r.router, prefix="/api")
app.include_router(auth.people, prefix="/api")


def _check_sources() -> None:
    """Comprueba de verdad cada fuente implementada al arrancar, sin bloquear el inicio del servidor."""
    from sqlalchemy import select

    from .adapters.base import IMPLEMENTED, get_adapter
    from .db import SessionLocal
    from .models import DataSource, utcnow

    try:
        with SessionLocal() as db:
            for src in db.scalars(select(DataSource)).all():
                if src.adapter in IMPLEMENTED:
                    h = get_adapter(src.adapter).health()
                    src.last_status, src.last_status_detail, src.last_check_at = h.status, h.detail, utcnow()
                    db.commit()
    except Exception:  # noqa: BLE001 - el arranque no debe caer por una fuente externa
        log.exception("No se pudo completar la verificación inicial de fuentes")


def _close_interrupted_jobs() -> None:
    """Un reinicio corta los análisis en curso: se marcan como interrumpidos, sin inventar su resultado."""
    from sqlalchemy import update

    from .db import SessionLocal
    from .models import HistoryJob, MonthlyRun, utcnow

    try:
        with SessionLocal() as db:
            db.execute(update(HistoryJob).where(HistoryJob.status.in_(["en_cola", "en_curso"]))
                       .values(status="fallido", finished_at=utcnow(),
                               message="Interrumpido por un reinicio del servidor; puede pedirlo de nuevo"))
            db.execute(update(MonthlyRun).where(MonthlyRun.status == "en_curso")
                       .values(status="fallido", finished_at=utcnow(),
                               message="Interrumpido por un reinicio del servidor; se reintentará"))
            db.commit()
    except Exception:  # noqa: BLE001
        log.exception("No se pudieron cerrar los análisis interrumpidos")


@app.on_event("startup")
def startup_checks() -> None:
    import os
    import threading

    _close_interrupted_jobs()
    if os.getenv("CHECK_SOURCES_ON_START", "1") == "1":
        threading.Thread(target=_check_sources, name="verificar-fuentes", daemon=True).start()
    from .services import scheduler
    scheduler.start()


# Despliegue en un solo contenedor (p. ej., Render): el backend sirve también la aplicación web.
if settings.static_dir and (settings.static_dir / "index.html").exists():
    STATIC = settings.static_dir.resolve()
    NO_CACHE = {"sw.js", "manifest.webmanifest", "index.html", "verificador.html", "registerSW.js"}

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Ruta de API no encontrada"})
        target = (STATIC / path).resolve()
        if path and STATIC in target.parents and target.is_file():
            headers = {"Cache-Control": "no-cache"} if target.name in NO_CACHE else (
                {"Cache-Control": "public, max-age=31536000, immutable"} if "/assets/" in f"/{path}" else {})
            return FileResponse(target, headers=headers)
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
