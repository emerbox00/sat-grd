"""Carga de fuentes de datos y, opcionalmente, de datos de demostración SIMULADOS.

Uso:
    python -m app.seed               # solo fuentes y organización/usuarios demo
    python -m app.seed --demo        # además, áreas y observaciones simuladas

Todos los registros de demostración llevan is_simulated=True y la interfaz los marca.
"""
from __future__ import annotations

import argparse
import io
import math
import os
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import AlertRule, DataSource, Evidence, Organization, User
from .schemas import AreaIn, ObservationIn
from .security import hash_password

SOURCES = [
    dict(code="manual", name="Carga manual y archivos del usuario", adapter="manual",
         data_type="Mediciones, inspecciones, fotografías, CSV, GeoJSON", coverage="Según carga",
         period="Según carga", spatial_resolution="Según archivo", update_frequency="A demanda",
         auth_required="Usuario de TERRASCOPE", license="Responsabilidad de quien carga los datos",
         limitations="La calidad depende del registro. Se exige fecha de adquisición."),
    dict(code="copernicus_stac", name="Copernicus Data Space Ecosystem — catálogo STAC", adapter="copernicus_stac",
         data_type="Catálogo de escenas Sentinel-1/2/3/5P", coverage="Global", period="2014–actualidad",
         spatial_resolution="Sentinel-2: 10/20/60 m; Sentinel-1: ≈5×20 m (IW)", update_frequency="Diaria",
         auth_required="Búsqueda pública; descarga con cuenta CDSE (CDSE_CLIENT_ID/SECRET)",
         license="Datos Copernicus: acceso libre y gratuito según la política de datos de la UE",
         limitations="Fase 1: solo verificación de conexión y búsqueda experimental. Sin descarga ni procesamiento."),
    dict(code="nominatim", name="Nominatim (OpenStreetMap) — búsqueda geográfica", adapter="nominatim",
         data_type="Geocodificación de topónimos y direcciones", coverage="Global", period="Actual",
         spatial_resolution="No aplica", update_frequency="Continua", auth_required="No (política de uso: ≤1 petición/s, User-Agent identificable)",
         license="ODbL © colaboradores de OpenStreetMap", limitations="Servicio público con límites de uso; para producción usar instancia propia."),
    dict(code="sentinel1_insar", name="Sentinel-1 — interferometría (InSAR)", adapter="pendiente",
         data_type="Radar SLC para deformación", coverage="Global", period="2014–actualidad",
         spatial_resolution="≈5×20 m", update_frequency="6–12 días", auth_required="Cuenta CDSE + cadena de procesamiento",
         license="Copernicus", limitations="No implementado en Fase 1. Requiere pila de escenas y software InSAR."),
    dict(code="dem", name="Modelos digitales de elevación (Copernicus DEM / levantamientos)", adapter="pendiente",
         data_type="Ráster de elevación", coverage="Global (GLO-30)", period="Según producto",
         spatial_resolution="30 m (GLO-30); mayor con LiDAR", update_frequency="Estático o por campaña",
         auth_required="Según proveedor", license="Según producto", limitations="No implementado en Fase 1."),
    dict(code="meteo", name="Datos meteorológicos e hidrológicos", adapter="pendiente",
         data_type="Precipitación, caudales, niveles", coverage="Según proveedor", period="Según proveedor",
         spatial_resolution="Según proveedor", update_frequency="Horaria a diaria", auth_required="Según proveedor",
         license="Según proveedor", limitations="Conector intercambiable previsto para Fase 2."),
    dict(code="gnss_topo", name="GNSS y levantamientos topográficos", adapter="manual",
         data_type="Coordenadas y desplazamientos de puntos de control", coverage="Puntos instrumentados",
         period="Según campañas", spatial_resolution="Milimétrica a centimétrica", update_frequency="Según campaña",
         auth_required="Usuario de TERRASCOPE", license="Del propietario de la medición",
         limitations="En Fase 1 se cargan manualmente o por CSV."),
]


def seed_sources(db: Session) -> None:
    for s in SOURCES:
        if not db.scalars(select(DataSource).where(DataSource.code == s["code"])).first():
            db.add(DataSource(**s))
    db.flush()


def seed_org(db: Session) -> tuple[Organization, dict[str, User]]:
    org = db.scalars(select(Organization).where(Organization.name == "Organización de demostración")).first()
    pwd = os.getenv("DEMO_PASSWORD", "terrascope-demo")
    if org is None:
        org = Organization(name="Organización de demostración")
        db.add(org)
        db.flush()
    users = {}
    for role, name in (("admin", "Administración Demo"), ("analista", "Analista Demo"), ("observador", "Observador Demo")):
        email = f"{role}@terrascope.local"
        u = db.scalars(select(User).where(User.email == email)).first()
        if u is None:
            u = User(org_id=org.id, email=email, name=name, role=role, password_hash=hash_password(pwd))
            db.add(u)
        users[role] = u
    db.flush()
    return org, users


