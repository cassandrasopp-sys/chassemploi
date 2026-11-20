"""Connecteurs testés contre des réponses HTTP simulées reproduisant le format réel de chaque API."""

from __future__ import annotations

from datetime import timedelta

import httpx
import pytest

from app.connectors.ats_boards import GreenhouseConnector, LeverConnector, SmartRecruitersConnector
from app.connectors.base import ConnectorError, HttpClient, RawJob
from app.connectors.france_travail import FranceTravailConnector
from app.connectors.public_feeds import AdzunaConnector, ForemConnector
from app.connectors.registry import build_connectors
from app.core.config import Settings
from app.core.time import utcnow
from app.models import Job, SourceRun, TaskRun
from app.services import collector


def _http(handler, settings: Settings | None = None) -> HttpClient:
    client = HttpClient(settings or Settings(), transport=httpx.MockTransport(handler))
    client._min_interval, client.backoff_factor = 0, 0
    return client


def _query(user, **boards):
    query = collector.build_query(user.criteria)
    query.boards = boards
    return query


def test_france_travail_requires_credentials_and_maps_fields(user):
    assert FranceTravailConnector(Settings()).availability()[0] is False
    settings = Settings(france_travail_client_id="id", france_travail_client_secret="secret")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.method == "POST":
            assert b"client_credentials" in request.content
            return httpx.Response(200, json={"access_token": "tok"})
        assert request.headers["authorization"] == "Bearer tok"
        return httpx.Response(200, json={"resultats": [{
            "id": "198ABC", "intitule": "Développeur Power Apps H/F", "description": "CDI. Anglais professionnel.",
            "dateCreation": "2026-11-10T08:00:00.000Z", "lieuTravail": {"libelle": "13 - MARSEILLE 02"},
            "entreprise": {"nom": "ACME"}, "typeContrat": "CDI", "typeContratLibelle": "Contrat à durée indéterminée",
            "experienceExige": "D", "experienceLibelle": "Débutant accepté",
            "salaire": {"libelle": "Annuel de 40000.0 Euros à 45000.0 Euros sur 12.0 mois"},
            "contact": {"nom": "Mme Martin", "courriel": "recrutement@acme.example"},
            "origineOffre": {"urlOrigine": "https://candidat.francetravail.fr/offres/recherche/detail/198ABC"},
        }]})  # fmt: skip

    query = _query(user)
    query.keywords = ["Power Apps"]
    jobs = list(FranceTravailConnector(settings).fetch(query, _http(handler, settings)))
    assert len(jobs) == 1 and len(calls) == 2
    job = jobs[0]
    assert (job.country, job.city, job.experience_min_years) == ("FR", "Marseille 02", 0)
    assert job.extra["contact"]["email"] == "recrutement@acme.example"


def test_adzuna_never_stores_predicted_salary_as_offered(user):
    settings = Settings(adzuna_app_id="a", adzuna_app_key="k")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [
            {"id": 1, "title": "Data Analyst", "redirect_url": "https://adzuna.example/1", "salary_min": 38000,
             "salary_max": 42000, "salary_is_predicted": "1", "location": {"area": ["France", "Lyon"]}},
            {"id": 2, "title": "BI Analyst", "redirect_url": "https://adzuna.example/2", "salary_min": 45000,
             "salary_max": 50000, "salary_is_predicted": "0", "location": {"area": ["France", "Paris"]}},
        ]})  # fmt: skip

    query = _query(user)
    query.keywords, query.countries = ["data"], ["FR"]
    predicted, real = list(AdzunaConnector(settings).fetch(query, _http(handler, settings)))
    assert predicted.salary_min is None and predicted.extra["salary_estimate"]["min"] == 38000
    assert (real.salary_min, real.salary_period, real.city) == (45000, "year", "Paris")


def test_adzuna_alternates_countries_in_priority_order(user):
    settings = Settings(adzuna_app_id="a", adzuna_app_key="k")

    def handler(request: httpx.Request) -> httpx.Response:
        country = request.url.path.split("/")[4]  # /v1/api/jobs/{pays}/search/{page}
        return httpx.Response(200, json={"results": [
            {"id": f"{country}-{i}", "title": "Data Analyst", "redirect_url": f"https://adzuna.example/{country}/{i}"}
            for i in range(3)
        ]})  # fmt: skip

    query = _query(user)
    query.keywords, query.countries = ["data"], ["FR", "BE", "LU", "CH"]
    jobs = list(AdzunaConnector(settings).fetch(query, _http(handler, settings)))
    # LU n'est pas couvert par Adzuna ; la France, prioritaire, n'attend pas la fin des autres pays.
    assert [j.country for j in jobs[:3]] == ["FR", "BE", "CH"]
    assert len(jobs) == 9


