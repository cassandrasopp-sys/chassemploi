"""Indicateurs : chaque test fixe une population précise et vérifie la formule documentée."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.core.time import utcnow
from app.models import Application, ApplicationEvent, JobMatch
from app.services import kpi, scoring
from tests.conftest import make_job


def _application(db, user, *, status="preparing", sent_days_ago=None, **fields) -> Application:
    app = Application(user_id=user.id, title=fields.pop("title", "Data Analyst"), status=status, **fields)
    if sent_days_ago is not None:
        app.sent_at = utcnow() - timedelta(days=sent_days_ago)
        app.sent_confirmation = "user_declared"
    db.add(app)
    db.commit()
    return app


def _status_event(db, app: Application, to: str, days_ago: float) -> None:
    app.events.append(
        ApplicationEvent(
            kind="status", label=to, payload={"to": to}, occurred_at=utcnow() - timedelta(days=days_ago)
        )
    )
    db.commit()


# ----------------------------------------------------------------- seuil salarial


@pytest.mark.parametrize(
    ("low", "high", "threshold", "expected"),
    [
        (None, None, 40000, "unknown"),
        (45000, 50000, None, "no_threshold"),
        (40000, 45000, 40000, "met"),
        (42000, None, 40000, "met"),
        (38000, 45000, 40000, "to_verify"),  # la fourchette chevauche le seuil
        (32000, 38000, 40000, "below"),  # plafond publié sous le seuil
        (38000, None, 40000, "below"),  # montant unique sous le seuil
    ],
)
def test_classify_salary(low, high, threshold, expected):
    assert kpi.classify_salary(low, high, threshold) == expected


def test_scoring_never_treats_range_maximum_as_guaranteed(db, user):
    straddling = make_job(db, salary_annual_eur_min=36000, salary_annual_eur_max=48000)
    result = scoring.score_job(straddling, user.profile, user.criteria)
    salary = result.breakdown["dimensions"]["salary"]
    assert salary["score"] == 70 and "à vérifier" in salary["details"][0]
    assert result.eligible  # un salaire à vérifier n'exclut pas l'offre


# ----------------------------------------------------------------- compteurs d'action


def test_new_offers_counts_only_unseen_eligible_recent_visible_offers(db, user):
    make_job(db, external_id="vue")
    make_job(db, external_id="nouvelle", title="Consultante Power Platform")
    make_job(db, external_id="masquee", title="Power BI Developer")
    make_job(db, external_id="exclue", title="Stage data", contract_type="internship")
    make_job(db, external_id="expiree", title="Business Analyst IT", status="expired")
    make_job(db, external_id="ancienne", title="PMO junior", collected_at=utcnow() - timedelta(days=40))
    scoring.score_all(db, user.id, user.profile, user.criteria)
    matches = {m.job.external_id: m for m in db.query(JobMatch)}
    matches["vue"].seen_at = utcnow()
    matches["masquee"].is_hidden = True
    db.commit()
    assert kpi.action_counters(db, user)["new_offers"] == {"value": 1, "window_days": 14}


def test_incomplete_applications_follow_the_explicit_checklist(db, user):
    _application(db, user, title="Incomplet")  # ni CV, ni lettre, ni lien
    _application(db, user, title="Autre statut", status="to_review")
    complete = _application(db, user, title="Complet", url="https://exemple.org/postuler")
    letter = __import__("app.models", fromlist=["CoverLetter"]).CoverLetter(
        user_id=user.id, title="L", content="x"
    )
    version = __import__("app.models", fromlist=["CVVersion"]).CVVersion(user_id=user.id, title="CV")
    db.add_all([letter, version])
    db.commit()
    complete.cv_version_id, complete.cover_letter_id = version.id, letter.id
    db.commit()
    counter = kpi.action_counters(db, user)["incomplete_applications"]
    assert counter["value"] == 1 and counter["items"][0]["title"] == "Incomplet"


def test_followups_are_due_only_when_dated_in_the_past_and_application_is_open(db, user):
    now = utcnow()
    open_app = _application(db, user, status="sent", sent_days_ago=10)
    open_app.events.append(
        ApplicationEvent(kind="followup", label="Relancer RH", scheduled_for=now - timedelta(hours=3))
    )
    open_app.events.append(
        ApplicationEvent(kind="followup", label="Plus tard", scheduled_for=now + timedelta(days=3))
    )
    open_app.events.append(
        ApplicationEvent(kind="followup", label="Déjà fait", scheduled_for=now - timedelta(days=2), done=True)
    )
    closed = _application(
        db, user, status="rejected", sent_days_ago=20, next_followup_at=now - timedelta(days=1)
    )
    dated = _application(db, user, status="sent", sent_days_ago=8, next_followup_at=now - timedelta(days=1))
    db.commit()
    counter = kpi.action_counters(db, user)["followups_due"]
    assert counter["value"] == 2
    assert {item["application_id"] for item in counter["items"]} == {open_app.id, dated.id}
    assert closed.id not in {item["application_id"] for item in counter["items"]}


def test_interviews_require_a_dated_event_not_just_a_status(db, user):
    now = utcnow()
    status_only = _application(db, user, title="Statut seul", status="interview", sent_days_ago=5)
    planned = _application(db, user, title="Planifié", status="interview", sent_days_ago=5)
    planned.events.append(
        ApplicationEvent(kind="interview", label="Entretien RH", scheduled_for=now + timedelta(days=2))
    )
    planned.events.append(
        ApplicationEvent(kind="interview", label="Trop loin", scheduled_for=now + timedelta(days=30))
    )
    planned.events.append(
        ApplicationEvent(kind="interview", label="Passé", scheduled_for=now - timedelta(days=1))
    )
    db.commit()
    counter = kpi.action_counters(db, user)["upcoming_interviews"]
    assert counter["value"] == 1 and counter["items"][0]["label"] == "Entretien RH"
    assert status_only.id not in {i["application_id"] for i in counter["items"]}


# ----------------------------------------------------------------- prochaine étape


def _next(db, user, **overrides):
    counters = kpi.action_counters(db, user)
    params = {"offers_total": 0, "sources_available": 1, "now": utcnow(), **overrides}
    return kpi.next_step(user, counters, **params)


def test_next_step_follows_the_documented_priority(db, user):
    # Profil initial : il manque la ville et les dates d'expérience.
    assert _next(db, user)["key"] == "complete_profile"
    user.profile.location = "Marseille"
    user.profile.experiences = [{**user.profile.experiences[0], "start": "09/2023"}]
    db.commit()
    assert _next(db, user, sources_available=0)["key"] == "configure_source"
    assert _next(db, user)["key"] == "first_collection"
    make_job(db)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    assert _next(db, user, offers_total=1)["key"] == "review_offers"
    db.query(JobMatch).one().seen_at = utcnow()
    db.commit()
    assert _next(db, user, offers_total=1)["key"] == "explore"  # rien à signaler : aucune urgence inventée

    app = _application(db, user)
    assert _next(db, user, offers_total=1)["key"] == "finish_application"
    app.status, app.next_followup_at = "sent", utcnow() - timedelta(hours=1)
    db.commit()
    assert _next(db, user, offers_total=1)["key"] == "followup"
    app.events.append(
        ApplicationEvent(kind="interview", label="Entretien", scheduled_for=utcnow() + timedelta(days=1))
    )
    db.commit()
    assert _next(db, user, offers_total=1)["key"] == "prepare_interview"


# ----------------------------------------------------------------- indicateurs de résultat


def test_results_without_data_return_none_rates_not_zero_percent(db, user):
    results = kpi.results(db, user, days=90)
    assert results["sent"]["value"] == 0 and results["sent"]["previous_period"] is None
    assert results["responses"] == {
        "numerator": 0,
        "denominator": 0,
        "percent": None,
        "acknowledgements": 0,
        "recent_waiting": 0,
    }
    assert results["median_response_delay_days"] == {"value": None, "sample": 0}
    assert results["by_stage"] == {"total": 0, "items": []}


def test_results_use_one_cohort_and_read_responses_from_history(db, user):
    answered = _application(db, user, title="Répondu", status="interview", sent_days_ago=30)
    _status_event(db, answered, "interview", days_ago=20)  # réponse 10 jours après l'envoi
    refused = _application(db, user, title="Refusé", status="rejected", sent_days_ago=40)
    _status_event(db, refused, "rejected", days_ago=36)  # 4 jours
    waiting = _application(db, user, title="En attente", status="sent", sent_days_ago=60)
    waiting.events.append(ApplicationEvent(kind="acknowledgement", label="Accusé automatique"))
    _application(db, user, title="Récente", status="sent", sent_days_ago=3)
    _application(db, user, title="Hors période", status="sent", sent_days_ago=200)
    _application(db, user, title="Jamais envoyée")
    # Statut modifié sans historique : ne doit pas fabriquer une réponse rétroactive.
    _application(db, user, title="Statut seul", status="offer", sent_days_ago=15)
    db.commit()

    results = kpi.results(db, user, days=90)
    assert (
        results["sent"]["value"] == 5
        and results["sent"]["declared"] == 5
        and results["sent"]["confirmed"] == 0
    )
    assert results["responses"]["numerator"] == 2 and results["responses"]["denominator"] == 5
    assert results["responses"]["percent"] == 40
    assert results["responses"]["acknowledgements"] == 1  # compté à part, pas comme une réponse
    assert results["responses"]["recent_waiting"] == 1  # peut encore recevoir une réponse
    assert results["interviews"] == {"numerator": 1, "denominator": 5, "percent": 20}
    assert results["offers"]["value"] == 0
    assert results["median_response_delay_days"] == {"value": 7.0, "sample": 2}
    assert results["by_stage"]["total"] == 7  # toutes les candidatures, indépendamment de la période
    assert sum(week["count"] for week in results["activity"]) == 5
    assert results["activity"][-1]["partial"] is True and all(
        not w["partial"] for w in results["activity"][:-1]
    )


def test_previous_period_is_compared_only_when_the_account_already_tracked_applications(db, user):
    recent = _application(db, user, status="sent", sent_days_ago=10)
    assert kpi.results(db, user, days=30)["sent"]["previous_period"] is None
    old = _application(db, user, status="sent", sent_days_ago=45)
    old.created_at = utcnow() - timedelta(days=70)
    db.commit()
    assert kpi.results(db, user, days=30)["sent"]["previous_period"] == 1
    assert recent.id != old.id


# ----------------------------------------------------------------- qualité des opportunités


def test_opportunity_quality_and_salary_distribution(db, user):
    for index, (low, high) in enumerate([(41000, 45000), (38000, 44000), (30000, 35000), (None, None)]):
        make_job(
            db,
            external_id=f"s{index}",
            title=f"Data Analyst {index}",
            salary_annual_eur_min=low,
            salary_annual_eur_max=high,
        )
    make_job(db, external_id="be", title="BI Analyst", country="BE", city="Namur", contract_type=None)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    quality = kpi.opportunity_quality(db, user)
    assert quality["total"] == 5 and quality["with_salary"] == 3
    assert quality["salary_status"] == {"met": 1, "to_verify": 1, "below": 1, "unknown": 2, "no_threshold": 0}
    assert quality["to_verify_information"] == 1  # contrat non précisé
    distribution = quality["salary_distribution"]
    # 3 salaires publiés en France : sous le minimum de 5, la distribution n'est pas tracée.
    assert distribution["country"] == "FR" and distribution["sample"] == 3 and distribution["bins"] == []

    for index in range(3):
        make_job(
            db,
            external_id=f"t{index}",
            title=f"Consultante SI {index}",
            salary_annual_eur_min=42000 + 6000 * index,
        )
    scoring.score_all(db, user.id, user.profile, user.criteria)
    distribution = kpi.opportunity_quality(db, user)["salary_distribution"]
    assert distribution["sample"] == 6 and distribution["threshold"] == 40000
    assert sum(b["count"] for b in distribution["bins"]) == 6
    assert distribution["bins"][0] == {"from": 30000, "to": 35000, "count": 1}
    assert [b["from"] for b in distribution["bins"]] == list(range(30000, 55000, 5000))  # tranches continues


# ----------------------------------------------------------------- routes


def test_home_and_progress_routes_expose_definitions_and_real_state(client, db, user):
    home = client.get("/api/home").json()
    assert home["first_name"] == "Camille" and home["selection"] == [] and home["offers_total"] == 0
    assert {k: v["value"] for k, v in home["counters"].items()} == {
        "new_offers": 0, "incomplete_applications": 0, "followups_due": 0, "upcoming_interviews": 0,
    }  # fmt: skip
    assert [s["done"] for s in home["onboarding"]["steps"]] == [False, False, False]
    assert set(home["definitions"]) == set(home["counters"])

    job = make_job(db)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    home = client.get("/api/home").json()
    assert home["counters"]["new_offers"]["value"] == 1
    assert home["selection"][0]["id"] == job.id and "Power" in home["selection"][0]["reason"]
    assert home["discovery"]["destinations"][0] == {
        "code": "FR", "label": "France", "offers": 1, "top_cities": [{"city": "Marseille", "offers": 1}],
    }  # fmt: skip
    # Le clic sur le compteur mène à une liste de même effectif.
    assert client.get("/api/jobs", params={"unseen": True, "new_since_days": 14}).json()["total"] == 1
    client.get(f"/api/jobs/{job.id}")  # consultation de la fiche
    assert client.get("/api/home").json()["counters"]["new_offers"]["value"] == 0
    assert client.get("/api/jobs", params={"location": "marseille"}).json()["total"] == 1
    assert client.get("/api/jobs", params={"location": "Belgique"}).json()["total"] == 0

    app_id = client.post(f"/api/applications/from-job/{job.id}").json()["id"]
    assert client.get("/api/home").json()["counters"]["incomplete_applications"]["value"] == 1
    assert [
        a["id"] for a in client.get("/api/applications", params={"focus": "incomplete"}).json()["items"]
    ] == [app_id]
    assert client.get("/api/applications", params={"focus": "followups"}).json()["items"] == []

    progress = client.get("/api/progress", params={"days": 30}).json()
    assert progress["results"]["responses"]["percent"] is None
    assert progress["quality"]["total"] == 1 and "response_rate" in progress["definitions"]
    assert client.get("/api/progress", params={"days": 3}).status_code == 422
    assert client.patch("/api/account", json={"theme": "system"}).json()["theme"] == "system"
