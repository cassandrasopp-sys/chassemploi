"""Fichiers de CV : validation et stockage des imports, extraction du texte, contrôle ATS déterministe."""

from __future__ import annotations

import io
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.core.config import get_settings
from app.models import Job, Profile, User
from app.services import normalization as norm

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class InvalidUpload(ValueError):
    pass


def detect_type(filename: str, data: bytes) -> str:
    """Valide le type par signature binaire (l'extension seule ne fait pas foi)."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" and data.startswith(b"%PDF-"):
        return PDF_MIME
    if suffix == ".docx" and data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return DOCX_MIME
        except zipfile.BadZipFile:
            pass
    raise InvalidUpload("Format non reconnu : importez un fichier PDF ou DOCX valide.")


def extract_text(data: bytes, mime: str) -> str:
    try:
        if mime == PDF_MIME:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise InvalidUpload("Ce PDF est protégé par mot de passe.")
            return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
        document = Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            parts += [cell.text for row in table.rows for cell in row.cells]
        return "\n".join(p for p in parts if p.strip()).strip()
    except (PyPdfError, KeyError, ValueError) as exc:
        if isinstance(exc, InvalidUpload):
            raise
        raise InvalidUpload("Le fichier n'a pas pu être lu (document corrompu ?).") from exc


def _user_dir(user_id: int) -> Path:
    path = get_settings().storage_dir / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def store(user_id: int, data: bytes, mime: str) -> str:
    """Enregistre le fichier sous un nom aléatoire : le nom d'origine n'atteint jamais le système de fichiers."""
    key = f"{uuid.uuid4().hex}{'.pdf' if mime == PDF_MIME else '.docx'}"
    (_user_dir(user_id) / key).write_bytes(data)
    return key


def read(user_id: int, key: str) -> bytes:
    path = (_user_dir(user_id) / Path(key).name).resolve()
    return path.read_bytes()


def delete(user_id: int, key: str) -> None:
    (_user_dir(user_id) / Path(key).name).unlink(missing_ok=True)


def delete_all(user_id: int) -> None:
    directory = get_settings().storage_dir / str(user_id)
    if directory.exists():
        for file in directory.iterdir():
            file.unlink(missing_ok=True)
        directory.rmdir()


def content_from_profile(user: User, profile: Profile) -> dict[str, Any]:
    """CV structuré construit strictement à partir du profil saisi.

    Les descriptions multilignes deviennent des puces (une ligne = une puce) ; `**mot**` y est
    conservé et rendu en gras à l'export.
    """
    return {
        "full_name": user.full_name,
        "headline": profile.headline,
        "email": user.email,
        "phone": profile.phone,
        "location": profile.location,
        "linkedin": profile.linkedin_url,
        "summary": profile.summary,
        "experiences": [
            {
                "title": e.get("title", ""),
                "company": e.get("company", ""),
                "location": e.get("location", ""),
                "start": e.get("start", ""),
                "end": e.get("end", ""),
                "bullets": [
                    line.strip("•- ").strip()
                    for line in (e.get("description") or "").splitlines()
                    if line.strip()
                ],
            }
            for e in profile.experiences or []
        ],  # fmt: skip
        "education": [
            {
                "degree": e.get("degree", ""),
                "school": e.get("school", ""),
                "start": e.get("start", ""),
                "end": e.get("end", ""),
                "details": e.get("description", ""),
            }
            for e in profile.education or []
        ],  # fmt: skip
        "skills": list(profile.skills or []),
        "languages": [
            {"name": lang.get("name", ""), "level": lang.get("level", "")} for lang in profile.languages or []
        ],
        "certifications": list(profile.certifications or []),
        "interests": [],
        "projects": [
            {
                "title": p.get("title", ""),
                "organization": p.get("organization", ""),
                "start": p.get("start", ""),
                "end": p.get("end", ""),
                "bullets": [
                    line.strip("•- ").strip()
                    for line in (p.get("description") or "").splitlines()
                    if line.strip()
                ],
            }
            for p in profile.projects or []
        ],  # fmt: skip
        "skill_groups": [dict(g) for g in profile.skill_groups or []],
        "qualities": list(profile.qualities or []),
        # Affichées ou non selon les usages du pays (cv_conventions) : jamais en France.
        "personal": {
            "nationality": profile.nationality,
            "birth_date": profile.birth_date,
            "work_permit": profile.work_permit,
        },
    }


def content_to_text(content: dict[str, Any]) -> str:
    """Texte du CV tel qu'il sera exporté (mêmes rubriques, même ordre) : c'est ce qu'un ATS lira."""
    lines: list[str] = [
        content.get("full_name", ""),
        content.get("headline", ""),
        "  |  ".join(v for v in (content.get(k) for k in ("email", "phone", "location", "linkedin")) if v),
    ]
    if content.get("summary"):
        lines += ["Profil", content["summary"]]
    if content.get("experiences"):
        lines.append("Expérience professionnelle")
        for exp in content["experiences"]:
            lines += [
                " — ".join(v for v in (exp.get("title"), exp.get("company")) if v),
                " – ".join(v for v in (exp.get("start"), exp.get("end")) if v),
                *exp.get("bullets", []),
            ]
    if content.get("education"):
        lines.append("Formation")
        for edu in content["education"]:
            lines += [
                " — ".join(v for v in (edu.get("degree"), edu.get("school")) if v),
                " – ".join(v for v in (edu.get("start"), edu.get("end")) if v),
                edu.get("details", ""),
            ]
    if content.get("projects"):
        lines.append("Projets")
        for project in content["projects"]:
            lines += [
                " — ".join(v for v in (project.get("title"), project.get("organization")) if v),
                " – ".join(v for v in (project.get("start"), project.get("end")) if v),
                *project.get("bullets", []),
            ]
    if content.get("skill_groups"):
        lines.append("Compétences")
        lines += [f"{g.get('label')} : {', '.join(g.get('items', []))}" for g in content["skill_groups"]]
    elif content.get("skills"):
        lines += ["Compétences", ", ".join(content["skills"])]
    if content.get("qualities"):
        lines += ["Qualités", " | ".join(content["qualities"])]
    if content.get("languages"):
        lines += ["Langues", ", ".join(f"{x.get('name')} {x.get('level')}" for x in content["languages"])]
    if content.get("certifications"):
        lines += ["Certifications", ", ".join(content["certifications"])]
    return "\n".join(line for line in lines if line)


