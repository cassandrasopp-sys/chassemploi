# ChassEmploi

**Trouver. Analyser. Candidater. Évoluer.**

Plateforme de recherche d'emploi et de préparation de candidatures : un agent collecte les offres auprès de sources officielles, applique vos contraintes impératives, calcule un score de compatibilité expliqué, et vous aide à préparer CV, lettres et prises de contact — sans jamais candidater à votre place.

## Ce que fait l'application

| Module | Fonction | Dépendances externes |
|---|---|---|
| Collecte multi-sources | Connecteurs indépendants, normalisation, déduplication, expiration, historique | Selon la source (voir plus bas) |
| Filtres et scoring | Contraintes impératives (pays, contrat, métiers exclus, expérience) puis score sur 100 en 6 dimensions pondérables | Aucune |
| Analyse IA | Analyse sémantique des offres, mise en cache par empreinte (offre + profil + prompt) | Clé Anthropic |
| CV Studio | Import PDF/DOCX, contrôle ATS déterministe, versions, 3 modèles, export PDF/DOCX | Aucune |
| CV Studio (IA) | Structuration du CV, adaptation à une offre avec validation modification par modification, lettres | Clé Anthropic |
| Recruiter Finder | Contacts publiés dans l'annonce, site employeur, liens de recherche LinkedIn | Aucune |
| Recruiter Finder (IA) | Recherche web sourcée et messages de prise de contact | Clé Anthropic |
| Apply Center | Dossier de candidature, préremplissage, suivi tableau / Kanban / calendrier | Aucune |
| Analyse du marché | Salaires publiés, niveaux de prix Eurostat, taux BCE, réputation d'entreprise sourcée (IA) | Eurostat et BCE (publics) |
| Coach IA | Conversation en streaming avec outils de lecture sur vos données | Clé Anthropic |
| Accueil | Recherche, quatre compteurs d'action, prochaine étape, sélection d'offres, destinations illustrées | Aucune |
| Ma progression | Indicateurs par cohorte, graphiques avec tableau de données, qualité des opportunités | Aucune |
| Thèmes | Jour, Nuit ou Système, mémorisé par appareil et synchronisé avec le compte | Aucune |
| Agent planifié | Worker qui exécute collecte, scoring, analyse et alertes en continu | Aucune |

Sans clé Anthropic, l'application reste pleinement utilisable avec le score heuristique ; chaque fonction IA affiche alors « non configurée » au lieu d'un résultat.

## Démarrage rapide (développement)

Prérequis : Python 3.12+, Node 22+.

```bash
# API (http://127.0.0.1:8000) — SQLite local, schéma créé automatiquement
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"      # Linux/macOS : .venv/bin/python
.venv/Scripts/python -m uvicorn app.main:app --reload

# Interface (http://localhost:5173) — dans un second terminal
cd frontend
npm install
npm run dev

# Agent planifié (facultatif en développement) — dans un troisième terminal
cd backend
.venv/Scripts/python -m app.workers.main
```

Créez votre compte sur `http://localhost:5173/inscription`, puis lancez une collecte depuis l'accueil.

> Sous Windows, placez le projet dans un dossier au chemin court (par exemple `C:\dev\chassemploi`) : au-delà de 260 caractères, Python ne peut plus charger ses bibliothèques natives.

## Production (Docker)

```bash
cp .env.example .env        # renseigner SECRET_KEY et POSTGRES_PASSWORD au minimum
docker compose up -d --build
```

La pile démarre PostgreSQL, l'API (qui sert aussi l'interface sur le port 8000), le worker planifié et une sauvegarde quotidienne de la base. Les migrations Alembic sont appliquées au démarrage de l'API. Détails et hébergeurs : [docs/deploiement.md](docs/deploiement.md).

## Configuration externe

Tout se règle par variables d'environnement, documentées dans [.env.example](.env.example).

| Variable | Rôle | Où l'obtenir |
|---|---|---|
| `SECRET_KEY` | Signature des sessions (obligatoire en production) | À générer |
| `ANTHROPIC_API_KEY` | Active toutes les fonctions IA | console.anthropic.com |
| `FRANCE_TRAVAIL_CLIENT_ID` / `_SECRET` | Offres France Travail | francetravail.io (gratuit) |
| `ADZUNA_APP_ID` / `_KEY` | Offres Adzuna (FR, BE, CH) | developer.adzuna.com (gratuit) |
| `DATABASE_URL` | PostgreSQL ou Supabase | Votre hébergeur |
| `SMTP_*` | Alertes par email | Votre fournisseur |

## Sources d'offres

| Source | Accès | État |
|---|---|---|
| Le Forem | Open data ODWB, sans clé | Opérationnelle |
| Greenhouse, Lever, SmartRecruiters, Recruitee | API publiques des pages carrières, sans clé | Opérationnelles (liste d'entreprises à suivre dans Paramètres) |
| France Travail | API officielle v2, OAuth2 | Prête, identifiants requis |
| Adzuna | API officielle | Prête, identifiants requis |
| Arbeitnow | API publique | Disponible, désactivée par défaut (surtout Allemagne) |
| LinkedIn, Indeed, APEC, Welcome to the Jungle, EURES, Moovijob, jobs.lu, Actiris, VDAB | Pas d'accès automatisé autorisé | Non intégrées : ajout manuel d'une offre par son lien |

Les raisons détaillées figurent dans l'interface (Paramètres > Sources) et dans [docs/architecture.md](docs/architecture.md).

## Qualité

```bash
cd backend && python -m ruff format --check . && python -m ruff check . && python -m mypy app && python -m pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

La CI GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) exécute ces contrôles, rejoue les tests sur PostgreSQL avec les migrations, et construit l'image Docker.

## Limites connues

- **Candidature par API officielle (mode 3)** : aucune intégration active. Les API de soumission de Greenhouse, Lever et consorts exigent une clé délivrée par l'employeur. L'interface l'indique ; l'envoi se fait sur le formulaire officiel, puis vous le déclarez.
- **Le Forem** ne publie pas le texte des annonces dans son jeu de données : le score repose sur l'intitulé et les champs structurés.
- **Fiscalité** : aucune estimation calculée ; l'application renvoie vers les simulateurs officiels.
- **Fonctions IA** : l'analyse d'offre, le coach, la génération de lettre et la recherche web de recruteurs ont été exécutés contre l'API réelle. L'adaptation de CV, la structuration d'un CV importé, les messages aux recruteurs et la réputation d'entreprise ne sont couverts que par des tests avec doublures.

## Documentation

- [Carte du projet, lancement, tests, diagnostic](docs/carte-du-projet.md)
- [Indicateurs : formules, populations, périodes](docs/kpi.md)
- [CV : modèle LaTeX, projets, usages par pays](docs/cv.md)
- [Interface : thèmes, navigation, graphiques](docs/design.md)
- [Images : origine, droits, ressources à fournir](docs/images.md)
- [Architecture et décisions techniques](docs/architecture.md)
- [Déploiement et exploitation](docs/deploiement.md)
- [Sécurité et RGPD](docs/securite.md)