def test_adzuna_reaches_every_keyword_before_exhausting_the_first(user):
    settings = Settings(adzuna_app_id="a", adzuna_app_key="k")
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        what, page = request.url.params["what"], request.url.path.rsplit("/", 1)[1]
        calls.append(what)
        return httpx.Response(200, json={"results": [
            {"id": f"{what}-{page}-{i}", "title": what, "redirect_url": f"https://adzuna.example/{what}/{page}/{i}"}
            for i in range(50)
        ]})  # fmt: skip

    query = _query(user)
    query.keywords, query.countries = ["Power BI", "SQL", "stage informatique"], ["FR"]
    jobs = AdzunaConnector(settings).fetch(query, _http(handler, settings))
    first = [next(jobs) for _ in range(3)]
    # Le dernier mot-clé est interrogé dès le premier tour, pas après 3 pages du premier.
    assert [j.title for j in first] == ["Power BI", "SQL", "stage informatique"]
    assert calls == ["Power BI", "SQL", "stage informatique"]


def test_forem_maps_open_data_records(user):
    def handler(request: httpx.Request) -> httpx.Response:
        assert 'search(titreoffre, "Power BI")' in request.url.params["where"]
        return httpx.Response(200, json={"results": [{
            "numerooffreforem": "2112231", "titreoffre": "Analyste BI (H/F/X)", "lieuxtravaillocalite": ["NAMUR"],
            "typecontrat": "Durée indéterminée", "nomemployeur": "SPW", "langues": ["Français"],
            "url": "https://www.leforem.be/recherche-offres/offre-detail/2112231", "datedebutdiffusion": "2026-10-13",
        }]})  # fmt: skip

    query = _query(user)
    query.keywords = ["Power BI"]
    job = next(ForemConnector(Settings()).fetch(query, _http(handler)))
    assert (job.country, job.city, job.contract_raw) == ("BE", "Namur", "Durée indéterminée")
    assert job.description is None and job.extra["description_unavailable"] is True


def test_greenhouse_filters_irrelevant_titles_and_survives_a_failing_board(user):
    def handler(request: httpx.Request) -> httpx.Response:
        if "/broken/" in request.url.path:
            return httpx.Response(404, json={})
        return httpx.Response(200, json={"jobs": [
            {"id": 1, "title": "Business Analyst IT", "absolute_url": "https://boards.example/1",
             "location": {"name": "Paris, France"}, "content": "&lt;p&gt;CDI&lt;/p&gt;", "company_name": "Acme"},
            {"id": 2, "title": "Account Executive", "absolute_url": "https://boards.example/2",
             "location": {"name": "Paris, France"}},
        ]})  # fmt: skip

    connector = GreenhouseConnector(Settings())
    jobs = list(connector.fetch(_query(user, greenhouse=["acme", "broken"]), _http(handler)))
    assert [j.title for j in jobs] == ["Business Analyst IT"]
    assert jobs[0].external_id == "acme:1" and connector.failed_boards == ["broken"]
    with pytest.raises(ConnectorError):
        list(connector.fetch(_query(user, greenhouse=["broken"]), _http(handler)))


