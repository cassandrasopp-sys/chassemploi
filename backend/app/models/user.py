"""Compte, profil professionnel et critères de recherche."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, UTCDateTime


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    theme: Mapped[str] = mapped_column(String(10), default="dark")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    profile: Mapped[Profile] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    criteria: Mapped[SearchCriteria] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )


class Profile(Base):
    """Profil professionnel. Seule source de vérité des faits de carrière :
    l'IA le lit mais ne l'enrichit jamais d'elle-même."""

    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    headline: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), default="")
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    # [{title, company, location, start, end, description}]
    experiences: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # [{degree, school, start, end, description}]
    education: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    certifications: Mapped[list[str]] = mapped_column(JSON, default=list)
    # [{name, level}] — niveau CECRL (A1..C2) ou "natif"
    languages: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    # [{title, organization, start, end, description}] — projets académiques ou personnels.
    projects: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # [{label, items: [...]}] — compétences regroupées pour l'affichage du CV (« Langages : Python, PHP »).
    # Le score utilise `skills` ET ces groupes : une compétence saisie ici compte aussi.
    skill_groups: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    qualities: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Informations personnelles facultatives : jamais affichées en France (pratique déconseillée),
    # affichées seulement si renseignées et si les usages du pays visé les attendent (voir cv_conventions).
    nationality: Mapped[str] = mapped_column(String(100), default="")
    birth_date: Mapped[str] = mapped_column(String(30), default="")
    work_permit: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="profile")


class SearchCriteria(Base):
    __tablename__ = "search_criteria"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    target_roles: Mapped[list[str]] = mapped_column(JSON, default=list)
    search_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    # [{code, label, contracts: [...], min_salary_eur, priority}]
    countries: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    experience_min_years: Mapped[int] = mapped_column(Integer, default=0)
    experience_max_years: Mapped[int] = mapped_column(Integer, default=5)
    # Pondérations du score (somme libre, renormalisée au calcul).
    weights: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    # {source_key: bool}
    enabled_sources: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict)
    # {greenhouse: [...], lever: [...], smartrecruiters: [...], recruitee: [...]}
    ats_boards: Mapped[dict[str, list[str]]] = mapped_column(JSON, default=dict)
    alert_min_score: Mapped[int] = mapped_column(Integer, default=75)
    email_alerts: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_collect: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="criteria")
