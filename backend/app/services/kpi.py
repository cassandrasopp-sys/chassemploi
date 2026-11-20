"""Indicateurs de ChassEmploi : définitions métier centralisées et calculs.

Trois familles, volontairement séparées (elles ne répondent pas à la même question) :

- **compteurs d'action** (accueil) : « que dois-je faire maintenant ? » ;
- **indicateurs de résultat** (Ma progression) : « où en est ma recherche ? » ;
- **qualité des opportunités** : « que valent les offres collectées ? ».

Règles communes :

- tout est calculé sur les données du compte courant (jamais sur un catalogue global) ;
- un taux n'est jamais renvoyé sans son numérateur et son dénominateur ;
- en l'absence de données, la valeur est `None` et non 0 % : l'interface affiche alors
  une explication plutôt qu'un pourcentage trompeur ;
- les fenêtres temporelles sont exprimées en jours glissants jusqu'à l'instant du calcul,
  et les regroupements par semaine se font dans le fuseau `APP_TIMEZONE`.

`DEFINITIONS` est la source unique des définitions : elle est renvoyée par l'API, affichée
dans l'interface (« Comment c'est calculé ») et reprise dans docs/kpi.md.
"""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utcnow
from app.models import Application, CoverLetter, CVVersion, Job, JobMatch, User
from app.services.scoring import all_profile_skills

# Fuseau d'affichage des regroupements calendaires (semaines). Les dates restent stockées en UTC.
APP_TIMEZONE = ZoneInfo("Europe/Paris")

NEW_OFFERS_WINDOW_DAYS = 14
INTERVIEW_WINDOW_DAYS = 14
# En deçà de ce délai, une candidature sans réponse est signalée « récente » : elle peut encore en recevoir.
RECENT_APPLICATION_DAYS = 14
# Taille d'échantillon minimale pour tracer une distribution de salaires.
MIN_SALARY_SAMPLE = 5
SALARY_BIN_EUR = 5_000

# Statuts terminaux : plus aucune relance n'a de sens.
CLOSED_STATUSES = {"rejected", "accepted"}
# Un passage vers l'un de ces statuts matérialise une réponse humaine ou une décision de l'employeur.
RESPONSE_STATUSES = {"interview", "technical_test", "rejected", "offer", "accepted"}
INTERVIEW_STATUSES = {"interview", "technical_test"}
OFFER_STATUSES = {"offer", "accepted"}

