"""Environnement de démonstration isolé : base SQLite séparée, données fictives identifiées.

Usage (depuis `backend/`) :

    python scripts/demo.py seed   # (re)crée data/demo.db avec un jeu de données fictif
    python scripts/demo.py serve  # lance l'API sur le port 8001, branchée sur data/demo.db

Garanties :
- la base de démonstration est un fichier distinct (`data/demo.db`) : la base réelle n'est
  jamais lue ni modifiée, et aucun compte existant ne reçoit de données fictives ;
- toutes les entreprises fictives portent le préfixe « Démo — » et les offres pointent vers
  `example.org` ;
- l'IA et les sources externes sont désactivées : rien ne sort de la machine.
- ses sessions sont signées par une clé propre et portent un autre nom de cookie : une
  session de démonstration n'est jamais acceptée par l'application réelle, et se connecter
  à la démo ne déconnecte pas de l'application réelle.

Sert aux captures d'écran et à la revue visuelle des graphiques avec des valeurs non nulles.
Identifiants du compte de démonstration : voir `DEMO_EMAIL` / `DEMO_PASSWORD` ci-dessous
(valables uniquement sur cette base locale).
"""

from __future__ import annotations

import os
import random
import secrets
import sys
from datetime import timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEMO_DB = BACKEND_DIR / "data" / "demo.db"
DEMO_EMAIL = "demo@example.org"
DEMO_PASSWORD = "demonstration-locale"

# La configuration est lue à l'import de `app` : l'environnement est donc fixé avant.
os.environ.update(
    DATABASE_URL=f"sqlite:///{DEMO_DB.as_posix()}",
    STORAGE_DIR=str(BACKEND_DIR / "data" / "demo-storage"),
    ANTHROPIC_API_KEY="",
    FRANCE_TRAVAIL_CLIENT_ID="",
    ADZUNA_APP_ID="",
    ENVIRONMENT="development",
    # Clé tirée à chaque lancement : les sessions de démo ne valent que pour ce processus.
    SECRET_KEY=secrets.token_urlsafe(48),
    SESSION_COOKIE_NAME="ce_demo_session",
)
sys.path.insert(0, str(BACKEND_DIR))

ROLES = [
    ("Consultante Power Platform junior", ["Power Platform", "Power Apps", "Power BI"]),
    ("Data Analyst", ["Power BI", "SQL", "Data"]),
    ("Business Analyst IT", ["Analyse fonctionnelle", "Agile", "Gestion de projet"]),
    ("Cheffe de projet IT junior", ["Gestion de projet", "Agile", "Jira"]),
    ("Ingénieure digitalisation", ["Transformation digitale", "Automatisation des processus", "SharePoint"]),
    ("PMO junior", ["Gestion de projet", "Excel", "Power BI"]),
    ("BI Analyst", ["Business Intelligence", "Power BI", "DAX"]),
    ("Ingénieure IoT", ["IoT", "Python", "Systèmes embarqués"]),
]
PLACES = [("FR", "Marseille"), ("FR", "Paris"), ("FR", "Lyon"), ("FR", "Toulouse"), ("FR", "Nantes"), ("FR", "Paris"),
          ("BE", "Bruxelles"), ("BE", "Namur"), ("LU", "Luxembourg"), ("CH", "Genève")]  # fmt: skip
COMPANIES = [
    "Atelier Nord",
    "Maison Azur",
    "Lumen Conseil",
    "Orbite Data",
    "Quai 12",
    "Studio Cassis",
    "Hexa Rail",
]


