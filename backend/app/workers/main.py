"""Worker planifié : fait tourner l'agent en continu, indépendamment de tout navigateur.

Lancement : `python -m app.workers.main` (conteneur `worker` en production).
APScheduler suffit ici : les tâches sont peu nombreuses, longues et idempotentes ;
une file distribuée (Celery/Redis) n'apporterait que de la complexité d'exploitation.
"""

from __future__ import annotations

import logging
import signal
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.time import utcnow
from app.db.base import Base, SessionLocal, engine
from app.models import DataCache, SearchCriteria, TaskRun
from app.services import pipeline
from app.services.notifications import remind_followups

logger = logging.getLogger("chassemploi.worker")
scheduler = BlockingScheduler(timezone="UTC")


def collect_for_all_users() -> None:
    """Lance le pipeline pour chaque compte ayant activé la collecte automatique."""
    with SessionLocal() as db:
        pipeline.mark_interrupted(db)
        user_ids = list(
            db.scalars(select(SearchCriteria.user_id).where(SearchCriteria.auto_collect.is_(True)))
        )
        run_ids = []
        for user_id in user_ids:
            if pipeline.is_running(db, user_id) is None:
                run_ids.append(pipeline.start_run(db, user_id, "scheduled").id)
    for run_id in run_ids:
        try:
            pipeline.run_pipeline(run_id)
        except Exception:  # noqa: BLE001 — un compte en échec ne bloque pas les suivants
            logger.exception("Pipeline planifié %s en échec", run_id)


def check_links_for_all_users() -> None:
    with SessionLocal() as db:
        user_ids = list(db.scalars(select(SearchCriteria.user_id)))
        run_ids = [pipeline.start_run(db, user_id, "scheduled", kind="link_check").id for user_id in user_ids]
    for run_id in run_ids:
        try:
            pipeline.check_links(run_id)
        except Exception:  # noqa: BLE001
            logger.exception("Vérification des liens %s en échec", run_id)
            with SessionLocal() as db:
                if (run := db.get(TaskRun, run_id)) is not None:
                    run.status, run.finished_at = "error", utcnow()
                    db.commit()


def reminders() -> None:
    with SessionLocal() as db:
        remind_followups(db)


def heartbeat() -> None:
    """Signale à l'API que le worker est vivant et quand aura lieu la prochaine collecte."""
    job = scheduler.get_job("collect")
    next_run: datetime | None = job.next_run_time if job else None
    with SessionLocal() as db:
        row = db.get(DataCache, "worker_heartbeat") or DataCache(key="worker_heartbeat", value={})
        row.value = {"next_run": next_run.isoformat() if next_run else None}
        row.fetched_at = utcnow()
        db.add(row)
        db.commit()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.environment != "production":
        Base.metadata.create_all(engine)
    scheduler.add_job(collect_for_all_users, IntervalTrigger(hours=settings.collect_interval_hours), id="collect",
                      next_run_time=utcnow(), max_instances=1, coalesce=True, misfire_grace_time=3600)  # fmt: skip
    scheduler.add_job(check_links_for_all_users, IntervalTrigger(hours=settings.link_check_interval_hours),
                      id="links", max_instances=1, coalesce=True, misfire_grace_time=3600)  # fmt: skip
    scheduler.add_job(
        reminders, IntervalTrigger(minutes=30), id="reminders", next_run_time=utcnow(), max_instances=1
    )
    scheduler.add_job(
        heartbeat, IntervalTrigger(minutes=1), id="heartbeat", next_run_time=utcnow(), max_instances=1
    )
    signal.signal(signal.SIGTERM, lambda *_: scheduler.shutdown(wait=False))
    logger.info("Worker démarré — collecte toutes les %s h.", settings.collect_interval_hours)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Worker arrêté.")


if __name__ == "__main__":
    main()
