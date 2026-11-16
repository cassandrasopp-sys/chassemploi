"""Configuration des tests : base SQLite temporaire, aucune clé API, aucun appel réseau réel."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="chassemploi-tests-"))
os.environ.update(
    ENVIRONMENT="test",
    # SQLite par défaut ; la CI rejoue la suite sur PostgreSQL via CHASSEMPLOI_TEST_DATABASE_URL.
    DATABASE_URL=os.environ.get(
        "CHASSEMPLOI_TEST_DATABASE_URL", f"sqlite:///{(_TMP / 'test.db').as_posix()}"
    ),
    STORAGE_DIR=str(_TMP / "storage"),
    SECRET_KEY="test-secret-key-not-used-anywhere-else-0123456789",
    ANTHROPIC_API_KEY="",
    FRANCE_TRAVAIL_CLIENT_ID="",
    FRANCE_TRAVAIL_CLIENT_SECRET="",
    ADZUNA_APP_ID="",
    ADZUNA_APP_KEY="",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.rate_limit import limiter  # noqa: E402
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Job, User  # noqa: E402
from app.services import normalization as norm  # noqa: E402

CSRF = {"X-Requested-With": "ChassEmploi"}
PASSWORD = "motdepasse-de-test-42"


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def anonymous():
    with TestClient(app, headers=CSRF) as client:
        yield client


def register(client: TestClient, email: str = "candidate@example.org") -> dict:
    response = client.post(
        "/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Camille Test"}
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def client():
    with TestClient(app, headers=CSRF) as test_client:
        register(test_client)
        yield test_client


@pytest.fixture
def user(client, db) -> User:
    return db.query(User).one()


def make_job(db, **overrides) -> Job:
    """Insère une offre de test minimale et cohérente."""
    values = {
        "source": "test",
        "external_id": f"ext-{db.query(Job).count() + 1}",
        "title": "Consultant Power Platform junior (H/F)",
        "company": "Acme Conseil",
        "country": "FR",
        "city": "Marseille",
        "contract_type": "cdi",
        "description": "Vous développez des applications Power Apps et des rapports Power BI. Débutant accepté.",
        "skills": ["Power Apps", "Power BI", "Power Platform"],
        "languages": [],
        "url": "https://example.org/offre/1",
        "extra": {"text_language": "fr"},
        "experience_min_years": 0,
    }
    values.update(overrides)
    values.setdefault("content_hash", norm.sha(values["title"], values.get("description")))
    values.setdefault("fingerprint", norm.fingerprint(values["title"], values["company"], values["city"]))
    job = Job(**values)
    db.add(job)
    db.commit()
    return job