DEFINITIONS: dict[str, dict[str, str]] = {
    "new_offers": {
        "label": "Nouvelles offres à examiner",
        "formula": "Nombre d'offres jamais ouvertes, découvertes sur la période.",
        "population": "Offres actives, conformes à vos critères impératifs, non masquées, hors doublons.",
        "period": f"{NEW_OFFERS_WINDOW_DAYS} derniers jours, d'après la date de collecte.",
        "exclusions": "Offres expirées, écartées par vos critères, masquées ou déjà consultées.",
        "source": "Offres collectées par l'agent et correspondances de votre compte.",
        "empty": "0 lorsque tout a été consulté ou qu'aucune collecte récente n'a eu lieu.",
        "destination": "Liste des offres filtrée sur « non consultées ».",
    },
    "incomplete_applications": {
        "label": "Dossiers à terminer",
        "formula": "Candidatures « en préparation » auxquelles il manque au moins un élément de la checklist : "
        "CV sélectionné, CV adapté au pays de l'offre, lettre sélectionnée, lien officiel de candidature.",
        "population": "Candidatures au statut « Dossier en préparation ».",
        "period": "État à l'instant du calcul.",
        "exclusions": "Tous les autres statuts.",
        "source": "Vos candidatures.",
        "empty": "0 lorsqu'aucun dossier n'est en préparation ou que tous sont complets.",
        "destination": "Candidatures filtrées sur les dossiers incomplets.",
    },
    "followups_due": {
        "label": "Relances à effectuer",
        "formula": "Échéances de relance arrivées à date : événements « relance » planifiés non marqués faits, "
        "plus dates de « prochaine relance » dépassées.",
        "population": "Candidatures encore ouvertes (ni refusées ni acceptées).",
        "period": "Échéances dont la date est passée à l'instant du calcul.",
        "exclusions": "Relances déjà faites, candidatures closes.",
        "source": "Agenda de vos candidatures.",
        "empty": "0 lorsqu'aucune relance n'est planifiée ou arrivée à date.",
        "destination": "Candidatures filtrées sur les relances dues.",
    },
    "upcoming_interviews": {
        "label": "Entretiens à venir",
        "formula": "Événements « entretien » planifiés dans la fenêtre, non marqués faits.",
        "population": "Événements d'agenda de type entretien, sur des candidatures non refusées.",
        "period": f"{INTERVIEW_WINDOW_DAYS} prochains jours.",
        "exclusions": "Une candidature au statut « Entretien » sans événement daté n'est pas comptée. "
        "Un entretien annulé doit être supprimé de l'agenda.",
        "source": "Agenda de vos candidatures.",
        "empty": "0 lorsqu'aucun entretien daté n'est enregistré.",
        "destination": "Calendrier des candidatures.",
    },
    "applications_sent": {
        "label": "Candidatures envoyées",
        "formula": "Nombre de candidatures dont la date d'envoi tombe dans la période (la cohorte).",
        "population": "Candidatures ayant une date d'envoi.",
        "period": "Période sélectionnée, d'après la date d'envoi.",
        "exclusions": "Dossiers jamais envoyés.",
        "source": "Vos candidatures. « Déclaré » = vous avez confirmé l'envoi ; « confirmé » = accusé technique "
        "d'une intégration (aucune n'est active aujourd'hui).",
        "empty": "0 ; les taux qui en dépendent ne sont alors pas calculés.",
        "destination": "Candidatures.",
    },
    "response_rate": {
        "label": "Taux de réponse",
        "formula": "Candidatures de la cohorte ayant reçu une réponse ÷ candidatures de la cohorte.",
        "population": "Cohorte des candidatures envoyées pendant la période.",
        "period": "Réponses connues à l'instant du calcul, quelle que soit leur date.",
        "exclusions": "Une réponse = premier passage au statut Entretien, Test technique, Refusée, Proposition ou "
        "Acceptée après l'envoi. Les accusés de réception automatiques sont comptés à part.",
        "source": "Historique des changements de statut.",
        "empty": "Non calculé sans candidature envoyée sur la période.",
        "destination": "Candidatures.",
    },
    "interview_rate": {
        "label": "Candidatures ayant conduit à un entretien",
        "formula": "Candidatures de la cohorte passées par Entretien ou Test technique, ou ayant un entretien "
        "planifié ÷ candidatures de la cohorte.",
        "population": "Cohorte des candidatures envoyées pendant la période.",
        "period": "Entretiens connus à l'instant du calcul.",
        "exclusions": "Chaque candidature est comptée une seule fois.",
        "source": "Historique des statuts et agenda.",
        "empty": "Non calculé sans candidature envoyée sur la période.",
        "destination": "Candidatures.",
    },
    "median_response_delay": {
        "label": "Délai médian avant première réponse",
        "formula": "Médiane, en jours, de (date de première réponse − date d'envoi).",
        "population": "Candidatures de la cohorte ayant reçu une réponse.",
        "period": "Période sélectionnée.",
        "exclusions": "Candidatures sans réponse : le délai réel est donc sous-estimé tant que des réponses sont "
        "en attente.",
        "source": "Date d'envoi et historique des statuts.",
        "empty": "Non calculé sans réponse enregistrée.",
        "destination": "Candidatures.",
    },
    "offers_received": {
        "label": "Propositions reçues",
        "formula": "Candidatures de la cohorte passées par le statut Proposition reçue ou Acceptée.",
        "population": "Cohorte des candidatures envoyées pendant la période.",
        "period": "À l'instant du calcul.",
        "exclusions": "Le montant des propositions n'est pas enregistré par l'application : aucun salaire proposé "
        "n'est donc affiché.",
        "source": "Historique des statuts.",
        "empty": "0.",
        "destination": "Candidatures.",
    },
    "by_stage": {
        "label": "Candidatures par étape",
        "formula": "Nombre de candidatures par statut actuel.",
        "population": "Toutes vos candidatures, quelle que soit leur date.",
        "period": "État à l'instant du calcul (indépendant de la période sélectionnée).",
        "exclusions": "Aucune.",
        "source": "Vos candidatures.",
        "empty": "Aucune candidature enregistrée.",
        "destination": "Candidatures filtrées par statut.",
    },
    "activity": {
        "label": "Activité de candidature",
        "formula": "Nombre de candidatures envoyées par semaine (lundi à dimanche, heure de Paris).",
        "population": "Candidatures ayant une date d'envoi dans la période.",
        "period": "Période sélectionnée ; la semaine en cours, incomplète, est signalée.",
        "exclusions": "Dossiers non envoyés.",
        "source": "Date d'envoi des candidatures.",
        "empty": "Aucune candidature envoyée sur la période.",
        "destination": "Candidatures.",
    },
    "salary_threshold": {
        "label": "Respect du seuil salarial",
        "formula": "Seuil respecté : minimum publié ≥ seuil. À vérifier : la fourchette chevauche le seuil. "
        "Hors critère : plafond publié < seuil. Inconnu : salaire non communiqué.",
        "population": "Offres actives conformes à vos critères, dans les pays ayant un seuil défini.",
        "period": "État à l'instant du calcul.",
        "exclusions": "Le maximum d'une fourchette n'est jamais traité comme un salaire garanti.",
        "source": "Salaire publié dans l'annonce, annualisé et converti en euros (taux BCE).",
        "empty": "Aucune offre collectée.",
        "destination": "Offres.",
    },
    "salary_distribution": {
        "label": "Distribution des salaires publiés",
        "formula": f"Répartition du minimum publié, annualisé en euros, par tranches de {SALARY_BIN_EUR} €.",
        "population": "Offres actives conformes à vos critères, du pays choisi, publiant un salaire.",
        "period": "État à l'instant du calcul.",
        "exclusions": f"Non tracée en dessous de {MIN_SALARY_SAMPLE} annonces. Les estimations de tiers ne sont "
        "pas incluses.",
        "source": "Salaire publié ; les montants horaires ou journaliers annualisés sont signalés.",
        "empty": "Échantillon insuffisant : le nombre d'annonces disponibles est indiqué.",
        "destination": "Offres avec salaire communiqué.",
    },
}


