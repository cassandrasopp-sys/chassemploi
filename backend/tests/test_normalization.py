from __future__ import annotations

import pytest

from app.services import normalization as norm


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CDI", "cdi"),
        ("Contrat à durée indéterminée", "cdi"),
        ("permanent Full-time", "cdi"),
        ("Durée déterminée", "cdd"),
        ("Fixed-term contract", "cdd"),
        ("Stage de fin d'études", "internship"),
        ("Contrat d'alternance", "apprenticeship"),
        ("Mission d'intérim", "interim"),
        ("Freelance", "freelance"),
        ("Temps plein", None),
        (None, None),
    ],
)
def test_normalize_contract(raw, expected):
    assert norm.normalize_contract(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("fr", "FR"),
        ("Paris, France", "FR"),
        ("Bruxelles - Belgique", "BE"),
        ("Luxembourg", "LU"),
        ("Mars", None),
    ],
)
def test_normalize_country(raw, expected):
    assert norm.normalize_country(raw) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Vous justifiez de 2 à 5 ans d'expérience en BI.", (2, 5)),
        ("Minimum 3 ans d'expérience sur un poste similaire.", (3, None)),
        ("At least 4 years of experience.", (4, None)),
        ("5+ years of professional experience required", (5, None)),
        ("Débutant accepté, jeune diplômé bienvenu.", (0, 2)),
        # Formulation vague : aucune valeur n'est inventée.
        ("Une première expérience réussie serait un plus.", (0, 2)),
        ("Vous aimez le travail en équipe.", (None, None)),
    ],
)
def test_extract_experience(text, expected):
    low, high, _ = norm.extract_experience(text)
    assert (low, high) == expected


def test_extract_languages_levels_and_optional():
    text = (
        "Français courant indispensable.\n"
        "Anglais professionnel requis pour échanger avec les équipes.\n"
        "Le néerlandais est un atout."
    )
    found = {item["language"]: item for item in norm.extract_languages(text)}
    assert found["fr"]["level"] == "C1" and found["fr"]["required"] is True
    assert found["en"]["level"] == "B2" and found["en"]["required"] is True
    assert found["nl"]["required"] is False


def test_extract_languages_explicit_cefr():
    found = norm.extract_languages("Niveau d'anglais C1 exigé.")
    assert found == [
        {"language": "en", "level": "C1", "required": True, "evidence": "Niveau d'anglais C1 exigé."}
    ]


def test_detect_text_language():
    french = "Nous recherchons pour notre client une personne motivée. Vous aurez pour mission de " * 4
    english = (
        "We are looking for a motivated person. You will be in charge of the reporting and the data " * 4
    )
    assert (
        norm.detect_text_language(french + "dans les équipes avec une vision sur le projet et votre rôle")
        == "fr"
    )
    assert norm.detect_text_language(english) == "en"
    assert norm.detect_text_language("Court.") is None


@pytest.mark.parametrize(
    ("raw", "low", "high", "period", "factor"),
    [
        ("Annuel de 40000.0 Euros à 45000.0 Euros sur 12.0 mois", 40000, 45000, "year", 1.0),
        ("Mensuel de 2500.0 Euros sur 13.0 mois", 2500, None, "month", 13.0),
        ("Horaire de 15,50 Euros", 15.5, None, "hour", 1607.0),
        ("45k€ - 55k€ par an", 45000, 55000, "year", 1.0),
        ("40 000 € brut annuel", 40000, None, "year", 1.0),
    ],
)
def test_parse_salary(raw, low, high, period, factor):
    parsed = norm.parse_salary(raw)
    assert parsed is not None
    assert (parsed["min"], parsed["max"], parsed["period"], parsed["annual_factor"]) == (
        low,
        high,
        period,
        factor,
    )


@pytest.mark.parametrize(
    "raw", ["Selon profil", "Salaire attractif + primes", "", "3 Euros", "CA de 900000000 euros"]
)
def test_parse_salary_rejects_non_salaries(raw):
    assert norm.parse_salary(raw) is None


def test_html_to_text_handles_double_escaped_html():
    text = norm.html_to_text(
        "&lt;h2&gt;Missions&lt;/h2&gt;&lt;ul&gt;&lt;li&gt;Power&amp;nbsp;BI&lt;/li&gt;&lt;/ul&gt;"
    )
    assert "Missions" in text and "• Power BI" in text and "<" not in text


def test_fingerprint_ignores_gender_markers_and_legal_forms():
    a = norm.fingerprint("Data Analyst (H/F)", "Acme SAS", "Paris (75)")
    b = norm.fingerprint("Data Analyst H/F", "ACME", "Paris")
    assert a == b
    assert a != norm.fingerprint("Data Analyst", "Acme", "Lyon")


def test_extract_skills_and_canonical_names():
    skills = norm.extract_skills("Développement PowerApps, rapports Power BI, requêtes SQL et méthode Scrum.")
    assert {"Power Apps", "Power BI", "SQL", "Agile"} <= set(skills)
    assert "Java" not in norm.extract_skills("Maîtrise de JavaScript")
    # « si » (conjonction) ne doit pas être pris pour la compétence « SI ».
    assert "Développement SI" not in norm.extract_skills("Postulez si vous aimez les défis.")
    assert norm.canonical_skill("Microsoft Power Apps") == "Power Apps"


def test_experience_minimum_wording_variants_take_precedence_over_junior_hints():
    text = "Expérience opérationnelle d'au minima 7 ans, ainsi que d'une première expérience en gestion de projet."
    assert norm.extract_experience(text)[:2] == (7, None)
    assert norm.extract_experience("A minima 3 ans sur un poste similaire.")[:2] == (3, None)
