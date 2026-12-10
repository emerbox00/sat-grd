"""Configuración central. Todo valor sensible llega por variables de entorno."""
from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
import unicodedata


def _db_url(url: str) -> str:
    """Neon, Render y otros entregan postgres:// o postgresql:// sin controlador; se usa psycopg 3."""
    for pre in ("postgres://", "postgresql://"):
        if url.startswith(pre):
            return "postgresql+psycopg://" + url[len(pre):]
    return url


def _ascii(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")

_DEV_SECRET = "dev-insecure-secret-change-me"


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "si", "sí"}


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: _db_url(os.getenv("DATABASE_URL", "sqlite:///./satgrd.db")))
    # Guarda también el contenido de las evidencias en la base de datos (útil cuando el disco es efímero).
    files_in_db: bool = field(default_factory=lambda: os.getenv("FILES_IN_DB", "0") == "1")
    secret_key: str = field(default_factory=lambda: os.getenv("SECRET_KEY", _DEV_SECRET))
    token_ttl_hours: int = field(default_factory=lambda: int(os.getenv("TOKEN_TTL_HOURS", "12")))
    # Correos que reciben el rol de administrador al registrarse. No es secreto: el registro no confirma el
    # correo, así que quien figure aquí debe registrarse apenas se despliegue.
    admin_emails: tuple = field(default_factory=lambda: tuple(
        e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "emerbox00@gmail.com").split(",") if e.strip()))
    storage_dir: Path = field(default_factory=lambda: Path(os.getenv("STORAGE_DIR", "./storage")))
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "25")))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in (os.getenv("CORS_ORIGINS") or "http://localhost:5173").split(",") if o.strip()]
    )
    nominatim_url: str = field(default_factory=lambda: os.getenv("NOMINATIM_URL", "https://nominatim.openstreetmap.org"))
    # Las cabeceras HTTP solo admiten ASCII: se quitan tildes y otros caracteres del valor configurado.
    nominatim_user_agent: str = field(
        default_factory=lambda: _ascii(os.getenv("NOMINATIM_USER_AGENT", "SAT-GRD/0.1 (configure-un-contacto@ejemplo.org)"))
    )
    # Focos de calor de NASA FIRMS: la clave es gratuita (firms.modaps.eosdis.nasa.gov/api/map_key/).
    firms_map_key: str | None = field(default_factory=lambda: os.getenv("FIRMS_MAP_KEY") or None)
    overpass_url: str = field(default_factory=lambda: os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter"))
    copernicus_stac_url: str = field(
        default_factory=lambda: os.getenv("COPERNICUS_STAC_URL", "https://stac.dataspace.copernicus.eu/v1")
    )
    cdse_client_id: str | None = field(default_factory=lambda: os.getenv("CDSE_CLIENT_ID") or None)
    cdse_client_secret: str | None = field(default_factory=lambda: os.getenv("CDSE_CLIENT_SECRET") or None)
    external_timeout_s: float = field(default_factory=lambda: float(os.getenv("EXTERNAL_TIMEOUT_S", "8")))
    max_cloud_cover_pct: float = field(default_factory=lambda: float(os.getenv("MAX_CLOUD_COVER_PCT", "60")))
    login_rate_per_min: int = field(default_factory=lambda: int(os.getenv("LOGIN_RATE_PER_MIN", "10")))
    instance_name: str = field(default_factory=lambda: os.getenv("INSTANCE_NAME", "SAT-GRD (instancia de desarrollo)"))
    # Render define RENDER_EXTERNAL_URL automáticamente con la dirección pública del servicio.
    public_url: str = field(default_factory=lambda: os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL")
                            or "http://localhost:8080")
    verifier_url: str = field(default_factory=lambda: os.getenv("VERIFIER_URL") or (
        f"{os.environ['RENDER_EXTERNAL_URL'].rstrip('/')}/verificador.html" if os.getenv("RENDER_EXTERNAL_URL")
        else "/verificador.html"))
    static_dir: Path | None = field(default_factory=lambda: Path(os.environ["STATIC_DIR"]) if os.getenv("STATIC_DIR") else None)
    demo_notice: str = field(default_factory=lambda: os.getenv("DEMO_NOTICE", ""))
    signing_key_b64: str | None = field(default_factory=lambda: os.getenv("SIGNING_KEY_B64") or None)
    clock_skew_tolerance_s: int = field(default_factory=lambda: int(os.getenv("CLOCK_SKEW_TOLERANCE_S", "300")))
    environment: str = field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    # Correo. MAIL_PROVIDER: brevo (API por HTTPS, sirve en Render gratuito, que bloquea SMTP), smtp o registro
    # (no envía; deja el correo en la bandeja de salida). Sin proveedor configurado se usa «registro».
    mail_provider: str = field(default_factory=lambda: (os.getenv("MAIL_PROVIDER") or (
        "brevo" if os.getenv("BREVO_API_KEY") else "smtp" if os.getenv("SMTP_HOST") else "registro")).strip().lower())
    mail_from: str = field(default_factory=lambda: os.getenv("MAIL_FROM", ""))
    mail_from_name: str = field(default_factory=lambda: os.getenv("MAIL_FROM_NAME", "SAT-GRD"))
    brevo_api_key: str | None = field(default_factory=lambda: os.getenv("BREVO_API_KEY") or None)
    smtp_host: str | None = field(default_factory=lambda: os.getenv("SMTP_HOST") or None)
    smtp_port: int = field(default_factory=lambda: int(os.getenv("SMTP_PORT", "587")))
    smtp_user: str | None = field(default_factory=lambda: os.getenv("SMTP_USER") or None)
    smtp_password: str | None = field(default_factory=lambda: os.getenv("SMTP_PASSWORD") or None)
    smtp_security: str = field(default_factory=lambda: os.getenv("SMTP_SECURITY", "starttls").lower())  # starttls | ssl | none
    # Tareas programadas: sellado de la cadena, confirmación de sellos y análisis mensual. El servidor las revisa
    # cada SCHEDULER_INTERVAL_MIN minutos mientras está despierto; un servicio externo puede despertarlo y
    # pedirlas con POST /api/tareas/ejecutar y la cabecera X-Cron-Token.
    scheduler_enabled: bool = field(default_factory=lambda: _bool("SCHEDULER", True))
    scheduler_interval_min: int = field(default_factory=lambda: int(os.getenv("SCHEDULER_INTERVAL_MIN", "30")))
    cron_token: str | None = field(default_factory=lambda: os.getenv("CRON_TOKEN") or None)
    monthly_day: int = field(default_factory=lambda: int(os.getenv("MONTHLY_DAY", "3")))
    anchor_min_hours: float = field(default_factory=lambda: float(os.getenv("ANCHOR_MIN_HOURS", "20")))

    def __post_init__(self) -> None:
        if self.secret_key == _DEV_SECRET:
            if self.environment == "production":
                raise RuntimeError("SECRET_KEY debe definirse en producción")
            warnings.warn("SECRET_KEY de desarrollo en uso; no apto para producción", stacklevel=2)

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


settings = Settings()
