"""Firma Ed25519 de los expedientes.

La clave privada se toma de SIGNING_KEY_B64 (32 bytes en base64). Si no está
definida, se genera una y se guarda en STORAGE_DIR/.signing_key (permisos 600)
para que sobreviva a los reinicios. La clave pública y su huella se publican en
/api/public/signing-key y deben publicarse también fuera de la instancia
(repositorio, sitio de la organización) para que una autoridad pueda contrastarlas.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
from functools import lru_cache

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from ..config import settings

log = logging.getLogger("satgrd.signing")


def seed_from_secret(value: str) -> bytes:
    """32 bytes en base64 se usan tal cual. Cualquier otro secreto (p. ej., el valor aleatorio que
    genera Render) se convierte en semilla con SHA-256, de forma estable."""
    try:
        raw = base64.b64decode(value, validate=True)
        if len(raw) == 32:
            return raw
    except ValueError:
        pass
    if len(value) < 32:
        raise RuntimeError("SIGNING_KEY_B64 es demasiado corta: use 32 bytes en base64 o un secreto aleatorio largo")
    return hashlib.sha256(value.encode("utf-8")).digest()


@lru_cache(maxsize=1)
def private_key() -> Ed25519PrivateKey:
    if settings.signing_key_b64:
        return Ed25519PrivateKey.from_private_bytes(seed_from_secret(settings.signing_key_b64))
    path = settings.storage_dir / ".signing_key"
    if path.exists():
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(path.read_text().strip()))
    if settings.environment == "production":
        raise RuntimeError("Defina SIGNING_KEY_B64 en producción")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = os.urandom(32)
    path.write_text(base64.b64encode(raw).decode())
    os.chmod(path, 0o600)
    log.warning("Clave de firma generada en %s (solo desarrollo)", path)
    return Ed25519PrivateKey.from_private_bytes(raw)


def public_key_raw() -> bytes:
    return private_key().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def public_key_b64() -> str:
    return base64.b64encode(public_key_raw()).decode()


def fingerprint() -> str:
    h = hashlib.sha256(public_key_raw()).hexdigest()[:32].upper()
    return " ".join(h[i:i + 4] for i in range(0, 32, 4))


def sign(message: str) -> str:
    return base64.b64encode(private_key().sign(message.encode("utf-8"))).decode()


def verify(message: str, signature_b64: str, public_b64: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_b64)).verify(
            base64.b64decode(signature_b64), message.encode("utf-8"))
        return True
    except Exception:  # firma inválida o datos mal formados
        return False
