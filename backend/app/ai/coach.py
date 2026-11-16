"""Coach IA : conversation en streaming avec outils de consultation des données de l'utilisatrice.

Autonomie contrôlée : les outils sont en lecture seule, bornés au compte courant,
et la boucle est limitée en nombre d'itérations. Le coach ne peut ni candidater ni
modifier le profil.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai import prompts
from app.ai.client import AIError, AIUnavailable, cached_system, get_client, request_options, translate_error
from app.core.config import get_settings
from app.models import Application, CoachConversation, CoachMessage, Job, JobMatch, User

logger = logging.getLogger(__name__)
MAX_TOOL_ROUNDS = 6


class SearchOffersInput(BaseModel):
    query: str = ""
    country: str = ""
    only_favorites: bool = False


class GetOfferInput(BaseModel):
    offer_id: int


class EmptyInput(BaseModel):
    pass


def _tool(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        # Les entrées sont diffusées au fil de l'eau ; elles sont validées par Pydantic avant exécution.
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


TOOLS = [
    _tool(
        "get_profile",
        "Retourne le profil professionnel et les critères de recherche de la candidate.",
        {},
        [],
    ),
    _tool(
        "search_offers",
        "Recherche parmi les offres collectées et éligibles, triées par score de compatibilité décroissant. "
        "Retourne au plus 10 offres avec identifiant, intitulé, entreprise, lieu, score et salaire.",
        {
            "query": {
                "type": "string",
                "description": "Mots recherchés dans l'intitulé ou l'entreprise ; vide pour toutes.",
            },
            "country": {"type": "string", "description": "Code pays ISO-2 (FR, BE, LU, CH) ou vide."},
            "only_favorites": {"type": "boolean", "description": "Limiter aux offres mises en favori."},
        },
        [],
    ),
    _tool(
        "get_offer",
        "Retourne le détail d'une offre (texte de l'annonce, exigences, analyse de compatibilité) par identifiant.",
        {"offer_id": {"type": "integer", "description": "Identifiant de l'offre, obtenu via search_offers."}},
        ["offer_id"],
    ),
    _tool(
        "list_applications",
        "Liste les candidatures de la candidate avec leur statut et leurs échéances.",
        {},
        [],
    ),
    _tool(
        "get_salary_stats",
        "Statistiques des salaires annuels (en euros) relevés dans les offres collectées, par pays. "
        "Uniquement des données réellement publiées dans les annonces.",
        {},
        [],
    ),
]
_INPUT_MODELS: dict[str, type[BaseModel]] = {
    "get_profile": EmptyInput,
    "search_offers": SearchOffersInput,
    "get_offer": GetOfferInput,
    "list_applications": EmptyInput,
    "get_salary_stats": EmptyInput,
}


def _offer_summary(match: JobMatch) -> dict[str, Any]:
    job = match.job
    return {
        "id": job.id,
        "intitule": job.title,
        "entreprise": job.company,
        "lieu": ", ".join(filter(None, [job.city, job.country])),
        "contrat": job.contract_type,
        "score": match.score,
        "score_source": "ia" if match.ai_status == "done" else "heuristique",
        "salaire_annuel_eur": [job.salary_annual_eur_min, job.salary_annual_eur_max],
        "favori": match.is_favorite,
    }


def execute_tool(db: Session, user: User, name: str, raw_input: Any) -> str:
    model = _INPUT_MODELS.get(name)
    if model is None:
        raise ValueError(f"Outil inconnu : {name}")
    args = model.model_validate(raw_input)
    if name == "get_profile":
        return prompts.profile_block(user.profile, user.criteria)
    if isinstance(args, SearchOffersInput):
        stmt = (
            select(JobMatch).join(Job, Job.id == JobMatch.job_id)
            .where(JobMatch.user_id == user.id, JobMatch.eligible.is_(True), Job.status != "expired")
            .order_by(JobMatch.score.desc()).limit(10)
        )  # fmt: skip
        if args.query.strip():
            like = f"%{args.query.strip()}%"
            stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like)))
        if args.country.strip():
            stmt = stmt.where(Job.country == args.country.strip().upper())
        if args.only_favorites:
            stmt = stmt.where(JobMatch.is_favorite.is_(True))
        return json.dumps([_offer_summary(m) for m in db.scalars(stmt)], ensure_ascii=False)
    if isinstance(args, GetOfferInput):
        match = db.scalar(
            select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == args.offer_id)
        )
        if match is None:
            return "Offre introuvable pour cette candidate."
        job = match.job
        return json.dumps(
            {
                **_offer_summary(match),
                "url": job.url,
                "eligible": match.eligible,
                "motifs_exclusion": match.exclusion_reasons,
                "competences_detectees": job.skills,
                "langues": job.languages,
                "experience": job.experience_raw,
                "analyse": match.ai_result or match.breakdown,
                "annonce": (job.description or "Texte non fourni par la source.")[:8000],
            },
            ensure_ascii=False,
        )
    if name == "list_applications":
        apps = db.scalars(
            select(Application).where(Application.user_id == user.id).order_by(Application.updated_at.desc())
        )
        return json.dumps(
            [
                {
                    "id": a.id, "intitule": a.title, "entreprise": a.company, "statut": a.status,
                    "envoyee_le": a.sent_at.date().isoformat() if a.sent_at else None,
                    "prochaine_relance": a.next_followup_at.date().isoformat() if a.next_followup_at else None,
                }
                for a in apps
            ],
            ensure_ascii=False,
        )  # fmt: skip
    rows = db.execute(
        select(Job.country, func.count(), func.min(Job.salary_annual_eur_min), func.avg(Job.salary_annual_eur_min),
               func.max(func.coalesce(Job.salary_annual_eur_max, Job.salary_annual_eur_min)))
        .where(Job.salary_annual_eur_min.is_not(None), Job.duplicate_of_id.is_(None))
        .group_by(Job.country)
    ).all()  # fmt: skip
    return json.dumps(
        [
            {"pays": r[0], "offres_avec_salaire": r[1], "min": r[2], "moyenne": round(r[3]), "max": r[4]}
            for r in rows
        ],
        ensure_ascii=False,
    )


def _history(conversation: CoachConversation) -> list[dict[str, Any]]:
    """Historique rejoué à l'identique (blocs de réflexion et d'outils compris), sans réécriture."""
    return [message for stored in conversation.messages for message in stored.api_content]


def run_turn(
    db: Session, user: User, conversation: CoachConversation, text: str, context: str | None = None
) -> Iterator[dict[str, Any]]:
    """Exécute un tour de conversation et produit des événements pour le flux SSE."""
    try:
        client = get_client()
    except AIUnavailable:
        yield {"type": "error", "message": "Le Coach IA nécessite une clé API Anthropic (ANTHROPIC_API_KEY)."}
        return

    user_content = f"{context}\n\n{text}" if context else text
    history = _history(conversation)
    db.add(CoachMessage(conversation_id=conversation.id, role="user", text=text,
                        api_content=[{"role": "user", "content": user_content}]))  # fmt: skip
    if not conversation.messages:
        conversation.title = text.strip()[:80] or conversation.title
    db.commit()

    turn: list[dict[str, Any]] = []  # messages produits pendant ce tour (assistant + résultats d'outils)
    final_text: list[str] = []
    model_used = None
    options = request_options()
    try:
        for _ in range(MAX_TOOL_ROUNDS):
            params: dict[str, Any] = {
                **options,
                "max_tokens": 32000,
                "system": cached_system(prompts.COACH_SYSTEM),
                "tools": TOOLS,
                "messages": [*history, {"role": "user", "content": user_content}, *turn],
                "output_config": {"effort": get_settings().ai_effort},
            }
            with client.beta.messages.stream(**params) as stream:
                for event in stream:
                    if event.type == "text":
                        final_text.append(event.text)
                        yield {"type": "delta", "text": event.text}
                message = stream.get_final_message()
            model_used = message.model
            turn.append({"role": "assistant", "content": [block.to_dict() for block in message.content]})
            tool_uses = [b for b in message.content if b.type == "tool_use"]
            if message.stop_reason == "refusal":
                yield {"type": "error", "message": "Le modèle a décliné cette demande."}
                break
            if not tool_uses:
                break
            if message.stop_reason == "max_tokens":
                # Entrée d'outil tronquée : elle peut sembler valide, on ne l'exécute pas.
                raise AIError("Réponse tronquée pendant un appel d'outil.")
            results = []
            for block in tool_uses:
                yield {"type": "tool", "name": block.name}
                try:
                    content, is_error = execute_tool(db, user, block.name, block.input), False
                except (ValidationError, ValueError) as exc:
                    content, is_error = f"Entrée invalide : {exc}", True
                results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error}
                )
            # Tous les résultats d'un même tour partent dans un seul message utilisateur.
            turn.append({"role": "user", "content": results})
            final_text.append("\n\n")
    except Exception as exc:  # noqa: BLE001 — traduit en message utilisateur
        error = translate_error(exc)
        yield {"type": "error", "message": str(error)}
        # Un tour interrompu n'est pas enregistré : l'historique reste cohérent pour l'API.
        return

    db.add(CoachMessage(conversation_id=conversation.id, role="assistant", text="".join(final_text).strip(),
                        api_content=turn, model=model_used))  # fmt: skip
    db.commit()
    yield {"type": "done", "model": model_used}
