"""France Travail — API officielle « Offres d'emploi v2 » (OAuth2 client credentials).

Accès : compte gratuit sur francetravail.io, application abonnée à l'API
« Offres d'emploi v2 ». Sans identifiants, le connecteur se déclare indisponible.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import datetime

from app.connectors.base import Connector, ConnectorError, HttpClient, RawJob, SearchQuery

SEARCH_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
PAGE_SIZE = 150  # maximum autorisé par l'API (paramètre `range`)


class FranceTravailConnector(Connector):
    key = "france_travail"
    label = "France Travail"
    homepage = "https://francetravail.io/data/api/offres-emploi"
    description = "API officielle des offres d'emploi en France (clé gratuite requise)."
    requires_credentials = True

    def availability(self, query: SearchQuery | None = None) -> tuple[bool, str]:
        if not (self.settings.france_travail_client_id and self.settings.france_travail_client_secret):
            return False, "Identifiants manquants : FRANCE_TRAVAIL_CLIENT_ID et FRANCE_TRAVAIL_CLIENT_SECRET."
        if query and "FR" not in query.countries:
            return False, "La France ne fait pas partie des pays ciblés."
        return True, "Identifiants configurés."

    def _token(self, http: HttpClient) -> str:
        response = http.request(
            "POST",
            self.settings.france_travail_token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.settings.france_travail_client_id,
                "client_secret": self.settings.france_travail_client_secret,
                "scope": "api_offresdemploiv2 o2dsoffre",
            },
        )
        if response.status_code != 200:
            raise ConnectorError(f"Authentification France Travail refusée (HTTP {response.status_code}).")
        return str(response.json()["access_token"])

    def fetch(self, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        headers = {"Authorization": f"Bearer {self._token(http)}"}
        seen: set[str] = set()
        for keyword in query.keywords:
            start = 0
            while start < query.max_per_source:
                response = http.request(
                    "GET",
                    SEARCH_URL,
                    headers=headers,
                    params={
                        "motsCles": keyword,
                        "typeContrat": "CDI,CDD",
                        "publieeDepuis": 31,
                        "sort": 1,
                        "range": f"{start}-{start + PAGE_SIZE - 1}",
                    },
                )
                if response.status_code == 204:
                    break
                if response.status_code not in (200, 206):
                    raise ConnectorError(f"Recherche France Travail : HTTP {response.status_code}.")
                results = response.json().get("resultats", [])
                for item in results:
                    if item["id"] not in seen:
                        seen.add(item["id"])
                        yield self._map(item)
                # 206 = résultat partiel, d'autres pages existent.
                if response.status_code == 200 or len(results) < PAGE_SIZE:
                    break
                start += PAGE_SIZE

    def _map(self, item: dict) -> RawJob:
        place = item.get("lieuTravail") or {}
        company = (item.get("entreprise") or {}).get("nom")
        salary = item.get("salaire") or {}
        contact = item.get("contact") or {}
        origin = item.get("origineOffre") or {}
        exp_min: int | None = None
        if item.get("experienceExige") == "D":
            exp_min = 0
        elif item.get("experienceExige") == "E" and (
            match := re.search(r"(\d+)\s*an", (item.get("experienceLibelle") or "").lower())
        ):
            exp_min = int(match.group(1))
        languages = [
            {
                "language": lang.get("libelle"),
                "level": None,
                "required": lang.get("exigence") == "E",
                "evidence": "Champ structuré France Travail",
            }
            for lang in item.get("langues") or []
        ]
        return RawJob(
            source=self.key,
            external_id=str(item["id"]),
            title=item.get("intitule", "").strip(),
            url=origin.get("urlOrigine")
            or f"https://candidat.francetravail.fr/offres/recherche/detail/{item['id']}",
            company=company,
            country="FR",
            # « 75 - PARIS 09 » → « Paris 09 »
            city=re.sub(r"^\d{2,3}\s*-\s*", "", place.get("libelle") or "").title() or None,
            contract_raw=item.get("typeContratLibelle") or item.get("typeContrat"),
            salary_raw=salary.get("libelle"),
            experience_raw=item.get("experienceLibelle"),
            experience_min_years=exp_min,
            description=item.get("description"),
            apply_url=contact.get("urlPostulation"),
            published_at=_parse_date(item.get("dateCreation")),
            languages=languages or None,
            extra={
                "contact": {
                    "name": contact.get("nom"),
                    "email": contact.get("courriel") if "@" in (contact.get("courriel") or "") else None,
                    "details": contact.get("coordonnees1"),
                },
                "source_skills": [
                    c.get("libelle") for c in item.get("competences") or [] if c.get("libelle")
                ],
                "salary_comment": salary.get("commentaire"),
                "experience_requirement": item.get("experienceExige"),
            },
        )


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
