"""Cycle de vie du compte : création, export RGPD, suppression définitive."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import (
    Application,
    CoachConversation,
    CoverLetter,
    CVDocument,
    CVVersion,
    Insight,
    JobMatch,
    Notification,
    Profile,
    RecruiterContact,
    SearchCriteria,
    TaskRun,
    User,
)
from app.services import cv_files
from app.services.defaults import DEFAULT_WEIGHTS, INITIAL_CRITERIA, INITIAL_PROFILE


def create_user(db: Session, email: str, password: str, full_name: str) -> User:
    user = User(
        email=email.lower().strip(), password_hash=hash_password(password), full_name=full_name.strip()
    )
    seed = get_settings().seed_initial_profile
    user.profile = Profile(**(INITIAL_PROFILE if seed else {}))
    user.criteria = SearchCriteria(**(INITIAL_CRITERIA if seed else {"weights": DEFAULT_WEIGHTS}))
    db.add(user)
    db.commit()
    return user


def _rows(db: Session, model: Any, user_id: int) -> list[dict[str, Any]]:
    result = []
    for row in db.scalars(select(model).where(model.user_id == user_id)):
        result.append(
            {c.name: getattr(row, c.name) for c in model.__table__.columns if c.name != "storage_key"}
        )
    return result


def export_user_data(db: Session, user: User) -> dict[str, Any]:
    """Export complet des données personnelles (droit d'accès et de portabilité)."""
    profile = {c.name: getattr(user.profile, c.name) for c in Profile.__table__.columns}
    criteria = {c.name: getattr(user.criteria, c.name) for c in SearchCriteria.__table__.columns}
    conversations = [
        {"title": c.title, "created_at": c.created_at,
         "messages": [{"role": m.role, "text": m.text, "created_at": m.created_at} for m in c.messages]}
        for c in db.scalars(select(CoachConversation).where(CoachConversation.user_id == user.id))
    ]  # fmt: skip
    applications = []
    for app in db.scalars(select(Application).where(Application.user_id == user.id)):
        data = {c.name: getattr(app, c.name) for c in Application.__table__.columns}
        data["events"] = [{"kind": e.kind, "label": e.label, "occurred_at": e.occurred_at,
                           "scheduled_for": e.scheduled_for} for e in app.events]  # fmt: skip
        applications.append(data)
    return {
        "account": {"email": user.email, "full_name": user.full_name, "created_at": user.created_at},
        "profile": profile,
        "search_criteria": criteria,
        "applications": applications,
        "cv_documents": _rows(db, CVDocument, user.id),
        "cv_versions": _rows(db, CVVersion, user.id),
        "cover_letters": _rows(db, CoverLetter, user.id),
        "recruiter_contacts": _rows(db, RecruiterContact, user.id),
        "job_matches": _rows(db, JobMatch, user.id),
        "notifications": _rows(db, Notification, user.id),
        "insights": _rows(db, Insight, user.id),
        "coach_conversations": conversations,
    }


def delete_user(db: Session, user: User) -> None:
    """Efface le compte, toutes les données rattachées et les fichiers stockés (droit à l'effacement)."""
    cv_files.delete_all(user.id)
    # Suppressions explicites : indépendantes du support des cascades par le moteur SQL.
    for model in (Application, CoachConversation):
        for row in db.scalars(select(model).where(model.user_id == user.id)):
            db.delete(row)
    # Vidage immédiat : les cascades SQL déclenchées plus bas ne doivent pas devancer ces suppressions.
    db.flush()
    owned_models: tuple[Any, ...] = (
        CVVersion,
        CVDocument,
        CoverLetter,
        RecruiterContact,
        JobMatch,
        Notification,
        Insight,
        TaskRun,
    )
    for owned_model in owned_models:
        db.execute(delete(owned_model).where(owned_model.user_id == user.id))
    db.delete(user)
    db.commit()