# --------------------------------------------------------------------------- règles métier partagées


def classify_salary(minimum: float | None, maximum: float | None, threshold: float | None) -> str:
    """Situe un salaire publié par rapport au seuil souhaité.

    Retourne `unknown` (salaire absent), `no_threshold` (pas de seuil pour ce pays), `met`
    (minimum publié ≥ seuil), `below` (plafond publié < seuil) ou `to_verify` (la fourchette
    chevauche le seuil).

    Le maximum n'est jamais pris pour un salaire garanti. Exemple avec un seuil de 40 000 € :
    38–45 k€ → `to_verify` ; 40–45 k€ → `met` ; 32–38 k€ → `below` ; un montant unique de
    38 k€ (pas de maximum) → `below`.
    """
    if minimum is None:
        return "unknown"
    if not threshold:
        return "no_threshold"
    if minimum >= threshold:
        return "met"
    if (maximum or minimum) < threshold:
        return "below"
    return "to_verify"


def application_checklist(application: Application, official_url: str | None) -> list[dict[str, Any]]:
    """Checklist unique d'un dossier de candidature (réutilisée par la fiche et par le compteur).

    « CV adapté au pays » : le CV choisi doit avoir été préparé pour le pays de l'offre (usages
    de rubriques, informations personnelles, niveaux de langue). Sans pays connu pour l'offre,
    l'élément est considéré comme rempli : rien ne permet de le vérifier.
    """
    cv = application.cv_version
    country = (application.country or "").upper()
    return [
        {"key": "cv", "label": "CV sélectionné", "done": application.cv_version_id is not None},
        {
            "key": "cv_country",
            "label": "CV adapté au pays de l'offre",
            "done": cv is not None and (not country or (cv.country or "").upper() == country),
        },
        {
            "key": "letter",
            "label": "Lettre de motivation sélectionnée",
            "done": application.cover_letter_id is not None,
        },
        {"key": "url", "label": "Lien officiel de candidature disponible", "done": bool(official_url)},
    ]


