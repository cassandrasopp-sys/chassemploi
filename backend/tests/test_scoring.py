from __future__ import annotations

from app.services import scoring
from tests.conftest import make_job


def _score(db, user, **job_fields):
    job = make_job(db, **job_fields)
    return scoring.score_job(job, user.profile, user.criteria)


def test_matching_offer_is_eligible_with_high_score(db, user):
    result = _score(db, user)
    assert result.eligible and result.exclusion_reasons == []
    assert result.score >= 80
    assert set(result.breakdown["matched_skills"]) == {"Power Apps", "Power BI", "Power Platform"}
    assert sum(d["weight"] for d in result.breakdown["dimensions"].values()) == 100


def test_contract_constraint_is_applied_before_scoring(db, user):
    # CDD accepté en France, mais pas en Belgique (CDI uniquement hors France).
    assert _score(db, user, contract_type="cdd", country="FR").eligible
    belgium = _score(db, user, contract_type="cdd", country="BE", external_id="be-1")
    assert not belgium.eligible and belgium.score == 0
    assert "CDD" in belgium.exclusion_reasons[0]


def test_internship_and_unknown_country_are_excluded(db, user):
    assert not _score(db, user, contract_type="internship").eligible
    assert not _score(db, user, country="US", external_id="us-1").eligible


def test_unknown_contract_is_flagged_not_excluded(db, user):
    result = _score(db, user, contract_type=None)
    assert result.eligible
    assert any("non précisé" in d for d in result.breakdown["dimensions"]["contract_location"]["details"])


def test_cybersecurity_only_roles_are_excluded(db, user):
    result = _score(db, user, title="Ingénieur cybersécurité SOC")
    assert not result.eligible and "Métier exclu" in result.exclusion_reasons[0]


def test_explicit_experience_above_ceiling_excludes_but_vague_wording_does_not(db, user):
    assert not _score(db, user, experience_min_years=8).eligible
    vague = _score(
        db, user, experience_min_years=None, experience_raw="expérience significative", external_id="v"
    )
    assert vague.eligible
    assert vague.breakdown["dimensions"]["experience"]["score"] == 70


def test_mandatory_unknown_language_and_c1_english_lower_the_score(db, user):
    dutch = _score(db, user, languages=[{"language": "nl", "level": None, "required": True}])
    assert dutch.breakdown["dimensions"]["languages"]["score"] == 15
    assert any("néerlandais" in risk for risk in dutch.breakdown["risks"])
    c1 = _score(db, user, languages=[{"language": "en", "level": "C1", "required": True}], external_id="c1")
    b2 = _score(db, user, languages=[{"language": "en", "level": "B2", "required": True}], external_id="b2")
    assert (
        c1.breakdown["dimensions"]["languages"]["score"]
        < b2.breakdown["dimensions"]["languages"]["score"]
        == 100
    )


def test_salary_threshold_exception_is_reported_for_france(db, user):
    below = _score(db, user, salary_annual_eur_min=32000, salary_annual_eur_max=34000)
    assert below.eligible  # une exception salariale est signalée, pas éliminatoire
    assert any("Exception salariale" in risk for risk in below.breakdown["risks"])
    above = _score(db, user, salary_annual_eur_min=41000, external_id="s2")
    assert above.breakdown["dimensions"]["salary"]["score"] == 100
    unknown = _score(db, user, external_id="s3")
    assert unknown.breakdown["dimensions"]["salary"]["score"] == 50


def test_weights_are_configurable(db, user):
    job = make_job(db, title="Responsable logistique", skills=["Power BI"])
    balanced = scoring.score_job(job, user.profile, user.criteria).score
    user.criteria.weights = {**user.criteria.weights, "role": 80, "skills": 0}
    role_heavy = scoring.score_job(job, user.profile, user.criteria).score
    assert role_heavy < balanced


def test_score_all_skips_unchanged_offers(db, user):
    make_job(db)
    first = scoring.score_all(db, user.id, user.profile, user.criteria)
    second = scoring.score_all(db, user.id, user.profile, user.criteria)
    assert first["scored"] == 1 and second == {"scored": 0, "skipped": 1, "eligible": 1}
    # Un changement de profil invalide l'empreinte et déclenche le recalcul.
    user.profile.skills = [*user.profile.skills, "SQL"]
    assert scoring.score_all(db, user.id, user.profile, user.criteria)["scored"] == 1


def test_generic_titles_and_single_skill_do_not_inflate_the_score(db, user):
    it_role = _score(
        db, user, title="Chef de projet IT junior", skills=["Gestion de projet", "Agile", "Jira"]
    )
    non_it = _score(
        db, user, title="Chef de projet études CVC", skills=["Gestion de projet"], external_id="cvc"
    )
    assert it_role.breakdown["dimensions"]["role"]["score"] == 100
    # « Chef de projet » seul, sans terme distinctif du métier visé : proximité plafonnée.
    assert non_it.breakdown["dimensions"]["role"]["score"] <= 61
    # Une seule compétence détectée : signal faible, note ramenée vers le neutre.
    assert non_it.breakdown["dimensions"]["skills"]["score"] == 67
    assert non_it.score < it_role.score
