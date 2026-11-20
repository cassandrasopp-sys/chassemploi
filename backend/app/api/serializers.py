"""Conversion des modèles en réponses JSON (une seule représentation par ressource)."""

from __future__ import annotations

from typing import Any

from app.models import (
    Application,
    ApplicationEvent,
    CoverLetter,
    CVDocument,
    CVVersion,
    Job,
    JobMatch,
    Notification,
    TaskRun,
    User,
)
from app.services import cv_conventions


def user_out(user: User) -> dict[str, Any]:
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "theme": user.theme}


def job_out(job: Job, *, full: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": job.id,
        "source": job.source,
        "title": job.title,
        "company": job.company,
        "country": job.country,
        "city": job.city,
        "work_mode": job.work_mode,
        "contract_type": job.contract_type,
        "contract_inferred": bool((job.extra or {}).get("contract_inferred")),
        "salary": None,
        "salary_estimate": (job.extra or {}).get("salary_estimate"),
        "experience_min_years": job.experience_min_years,
        "experience_max_years": job.experience_max_years,
        "experience_raw": job.experience_raw,
        "skills": job.skills,
        "url": job.url,
        "published_at": job.published_at,
        "collected_at": job.collected_at,
        "status": job.status,
    }
    if job.salary_min is not None:
        data["salary"] = {
            "min": job.salary_min, "max": job.salary_max, "currency": job.salary_currency,
            "period": job.salary_period, "raw": job.salary_raw,
            "annual_eur_min": job.salary_annual_eur_min, "annual_eur_max": job.salary_annual_eur_max,
            "annualized_estimate": bool((job.extra or {}).get("salary_annualized_estimate")),
        }  # fmt: skip
    elif job.salary_raw:
        data["salary"] = {
            "raw": job.salary_raw,
            "min": None,
            "max": None,
            "annual_eur_min": None,
            "annual_eur_max": None,
        }
    if full:
        extra = job.extra or {}
        data.update(
            description=job.description,
            description_note=(
                "Texte non fourni par la source : consultez l'annonce d'origine."
                if extra.get("description_unavailable")
                else "Extrait tronqué par la source : consultez l'annonce d'origine."
                if extra.get("description_truncated")
                else None
            ),
            apply_url=job.apply_url,
            languages=job.languages,
            contract_raw=job.contract_raw,
            text_language=extra.get("text_language"),
            last_seen_at=job.last_seen_at,
            link_checked_at=job.link_checked_at,
            link_status_code=job.link_status_code,
        )
    return data


def match_out(match: JobMatch | None, *, full: bool = False) -> dict[str, Any] | None:
    if match is None:
        return None
    analyzed = match.ai_status == "done" and match.ai_input_hash == match.input_hash
    data: dict[str, Any] = {
        "score": match.score,
        "heuristic_score": match.heuristic_score,
        "score_source": "ai" if analyzed else "heuristic",
        "eligible": match.eligible,
        "exclusion_reasons": match.exclusion_reasons,
        "is_favorite": match.is_favorite,
        "is_hidden": match.is_hidden,
        "ai_status": match.ai_status if match.ai_input_hash == match.input_hash else "none",
        "seen": match.seen_at is not None,
    }
    if full:
        data.update(
            breakdown=match.breakdown,
            ai_result=match.ai_result if analyzed else None,
            ai_model=match.ai_model,
            ai_prompt_version=match.ai_prompt_version,
            ai_analyzed_at=match.ai_analyzed_at,
            ai_error=match.ai_error,
            computed_at=match.computed_at,
        )
    return data


def job_with_match(job: Job, match: JobMatch | None, *, full: bool = False) -> dict[str, Any]:
    return {**job_out(job, full=full), "match": match_out(match, full=full)}


def event_out(event: ApplicationEvent) -> dict[str, Any]:
    return {
        "id": event.id, "kind": event.kind, "label": event.label, "payload": event.payload,
        "occurred_at": event.occurred_at, "scheduled_for": event.scheduled_for, "done": event.done,
    }  # fmt: skip


def application_out(app: Application, *, full: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": app.id, "job_id": app.job_id, "title": app.title, "company": app.company, "country": app.country,
        "city": app.city, "url": app.url, "status": app.status, "mode": app.mode,
        "cv_version_id": app.cv_version_id, "cover_letter_id": app.cover_letter_id, "notes": app.notes,
        "sent_at": app.sent_at, "sent_confirmation": app.sent_confirmation, "confirmation_ref": app.confirmation_ref,
        "next_followup_at": app.next_followup_at, "created_at": app.created_at, "updated_at": app.updated_at,
    }  # fmt: skip
    if full:
        data["events"] = [event_out(e) for e in app.events]
    return data


def cv_document_out(doc: CVDocument, *, full: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type, "is_primary": doc.is_primary,
        "created_at": doc.created_at, "analyzed": doc.parsed is not None, "characters": len(doc.text or ""),
    }  # fmt: skip
    if full:
        data.update(text=doc.text, parsed=doc.parsed)
    return data


def cv_version_out(version: CVVersion, *, full: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": version.id, "title": version.title, "template": version.template, "origin": version.origin,
        "country": version.country, "country_label": cv_conventions.convention_for(version.country).label,
        "job_id": version.job_id, "source_document_id": version.source_document_id,
        "pending_changes": sum(1 for c in version.changes or [] if c.get("status") == "pending"),
        "created_at": version.created_at, "updated_at": version.updated_at,
    }  # fmt: skip
    if full:
        data.update(content=version.content, changes=version.changes, ai_model=version.ai_model)
    return data


def letter_out(letter: CoverLetter) -> dict[str, Any]:
    return {
        "id": letter.id, "job_id": letter.job_id, "title": letter.title, "content": letter.content,
        "origin": letter.origin, "ai_model": letter.ai_model, "created_at": letter.created_at,
        "updated_at": letter.updated_at,
    }  # fmt: skip


def notification_out(n: Notification) -> dict[str, Any]:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
            "read": n.read_at is not None, "created_at": n.created_at}  # fmt: skip


def run_out(run: TaskRun, *, full: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": run.id, "kind": run.kind, "trigger": run.trigger, "status": run.status, "step": run.step,
        "stats": run.stats, "error": run.error, "started_at": run.started_at, "finished_at": run.finished_at,
    }  # fmt: skip
    if full:
        data["sources"] = [
            {"source": s.source, "status": s.status, "fetched": s.fetched, "created": s.created, "updated": s.updated,
             "unchanged": s.unchanged, "filtered_out": s.filtered_out, "duplicates": s.duplicates,
             "message": s.message, "duration_ms": s.duration_ms}
            for s in run.source_runs
        ]  # fmt: skip
    return data