def _square(lon, lat, d):
    return {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                                 [lon - d, lat + d], [lon - d, lat - d]]]}


def _demo_png(label: str, shift: int) -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (640, 420), (176, 164, 120))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 300 - shift, 640, 420], fill=(40, 96, 140))  # agua
    for x in range(0, 640, 8):
        y = 300 - shift + int(10 * math.sin(x / 40))
        dr.line([(x, y), (x + 8, y)], fill=(230, 222, 190), width=6)  # franja de playa
    dr.rectangle([40, 40, 220, 140], fill=(120, 110, 90))
    dr.rectangle([0, 0, 640, 26], fill=(180, 30, 30))
    dr.text((8, 6), f"IMAGEN SIMULADA - {label} - no es una observación real", fill=(255, 255, 255))
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def seed_demo(db: Session, users: dict[str, User]) -> None:
    from .api.areas import create_area
    from .api.observations import add_observation
    from .services import ledger, storage
    from .services.alerts import evaluate_rules
    from .services.indicators import run_analysis

    analyst = users["analista"]
    if db.scalars(select(DataSource)).first() is None:
        seed_sources(db)
    today = datetime(2026, 11, 1)

    def rule(area, code, op, thr, level, name, atype="umbral_superado", action=""):
        db.add(AlertRule(area_id=area.id, indicator_code=code, operator=op, threshold=thr, level=level, name=name,
                         alert_type=atype, recommended_action=action, created_by=analyst.id))

    def obs(area, **kw):
        kw.setdefault("source_code", "manual")
        return add_observation(db, area, analyst, ObservationIn(**kw), simulated=True, origin="demo")

    # 1. Ladera con desplazamiento acelerado (GNSS)
    a1 = create_area(db, analyst, AreaIn(
        name="[SIMULADO] Ladera sector norte", domain="geodinamica", observation_type="Desplazamiento de ladera",
        geometry=_square(-74.86, 11.02, 0.004), country="Colombia", admin_location="Atlántico (ubicación ilustrativa)",
        responsible="Analista Demo", purpose="Demostración del flujo de alertas por desplazamiento", periodicity_days=60,
        monitoring_start=today - timedelta(days=720),
        indicators=["GEN-SUPERFICIE", "GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "CAL-PROPORCION-VALIDA",
                    "INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "GEO-ACEL-DESPL"]), simulated=True)
    for i in range(9):
        t = i * 90
        val = -(0.004 * t + 0.000045 * t * t)
        obs(a1, kind="medicion", variable="desplazamiento_vertical_mm", value=round(val, 2), unit="mm",
            uncertainty=2.0, acquisition_date=today - timedelta(days=720 - t), quality="buena",
            method="GNSS estático (simulado)", source_code="gnss_topo")
    rule(a1, "INF-DESPL-VERTICAL", "abs_gt", 20, "alta", "Desplazamiento acumulado > 20 mm",
         action="Verificar puntos de control y programar inspección geotécnica")
    rule(a1, "GEO-VEL-DESPL", "abs_gt", 10, "preventiva", "Velocidad > 10 mm/año", "tendencia_anormal")
    rule(a1, "GEO-ACEL-DESPL", "abs_gt", 5, "alta", "Aceleración > 5 mm/año²", "aceleracion_desplazamiento")

    # 2. Litoral con líneas de costa
    a2 = create_area(db, analyst, AreaIn(
        name="[SIMULADO] Litoral de ensayo", domain="hidrologia", observation_type="Línea de costa",
        geometry=_square(-74.96, 11.01, 0.006), country="Colombia", admin_location="Atlántico (ubicación ilustrativa)",
        responsible="Analista Demo", periodicity_days=180, monitoring_start=today - timedelta(days=1100),
        indicators=["GEN-SUPERFICIE", "CAL-DIAS-ULTIMA-OBS", "HID-DESPL-COSTA", "HID-TASA-COSTA"]), simulated=True)
    bounds = [-74.966, 11.004, -74.954, 11.016]
    for k, (days, off) in enumerate(((1080, 0.0), (720, 0.00012), (360, 0.00022), (20, 0.00035))):
        line = {"type": "LineString", "coordinates": [[-74.965 + j * 0.001, 11.006 + off + 0.0002 * math.sin(j)]
                                                      for j in range(11)]}
        o = obs(a2, kind="geometria", variable="linea_costa", geometry=line, image_bounds=bounds,
                acquisition_date=today - timedelta(days=days), quality="aceptable", spatial_resolution_m=10,
                method="Digitalización sobre imagen (simulada)", notes="Marea no registrada")
        content = _demo_png(f"{(today - timedelta(days=days)).date()}", int(off * 100000))
        rel, digest = storage.save(a2.org_id, a2.id, content, ".png")
        ev = Evidence(area_id=a2.id, observation_id=o.id, filename=f"litoral_simulado_{k + 1}.png",
                      content_type="image/png", size_bytes=len(content), sha256=digest, storage_path=rel,
                      created_by=analyst.id)
        db.add(ev)
        ledger.record_evidence(db, ev)
    rule(a2, "HID-DESPL-COSTA", "gt", 15, "preventiva", "Desplazamiento medio de costa > 15 m", "cambio_fisico",
         "Contrastar con datos de marea y repetir la digitalización con imagen de alta resolución")

    # 3. Parcela agrícola con NDVI
    a3 = create_area(db, analyst, AreaIn(
        name="[SIMULADO] Parcela agrícola A-7", domain="agricultura", observation_type="Vigor vegetal",
        geometry=_square(-74.80, 10.85, 0.003), country="Colombia", admin_location="Atlántico (ubicación ilustrativa)",
        responsible="Analista Demo", periodicity_days=30, monitoring_start=today - timedelta(days=730)), simulated=True)
    for m in range(0, 25):
        d = today - timedelta(days=730 - m * 30)
        season = 0.12 * math.sin(2 * math.pi * m / 12)
        drop = -0.22 if m >= 22 else 0.0
        cc = 75.0 if m == 9 else 10.0
        obs(a3, kind="medicion", variable="ndvi_medio", value=round(0.62 + season + drop, 3), unit="adimensional",
            uncertainty=0.03, acquisition_date=d, cloud_cover_pct=cc, spatial_resolution_m=10, quality="aceptable",
            method="Media zonal NDVI Sentinel-2 L2A (simulada)")
    rule(a3, "AGR-NDVI-DELTA", "lt", -0.15, "preventiva", "Caída de NDVI > 0,15 frente a la línea base",
         "deterioro_persistente", "Verificación de campo del cultivo")

    # 4. Puente con inspecciones
    a4 = create_area(db, analyst, AreaIn(
        name="[SIMULADO] Puente vehicular P-03", domain="infraestructura", observation_type="Inspección de puente",
        geometry={"type": "LineString", "coordinates": [[-74.79, 10.98], [-74.7885, 10.9812]]}, country="Colombia",
        admin_location="Atlántico (ubicación ilustrativa)", responsible="Analista Demo", periodicity_days=365,
        indicators=["GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "GES-DIAS-INSPECCION", "INF-CONDICION-INSPECCION"]),
        simulated=True)
    for days, cond in ((1200, 2), (800, 3), (420, 4)):
        obs(a4, kind="inspeccion", variable="condicion_inspeccion", value=cond, unit="1-5",
            acquisition_date=today - timedelta(days=days), quality="buena", nature="validado",
            method="Inspección visual principal (simulada)", notes="Registro de demostración")
    rule(a4, "INF-CONDICION-INSPECCION", "gte", 4, "alta", "Condición deficiente (≥ 4)", "revision_profesional",
         "Inspección especial por ingeniería estructural")
    rule(a4, "GES-DIAS-INSPECCION", "gt", 365, "preventiva", "Inspección vencida (> 365 días)", "inspeccion_pendiente",
         "Programar inspección principal")

    db.flush()
    from .models import Area

    for area in db.scalars(select(Area).where(Area.is_simulated.is_(True))).all():
        r = run_analysis(db, area, "carga_demo", analyst.id)
        evaluate_rules(db, area, r, "sistema (demo)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="Cargar áreas y observaciones SIMULADAS")
    args = ap.parse_args()
    with SessionLocal() as db:
        seed_sources(db)
        _, users = seed_org(db)
        from .models import Area

        if args.demo and not db.scalars(select(Area).where(Area.is_simulated.is_(True))).first():
            seed_demo(db, users)
            print("Datos de demostración SIMULADOS cargados.")
        from .services.ledger import backfill

        n = backfill(db)
        if n:
            print(f"Registro encadenado: {n} área(s) anteriores registradas de forma retroactiva.")
        db.commit()
    print("Semilla aplicada.")


if __name__ == "__main__":
    main()
