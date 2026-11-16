"""Recruiter Finder sans IA : contacts présents dans l'annonce et liens officiels dérivés.

Rien n'est deviné : une adresse email n'est retenue que si elle figure dans
l'annonce ou dans les champs de contact publiés par la source.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote_plus, urlparse

from app.models import Job

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ATS_HOSTS = ("greenhouse.io", "lever.co", "smartrecruiters.com", "recruitee.com", "francetravail.fr",
              "adzuna", "leforem.be", "arbeitnow.com", "linkedin.com", "indeed.")  # fmt: skip


def contacts_from_posting(job: Job) -> list[dict[str, Any]]:
    """Contacts extraits tels quels de l'annonce (confiance élevée : c'est l'employeur qui les publie)."""
    contacts: list[dict[str, Any]] = []
    source_contact = (job.extra or {}).get("contact") or {}
    seen: set[str] = set()
    if source_contact.get("email") or source_contact.get("name"):
        email = (source_contact.get("email") or "").strip() or None
        if email:
            seen.add(email.lower())
        contacts.append({
            "kind": "person" if source_contact.get("name") else "hr_email",
            "name": source_contact.get("name"), "role": "Contact indiqué dans l'annonce", "email": email,
            "url": None, "source_label": f"Champ contact de l'annonce ({job.source})", "source_url": job.url,
            "confidence": "high", "origin": "posting",
        })  # fmt: skip
    for email in _EMAIL.findall(job.description or ""):
        cleaned = email.strip(".").lower()
        if cleaned in seen or cleaned.endswith((".png", ".jpg")):
            continue
        seen.add(cleaned)
        contacts.append({
            "kind": "hr_email", "name": None, "role": "Adresse citée dans le texte de l'annonce", "email": cleaned,
            "url": None, "source_label": "Texte de l'annonce", "source_url": job.url, "confidence": "high",
            "origin": "posting",
        })  # fmt: skip
    return contacts


def derived_links(job: Job) -> list[dict[str, Any]]:
    """Liens utiles construits sans collecte : page de l'annonce et recherches LinkedIn à ouvrir soi-même."""
    links: list[dict[str, Any]] = []
    host = urlparse(job.url).netloc.lower()
    if host and not any(marker in host for marker in _ATS_HOSTS):
        links.append({
            "kind": "careers_page", "name": None, "role": "Site de l'employeur (domaine de l'annonce)", "email": None,
            "url": f"https://{host}", "source_label": "Domaine de l'URL de l'annonce", "source_url": job.url,
            "confidence": "medium", "origin": "derived",
        })  # fmt: skip
    if job.company:
        for label, keywords in (("Recruteurs", "recruteur OR \"talent acquisition\" OR RH"),
                                ("Managers du métier", job.title.split("(")[0].strip()[:60])):  # fmt: skip
            query = quote_plus(f"{job.company} {keywords}")
            links.append({
                "kind": "linkedin_search", "name": None, "role": f"Recherche LinkedIn — {label}", "email": None,
                "url": f"https://www.linkedin.com/search/results/people/?keywords={query}",
                "source_label": "Lien de recherche à ouvrir dans votre session LinkedIn (aucune donnée collectée)",
                "source_url": None, "confidence": "low", "origin": "derived",
            })  # fmt: skip
    return links
