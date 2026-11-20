"""Apply Center et suivi des candidatures.

Garanties du cahier des charges :
- aucune candidature n'est envoyée automatiquement ;
- le statut « Envoyée » exige une confirmation explicite et distingue une
  déclaration de l'utilisatrice (`user_declared`) d'un accusé de réception
  technique (`api_confirmed`) — ce dernier n'est jamais posé sans intégration réelle.
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DB, CurrentUser, get_job, get_match, owned
from app.api.serializers import application_out, event_out
from app.connectors.base import ConnectorError, HttpClient
from app.core.config import get_settings
from app.core.time import utcnow
from app.models import APPLICATION_STATUSES, Application, ApplicationEvent, CoverLetter, CVVersion, Job, User
from app.services import cv_conventions, cv_files, kpi

router = APIRouter(prefix="/applications", tags=["candidatures"])

STATUS_LABELS = {
    "to_review": "À examiner", "favorite": "Favori", "preparing": "Dossier en préparation",
    "ready": "Prête à envoyer", "sent": "Envoyée", "interview": "Entretien", "technical_test": "Test technique",
    "rejected": "Refusée", "offer": "Proposition reçue", "accepted": "Acceptée",
}  # fmt: skip
Mode = Literal["assisted", "prefill", "api"]


class ApplicationIn(BaseModel):
    job_id: int | None = None
    title: str | None = Field(default=None, max_length=400)
    company: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=1000)
    status: str = "to_review"
    mode: Mode = "assisted"


class ApplicationPatch(BaseModel):
    status: str | None = None
    mode: Mode | None = None
    notes: str | None = Field(default=None, max_length=20000)
    cv_version_id: int | None = None
    cover_letter_id: int | None = None
    next_followup_at: datetime | None = None
    clear_followup: bool = False
    # Obligatoire pour passer au statut « Envoyée ».
    confirm_sent: bool = False


class EventIn(BaseModel):
    # « acknowledgement » = accusé de réception automatique : tracé, mais jamais compté comme une réponse.
    kind: Literal["note", "interview", "followup", "document", "acknowledgement"]
    label: str = Field(min_length=1, max_length=400)
    scheduled_for: datetime | None = None


class EventPatch(BaseModel):
    done: bool


def _add_event(app: Application, kind: str, label: str, **payload: Any) -> None:
    """Ajoute une entrée à l'historique de la candidature (les changements de statut y sont tous tracés)."""
    app.events.append(ApplicationEvent(kind=kind, label=label, payload=payload))


def _check_status(value: str) -> None:
    if value not in APPLICATION_STATUSES:
        raise HTTPException(422, "Statut inconnu.")


@router.get("")
def list_applications(user: CurrentUser, db: DB, status_filter: str | None = Query(default=None, alias="status"),
                      q: str | None = None,
                      focus: Literal["incomplete", "followups"] | None = None) -> dict[str, Any]:  # fmt: skip
    """Liste les candidatures du compte, les plus récemment modifiées d'abord.

    `focus` reprend exactement la population d'un compteur d'action de l'accueil :
    `incomplete` (dossiers en préparation auxquels il manque un élément) ou `followups`
    (candidatures ayant une relance arrivée à date). Le clic sur un compteur mène donc
    toujours à une liste du même effectif.
    """
    stmt = select(Application).where(Application.user_id == user.id).order_by(Application.updated_at.desc())
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(Application.title.ilike(like) | Application.company.ilike(like))
    items = list(db.scalars(stmt).unique().all())
    if focus == "incomplete":
        items = [a for a in items if kpi.is_incomplete(a)]
    elif focus == "followups":
        due = {item["application_id"] for item in kpi.due_followups(items, utcnow())}
        items = [a for a in items if a.id in due]
    return {
        "items": [application_out(a) for a in items],
        "statuses": [{"key": key, "label": STATUS_LABELS[key]} for key in APPLICATION_STATUSES],
    }


