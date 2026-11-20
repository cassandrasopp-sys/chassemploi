"""CV Studio : import, analyse, versions, adaptation à une offre, lettres, export PDF/DOCX."""

from __future__ import annotations

import copy
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.ai import documents as ai_documents
from app.api.deps import DB, CurrentUser, ai_http_error, get_job, owned
from app.api.serializers import cv_document_out, cv_version_out, letter_out
from app.core.config import get_settings
from app.models import CoverLetter, CVDocument, CVVersion, User
from app.services import cv_conventions, cv_export, cv_files

router = APIRouter(prefix="/cv", tags=["cv studio"])
ExportFormat = Literal["pdf", "docx"]
_MIME = {"pdf": cv_files.PDF_MIME, "docx": cv_files.DOCX_MIME}


class VersionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    source: Literal["profile", "document"] = "profile"
    document_id: int | None = None
    template: str = cv_export.DEFAULT_TEMPLATE
    #: Pays dont les usages s'appliquent à l'export (code ISO-2).
    country: str = Field(default="FR", pattern="^[A-Z]{2}$")


class VersionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    template: str | None = None
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    content: dict[str, Any] | None = None


class TailorIn(BaseModel):
    job_id: int


class ChangeDecision(BaseModel):
    status: Literal["accepted", "rejected", "pending"]


class LetterCreate(BaseModel):
    job_id: int | None = None
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(default="", max_length=20000)
    generate: bool = False
    cv_version_id: int | None = None


class LetterUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = Field(default=None, max_length=20000)


def _download(data: bytes, fmt: str, name: str) -> Response:
    """Réponse de téléchargement ; le nom de fichier est réduit aux caractères sûrs pour l'en-tête HTTP."""
    safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in name).strip()[:80] or "document"
    return Response(
        data, media_type=_MIME[fmt], headers={"Content-Disposition": f'attachment; filename="{safe}.{fmt}"'}
    )


# ---------------------------------------------------------------- Documents importés


@router.get("/templates")
def templates() -> list[dict[str, str]]:
    return [
        {"key": t.key, "label": t.label, "description": t.description, "accent": f"#{t.accent}"}
        for t in cv_export.TEMPLATES.values()
    ]


