"""Tests de bout en bout de l'API : sécurité, cloisonnement, parcours métier."""

from __future__ import annotations

import io

from docx import Document
from fastapi.testclient import TestClient

from app.main import app
from app.models import Application, Job, User
from app.services import scoring
from tests.conftest import CSRF, PASSWORD, make_job, register


def _scored_job(db, user, **fields) -> Job:
    job = make_job(db, **fields)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    return job


# ----------------------------------------------------------------- sécurité


def test_registration_seeds_profile_and_sets_httponly_cookie(anonymous):
    response = anonymous.post(
        "/api/auth/register", json={"email": "a@example.org", "password": PASSWORD, "full_name": "A B"}
    )
    assert response.status_code == 201
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "password" not in response.text
    profile = anonymous.get("/api/profile").json()
    assert "Power BI" in profile["skills"] and profile["certifications"] == []
    criteria = anonymous.get("/api/criteria").json()
    assert [c["code"] for c in criteria["countries"]][:3] == ["FR", "BE", "LU"]
    assert sum(criteria["weights"].values()) == 100


def test_auth_is_required_and_login_errors_do_not_leak_accounts(anonymous):
    assert anonymous.get("/api/jobs").status_code == 401
    register(anonymous)
    anonymous.post("/api/auth/logout")
    assert anonymous.get("/api/auth/me").status_code == 401
    wrong = anonymous.post("/api/auth/login", json={"email": "candidate@example.org", "password": "x" * 12})
    unknown = anonymous.post("/api/auth/login", json={"email": "nobody@example.org", "password": "x" * 12})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    ok = anonymous.post("/api/auth/login", json={"email": "candidate@example.org", "password": PASSWORD})
    assert ok.status_code == 200 and anonymous.get("/api/auth/me").json()["ai_configured"] is False


def test_mutations_require_csrf_header_and_weak_passwords_are_rejected():
    with TestClient(app) as bare:
        response = bare.post("/api/auth/login", json={"email": "a@example.org", "password": "whatever-123"})
        assert response.status_code == 403
    with TestClient(app, headers=CSRF) as client:
        weak = client.post(
            "/api/auth/register", json={"email": "a@example.org", "password": "court", "full_name": "A"}
        )
        assert weak.status_code == 422


def test_login_is_rate_limited(anonymous):
    codes = [
        anonymous.post("/api/auth/login", json={"email": "x@example.org", "password": "y" * 12}).status_code
        for _ in range(12)
    ]
    assert codes[:10] == [401] * 10 and codes[-1] == 429


def test_password_change_invalidates_other_sessions(client):
    with TestClient(app, headers=CSRF) as other:
        other.post("/api/auth/login", json={"email": "candidate@example.org", "password": PASSWORD})
        assert other.get("/api/auth/me").status_code == 200
        changed = client.post(
            "/api/auth/password",
            json={"current_password": PASSWORD, "new_password": "nouveau-mot-de-passe-9"},
        )
        assert changed.status_code == 204
        assert client.get("/api/auth/me").status_code == 200
        assert other.get("/api/auth/me").status_code == 401


def test_users_cannot_access_each_other_resources(client, db, user):
    job = _scored_job(db, user)
    app_id = client.post("/api/applications", json={"job_id": job.id}).json()["id"]
    with TestClient(app, headers=CSRF) as intruder:
        register(intruder, "intruder@example.org")
        assert intruder.get(f"/api/applications/{app_id}").status_code == 404
        assert intruder.patch(f"/api/applications/{app_id}", json={"notes": "x"}).status_code == 404
        assert intruder.delete(f"/api/applications/{app_id}").status_code == 404
        assert intruder.get("/api/applications").json()["items"] == []


# ----------------------------------------------------------------- profil & critères


def test_profile_and_criteria_updates_are_validated(client):
    profile = client.get("/api/profile").json()
    profile.pop("updated_at")
    profile["skills"] = ["SQL", "SQL", "  Python "]
    assert client.put("/api/profile", json=profile).json()["skills"] == ["SQL", "Python"]

    criteria = client.get("/api/criteria").json()
    criteria.pop("updated_at")
    criteria["weights"] = {key: 0 for key in criteria["weights"]}
    assert client.put("/api/criteria", json=criteria).status_code == 422
    criteria["weights"]["skills"] = 50
    criteria["experience_min_years"], criteria["experience_max_years"] = 6, 5
    assert client.put("/api/criteria", json=criteria).status_code == 422


