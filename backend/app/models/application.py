"""Candidatures, documents (CV, lettres) et contacts recruteurs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, UTCDateTime
from app.models.job import Job

# Ordre = progression naturelle dans le Kanban.
APPLICATION_STATUSES = [
    "to_review",  # À examiner
    "favorite",  # Favori
    "preparing",  # Dossier en préparation
    "ready",  # Prête à envoyer
    "sent",  # Envoyée
    "interview",  # Entretien
    "technical_test",  # Test technique
    "rejected",  # Refusée
    "offer",  # Proposition reçue
    "accepted",  # Acceptée
]


class CVDocument(Base):
    """CV importé (fichier d'origine conservé dans le stockage privé)."""

    __tablename__ = "cv_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    mime_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text, default="")
    # Structure extraite par l'IA (None tant que l'analyse n'a pas eu lieu).
    parsed: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class CVVersion(Base):
    """Version structurée d'un CV, éventuellement adaptée à une offre.

    `changes` liste chaque modification proposée par l'IA avec son état
    (pending/accepted/rejected) : seules les modifications acceptées sont
    appliquées à `content`, aucun fait n'est modifié sans validation.
    """

    __tablename__ = "cv_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("cv_documents.id", ondelete="SET NULL"))
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300))
    template: Mapped[str] = mapped_column(String(30), default="latex")
    # Pays dont les usages de CV sont appliqués à l'export (langue des rubriques, informations
    # personnelles, niveaux de langue) — voir services/cv_conventions.py.
    country: Mapped[str] = mapped_column(String(2), default="FR")
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    base_content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    origin: Mapped[str] = mapped_column(String(20), default="profile")  # profile | import | tailored
    ai_model: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class CoverLetter(Base):
    __tablename__ = "cover_letters"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(20), default="manual")  # manual | ai
    ai_model: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    # Copie des informations clés : la candidature reste lisible si l'offre est purgée.
    title: Mapped[str] = mapped_column(String(400))
    company: Mapped[str | None] = mapped_column(String(300))
    country: Mapped[str | None] = mapped_column(String(2))
    city: Mapped[str | None] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), default="to_review", index=True)
    mode: Mapped[str] = mapped_column(String(20), default="assisted")  # assisted | prefill | api
    cv_version_id: Mapped[int | None] = mapped_column(ForeignKey("cv_versions.id", ondelete="SET NULL"))
    cover_letter_id: Mapped[int | None] = mapped_column(ForeignKey("cover_letters.id", ondelete="SET NULL"))
    notes: Mapped[str] = mapped_column(Text, default="")
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # "user_declared" : l'utilisatrice déclare avoir envoyé via le formulaire officiel.
    # "api_confirmed" : accusé de réception technique d'une intégration autorisée.
    sent_confirmation: Mapped[str | None] = mapped_column(String(20))
    confirmation_ref: Mapped[str | None] = mapped_column(String(200))
    next_followup_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    events: Mapped[list[ApplicationEvent]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationEvent.occurred_at.desc()",
    )
    job: Mapped[Job | None] = relationship(lazy="joined")
    # Chargé à la demande : sert à vérifier que le CV choisi est adapté au pays de l'offre.
    cv_version: Mapped[CVVersion | None] = relationship(lazy="select")


class ApplicationEvent(Base):
    """Historique et agenda d'une candidature (changement de statut, note, entretien, relance)."""

    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # status | note | interview | followup | document
    label: Mapped[str] = mapped_column(String(400), default="")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Renseigné pour les événements d'agenda (entretien, relance planifiée).
    scheduled_for: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    reminded: Mapped[bool] = mapped_column(Boolean, default=False)

    application: Mapped[Application] = relationship(back_populates="events")


class RecruiterContact(Base):
    """Contact professionnel public lié à une offre, toujours accompagné de sa source."""

    __tablename__ = "recruiter_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    company: Mapped[str | None] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(30))  # person | hr_email | careers_page | linkedin_search
    name: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(50))
    url: Mapped[str | None] = mapped_column(String(1000))
    source_label: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    confidence: Mapped[str] = mapped_column(String(10))  # high | medium | low
    origin: Mapped[str] = mapped_column(String(20))  # posting | derived | ai_search
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
