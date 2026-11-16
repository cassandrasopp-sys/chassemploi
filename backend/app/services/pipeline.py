"""Pipeline de l'agent : collecte → scoring → analyse IA → alertes, et vérification des liens.

Chaque exécution est tracée dans `task_runs` (étape courante, statistiques,
erreurs). Les étapes sont idempotentes : après une interruption, relancer le
pipeline reprend sans doublon — offres déjà collectées, scores et analyses déjà
calculés sont reconnus par leurs empreintes et ignorés.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.ai.job_analysis import analyze_pending
from app.core.config import get_settings
from app.core.time import utcnow
from app.db.base import SessionLocal
from app.models import Job, JobMatch, TaskRun, User
from app.services import collector, scoring
from app.services.notifications import alert_new_matches, notify

logger = logging.getLogger(__name__)
STALE_AFTER = timedelta(minutes=20)


def mark_interrupted(db: Session) -> int:
    """Clôt les exécutions restées « en cours » après un arrêt brutal (battement de cœur trop ancien)."""
    stale = (TaskRun.status == "running", TaskRun.heartbeat_at < utcnow() - STALE_AFTER)
    # Lecture préalable : dans le cas courant (rien à clôturer), aucune écriture n'est tentée,
    # donc aucun verrou n'est attendu pendant qu'une collecte écrit.
    if db.scalar(select(TaskRun.id).where(*stale).limit(1)) is None:
        return 0
    result = db.execute(
        update(TaskRun)
        .where(*stale)
        .values(
            status="interrupted",
            finished_at=utcnow(),
            error="Exécution interrompue (redémarrage du service).",
        )
    )
    db.commit()
    return getattr(result, "rowcount", 0) or 0


def is_running(db: Session, user_id: int) -> TaskRun | None:
    mark_interrupted(db)
    return db.scalar(
        select(TaskRun).where(
            TaskRun.user_id == user_id, TaskRun.status == "running", TaskRun.kind == "pipeline"
        )
    )


def start_run(db: Session, user_id: int, trigger: str, kind: str = "pipeline") -> TaskRun:
    run = TaskRun(kind=kind, trigger=trigger, user_id=user_id, status="running", step="Démarrage")
    db.add(run)
    db.commit()
    return run


def _step(db: Session, run: TaskRun, label: str) -> None:
    run.step, run.heartbeat_at = label, utcnow()
    db.commit()


def run_pipeline(run_id: int, *, sources: list[str] | None = None, analyze: bool = True) -> None:
    """Exécute le pipeline complet pour l'utilisatrice de `run_id`. Ouvre sa propre session (tâche de fond)."""
    with SessionLocal() as db:
        run = db.get(TaskRun, run_id)
        if run is None or run.user_id is None:
            return
        user = db.get(User, run.user_id)
        if user is None:
            return
        stats: dict = {}
        try:
            source_runs = collector.collect(db, user.criteria, run, only=sources)
            stats["sources"] = {
                r.source: {"status": r.status, "fetched": r.fetched, "created": r.created, "updated": r.updated,
                           "message": r.message}
                for r in source_runs
            }  # fmt: skip
            stats["new_jobs"] = sum(r.created for r in source_runs)

            _step(db, run, "Calcul des scores de compatibilité")
            stats["scoring"] = scoring.score_all(db, user.id, user.profile, user.criteria)

            if analyze:
                _step(db, run, "Analyse IA des meilleures offres")
                stats["ai"] = analyze_pending(db, user.id, user.profile, user.criteria)

            _step(db, run, "Alertes")
            stats["alerts"] = alert_new_matches(db, user, user.criteria)

            errors = [r for r in source_runs if r.status == "error"]
            executed = [r for r in source_runs if r.status != "skipped"]
            if not executed:
                run.status = "partial"
                run.error = "Aucune source exécutable : vérifiez les sources et identifiants dans Paramètres."
            elif errors:
                run.status = "partial" if len(errors) < len(executed) else "error"
                run.error = "; ".join(f"{r.source} : {r.message}" for r in errors)[:1000]
                notify(db, user.id, "agent", "Collecte terminée avec des erreurs", run.error, "/parametres")
            else:
                run.status = "success"
        except Exception as exc:  # noqa: BLE001 — l'échec est tracé, jamais silencieux
            logger.exception("Pipeline %s en échec", run_id)
            db.rollback()
            run = db.get(TaskRun, run_id)
            assert run is not None
            run.status, run.error = "error", f"{type(exc).__name__}: {exc}"[:1000]
        run.stats, run.step, run.finished_at = stats, "Terminé", utcnow()
        db.commit()


def check_links(run_id: int, limit: int = 80) -> None:
    """Vérifie que les annonces sont toujours en ligne, en commençant par les offres utiles et jamais vérifiées.

    Seules les réponses 404/410 marquent une offre expirée : un 403 ou une erreur
    réseau (anti-robot, panne temporaire) ne prouve pas le retrait de l'annonce.
    """
    settings = get_settings()
    with SessionLocal() as db:
        run = db.get(TaskRun, run_id)
        if run is None:
            return
        cutoff = utcnow() - timedelta(hours=settings.link_check_interval_hours)
        stmt = (
            select(Job)
            .join(JobMatch, JobMatch.job_id == Job.id)
            .where(Job.status == "active", JobMatch.eligible.is_(True),
                   or_(Job.link_checked_at.is_(None), Job.link_checked_at < cutoff))
            .order_by(JobMatch.is_favorite.desc(), Job.link_checked_at.asc().nulls_first(), JobMatch.score.desc())
            .limit(limit)
        )  # fmt: skip
        if run.user_id:
            stmt = stmt.where(JobMatch.user_id == run.user_id)
        jobs = list(db.scalars(stmt).unique())
        stats = {"checked": 0, "expired": 0, "unreachable": 0}
        headers = {"User-Agent": settings.http_user_agent}
        with httpx.Client(timeout=15, follow_redirects=True, headers=headers) as client:
            for index, job in enumerate(jobs):
                try:
                    response = client.head(job.url)
                    if response.status_code in (403, 405, 501):
                        # Certains sites refusent HEAD : second essai en GET.
                        response = client.get(job.url)
                    job.link_status_code = response.status_code
                    if response.status_code in (404, 410):
                        job.status = "expired"
                        stats["expired"] += 1
                except httpx.HTTPError:
                    job.link_status_code = None
                    stats["unreachable"] += 1
                job.link_checked_at = utcnow()
                stats["checked"] += 1
                if index % 10 == 9:
                    run.heartbeat_at = utcnow()
                    db.commit()
        run.status, run.stats, run.step, run.finished_at = "success", stats, "Terminé", utcnow()
        db.commit()
