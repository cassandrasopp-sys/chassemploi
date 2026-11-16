"""Accès unique à l'API Claude (SDK officiel `anthropic`).

- La clé n'existe que côté serveur ; sans clé, toute fonction IA lève
  `AIUnavailable` et l'interface affiche « IA non configurée » — jamais de
  résultat simulé.
- Sorties structurées validées par Pydantic (`messages.parse`).
- Les refus de sécurité du modèle sont gérés explicitement ; le repli côté
  serveur (`fallbacks="default"`) est activé pour les modèles qui le proposent.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Modèles pour lesquels l'API accepte le repli serveur en cas de refus.
_FALLBACK_MODELS = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")
WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search"}


class AIUnavailable(Exception):
    """Aucune clé API configurée."""


class AIError(Exception):
    """Échec d'un appel IA, avec un message présentable à l'utilisatrice."""


class AIRefused(AIError):
    """Le modèle a décliné la demande (stop_reason = refusal)."""


@lru_cache
def get_client() -> anthropic.Anthropic:
    settings = get_settings()
    if not settings.ai_configured:
        raise AIUnavailable("ANTHROPIC_API_KEY n'est pas configurée.")
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=3, timeout=300.0)


def request_options() -> dict[str, Any]:
    """Paramètres communs : modèle, effort, repli serveur."""
    settings = get_settings()
    options: dict[str, Any] = {"model": settings.anthropic_model}
    if settings.anthropic_model.startswith(_FALLBACK_MODELS):
        options["betas"] = [FALLBACK_BETA]
        options["fallbacks"] = "default"
    return options


def cached_system(text: str) -> list[dict[str, Any]]:
    """Prompt système stable placé en tête et mis en cache (préfixe identique entre appels)."""
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def translate_error(exc: Exception) -> AIError:
    """Convertit une exception du SDK en message clair, du plus spécifique au plus général."""
    if isinstance(exc, AIError):
        return exc
    if isinstance(exc, anthropic.AuthenticationError):
        return AIError("Clé API Anthropic invalide ou révoquée.")
    if isinstance(exc, anthropic.PermissionDeniedError):
        return AIError("La clé API n'a pas accès à ce modèle ou à cette fonctionnalité.")
    if isinstance(exc, anthropic.NotFoundError):
        return AIError(f"Modèle introuvable : {get_settings().anthropic_model}.")
    if isinstance(exc, anthropic.RateLimitError):
        return AIError("Limite de débit de l'API atteinte. Réessayez dans quelques minutes.")
    if isinstance(exc, anthropic.BadRequestError):
        # Cas fréquent à la première utilisation : clé valide mais compte sans crédit.
        if "credit balance" in str(exc.message).lower():
            return AIError(
                "Le compte Anthropic n'a pas de crédit : ajoutez-en dans la console (Plans & Billing), puis réessayez."
            )
        logger.error("Requête IA rejetée : %s", exc.message)
        return AIError("Requête refusée par l'API Claude (voir les journaux serveur).")
    if isinstance(exc, anthropic.APIStatusError):
        return AIError(f"Erreur de l'API Claude (HTTP {exc.status_code}).")
    if isinstance(exc, anthropic.APIConnectionError):
        return AIError("Impossible de joindre l'API Claude (réseau).")
    logger.exception("Erreur IA inattendue")
    return AIError("Erreur inattendue pendant l'analyse IA.")


def check_stop(message: Any) -> None:
    if message.stop_reason == "refusal":
        raise AIRefused("Le modèle a décliné cette demande.")
    if message.stop_reason == "max_tokens":
        raise AIError("Réponse tronquée (limite de longueur atteinte).")


def structured[T: BaseModel](
    output_model: type[T], *, system: str, user: str, effort: str | None = None
) -> tuple[T, str]:
    """Appel à sortie structurée. Retourne (objet validé, modèle ayant répondu)."""
    client = get_client()
    # Paramètres assemblés dans un dict : le SDK les valide à l'exécution (TypedDict côté typage).
    params: dict[str, Any] = {
        **request_options(),
        "max_tokens": 16000,
        "system": cached_system(system),
        "messages": [{"role": "user", "content": user}],
        "output_config": {"effort": effort or get_settings().ai_effort},
    }
    try:
        message = client.beta.messages.parse(output_format=output_model, **params)
    except Exception as exc:  # noqa: BLE001 — traduit ci-dessous en erreur typée
        raise translate_error(exc) from exc
    check_stop(message)
    if message.parsed_output is None:
        raise AIError("Réponse du modèle non conforme au format attendu.")
    return message.parsed_output, message.model


def research(*, system: str, user: str, max_searches: int = 6) -> tuple[str, list[dict[str, str]], str]:
    """Recherche web par Claude (outil serveur). Retourne (synthèse, sources consultées, modèle).

    Les sources sont les résultats réellement renvoyés par l'outil de recherche :
    elles servent ensuite à vérifier que tout lien cité existe bien dans la recherche.
    """
    client = get_client()
    options = request_options()
    messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
    sources: dict[str, str] = {}
    text_parts: list[str] = []
    model = options["model"]
    try:
        for _ in range(6):
            params: dict[str, Any] = {
                **options,
                "max_tokens": 32000,
                "system": cached_system(system),
                "messages": messages,
                "tools": [{**WEB_SEARCH_TOOL, "max_uses": max_searches}],
                "output_config": {"effort": get_settings().ai_effort},
            }
            with client.beta.messages.stream(**params) as stream:
                message = stream.get_final_message()
            model = message.model
            for block in message.content:
                if block.type == "text":
                    text_parts.append(block.text)
                elif block.type == "web_search_tool_result" and isinstance(block.content, list):
                    # En cas d'erreur de l'outil, `content` est un objet d'erreur et non une liste.
                    for result in block.content:
                        sources[result.url] = result.title or result.url
            if message.stop_reason != "pause_turn":
                check_stop(message)
                break
            # Tour suspendu par l'outil serveur : on renvoie le contenu tel quel pour reprendre.
            messages.append({"role": "assistant", "content": message.content})
    except Exception as exc:  # noqa: BLE001
        raise translate_error(exc) from exc
    return "".join(text_parts).strip(), [{"url": u, "title": t} for u, t in sources.items()], model
