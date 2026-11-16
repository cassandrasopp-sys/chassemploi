# Architecture

## Vue d'ensemble

```
Navigateur ──▶ Frontend React (Vite) ──/api──▶ API FastAPI ──▶ PostgreSQL (SQLite en local)
                                                  │  ▲
                                                  ▼  │
                         Worker planifié ──▶ Pipeline de l'agent ──▶ Sources d'offres (API officielles)
                                                  │
                                                  ├──▶ API Claude (analyse, CV, recherche web, coach)
                                                  └──▶ Eurostat, BCE (données publiques)
```

Monorepo :

```
backend/
  app/
    core/        configuration, sécurité, journalisation, limitation de débit
    db/          moteur SQLAlchemy, session, types
    models/      tables (utilisateur, offres, candidatures, système)
    connectors/  un module par famille de sources, contrat commun dans base.py
    services/    logique métier : normalisation, collecte, scoring, pipeline, CV, notifications, RGPD
    ai/          client Claude, prompts versionnés, schémas de sortie, analyse, recherche, coach
    api/         routes HTTP (présentation), sérialisation, dépendances
    workers/     processus planifié
  alembic/       migrations
  tests/
frontend/
  src/
    lib/         client HTTP, types, hooks de données, utilitaires
    components/  design system (ui/), mise en page (layout/), composants métier
    pages/       un fichier par écran, chargé à la demande
docs/  .github/workflows/  docker-compose.yml  .env.example
```

Sens des dépendances : `api → services → models`, `services → connectors`, `services → ai`. Les connecteurs et la couche IA n'importent jamais les routes.

## Décisions structurantes

**SQLAlchemy synchrone.** Les routes sont des fonctions synchrones exécutées dans le pool de threads de FastAPI. Le trafic est celui d'une application personnelle ; le gain d'un pilote asynchrone ne justifie pas la complexité, et le même code sert au worker.

**SQLite en local, PostgreSQL en production.** Le code n'utilise que du SQL portable. Les tests tournent sur SQLite en local et sont rejoués sur PostgreSQL en CI.

**Pas de file de tâches distribuée.** APScheduler dans un processus `worker` dédié, avec état en base (`task_runs`). Les tâches sont peu nombreuses, longues et idempotentes ; Celery et Redis n'apporteraient que de l'exploitation supplémentaire. Si le volume l'exigeait, `pipeline.run_pipeline(run_id)` est déjà une unité de travail autonome qu'une file pourrait consommer.

**Session par cookie httpOnly.** Jeton JWT signé, inaccessible au JavaScript, `SameSite=Lax`, plus un en-tête `X-Requested-With` exigé sur toute requête modifiante (anti-CSRF). Chaque compte porte un `token_version` : changer de mot de passe invalide toutes les sessions.

**Tailwind v4 avec jetons sémantiques.** Les composants n'utilisent que `bg-surface`, `text-muted`, `border-line`… définis par variables CSS ; le thème clair ou sombre change les variables, pas les composants.

## Collecte

Chaque connecteur hérite de `Connector` et produit des `RawJob`. Le client HTTP partagé gère délai entre requêtes, tentatives avec backoff sur 429 et 5xx, et ne divulgue jamais une URL complète dans un message d'erreur (les clés d'API y figurent parfois).

`collector.ingest` normalise ensuite chaque offre :

1. pays et ville, à partir des indices fournis ;
2. filtre de périmètre : pays connu hors cible ⇒ écartée ; pays inconnu ⇒ écartée pour les sources multi-pays ;
3. contrat, expérience, langues, compétences, salaire — **une information absente reste vide** ;
4. salaire annualisé et converti en euros au taux BCE du jour ;
5. insertion ou mise à jour par clé `(source, identifiant externe)` ; une offre inchangée (même empreinte de contenu) n'est pas réécrite ;
6. rattachement des doublons inter-sources par empreinte (intitulé, entreprise, ville).

Une offre absente de sa source depuis trois jours passe « expirée ». La vérification des liens confirme par HTTP ; seuls 404 et 410 marquent une expiration.

## Scoring

`scoring.hard_filters` applique d'abord les contraintes impératives et renvoie des motifs lisibles. `scoring.score_job` calcule ensuite six dimensions (compétences, expérience, métier, langues, contrat et localisation, salaire), pondérées par l'utilisatrice. Le résultat est déterministe et reproductible.

Chaque correspondance stocke l'empreinte `(contenu de l'offre, profil, critères, version du barème)` : rien n'est recalculé tant que rien n'a changé.

## IA

- **Client** (`ai/client.py`) : SDK officiel, sorties structurées validées par Pydantic, cache de prompt sur le préfixe stable, gestion explicite des refus, repli serveur activé pour les modèles qui le proposent.
- **Prompts versionnés** (`ai/prompts.py`) : chaque résultat enregistre le modèle, la version du prompt, la date et les critères utilisés.
- **Maîtrise des coûts** : seules les offres éligibles au-dessus d'un seuil heuristique sont analysées, dans la limite d'un budget par exécution, et jamais deux fois pour la même empreinte.
- **Recherche web** (`ai/research.py`) : la note de recherche est structurée dans un second appel, puis le serveur écarte tout élément dont l'URL source ne figure pas parmi les résultats réellement renvoyés par l'outil de recherche, et toute adresse email absente de la note.
- **Coach** (`ai/coach.py`) : boucle d'outils bornée, outils en lecture seule limités au compte courant, entrées validées avant exécution, historique rejoué à l'identique.

## Sources non intégrées

LinkedIn, Indeed, APEC, Welcome to the Jungle, EURES, Moovijob, jobs.lu et Actiris n'offrent pas d'API publique de recherche utilisable par un particulier, ou interdisent la collecte automatisée. VDAB ouvre son API sur demande d'accès partenaire. Aucun contournement n'est implémenté : ces offres s'ajoutent à la main par leur lien, et bénéficient alors du même scoring.

## Ajouter un connecteur

1. Créer une classe héritant de `Connector` (ou `BoardConnector` pour une page carrière par entreprise).
2. Implémenter `availability` et `fetch`.
3. L'ajouter à `CONNECTOR_CLASSES` dans `connectors/registry.py` et à `enabled_sources` dans `services/defaults.py`.
4. Écrire un test avec `httpx.MockTransport` reproduisant une réponse réelle de la source.
