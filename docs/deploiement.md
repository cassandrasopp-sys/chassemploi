# Déploiement et exploitation

## Ce qu'il faut héberger

| Service | Rôle | Commande |
|---|---|---|
| `api` | API et interface compilée | `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| `worker` | Agent planifié (processus permanent) | `python -m app.workers.main` |
| PostgreSQL | Données | Géré (Supabase, Neon…) ou conteneur `db` |
| Volume | Fichiers importés (`STORAGE_DIR`) | Disque persistant partagé par `api` et `worker` |

Le worker doit tourner en permanence : c'est lui qui rend l'agent autonome. Un hébergement « serverless » qui s'endort ne convient pas pour ce service.

## Option 1 — Serveur avec Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
docker compose logs -f api worker
```

Placez un proxy HTTPS devant le port 8000 (Caddy, Traefik, nginx) et passez `COOKIE_SECURE=true`.

## Option 2 — Plateforme gérée + Supabase

1. Créer un projet Supabase et copier la chaîne de connexion PostgreSQL dans `DATABASE_URL`.
2. Sur une plateforme acceptant les services permanents (Railway, Render, Fly.io…), créer **deux services** à partir de `backend/Dockerfile` : un service web (commande par défaut) et un service worker (`python -m app.workers.main`).
3. Attacher le même volume persistant aux deux services, monté sur `/data/storage`.
4. Renseigner les variables de `.env.example`, avec `COOKIE_SECURE=true`.

## Après le premier démarrage

1. Créer votre compte sur `/inscription`.
2. Passer `ALLOW_REGISTRATION=false` et redémarrer : l'instance est alors fermée.
3. Renseigner les identifiants de sources et la clé Anthropic souhaités.

## Supervision

- `GET /api/health` : état de l'API et de la base (utilisé par le healthcheck Docker).
- Paramètres > Agent : historique des exécutions, source par source, et présence du worker.
- Journaux sur la sortie standard, sans donnée personnelle (adresses email et jetons masqués).
- Une collecte en échec crée une notification dans l'application.

## Sauvegardes

Le service `backup` du `docker-compose.yml` exporte la base chaque jour et conserve sept jours. Restauration :

```bash
docker compose exec -T db pg_restore -U chassemploi -d chassemploi --clean < chassemploi-AAAA-MM-JJ.dump
```

Pensez à sauvegarder aussi le volume `storage` (CV importés). Avec Supabase, les sauvegardes de la base sont gérées par le service.

## Migrations

```bash
cd backend
alembic revision --autogenerate -m "description"   # après modification des modèles
alembic upgrade head
```

## Reprise après interruption

Au démarrage, toute exécution restée « en cours » sans signe de vie depuis vingt minutes est marquée « interrompue ». La collecte suivante reprend sans doublon : offres, scores et analyses déjà calculés sont reconnus par leurs empreintes.
