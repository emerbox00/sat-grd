import os
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="satgrd-test-"))
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_TMP / 'test.db'}"
os.environ["STORAGE_DIR"] = str(_TMP / "storage")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["LOGIN_RATE_PER_MIN"] = "1000"
os.environ["CHECK_SOURCES_ON_START"] = "0"
os.environ["DEMO_ACCOUNTS"] = "1"
os.environ["EXPEDIENTE_EXTERNAL"] = "0"
os.environ["SCHEDULER"] = "0"
os.environ["MAIL_PROVIDER"] = "registro"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_org, seed_sources  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
PWD = "satgrd-demo"


@pytest.fixture(scope="session", autouse=True)
def database():
    url = os.environ["DATABASE_URL"]
    if url.startswith("postgresql"):
        from sqlalchemy import text

        with engine.begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")
    with SessionLocal() as db:
        seed_sources(db)
        seed_org(db)
        db.commit()
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def _login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PWD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def analyst(client):
    return _login(client, "analista@satgrd.local")


@pytest.fixture(scope="session")
def admin(client):
    return _login(client, "admin@satgrd.local")


@pytest.fixture(scope="session")
def viewer(client):
    return _login(client, "revisor@satgrd.local")


def square(lon, lat, d):
    return {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                                 [lon - d, lat + d], [lon - d, lat - d]]]}


@pytest.fixture
def make_area(client, analyst):
    def _make(domain="geodinamica", geometry=None, **kw):
        body = {"name": kw.pop("name", "Área de prueba"), "domain": domain,
                "geometry": geometry or square(-74.8, 11.0, 0.005), **kw}
        r = client.post("/api/areas", json=body, headers=analyst)
        assert r.status_code == 201, r.text
        return r.json()

    return _make


@pytest.fixture(autouse=True)
def _sin_red(monkeypatch):
    """Las pruebas no salen a internet: las fuentes de datos diarios fallan al instante salvo que una prueba las simule."""
    from app.services import exposure, hazards, landslide, official, past_factors, population
    from app.services.external import ExternalError

    def no(*a, **k):
        raise ExternalError("sin red en las pruebas")

    monkeypatch.setattr(hazards, "_get", no)
    monkeypatch.setattr(exposure, "fetch", no)
    monkeypatch.setattr(landslide, "elevations", no)
    monkeypatch.setattr(past_factors, "_get", no)
    monkeypatch.setattr(official, "_http", no)
    monkeypatch.setattr(population, "zonal_sum", no)
