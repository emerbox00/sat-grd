"""Programador de tareas periódicas, sin dependencias externas.

Mientras el servidor está despierto, un hilo revisa cada SCHEDULER_INTERVAL_MIN minutos:
- sellar las cadenas que cambiaron (OpenTimestamps), como mucho una vez cada ANCHOR_MIN_HOURS por área;
- pedir la confirmación en Bitcoin de los sellos pendientes;
- correr el análisis mensual de las áreas que lo tienen activado y todavía no lo corrieron este mes;
- registrar los datos del día de cada dominio (lluvia, caudal, oleaje, focos de calor, balance de agua) y, una vez
  al mes, la exposición según OpenStreetMap.

Como el plan gratuito de Render duerme el servidor sin visitas, también se puede despertar y pedir una pasada desde
fuera con POST /api/tareas/ejecutar (cabecera X-Cron-Token). El repositorio trae un flujo de GitHub Actions que lo
hace una vez al día. Si el servidor estuvo dormido, la siguiente pasada hace lo que quedó pendiente.
"""
from __future__ import annotations

import logging
import threading
import time

from ..config import settings
from ..models import utcnow

log = logging.getLogger("satgrd.programador")
_run_lock = threading.Lock()
_started = False
STATE: dict = {"ultima_pasada": None, "resultado": None, "en_curso": False}


def tick() -> dict:
    """Una pasada completa. Si ya hay una en curso, no hace nada."""
    from ..db import SessionLocal
    from . import anchors, hazards, monthly

    if not _run_lock.acquire(blocking=False):
        return {"estado": "ya_en_curso"}
    STATE["en_curso"] = True
    out: dict = {}
    try:
        with SessionLocal() as db:
            for name, fn in (("sellos", anchors.seal_all), ("confirmaciones", anchors.upgrade_pending),
                             ("mensual", monthly.run_due), ("datos_diarios", hazards.run_due)):
                try:
                    out[name] = fn(db)
                except Exception as exc:  # noqa: BLE001 - una tarea que falla no detiene a las demás
                    db.rollback()
                    log.exception("Tarea %s falló", name)
                    out[name] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
        STATE["resultado"] = out
        return out
    finally:
        STATE["ultima_pasada"] = utcnow()
        STATE["en_curso"] = False
        _run_lock.release()


def tick_in_background() -> bool:
    if _run_lock.locked():
        return False
    threading.Thread(target=tick, name="programador-pasada", daemon=True).start()
    return True


def _loop() -> None:
    time.sleep(90)  # se deja arrancar el servidor y verificar fuentes primero
    while True:
        try:
            tick()
        except Exception:  # noqa: BLE001
            log.exception("Pasada del programador falló")
        time.sleep(max(5, settings.scheduler_interval_min) * 60)


def start() -> None:
    global _started
    if _started or not settings.scheduler_enabled:
        return
    _started = True
    threading.Thread(target=_loop, name="programador", daemon=True).start()
    log.info("Programador iniciado: una pasada cada %s minutos", settings.scheduler_interval_min)
