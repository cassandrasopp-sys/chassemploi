"""Application FastAPI de ChassEmploi."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.routes import agent, applications, auth, cv, home, insights, jobs
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.base import Base, SessionLocal, engine
from app.services import pipeline

logger = logging.getLogger(__name__)
settings = get_settings()
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging(settings.log_level)
    if settings.environment != "production":
        # En développement et en test, le schéma est créé à la volée ;
        # en production il est géré exclusivement par les migrations Alembic.
        Base.metadata.create_all(engine)
    with SessionLocal() as db:
        interrupted = pipeline.mark_interrupted(db)
        if interrupted:
            logger.info("%s exécution(s) interrompue(s) clôturée(s) au démarrage.", interrupted)
    yield


app = FastAPI(
    title="ChassEmploi API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.environment != "production" else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.environment != "production" else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # Protection CSRF : toute requête modifiante doit porter un en-tête personnalisé, qu'un
    # formulaire ou une page tierce ne peut pas ajouter sans préflight CORS (refusé hors origines autorisées).
    if (
        request.url.path.startswith("/api/")
        and request.method not in SAFE_METHODS
        and request.headers.get("x-requested-with") != "ChassEmploi"
    ):
        return JSONResponse({"detail": "En-tête X-Requested-With manquant."}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/api/health", tags=["système"])
def health() -> dict[str, object]:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "ai_configured": settings.ai_configured, "environment": settings.environment}


for module in (auth, home, jobs, agent, applications, cv, insights):
    app.include_router(module.router, prefix="/api")

# En production, l'API peut servir le frontend compilé (image Docker unique) ;
# en développement, Vite sert l'interface et relaie /api vers ce serveur.
_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (_FRONTEND_DIST / path).resolve()
        if path and candidate.is_file() and _FRONTEND_DIST in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_FRONTEND_DIST / "index.html")
