"""Regenera el expediente que usan las pruebas del verificador web (frontend/src/verify/__fixtures__).

Uso: python scripts/generar_fixture_verificador.py
El backend genera el expediente y el verificador en JavaScript lo comprueba: si cambia el
formato en un lado y no en el otro, las pruebas de vitest fallan.
"""
import io
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp(prefix="satgrd-fixture-"))
os.environ.update(DATABASE_URL=f"sqlite:///{tmp / 'fx.db'}", STORAGE_DIR=str(tmp / "st"), SECRET_KEY="fixture")
os.environ.pop("SIGNING_KEY_B64", None)
os.environ.pop("DEMO_PASSWORD", None)
sys.path.insert(0, str(ROOT))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

cfg = Config(str(ROOT / "alembic.ini"))
cfg.set_main_option("script_location", str(ROOT / "alembic"))
command.upgrade(cfg, "head")

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_org, seed_sources  # noqa: E402
from tests.test_evidencia_verificable import capture, jpeg  # noqa: E402

with SessionLocal() as db:
    seed_sources(db)
    seed_org(db)
    db.commit()
c = TestClient(app)
tok = c.post("/api/auth/login", json={"email": "analista@satgrd.local", "password": "satgrd-demo"}).json()["token"]
h = {"Authorization": f"Bearer {tok}"}
a = c.post("/api/areas", json={"name": "Fixture verificador", "domain": "hidrologia",
                                "geometry": {"type": "Point", "coordinates": [-74.8, 11.0]}}, headers=h).json()
_, _, p1 = capture(c, h, a["id"], photo=jpeg((10, 120, 60)), note="Orilla con erosión")
capture(c, h, a["id"], photo=jpeg((200, 40, 40)), tamper_file=True, note="Archivo alterado en tránsito")
z = c.get(f"/api/areas/{a['id']}/expediente.zip", headers=h).content
out = ROOT.parent / "frontend" / "src" / "verify" / "__fixtures__"
with zipfile.ZipFile(io.BytesIO(z)) as zf:
    (out / "expediente.json").write_bytes(zf.read("expediente.json"))
(out / "foto1.jpg").write_bytes(p1)
print("Fixture regenerado:", json.loads((out / "expediente.json").read_text())["cadena"]["total"], "entradas")
