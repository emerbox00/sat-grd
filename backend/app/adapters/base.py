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
    return NotConfiguredAdapter(code, "Integración prevista para fases posteriores; no hay conector implementado")
