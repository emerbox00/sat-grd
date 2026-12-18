"""Autenticación por token firmado (HMAC-SHA256) y autorización por roles.

Se usa solo la biblioteca estándar para reducir dependencias. Las contraseñas
se derivan con PBKDF2-SHA256 (600 000 iteraciones, sal aleatoria).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

_ITER = 600_000
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"pbkdf2_sha256${_ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, dk_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, TypeError):
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def create_token(user_id: str) -> str:
    payload = _b64(json.dumps({"sub": user_id, "exp": int(time.time()) + settings.token_ttl_hours * 3600}).encode())
    sig = _b64(hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def decode_token(token: str) -> str | None:
    try:
        payload, sig = token.split(".")
        expected = _b64(hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_unb64(payload))
        if data["exp"] < time.time():
            return None
        return data["sub"]
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


# Lo que el acceso de revisión no abre aunque sea de lectura: descargas pesadas (el expediente publicado se baja
# en VERIFICAR), fotos que nadie ha revisado, correos y áreas archivadas.
GUEST_BLOCKED = ("/expediente.", "/export/", "/field-captures/", "/notificaciones", "/areas/archivadas",
                 "/avisos", "/contactos", "/geo/lugar")


def current_user(
    request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Autenticación requerida")
    uid = decode_token(creds.credentials)
    user = db.get(User, uid) if uid else None
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token inválido o expirado")
    if user.guest and (request.method not in ("GET", "HEAD") or any(x in request.url.path for x in GUEST_BLOCKED)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "El acceso de revisión es solo de lectura. "
                            "Para descargar o crear datos, cree una cuenta gratuita.")
    # Quien pidió solo el rol de observador y espera aprobación puede ver y editar su perfil, nada más.
    if not user.roles and not request.url.path.startswith("/api/auth/"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Su cuenta espera la aprobación de un administrador")
    return user


ROLES = ("administrador", "observador", "capturador", "revisor")
# Roles que una persona puede elegir al registrarse. Los dos quedan activos de inmediato.
# Administrador y revisor solo los asigna un administrador.
SELF_ROLES = ("capturador", "observador")
AUTO_APPROVED = {"capturador", "observador"}


def require_role(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not user.roles & set(roles):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Se requiere rol: {', '.join(roles)}")
        return user

    return dep


writer = require_role("administrador", "observador")
capturer = require_role("administrador", "capturador")
admin_only = require_role("administrador")


def sees_people(user: User) -> bool:
    """Nombre de quien tomó cada foto: observador y administración."""
    return bool(user.roles & {"administrador", "observador"})


def sees_contact(user: User) -> bool:
    """Teléfono y correo de quien tomó cada foto: solo administración. El registro de observador es abierto
    y sin confirmar el correo, así que los datos de contacto no pueden quedar a su alcance."""
    return "administrador" in user.roles


class RateLimiter:
    """Límite en memoria por clave y ventana de 60 s (suficiente para un nodo)."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.time()
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos; espere un minuto")
        q.append(now)


login_limiter = RateLimiter(settings.login_rate_per_min)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "desconocido"
