"""Offres collectées et correspondance offre ↔ utilisatrice."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, UTCDateTime


class Job(Base):
    """Offre normalisée. Tout champ absent de la source reste NULL : rien n'est inventé."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source", "external_id"),
        Index("ix_jobs_fingerprint", "fingerprint"),
        Index("ix_jobs_country_status", "country", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    external_id: Mapped[str] = mapped_column(String(200))
    # Empreinte titre+entreprise+ville : repère la même offre publiée sur plusieurs sources.
    fingerprint: Mapped[str] = mapped_column(String(64))
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    # Empreinte du contenu : une offre inchangée n'est ni rescorée ni réanalysée par l'IA.
    content_hash: Mapped[str] = mapped_column(String(64))

    title: Mapped[str] = mapped_column(String(400))
    company: Mapped[str | None] = mapped_column(String(300))
    country: Mapped[str | None] = mapped_column(String(2), index=True)
    city: Mapped[str | None] = mapped_column(String(200))
    work_mode: Mapped[str | None] = mapped_column(String(20))  # onsite | hybrid | remote
    contract_type: Mapped[str | None] = mapped_column(String(30))  # cdi | cdd | ...
    contract_raw: Mapped[str | None] = mapped_column(String(200))
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    salary_period: Mapped[str | None] = mapped_column(String(10))  # year | month | day | hour
    salary_raw: Mapped[str | None] = mapped_column(String(300))
    # Rémunération annualisée et convertie en euros (taux BCE) pour comparer les pays.
    salary_annual_eur_min: Mapped[float | None] = mapped_column(Float)
    salary_annual_eur_max: Mapped[float | None] = mapped_column(Float)
    experience_min_years: Mapped[int | None] = mapped_column(Integer)
    experience_max_years: Mapped[int | None] = mapped_column(Integer)
    experience_raw: Mapped[str | None] = mapped_column(String(300))
    # [{language, level, required}]
    languages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1000))
    apply_url: Mapped[str | None] = mapped_column(String(1000))
    # Données annexes fournies par la source (contact recruteur officiel, identifiant de board…).
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    collected_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    status: Mapped[str] = mapped_column(
        String(20), default="active", index=True
    )  # active | expired | unverified
    link_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    link_status_code: Mapped[int | None] = mapped_column(Integer)


class JobMatch(Base):
    """État d'une offre pour une utilisatrice : filtres impératifs, score, analyse IA, favori."""

    __tablename__ = "job_matches"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id"),
        Index("ix_job_matches_user_score", "user_id", "score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)

    eligible: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    exclusion_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Score affiché : celui de l'IA lorsqu'une analyse existe, sinon le score heuristique.
    score: Mapped[int] = mapped_column(Integer, default=0)
    heuristic_score: Mapped[int] = mapped_column(Integer, default=0)
    # {dimension: {score, weight, details: [...]}} + strengths/missing/risks/recommendations
    breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Empreinte (offre + profil + critères) ayant servi au calcul : évite les recalculs inutiles.
    input_hash: Mapped[str] = mapped_column(String(64), default="")
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    ai_status: Mapped[str] = mapped_column(String(20), default="none")  # none | done | error | refused
    ai_score: Mapped[int | None] = mapped_column(Integer)
    ai_result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ai_model: Mapped[str | None] = mapped_column(String(80))
    ai_prompt_version: Mapped[str | None] = mapped_column(String(40))
    ai_input_hash: Mapped[str | None] = mapped_column(String(64))
    ai_analyzed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ai_error: Mapped[str | None] = mapped_column(Text)

    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    job: Mapped[Job] = relationship(lazy="joined")
