# Carte du projet

## Dossiers

| Dossier | Rôle |
|---|---|
| `backend/app/core` | Configuration lue dans l'environnement, sécurité (mots de passe, jetons de session), journalisation sans données personnelles, limitation de débit |
| `backend/app/db` | Moteur SQLAlchemy, session par requête, type de date toujours en UTC |
| `backend/app/models` | Tables : compte et critères, offres et correspondances, candidatures et documents, exécutions de l'agent |
| `backend/app/connectors` | Un connecteur par source d'offres, derrière un contrat commun ; registre et liste des sources non intégrées |
| `backend/app/services` | Logique métier : normalisation, collecte, scoring, **indicateurs (`kpi.py`)**, pipeline de l'agent, CV, notifications, comptes |
| `backend/app/ai` | Client Claude, prompts versionnés, schémas de sortie, analyse d'offres, recherche web sourcée, coach |
| `backend/app/api` | Routes HTTP, dépendances (session, propriété des ressources), sérialisation |
| `backend/app/workers` | Processus planifié qui fait tourner l'agent en continu |
| `backend/alembic` | Migrations du schéma |
| `backend/scripts` | Environnement de démonstration isolé, génération de `docs/kpi.md` |
| `backend/tests` | Tests du backend |
| `frontend/src/lib` | Client HTTP, types, hooks de données, thème, registre d'images, utilitaires |
| `frontend/src/components/ui` | Design system : primitives, modales, états, graphiques, visuels |
| `frontend/src/components/layout` | Coque de l'application, navigation, sélecteur de thème, état de l'agent |
| `frontend/src/components/jobs` | Cartes d'offre |
| `frontend/src/pages` | Un fichier par écran, chargé à la demande |
| `frontend/public/images` | Photographies sous licence libre (voir `docs/images.md`) |
| `backend/app/assets/fonts` | Police CMU du modèle de CV « LaTeX classique » (licence OFL, voir `docs/cv.md`) |
| `docs` | Documentation |

Sens des dépendances côté serveur : `api → services → models`, `services → connectors`, `services → ai`. Les connecteurs et la couche IA n'importent jamais les routes.

## De la recherche à la candidature

```
Critères ──▶ Collecte ──▶ Normalisation ──▶ Filtres impératifs ──▶ Score ──▶ Analyse IA ──▶ Alertes
                                                                     │
                                                    Fiche d'offre ◀──┘──▶ Dossier ──▶ Envoi déclaré ──▶ Suivi
```

| Étape | Ce qui se passe | Code |
|---|---|---|
| 1. Critères | Pays, contrats, seuils de salaire, métiers visés, mots-clés, pondérations | `models/user.py`, `services/defaults.py` |
| 2. Collecte | Chaque source activée et disponible est interrogée ; une source non configurée est ignorée et tracée | `services/collector.py`, `connectors/` |
| 3. Normalisation | Pays, contrat, expérience, langues, compétences, salaire annualisé en euros. Une information absente reste vide | `services/normalization.py` |
| 4. Déduplication | Clé source + identifiant ; même annonce sur deux sources rattachée par empreinte | `services/collector.py` |
| 5. Filtres impératifs | Pays, contrat, métiers exclus, expérience minimale explicite. Une offre écartée garde son motif | `services/scoring.py` (`hard_filters`) |
| 6. Score | Six dimensions pondérées, résultat déterministe et expliqué | `services/scoring.py` (`score_job`) |
| 7. Analyse IA | Facultative, sur les meilleures offres, mise en cache par empreinte | `ai/job_analysis.py` |
| 8. Alertes | Une notification par offre atteignant le seuil d'alerte | `services/notifications.py` |
| 9. Dossier | CV, lettre, lien officiel ; checklist explicite | `api/routes/applications.py`, `services/kpi.py` |
| 10. Envoi | Fait par l'utilisatrice sur le site de l'employeur, puis déclaré avec confirmation | `api/routes/applications.py` |
| 11. Suivi | Historique des statuts, relances, entretiens ; indicateurs par cohorte | `services/kpi.py` |

