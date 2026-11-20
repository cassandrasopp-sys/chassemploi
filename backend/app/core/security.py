"""Hachage des mots de passe (Argon2id) et jetons de session (JWT signé HS256).

Le jeton voyage uniquement dans un cookie httpOnly : il n'est jamais lisible par
le JavaScript du frontend, ce qui limite l'impact d'une éventuelle faille XSS.
"""

from __future__ import annotations

import os
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.time import utcnow

# Nom du cookie : surchargé par l'environnement de démonstration, pour que ses sessions ne
# remplacent pas celles de l'application réelle (un navigateur partage les cookies de
# « localhost » quel que soit le port).
SESSION_COOKIE = os.environ.get("SESSION_COOKIE_NAME", "ce_session")
_ALGORITHM = "HS256"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_session_token(user_id: int, token_version: int) -> str:
    settings = get_settings()
    now = utcnow()
    payload = {
        "sub": str(user_id),
        # `ver` permet d'invalider toutes les sessions (changement de mot de passe, déconnexion globale).
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(hours=settings.session_hours),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def decode_session_token(token: str) -> tuple[int, int] | None:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[_ALGORITHM])
        return int(payload["sub"]), int(payload.get("ver", 0))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
