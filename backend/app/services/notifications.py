"""Notifications in-app et alertes email optionnelles (SMTP)."""

from __future__ import annotations

import logging
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.models import Application, ApplicationEvent, Job, JobMatch, Notification, SearchCriteria, User

logger = logging.getLogger(__name__)


def notify(
    db: Session, user_id: int, kind: str, title: str, body: str = "", link: str | None = None
) -> Notification:
    notification = Notification(user_id=user_id, kind=kind, title=title[:300], body=body, link=link)
    db.add(notification)
    return notification


def send_email(to: str, subject: str, body: str) -> bool:
    """Envoie un email si SMTP est configuré. Retourne False sans erreur sinon."""
    settings = get_settings()
    if not (settings.smtp_host and settings.smtp_from):
        return False
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.smtp_from, to, subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("Envoi d'email impossible : %s", type(exc).__name__)
        return False


def alert_new_matches(db: Session, user: User, criteria: SearchCriteria) -> int:
    """Signale une seule fois chaque offre éligible dont le score atteint le seuil d'alerte."""
    matches = db.scalars(
        select(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .where(
            JobMatch.user_id == user.id,
            JobMatch.eligible.is_(True),
            JobMatch.notified_at.is_(None),
            JobMatch.score >= criteria.alert_min_score,
            Job.status == "active",
        )
        .order_by(JobMatch.score.desc())
    ).all()
    if not matches:
        return 0
    now = utcnow()
    for match in matches:
        match.notified_at = now
    top = matches[0].job
    if len(matches) == 1:
        notify(db, user.id, "match", f"Nouvelle offre compatible à {matches[0].score} %",
               f"{top.title} — {top.company or 'entreprise non précisée'}", f"/offres/{top.id}")  # fmt: skip
    else:
        notify(db, user.id, "match", f"{len(matches)} nouvelles offres fortement compatibles",
               f"Meilleure correspondance : {top.title} ({matches[0].score} %).", "/recommandations")  # fmt: skip
    db.commit()
    if criteria.email_alerts:
        lines = [
            f"- {m.score} % — {m.job.title} ({m.job.company or '?'}) : {m.job.url}" for m in matches[:15]
        ]
        send_email(
            user.email, f"ChassEmploi — {len(matches)} nouvelle(s) offre(s) compatible(s)", "\n".join(lines)
        )
    return len(matches)


def remind_followups(db: Session) -> int:
    """Crée une notification pour chaque échéance d'agenda arrivée à terme (relance, entretien du jour)."""
    now = utcnow()
    due = db.scalars(
        select(ApplicationEvent)
        .join(Application, Application.id == ApplicationEvent.application_id)
        .where(
            ApplicationEvent.scheduled_for.is_not(None),
            ApplicationEvent.scheduled_for <= now + timedelta(hours=24),
            ApplicationEvent.done.is_(False),
            ApplicationEvent.reminded.is_(False),
        )
    ).all()
    for event in due:
        application = event.application
        label = "Entretien" if event.kind == "interview" else "Relance à faire"
        notify(db, application.user_id, "followup", f"{label} — {application.title}",
               event.label or (application.company or ""), f"/candidatures?id={application.id}")  # fmt: skip
        event.reminded = True
    db.commit()
    return len(due)
