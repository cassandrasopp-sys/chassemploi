"""Dépendances communes des routes : session, utilisatrice courante, accès aux ressources."""

from __future__ import annotations

from typing import Annotated, Any, TypeVar

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import AIError, AIUnavailable
from app.core.security import SESSION_COOKIE, decode_session_token
from app.db.base import get_db
from app.models import Job, JobMatch, User

DB = Annotated[Session, Depends(get_db)]
T = TypeVar("T")


def get_current_user(db: DB, token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée ou absente.")
    if not token or (decoded := decode_session_token(token)) is None:
        raise unauthorized
    user_id, version = decoded
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != version:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def owned[T](db: Session, model: type[T], item_id: int, user: User) -> T:
    """Charge une ressource en vérifiant qu'elle appartient à l'utilisatrice (404 sinon, sans fuite d'existence)."""
    item: Any = db.get(model, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ressource introuvable.")
    return item


def get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offre introuvable.")
    return job


def get_match(db: Session, user: User, job_id: int, *, create: bool = False) -> JobMatch | None:
    match = db.scalar(select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == job_id))
    if match is None and create:
        from app.services.normalization import sha
        from app.services.scoring import SCORING_VERSION, profile_hash, score_job

        job = get_job(db, job_id)
        result = score_job(job, user.profile, user.criteria)
        match = JobMatch(
            user_id=user.id, job_id=job.id, eligible=result.eligible, exclusion_reasons=result.exclusion_reasons,
            heuristic_score=result.score, score=result.score, breakdown=result.breakdown,
            input_hash=sha(job.content_hash, profile_hash(user.profile, user.criteria), SCORING_VERSION),
        )  # fmt: skip
        db.add(match)
        db.commit()
    return match


def ai_http_error(exc: Exception) -> HTTPException:
    """Traduit les erreurs IA : 503 si non configurée (état normal sans clé), 502 pour un échec d'appel."""
    if isinstance(exc, AIUnavailable):
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Fonction IA non configurée : ajoutez ANTHROPIC_API_KEY côté serveur pour l'activer.",
        )
    if isinstance(exc, AIError):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    raise exc
