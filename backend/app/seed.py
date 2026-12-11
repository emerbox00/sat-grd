"""Carga de fuentes de datos y, opcionalmente, de datos de demostración SIMULADOS.

Uso:
    python -m app.seed               # solo fuentes y organización/usuarios demo
    python -m app.seed --demo        # además, áreas y observaciones simuladas

Todos los registros de demostración llevan is_simulated=True y la interfaz los marca.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import io
import math
import os
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import AlertRule, DataSource, Evidence, Organization, User
from .schemas import AreaIn, ObservationIn
from .security import hash_password

SOURCES = [
    dict(code="manual", name="Carga manual y archivos del usuario", adapter="manual",
         data_type="Mediciones, inspecciones, fotografías, CSV, GeoJSON", coverage="Según carga",
         period="Según carga", spatial_resolution="Según archivo", update_frequency="A demanda",
         auth_required="Usuario de SAT-GRD", license="Responsabilidad de quien carga los datos",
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
    dict(code="dem", name="Modelos digitales de elevación (Copernicus DEM / levantamientos)", adapter="copernicus_dem",
         data_type="Elevación en puntos: perfil topográfico y estadísticas del área", coverage="Global",
         period="Copernicus DEM 2021 (datos de 2011-2015)", spatial_resolution="90 m (GLO-90)",
         update_frequency="Estático", auth_required="No",
         license="Copernicus DEM: licencia libre del programa Copernicus; servicio Open-Meteo, uso no comercial",
         limitations="Modelo de superficie (incluye vegetación y edificios). No sustituye un levantamiento "
                     "topográfico ni LiDAR. Los levantamientos propios se cargan como observaciones."),
    dict(code="meteo", name="Datos meteorológicos e hidrológicos", adapter="open_meteo",
         data_type="Lluvia, temperatura y evapotranspiración diarias; pronóstico de 7 días", coverage="Global",
         period="1940–actualidad (reanálisis) y 7 días de pronóstico", spatial_resolution="Celda de 9 a 25 km",
         update_frequency="Diaria (reanálisis con unos 5 días de retraso)", auth_required="No",
         license="Open-Meteo, CC BY 4.0, uso no comercial gratuito (hasta 10.000 consultas diarias)",
         limitations="No es una estación en el sitio y subestima aguaceros locales. Caudales y niveles de ríos "
                     "(IDEAM) todavía no están conectados."),
    dict(code="sentinel2", name="Sentinel-2 L2A — NDVI por área (Earth Search, AWS Open Data)", adapter="earth_search",
         data_type="Reflectancia de superficie; NDVI medio por polígono", coverage="Global (tierra)",
         period="2015–actualidad", spatial_resolution="10 m (rojo e infrarrojo cercano), 20 m (máscara SCL)",
         update_frequency="Cada 5 días aprox.", auth_required="No",
         license="Datos Copernicus Sentinel, acceso libre; catálogo Earth Search de Element 84",
         limitations="Nubes y sombras se excluyen con la capa SCL; con mucha nubosidad no hay valor. NDVI mide "
                     "verdor, no rendimiento ni sanidad por sí solo."),
    dict(code="sentinel1_rtc", name="Sentinel-1 RTC — radar (Microsoft Planetary Computer)", adapter="planetary_computer",
         data_type="Retrodispersión VV corregida por terreno (gamma0); agua por umbral", coverage="Global (tierra)",
         period="2014–actualidad", spatial_resolution="10 m", update_frequency="Cada 6 a 12 días",
         auth_required="No (token SAS público y temporal)",
         license="Datos Copernicus Sentinel; procesamiento RTC de Microsoft Planetary Computer",
         limitations="El radar ve a través de las nubes. El agua quieta se ve oscura; el mar con viento, la vegetación "
                     "inundada y las zonas urbanas inundadas pueden no detectarse. Sombras de relieve pueden parecer agua."),
    dict(code="glofas", name="GloFAS — caudal de ríos (Copernicus, vía Open-Meteo)", adapter="glofas",
         data_type="Caudal diario simulado y pronóstico a 30 días del río más grande de cada celda", coverage="Global",
         period="1984–actualidad y pronóstico", spatial_resolution="Celda de unos 5 km", update_frequency="Diaria",
         auth_required="No", license="Copernicus Emergency Management Service; Open-Meteo CC BY 4.0",
         limitations="Modelo global sin calibración local. Toma el río más grande de la celda: no ve quebradas pequeñas "
                     "ni crecientes súbitas. Las alertas oficiales de ríos en Colombia son del IDEAM."),
    dict(code="oleaje", name="Oleaje (Open-Meteo Marine y reanálisis ERA5-Ocean)", adapter="open_meteo_marine",
         data_type="Altura máxima diaria de ola: pronóstico de 7 días y reanálisis desde 1940", coverage="Mares y océanos",
         period="1940–actualidad y 7 días de pronóstico", spatial_resolution="5 a 25 km (pronóstico); 0,5° (reanálisis)",
         update_frequency="Diaria", auth_required="No", license="Open-Meteo CC BY 4.0; datos de ECMWF, Météo-France y NOAA",
         limitations="Cerca de la costa la ola real cambia con el fondo. No apto para navegación. Los avisos de mar de "
                     "leva son de la DIMAR y el IDEAM."),
    dict(code="firms", name="NASA FIRMS — focos de calor (VIIRS)", adapter="firms",
         data_type="Detecciones de fuego activo de los satélites VIIRS NOAA-20 y Suomi-NPP", coverage="Global",
         period="Últimos 10 días en tiempo casi real", spatial_resolution="375 m", update_frequency="Varias pasadas al día",
         auth_required="Clave gratuita FIRMS_MAP_KEY", license="Datos de NASA, uso libre con atribución",
         limitations="Un foco puede ser incendio, quema agrícola o fuente industrial; nubes y humo espeso los ocultan."),
    dict(code="osm", name="OpenStreetMap — edificaciones, vías y servicios (Overpass API)", adapter="overpass",
         data_type="Edificaciones, vías, cauces, costa y servicios esenciales alrededor del área", coverage="Global",
         period="Actual", spatial_resolution="Elemento mapeado", update_frequency="Continua (se consulta una vez al mes)",
         auth_required="No (servicio público: pocas consultas y con caché)", license="ODbL © colaboradores de OpenStreetMap",
         limitations="Mapa colaborativo: donde no se ha mapeado faltan edificaciones. Las cifras son un piso, no un censo."),
    dict(code="usgs_sismos", name="Catálogo de sismos del USGS", adapter="usgs",
         data_type="Sismos con fecha, magnitud, profundidad y ubicación", coverage="Global",
         period="1980–actualidad (en SAT-GRD)", spatial_resolution="Epicentro", update_frequency="Minutos",
         auth_required="No", license="Dominio público (Servicio Geológico de los Estados Unidos)",
         limitations="Para Colombia, el catálogo oficial y más completo en magnitudes bajas es el del Servicio Geológico "
                     "Colombiano. SAT-GRD toma solo magnitudes de 4,5 o más, que el USGS registra bien en todo el mundo."),
    dict(code="noaa_enso", name="Índice ONI de El Niño y La Niña (NOAA)", adapter="noaa_enso",
         data_type="Anomalía de temperatura del Pacífico ecuatorial por trimestre móvil", coverage="Pacífico ecuatorial (Niño 3.4)",
         period="1950–actualidad", spatial_resolution="Regional", update_frequency="Mensual", auth_required="No",
         license="Dominio público (NOAA Climate Prediction Center)",
         limitations="Es un indicador regional del clima, no una medición del área. En Colombia, La Niña suele traer más "
                     "lluvias y El Niño más sequía, pero no en todos los lugares ni en todos los episodios."),
    dict(code="ideam_alertas", name="IDEAM — alertas diarias (deslizamientos, incendios e hidrológicas)",
         adapter="ideam_alertas",
         data_type="Nivel de alerta oficial por municipio (deslizamientos, incendios) y por subzona (hidrológicas)",
         coverage="Colombia", period="2026–actualidad",
         spatial_resolution="Municipio o subzona hidrográfica", update_frequency="Diaria", auth_required="No",
         license="Datos abiertos del IDEAM (Oficina del Servicio de Pronósticos y Alertas)",
         limitations="Es el aviso oficial para todo un municipio o una subzona, no para un sitio. El boletín se publica "
                     "en datos abiertos con algunos días de retraso."),
    dict(code="ideam_niveles", name="IDEAM — nivel de ríos en estaciones automáticas", adapter="ideam_niveles",
         data_type="Nivel instantáneo del agua en estaciones hidrológicas automáticas", coverage="Colombia (red del IDEAM)",
         period="Últimos años en datos abiertos", spatial_resolution="Estación", update_frequency="Horaria",
         auth_required="No", license="Datos abiertos del IDEAM (datos.gov.co)",
         limitations="Solo hay estación en algunos ríos. SAT-GRD toma la más cercana a 30 km o menos y compara su nivel "
                     "con su propio historial: la estación puede estar en otro río que el que pasa por el área."),
    dict(code="ungrd_emergencias", name="UNGRD — emergencias reportadas (2019–2025)", adapter="ungrd",
         data_type="Emergencias por municipio con fecha, tipo de evento, personas, familias y viviendas afectadas",
         coverage="Colombia", period="2019–2025", spatial_resolution="Municipio", update_frequency="Anual",
         auth_required="No", license="Datos abiertos de la Unidad Nacional para la Gestión del Riesgo de Desastres",
         limitations="Registra lo que los consejos municipales reportan: faltan eventos pequeños y la ubicación es el "
                     "municipio, no el sitio exacto. Cada evento se confirma o descarta para el área antes de usarlo."),
    dict(code="worldpop", name="WorldPop — población estimada (100 m) y por edad (1 km)", adapter="worldpop",
         data_type="Personas por celda y cohortes por edad y sexo", coverage="Global", period="2000–2020",
         spatial_resolution="100 m (total) y 1 km (edades)", update_frequency="Anual (último año disponible 2020)",
         auth_required="No", license="CC BY 4.0, WorldPop (Universidad de Southampton)",
         limitations="Es un modelo que reparte el censo según edificaciones y otras capas, no un conteo. En barrios "
                     "recientes o informales puede subestimar. Para cifras oficiales están el DANE y el SISBÉN."),
    dict(code="gnss_topo", name="GNSS y levantamientos topográficos", adapter="manual",
         data_type="Coordenadas y desplazamientos de puntos de control", coverage="Puntos instrumentados",
         period="Según campañas", spatial_resolution="Milimétrica a centimétrica", update_frequency="Según campaña",
         auth_required="Usuario de SAT-GRD", license="Del propietario de la medición",
         limitations="En Fase 1 se cargan manualmente o por CSV."),
]


def seed_sources(db: Session) -> None:
    for s in SOURCES:
        src = db.scalars(select(DataSource).where(DataSource.code == s["code"])).first()
        if src is None:
            db.add(DataSource(**s))
        elif src.adapter != s["adapter"]:  # una integración nueva reemplaza la ficha anterior
            for k, v in s.items():
                setattr(src, k, v)
            src.last_status, src.last_status_detail = "sin_verificar", ""
    db.flush()


def seed_org(db: Session) -> tuple[Organization, dict[str, User]]:
    org = db.scalars(select(Organization).where(Organization.name.in_(("SAT-GRD", "Organización de demostración")))).first()
    pwd = os.getenv("DEMO_PASSWORD", "satgrd-demo")
    if org is None:
        org = Organization(name="SAT-GRD")
        db.add(org)
        db.flush()
    org.name = "SAT-GRD"
    # Cuentas de demostración con contraseña conocida. Solo se activan con DEMO_ACCOUNTS=1 (pruebas y
    # entorno local): en un servidor con personas reales registradas verían nombres y teléfonos.
    enabled = os.getenv("DEMO_ACCOUNTS", "0") == "1"
    users = {}
    for key, email, name, roles in (
        ("admin", "admin@satgrd.local", "Administración", "administrador,observador,capturador"),
        ("analista", "analista@satgrd.local", "Analista", "observador,capturador"),
        ("revisor", "revisor@satgrd.local", "Revisor", "revisor"),
    ):
        u = db.scalars(select(User).where(User.email == email)).first()
        if u is None:
            u = User(org_id=org.id, email=email, name=name, role=roles, password_hash=hash_password(pwd))
            db.add(u)
        u.active = enabled
        u.name = name
        users[key] = u
    # Textos que antes decían «Demo»: se actualizan también en bases ya cargadas.
    from sqlalchemy import update

    from .models import AlertEvent, Area
    db.execute(update(Area).where(Area.responsible == "Analista Demo").values(responsible="Analista"))
    db.execute(update(AlertEvent).where(AlertEvent.user_name == "sistema (demo)").values(user_name="sistema (ejemplo)"))
    db.execute(update(AlertEvent).where(AlertEvent.user_name.like("% Demo")).values(
        user_name=func.replace(AlertEvent.user_name, " Demo", "")))
    old = db.scalars(select(User).where(User.email == "observador@satgrd.local")).first()
    if old is not None:
        old.active = False
    db.flush()
    return org, users


# Geometrías de lugares reales. Puente y arroyo: OpenStreetMap (ODbL), consultados con Nominatim en 2026-12.
# Litoral, bloque agrícola y microcuenca: delimitaciones aproximadas hechas para el ejemplo.
PUMAREJO = {"type": "Polygon", "coordinates": [[
    [-74.7670023, 10.9512314], [-74.7654233, 10.9511135], [-74.7620342, 10.9501201], [-74.751137, 10.950344],
    [-74.7484856, 10.9515949], [-74.7466322, 10.9543849], [-74.746871, 10.9544822], [-74.7486694, 10.9517792],
    [-74.751184, 10.9506007], [-74.7620192, 10.9503541], [-74.7656183, 10.9513532], [-74.7670023, 10.9512314]]]}
ARROYO84_LINEA = [[-74.8080587, 11.0191175], [-74.8067467, 11.0205044], [-74.8050663, 11.0210299],
                  [-74.8030281, 11.0226698], [-74.802143, 11.0241648]]
ARROYO84 = {"type": "Polygon", "coordinates": [[[-74.8115, 11.0165], [-74.7990, 11.0165], [-74.7990, 11.0270],
                                                 [-74.8115, 11.0270], [-74.8115, 11.0165]]]}
COSTA_PC_BBOX = (-74.9680, 10.9800, -74.9430, 11.0130)
COSTA_PC = {"type": "Polygon", "coordinates": [[[-74.9680, 10.9800], [-74.9560, 10.9800], [-74.9430, 11.0020],
                                                 [-74.9430, 11.0130], [-74.9530, 11.0130], [-74.9680, 10.9890],
                                                 [-74.9680, 10.9800]]]}
# Ciénaga de los Manatíes (Sabanilla, Puerto Colombia): laguna costera, manglar y barra de playa, de Punta Roca
# hacia el oriente. Unos 2,2 × 0,9 km; cabe en el límite de 5 km² del análisis del pasado.
COSTA_MAN_BBOX = (-74.9160, 11.0395, -74.8960, 11.0475)
COSTA_MAN = {"type": "Polygon", "coordinates": [[[-74.9160, 11.0395], [-74.8960, 11.0395], [-74.8960, 11.0475],
                                                  [-74.9160, 11.0475], [-74.9160, 11.0395]]]}
# Palomino (Dibulla, La Guajira): franja de unos 400 m centrada en la orilla de 2020 trazada con Sentinel-2,
# de 1,1 km al oeste de la desembocadura del río Palomino a 2,4 km al este. Cabe en el límite de 5 km² del
# análisis del pasado.
COSTA_PAL_BBOX = (-73.5780, 11.2509, -73.5430, 11.2618)
COSTA_PAL = {"type": "Polygon", "coordinates": [[[-73.5780, 11.2582], [-73.5430, 11.2509], [-73.5430, 11.2545],
                                                  [-73.5780, 11.2618], [-73.5780, 11.2582]]]}
# Trazado aproximado de la orilla, ajustado con el modelo de elevación (cota ≈ 0 m).
COSTA_LINEA = [[-74.9635 + j * 0.0016, 10.9845 + j * 0.00245 + 0.00012 * math.sin(j)] for j in range(11)]
BANANERA = {"type": "Polygon", "coordinates": [[[-74.1735, 10.7790], [-74.1645, 10.7790], [-74.1645, 10.7860],
                                                 [-74.1735, 10.7860], [-74.1735, 10.7790]]]}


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


PALOMINO = "Litoral de Palomino"
MANATIES = "Ciénaga de los Manatíes"


def cargar_costa(db: Session, area, analyst: User, archivo: str, carpeta: str, bbox) -> None:
    """Una línea de costa real por año (Sentinel-2), con su recorte en color verdadero como evidencia."""
    from .api.observations import add_observation
    from .services import ledger, storage

    costa = json.loads((Path(__file__).parent / "data" / archivo).read_text(encoding="utf-8"))
    for e in costa["escenas"]:
        o = add_observation(db, area, analyst, ObservationIn(
            kind="geometria", variable="linea_costa", geometry={"type": "LineString", "coordinates": e["line"]},
            image_bounds=list(bbox), cloud_cover_pct=e["cloud_pct_area"], spatial_resolution_m=10,
            acquisition_date=datetime.fromisoformat(e["acquired"].replace("Z", "+00:00")).replace(tzinfo=None),
            quality="buena", nature="medicion_calculada", source_code="sentinel2",
            method=costa["metodo"] + ", Sentinel-2 L2A",
            notes=f"Escena {e['scene_id']} · marea no registrada"), simulated=False, origin="sentinel2")
        content = (Path(__file__).parent / "data" / carpeta / e["image"]).read_bytes()
        rel, digest = storage.save(area.org_id, area.id, content, ".png", db=db)
        ev = Evidence(area_id=area.id, observation_id=o.id, filename=f"sentinel2_color_real_{e['acquired'][:10]}.png",
                      content_type="image/png", size_bytes=len(content), sha256=digest, storage_path=rel,
                      created_by=analyst.id)
        db.add(ev)
        ledger.record_evidence(db, ev)


def seed_palomino(db: Session, analyst: User):
    """Caso principal: erosión costera REAL en Palomino (Dibulla, La Guajira), trazada con Sentinel-2."""
    from .api.areas import create_area

    a0 = create_area(db, analyst, AreaIn(
        name=PALOMINO, domain="riesgos", observation_type="Erosión costera",
        geometry=COSTA_PAL, country="Colombia", admin_location="Palomino, Dibulla (La Guajira)",
        responsible="Analista", periodicity_days=365, monitoring_start=datetime(2018, 1, 1),
        purpose="Posición de la orilla en 3,5 km de playa, de 1,1 km al oeste de la desembocadura del río Palomino a "
                "2,4 km al este, frente al pueblo y la zona hotelera. Una escena despejada por año desde 2018 (en 2017 "
                "no hubo ninguna sin nubes sobre el área). La orilla se trazó con NDWI de Sentinel-2 a 10 m; la espuma "
                "del oleaje se cuenta como mar con MNDWI y el cauce del río se excluye para que la línea no lo recorra. "
                "Cerca de la desembocadura la orilla cambia porque la boca del río se desplaza, no solo por erosión: "
                "los valores máximos de esa zona no deben leerse como retroceso. No hay corrección de marea ni de "
                "oleaje: diferencias menores de 10 a 15 m pueden deberse a eso.",
        indicators=["GEN-SUPERFICIE", "CAL-DIAS-ULTIMA-OBS", "HID-DESPL-COSTA", "HID-TASA-COSTA"]))
    cargar_costa(db, a0, analyst, "costa_palomino.json", "costa_palomino", COSTA_PAL_BBOX)
    _rule(db, a0, analyst, "HID-DESPL-COSTA", "gt", 15, "preventiva", "Retroceso medio de la costa > 15 m", "cambio_fisico",
          "Contrastar con datos de marea, repetir la medición con imagen de alta resolución y registrar fotos de campo "
          "en los tramos con mayor retroceso")
    _rule(db, a0, analyst, "HID-TASA-COSTA", "gt", 2, "alta", "Retroceso de la costa > 2 m/año", "tendencia_anormal",
          "Priorizar el tramo para un estudio de dinámica litoral y avisar a la autoridad ambiental y de gestión del riesgo")
    return a0


def seed_manaties(db: Session, analyst: User):
    """Caso piloto: Ciénaga de los Manatíes (Sabanilla, Puerto Colombia). Barra, laguna y manglar con Sentinel-2 REAL."""
    from .api.areas import create_area
    from .api.observations import add_observation

    am = create_area(db, analyst, AreaIn(
        name=MANATIES, domain="riesgos", observation_type="Humedal costero: manglar, laguna y barra de playa",
        geometry=COSTA_MAN, country="Colombia", admin_location="Sabanilla, Puerto Colombia (Atlántico)",
        responsible="Analista", periodicity_days=30, monitoring_start=datetime(2018, 1, 1),
        purpose="Laguna costera, manglar y barra de playa de la Ciénaga de los Manatíes, de Punta Roca hacia el oriente "
                "(unos 2,2 × 0,9 km). Tres mediciones reales por escena de Sentinel-2, una por año desde 2018 más la "
                "más reciente: la orilla de la barra (NDWI, con la espuma contada como mar), la superficie de agua de "
                "la laguna sin conexión con el mar y el verdor (NDVI) de la vegetación densa que había en 2018. Las "
                "imágenes muestran qué cambió y cuándo; no dicen por qué. La causa del deterioro está en discusión y "
                "no se infiere de estos datos. Píxeles de 10 m: el borde del manglar y de la laguna tiene un margen de "
                "un píxel. Sin corrección de marea, oleaje ni nivel del agua.",
        indicators=["GEN-SUPERFICIE", "CAL-DIAS-ULTIMA-OBS", "HID-DESPL-COSTA", "HID-TASA-COSTA", "AGR-NDVI",
                    "AGR-NDVI-DELTA"]))
    cargar_costa(db, am, analyst, "costa_manaties.json", "costa_manaties", COSTA_MAN_BBOX)
    d = json.loads((Path(__file__).parent / "data" / "costa_manaties.json").read_text(encoding="utf-8"))
    for e in d["escenas"]:
        when = datetime.fromisoformat(e["acquired"].replace("Z", "+00:00")).replace(tzinfo=None)
        common = dict(acquisition_date=when, cloud_cover_pct=e["cloud_pct_area"], spatial_resolution_m=10,
                      quality="buena", nature="medicion_calculada", source_code="sentinel2",
                      method=d["metodo_cobertura"], notes=f"Escena {e['scene_id']}")
        for var, val, unit, u in (("ndvi_medio", e["ndvi_medio"], "adimensional", 0.03),
                                  ("agua_ha", e["agua_ha"], "ha", 1.0),
                                  ("vegetacion_densa_ha", e["vegetacion_densa_ha"], "ha", 1.0)):
            add_observation(db, am, analyst, ObservationIn(kind="medicion", variable=var, value=val, unit=unit,
                                                           uncertainty=u, **common), simulated=False, origin="sentinel2")
    _rule(db, am, analyst, "HID-DESPL-COSTA", "gt", 15, "preventiva", "Retroceso medio de la barra > 15 m", "cambio_fisico",
          "Registrar fotos desde los puntos fijos de la barra y comparar con la imagen satelital más reciente")
    _rule(db, am, analyst, "AGR-NDVI-DELTA", "lt", -0.15, "alta", "Pérdida de verdor del manglar de 2018 > 0,15",
          "cambio_fisico",
          "Verificar en campo el estado del manglar en los tramos con menor verdor y enviar el expediente a la "
          "autoridad ambiental")
    return am


def _rule(db: Session, area, analyst: User, code, op, thr, level, name, atype="umbral_superado", action=""):
    db.add(AlertRule(area_id=area.id, indicator_code=code, operator=op, threshold=thr, level=level, name=name,
                     alert_type=atype, recommended_action=action, created_by=analyst.id))


def seed_demo(db: Session, users: dict[str, User]) -> None:
    from .api.areas import create_area
    from .api.observations import add_observation
    from .services.alerts import evaluate_rules
    from .services.indicators import run_analysis

    analyst = users["analista"]
    if db.scalars(select(DataSource)).first() is None:
        seed_sources(db)
    today = datetime(2026, 11, 1)

    def rule(area, code, op, thr, level, name, atype="umbral_superado", action=""):
        db.add(AlertRule(area_id=area.id, indicator_code=code, operator=op, threshold=thr, level=level, name=name,
                         alert_type=atype, recommended_action=action, created_by=analyst.id))

    def obs(area, _real=False, **kw):
        kw.setdefault("source_code", "manual")
        if _real:
            return add_observation(db, area, analyst, ObservationIn(**kw), simulated=False, origin="sentinel2")
        return add_observation(db, area, analyst, ObservationIn(**kw), simulated=True, origin="demo")

    aviso = ("Lugar real; las observaciones, inspecciones e imágenes de esta área son SIMULADAS para mostrar el "
             "funcionamiento de SAT-GRD y no describen el estado real del sitio. El clima y el relieve de la pestaña "
             "«Clima y relieve» sí se consultan en vivo en fuentes abiertas.")

    am = seed_manaties(db, analyst)
    a0 = seed_palomino(db, analyst)

    # 1. Infraestructura: Puente Pumarejo (geometría de OpenStreetMap)
    a1 = create_area(db, analyst, AreaIn(
        name="Puente Pumarejo (ejemplo)", domain="infraestructura", observation_type="Inspección de puente y asentamientos",
        geometry=PUMAREJO, country="Colombia", admin_location="Barranquilla (Atlántico) – Sitionuevo (Magdalena)",
        responsible="Analista", periodicity_days=365, monitoring_start=today - timedelta(days=1460),
        purpose="Seguimiento de inspecciones principales y de asentamientos del terraplén de acceso. " + aviso,
        indicators=["GEN-LONGITUD", "CAL-DIAS-ULTIMA-OBS", "CAL-PROPORCION-VALIDA", "GES-DIAS-INSPECCION",
                    "INF-CONDICION-INSPECCION", "INF-DESPL-VERTICAL", "GEO-VEL-DESPL", "GEO-ACEL-DESPL"]), simulated=True)
    for days, cond, note in ((1400, 2, "Juntas de expansión con suciedad acumulada"),
                             (1010, 2, "Sin novedades estructurales visibles"),
                             (560, 3, "Fisuras en losa de aproximación del estribo oriental; drenaje obstruido")):
        obs(a1, kind="inspeccion", variable="condicion_inspeccion", value=cond, unit="1-5",
            acquisition_date=today - timedelta(days=days), quality="buena", nature="validado",
            method="Inspección visual principal (simulada)", notes=note)
    for i in range(9):
        t = i * 90
        obs(a1, kind="medicion", variable="desplazamiento_vertical_mm", value=round(-(0.006 * t + 0.00004 * t * t), 2),
            unit="mm", uncertainty=2.0, acquisition_date=today - timedelta(days=720 - t), quality="buena",
            method="Nivelación de precisión en terraplén de acceso oriental (simulada)", source_code="gnss_topo")
    rule(a1, "INF-CONDICION-INSPECCION", "gte", 4, "alta", "Condición deficiente (≥ 4)", "revision_profesional",
         "Inspección especial por ingeniería estructural")
    rule(a1, "GES-DIAS-INSPECCION", "gt", 365, "preventiva", "Inspección principal vencida (> 365 días)",
         "inspeccion_pendiente", "Programar inspección principal")
    rule(a1, "INF-DESPL-VERTICAL", "abs_gt", 20, "alta", "Asentamiento acumulado del terraplén > 20 mm",
         action="Verificar referencias de nivelación y revisar la losa de aproximación")
    rule(a1, "GEO-VEL-DESPL", "abs_gt", 10, "preventiva", "Velocidad de asentamiento > 10 mm/año", "tendencia_anormal")
    rule(a1, "GEO-ACEL-DESPL", "abs_gt", 5, "alta", "Aceleración del asentamiento > 5 mm/año²",
         "aceleracion_desplazamiento")

    # 2. Territorio y riesgos: línea de costa REAL de Puerto Colombia trazada con Sentinel-2
    a2 = create_area(db, analyst, AreaIn(
        name="Litoral de Puerto Colombia", domain="riesgos", observation_type="Erosión costera",
        geometry=COSTA_PC, country="Colombia", admin_location="Puerto Colombia (Atlántico)",
        responsible="Analista", periodicity_days=365, monitoring_start=datetime(2018, 1, 1),
        purpose="Posición de la orilla entre el casco urbano y Pradomar, una escena despejada por año desde 2018. "
                "Cada línea se trazó con el índice de agua NDWI de Sentinel-2 a 10 m. No hay corrección de marea "
                "ni de oleaje: diferencias menores de unos 10 a 15 m pueden deberse a eso.",
        indicators=["GEN-SUPERFICIE", "CAL-DIAS-ULTIMA-OBS", "HID-DESPL-COSTA", "HID-TASA-COSTA"]))
    cargar_costa(db, a2, analyst, "costa_puerto_colombia.json", "costa", COSTA_PC_BBOX)
    rule(a2, "HID-DESPL-COSTA", "gt", 15, "preventiva", "Retroceso medio de la costa > 15 m", "cambio_fisico",
          "Contrastar con datos de marea y repetir la medición con imagen de alta resolución")

    # 3. Agricultura y ganadería: bloque de banano en Zona Bananera, con NDVI REAL de Sentinel-2
    a3 = create_area(db, analyst, AreaIn(
        name="Bloque de banano, Zona Bananera", domain="agricultura", observation_type="Vigor vegetal (NDVI)",
        geometry=BANANERA, country="Colombia", admin_location="Zona Bananera (Magdalena)",
        responsible="Analista", periodicity_days=15, monitoring_start=datetime(2024, 12, 1),
        purpose="Vigor del cultivo frente a lluvia y sequía. El polígono es un bloque de muestreo de 76 ha dentro "
                "de la zona bananera y no corresponde a un predio identificado. Los valores de NDVI son reales: "
                "se calcularon con escenas Sentinel-2 L2A, enmascarando nubes y sombras con la capa SCL."))
    ndvi = json.loads((Path(__file__).parent / "data" / "ndvi_zona_bananera.json").read_text(encoding="utf-8"))
    for e in ndvi["escenas"]:
        if e["ndvi_mean"] is None:
            continue
        obs(a3, kind="medicion", variable="ndvi_medio", value=e["ndvi_mean"], unit="adimensional", uncertainty=0.02,
            acquisition_date=datetime.fromisoformat(e["acquired"].replace("Z", "+00:00")).replace(tzinfo=None),
            cloud_cover_pct=e["cloud_pct_area"], spatial_resolution_m=10,
            quality="buena" if e["cloud_pct_area"] < 5 else "aceptable", nature="medicion_calculada",
            method="Media zonal de NDVI (B08−B04)/(B08+B04) sobre Sentinel-2 L2A, píxeles válidos según SCL",
            notes=f"Escena {e['scene_id']} · {e['valid_pixels']} de {e['area_pixels']} píxeles válidos · "
                  f"desviación {e['ndvi_std']}", source_code="sentinel2", _real=True)
    rule(a3, "AGR-NDVI-DELTA", "lt", -0.15, "preventiva", "Caída de NDVI > 0,15 frente a la línea base",
         "deterioro_persistente", "Verificar en campo riego, drenaje y sanidad del cultivo")

    # 4. Ciudades: microcuenca del arroyo de la 84 en Barranquilla
    a4 = create_area(db, analyst, AreaIn(
        name="Arroyo de la 84, Barranquilla (ejemplo)", domain="urbano",
        observation_type="Impermeabilización y anegamientos", geometry=ARROYO84, country="Colombia",
        admin_location="Barranquilla (Atlántico), localidad Riomar", responsible="Analista", periodicity_days=90,
        monitoring_start=today - timedelta(days=1825),
        purpose="Crecimiento de superficie construida en la microcuenca y zonas anegadas tras aguaceros. "
                "Delimitación aproximada alrededor del cauce canalizado. " + aviso,
        indicators=["GEN-SUPERFICIE", "CAL-DIAS-ULTIMA-OBS", "URB-CAMBIO-SUP-EDIFICADA", "RIE-SUP-AFECTADA",
                    "RIE-CAMBIO-SUP-AFECTADA"]), simulated=True)
    for k, (days, ha) in enumerate(((1800, 61.0), (1440, 63.4), (1080, 66.1), (720, 68.0), (360, 71.9), (30, 74.6))):
        obs(a4, kind="medicion", variable="superficie_edificada_ha", value=ha, unit="ha", uncertainty=1.5,
            acquisition_date=today - timedelta(days=days), quality="aceptable", spatial_resolution_m=10,
            method="Clasificación de superficie construida sobre Sentinel-2 (simulada)")
    for days, d in ((400, 0.0012), (40, 0.0019)):
        cx, cy = ARROYO84_LINEA[2]
        obs(a4, kind="geometria", variable="zona_afectada", geometry=_square(cx, cy, d),
            acquisition_date=today - timedelta(days=days), quality="aceptable",
            method="Delimitación de anegamiento con reportes y fotos de campo (simulada)")
    rule(a4, "URB-CAMBIO-SUP-EDIFICADA", "gt", 10, "preventiva",
         "Superficie construida crece > 10 % frente a la línea base", "revision_profesional",
         "Revisar la capacidad del canal y del drenaje pluvial con la autoridad de la cuenca")
    rule(a4, "RIE-CAMBIO-SUP-AFECTADA", "gt", 0, "alta", "La zona anegada creció respecto del evento anterior",
         "cambio_fisico", "Inspeccionar el canal y los sumideros del sector")

    db.flush()
    from .models import Area

    for area in (am, a0, a1, a2, a3, a4):
        r = run_analysis(db, area, "carga_demo", analyst.id)
        evaluate_rules(db, area, r, "sistema (ejemplo)")


def archive_demo_areas(db: Session) -> int:
    """En el servidor público las áreas de ejemplo (simuladas) no se muestran: se archivan, no se borran, aunque
    alguien les haya agregado fotos reales. La administración puede verlas y restaurarlas en «Áreas archivadas»;
    una que se restaure a mano no se vuelve a archivar."""
    from .models import Area, AuditLog

    # Si la administración restauró una a mano, se respeta.
    restored = select(AuditLog.entity_id).where(AuditLog.entity == "area", AuditLog.action == "restaurada")
    return db.execute(update(Area).where(Area.is_simulated.is_(True), Area.archived.is_(False), Area.id.not_in(restored))
                      .values(archived=True)).rowcount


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
            print("Datos de ejemplo SIMULADOS cargados.")
        elif args.demo:
            # Instalaciones con la demostración ya cargada (base persistente) reciben los casos reales nuevos.
            from .services.alerts import evaluate_rules
            from .services.indicators import run_analysis

            for nombre, fn in ((MANATIES, seed_manaties), (PALOMINO, seed_palomino)):
                if db.scalars(select(Area).where(Area.name == nombre)).first():
                    continue
                a = fn(db, users["analista"])
                db.flush()
                evaluate_rules(db, a, run_analysis(db, a, "carga_demo", users["analista"].id), "sistema (ejemplo)")
                print(f"Caso real agregado: {nombre}.")
        if os.environ.get("DEMO_ACCOUNTS") != "1":
            n = archive_demo_areas(db)
            if n:
                print(f"Áreas de ejemplo archivadas: {n}.")
        from .services.ledger import backfill

        n = backfill(db)
        if n:
            print(f"Registro encadenado: {n} área(s) anteriores registradas de forma retroactiva.")
        db.commit()
    print("Semilla aplicada.")


if __name__ == "__main__":
    main()
