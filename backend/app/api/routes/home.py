"""Accueil connecté et page « Ma progression ».

Les deux routes exigent une session valide (dépendance `CurrentUser`) et ne renvoient que des
données du compte courant. Elles ne modifient rien : tous les calculs sont délégués à
`app.services.kpi`, qui porte les définitions métier.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import DB, CurrentUser
from app.api.serializers import job_with_match
from app.connectors.registry import build_connectors
from app.core.config import get_settings
from app.core.time import utcnow
from app.models import Application, Job, JobMatch
from app.services import collector, kpi

router = APIRouter(tags=["accueil"])


@router.get("/home")
def home(user: CurrentUser, db: DB) -> dict[str, Any]:
    """Tout ce dont l'accueil a besoin, en un seul appel.

    Réponse : `counters` (4 compteurs d'action), `next_step` (une recommandation), `selection`
    (jusqu'à 6 offres conformes les mieux notées, avec la raison de la recommandation),
    `discovery` (destinations et entreprises), `onboarding` (parcours de démarrage),
    `preparation` (documents disponibles) et `definitions` (formules des compteurs).

    Erreurs : 401 sans session. Aucune donnée n'est simulée : un compte vide renvoie des
    compteurs à zéro, une sélection vide et un parcours de démarrage non terminé.
    """
    now = utcnow()
    settings = get_settings()
    query = collector.build_query(user.criteria)
    enabled = user.criteria.enabled_sources or {}
    sources_available = sum(
        1
        for key, connector in build_connectors(settings).items()
        if enabled.get(key) and connector.availability(query)[0]
    )
    offers_total = (
        db.scalar(
            select(func.count())
            .select_from(JobMatch)
            .where(JobMatch.user_id == user.id, JobMatch.eligible.is_(True))
        )
        or 0
    )
    applications_total = (
        db.scalar(select(func.count()).select_from(Application).where(Application.user_id == user.id)) or 0
    )
    counters = kpi.action_counters(db, user, now)
    selection = db.execute(
        select(Job, JobMatch)
        .join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user.id))
        .where(
            Job.duplicate_of_id.is_(None),
            Job.status != "expired",
            JobMatch.eligible.is_(True),
            JobMatch.is_hidden.is_(False),
        )
        .order_by(JobMatch.score.desc(), Job.id.desc())
        .limit(6)
    ).all()
    return {
        "first_name": user.full_name.split(" ")[0] if user.full_name else "",
        "counters": counters,
        "next_step": kpi.next_step(
            user, counters, offers_total=offers_total, sources_available=sources_available, now=now
        ),
        "selection": [
            {**job_with_match(job, match), "reason": kpi.recommendation_reason(match)}
            for job, match in selection
        ],
        "discovery": kpi.discovery(db, user),
        "onboarding": kpi.onboarding(db, user, offers_total, applications_total),
        "preparation": kpi.preparation_assets(db, user.id),
        "offers_total": offers_total,
        "ai_configured": settings.ai_configured,
        "definitions": {
            key: kpi.DEFINITIONS[key]
            for key in ("new_offers", "incomplete_applications", "followups_due", "upcoming_interviews")
        },
        "computed_at": now,
    }


@router.get("/progress")
def progress(
    user: CurrentUser,
    db: DB,
    days: int = Query(default=90, ge=7, le=365, description="Période d'observation, en jours glissants."),
    country: str | None = Query(
        default=None, pattern="^[A-Z]{2}$", description="Pays de la distribution des salaires."
    ),
) -> dict[str, Any]:
    """Indicateurs de résultat, qualité des opportunités et destinations.

    `days` détermine la cohorte des candidatures (celles envoyées pendant la période) ; les
    blocs « par étape » et « qualité des opportunités » décrivent l'état actuel et n'en
    dépendent pas — chaque définition le précise dans `definitions`.

    Erreurs : 401 sans session, 422 si `days` ou `country` sont hors bornes.
    """
    now = utcnow()
    return {
        "results": kpi.results(db, user, days, now),
        "quality": kpi.opportunity_quality(db, user, country, now),
        "destinations": kpi.discovery(db, user),
        "countries": [
            {"code": c["code"], "label": c.get("label", c["code"])} for c in user.criteria.countries or []
        ],
        "definitions": kpi.DEFINITIONS,
    }
