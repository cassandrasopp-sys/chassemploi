"""CV au style LaTeX, rubrique Projets et usages de CV par pays."""

from __future__ import annotations

import io

from pypdf import PdfReader

from app.models import CVDocument
from app.services import cv_conventions, cv_export

from .conftest import make_job

CONTENT = {
    "full_name": "Camille Test",
    "headline": "Stagiaire ingénieure",
    "email": "camille@example.org",
    "phone": "+33 6 00 00 00 00",
    "location": "Marseille",
    "linkedin": "https://www.linkedin.com/in/exemple",
    "summary": "Étudiante en cycle ingénieur.",
    "education": [
        {"degree": "Cycle ingénieur", "school": "École", "start": "2024", "end": "Présent", "details": ""}
    ],
    "experiences": [
        {
            "title": "Développeuse web",
            "company": "Entreprise",
            "location": "",
            "start": "01/2024",
            "end": "05/2024",
            "bullets": ["Développement en **JavaScript**."],
        },
    ],  # fmt: skip
    "projects": [
        {
            "title": "Projet IoT",
            "organization": "École",
            "start": "2025",
            "end": "Présent",
            "bullets": ["Flutter."],
        },
    ],
    "skills": [],
    "skill_groups": [{"label": "Langages", "items": ["Python", "PHP"]}],
    "qualities": ["Rigueur", "Autonomie"],
    "languages": [{"name": "Anglais", "level": "B2"}],
    "certifications": [],
    "interests": [],
    "personal": {"nationality": "Française", "work_permit": "", "birth_date": "01/01/2000"},
}


def _pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() for page in reader.pages)


def test_latex_template_is_default_and_classique_is_an_alias():
    assert cv_export.DEFAULT_TEMPLATE == "latex"
    assert cv_export.get_template("classique").key == "latex"
    assert cv_export.get_template("inconnu").key == "latex"


def test_france_hides_personal_data_and_merges_experience_and_projects():
    text = _pdf_text(cv_export.cv_pdf(CONTENT, "latex", "FR"))
    assert "CAMILLE TEST" in text and "EXPÉRIENCE ET PROJETS" in text
    assert "Projet IoT" in text and "Langages : Python, PHP" in text and "Rigueur | Autonomie" in text
    assert "Française" not in text and "01/01/2000" not in text
    # Tri par date de fin : le projet en cours passe avant l'expérience terminée.
    assert text.index("Projet IoT") < text.index("Développeuse web")
    assert len(PdfReader(io.BytesIO(cv_export.cv_pdf(CONTENT, "latex", "FR"))).pages) == 1


def test_switzerland_shows_filled_personal_data_and_cefr_levels():
    text = _pdf_text(cv_export.cv_pdf(CONTENT, "latex", "CH"))
    assert "Nationalité : Française" in text and "Date de naissance : 01/01/2000" in text
    assert "Autorisation de travail" not in text  # non renseignée : jamais inventée
    assert "B2 – avancé" in text


def test_unknown_country_uses_english_headings_and_no_personal_data():
    convention = cv_conventions.convention_for("DE")
    assert convention.language == "en" and convention.code == "DE"
    text = _pdf_text(cv_export.cv_pdf(CONTENT, "latex", "DE"))
    assert "EDUCATION" in text and "Française" not in text
    assert cv_export.cv_docx(CONTENT, "latex", "DE")[:2] == b"PK"


