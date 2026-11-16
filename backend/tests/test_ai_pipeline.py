"""IA et pipeline : les appels à Claude sont remplacés par des doublures, la logique serveur est réelle."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.ai import coach, job_analysis, research
from app.ai.client import AIError, AIUnavailable, get_client
from app.ai.schemas import (
    CompanyReputation,
    ContactSearchResult,
    DimensionAssessment,
    FoundContact,
    JobAnalysis,
    SourcedStatement,
)
from app.core.config import get_settings
from app.core.time import utcnow
from app.models import Application, ApplicationEvent, JobMatch, Notification, TaskRun
from app.services import notifications, pipeline, scoring
from tests.conftest import make_job


@pytest.fixture
def ai_enabled(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-ant-test")
    yield
    get_client.cache_clear()


def _analysis(score: int = 80, cyber: bool = False) -> JobAnalysis:
    dim = DimensionAssessment(score=score, justification="Justification.")
    return JobAnalysis(
        skills=dim, experience=dim, role=dim, languages=dim, contract_location=dim,
        salary=DimensionAssessment(score=250, justification="Hors bornes"),
        summary="Bonne adéquation.", matched_skills=["Power BI"], missing_skills=["DAX"], strengths=["Power Platform"],
        risks=[], recommendations=["Mettre en avant l'alternance."], language_requirements="Non précisé",
        seniority="junior", is_cybersecurity_only=cyber,
    )  # fmt: skip


def test_client_is_unavailable_without_key():
    get_client.cache_clear()
    with pytest.raises(AIUnavailable):
        get_client()


def test_analysis_is_stored_with_model_version_and_clamped_scores(db, user, ai_enabled, monkeypatch):
    make_job(db)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    calls = []

    def fake_structured(model, *, system, user, effort=None):
        calls.append(system)
        return _analysis(), "claude-opus-5-5"

    monkeypatch.setattr(job_analysis, "structured", fake_structured)
    stats = job_analysis.analyze_pending(db, user.id, user.profile, user.criteria)
    assert stats["analyzed"] == 1
    match = db.query(JobMatch).one()
    assert match.ai_status == "done" and match.ai_model == "claude-opus-5-5"
    assert match.ai_prompt_version == "job-analysis-v1" and match.ai_analyzed_at is not None
    assert match.ai_result["dimensions"]["salary"]["score"] == 100  # 250 ramené dans les bornes
    assert match.score == match.ai_score == 82
    assert "Power BI" in calls[0]  # le profil est fourni au modèle

    # Offre et profil inchangés : aucune nouvelle analyse (maîtrise des coûts).
    assert job_analysis.analyze_pending(db, user.id, user.profile, user.criteria)["analyzed"] == 0
    assert len(calls) == 1
    # Le profil change : l'empreinte diffère, l'offre est réanalysée.
    user.profile.skills = [*user.profile.skills, "DAX"]
    scoring.score_all(db, user.id, user.profile, user.criteria)
    assert job_analysis.analyze_pending(db, user.id, user.profile, user.criteria)["analyzed"] == 1


def test_analysis_errors_are_recorded_and_ai_can_exclude_cyber_roles(db, user, ai_enabled, monkeypatch):
    make_job(db)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    match = db.query(JobMatch).one()

    def failing(*args, **kwargs):
        raise AIError("Limite de débit atteinte.")

    monkeypatch.setattr(job_analysis, "structured", failing)
    job_analysis.analyze_match(db, match, user.profile, user.criteria)
    assert match.ai_status == "error" and match.ai_score is None and match.score == match.heuristic_score

    monkeypatch.setattr(
        job_analysis, "structured", lambda *a, **k: (_analysis(cyber=True), "claude-opus-5-5")
    )
    job_analysis.analyze_match(db, match, user.profile, user.criteria)
    assert not match.eligible and match.score == 0 and "cybersécurité" in match.exclusion_reasons[-1]


def test_contact_search_drops_unverifiable_sources_and_emails(db, user, monkeypatch):
    job = make_job(db)
    note = "Page carrières : https://acme.example/carrieres. Contact RH : rh@acme.example."
    sources = [{"url": "https://acme.example/carrieres/", "title": "Carrières Acme"}]
    monkeypatch.setattr(research, "research", lambda **kwargs: (note, sources, "claude-opus-5-5"))

    def contact(**overrides) -> FoundContact:
        base = {"kind": "person", "name": "", "role": "", "email": "", "url": "", "confidence": "medium", "note": "",
                "source_url": "https://acme.example/carrieres"}  # fmt: skip
        return FoundContact(**{**base, **overrides})

    extracted = ContactSearchResult(summary="ok", contacts=[
        contact(kind="hr_email", email="rh@acme.example"),
        contact(name="Jean Invente", email="jean.invente@acme.example"),  # adresse absente de la note
        contact(name="Sans Source", source_url="https://inconnu.example/x"),  # source hors résultats
    ])  # fmt: skip
    monkeypatch.setattr(research, "structured", lambda *a, **k: (extracted, "claude-opus-5-5"))

    result = research.find_contacts(job)
    assert [(c["name"], c["email"]) for c in result["contacts"]] == [
        ("", "rh@acme.example"),
        ("Jean Invente", ""),
    ]

    # Aucune source renvoyée par la recherche : aucun contact, sans appel d'extraction.
    monkeypatch.setattr(research, "research", lambda **kwargs: ("Rien trouvé.", [], "claude-opus-5-5"))
    monkeypatch.setattr(research, "structured", lambda *a, **k: pytest.fail("ne doit pas être appelé"))
    assert research.find_contacts(job)["contacts"] == []


def test_company_reputation_keeps_only_sourced_statements(monkeypatch):
    sources = [{"url": "https://presse.example/acme", "title": "Article"}]
    monkeypatch.setattr(research, "research", lambda **kwargs: ("note", sources, "claude-opus-5-5"))
    extracted = CompanyReputation(
        overview="ESN.", caveats=["Peu d'avis."], working_conditions=[],
        statements=[
            SourcedStatement(nature="fait_verifie", statement="Fondée en 2001.", source_url="https://presse.example/acme"),
            SourcedStatement(nature="opinion", statement="Note de 4,8/5.", source_url="https://avis-inventes.example"),
        ],
    )  # fmt: skip
    monkeypatch.setattr(research, "structured", lambda *a, **k: (extracted, "claude-opus-5-5"))
    result = research.company_reputation("Acme", "FR")
    assert [s["statement"] for s in result["statements"]] == ["Fondée en 2001."]


def test_coach_tools_are_read_only_and_scoped_to_the_user(db, user):
    job = make_job(db)
    other = make_job(db, external_id="hidden", title="Stage", contract_type="internship")
    scoring.score_all(db, user.id, user.profile, user.criteria)
    offers = coach.execute_tool(db, user, "search_offers", {"query": "", "country": "fr"})
    assert f'"id": {job.id}' in offers and f'"id": {other.id}' not in offers  # offres inéligibles masquées
    assert "Power BI" in coach.execute_tool(db, user, "get_profile", {})
    assert "introuvable" in coach.execute_tool(db, user, "get_offer", {"offer_id": 99999})
    with pytest.raises(ValueError):
        coach.execute_tool(db, user, "get_offer", {"offer_id": "abc"})
    with pytest.raises(ValueError):
        coach.execute_tool(db, user, "delete_everything", {})
    assert {t["name"] for t in coach.TOOLS} == set(coach._INPUT_MODELS)


# ----------------------------------------------------------------- pipeline


def test_pipeline_without_any_source_reports_partial_and_never_fakes_data(db, user):
    user.criteria.enabled_sources = {"france_travail": True, "greenhouse": True}
    user.criteria.ats_boards = {}  # aucune entreprise suivie : aucun appel réseau
    db.commit()
    run = pipeline.start_run(db, user.id, "manual")
    pipeline.run_pipeline(run.id)
    db.expire_all()
    run = db.get(TaskRun, run.id)
    assert run.status == "partial" and "Aucune source exécutable" in run.error
    assert run.stats["new_jobs"] == 0 and run.stats["ai"] == {
        "analyzed": 0,
        "errors": 0,
        "skipped_not_configured": 1,
    }
    assert {s.status for s in run.source_runs} == {"skipped"}
    assert db.query(JobMatch).count() == 0


def test_stale_runs_are_marked_interrupted(db, user):
    run = pipeline.start_run(db, user.id, "scheduled")
    assert pipeline.is_running(db, user.id).id == run.id
    run.heartbeat_at = utcnow() - timedelta(hours=1)
    db.commit()
    assert pipeline.is_running(db, user.id) is None
    db.refresh(run)
    assert run.status == "interrupted"


def test_alerts_fire_once_per_matching_offer(db, user):
    make_job(db)
    scoring.score_all(db, user.id, user.profile, user.criteria)
    assert notifications.alert_new_matches(db, user, user.criteria) == 1
    assert notifications.alert_new_matches(db, user, user.criteria) == 0
    notification = db.query(Notification).one()
    assert notification.kind == "match" and notification.link.startswith("/offres/")


def test_followup_reminders_are_sent_once(db, user):
    application = Application(user_id=user.id, title="PMO", status="sent")
    application.events.append(
        ApplicationEvent(kind="followup", label="Relancer", scheduled_for=utcnow() + timedelta(hours=2))
    )
    application.events.append(
        ApplicationEvent(kind="interview", label="Plus tard", scheduled_for=utcnow() + timedelta(days=9))
    )
    db.add(application)
    db.commit()
    assert notifications.remind_followups(db) == 1
    assert notifications.remind_followups(db) == 0
