"""Analyse sémantique des offres par Claude, avec maîtrise des coûts.

Une offre n'est analysée que si elle est éligible, que son score heuristique
dépasse le seuil configuré et que le couple (offre, profil) n'a pas déjà été
analysé avec le même prompt et le même modèle.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.ai import prompts
from app.ai.client import AIError, AIRefused, AIUnavailable, structured
from app.ai.schemas import JobAnalysis
from app.core.config import get_settings
from app.core.time import utcnow
from app.models import Job, JobMatch, Profile, SearchCriteria
from app.services.defaults import DEFAULT_WEIGHTS
from app.services.scoring import DIMENSION_LABELS

logger = logging.getLogger(__name__)


def _clamp(value: int) -> int:
    return max(0, min(100, int(value)))


def analyze_match(db: Session, match: JobMatch, profile: Profile, criteria: SearchCriteria) -> JobMatch:
    """Analyse une correspondance et enregistre résultat, modèle, version de prompt et statut."""
    job = match.job
    # Le profil est placé dans le prompt système : identique pour toutes les offres d'une
    # même exécution, il est servi depuis le cache de prompt dès la deuxième analyse.
    system = f"{prompts.JOB_ANALYSIS_SYSTEM}\n\n<profil_candidate>\n{prompts.profile_block(profile, criteria)}\n</profil_candidate>"
    try:
        analysis, model = structured(JobAnalysis, system=system, user=prompts.job_block(job))
    except AIUnavailable:
        raise
    except AIRefused as exc:
        match.ai_status, match.ai_error = "refused", str(exc)
    except AIError as exc:
        match.ai_status, match.ai_error = "error", str(exc)
    else:
        weights = {
            k: max(0, int((criteria.weights or {}).get(k, DEFAULT_WEIGHTS[k]))) for k in DEFAULT_WEIGHTS
        }
        dimensions: dict[str, dict[str, Any]] = {
            key: {
                "label": DIMENSION_LABELS[key],
                "score": _clamp(getattr(analysis, key).score),
                "weight": weights[key],
                "details": [getattr(analysis, key).justification],
            }
            for key in DEFAULT_WEIGHTS
        }
        total = sum(weights.values()) or 1
        match.ai_score = round(sum(d["score"] * d["weight"] for d in dimensions.values()) / total)
        match.ai_result = {
            "method": "ai",
            "dimensions": dimensions,
            "summary": analysis.summary,
            "matched_skills": analysis.matched_skills,
            "missing_skills": analysis.missing_skills,
            "strengths": analysis.strengths,
            "risks": analysis.risks,
            "recommendations": analysis.recommendations,
            "language_requirements": analysis.language_requirements,
            "seniority": analysis.seniority,
            # Critères ayant servi à l'analyse, conservés pour l'audit.
            "criteria": {"weights": weights, "countries": criteria.countries},
        }
        match.ai_status, match.ai_error = "done", None
        match.ai_model = model
        if match.eligible:
            match.score = match.ai_score
        if analysis.is_cybersecurity_only and match.eligible:
            match.eligible = False
            match.exclusion_reasons = [
                *match.exclusion_reasons,
                "Métier exclusivement cybersécurité (analyse IA).",
            ]
            match.score = 0
    match.ai_prompt_version = prompts.JOB_ANALYSIS_VERSION
    match.ai_input_hash = match.input_hash
    match.ai_analyzed_at = utcnow()
    db.commit()
    return match


def analyze_pending(
    db: Session, user_id: int, profile: Profile, criteria: SearchCriteria, limit: int | None = None
) -> dict[str, int]:
    """Analyse les meilleures offres non encore analysées, dans la limite du budget par exécution."""
    settings = get_settings()
    stats = {"analyzed": 0, "errors": 0, "skipped_not_configured": 0}
    if not settings.ai_configured:
        stats["skipped_not_configured"] = 1
        return stats
    pending = db.scalars(
        select(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .where(
            JobMatch.user_id == user_id,
            JobMatch.eligible.is_(True),
            JobMatch.is_hidden.is_(False),
            JobMatch.heuristic_score >= settings.ai_min_heuristic_score,
            Job.status != "expired",
            # À analyser : jamais analysée, ou analysée sur une version périmée de l'offre/du profil.
            or_(JobMatch.ai_input_hash.is_(None), JobMatch.ai_input_hash != JobMatch.input_hash),
        )
        .order_by(JobMatch.heuristic_score.desc())
        .limit(limit or settings.ai_max_analyses_per_run)
    ).all()
    for match in pending:
        try:
            analyze_match(db, match, profile, criteria)
        except AIUnavailable:
            break
        if match.ai_status == "done":
            stats["analyzed"] += 1
        else:
            stats["errors"] += 1
            # Clé invalide ou quota épuisé : inutile d'enchaîner les échecs.
            if stats["errors"] >= 3 and stats["analyzed"] == 0:
                break
    return stats
