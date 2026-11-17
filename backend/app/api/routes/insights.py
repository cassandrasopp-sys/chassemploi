"""Recruiter Finder, analyse du marché, Coach IA et notifications."""

from __future__ import annotations

import json
import statistics
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.ai import coach as ai_coach
from app.ai import documents as ai_documents
from app.ai import research as ai_research
from app.api.deps import DB, CurrentUser, ai_http_error, get_job, owned
from app.api.serializers import notification_out
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.core.time import utcnow
from app.db.base import SessionLocal
from app.models import CoachConversation, Insight, Job, JobMatch, Notification, RecruiterContact, User
from app.services import public_data, recruiters

router = APIRouter(tags=["analyses"])

# ------------------------------------------------------------------ Recruiter Finder


class JobRef(BaseModel):
    job_id: int


class MessagesIn(BaseModel):
    job_id: int
    contact_id: int | None = None


def _contact_out(c: RecruiterContact) -> dict[str, Any]:
    return {
        "id": c.id, "job_id": c.job_id, "company": c.company, "kind": c.kind, "name": c.name, "role": c.role,
        "email": c.email, "url": c.url, "source_label": c.source_label, "source_url": c.source_url,
        "confidence": c.confidence, "origin": c.origin, "created_at": c.created_at,
    }  # fmt: skip


def _save_contacts(db: Any, user: User, job: Job, items: list[dict[str, Any]]) -> None:
    """Enregistre les contacts d'une offre sans doublon (même type, email, URL et nom)."""
    existing = {(c.kind, c.email, c.url, c.name) for c in db.scalars(
        select(RecruiterContact).where(RecruiterContact.user_id == user.id, RecruiterContact.job_id == job.id))}  # fmt: skip
    for item in items:
        key = (item["kind"], item.get("email") or None, item.get("url") or None, item.get("name") or None)
        if key in existing:
            continue
        existing.add(key)
        # Troncature aux longueurs de colonnes : PostgreSQL les applique strictement.
        db.add(
            RecruiterContact(
                user_id=user.id,
                job_id=job.id,
                company=job.company,
                kind=item["kind"],
                name=(item.get("name") or "")[:200] or None,
                role=(item.get("role") or "")[:200] or None,
                email=(item.get("email") or "")[:320] or None,
                url=(item.get("url") or "")[:1000] or None,
                source_label=item["source_label"][:200],
                source_url=(item.get("source_url") or "")[:1000] or None,
                confidence=item["confidence"],
                origin=item["origin"],
            )
        )
    db.commit()


@router.get("/recruiters")
def list_contacts(user: CurrentUser, db: DB, job_id: int | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(RecruiterContact)
        .where(RecruiterContact.user_id == user.id)
        .order_by(RecruiterContact.created_at.desc())
    )
    if job_id is not None:
        stmt = stmt.where(RecruiterContact.job_id == job_id)
    return [_contact_out(c) for c in db.scalars(stmt)]