def is_incomplete(application: Application) -> bool:
    """Vrai pour un dossier en préparation auquel il manque un élément de la checklist."""
    if application.status != "preparing":
        return False
    return not all(item["done"] for item in application_checklist(application, application.url))


def profile_checklist(user: User) -> list[dict[str, Any]]:
    """Éléments du profil dont dépendent le score, les CV et les lettres."""
    profile = user.profile
    experiences = profile.experiences or []
    return [
        {"key": "headline", "label": "Titre professionnel", "done": bool(profile.headline.strip())},
        {"key": "location", "label": "Ville de résidence", "done": bool(profile.location.strip())},
        {"key": "skills", "label": "Au moins 5 compétences", "done": len(all_profile_skills(profile)) >= 5},
        {
            "key": "experience_dates",
            "label": "Une expérience avec ses dates",
            "done": any(e.get("start") for e in experiences),
        },
        {"key": "education", "label": "Une formation", "done": bool(profile.education)},
        {"key": "languages", "label": "Vos langues", "done": bool(profile.languages)},
    ]


def _eligible_offers(user_id: int):
    """Population de référence des indicateurs d'offres : actives, conformes, visibles, hors doublons."""
    return (
        select(Job, JobMatch)
        .join(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.user_id == user_id))
        .where(
            Job.duplicate_of_id.is_(None),
            Job.status != "expired",
            JobMatch.eligible.is_(True),
            JobMatch.is_hidden.is_(False),
        )
    )


def _applications(db: Session, user_id: int) -> list[Application]:
    return list(db.scalars(select(Application).where(Application.user_id == user_id)).unique())


def due_followups(applications: list[Application], now: datetime) -> list[dict[str, Any]]:
    """Échéances de relance arrivées à date, sur des candidatures encore ouvertes."""
    due: list[dict[str, Any]] = []
    for app in applications:
        if app.status in CLOSED_STATUSES:
            continue
        for event in app.events:
            scheduled = ensure_utc(event.scheduled_for)
            if event.kind == "followup" and scheduled and scheduled <= now and not event.done:
                due.append(
                    {"application_id": app.id, "title": app.title, "label": event.label, "at": scheduled}
                )
        follow = ensure_utc(app.next_followup_at)
        if follow and follow <= now:
            due.append(
                {"application_id": app.id, "title": app.title, "label": "Relance prévue", "at": follow}
            )
    return sorted(due, key=lambda item: item["at"])


def upcoming_interviews(applications: list[Application], now: datetime) -> list[dict[str, Any]]:
    """Entretiens datés dans la fenêtre à venir. Un statut « Entretien » sans date n'en fait pas partie."""
    horizon = now + timedelta(days=INTERVIEW_WINDOW_DAYS)
    found: list[dict[str, Any]] = []
    for app in applications:
        if app.status == "rejected":
            continue
        for event in app.events:
            scheduled = ensure_utc(event.scheduled_for)
            if event.kind == "interview" and scheduled and now < scheduled <= horizon and not event.done:
                found.append(
                    {
                        "application_id": app.id,
                        "title": app.title,
                        "company": app.company,
                        "label": event.label,
                        "at": scheduled,
                    }
                )
    return sorted(found, key=lambda item: item["at"])


# --------------------------------------------------------------------------- accueil