_SECTION_PATTERNS = {
    "Expérience": r"experiences?( professionnelles?)?|parcours professionnel|work experience",
    "Formation": r"formations?|education|diplomes?|etudes",
    "Compétences": r"competences|skills|savoir-faire",
    "Langues": r"langues|languages",
}


def ats_check(text: str, job: Job | None = None) -> dict[str, Any]:
    """Contrôles de lisibilité ATS reproductibles, sans IA.

    Vérifie ce qu'un logiciel de tri voit réellement : le texte extrait. Avec une
    offre, mesure aussi la couverture de ses compétences détectées.
    """
    folded = norm.fold(text)
    words = re.findall(r"\w+", folded)
    checks: list[dict[str, Any]] = []

    def add(label: str, ok: bool, detail: str) -> None:
        checks.append({"label": label, "ok": ok, "detail": detail})

    add("Texte extractible", len(words) >= 80,
        f"{len(words)} mots lus par extraction automatique." if len(words) >= 80
        else "Très peu de texte extrait : le CV est peut-être une image ou utilise une mise en page non lisible.")  # fmt: skip
    add(
        "Adresse email",
        bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)),
        "Une adresse email est nécessaire pour être recontactée.",
    )
    add(
        "Numéro de téléphone",
        bool(re.search(r"(\+|00)?\d[\d .-]{8,}\d", text)),
        "Numéro de téléphone lisible.",
    )
    for label, pattern in _SECTION_PATTERNS.items():
        add(f"Rubrique « {label} »", bool(re.search(rf"(^|\n)\s*(?:{pattern})\b", folded)),
            "Les ATS s'appuient sur des intitulés de rubriques standards.")  # fmt: skip
    add(
        "Dates repérables",
        len(re.findall(r"\b(19|20)\d{2}\b", text)) >= 2,
        "Les périodes doivent comporter des années lisibles.",
    )
    add(
        "Longueur",
        150 <= len(words) <= 1100,
        f"{len(words)} mots (repère : 1 à 2 pages, soit 300 à 900 mots).",
    )
    odd = len(re.findall(r"[-�]", text))
    add("Caractères lisibles", odd == 0, "Aucun caractère illisible." if odd == 0
        else f"{odd} caractère(s) non interprétable(s) : icônes ou polices spéciales à éviter.")  # fmt: skip

    result: dict[str, Any] = {
        "checks": checks,
        "score": round(100 * sum(c["ok"] for c in checks) / len(checks)),
    }
    if job is not None:
        cv_skills = set(norm.extract_skills(text))
        job_skills = list(job.skills or [])
        result["keywords"] = {
            "present": [s for s in job_skills if s in cv_skills],
            "absent": [s for s in job_skills if s not in cv_skills],
            "coverage": round(100 * len([s for s in job_skills if s in cv_skills]) / len(job_skills))
            if job_skills
            else None,
        }
    return result
