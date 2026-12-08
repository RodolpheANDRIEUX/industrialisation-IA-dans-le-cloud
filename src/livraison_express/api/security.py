"""Authentification par clé d'API (en-tête `X-API-Key`), cours 2 et ADR 0007.

Le serveur ne connaît que l'empreinte SHA-256 des clés (`LIVRAISON_API_KEY_HASHES`) : une fuite
de sa configuration ne livre aucune clé utilisable. Plusieurs empreintes peuvent être actives en
même temps, ce qui permet la rotation : on ajoute la nouvelle clé, les clients basculent, puis on
retire l'ancienne. La comparaison se fait en temps constant.
"""

import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

API_KEY_HEADER = "X-API-Key"

_api_key_header = APIKeyHeader(name=API_KEY_HEADER, auto_error=False, description="Clé d'API fournie par l'exploitant.")


def hash_api_key(api_key: str) -> str:
    """Empreinte SHA-256 (hexadécimale) d'une clé : c'est elle que le serveur garde."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def generate_api_key() -> str:
    """Nouvelle clé aléatoire de 256 bits, encodée pour passer dans un en-tête HTTP."""
    return secrets.token_urlsafe(32)


def require_api_key(request: Request, api_key: Annotated[str | None, Security(_api_key_header)]) -> None:
    """Dépendance FastAPI : refuse la requête (401) sans clé valide, si l'authentification est active.

    Raises:
        HTTPException: 401 si la clé est absente ou inconnue.
    """
    expected_hashes: list[str] = request.app.state.settings.api_key_hashes
    if not expected_hashes:
        return
    if api_key is not None:
        candidate = hash_api_key(api_key)
        # Toutes les empreintes sont comparées : la durée ne dit pas laquelle a failli correspondre.
        matches = [hmac.compare_digest(candidate, expected) for expected in expected_hashes]
        if any(matches):
            return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Clé d'API absente ou invalide.",
        headers={"WWW-Authenticate": API_KEY_HEADER},
    )