def action_counters(db: Session, user: User, now: datetime | None = None) -> dict[str, Any]:
    """Les quatre compteurs d'action de l'accueil, avec le détail utile à la « prochaine étape »."""
    now = now or utcnow()
    applications = _applications(db, user.id)
    offers = _eligible_offers(user.id).subquery()
    new_offers = (
        db.scalar(
            select(func.count())
            .select_from(offers)
            .where(
                offers.c.seen_at.is_(None),
                offers.c.collected_at >= now - timedelta(days=NEW_OFFERS_WINDOW_DAYS),
            )
        )
        or 0
    )
    incomplete = [app for app in applications if is_incomplete(app)]
    followups = due_followups(applications, now)
    interviews = upcoming_interviews(applications, now)
    return {
        "new_offers": {"value": new_offers, "window_days": NEW_OFFERS_WINDOW_DAYS},
        "incomplete_applications": {
            "value": len(incomplete),
            "items": [
                {"application_id": a.id, "title": a.title, "company": a.company} for a in incomplete[:3]
            ],
        },
        "followups_due": {"value": len(followups), "items": followups[:3]},
        "upcoming_interviews": {
            "value": len(interviews),
            "window_days": INTERVIEW_WINDOW_DAYS,
            "items": interviews[:3],
        },
    }


def next_step(
    user: User, counters: dict[str, Any], *, offers_total: int, sources_available: int, now: datetime
) -> dict[str, Any]:
    """Recommande UNE action, d'après l'état réel du compte.

    Ordre de priorité : ce qui a une date d'abord (entretien imminent, relance due), puis ce
    qui est déjà engagé (dossier incomplet), puis les prérequis (profil, sources, première
    collecte), enfin la découverte. Aucune urgence n'est fabriquée : sans rien à signaler, la
    recommandation est une simple invitation à explorer.
    """
    interviews = counters["upcoming_interviews"]["items"]
    if interviews and interviews[0]["at"] <= now + timedelta(hours=72):
        first = interviews[0]
        return {
            "key": "prepare_interview",
            "title": "Préparer votre entretien",
            "detail": f"{first['label']} — {first['title']}"
            + (f" ({first['company']})" if first.get("company") else ""),
            "due_at": first["at"],
            "action": "Ouvrir le dossier",
            "link": f"/candidatures?id={first['application_id']}",
        }
    followups = counters["followups_due"]["items"]
    if followups:
        first = followups[0]
        return {
            "key": "followup",
            "title": "Effectuer une relance prévue",
            "detail": f"{first['label']} — {first['title']}",
            "due_at": first["at"],
            "action": "Voir la relance",
            "link": f"/candidatures?id={first['application_id']}",
        }
    incomplete = counters["incomplete_applications"]["items"]
    if incomplete:
        first = incomplete[0]
        return {
            "key": "finish_application",
            "title": "Terminer un dossier",
            "detail": f"{first['title']}" + (f" — {first['company']}" if first.get("company") else ""),
            "due_at": None,
            "action": "Compléter le dossier",
            "link": f"/candidatures?id={first['application_id']}",
        }
    missing = [item["label"] for item in profile_checklist(user) if not item["done"]]
    if missing:
        return {
            "key": "complete_profile",
            "title": "Compléter votre profil",
            "detail": "Il manque : " + ", ".join(missing).lower() + ". Le score et vos CV en dépendent.",
            "due_at": None,
            "action": "Compléter mon profil",
            "link": "/parametres?onglet=profil",
        }
    if offers_total == 0:
        if sources_available == 0:
            return {
                "key": "configure_source",
                "title": "Configurer une source d'offres",
                "detail": "Aucune source activée n'est opérationnelle pour l'instant.",
                "due_at": None,
                "action": "Configurer les sources",
                "link": "/parametres?onglet=sources",
            }
        return {
            "key": "first_collection",
            "title": "Lancer votre première collecte",
            "detail": f"{sources_available} source(s) prête(s) à être interrogée(s).",
            "due_at": None,
            "action": "Lancer la collecte",
            "link": "#collecte",
        }
    new_offers = counters["new_offers"]["value"]
    if new_offers:
        return {
            "key": "review_offers",
            "title": "Consulter vos nouvelles offres",
            "detail": f"{new_offers} offre(s) conforme(s) à vos critères n'ont pas encore été ouvertes.",
            "due_at": None,
            "action": "Voir les nouvelles offres",
            "link": "/offres?nouvelles=1",
        }
    return {
        "key": "explore",
        "title": "Tout est à jour",
        "detail": "Aucune échéance en attente. Vous pouvez explorer vos recommandations.",
        "due_at": None,
        "action": "Voir mes recommandations",
        "link": "/recommandations",
    }


