"""Genera el expediente de EJEMPLO (datos simulados) que usa el verificador público.

Uso: python scripts/generar_ejemplo.py <salida.zip>
Crea una base de datos temporal con una clave de firma de demostración, de modo
que el ejemplo nunca se firme con la clave de una instancia real.
"""
import hashlib
import io
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

out = Path(sys.argv[1] if len(sys.argv) > 1 else "expediente-ejemplo.zip").resolve()
tmp = Path(tempfile.mkdtemp(prefix="ts-ejemplo-"))
os.environ.update(DATABASE_URL=f"sqlite:///{tmp / 'ej.db'}", STORAGE_DIR=str(tmp / "st"), SECRET_KEY="ejemplo",
                  INSTANCE_NAME="SAT-GRD · expediente de EJEMPLO (datos simulados)",
                  PUBLIC_URL="https://ejemplo.invalid", VERIFIER_URL="verificador.html")
os.environ.pop("SIGNING_KEY_B64", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from app.api.areas import create_area  # noqa: E402
from app.api.observations import add_observation  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Evidence  # noqa: E402
from app.schemas import AreaIn, ObservationIn  # noqa: E402
from app.seed import COSTA_PC, COSTA_PC_BBOX, cargar_costa, seed_org, seed_sources  # noqa: E402
from app.services import expediente, ledger, storage  # noqa: E402
from app.services import expediente_pdf as xpdf  # noqa: E402

cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
command.upgrade(cfg, "head")


def foto(texto, cielo, agua_y):
    img = Image.new("RGB", (960, 640), cielo)
    d = ImageDraw.Draw(img)
    d.rectangle([0, agua_y, 960, 640], fill=(46, 98, 120))
    d.rectangle([0, agua_y - 40, 960, agua_y], fill=(196, 182, 140))
    d.rectangle([0, 0, 960, 34], fill=(180, 30, 30))
    d.text((12, 10), f"IMAGEN SIMULADA - {texto} - no es una observación real", fill=(255, 255, 255))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=88)
    return b.getvalue()


with SessionLocal() as db:
    seed_sources(db)
    _, users = seed_org(db)
    u = users["analista"]
    # Ejemplo mixto y declarado: las orillas y los recortes de satélite son reales (Sentinel-2, Puerto Colombia);
    # las tres fotos de campo son imágenes SIMULADAS y así se marcan en la imagen y en el registro.
    area = create_area(db, u, AreaIn(
        name="[EJEMPLO] Litoral de Puerto Colombia", domain="hidrologia", observation_type="Erosión costera",
        geometry=COSTA_PC, country="Colombia", admin_location="Puerto Colombia (Atlántico)",
        responsible="Comunidad de ejemplo",
        purpose="Ejemplo para el verificador público: orillas reales de Sentinel-2 y fotos de campo simuladas"),
        simulated=True)
    db.flush()
    cargar_costa(db, area, u, "costa_puerto_colombia.json", "costa", COSTA_PC_BBOX)
    t0 = datetime(2026, 9, 14, 15, 20)
    capturas = [
        (t0, foto("orilla, septiembre", (170, 200, 215), 430), "Orilla erosionada junto al muelle (foto simulada)", 10.9931200, -74.9617800, 6.0),
        (t0 + timedelta(days=60), foto("orilla, noviembre", (160, 190, 205), 380), "La orilla avanzó hacia el camino (foto simulada)", 10.9933100, -74.9615900, 8.5),
        (t0 + timedelta(days=61), foto("espolón", (175, 205, 210), 470), "Arena acumulada junto al espolón (foto simulada)", 10.9969000, -74.9585000, 12.0),
    ]
    for i, (when, data, nota, lat, lon, acc) in enumerate(capturas):
        sha = hashlib.sha256(data).hexdigest()
        o = add_observation(db, area, u, ObservationIn(
            kind="captura_campo", variable="foto_campo", acquisition_date=when, notes=nota,
            geometry={"type": "Point", "coordinates": [lon, lat]}, method="Captura en campo con teléfono (PWA)"),
            simulated=True, origin="captura_campo", client_uuid=f"ejemplo-{i:04d}-0000-0000-000000000000",
            gps_accuracy_m=acc, received_at=when + timedelta(hours=3, minutes=12), allow_future=True)
        rel, digest = storage.save(area.org_id, area.id, data, ".jpg")
        ev = Evidence(area_id=area.id, observation_id=o.id, filename=f"captura_{i + 1}.jpg", content_type="image/jpeg",
                      size_bytes=len(data), sha256=digest, storage_path=rel, device_sha256=sha, hash_match=True,
                      created_by=u.id)
        db.add(ev)
        ledger.record_evidence(db, ev)
    db.commit()
    tl = expediente.timelapse_for(db, area)
    doc = expediente.build(db, area, "analista", tl)
    out.write_bytes(expediente.build_zip(db, area, "analista", xpdf.render(db, area, doc), doc, None, tl))
print(f"Ejemplo generado: {out} ({out.stat().st_size} bytes)")