@router.post("/recruiters/extract")
def extract_contacts(payload: JobRef, user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    """Contacts présents dans l'annonce + liens officiels dérivés. Sans IA, sans collecte externe."""
    job = get_job(db, payload.job_id)
    _save_contacts(db, user, job, [*recruiters.contacts_from_posting(job), *recruiters.derived_links(job)])
    return list_contacts(user, db, job.id)


@router.post("/recruiters/search", dependencies=[Depends(rate_limit("ai-research", 10, 3600))])
def search_contacts(payload: JobRef, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Recherche web sourcée par l'IA. Chaque contact conserve l'URL où il a été trouvé."""
    job = get_job(db, payload.job_id)
    try:
        result = ai_research.find_contacts(job)
    except Exception as exc:  # noqa: BLE001
        raise ai_http_error(exc) from exc
    items = [
        {**c, "source_label": "Recherche web par l'IA — à vérifier sur la source", "origin": "ai_search"}
        for c in result["contacts"]
    ]
    _save_contacts(db, user, job, items)
    return {
        "contacts": list_contacts(user, db, job.id),
        "summary": result["summary"],
        "sources": result["sources"],
    }


@router.delete("/recruiters/{contact_id}", status_code=204)
def delete_contact(contact_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(owned(db, RecruiterContact, contact_id, user))
    db.commit()


@router.post("/recruiters/messages")
def outreach_messages(payload: MessagesIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Rédige par l'IA une note LinkedIn (300 caractères au plus), un message et un email pour une offre."""
    job = get_job(db, payload.job_id)
    contact = None
    if payload.contact_id is not None:
        c = owned(db, RecruiterContact, payload.contact_id, user)
        contact = {"nom": c.name, "fonction": c.role, "entreprise": c.company}
    try:
        messages, model = ai_documents.outreach(user.profile, user.criteria, job, contact)
    except Exception as exc:  # noqa: BLE001
        raise ai_http_error(exc) from exc
    return {**messages.model_dump(), "linkedin_note": messages.linkedin_note[:300], "model": model}


# ------------------------------------------------------------------ Analyse du marché

OFFICIAL_RESOURCES = [
    {"country": "FR", "label": "Simulateur de salaire brut/net — URSSAF", "url": "https://mon-entreprise.urssaf.fr/simulateurs/salaire-brut-net"},
    {"country": "BE", "label": "SPF Finances — impôts et précompte professionnel", "url": "https://finances.belgium.be/fr"},
    {"country": "LU", "label": "Guichet.lu — impôts et travail au Luxembourg", "url": "https://guichet.public.lu/fr.html"},
    {"country": "CH", "label": "Administration fédérale des contributions — calculateur d'impôts", "url": "https://swisstaxcalculator.estv.admin.ch"},
    {"country": "EU", "label": "EURES — vivre et travailler en Europe", "url": "https://eures.europa.eu/living-and-working_fr"},
]  # fmt: skip


@router.get("/market/overview")
def market_overview(user: CurrentUser, db: DB) -> dict[str, Any]:
    """Comparaison des pays à partir de données réelles : salaires publiés dans les offres collectées,
    indices de niveau des prix Eurostat et taux de change BCE. Les valeurs dérivées sont des estimations
    et sont étiquetées comme telles."""
    criteria = user.criteria
    countries = [c["code"] for c in criteria.countries]
    rows = db.execute(
        select(Job.country, Job.salary_annual_eur_min, Job.salary_annual_eur_max, Job.title, Job.company)
        .join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user.id))
        .where(Job.duplicate_of_id.is_(None), JobMatch.eligible.is_(True))
    ).all()
    prices = public_data.price_levels(db, countries)
    reference = "FR" if "FR" in countries else (countries[0] if countries else None)
    result = []
    for rule in criteria.countries:
        code = rule["code"]
        country_rows = [r for r in rows if r[0] == code]
        salaries = sorted((r[1] + (r[2] or r[1])) / 2 for r in country_rows if r[1])
        levels = (prices or {}).get("values", {}).get(code, {})
        ref_level = (prices or {}).get("values", {}).get(reference, {}).get("A01") if reference else None
        median = statistics.median(salaries) if salaries else None
        result.append({
            "code": code,
            "label": rule.get("label", code),
            "min_salary_eur": rule.get("min_salary_eur"),
            "offers": len(country_rows),
            "offers_with_salary": len(salaries),
            "salary": {"min": round(salaries[0]), "median": round(median), "max": round(salaries[-1])} if salaries and median else None,
            "price_levels": levels or None,
            # Estimation : salaire médian ramené au niveau de prix du pays de référence.
            "purchasing_power_estimate": round(median * ref_level / levels["A01"]) if median and ref_level and levels.get("A01") else None,
        })  # fmt: skip
    return {
        "countries": result,
        "reference_country": reference,
        "price_data": {k: prices[k] for k in ("year", "categories", "source_url", "fetched_at")}
        if prices
        else None,
        "fx": public_data.fx_info(db),
        "official_resources": OFFICIAL_RESOURCES,
        "notes": [
            "Salaires : uniquement ceux publiés dans les offres collectées et éligibles (brut annuel, en euros).",
            "Niveaux de prix : indices Eurostat (UE27 = 100), dernière année disponible.",
            "Pouvoir d'achat estimé : médiane des salaires publiés corrigée de l'écart de prix avec le pays de "
            "référence. Indicatif — ne tient pas compte de la fiscalité ni de la situation personnelle.",
            "Fiscalité : utilisez les simulateurs officiels ci-dessous ; aucune estimation fiscale n'est calculée ici.",
        ],
    }


@router.get("/market/companies")
def market_companies(
    user: CurrentUser, db: DB, limit: int = Query(default=30, ge=1, le=100)
) -> list[dict[str, Any]]:
    """Entreprises ayant le plus d'offres conformes dans le compte, avec le meilleur score obtenu."""
    rows = db.execute(
        select(Job.company, func.count(), func.max(JobMatch.score), func.min(Job.country))
        .join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user.id))
        .where(Job.company.is_not(None), JobMatch.eligible.is_(True), Job.duplicate_of_id.is_(None), Job.status != "expired")
        .group_by(Job.company).order_by(func.count().desc()).limit(limit)
    ).all()  # fmt: skip
    insights = {i.subject: i for i in db.scalars(
        select(Insight).where(Insight.user_id == user.id, Insight.kind == "company_reputation"))}  # fmt: skip
    return [{"company": c, "offers": n, "best_score": s, "country": country, "has_insight": c in insights}
            for c, n, s, country in rows]  # fmt: skip