def recommendation_reason(match: JobMatch) -> str | None:
    """Raison concise d'une recommandation, tirée de l'analyse réellement enregistrée (jamais générée ici)."""
    analysis = match.ai_result if match.ai_status == "done" and match.ai_result else match.breakdown
    if not analysis:
        return None
    matched = analysis.get("matched_skills") or []
    if matched:
        return "Compétences communes : " + ", ".join(matched[:3])
    strengths = analysis.get("strengths") or []
    return strengths[0] if strengths else None


def discovery(db: Session, user: User) -> dict[str, Any]:
    """Destinations et entreprises présentes dans les offres conformes du compte."""
    offers = _eligible_offers(user.id).subquery()
    by_country: dict[str, int] = dict(
        db.execute(
            select(offers.c.country, func.count())
            .where(offers.c.country.is_not(None))
            .group_by(offers.c.country)
        ).all()
    )
    cities = db.execute(
        select(offers.c.country, offers.c.city, func.count())
        .where(offers.c.city.is_not(None))
        .group_by(offers.c.country, offers.c.city)
        .order_by(func.count().desc())
    ).all()
    destinations = []
    for rule in user.criteria.countries or []:
        code = rule["code"]
        destinations.append(
            {
                "code": code,
                "label": rule.get("label", code),
                "offers": by_country.get(code, 0),
                "top_cities": [{"city": city, "offers": n} for c, city, n in cities if c == code][:3],
            }
        )
    companies = db.execute(
        select(offers.c.company, func.count(), func.max(offers.c.score), func.min(offers.c.country))
        .where(offers.c.company.is_not(None))
        .group_by(offers.c.company)
        .order_by(func.count().desc())
        .limit(6)
    ).all()
    return {
        "destinations": destinations,
        "top_cities": [{"country": c, "city": city, "offers": n} for c, city, n in cities[:8]],
        "companies": [
            {"company": name, "offers": n, "best_score": best, "country": country}
            for name, n, best, country in companies
        ],
    }


def onboarding(db: Session, user: User, offers_total: int, applications_total: int) -> dict[str, Any]:
    """Parcours de démarrage en trois étapes, d'après ce qui existe réellement dans le compte."""
    profile_done = all(item["done"] for item in profile_checklist(user))
    steps = [
        {
            "key": "profile",
            "label": "Compléter votre profil",
            "detail": "Vos expériences datées, votre ville et vos compétences alimentent le score et les CV.",
            "done": profile_done,
            "link": "/parametres?onglet=profil",
        },
        {
            "key": "collect",
            "label": "Collecter vos premières offres",
            "detail": "L'agent interroge les sources activées et écarte les offres hors critères.",
            "done": offers_total > 0,
            "link": "/parametres?onglet=sources",
        },
        {
            "key": "apply",
            "label": "Préparer une première candidature",
            "detail": "Depuis une offre, constituez le dossier : CV, lettre, lien officiel.",
            "done": applications_total > 0,
            "link": "/recommandations",
        },
    ]
    return {"steps": steps, "complete": all(step["done"] for step in steps)}


def preparation_assets(db: Session, user_id: int) -> dict[str, int]:
    def count(model: Any) -> int:
        return db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id)) or 0

    return {"cv_versions": count(CVVersion), "cover_letters": count(CoverLetter)}