# ----------------------------------------------------------------- offres


def test_job_listing_filters_and_empty_state(client, db, user):
    empty = client.get("/api/jobs").json()
    assert empty == {"items": [], "total": 0, "page": 1, "page_size": 20}

    _scored_job(db, user)
    make_job(db, external_id="be", title="Stage data", contract_type="internship", country="BE", city="Namur")
    make_job(
        db, external_id="lu", title="Business Analyst IT", country="LU", city="Luxembourg", skills=["Agile"]
    )
    scoring.score_all(db, user.id, user.profile, user.criteria)

    eligible = client.get("/api/jobs").json()
    assert (
        eligible["total"] == 2
        and eligible["items"][0]["match"]["score"] >= eligible["items"][1]["match"]["score"]
    )
    excluded = client.get("/api/jobs", params={"eligibility": "excluded"}).json()
    assert excluded["total"] == 1 and "Stage" in excluded["items"][0]["match"]["exclusion_reasons"][0]
    assert client.get("/api/jobs", params={"country": "LU"}).json()["total"] == 1
    assert client.get("/api/jobs", params={"q": "power"}).json()["total"] == 1
    assert client.get("/api/jobs", params={"min_score": 101}).status_code == 422
    facets = client.get("/api/jobs/facets").json()
    assert {f["value"] for f in facets["countries"]} == {"FR", "BE", "LU"}


def test_job_detail_favorites_and_manual_add(client, db, user):
    job = _scored_job(db, user)
    detail = client.get(f"/api/jobs/{job.id}").json()
    assert detail["match"]["score_source"] == "heuristic" and detail["match"]["ai_result"] is None
    assert set(detail["match"]["breakdown"]["dimensions"]) == set(scoring.DIMENSION_LABELS)
    assert client.post(f"/api/jobs/{job.id}/favorite", json={"value": True}).json() == {"is_favorite": True}
    assert client.get("/api/jobs", params={"favorites": True}).json()["total"] == 1
    assert client.get("/api/jobs/9999").status_code == 404

    manual = client.post(
        "/api/jobs/manual",
        json={"url": "https://www.linkedin.com/jobs/view/123", "title": "PMO junior", "company": "Globex",
              "country": "FR", "contract": "CDI", "salary": "42 000 € brut annuel"},
    )  # fmt: skip
    assert manual.status_code == 201
    body = manual.json()
    assert (
        body["source"] == "manual" and body["salary"]["annual_eur_min"] == 42000 and body["match"]["eligible"]
    )


def test_ai_features_return_explicit_503_without_api_key(client, db, user):
    job = _scored_job(db, user)
    analyze = client.post(f"/api/jobs/{job.id}/analyze")
    assert analyze.status_code == 503 and "ANTHROPIC_API_KEY" in analyze.json()["detail"]
    assert client.post("/api/recruiters/search", json={"job_id": job.id}).status_code == 503
    assert client.post("/api/market/company-reputation", json={"company": "Acme"}).status_code == 503
    conversation = client.post("/api/coach/conversations", json={}).json()
    message = client.post(f"/api/coach/conversations/{conversation['id']}/messages", json={"text": "Bonjour"})
    assert message.status_code == 503
    # L'offre reste notée par la méthode heuristique : rien n'est présenté comme une analyse IA.
    assert client.get(f"/api/jobs/{job.id}").json()["match"]["ai_status"] == "none"


def test_dashboard_reflects_real_data_only(client, db, user):
    empty = client.get("/api/dashboard").json()
    assert empty["totals"]["collected"] == 0 and empty["totals"]["response_rate"] is None
    assert empty["by_country"] == [] and empty["top_matches"] == [] and empty["salaries"] == []

    job = _scored_job(db, user, salary_annual_eur_min=42000, salary_annual_eur_max=46000)
    client.post(f"/api/jobs/{job.id}/favorite", json={"value": True})
    data = client.get("/api/dashboard").json()
    assert data["totals"]["collected"] == data["totals"]["eligible"] == data["totals"]["favorites"] == 1
    assert data["by_country"] == [{"label": "FR", "count": 1}]
    assert data["salaries"] == [{"country": "FR", "count": 1, "min": 42000, "avg": 42000, "max": 46000}]
    assert data["by_role"][0]["label"] == "Consultante Power Platform"