class CompanyIn(BaseModel):
    company: str = Field(min_length=2, max_length=300)
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    refresh: bool = False


@router.post("/market/company-reputation", dependencies=[Depends(rate_limit("ai-research", 10, 3600))])
def company_reputation(payload: CompanyIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Synthèse sourcée (faits / opinions / estimations) issue d'une recherche web par l'IA, mise en cache."""
    cached = db.scalar(select(Insight).where(Insight.user_id == user.id, Insight.kind == "company_reputation",
                                             Insight.subject == payload.company))  # fmt: skip
    if cached is not None and not payload.refresh:
        return {**cached.result, "created_at": cached.created_at, "cached": True}
    try:
        result = ai_research.company_reputation(payload.company, payload.country)
    except Exception as exc:  # noqa: BLE001
        raise ai_http_error(exc) from exc
    if cached is None:
        cached = Insight(user_id=user.id, kind="company_reputation", subject=payload.company)
        db.add(cached)
    cached.result, cached.model, cached.created_at = result, result.get("model"), utcnow()
    db.commit()
    return {**result, "created_at": cached.created_at, "cached": False}


# ------------------------------------------------------------------ Coach IA


class ConversationIn(BaseModel):
    job_id: int | None = None


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


def _conversation_out(c: CoachConversation, *, full: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {"id": c.id, "title": c.title, "job_id": c.job_id, "updated_at": c.updated_at}
    if full:
        data["messages"] = [
            {"id": m.id, "role": m.role, "text": m.text, "created_at": m.created_at} for m in c.messages
        ]
    return data


@router.get("/coach/conversations")
def list_conversations(user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(CoachConversation)
        .where(CoachConversation.user_id == user.id)
        .order_by(CoachConversation.updated_at.desc())
    )
    return [_conversation_out(c) for c in rows]


@router.post("/coach/conversations", status_code=201)
def create_conversation(payload: ConversationIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    if payload.job_id is not None:
        get_job(db, payload.job_id)
    conversation = CoachConversation(user_id=user.id, job_id=payload.job_id)
    db.add(conversation)
    db.commit()
    return _conversation_out(conversation, full=True)


@router.get("/coach/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    return _conversation_out(owned(db, CoachConversation, conversation_id, user), full=True)


@router.delete("/coach/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(owned(db, CoachConversation, conversation_id, user))
    db.commit()


@router.post(
    "/coach/conversations/{conversation_id}/messages", dependencies=[Depends(rate_limit("coach", 40, 3600))]
)
def send_message(conversation_id: int, payload: MessageIn, user: CurrentUser, db: DB) -> StreamingResponse:
    """Réponse en flux SSE : événements `delta` (texte), `tool` (consultation de données), `done` ou `error`."""
    owned(db, CoachConversation, conversation_id, user)
    if not get_settings().ai_configured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Le Coach IA nécessite une clé API Anthropic (ANTHROPIC_API_KEY) côté serveur.")  # fmt: skip
    user_id = user.id

    def stream() -> Iterator[str]:
        # Session dédiée : le flux survit à la fin de la requête qui l'a ouvert.
        with SessionLocal() as session:
            current = session.get(User, user_id)
            conversation = session.get(CoachConversation, conversation_id)
            assert current is not None and conversation is not None
            context = None
            if conversation.job_id and not conversation.messages:
                context = f"[Contexte : la conversation porte sur l'offre n° {conversation.job_id}. Consulte-la avec get_offer.]"
            for event in ai_coach.run_turn(session, current, conversation, payload.text, context):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})  # fmt: skip


# ------------------------------------------------------------------ Notifications


@router.get("/notifications")
def list_notifications(
    user: CurrentUser, db: DB, limit: int = Query(default=50, ge=1, le=200)
) -> dict[str, Any]:
    items = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    unread = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    return {"items": [notification_out(n) for n in items], "unread": unread or 0}


@router.post("/notifications/read-all", status_code=204)
def read_all(user: CurrentUser, db: DB) -> None:
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: int, user: CurrentUser, db: DB) -> None:
    owned(db, Notification, notification_id, user).read_at = utcnow()
    db.commit()


@router.delete("/notifications/{notification_id}", status_code=204)
def delete_notification(notification_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(owned(db, Notification, notification_id, user))
    db.commit()
