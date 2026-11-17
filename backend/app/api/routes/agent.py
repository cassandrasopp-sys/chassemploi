"""Agent : lancement et suivi des exécutions, état des sources, tableau de bord, recherche globale."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.api.deps import DB, CurrentUser
from app.api.serializers import job_with_match, run_out
from app.connectors.registry import UNAVAILABLE_SOURCES, build_connectors
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.core.time import utcnow
from app.models import Application, DataCache, Job, JobMatch, SourceRun, TaskRun
from app.services import collector, pipeline, scoring

router = APIRouter(tags=["agent"])


class RunIn(BaseModel):
    sources: list[str] | None = None
    analyze: bool = True


@router.post("/agent/run", status_code=202, dependencies=[Depends(rate_limit("agent-run", 6, 600))])
def run_agent(payload: RunIn, background: BackgroundTasks, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Lance le pipeline de l'agent en tâche de fond et répond aussitôt (202).

    Une seule exécution à la fois par compte : 409 si une autre est en cours. Limite : 6 lancements
    par 10 minutes. L'avancement se suit via /agent/status ; la tâche survit à la requête mais pas
    à un arrêt du processus (elle est alors marquée « interrompue » au redémarrage).
    """
    if (running := pipeline.is_running(db, user.id)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Une exécution est déjà en cours (n° {running.id}).")
    run = pipeline.start_run(db, user.id, "manual")
    background.add_task(pipeline.run_pipeline, run.id, sources=payload.sources, analyze=payload.analyze)
    return run_out(run)


@router.post("/agent/rescore")
def rescore(user: CurrentUser, db: DB) -> dict[str, int]:
    """Recalcule immédiatement les scores (après modification du profil ou des pondérations)."""
    return scoring.score_all(db, user.id, user.profile, user.criteria)


@router.post("/agent/check-links", status_code=202)
def check_links(background: BackgroundTasks, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Lance en tâche de fond la vérification HTTP des annonces (seuls 404 et 410 marquent une expiration)."""
    run = pipeline.start_run(db, user.id, "manual", kind="link_check")
    background.add_task(pipeline.check_links, run.id)
    return run_out(run)


@router.get("/agent/status")
def agent_status(user: CurrentUser, db: DB) -> dict[str, Any]:
    """État de l'agent pour l'en-tête : exécution en cours, dernière exécution, IA configurée ou non,
    présence du worker planifié (battement de cœur de moins de 3 minutes) et prochaine collecte.
    """
    settings = get_settings()
    running = pipeline.is_running(db, user.id)
    last = db.scalar(
        select(TaskRun).where(TaskRun.user_id == user.id, TaskRun.kind == "pipeline", TaskRun.status != "running")
        .order_by(TaskRun.started_at.desc())
    )  # fmt: skip
    heartbeat = db.get(DataCache, "worker_heartbeat")
    worker_alive = bool(heartbeat and utcnow() - heartbeat.fetched_at < timedelta(minutes=3))
    return {
        "state": "running" if running else "idle",
        "current": run_out(running, full=True) if running else None,
        "last": run_out(last, full=True) if last else None,
        "ai_configured": settings.ai_configured,
        "ai_model": settings.anthropic_model if settings.ai_configured else None,
        # Le worker planifié signale sa présence ; sans lui, seules les exécutions manuelles ont lieu.
        "worker_alive": worker_alive,
        "next_scheduled_run": (heartbeat.value or {}).get("next_run") if heartbeat and worker_alive else None,
        "collect_interval_hours": settings.collect_interval_hours,
        "auto_collect": user.criteria.auto_collect,
    }


@router.get("/agent/runs")
def list_runs(
    user: CurrentUser, db: DB, limit: int = Query(default=20, ge=1, le=100)
) -> list[dict[str, Any]]:
    """Historique des exécutions du compte, avec le détail par source (volumes, doublons, erreurs, durée)."""
    runs = db.scalars(
        select(TaskRun).where(TaskRun.user_id == user.id).order_by(TaskRun.started_at.desc()).limit(limit)
    )
    return [run_out(r, full=True) for r in runs]


@router.get("/sources")
def sources(user: CurrentUser, db: DB) -> dict[str, Any]:
    """État réel de chaque source : disponible, configurée, dernier résultat — et sources non intégrées."""
    settings = get_settings()
    query = collector.build_query(user.criteria)
    enabled = user.criteria.enabled_sources or {}
    items = []
    for key, connector in build_connectors(settings).items():
        available, reason = connector.availability(query)
        last = db.scalar(
            select(SourceRun).join(TaskRun, TaskRun.id == SourceRun.task_run_id)
            .where(SourceRun.source == key, TaskRun.user_id == user.id).order_by(SourceRun.created_at.desc())
        )  # fmt: skip
        items.append({
            "key": key, "label": connector.label, "description": connector.description, "homepage": connector.homepage,
            "requires_credentials": connector.requires_credentials, "uses_boards": connector.uses_boards,
            "enabled": bool(enabled.get(key, False)), "available": available, "availability_reason": reason,
            "boards": (user.criteria.ats_boards or {}).get(key, []) if connector.uses_boards else None,
            "job_count": db.scalar(select(func.count()).select_from(Job).where(Job.source == key)) or 0,
            "last_run": {"status": last.status, "fetched": last.fetched, "created": last.created,
                         "message": last.message, "at": last.created_at} if last else None,
        })  # fmt: skip
    return {"connectors": items, "unavailable": UNAVAILABLE_SOURCES}


@router.get("/dashboard")
def dashboard(user: CurrentUser, db: DB, days: int = Query(default=30, ge=1, le=365)) -> dict[str, Any]:
    """Indicateurs calculés exclusivement à partir des données en base (zéro donnée fictive)."""
    since = utcnow() - timedelta(days=days)
    criteria = user.criteria
    base = (
        select(Job, JobMatch)
        .join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user.id))
        .where(Job.duplicate_of_id.is_(None), Job.status != "expired")
    ).subquery()
    eligible = base.c.eligible.is_(True)

    def count(*conditions: Any) -> int:
        return db.scalar(select(func.count()).select_from(base).where(*conditions)) or 0

    def group(column: Any, *conditions: Any, limit: int = 10) -> list[dict[str, Any]]:
        rows = db.execute(
            select(column, func.count()).select_from(base).where(column.is_not(None), *conditions)
            .group_by(column).order_by(func.count().desc()).limit(limit)
        )  # fmt: skip
        return [{"label": label, "count": n} for label, n in rows]

    applications = db.scalars(select(Application).where(Application.user_id == user.id)).all()
    sent = [a for a in applications if a.sent_at is not None]
    responded = [
        a for a in sent if a.status in ("interview", "technical_test", "rejected", "offer", "accepted")
    ]
    interviews = [a for a in applications if a.status in ("interview", "technical_test", "offer", "accepted")]

    # Répartition par métier visé : meilleure correspondance d'intitulé parmi les offres éligibles.
    role_counts: dict[str, int] = {}
    titles = db.execute(select(base.c.title).where(eligible)).scalars().all()
    role_tokens = {role: scoring._tokens(role) for role in criteria.target_roles or []}
    for title in titles:
        tokens = scoring._tokens(title)
        best, best_score = None, 0.0
        for role, wanted in role_tokens.items():
            score = len(wanted & tokens) / len(wanted) if wanted else 0
            if score > best_score:
                best, best_score = role, score
        if best and best_score >= 0.5:
            role_counts[best] = role_counts.get(best, 0) + 1

    salary_rows = db.execute(
        select(base.c.country, func.count(), func.min(base.c.salary_annual_eur_min), func.avg(base.c.salary_annual_eur_min),
               func.max(func.coalesce(base.c.salary_annual_eur_max, base.c.salary_annual_eur_min)))
        .where(base.c.salary_annual_eur_min.is_not(None), eligible).group_by(base.c.country)
    ).all()  # fmt: skip

    day = func.date(base.c.collected_at)
    timeline = db.execute(
        select(day, func.count())
        .select_from(base)
        .where(base.c.collected_at >= since)
        .group_by(day)
        .order_by(day)
    ).all()
    score_buckets = [
        {"label": label, "count": count(eligible, base.c.score >= low, base.c.score < high)}
        for label, low, high in (
            ("0–39", 0, 40),
            ("40–59", 40, 60),
            ("60–74", 60, 75),
            ("75–89", 75, 90),
            ("90–100", 90, 101),
        )
    ]
    runs = db.scalars(
        select(TaskRun).where(TaskRun.user_id == user.id).order_by(TaskRun.started_at.desc()).limit(6)
    ).all()
    top = db.execute(
        select(Job, JobMatch).join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user.id))
        .where(Job.duplicate_of_id.is_(None), Job.status != "expired", JobMatch.eligible.is_(True),
               JobMatch.is_hidden.is_(False))
        .order_by(JobMatch.score.desc(), Job.id.desc()).limit(5)
    ).all()  # fmt: skip

    return {
        "period_days": days,
        "totals": {
            "collected": count(),
            "eligible": count(eligible),
            "new": count(base.c.collected_at >= since),
            "high_match": count(eligible, base.c.score >= criteria.alert_min_score),
            "favorites": count(base.c.is_favorite.is_(True)),
            "ai_analyzed": count(base.c.ai_status == "done"),
            "applications": len(applications),
            "applications_sent": len(sent),
            "interviews": len(interviews),
            # Taux de réponse : candidatures envoyées ayant reçu une réponse (positive ou négative).
            "response_rate": round(100 * len(responded) / len(sent)) if sent else None,
        },
        "high_match_threshold": criteria.alert_min_score,
        "by_country": group(base.c.country, eligible),
        "by_source": group(base.c.source),
        "by_contract": group(base.c.contract_type, eligible),
        "by_role": [
            {"label": role, "count": n}
            for role, n in sorted(role_counts.items(), key=lambda item: -item[1])[:8]
        ],
        "score_distribution": score_buckets,
        "salaries": [
            {"country": c, "count": n, "min": low, "avg": round(avg), "max": high}
            for c, n, low, avg, high in salary_rows
        ],
        "timeline": [{"date": str(d), "count": n} for d, n in timeline],
        "application_statuses": [
            {"label": s, "count": sum(1 for a in applications if a.status == s)}
            for s in dict.fromkeys(a.status for a in applications)
        ],
        "top_matches": [job_with_match(job, match) for job, match in top],
        "agent_runs": [run_out(r) for r in runs],
    }


@router.get("/search")
def global_search(user: CurrentUser, db: DB, q: str = Query(min_length=2, max_length=100)) -> dict[str, Any]:
    """Recherche de l'en-tête : jusqu'à 6 offres et 5 candidatures du compte dont le titre ou l'entreprise contient `q`."""
    like = f"%{q.strip()}%"
    jobs = db.execute(
        select(Job, JobMatch).join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user.id))
        .where(Job.duplicate_of_id.is_(None), or_(Job.title.ilike(like), Job.company.ilike(like)))
        .order_by(JobMatch.score.desc()).limit(6)
    ).all()  # fmt: skip
    apps = db.scalars(
        select(Application).where(Application.user_id == user.id, or_(Application.title.ilike(like), Application.company.ilike(like)))
        .order_by(Application.updated_at.desc()).limit(5)
    ).all()  # fmt: skip
    return {
        "jobs": [
            {"id": j.id, "title": j.title, "company": j.company, "score": m.score, "eligible": m.eligible}
            for j, m in jobs
        ],
        "applications": [
            {"id": a.id, "title": a.title, "company": a.company, "status": a.status} for a in apps
        ],
    }