def test_sources_endpoint_reports_real_availability(client):
    data = client.get("/api/sources").json()
    by_key = {c["key"]: c for c in data["connectors"]}
    assert by_key["france_travail"]["available"] is False
    assert "FRANCE_TRAVAIL_CLIENT_ID" in by_key["france_travail"]["availability_reason"]
    assert by_key["forem"]["available"] is True
    assert by_key["greenhouse"]["available"] is True and "datadog" in by_key["greenhouse"]["boards"]
    assert by_key["recruitee"]["available"] is False  # aucune entreprise suivie
    assert {s["key"] for s in data["unavailable"]} >= {"linkedin", "indeed", "apec"}


# ----------------------------------------------------------------- candidatures


def test_application_cannot_be_marked_sent_without_explicit_confirmation(client, db, user):
    job = _scored_job(db, user)
    created = client.post(f"/api/applications/from-job/{job.id}").json()
    assert created["status"] == "preparing" and created["sent_at"] is None
    # Même offre : pas de doublon.
    assert client.post(f"/api/applications/from-job/{job.id}").json()["id"] == created["id"]
    assert client.post("/api/applications", json={"title": "X", "status": "sent"}).status_code == 422

    refused = client.patch(f"/api/applications/{created['id']}", json={"status": "sent"})
    assert refused.status_code == 409
    assert db.get(Application, created["id"]).sent_at is None

    sent = client.patch(
        f"/api/applications/{created['id']}", json={"status": "sent", "confirm_sent": True}
    ).json()
    # Envoi déclaré par l'utilisatrice — jamais présenté comme un accusé de réception technique.
    assert sent["sent_confirmation"] == "user_declared" and sent["confirmation_ref"] is None
    assert [e["kind"] for e in sent["events"]].count("status") == 2
    assert client.get("/api/dashboard").json()["totals"]["applications_sent"] == 1


def test_application_events_calendar_and_package(client, db, user):
    job = _scored_job(db, user)
    app_id = client.post(f"/api/applications/from-job/{job.id}").json()["id"]
    event = client.post(
        f"/api/applications/{app_id}/events",
        json={"kind": "interview", "label": "Entretien RH", "scheduled_for": "2026-12-01T09:00:00Z"},
    )
    assert event.status_code == 201
    client.patch(
        f"/api/applications/{app_id}",
        json={"next_followup_at": "2026-12-08T09:00:00Z", "notes": "À relancer"},
    )
    calendar = client.get("/api/applications/calendar").json()
    assert {item["kind"] for item in calendar} == {"interview", "followup"}

    package = client.get(f"/api/applications/{app_id}/package").json()
    assert package["ready"] is False and package["official_url"] == job.url
    assert package["modes"]["api"]["available"] is False
    assert {f["label"] for f in package["profile_fields"]} >= {"Prénom", "Email"}
    stats = client.get("/api/applications/stats/summary").json()
    assert stats["total"] == 1 and stats["response_rate"] is None


# ----------------------------------------------------------------- CV Studio