@router.post("", status_code=201)
def create_application(payload: ApplicationIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Crée une candidature, depuis une offre (`job_id`) ou libre (titre saisi).

    Une offre ne donne lieu qu'à une candidature par compte : un second appel renvoie l'existante.
    422 si le statut initial est « envoyée » : l'envoi passe toujours par la confirmation explicite.
    """
    _check_status(payload.status)
    if payload.status == "sent":
        raise HTTPException(
            422,
            "Une candidature ne peut pas être créée directement « envoyée ».",
        )
    if payload.job_id is not None:
        existing = db.scalar(
            select(Application).where(Application.user_id == user.id, Application.job_id == payload.job_id)
        )
        if existing is not None:
            return application_out(existing, full=True)
        job = get_job(db, payload.job_id)
        app = Application(user_id=user.id, job_id=job.id, title=job.title, company=job.company, country=job.country,
                          city=job.city, url=job.apply_url or job.url, status=payload.status, mode=payload.mode)  # fmt: skip
    else:
        if not payload.title:
            raise HTTPException(422, "Intitulé requis pour une candidature libre.")
        app = Application(user_id=user.id, title=payload.title, company=payload.company, url=payload.url,
                          status=payload.status, mode=payload.mode)  # fmt: skip
    _add_event(app, "status", f"Candidature créée — {STATUS_LABELS[payload.status]}", to=payload.status)
    db.add(app)
    db.commit()
    return application_out(app, full=True)


@router.get("/calendar")
def calendar(user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    """Échéances d'agenda : entretiens, relances planifiées et dates de relance des candidatures."""
    events = db.scalars(
        select(ApplicationEvent).join(Application, Application.id == ApplicationEvent.application_id)
        .where(Application.user_id == user.id, ApplicationEvent.scheduled_for.is_not(None))
        .order_by(ApplicationEvent.scheduled_for)
    ).all()  # fmt: skip
    items = [{**event_out(e), "application_id": e.application_id, "application_title": e.application.title,
              "company": e.application.company} for e in events]  # fmt: skip
    for app in db.scalars(
        select(Application).where(Application.user_id == user.id, Application.next_followup_at.is_not(None))
    ).unique():
        items.append({"id": f"followup-{app.id}", "kind": "followup", "label": "Relance prévue", "done": False,
                      "scheduled_for": app.next_followup_at, "application_id": app.id,
                      "application_title": app.title, "company": app.company})  # fmt: skip
    return items


@router.get("/{app_id}")
def get_application(app_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    return application_out(owned(db, Application, app_id, user), full=True)


@router.patch("/{app_id}")
def update_application(app_id: int, payload: ApplicationPatch, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Met à jour une candidature (statut, notes, documents, relance).

    Passage à « envoyée » : exige `confirm_sent` (409 sinon), pose la date d'envoi et marque l'envoi
    comme déclaré par l'utilisatrice — jamais comme un accusé de réception technique. Chaque
    changement de statut est écrit dans l'historique, sur lequel reposent les indicateurs de résultat.
    """
    app = owned(db, Application, app_id, user)
    if payload.cv_version_id is not None:
        owned(db, CVVersion, payload.cv_version_id, user)
        app.cv_version_id = payload.cv_version_id
    if payload.cover_letter_id is not None:
        owned(db, CoverLetter, payload.cover_letter_id, user)
        app.cover_letter_id = payload.cover_letter_id
    if payload.notes is not None:
        app.notes = payload.notes
    if payload.mode is not None:
        app.mode = payload.mode
    if payload.clear_followup:
        app.next_followup_at = None
    elif payload.next_followup_at is not None:
        app.next_followup_at = payload.next_followup_at
    if payload.status is not None and payload.status != app.status:
        _check_status(payload.status)
        if payload.status == "sent":
            if not payload.confirm_sent:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Confirmation explicite requise : indiquez que vous avez bien envoyé la candidature.",
                )
            app.sent_at = app.sent_at or utcnow()
            # Aucune intégration API n'a transmis cette candidature : c'est une déclaration.
            app.sent_confirmation = app.sent_confirmation or "user_declared"
        _add_event(app, "status", f"{STATUS_LABELS[app.status]} → {STATUS_LABELS[payload.status]}",
                   **{"from": app.status, "to": payload.status})  # fmt: skip
        app.status = payload.status
    db.commit()
    return application_out(app, full=True)


@router.delete("/{app_id}", status_code=204)
def delete_application(app_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(owned(db, Application, app_id, user))
    db.commit()


@router.post("/{app_id}/events", status_code=201)
def add_event(app_id: int, payload: EventIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Ajoute une note, un entretien, une relance, un document ou un accusé de réception automatique à la candidature."""
    app = owned(db, Application, app_id, user)
    event = ApplicationEvent(kind=payload.kind, label=payload.label, scheduled_for=payload.scheduled_for)
    app.events.append(event)
    app.updated_at = utcnow()
    db.commit()
    return event_out(event)


@router.patch("/{app_id}/events/{event_id}")
def update_event(
    app_id: int, event_id: int, payload: EventPatch, user: CurrentUser, db: DB
) -> dict[str, Any]:
    app = owned(db, Application, app_id, user)
    event = next((e for e in app.events if e.id == event_id), None)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Événement introuvable.")
    event.done = payload.done
    db.commit()
    return event_out(event)


@router.delete("/{app_id}/events/{event_id}", status_code=204)
def delete_event(app_id: int, event_id: int, user: CurrentUser, db: DB) -> None:
    app = owned(db, Application, app_id, user)
    event = next((e for e in app.events if e.id == event_id), None)
    if event is not None:
        app.events.remove(event)
        db.commit()


def _profile_fields(user: User) -> list[dict[str, str]]:
    profile = user.profile
    parts = user.full_name.split(" ", 1)
    values = [
        ("Prénom", parts[0]), ("Nom", parts[1] if len(parts) > 1 else ""), ("Email", user.email),
        ("Téléphone", profile.phone), ("Ville", profile.location), ("LinkedIn", profile.linkedin_url),
        ("Titre", profile.headline),
    ]  # fmt: skip
    return [{"label": label, "value": value} for label, value in values if value]


_GREENHOUSE_MAPPING = {"first_name": 0, "last_name": 1, "email": 2, "phone": 3}


def _greenhouse_questions(job: Job) -> list[dict[str, Any]] | None:
    """Champs du formulaire officiel, lus via l'API publique Greenhouse (lecture seule)."""
    board, ats_id = (job.extra or {}).get("board"), (job.extra or {}).get("ats_job_id")
    if job.source != "greenhouse" or not board or not ats_id:
        return None
    http = HttpClient(get_settings())
    try:
        data = http.get_json(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{ats_id}", params={"questions": "true"}
        )
    except ConnectorError:
        return None
    finally:
        http.close()
    return [
        {"label": q.get("label"), "required": bool(q.get("required")),
         "fields": [{"name": f.get("name"), "type": f.get("type")} for f in q.get("fields") or []]}
        for q in data.get("questions") or []
    ]  # fmt: skip


@router.get("/{app_id}/package")
def application_package(app_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Dossier de candidature : état de préparation, lien officiel et données de préremplissage.

    Mode 2 (préremplissage) : ChassEmploi prépare les valeurs à reporter dans le
    formulaire officiel ; pour Greenhouse, la liste réelle des champs est lue via
    l'API publique. La soumission reste effectuée par l'utilisatrice sur le site officiel.
    Mode 3 (API officielle) : nécessite un accord de l'employeur ou de son ATS —
    aucune intégration de ce type n'est active, ce qui est indiqué explicitement.
    """
    app = owned(db, Application, app_id, user)
    job = db.get(Job, app.job_id) if app.job_id else None
    fields = _profile_fields(user)
    form_questions = _greenhouse_questions(job) if job else None
    prefill = None
    if form_questions is not None:
        base_values = [f["value"] for f in fields[:4]] + [""] * 4
        prefill = []
        for question in form_questions:
            name = (question["fields"][0]["name"] if question["fields"] else "") or ""
            value = base_values[_GREENHOUSE_MAPPING[name]] if name in _GREENHOUSE_MAPPING else None
            if name == "resume":
                value = "CV sélectionné (à téléverser)" if app.cv_version_id else None
            elif name == "cover_letter":
                value = "Lettre sélectionnée (à téléverser)" if app.cover_letter_id else None
            prefill.append({**question, "suggested_value": value})
    checklist = kpi.application_checklist(app, app.url)
    return {
        "application": application_out(app, full=True),
        "official_url": (job.apply_url or job.url) if job else app.url,
        "checklist": checklist,
        # Usages de CV du pays de l'offre, rappelés dans le dossier (cv_conventions).
        "country": cv_conventions.as_dict(cv_conventions.convention_for(app.country))
        if app.country
        else None,
        "ready": all(item["done"] for item in checklist),
        "profile_fields": fields,
        "form_fields": prefill,
        "form_fields_source": "API publique Greenhouse" if prefill is not None else None,
        "modes": {
            "assisted": {
                "available": True,
                "detail": "Préparation du dossier puis ouverture du formulaire officiel.",
            },
            "prefill": {
                "available": True,
                "detail": "Champs du formulaire officiel et valeurs à reporter."
                if prefill is not None
                else "Valeurs de votre profil prêtes à copier dans le formulaire officiel (champs non lisibles pour cette source).",
            },
            "api": {
                "available": False,
                "detail": "Aucune intégration de soumission par API officielle n'est active : ces API exigent une clé "
                "délivrée par l'employeur ou son ATS.",
            },
        },
    }


@router.post("/{app_id}/country-cv", status_code=201)
def country_cv(app_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Crée le CV de cette candidature aux usages du pays de l'offre et le sélectionne.

    Part du CV déjà sélectionné (son contenu, adapté ou non, est conservé) ou, à défaut, du
    profil. Seule la mise en forme propre au pays change à l'export : intitulés, informations
    personnelles attendues, niveaux de langue. 422 si le pays de l'offre est inconnu.
    """
    app = owned(db, Application, app_id, user)
    if not app.country:
        raise HTTPException(422, "Pays de l'offre inconnu : renseignez-le dans la candidature.")
    convention = cv_conventions.convention_for(app.country)
    source = db.get(CVVersion, app.cv_version_id) if app.cv_version_id else None
    content = copy.deepcopy(source.content) if source else cv_files.content_from_profile(user, user.profile)
    base = source.title.split(" — ")[0] if source else "CV"
    version = CVVersion(
        user_id=user.id, title=f"{base} — {convention.label}"[:300], template=source.template if source else "latex",
        country=app.country.upper(), content=content, base_content=copy.deepcopy(content),
        origin=source.origin if source else "profile", job_id=app.job_id,
        source_document_id=source.source_document_id if source else None,
    )  # fmt: skip
    db.add(version)
    db.flush()
    app.cv_version_id = version.id
    _add_event(app, "cv_selected", f"CV aux usages du pays : {convention.label}")
    db.commit()
    db.refresh(app)
    return application_out(app, full=True)


@router.get("/stats/summary")
def application_stats(user: CurrentUser, db: DB) -> dict[str, Any]:
    """Synthèse des candidatures du compte par statut (les indicateurs par cohorte sont dans /progress)."""
    apps = db.scalars(select(Application).where(Application.user_id == user.id)).unique().all()
    sent = [a for a in apps if a.sent_at]
    answered = [
        a for a in sent if a.status in ("interview", "technical_test", "rejected", "offer", "accepted")
    ]
    return {
        "total": len(apps),
        "by_status": [
            {"key": k, "label": STATUS_LABELS[k], "count": sum(1 for a in apps if a.status == k)}
            for k in APPLICATION_STATUSES
        ],
        "sent": len(sent),
        "response_rate": round(100 * len(answered) / len(sent)) if sent else None,
        "interviews": sum(
            1 for a in apps if a.status in ("interview", "technical_test", "offer", "accepted")
        ),
        "offers": sum(1 for a in apps if a.status in ("offer", "accepted")),
    }


@router.post("/from-job/{job_id}", status_code=201)
def from_job(job_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Raccourci « Préparer ma candidature » depuis une offre."""
    get_match(db, user, job_id, create=True)
    return create_application(ApplicationIn(job_id=job_id, status="preparing"), user, db)
