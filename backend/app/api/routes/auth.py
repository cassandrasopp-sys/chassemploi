"""Authentification par session (cookie httpOnly), profil, critères et gestion du compte."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.api.serializers import user_out
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.core.security import SESSION_COOKIE, create_session_token, hash_password, verify_password
from app.models import Profile, SearchCriteria, User
from app.services import accounts
from app.services.defaults import DEFAULT_WEIGHTS

router = APIRouter(tags=["compte"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class AccountIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    theme: str | None = Field(default=None, pattern="^(dark|light|system)$")


class SkillGroup(BaseModel):
    """Catégorie de compétences affichée sur le CV (« Langages : Python, PHP »)."""

    label: str = Field(min_length=1, max_length=60)
    items: list[str] = Field(max_length=40)


class ProfileIn(BaseModel):
    headline: str = Field(default="", max_length=300)
    summary: str = Field(default="", max_length=4000)
    location: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=50)
    linkedin_url: str = Field(default="", max_length=500)
    skills: list[str] = Field(default_factory=list, max_length=100)
    experiences: list[dict[str, str]] = Field(default_factory=list, max_length=40)
    education: list[dict[str, str]] = Field(default_factory=list, max_length=20)
    certifications: list[str] = Field(default_factory=list, max_length=50)
    languages: list[dict[str, str]] = Field(default_factory=list, max_length=15)
    projects: list[dict[str, str]] = Field(default_factory=list, max_length=40)
    skill_groups: list[SkillGroup] = Field(default_factory=list, max_length=20)
    qualities: list[str] = Field(default_factory=list, max_length=20)
    nationality: str = Field(default="", max_length=100)
    birth_date: str = Field(default="", max_length=30)
    work_permit: str = Field(default="", max_length=200)


class CountryRule(BaseModel):
    code: str = Field(pattern="^[A-Z]{2}$")
    label: str = Field(max_length=60)
    contracts: list[str]
    min_salary_eur: int | None = Field(default=None, ge=0, le=1_000_000)
    priority: int = Field(default=1, ge=1, le=3)


class CriteriaIn(BaseModel):
    target_roles: list[str] = Field(max_length=60)
    search_keywords: list[str] = Field(max_length=30)
    excluded_keywords: list[str] = Field(max_length=60)
    countries: list[CountryRule] = Field(min_length=1, max_length=15)
    experience_min_years: int = Field(ge=0, le=40)
    experience_max_years: int = Field(ge=0, le=40)
    weights: dict[str, int]
    enabled_sources: dict[str, bool]
    ats_boards: dict[str, list[str]]
    alert_min_score: int = Field(ge=0, le=100)
    email_alerts: bool = False
    auto_collect: bool = True


def _set_session(response: Response, user: User) -> None:
    """Pose le cookie de session : httpOnly (illisible en JavaScript), SameSite=Lax, Secure si configuré."""
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        create_session_token(user.id, user.token_version),
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/auth/register", status_code=201, dependencies=[Depends(rate_limit("register", 5, 3600))])
def register(payload: RegisterIn, response: Response, db: DB) -> dict[str, Any]:
    """Crée un compte et ouvre la session.

    Limite : 5 tentatives par heure et par adresse IP. Erreurs : 403 si les inscriptions sont
    fermées, 409 si l'adresse existe déjà, 422 si le mot de passe fait moins de 10 caractères.
    Le profil et les critères sont initialisés depuis `services/defaults.py`.
    """
    if not get_settings().allow_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Les inscriptions sont fermées sur cette instance.")
    if db.scalar(select(User).where(User.email == payload.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cette adresse.")
    user = accounts.create_user(db, payload.email, payload.password, payload.full_name)
    _set_session(response, user)
    return user_out(user)


@router.post("/auth/login", dependencies=[Depends(rate_limit("login", 10, 300))])
def login(payload: LoginIn, response: Response, db: DB) -> dict[str, Any]:
    """Ouvre une session.

    Limite : 10 tentatives par 5 minutes et par adresse IP. Le même message 401 est renvoyé
    pour un compte inconnu et un mot de passe faux, afin de ne pas révéler quels comptes existent.
    """
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    # Même message pour un compte inconnu et un mauvais mot de passe (pas d'énumération de comptes).
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Adresse ou mot de passe incorrect.")
    _set_session(response, user)
    return user_out(user)


@router.post("/auth/logout", status_code=204)
def logout(response: Response) -> None:
    """Efface le cookie de session du navigateur (le jeton reste valide jusqu'à son expiration)."""
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/auth/me")
def me(user: CurrentUser) -> dict[str, Any]:
    return {
        **user_out(user),
        "ai_configured": get_settings().ai_configured,
        "ai_model": get_settings().anthropic_model,
    }


@router.post("/auth/password", status_code=204)
def change_password(payload: PasswordIn, response: Response, user: CurrentUser, db: DB) -> None:
    """Change le mot de passe après vérification de l'ancien.

    Incrémente `token_version` : tous les jetons émis auparavant deviennent invalides, donc
    toutes les autres sessions sont déconnectées. La session courante reçoit un nouveau cookie.
    """
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect.")
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1  # invalide toutes les autres sessions
    db.commit()
    _set_session(response, user)


@router.patch("/account")
def update_account(payload: AccountIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Met à jour le nom affiché et la préférence de thème du compte (light, dark ou system)."""
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.theme is not None:
        user.theme = payload.theme
    db.commit()
    return user_out(user)


@router.get("/account/export")
def export_account(user: CurrentUser, db: DB) -> dict[str, Any]:
    """Export complet des données personnelles du compte (droit d'accès et de portabilité RGPD)."""
    return accounts.export_user_data(db, user)


@router.delete("/account", status_code=204)
def delete_account(payload: LoginIn, response: Response, user: CurrentUser, db: DB) -> None:
    """Supprime définitivement le compte, ses données et ses fichiers.

    Action irréversible : l'adresse et le mot de passe sont redemandés (400 s'ils ne correspondent pas).
    """
    # Action irréversible : le mot de passe est redemandé.
    if payload.email.lower() != user.email or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Confirmation invalide.")
    accounts.delete_user(db, user)
    response.delete_cookie(SESSION_COOKIE, path="/")


def _columns(row: Any, model: Any) -> dict[str, Any]:
    return {c.name: getattr(row, c.name) for c in model.__table__.columns if c.name not in ("id", "user_id")}


@router.get("/profile")
def get_profile(user: CurrentUser) -> dict[str, Any]:
    return _columns(user.profile, Profile)


@router.put("/profile")
def update_profile(payload: ProfileIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Remplace le profil professionnel. Les compétences sont dédoublonnées ; rien n'est ajouté automatiquement."""
    data = payload.model_dump()
    data["skills"] = list(dict.fromkeys(s.strip() for s in data["skills"] if s.strip()))
    data["qualities"] = [q.strip() for q in data["qualities"] if q.strip()]
    data["skill_groups"] = [
        {"label": g["label"].strip(), "items": [i.strip() for i in g["items"] if i.strip()]}
        for g in data["skill_groups"]
        if g["label"].strip() and any(i.strip() for i in g["items"])
    ]
    for key, value in data.items():
        setattr(user.profile, key, value)
    db.commit()
    return _columns(user.profile, Profile)


@router.get("/criteria")
def get_criteria(user: CurrentUser) -> dict[str, Any]:
    return _columns(user.criteria, SearchCriteria)


@router.put("/criteria")
def update_criteria(payload: CriteriaIn, user: CurrentUser, db: DB) -> dict[str, Any]:
    """Remplace les critères de recherche.

    Erreurs 422 : expérience minimale supérieure au maximum, ou toutes les pondérations à zéro.
    Les pondérations sont bornées à 0–100 ; le client appelle ensuite /agent/rescore pour recalculer.
    """
    if payload.experience_min_years > payload.experience_max_years:
        raise HTTPException(422, "L'expérience minimale dépasse le maximum.")
    data = payload.model_dump()
    data["weights"] = {k: max(0, min(100, int(payload.weights.get(k, 0)))) for k in DEFAULT_WEIGHTS}
    if sum(data["weights"].values()) == 0:
        raise HTTPException(422, "Au moins une pondération doit être positive.")
    data["ats_boards"] = {k: [b.strip() for b in v if b.strip()][:40] for k, v in payload.ats_boards.items()}
    for key, value in data.items():
        setattr(user.criteria, key, value)
    db.commit()
    return _columns(user.criteria, SearchCriteria)