@router.get("/documents")
def list_documents(user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    docs = db.scalars(
        select(CVDocument).where(CVDocument.user_id == user.id).order_by(CVDocument.created_at.desc())
    )
    return [cv_document_out(d) for d in docs]


@router.post("/documents", status_code=201)
async def upload_document(file: UploadFile, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Importe un CV (PDF ou DOCX).

    Sécurité : taille plafonnée (413 au-delà), type vérifié par signature binaire et non par
    l'extension (422 sinon), fichier stocké sous un nom aléatoire. Retourne le texte extrait et le
    contrôle ATS déterministe, sans appel à l'IA.
    """
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Fichier trop volumineux (maximum {get_settings().max_upload_mb} Mo).")
    try:
        mime = cv_files.detect_type(file.filename or "", data)
        text = cv_files.extract_text(data, mime)
    except cv_files.InvalidUpload as exc:
        raise HTTPException(422, str(exc)) from exc
    first = db.scalar(select(CVDocument.id).where(CVDocument.user_id == user.id)) is None
    doc = CVDocument(user_id=user.id, filename=(file.filename or "cv")[:300], mime_type=mime,
                     storage_key=cv_files.store(user.id, data, mime), text=text, is_primary=first)  # fmt: skip
    db.add(doc)
    db.commit()
    return {**cv_document_out(doc, full=True), "ats": cv_files.ats_check(text)}


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, user: CurrentUser, db: DB, job_id: int | None = None) -> dict[str, Any]:
    doc = owned(db, CVDocument, doc_id, user)
    job = get_job(db, job_id) if job_id else None
    return {**cv_document_out(doc, full=True), "ats": cv_files.ats_check(doc.text, job)}


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: int, user: CurrentUser, db: DB) -> Response:
    doc = owned(db, CVDocument, doc_id, user)
    fmt = "pdf" if doc.mime_type == cv_files.PDF_MIME else "docx"
    return _download(cv_files.read(user.id, doc.storage_key), fmt, doc.filename.rsplit(".", 1)[0])


@router.post("/documents/{doc_id}/primary")
def set_primary(doc_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    doc = owned(db, CVDocument, doc_id, user)
    db.execute(update(CVDocument).where(CVDocument.user_id == user.id).values(is_primary=False))
    doc.is_primary = True
    db.commit()
    return cv_document_out(doc)


@router.post("/documents/{doc_id}/analyze")
def analyze_document(doc_id: int, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Structuration du CV par l'IA : expériences, compétences, informations manquantes."""
    doc = owned(db, CVDocument, doc_id, user)
    if len(doc.text.strip()) < 100:
        raise HTTPException(422, "Trop peu de texte extrait pour analyser ce document.")
    try:
        parsed, model = ai_documents.parse_cv(doc.text)
    except Exception as exc:  # noqa: BLE001
        raise ai_http_error(exc) from exc
    doc.parsed = {**parsed.model_dump(), "model": model}
    db.commit()
    return {**cv_document_out(doc, full=True), "ats": cv_files.ats_check(doc.text)}


class ApplyToProfileIn(BaseModel):
    """Rubriques du profil à remplacer par celles du CV analysé (confirmées par l'utilisatrice)."""

    sections: list[
        Literal["identity", "experiences", "projects", "education", "skills", "languages", "qualities"]
    ] = Field(min_length=1)


@router.post("/documents/{doc_id}/apply-to-profile")
def apply_to_profile(doc_id: int, payload: ApplyToProfileIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Remplace les rubriques choisies du profil par le contenu d'un CV importé et analysé.

    Seules les rubriques demandées sont touchées, et uniquement par ce qui figure dans le CV :
    une rubrique vide dans le CV ne vide pas le profil. 409 si le document n'a pas été analysé.
    Le score des offres est recalculé au prochain passage de l'agent ou via /agent/rescore.
    """
    doc = owned(db, CVDocument, doc_id, user)
    if not doc.parsed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Analysez d'abord ce CV pour en extraire la structure.")
    content = doc.parsed["content"]
    profile = user.profile
    updated: list[str] = []

    def lines(items: list[str]) -> str:
        return "\n".join(i for i in items if i)

    if "identity" in payload.sections:
        for field_name, key in (("headline", "headline"), ("summary", "summary"), ("location", "location"),
                                ("phone", "phone"), ("linkedin_url", "linkedin")):  # fmt: skip
            if content.get(key):
                setattr(profile, field_name, content[key])
        updated.append("identity")
    mapping = {
        "experiences": lambda: [{"title": e["title"], "company": e["company"], "location": e["location"], "start": e["start"],
                                 "end": e["end"], "description": lines(e["bullets"])} for e in content.get("experiences", [])],
        "projects": lambda: [{"title": p["title"], "organization": p["organization"], "start": p["start"], "end": p["end"],
                              "description": lines(p["bullets"])} for p in content.get("projects", [])],
        "education": lambda: [{"degree": e["degree"], "school": e["school"], "start": e["start"], "end": e["end"],
                               "description": e["details"]} for e in content.get("education", [])],
        "languages": lambda: [{"name": lang["name"], "level": lang["level"]} for lang in content.get("languages", [])],
        "qualities": lambda: list(content.get("qualities", [])),
    }  # fmt: skip
    for section, build in mapping.items():
        if section in payload.sections and (value := build()):
            setattr(profile, section, value)
            updated.append(section)
    if "skills" in payload.sections and (content.get("skills") or content.get("skill_groups")):
        groups = [g for g in content.get("skill_groups", []) if g.get("label") and g.get("items")]
        profile.skill_groups = groups
        flat = list(content.get("skills", [])) + [i for g in groups for i in g["items"]]
        profile.skills = list(dict.fromkeys(s.strip() for s in flat if s.strip()))
        updated.append("skills")
    db.commit()
    return {"updated": updated}


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, user: CurrentUser, db: DB) -> None:
    doc = owned(db, CVDocument, doc_id, user)
    cv_files.delete(user.id, doc.storage_key)
    db.delete(doc)
    db.commit()


# ---------------------------------------------------------------- Versions


@router.get("/versions")
def list_versions(user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    versions = db.scalars(
        select(CVVersion).where(CVVersion.user_id == user.id).order_by(CVVersion.updated_at.desc())
    )
    return [cv_version_out(v) for v in versions]


@router.post("/versions", status_code=201)
def create_version(payload: VersionCreate, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Crée une version éditable de CV depuis le profil, ou depuis un CV importé déjà structuré par l'IA.

    409 si le document source n'a pas encore été analysé.
    """
    if payload.source == "document":
        if payload.document_id is None:
            raise HTTPException(422, "document_id requis.")
        doc = owned(db, CVDocument, payload.document_id, user)
        if not doc.parsed:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Analysez d'abord ce CV pour en extraire la structure."
            )
        content, origin = doc.parsed["content"], "import"
    else:
        content, origin = cv_files.content_from_profile(user, user.profile), "profile"
    version = CVVersion(user_id=user.id, title=payload.title, template=cv_export.get_template(payload.template).key,
                        country=payload.country, content=content, base_content=copy.deepcopy(content), origin=origin,
                        source_document_id=payload.document_id if payload.source == "document" else None)  # fmt: skip
    db.add(version)
    db.commit()
    return cv_version_out(version, full=True)


@router.get("/versions/{version_id}")
def get_version(version_id: int, user: CurrentUser, db: DB, job_id: int | None = None) -> dict[str, Any]:
    version = owned(db, CVVersion, version_id, user)
    target_job_id = job_id or version.job_id
    job = get_job(db, target_job_id) if target_job_id else None
    return {
        **cv_version_out(version, full=True),
        "ats": cv_files.ats_check(cv_files.content_to_text(version.content), job),
    }


@router.patch("/versions/{version_id}")
def update_version(version_id: int, payload: VersionUpdate, user: CurrentUser, db: DB) -> dict[str, Any]:
    version = owned(db, CVVersion, version_id, user)
    if payload.title is not None:
        version.title = payload.title
    if payload.template is not None:
        version.template = cv_export.get_template(payload.template).key
    if payload.country is not None:
        version.country = payload.country
    if payload.content is not None:
        version.content = payload.content
    db.commit()
    return cv_version_out(version, full=True)


@router.delete("/versions/{version_id}", status_code=204)
def delete_version(version_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(owned(db, CVVersion, version_id, user))
    db.commit()


@router.post("/versions/{version_id}/tailor", status_code=201)
def tailor_version(version_id: int, payload: TailorIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Crée une nouvelle version adaptée à l'offre. Les modifications proposées restent « en attente »."""
    source = owned(db, CVVersion, version_id, user)
    job = get_job(db, payload.job_id)
    try:
        tailored, model = ai_documents.tailor_cv(
            source.content, job, cv_conventions.convention_for(job.country)
        )
    except Exception as exc:  # noqa: BLE001
        raise ai_http_error(exc) from exc
    changes = [
        {**change.model_dump(), "id": index, "status": "pending"}
        for index, change in enumerate(tailored.changes)
    ]
    version = CVVersion(
        user_id=user.id, title=f"{source.title} — {job.company or job.title}"[:300], template=source.template,
        # La version adaptée suit les usages du pays de l'offre (à défaut, ceux de la version source).
        country=(job.country or source.country or "FR").upper(),
        content=copy.deepcopy(source.content), base_content=copy.deepcopy(source.content), origin="tailored",
        job_id=job.id, source_document_id=source.source_document_id, ai_model=model,
        changes=[*changes, {"id": "meta", "status": "info", "ats_keywords": tailored.ats_keywords,
                            "keywords_missing_from_cv": tailored.keywords_missing_from_cv,
                            "country_conventions": tailored.country_conventions}],
    )  # fmt: skip
    db.add(version)
    db.commit()
    return cv_version_out(version, full=True)


def _replace_in(value: Any, original: str, proposed: str) -> tuple[Any, bool]:
    """Remplace `original` par `proposed` dans une structure imbriquée ; indique si un remplacement a eu lieu."""
    if isinstance(value, str):
        return (value.replace(original, proposed), True) if original and original in value else (value, False)
    if isinstance(value, list):
        done, items = False, []
        for item in value:
            new, changed = _replace_in(item, original, proposed)
            items.append(new)
            done = done or changed
        return items, done
    if isinstance(value, dict):
        done, result = False, {}
        for key, item in value.items():
            result[key], changed = _replace_in(item, original, proposed)
            done = done or changed
        return result, done
    return value, False


def _apply_changes(version: CVVersion) -> None:
    """Reconstruit le contenu depuis la base en n'appliquant que les modifications acceptées."""
    content = copy.deepcopy(version.base_content)
    for change in version.changes:
        if change.get("status") != "accepted":
            continue
        original, proposed = change.get("original", ""), change.get("proposed", "")
        if change.get("section") == "headline" and not original:
            content["headline"] = proposed
            change["applied"] = True
        elif change.get("section") == "summary" and not original:
            content["summary"] = proposed
            change["applied"] = True
        else:
            content, applied = _replace_in(content, original, proposed)
            # Texte d'origine introuvable (réordonnancement, conseil de mise en forme) :
            # la modification reste à reporter à la main dans l'éditeur.
            change["applied"] = applied
    version.content = content


@router.post("/versions/{version_id}/changes/{change_id}")
def decide_change(
    version_id: int, change_id: int, payload: ChangeDecision, user: CurrentUser, db: DB
) -> dict[str, Any]:
    """Accepte, refuse ou remet en attente une modification proposée par l'IA.

    Le contenu est reconstruit depuis la version de base en n'appliquant que les modifications
    acceptées : refuser après coup annule donc proprement la modification.
    """
    version = owned(db, CVVersion, version_id, user)
    changes = copy.deepcopy(version.changes)
    target = next((c for c in changes if c.get("id") == change_id), None)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modification introuvable.")
    target["status"] = payload.status
    version.changes = changes
    _apply_changes(version)
    version.changes = copy.deepcopy(version.changes)  # force la détection du changement JSON
    db.commit()
    return cv_version_out(version, full=True)


@router.get("/versions/{version_id}/export")
def export_version(
    version_id: int, user: CurrentUser, db: DB, format: ExportFormat = Query(default="pdf")
) -> Response:
    """Exporte la version en PDF ou DOCX avec le modèle choisi."""
    version = owned(db, CVVersion, version_id, user)
    builder = cv_export.cv_pdf if format == "pdf" else cv_export.cv_docx
    return _download(builder(version.content, version.template, version.country), format, version.title)


@router.get("/versions/{version_id}/preview")
def preview_version(version_id: int, user: CurrentUser, db: DB) -> Response:
    """PDF affiché dans la page (aperçu fidèle à l'export : même moteur de rendu)."""
    version = owned(db, CVVersion, version_id, user)
    pdf = cv_export.cv_pdf(version.content, version.template, version.country)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": "inline"})


@router.get("/conventions")
def conventions(user: CurrentUser) -> dict[str, Any]:
    """Usages de CV par pays, pour les pays de la recherche puis les autres pays répertoriés."""
    codes = [c["code"] for c in user.criteria.countries or []]
    codes += [code for code in cv_conventions.CONVENTIONS if code not in codes]
    return {
        "countries": [cv_conventions.as_dict(cv_conventions.convention_for(code)) for code in codes],
        "default": cv_conventions.as_dict(cv_conventions.DEFAULT_CONVENTION),
    }


# ---------------------------------------------------------------- Lettres de motivation


def _sender(user: User) -> dict[str, str]:
    return {
        "name": user.full_name,
        "email": user.email,
        "phone": user.profile.phone,
        "location": user.profile.location,
    }


@router.get("/letters")
def list_letters(user: CurrentUser, db: DB) -> list[dict[str, Any]]:
    letters = db.scalars(
        select(CoverLetter).where(CoverLetter.user_id == user.id).order_by(CoverLetter.updated_at.desc())
    )
    return [letter_out(letter) for letter in letters]


@router.post("/letters", status_code=201)
def create_letter(payload: LetterCreate, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Crée une lettre, vide ou générée par l'IA à partir du profil et d'une offre.

    Sans clé API, la génération renvoie 503 et aucune lettre n'est créée.
    """
    letter = CoverLetter(user_id=user.id, job_id=payload.job_id, title=payload.title, content=payload.content)
    extra: dict[str, Any] = {}
    if payload.generate:
        if payload.job_id is None:
            raise HTTPException(422, "Une offre est requise pour générer une lettre.")
        job = get_job(db, payload.job_id)
        cv_content = (
            owned(db, CVVersion, payload.cv_version_id, user).content if payload.cv_version_id else None
        )
        try:
            draft, model = ai_documents.cover_letter(user.profile, user.criteria, job, cv_content)
        except Exception as exc:  # noqa: BLE001
            raise ai_http_error(exc) from exc
        letter.content, letter.origin, letter.ai_model = draft.body, "ai", model
        extra = {"subject": draft.subject, "facts_to_verify": draft.facts_to_verify}
    db.add(letter)
    db.commit()
    return {**letter_out(letter), **extra}


@router.patch("/letters/{letter_id}")
def update_letter(letter_id: int, payload: LetterUpdate, user: CurrentUser, db: DB) -> dict[str, Any]:
    letter = owned(db, CoverLetter, letter_id, user)
    if payload.title is not None:
        letter.title = payload.title
    if payload.content is not None:
        letter.content = payload.content
    db.commit()
    return letter_out(letter)


@router.delete("/letters/{letter_id}", status_code=204)
def delete_letter(letter_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(owned(db, CoverLetter, letter_id, user))
    db.commit()


@router.get("/letters/{letter_id}/export")
def export_letter(
    letter_id: int, user: CurrentUser, db: DB, format: ExportFormat = Query(default="pdf")
) -> Response:
    letter = owned(db, CoverLetter, letter_id, user)
    builder = cv_export.letter_pdf if format == "pdf" else cv_export.letter_docx
    return _download(builder(letter.content, _sender(user)), format, letter.title)