Les étapes 2 à 8 forment le pipeline de l'agent (`services/pipeline.py`), lancé à la main ou par le worker. Il est idempotent : le relancer après une interruption ne crée aucun doublon.

## Lancer

Prérequis : Python 3.12 ou plus, Node 22 ou plus. Commandes depuis la racine du projet.

```bash
# API — http://127.0.0.1:8000
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m uvicorn app.main:app --reload

# Interface — http://localhost:5173
cd frontend
npm install
npm run dev

# Agent planifié (facultatif)
cd backend
.venv/Scripts/python -m app.workers.main
```

Sous Linux ou macOS, remplacer `.venv/Scripts/python` par `.venv/bin/python`.

### Environnement de démonstration

Base séparée, données fictives identifiées (« Démo — … »), aucune écriture dans la base réelle.

```bash
cd backend
.venv/Scripts/python scripts/demo.py seed     # (re)crée data/demo.db
.venv/Scripts/python scripts/demo.py serve    # API de démonstration, port 8001

cd frontend
npm run dev:demo                               # interface, port 5174
```

Le compte de démonstration est indiqué en tête de `backend/scripts/demo.py`.

## Configurer

Toute la configuration passe par des variables d'environnement, décrites dans `.env.example`. Copier ce fichier en `.env` à la racine ; `.env` est ignoré par git.

| Variable | Effet si absente |
|---|---|
| `SECRET_KEY` | En développement, une clé locale est générée ; en production, le démarrage échoue |
| `ANTHROPIC_API_KEY` | Les fonctions IA répondent « non configurée » ; le score heuristique reste disponible |
| `FRANCE_TRAVAIL_CLIENT_ID`, `FRANCE_TRAVAIL_CLIENT_SECRET` | La source France Travail est ignorée |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | La source Adzuna est ignorée |
| `DATABASE_URL` | SQLite local dans `backend/data` |
| `SMTP_*` | Pas d'alerte par email ; les notifications restent dans l'application |

## Tester

```bash
cd backend
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m mypy app
.venv/Scripts/python -m pytest

cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Les tests n'appellent ni les sources d'offres ni l'API Claude : les réponses HTTP sont simulées au format réel de chaque source, et les appels IA sont remplacés par des doublures.

## Diagnostiquer

| Symptôme | Où regarder |
|---|---|
| Aucune offre après une collecte | Paramètres › Agent : détail par source (lues, nouvelles, hors périmètre, message d'erreur) |
| Une source est « ignorée » | Paramètres › Sources : raison affichée (identifiants manquants, pays non ciblé, aucune entreprise suivie) |
| « Fonction IA non configurée » | `ANTHROPIC_API_KEY` absente du `.env`, ou API non redémarrée après l'ajout |
| « Le compte Anthropic n'a pas de crédit » | Console Anthropic, rubrique facturation |
| Collecte bloquée « en cours » | Marquée « interrompue » automatiquement après 20 minutes sans signe de vie |
| L'agent ne tourne pas tout seul | Le worker n'est pas lancé : l'en-tête indique « Worker non détecté » |
| Un compteur de l'accueil surprend | Survoler le compteur, ou lire sa définition dans `docs/kpi.md` |
| État de l'API | `GET /api/health` ; documentation interactive sur `/api/docs` hors production |

Les journaux de l'API et du worker sortent sur la sortie standard, sans adresse email ni jeton.

## Limites connues

- Les offres collectées à ce jour ne publient presque aucun salaire : la distribution des salaires et le respect du seuil restent vides tant que France Travail ou Adzuna ne sont pas configurés.
- Le montant des propositions d'embauche n'est pas enregistré : seul leur nombre est suivi.
- Les réponses sont déduites des changements de statut. Une réponse reçue sans changement de statut n'est pas comptée.
- Un entretien annulé doit être supprimé de l'agenda : il n'existe pas d'état « annulé ».
- Aucune source de logos d'entreprise n'est branchée ; des monogrammes les remplacent.
- La candidature par API officielle n'est pas disponible : ces API exigent une clé délivrée par l'employeur.
- PostgreSQL et l'image Docker sont couverts par la CI, pas par une exécution locale.
- La limitation de débit est en mémoire : elle ne vaut que pour une seule instance de l'API.
