"""Contrat commun des connecteurs de sources d'offres.

Chaque connecteur est indépendant : il gère son authentification, sa pagination
et le format de sa source, puis produit des `RawJob` homogènes. Le client HTTP
partagé applique délais, tentatives avec backoff et limitation de débit.
"""

from __future__ import annotations

import logging
import random
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class RawJob:
    """Offre telle que fournie par une source, avant enrichissement.

    Seuls `source`, `external_id`, `title` et `url` sont obligatoires ; un
    connecteur ne renseigne que ce que sa source publie réellement.
    """

    source: str
    external_id: str
    title: str
    url: str
    company: str | None = None
    country: str | None = None
    city: str | None = None
    work_mode: str | None = None
    contract_raw: str | None = None
    salary_raw: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    experience_raw: str | None = None
    experience_min_years: int | None = None
    experience_max_years: int | None = None
    description: str | None = None
    apply_url: str | None = None
    published_at: datetime | None = None
    # Exigences linguistiques structurées quand la source les fournit (sinon déduites du texte).
    languages: list[dict[str, Any]] | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchQuery:
    keywords: list[str]
    countries: list[str]  # codes ISO-2 ciblés
    boards: dict[str, list[str]] = field(default_factory=dict)
    max_per_source: int = 400
    # Pré-filtre large sur l'intitulé pour les tableaux d'entreprise, qui publient tous
    # les métiers (vente, finance…) : évite de stocker et d'analyser des offres hors sujet.
    relevance_pattern: re.Pattern[str] | None = None

    def is_relevant(self, title: str) -> bool:
        if self.relevance_pattern is None:
            return True
        from app.services.normalization import fold

        return bool(self.relevance_pattern.search(fold(title)))


class ConnectorError(Exception):
    """Erreur exploitable par l'historique de collecte (message lisible, sans secret)."""


class HttpClient:
    """Client HTTP avec tentatives, backoff exponentiel et intervalle minimal entre requêtes."""

    def __init__(
        self, settings: Settings, *, min_interval: float = 0.25, transport: httpx.BaseTransport | None = None
    ):
        self._client = httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.http_user_agent, "Accept": "application/json"},
            follow_redirects=True,
            transport=transport,
        )
        self._min_interval = min_interval
        self._last_request = 0.0
        self.max_attempts = 3
        # Multiplicateur du backoff ; mis à 0 dans les tests pour ne pas attendre.
        self.backoff_factor = 1.0

    def close(self) -> None:
        self._client.close()

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            wait = self._min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            try:
                response = self._client.request(method, url, **kwargs)
            except httpx.HTTPError as exc:
                last_error = exc
            else:
                # 429 et 5xx sont transitoires ; les autres 4xx ne se corrigent pas en réessayant.
                if response.status_code != 429 and response.status_code < 500:
                    return response
                last_error = ConnectorError(f"HTTP {response.status_code}")
                retry_after = response.headers.get("retry-after", "")
                if retry_after.isdigit() and attempt < self.max_attempts:
                    time.sleep(min(int(retry_after), 30))
                    continue
            if attempt < self.max_attempts:
                time.sleep(min(2**attempt + random.uniform(0, 0.5), 20) * self.backoff_factor)
        raise ConnectorError(
            f"Échec après {self.max_attempts} tentatives : {type(last_error).__name__}: {last_error}"
        )

    def get_json(self, url: str, **kwargs: Any) -> Any:
        response = self.request("GET", url, **kwargs)
        if response.status_code >= 400:
            raise ConnectorError(f"HTTP {response.status_code} sur {httpx.URL(url).host}")
        try:
            return response.json()
        except ValueError as exc:
            raise ConnectorError("Réponse non JSON") from exc


class Connector(ABC):
    key: str
    label: str
    homepage: str
    description: str
    requires_credentials: bool = False
    # Les connecteurs « board » interrogent une liste d'entreprises configurée par l'utilisatrice.
    uses_boards: bool = False
    # Source multi-pays sans filtre serveur : les offres au pays indéterminé sont écartées,
    # la contrainte de localisation ne pouvant pas être vérifiée.
    strict_country: bool = False

    def __init__(self, settings: Settings):
        self.settings = settings

    def availability(self, query: SearchQuery | None = None) -> tuple[bool, str]:
        """(disponible, explication). Un connecteur non configuré est ignoré, jamais simulé."""
        return True, "Source publique, aucune clé requise."

    @abstractmethod
    def fetch(self, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        """Produit les offres ; lève ConnectorError en cas d'échec global."""