def test_lever_and_smartrecruiters_mapping(user):
    def lever(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{
            "id": "abc", "text": "Data Analyst", "hostedUrl": "https://jobs.lever.co/acme/abc", "country": "BE",
            "categories": {"location": "Bruxelles", "commitment": "Permanent"}, "workplaceType": "hybrid",
            "createdAt": 1794814241000, "descriptionPlain": "ignored", "description": "<p>Mission BI</p>",
            "salaryRange": {"min": 3500, "max": 4200, "currency": "EUR", "interval": "per-month-salary"},
        }])  # fmt: skip

    job = next(LeverConnector(Settings()).fetch(_query(user, lever=["acme"]), _http(lever)))
    assert (job.country, job.work_mode, job.salary_period, job.salary_min) == ("BE", "hybrid", "month", 3500)

    def smart(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/postings"):
            if request.url.params["country"] != "fr":
                return httpx.Response(200, json={"content": [], "totalFound": 0})
            return httpx.Response(
                200, json={"totalFound": 1, "content": [{"id": "77", "name": "Consultant AMOA"}]}
            )
        return httpx.Response(200, json={
            "id": "77", "name": "Consultant AMOA", "postingUrl": "https://jobs.smartrecruiters.com/Acme/77",
            "company": {"name": "Acme"}, "location": {"city": "Lyon", "country": "fr", "hybrid": True},
            "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
            "jobAd": {"sections": {"jobDescription": {"title": "Missions", "text": "<p>Recette</p>"}}},
        })  # fmt: skip

    job = next(
        SmartRecruitersConnector(Settings()).fetch(_query(user, smartrecruiters=["Acme"]), _http(smart))
    )
    assert (job.country, job.city, job.work_mode) == ("FR", "Lyon", "hybrid")
    assert "Recette" in job.description


def test_http_client_retries_transient_errors_then_fails_cleanly():
    attempts = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(503) if attempts["n"] < 3 else httpx.Response(200, json={"ok": True})

    assert _http(flaky).get_json("https://api.example/x") == {"ok": True}
    assert attempts["n"] == 3
    with pytest.raises(ConnectorError):
        _http(lambda request: httpx.Response(500)).get_json("https://api.example/x")
    # Une erreur 4xx n'est pas réessayée et ne divulgue pas l'URL complète (qui peut contenir une clé).
    with pytest.raises(ConnectorError, match="HTTP 401 sur api.example"):
        _http(lambda request: httpx.Response(401)).get_json("https://api.example/x?app_key=secret")


# --------------------------------------------------------------------------- ingestion


def _raw(**overrides) -> RawJob:
    values = {
        "source": "greenhouse", "external_id": "acme:1", "title": "Data Analyst (H/F)",
        "url": "https://boards.example/1", "company": "Acme SAS", "city": "Paris, France",
        "description": "<p>CDI. De 2 à 4 ans d'expérience. Anglais courant exigé. Power BI et SQL.</p>",
        "salary_raw": "45k€ - 50k€ par an",
    }  # fmt: skip
    return RawJob(**{**values, **overrides})


def _ingest(db, raw, countries=("FR", "BE", "LU", "CH"), strict=True):
    outcome = collector.ingest(db, raw, countries=set(countries), strict_country=strict, now=utcnow())
    db.commit()
    return outcome


def test_ingest_normalizes_without_inventing(db):
    job = _ingest(db, _raw()).job
    assert (job.country, job.city, job.contract_type) == ("FR", "Paris", "cdi")
    assert job.extra["contract_inferred"] is True
    assert (job.experience_min_years, job.experience_max_years) == (2, 4)
    assert (job.salary_annual_eur_min, job.salary_annual_eur_max) == (45000, 50000)
    assert {"Power BI", "SQL"} <= set(job.skills)
    assert job.languages[0]["language"] == "en" and job.languages[0]["level"] == "C1"
    assert job.work_mode is None and job.published_at is None  # absents de la source : laissés vides


def test_ingest_filters_out_of_scope_and_unknown_countries(db):
    assert _ingest(db, _raw(city="New York, USA")).status == "filtered"
    assert _ingest(db, _raw(city="Remote", external_id="acme:2")).status == "filtered"
    assert _ingest(db, _raw(city="Remote", external_id="acme:3"), strict=False).status == "created"
    assert _ingest(db, _raw(url="javascript:alert(1)", external_id="acme:4")).status == "invalid"


def test_ingest_is_idempotent_and_detects_changes(db):
    assert _ingest(db, _raw()).status == "created"
    assert _ingest(db, _raw()).status == "unchanged"
    assert _ingest(db, _raw(salary_raw="50k€ - 55k€ par an")).status == "updated"
    assert db.query(Job).count() == 1


def test_same_offer_from_another_source_is_linked_as_duplicate(db):
    original = _ingest(db, _raw()).job
    duplicate = _ingest(
        db, _raw(source="lever", external_id="acme:x", title="Data Analyst H/F", company="ACME")
    ).job
    assert duplicate.duplicate_of_id == original.id


def test_run_connector_records_history_and_expires_missing_offers(db, user):
    stale = _ingest(db, _raw(external_id="acme:old", title="Analyste fonctionnel")).job
    stale.last_seen_at = utcnow() - timedelta(days=5)
    run = TaskRun(kind="pipeline", trigger="manual", user_id=user.id)
    db.add(run)
    db.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"jobs": [{"id": 1, "title": "Data Analyst", "absolute_url": "https://b.example/1",
                                                   "location": {"name": "Lyon, France"}}]})  # fmt: skip

    connector = build_connectors(Settings())["greenhouse"]
    record = collector.run_connector(db, connector, _query(user, greenhouse=["acme"]), run, Settings(),
                                     transport=httpx.MockTransport(handler))  # fmt: skip
    assert (record.status, record.fetched, record.created) == ("success", 1, 1)
    db.refresh(stale)
    assert stale.status == "expired"

    failing = collector.run_connector(db, connector, _query(user, greenhouse=["acme"]), run, Settings(),
                                      transport=httpx.MockTransport(lambda r: httpx.Response(500)))  # fmt: skip
    assert failing.status == "error" and db.query(SourceRun).count() == 2
    # Un connecteur sans configuration est ignoré avec une explication, jamais simulé.
    skipped = collector.run_connector(
        db, build_connectors(Settings())["france_travail"], _query(user), run, Settings()
    )
    assert skipped.status == "skipped" and "FRANCE_TRAVAIL_CLIENT_ID" in skipped.message


def test_relevance_prefilter_keeps_target_roles_and_drops_generic_titles(user):
    query = collector.build_query(user.criteria)
    relevant = ["Data Analyst", "Consultant SI", "Business Analyst IT", "Chef de projet IT", "Développeur Power Apps",
                "Ingénieur IoT", "PMO junior", "Analyste fonctionnelle", "Software Engineer"]  # fmt: skip
    irrelevant = [
        "Account Executive",
        "Consultant SAP Finance",
        "Ingénieur commercial",
        "Comptable",
        "Juriste",
    ]
    assert [t for t in relevant if not query.is_relevant(t)] == []
    assert [t for t in irrelevant if query.is_relevant(t)] == []


def test_source_seniority_overrides_junior_wording_in_text(db):
    raw = _raw(
        experience_raw="Mid-Senior Level",
        description="<p>CDI. Une première expérience en pilotage est attendue.</p>",
    )
    job = _ingest(db, raw).job
    assert job.experience_min_years is None and job.experience_raw == "Mid-Senior Level"