def _docx_bytes() -> bytes:
    document = Document()
    for line in ["Camille Test", "camille@example.org — 06 12 34 56 78", "Expérience professionnelle",
                 "Alternante, SNCF Voyageurs, 2023 - 2026", "Développement d'applications Power Apps et Power BI",
                 "Formation", "ISEN Méditerranée, 2021 - 2026", "Compétences", "Power BI, SQL", "Langues",
                 "Français, anglais B2"]:  # fmt: skip
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_cv_upload_validation_ats_check_and_export(client, db, user):
    fake = client.post(
        "/api/cv/documents", files={"file": ("cv.pdf", b"<html>pas un pdf</html>", "application/pdf")}
    )
    assert fake.status_code == 422
    too_big = client.post(
        "/api/cv/documents", files={"file": ("cv.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024 + 10))}
    )
    assert too_big.status_code == 413

    uploaded = client.post("/api/cv/documents", files={"file": ("../../mon cv.docx", _docx_bytes())})
    assert uploaded.status_code == 201
    document = uploaded.json()
    assert document["is_primary"] and "SNCF Voyageurs" in document["text"]
    checks = {c["label"]: c["ok"] for c in document["ats"]["checks"]}
    assert checks["Adresse email"] and checks["Rubrique « Formation »"] and checks["Dates repérables"]
    assert client.post(f"/api/cv/documents/{document['id']}/analyze").status_code == 503

    job = _scored_job(db, user)
    with_job = client.get(f"/api/cv/documents/{document['id']}", params={"job_id": job.id}).json()
    assert with_job["ats"]["keywords"]["present"] == ["Power Apps", "Power BI"]
    assert with_job["ats"]["keywords"]["absent"] == ["Power Platform"]

    version = client.post("/api/cv/versions", json={"title": "CV profil"}).json()
    assert version["content"]["skills"] == user.profile.skills and version["origin"] == "profile"
    for fmt, signature in (("pdf", b"%PDF-"), ("docx", b"PK\x03\x04")):
        export = client.get(f"/api/cv/versions/{version['id']}/export", params={"format": fmt})
        assert export.status_code == 200 and export.content.startswith(signature)
    for template in ("classique", "compact"):
        client.patch(f"/api/cv/versions/{version['id']}", json={"template": template})
        assert client.get(f"/api/cv/versions/{version['id']}/export").content.startswith(b"%PDF-")

    letter = client.post(
        "/api/cv/letters", json={"title": "Lettre", "content": "Madame, Monsieur,\n\nBonjour."}
    ).json()
    assert client.get(f"/api/cv/letters/{letter['id']}/export", params={"format": "docx"}).content.startswith(
        b"PK"
    )
    assert (
        client.post("/api/cv/letters", json={"title": "IA", "generate": True, "job_id": job.id}).status_code
        == 503
    )


# ----------------------------------------------------------------- recruteurs & RGPD


def test_recruiter_extraction_only_reports_what_the_posting_contains(client, db, user):
    job = _scored_job(
        db, user, description="Envoyez votre CV à recrutement@acme.example. Power BI.",
        url="https://carrieres.acme.example/offres/42", extra={"contact": {"name": "Mme Martin", "email": None}},
    )  # fmt: skip
    contacts = client.post("/api/recruiters/extract", json={"job_id": job.id}).json()
    emails = [c["email"] for c in contacts if c["email"]]
    assert emails == ["recrutement@acme.example"]
    assert all(c["source_label"] for c in contacts)
    kinds = {c["kind"] for c in contacts}
    assert {"person", "hr_email", "careers_page", "linkedin_search"} <= kinds
    # Idempotent : un second appel ne duplique rien.
    assert len(client.post("/api/recruiters/extract", json={"job_id": job.id}).json()) == len(contacts)


def test_gdpr_export_and_account_deletion(client, db, user):
    job = _scored_job(db, user)
    client.post(f"/api/applications/from-job/{job.id}")
    client.post("/api/cv/documents", files={"file": ("cv.docx", _docx_bytes())})
    export = client.get("/api/account/export").json()
    assert export["account"]["email"] == "candidate@example.org"
    assert len(export["applications"]) == 1 and len(export["cv_documents"]) == 1
    assert "password_hash" not in str(export) and "storage_key" not in str(export)

    wrong = client.request(
        "DELETE", "/api/account", json={"email": "candidate@example.org", "password": "x" * 12}
    )
    assert wrong.status_code == 400
    deleted = client.request(
        "DELETE", "/api/account", json={"email": "candidate@example.org", "password": PASSWORD}
    )
    assert deleted.status_code == 204
    db.expire_all()
    assert db.query(User).count() == 0 and db.query(Application).count() == 0
    assert db.query(Job).count() == 1  # les offres publiques ne sont pas des données personnelles
    assert client.get("/api/auth/me").status_code == 401