def test_profile_projects_and_skill_groups_flow_into_cv(client):
    profile = client.get("/api/profile").json()
    profile.pop("updated_at")
    profile.update(
        projects=[{"title": "Projet Zoo", "organization": "École", "start": "06/2025", "end": "06/2025",
                   "description": "Front-end.\n• Back-end **PHP**."}],
        skill_groups=[{"label": "Outils", "items": ["Git", " ", "Linux"]}, {"label": "Vide", "items": [""]}],
        qualities=[" Rigueur ", ""],
        nationality="Française",
    )  # fmt: skip
    saved = client.put("/api/profile", json=profile).json()
    assert saved["skill_groups"] == [{"label": "Outils", "items": ["Git", "Linux"]}]
    assert saved["qualities"] == ["Rigueur"]

    version = client.post("/api/cv/versions", json={"title": "Mon CV", "country": "LU"}).json()
    assert (
        version["template"] == "latex"
        and version["country"] == "LU"
        and version["country_label"] == "Luxembourg"
    )
    full = client.get(f"/api/cv/versions/{version['id']}").json()
    assert full["content"]["projects"][0]["bullets"] == ["Front-end.", "Back-end **PHP**."]
    assert full["content"]["personal"]["nationality"] == "Française"

    preview = client.get(f"/api/cv/versions/{version['id']}/preview")
    assert preview.headers["content-type"] == "application/pdf"
    assert "Nationalité : Française" in _pdf_text(preview.content)
    client.patch(f"/api/cv/versions/{version['id']}", json={"country": "FR"})
    assert "Française" not in _pdf_text(client.get(f"/api/cv/versions/{version['id']}/preview").content)
    assert client.patch(f"/api/cv/versions/{version['id']}", json={"country": "france"}).status_code == 422

    conventions = client.get("/api/cv/conventions").json()
    assert [c["code"] for c in conventions["countries"]][:3] == ["FR", "BE", "LU"]


def test_application_checklist_requires_cv_for_job_country(client, db, user):
    job = make_job(db, country="CH", city="Genève")
    app_id = client.post(f"/api/applications/from-job/{job.id}").json()["id"]
    package = client.get(f"/api/applications/{app_id}/package").json()
    item = next(i for i in package["checklist"] if i["key"] == "cv_country")
    assert item["done"] is False and package["country"]["label"] == "Suisse"

    french = client.post("/api/cv/versions", json={"title": "CV", "country": "FR"}).json()
    client.patch(f"/api/applications/{app_id}", json={"cv_version_id": french["id"]})
    package = client.get(f"/api/applications/{app_id}/package").json()
    assert next(i for i in package["checklist"] if i["key"] == "cv_country")["done"] is False

    created = client.post(f"/api/applications/{app_id}/country-cv")
    assert created.status_code == 201 and created.json()["cv_version_id"] != french["id"]
    package = client.get(f"/api/applications/{app_id}/package").json()
    assert next(i for i in package["checklist"] if i["key"] == "cv_country")["done"] is True
    versions = client.get("/api/cv/versions").json()
    assert {v["country"] for v in versions} == {"FR", "CH"} and any(
        v["title"] == "CV — Suisse" for v in versions
    )


def test_apply_parsed_cv_to_profile_only_touches_chosen_sections(client, db, user):
    doc = CVDocument(user_id=user.id, filename="cv.pdf", mime_type="application/pdf", storage_key="x", text="x",
                     parsed={"content": {**CONTENT, "headline": "Nouveau titre"}})  # fmt: skip
    db.add(doc)
    db.commit()
    before = client.get("/api/profile").json()
    result = client.post(
        f"/api/cv/documents/{doc.id}/apply-to-profile", json={"sections": ["projects", "skills"]}
    )
    assert result.status_code == 200 and result.json()["updated"] == ["projects", "skills"]
    after = client.get("/api/profile").json()
    assert after["projects"][0] == {"title": "Projet IoT", "organization": "École", "start": "2025",
                                    "end": "Présent", "description": "Flutter."}  # fmt: skip
    assert after["skill_groups"] == CONTENT["skill_groups"] and "PHP" in after["skills"]
    assert after["headline"] == before["headline"]  # identité non demandée : inchangée

    unparsed = CVDocument(
        user_id=user.id, filename="b.pdf", mime_type="application/pdf", storage_key="y", text="y"
    )
    db.add(unparsed)
    db.commit()
    assert (
        client.post(
            f"/api/cv/documents/{unparsed.id}/apply-to-profile", json={"sections": ["projects"]}
        ).status_code
        == 409
    )