# --------------------------------------------------------------------------- progression


def _first_event(application: Application, statuses: set[str], after: datetime) -> datetime | None:
    """Date du premier changement de statut vers l'un des `statuses`, postérieur à l'envoi."""
    dates = [
        occurred
        for event in application.events
        if event.kind == "status"
        and (event.payload or {}).get("to") in statuses
        and (occurred := ensure_utc(event.occurred_at)) is not None
        and occurred >= after
    ]
    return min(dates) if dates else None


def _week_start(moment: datetime) -> datetime:
    local = moment.astimezone(APP_TIMEZONE)
    monday = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday


def results(db: Session, user: User, days: int, now: datetime | None = None) -> dict[str, Any]:
    """Indicateurs de résultat sur la cohorte des candidatures envoyées pendant la période.

    Tous les taux portent sur cette même cohorte, et chaque candidature n'y est comptée qu'une
    fois. Les réponses sont lues dans l'historique des changements de statut (et non déduites du
    statut courant), ce qui évite de réécrire le passé quand un statut est modifié par la suite.

    Exemple : 12 candidatures envoyées sur 90 jours, dont 3 passées à « Entretien » ou « Refusée »
    → taux de réponse 3 / 12 = 25 %, renvoyé avec ses deux effectifs.
    """
    now = now or utcnow()
    start = now - timedelta(days=days)
    applications = _applications(db, user.id)
    cohort = [a for a in applications if (sent := ensure_utc(a.sent_at)) is not None and start <= sent <= now]

    responded: list[tuple[Application, datetime]] = []
    interviewed = offers = acknowledged = recent_waiting = 0
    for app in cohort:
        sent = ensure_utc(app.sent_at)
        assert sent is not None
        first_response = _first_event(app, RESPONSE_STATUSES, sent)
        if first_response:
            responded.append((app, first_response))
        elif now - sent < timedelta(days=RECENT_APPLICATION_DAYS):
            recent_waiting += 1
        if _first_event(app, INTERVIEW_STATUSES, sent) or any(e.kind == "interview" for e in app.events):
            interviewed += 1
        if _first_event(app, OFFER_STATUSES, sent):
            offers += 1
        if any(e.kind == "acknowledgement" for e in app.events):
            acknowledged += 1

    delays = [(when - ensure_utc(app.sent_at)).total_seconds() / 86400 for app, when in responded]  # type: ignore[operator]
    sent_count = len(cohort)

    def rate(numerator: int) -> dict[str, Any]:
        return {
            "numerator": numerator,
            "denominator": sent_count,
            "percent": round(100 * numerator / sent_count) if sent_count else None,
        }

    # Activité hebdomadaire : toutes les semaines de la période sont présentes, y compris à zéro.
    weeks: Counter[datetime] = Counter(_week_start(ensure_utc(a.sent_at)) for a in cohort)  # type: ignore[arg-type]
    cursor, current_week = _week_start(start), _week_start(now)
    activity = []
    while cursor <= current_week:
        activity.append(
            {
                "week_start": cursor.date().isoformat(),
                "count": weeks.get(cursor, 0),
                "partial": cursor == current_week,
            }
        )
        cursor += timedelta(days=7)

    # Comparaison avec la période précédente : seulement si le compte suivait déjà des candidatures
    # avant celle-ci (sinon la « hausse » ne mesurerait que le début d'utilisation).
    previous_start = start - timedelta(days=days)
    oldest = min((ensure_utc(a.created_at) for a in applications), default=None)  # type: ignore[type-var]
    previous = None
    if oldest is not None and oldest <= previous_start:
        previous = sum(
            1
            for a in applications
            if (s := ensure_utc(a.sent_at)) is not None and previous_start <= s < start
        )

    stage_counts = Counter(a.status for a in applications)
    return {
        "period_days": days,
        "period_start": start,
        "computed_at": now,
        "sent": {
            "value": sent_count,
            "declared": sum(1 for a in cohort if a.sent_confirmation != "api_confirmed"),
            "confirmed": sum(1 for a in cohort if a.sent_confirmation == "api_confirmed"),
            "previous_period": previous,
        },
        "responses": {
            **rate(len(responded)),
            "acknowledgements": acknowledged,
            "recent_waiting": recent_waiting,
        },
        "interviews": rate(interviewed),
        "offers": {"value": offers},
        "median_response_delay_days": {
            "value": round(statistics.median(delays), 1) if delays else None,
            "sample": len(delays),
        },
        "by_stage": {
            "total": len(applications),
            "items": [{"status": s, "count": n} for s, n in stage_counts.items()],
        },
        "activity": activity,
    }