def seed() -> None:
    from app.core.time import utcnow
    from app.db.base import Base, SessionLocal, engine
    from app.models import Application, ApplicationEvent, CoverLetter, CVVersion, Job
    from app.services import accounts, cv_files, scoring
    from app.services import normalization as norm

    rng = random.Random(2026)  # graine fixe : le jeu de données est reproductible
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    now = utcnow()
    with SessionLocal() as db:
        user = accounts.create_user(db, DEMO_EMAIL, DEMO_PASSWORD, "Camille Démo")
        user.profile.location = "Marseille"
        user.profile.experiences = [{**user.profile.experiences[0], "start": "09/2023", "end": "08/2026"}]
        db.commit()

        jobs: list[Job] = []
        for index in range(46):
            title, skills = ROLES[index % len(ROLES)]
            country, city = PLACES[index % len(PLACES)]
            company = f"Démo — {COMPANIES[index % len(COMPANIES)]}"
            low = high = None
            if rng.random() < 0.62:  # une partie des annonces ne publie pas de salaire, comme en réalité
                base = {"FR": 37000, "BE": 39000, "LU": 52000, "CH": 78000}[country]
                low = base + rng.randrange(-4, 9) * 1000
                high = low + rng.choice([0, 3000, 5000, 8000])
            description = f"Poste en CDI. Missions : {', '.join(skills)}. Français courant. Débutant accepté."
            job = Job(
                source="demo", external_id=f"demo-{index}", title=f"{title} (H/F)", company=company, country=country,
                city=city, contract_type="cdi" if index % 9 else "cdd", work_mode=rng.choice(["hybrid", "hybrid", None]),
                salary_min=low, salary_max=high or None, salary_currency="EUR" if low else None,
                salary_period="year" if low else None, salary_annual_eur_min=low,
                salary_annual_eur_max=high if high and high != low else None,
                salary_raw=f"{low} à {high} € brut annuel" if low else None, experience_min_years=index % 3,
                skills=skills, description=description, url=f"https://example.org/demo/offre-{index}",
                languages=[], extra={"text_language": "fr", "demo": True},
                published_at=now - timedelta(days=rng.randrange(1, 50)), collected_at=now - timedelta(days=rng.randrange(0, 20)),
                content_hash=norm.sha("demo", index), fingerprint=norm.fingerprint(f"{title} {index}", company, city),
            )  # fmt: skip
            db.add(job)
            jobs.append(job)
        db.commit()
        scoring.score_all(db, user.id, user.profile, user.criteria)

        version = CVVersion(
            user_id=user.id,
            title="CV — démonstration",
            content=cv_files.content_from_profile(user, user.profile),
        )
        letter = CoverLetter(
            user_id=user.id,
            title="Lettre — démonstration",
            content="Madame, Monsieur,\n\n(Texte de démonstration.)",
        )
        db.add_all([version, letter])
        db.commit()

        def application(job: Job, status: str, sent_days: int | None, **fields) -> Application:
            app = Application(user_id=user.id, job_id=job.id, title=job.title, company=job.company, country=job.country,
                              city=job.city, url=job.url, status=status, created_at=now - timedelta(days=(sent_days or 2) + 3),
                              **fields)  # fmt: skip
            if sent_days is not None:
                app.sent_at, app.sent_confirmation = now - timedelta(days=sent_days), "user_declared"
            db.add(app)
            return app

        def status_event(app: Application, to: str, days_ago: float) -> None:
            app.events.append(
                ApplicationEvent(
                    kind="status", label=to, payload={"to": to}, occurred_at=now - timedelta(days=days_ago)
                )
            )

        # 14 candidatures envoyées sur 12 semaines, avec des issues variées lues dans l'historique.
        plan = [(80, "rejected", 71), (74, "sent", None), (66, "interview", 58), (61, "rejected", 49), (55, "sent", None),
                (47, "technical_test", 40), (41, "sent", None), (36, "offer", 22), (30, "rejected", 24), (24, "interview", 15),
                (17, "sent", None), (11, "sent", None), (6, "sent", None), (2, "sent", None)]  # fmt: skip
        for index, (sent_days, status, response_days) in enumerate(plan):
            app = application(
                jobs[index], status, sent_days, cv_version_id=version.id, cover_letter_id=letter.id
            )
            status_event(app, "sent", sent_days)
            if response_days is not None:
                first = "interview" if status in ("technical_test", "offer") else status
                status_event(app, first, response_days)
                if status != first:
                    status_event(app, status, max(response_days - 6, 1))
            if index == 1:
                app.events.append(
                    ApplicationEvent(kind="acknowledgement", label="Accusé de réception automatique")
                )
            if index == 9:
                app.events.append(
                    ApplicationEvent(
                        kind="interview",
                        label="Entretien RH (visio)",
                        scheduled_for=now + timedelta(days=2, hours=3),
                    )
                )
            if index == 5:
                app.events.append(
                    ApplicationEvent(
                        kind="interview", label="Restitution du test", scheduled_for=now + timedelta(days=9)
                    )
                )
            if index == 4:
                app.next_followup_at = now - timedelta(days=1)
            if index == 6:
                app.events.append(
                    ApplicationEvent(
                        kind="followup", label="Relancer la RH", scheduled_for=now - timedelta(hours=5)
                    )
                )
        application(
            jobs[20], "preparing", None, cv_version_id=version.id
        )  # dossier incomplet : lettre manquante
        application(jobs[21], "preparing", None)
        application(jobs[22], "to_review", None)
        db.commit()
    print(f"Base de démonstration créée : {DEMO_DB}")
    print(f"Compte : {DEMO_EMAIL} / {DEMO_PASSWORD} (fictif, local uniquement)")


def serve() -> None:
    import uvicorn

    if not DEMO_DB.exists():
        seed()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8001)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "seed":
        seed()
    elif command == "serve":
        serve()
    else:
        print(__doc__)
        sys.exit(2)
