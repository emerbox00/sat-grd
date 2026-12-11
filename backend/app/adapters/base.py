"""Adaptadores de fuentes de datos.

Cada adaptador implementa `health()` con una comprobación real. Si no hay
credenciales o la red no responde, el estado lo refleja: nunca se informa una
conexión exitosa que no se haya verificado.
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx

from ..config import settings


@dataclass
class Health:
    status: str  # conectada | no_configurada | desconectada | error
    detail: str


class Adapter:
    code: str = ""

    def health(self) -> Health:  # pragma: no cover - interfaz
        raise NotImplementedError


class ManualAdapter(Adapter):
    code = "manual"

    def health(self) -> Health:
        d = settings.storage_dir
        try:
            d.mkdir(parents=True, exist_ok=True)
            probe = d / ".probe"
            probe.write_text("ok")
            probe.unlink()
        except OSError as exc:
            return Health("error", f"El almacenamiento local no es escribible: {exc}")
        return Health("conectada", "Carga manual disponible (almacenamiento local escribible)")


class HttpProbeAdapter(Adapter):
    url: str = ""

    def health(self) -> Health:
        try:
            r = httpx.get(self.url, timeout=settings.external_timeout_s,
                          headers={"User-Agent": settings.nominatim_user_agent})
        except httpx.HTTPError as exc:
            return Health("desconectada", f"Sin respuesta de {self.url}: {type(exc).__name__}: {exc}")
        if r.status_code >= 400:
            return Health("error", f"{self.url} respondió HTTP {r.status_code}")
        return Health("conectada", f"{self.url} respondió HTTP {r.status_code}")


class CopernicusStacAdapter(HttpProbeAdapter):
    """Catálogo STAC público de Copernicus Data Space (búsqueda sin credenciales).

    La descarga de productos requiere credenciales CDSE (Fase 2).
    """

    code = "copernicus_stac"

    @property
    def url(self) -> str:  # type: ignore[override]
        return settings.copernicus_stac_url

    def health(self) -> Health:
        h = super().health()
        if h.status == "conectada" and not (settings.cdse_client_id and settings.cdse_client_secret):
            h.detail += ". Catálogo accesible; la descarga requiere CDSE_CLIENT_ID/CDSE_CLIENT_SECRET (no configuradas)"
        return h

    def search(self, bbox: list[float], date_from: str, date_to: str, collection: str, limit: int = 20) -> dict:
        body = {"bbox": bbox, "datetime": f"{date_from}T00:00:00Z/{date_to}T23:59:59Z",
                "collections": [collection], "limit": limit}
        r = httpx.post(f"{self.url.rstrip('/')}/search", json=body, timeout=settings.external_timeout_s * 2)
        r.raise_for_status()
        return r.json()


class NominatimAdapter(HttpProbeAdapter):
    code = "nominatim"

    @property
    def url(self) -> str:  # type: ignore[override]
        return f"{settings.nominatim_url.rstrip('/')}/status"


class OpenMeteoAdapter(Adapter):
    code = "open_meteo"

    def health(self) -> Health:
        from datetime import date, timedelta

        from ..services.external import ARCHIVE, ExternalError, _get

        d = (date.today() - timedelta(days=10)).isoformat()
        try:
            data = _get(ARCHIVE, {"latitude": 10.96, "longitude": -74.8, "start_date": d, "end_date": d,
                                  "daily": "precipitation_sum", "timezone": "auto"})
        except ExternalError as exc:
            return Health("desconectada", str(exc))
        if not data.get("daily", {}).get("time"):
            return Health("error", "Open-Meteo respondió sin datos diarios")
        return Health("conectada", f"Archivo histórico de Open-Meteo respondió con datos del {d}")


class CopernicusDemAdapter(Adapter):
    code = "copernicus_dem"

    def health(self) -> Health:
        from ..services.external import ExternalError, elevations

        try:
            z = elevations([(-74.8, 10.96)])
        except ExternalError as exc:
            return Health("desconectada", str(exc))
        if z[0] is None:
            return Health("error", "El servicio de elevación no devolvió valor para el punto de prueba")
        return Health("conectada", f"Copernicus DEM GLO-90 vía Open-Meteo respondió ({z[0]:.0f} m en el punto de prueba)")


class EarthSearchAdapter(HttpProbeAdapter):
    code = "earth_search"
    url = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a"


class PlanetaryComputerAdapter(HttpProbeAdapter):
    code = "planetary_computer"
    url = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc"


class GlofasAdapter(HttpProbeAdapter):
    code = "glofas"
    url = "https://flood-api.open-meteo.com/v1/flood?latitude=10.96&longitude=-74.76&daily=river_discharge&forecast_days=1"


class MarineAdapter(HttpProbeAdapter):
    code = "open_meteo_marine"
    url = "https://marine-api.open-meteo.com/v1/marine?latitude=11.0&longitude=-74.85&daily=wave_height_max&forecast_days=1&timezone=auto"


class OverpassAdapter(HttpProbeAdapter):
    code = "overpass"

    @property
    def url(self) -> str:  # type: ignore[override]
        return settings.overpass_url.replace("/interpreter", "/status")


class UsgsAdapter(HttpProbeAdapter):
    code = "usgs"
    url = "https://earthquake.usgs.gov/fdsnws/event/1/version"


class EnsoAdapter(HttpProbeAdapter):
    code = "noaa_enso"
    url = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"


class IdeamAlertsAdapter(HttpProbeAdapter):
    code = "ideam_alertas"
    url = "https://bart.ideam.gov.co/ospa/DatosAbiertos/"


class DatosGovAdapter(HttpProbeAdapter):
    """datos.gov.co (Socrata): niveles del IDEAM y emergencias de la UNGRD."""

    def __init__(self, code: str, dataset: str):
        self.code = code
        self.url = f"https://www.datos.gov.co/api/views/{dataset}.json"


class WorldPopAdapter(HttpProbeAdapter):
    code = "worldpop"
    url = "https://worldpop.arcgis.com/arcgis/rest/services/WorldPop_Total_Population_100m/ImageServer?f=json"


class FirmsAdapter(Adapter):
    code = "firms"

    def health(self) -> Health:
        if not settings.firms_map_key:
            return Health("no_configurada", "Falta la clave gratuita FIRMS_MAP_KEY (firms.modaps.eosdis.nasa.gov/api/map_key/)")
        url = f"https://firms.modaps.eosdis.nasa.gov/mapserver/mapkey_status/?MAP_KEY={settings.firms_map_key}"
        try:
            r = httpx.get(url, timeout=settings.external_timeout_s)
        except httpx.HTTPError as exc:
            return Health("desconectada", f"Sin respuesta de NASA FIRMS: {type(exc).__name__}")
        if r.status_code >= 400:
            return Health("error", f"NASA FIRMS respondió HTTP {r.status_code}")
        return Health("conectada", "NASA FIRMS aceptó la clave")


IMPLEMENTED = {"manual", "copernicus_stac", "nominatim", "open_meteo", "copernicus_dem", "earth_search", "planetary_computer",
               "glofas", "open_meteo_marine", "overpass", "firms", "usgs", "noaa_enso",
               "ideam_alertas", "ideam_niveles", "ungrd", "worldpop"}


class NotConfiguredAdapter(Adapter):
    def __init__(self, code: str, detail: str):
        self.code = code
        self._detail = detail

    def health(self) -> Health:
        return Health("no_configurada", self._detail)


def get_adapter(code: str) -> Adapter:
    if code == "manual":
        return ManualAdapter()
    if code == "copernicus_stac":
        return CopernicusStacAdapter()
    if code == "nominatim":
        return NominatimAdapter()
    if code == "planetary_computer":
        return PlanetaryComputerAdapter()
    if code == "earth_search":
        return EarthSearchAdapter()
    if code == "open_meteo":
        return OpenMeteoAdapter()
    if code == "copernicus_dem":
        return CopernicusDemAdapter()
    if code == "glofas":
        return GlofasAdapter()
    if code == "open_meteo_marine":
        return MarineAdapter()
    if code == "overpass":
        return OverpassAdapter()
    if code == "firms":
        return FirmsAdapter()
    if code == "usgs":
        return UsgsAdapter()
    if code == "noaa_enso":
        return EnsoAdapter()
    if code == "ideam_alertas":
        return IdeamAlertsAdapter()
    if code == "ideam_niveles":
        return DatosGovAdapter(code, "bdmn-sqnh")
    if code == "ungrd":
        return DatosGovAdapter(code, "2343-nuqp")
    if code == "worldpop":
        return WorldPopAdapter()
    return NotConfiguredAdapter(code, "Integración prevista para fases posteriores; no hay conector implementado")