def opportunity_quality(
    db: Session, user: User, country: str | None = None, now: datetime | None = None
) -> dict[str, Any]:
    """Qualité des offres conformes : seuil salarial, informations à vérifier, fraîcheur, distribution."""
    now = now or utcnow()
    rows = db.execute(_eligible_offers(user.id)).all()
    thresholds = {c["code"]: c.get("min_salary_eur") for c in user.criteria.countries or []}

    salary_status: Counter[str] = Counter()
    to_verify = fresh_7 = fresh_30 = undated = 0
    last_check: datetime | None = None
    last_collected: datetime | None = None
    for job, _match in rows:
        salary_status[
            classify_salary(job.salary_annual_eur_min, job.salary_annual_eur_max, thresholds.get(job.country))
        ] += 1
        extra = job.extra or {}
        if (
            job.contract_type is None
            or extra.get("contract_inferred")
            or extra.get("description_unavailable")
        ):
            to_verify += 1
        published = ensure_utc(job.published_at)
        if published is None:
            undated += 1
        elif now - published <= timedelta(days=7):
            fresh_7 += 1
        elif now - published <= timedelta(days=30):
            fresh_30 += 1
        checked, collected = ensure_utc(job.link_checked_at), ensure_utc(job.collected_at)
        if checked and (last_check is None or checked > last_check):
            last_check = checked
        if collected and (last_collected is None or collected > last_collected):
            last_collected = collected

    total = len(rows)
    with_salary = total - salary_status["unknown"]
    target = country or next((c for c, t in thresholds.items() if t), None) or next(iter(thresholds), None)
    sample = [job for job, _ in rows if job.country == target and job.salary_annual_eur_min is not None]
    distribution: dict[str, Any] = {
        "country": target,
        "threshold": thresholds.get(target) if target else None,
        "sample": len(sample),
        "minimum_sample": MIN_SALARY_SAMPLE,
        "bin_size": SALARY_BIN_EUR,
        "annualized_estimates": sum(1 for j in sample if (j.extra or {}).get("salary_annualized_estimate")),
        "converted": sum(1 for j in sample if j.salary_currency not in (None, "EUR")),
        "bins": [],
    }
    if len(sample) >= MIN_SALARY_SAMPLE:
        bins: Counter[int] = Counter(
            int((j.salary_annual_eur_min or 0) // SALARY_BIN_EUR) * SALARY_BIN_EUR for j in sample
        )
        low, high = min(bins), max(bins)
        distribution["bins"] = [
            {"from": start, "to": start + SALARY_BIN_EUR, "count": bins.get(start, 0)}
            for start in range(low, high + SALARY_BIN_EUR, SALARY_BIN_EUR)
        ]
    return {
        "total": total,
        "with_salary": with_salary,
        "salary_status": {
            key: salary_status.get(key, 0) for key in ("met", "to_verify", "below", "unknown", "no_threshold")
        },
        "to_verify_information": to_verify,
        "freshness": {
            "last_7_days": fresh_7,
            "last_30_days": fresh_30,
            "older": total - fresh_7 - fresh_30 - undated,
            "undated": undated,
        },
        "last_link_check": last_check,
        "last_collected": last_collected,
        "salary_distribution": distribution,
        "computed_at": now,
    }
