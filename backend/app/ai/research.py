"""Recherches web sourcées : contacts recruteurs et réputation d'employeur.

Deux temps : (1) Claude cherche avec l'outil de recherche web ; (2) la note est
convertie en structure. Une vérification serveur écarte ensuite tout élément
dont l'URL source ne figure pas parmi les résultats réellement renvoyés par la
recherche, et toute adresse email absente de la note — garde-fou contre les
informations inventées.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.ai import prompts
from app.ai.client import research, structured
from app.ai.schemas import CompanyReputation, ContactSearchResult
from app.models import Job

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").split("#")[0].lower()


def _sources_block(sources: list[dict[str, str]]) -> str:
    return json.dumps(sources, ensure_ascii=False, indent=1)


def find_contacts(job: Job) -> dict[str, Any]:
    question = (
        f"Offre : « {job.title} » chez {job.company or 'entreprise non précisée'} "
        f"({job.city or 'ville non précisée'}, {job.country or 'pays non précisé'}).\n"
        f"URL de l'annonce : {job.url}\n\n"
        "Trouve la page carrières officielle de l'entreprise, un éventuel contact RH officiel publié, et les "
        "recruteurs ou responsables du recrutement identifiables publiquement pour ce type de poste."
    )
    note, sources, model = research(system=prompts.CONTACT_SEARCH_SYSTEM, user=question)
    if not sources:
        return {
            "contacts": [],
            "summary": note or "Aucune source exploitable trouvée.",
            "sources": [],
            "model": model,
        }
    extracted, _ = structured(
        ContactSearchResult,
        system=prompts.CONTACT_EXTRACT_SYSTEM,
        user=f"<note>\n{note}\n</note>\n\n<sources>\n{_sources_block(sources)}\n</sources>",
        effort="low",
    )
    known_urls = {_normalize_url(s["url"]) for s in sources}
    emails_in_note = {e.lower() for e in _EMAIL.findall(note)}
    contacts = []
    for contact in extracted.contacts:
        if _normalize_url(contact.source_url) not in known_urls:
            continue  # source non vérifiable : contact écarté
        item = contact.model_dump()
        if item["email"] and item["email"].lower() not in emails_in_note:
            item["email"] = ""
        if item["url"] and _normalize_url(item["url"]) not in known_urls:
            item["url"] = ""
        if item["name"] or item["email"] or item["url"] or item["kind"] == "careers_page":
            contacts.append(item)
    return {"contacts": contacts, "summary": extracted.summary, "sources": sources, "model": model}


def company_reputation(company: str, country: str | None) -> dict[str, Any]:
    question = (
        f"Employeur : {company}{f' (pays : {country})' if country else ''}.\n"
        "Rassemble des informations publiques utiles à une candidate : activité et taille, actualité récente, "
        "conditions de travail, avis et témoignages de salariés publiés publiquement."
    )
    note, sources, model = research(system=prompts.REPUTATION_SEARCH_SYSTEM, user=question, max_searches=8)
    if not sources:
        return {
            "available": False,
            "overview": note or "Aucune source exploitable trouvée.",
            "sources": [],
            "model": model,
        }
    extracted, _ = structured(
        CompanyReputation,
        system=prompts.REPUTATION_EXTRACT_SYSTEM,
        user=f"<note>\n{note}\n</note>\n\n<sources>\n{_sources_block(sources)}\n</sources>",
        effort="low",
    )
    known_urls = {_normalize_url(s["url"]) for s in sources}

    def verified(statements: list[Any]) -> list[dict[str, Any]]:
        return [s.model_dump() for s in statements if _normalize_url(s.source_url) in known_urls]

    return {
        "available": True,
        "overview": extracted.overview,
        "statements": verified(extracted.statements),
        "working_conditions": verified(extracted.working_conditions),
        "caveats": extracted.caveats,
        "sources": sources,
        "model": model,
        "prompt_version": prompts.REPUTATION_VERSION,
    }
