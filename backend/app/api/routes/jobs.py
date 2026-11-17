"""Offres : recherche filtrée, détail, favoris, analyse IA à la demande, ajout manuel."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import func, or_, select

from app.ai.job_analysis import analyze_match
from app.api.deps import DB, CurrentUser, ai_http_error, get_job, get_match
from app.api.serializers import job_with_match
from app.connectors.base import RawJob
from app.core.time import utcnow
from app.models import Job, JobMatch
from app.services import collector
from app.services import normalization as norm

router = APIRouter(prefix="/jobs", tags=["offres"])


class FlagIn(BaseModel):
    value: bool


class ManualJobIn(BaseModel):
    """Offre saisie à la main, pour les sources sans intégration autorisée (LinkedIn, Indeed, APEC…)."""

    url: HttpUrl
    title: str = Field(min_length=2, max_length=400)
    company: str | None = Field(default=None, max_length=300)
    country: str = Field(pattern="^[A-Z]{2}$")
    city: str | None = Field(default=None, max_length=200)
    contract: str | None = Field(default=None, max_length=100)
    salary: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=60000)


def _base_query(user_id: int):
    """Offres rattachées au compte, hors doublons inter-sources (une annonce n'apparaît qu'une fois)."""
    return (
        select(Job, JobMatch)
        .join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user_id))
        .where(Job.duplicate_of_id.is_(None))
    )


@router.get("")
def list_jobs(
    user: CurrentUser,
    db: DB,
    q: str | None = Query(default=None, max_length=200),
    country: list[str] | None = Query(default=None),
    contract: list[str] | None = Query(default=None),
    source: list[str] | None = Query(default=None),
    work_mode: str | None = None,
    min_score: int = Query(default=0, ge=0, le=100),
    eligibility: Literal["eligible", "excluded", "all"] = "eligible",
    favorites: bool = False,
    analyzed: bool = False,
    with_salary: bool = False,
    include_expired: bool = False,
    include_hidden: bool = False,
    unseen: bool = False,
    location: str | None = Query(default=None, max_length=100),
    new_since_days: int | None = Query(default=None, ge=1, le=365),
    sort: Literal["score", "date", "salary"] = "score",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Liste paginée des offres du compte, filtrée et triée.

    Par défaut : offres conformes aux critères impératifs, non expirées, non masquées, triées par
    score décroissant. `unseen` et `new_since_days` reproduisent la population du compteur
    « Nouvelles offres à examiner » ; `location` accepte une ville ou un pays. 422 si un paramètre
    est hors bornes.
    """
    stmt = _base_query(user.id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like), Job.city.ilike(like)))
    if country:
        stmt = stmt.where(Job.country.in_([c.upper() for c in country]))
    if contract:
        stmt = stmt.where(Job.contract_type.in_(contract))
    if source:
        stmt = stmt.where(Job.source.in_(source))
    if work_mode:
        stmt = stmt.where(Job.work_mode == work_mode)
    if eligibility != "all":
        stmt = stmt.where(JobMatch.eligible.is_(eligibility == "eligible"))
    if min_score:
        stmt = stmt.where(JobMatch.score >= min_score)
    if favorites:
        stmt = stmt.where(JobMatch.is_favorite.is_(True))
    if analyzed:
        stmt = stmt.where(JobMatch.ai_status == "done")
    if with_salary:
        stmt = stmt.where(Job.salary_annual_eur_min.is_not(None))
    if not include_expired:
        stmt = stmt.where(Job.status != "expired")
    if not include_hidden:
        stmt = stmt.where(JobMatch.is_hidden.is_(False))
    if unseen:
        # Offres jamais ouvertes : `seen_at` est posé à la première consultation de la fiche.
        stmt = stmt.where(JobMatch.seen_at.is_(None))
    if location and location.strip():
        # Lieu libre : une ville, ou un pays désigné par son code ou son nom.
        place = location.strip()
        country_code = norm.normalize_country(place)
        stmt = stmt.where(
            or_(Job.city.ilike(f"%{place}%"), Job.country == country_code)
            if country_code
            else Job.city.ilike(f"%{place}%")
        )
    if new_since_days:
        from datetime import timedelta

        stmt = stmt.where(Job.collected_at >= utcnow() - timedelta(days=new_since_days))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    orderings: dict[str, list[Any]] = {
        "score": [JobMatch.score.desc(), Job.published_at.desc().nulls_last()],
        "date": [func.coalesce(Job.published_at, Job.collected_at).desc()],
        "salary": [func.coalesce(Job.salary_annual_eur_max, Job.salary_annual_eur_min).desc().nulls_last()],
    }
    order = orderings[sort]
    rows = db.execute(
        stmt.order_by(*order, Job.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [job_with_match(job, match) for job, match in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/facets")
def facets(user: CurrentUser, db: DB) -> dict[str, Any]:
    """Valeurs disponibles pour les filtres, calculées sur les offres réellement en base."""
    base = _base_query(user.id).where(Job.status != "expired").subquery()

    def count_by(column: str) -> list[dict[str, Any]]:
        col = base.c[column]
        rows = db.execute(
            select(col, func.count()).where(col.is_not(None)).group_by(col).order_by(func.count().desc())
        )
        return [{"value": value, "count": count} for value, count in rows]

    return {"countries": count_by("country"), "contracts": count_by("contract_type"), "sources": count_by("source"),
            "work_modes": count_by("work_mode")}  # fmt: skip


@router.post("/manual", status_code=201)
def add_manual(payload: ManualJobIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Ajoute une offre saisie à la main (sources sans intégration autorisée).

    L'offre passe par la même normalisation que les offres collectées (contrat, salaire, langues,
    compétences) puis est notée immédiatement. Idempotent par URL pour un même compte.
    """
    url = str(payload.url)
    raw = RawJob(
        source="manual", external_id=norm.sha(user.id, url)[:40], title=payload.title, url=url,
        company=payload.company, country=payload.country, city=payload.city, contract_raw=payload.contract,
        salary_raw=payload.salary, description=payload.description, published_at=None,
        extra={"added_by_user": user.id},
    )  # fmt: skip
    outcome = collector.ingest(db, raw, countries={payload.country}, strict_country=False, now=utcnow())
    if outcome.job is None:
        raise HTTPException(422, "Offre invalide.")
    db.commit()
    match = get_match(db, user, outcome.job.id, create=True)
    return job_with_match(outcome.job, match, full=True)


@router.get("/{job_id}")
def job_detail(job_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Fiche complète d'une offre et de sa correspondance.

    Effet de bord voulu : la première consultation pose `seen_at`, ce qui retire l'offre du
    compteur « Nouvelles offres à examiner ». 404 si l'offre n'existe pas.
    """
    job = get_job(db, job_id)
    match = get_match(db, user, job_id, create=True)
    if match is not None and match.seen_at is None:
        match.seen_at = utcnow()
        db.commit()
    duplicates = db.scalars(select(Job).where(Job.duplicate_of_id == job.id)).all()
    data = job_with_match(job, match, full=True)
    data["other_sources"] = [{"source": d.source, "url": d.url} for d in duplicates]
    return data


@router.post("/{job_id}/favorite")
def set_favorite(job_id: int, payload: FlagIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Ajoute ou retire l'offre des favoris du compte (crée la correspondance si nécessaire)."""
    match = get_match(db, user, job_id, create=True)
    assert match is not None
    match.is_favorite = payload.value
    db.commit()
    return {"is_favorite": match.is_favorite}


@router.post("/{job_id}/hide")
def set_hidden(job_id: int, payload: FlagIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Masque ou réaffiche l'offre : une offre masquée sort des listes et des compteurs."""
    match = get_match(db, user, job_id, create=True)
    assert match is not None
    match.is_hidden = payload.value
    db.commit()
    return {"is_hidden": match.is_hidden}


@router.post("/{job_id}/analyze")
def analyze(job_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Analyse IA à la demande. Sans clé API : 503 explicite, aucun résultat simulé."""
    match = get_match(db, user, job_id, create=True)
    assert match is not None
    try:
        analyze_match(db, match, user.profile, user.criteria)
    except Exception as exc:  # noqa: BLE001
        raise ai_http_error(exc) from exc
    if match.ai_status != "done":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, match.ai_error or "Analyse IA en échec.")
    return job_with_match(match.job, match, full=True)
