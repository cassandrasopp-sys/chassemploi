"""Configuration centralisée, lue exclusivement depuis l'environnement.

Aucun secret n'a de valeur par défaut exploitable en production : en dehors du
mode `development`, l'absence de SECRET_KEY empêche le démarrage.
"""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"  # development | test | production
    log_level: str = "INFO"

    # --- Base de données -------------------------------------------------
    # SQLite par défaut pour un démarrage local sans infrastructure ;
    # PostgreSQL (Supabase compris) en production via DATABASE_URL.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'chassemploi.db').as_posix()}"

    # --- Sécurité --------------------------------------------------------
    secret_key: str = ""
    session_hours: int = 24 * 7
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    allow_registration: bool = True
    seed_initial_profile: bool = True

    # --- Stockage des documents (CV, lettres) ----------------------------
    storage_dir: Path = BACKEND_DIR / "data" / "storage"
    max_upload_mb: int = 5

    # --- IA (clé strictement côté serveur) -------------------------------
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    ai_effort: str = "medium"
    ai_max_analyses_per_run: int = 25
    ai_min_heuristic_score: int = 55

    # --- Sources d'offres nécessitant des identifiants --------------------
    france_travail_client_id: str = ""
    france_travail_client_secret: str = ""
    france_travail_token_url: str = (
        "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
    )
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    # --- Collecte ---------------------------------------------------------
    http_user_agent: str = "ChassEmploi/0.1 (job-search assistant)"
    http_timeout_seconds: float = 25.0
    collect_interval_hours: int = 6
    link_check_interval_hours: int = 24

    # --- Notifications par email (optionnel) -------------------------------
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    cors_origin_list: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _finalize(self) -> Settings:
        self.cors_origin_list = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if not self.secret_key:
            if self.environment == "production":
                raise ValueError("SECRET_KEY est obligatoire en production.")
            self.secret_key = _dev_secret()
        return self

    @property
    def ai_configured(self) -> bool:
        return bool(self.anthropic_api_key)


def _dev_secret() -> str:
    """Clé persistée localement pour que les sessions survivent aux redémarrages en dev."""
    path = BACKEND_DIR / "data" / ".dev_secret_key"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(48)
    path.write_text(key, encoding="utf-8")
    return key


@lru_cache
def get_settings() -> Settings:
    return Settings()
