"""Sources à recherche par mots-clés : Adzuna (clé gratuite), Le Forem (open data), Arbeitnow."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

from app.connectors.base import Connector, HttpClient, RawJob, SearchQuery
from app.connectors.france_travail import _parse_date

ADZUNA_COUNTRIES = {"FR", "BE", "CH", "DE", "NL", "AT", "IT", "ES", "PL", "GB"}


class AdzunaConnector(Connector):
    """API officielle Adzuna (developer.adzuna.com) — couvre notamment FR, BE et CH, pas le Luxembourg."""

    key = "adzuna"
    label = "Adzuna"
    homepage = "https://developer.adzuna.com/"
    description = "Agrégateur avec API officielle (clé gratuite) : France, Belgique, Suisse…"
    requires_credentials = True

    def availability(self, query: SearchQuery | None = None) -> tuple[bool, str]:
        if not (self.settings.adzuna_app_id and self.settings.adzuna_app_key):
            return False, "Identifiants manquants : ADZUNA_APP_ID et ADZUNA_APP_KEY."
        if query and not ADZUNA_COUNTRIES.intersection(query.countries):
            return False, "Aucun pays ciblé n'est couvert par Adzuna."
        return True, "Identifiants configurés."

    def fetch(self, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        """Offres de chaque couple (mot-clé, pays), servies à tour de rôle.

        La collecte plafonne le nombre d'offres lues par source. Parcourir les pays puis les
        mots-clés l'un après l'autre réservait tout le plafond au premier pays et aux premiers
        mots-clés (la France n'était jamais atteinte, ni les mots-clés de fin de liste). Chaque
        recherche fournit donc une offre à son tour : tous les mots-clés et tous les pays sont
        représentés, dans l'ordre des critères (priorité).
        """
        seen: set[str] = set()
        countries = [country for country in query.countries if country in ADZUNA_COUNTRIES]
        streams = [
            self._search(country, keyword, http, seen) for keyword in query.keywords for country in countries
        ]
        while streams:
            for stream in list(streams):
                job = next(stream, None)
                if job is None:
                    streams.remove(stream)
                else:
                    yield job

    def _search(self, country: str, keyword: str, http: HttpClient, seen: set[str]) -> Iterator[RawJob]:
        """Une recherche Adzuna (jusqu'à 3 pages), interrogée seulement quand une offre est demandée."""
        for page in range(1, 4):
            data = http.get_json(
                f"https://api.adzuna.com/v1/api/jobs/{country.lower()}/search/{page}",
                params={
                    "app_id": self.settings.adzuna_app_id,
                    "app_key": self.settings.adzuna_app_key,
                    "what": keyword,
                    "results_per_page": 50,
                    "max_days_old": 30,
                    "sort_by": "date",
                },
            )
            results = data.get("results", [])
            for item in results:
                if str(item["id"]) not in seen:
                    seen.add(str(item["id"]))
                    yield self._map(item, country)
            if len(results) < 50:
                break

    def _map(self, item: dict, country: str) -> RawJob:
        area = (item.get("location") or {}).get("area") or []
        # Adzuna estime parfois le salaire (`salary_is_predicted`) : une estimation
        # n'est jamais enregistrée comme salaire proposé par l'employeur.
        predicted = str(item.get("salary_is_predicted", "0")) == "1"
        contract = " ".join(filter(None, [item.get("contract_type"), item.get("contract_time")]))
        return RawJob(
            source=self.key,
            external_id=str(item["id"]),
            title=(item.get("title") or "").strip(),
            url=item.get("redirect_url", ""),
            company=(item.get("company") or {}).get("display_name"),
            country=country,
            city=area[-1] if len(area) > 1 else None,
            contract_raw=contract or None,
            salary_min=None if predicted else item.get("salary_min"),
            salary_max=None if predicted else item.get("salary_max"),
            salary_currency=None
            if predicted
            else ("CHF" if country == "CH" else "GBP" if country == "GB" else "EUR"),
            salary_period=None if predicted else "year",
            description=item.get("description"),
            published_at=_parse_date(item.get("created")),
            extra={
                "description_truncated": True,
                "salary_estimate": {
                    "min": item.get("salary_min"),
                    "max": item.get("salary_max"),
                    "by": "Adzuna",
                }
                if predicted and item.get("salary_min")
                else None,
            },
        )


class ForemConnector(Connector):
    """Le Forem (Wallonie) — jeu de données ouvert publié sur l'Open Data Wallonie-Bruxelles.

    Le jeu de données ne contient pas le texte des annonces : seuls l'intitulé et les
    champs structurés sont disponibles, le lien renvoie vers l'annonce complète.
    """

    key = "forem"
    label = "Le Forem"
    homepage = "https://www.odwb.be/explore/dataset/offres-d-emploi-forem/"
    description = "Offres du service public wallon de l'emploi (open data, sans clé)."
    API = "https://www.odwb.be/api/explore/v2.1/catalog/datasets/offres-d-emploi-forem/records"

    def availability(self, query: SearchQuery | None = None) -> tuple[bool, str]:
        if query and "BE" not in query.countries:
            return False, "La Belgique ne fait pas partie des pays ciblés."
        return True, "Open data public, aucune clé requise."

    def fetch(self, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        seen: set[str] = set()
        for keyword in query.keywords:
            offset = 0
            while offset < query.max_per_source:
                safe_keyword = keyword.replace('"', " ")
                data = http.get_json(
                    self.API,
                    params={
                        "where": f'search(titreoffre, "{safe_keyword}")',
                        "limit": 100,
                        "offset": offset,
                        "order_by": "datedebutdiffusion desc",
                    },
                )
                results = data.get("results", [])
                for item in results:
                    ref = str(item.get("numerooffreforem"))
                    if ref not in seen:
                        seen.add(ref)
                        yield self._map(item)
                if len(results) < 100:
                    break
                offset += 100

    def _map(self, item: dict) -> RawJob:
        cities = item.get("lieuxtravaillocalite") or []
        languages = [
            {"language": name, "level": None, "required": True, "evidence": "Champ structuré Le Forem"}
            for name in item.get("langues") or []
        ]
        published = item.get("datedebutdiffusion")
        return RawJob(
            source=self.key,
            external_id=str(item["numerooffreforem"]),
            title=(item.get("titreoffre") or "").strip(),
            url=item.get("url")
            or f"https://www.leforem.be/recherche-offres/offre-detail/{item['numerooffreforem']}",
            company=item.get("nomemployeur"),
            country="BE",
            city=cities[0].title() if cities else None,
            contract_raw=item.get("typecontrat"),
            experience_raw=item.get("experiencerequise"),
            description=None,
            published_at=datetime.fromisoformat(published).replace(tzinfo=UTC) if published else None,
            languages=languages or None,
            extra={
                "work_time": item.get("regimetravail"),
                "education": item.get("niveauxetudes"),
                "sector": item.get("secteurs"),
                "expires_on": item.get("datefindiffusion"),
                "description_unavailable": True,
            },
        )


class ArbeitnowConnector(Connector):
    """Arbeitnow — API publique gratuite, surtout germanophone ; désactivée par défaut."""

    key = "arbeitnow"
    label = "Arbeitnow"
    homepage = "https://www.arbeitnow.com/api/job-board-api"
    description = "Tableau d'offres européen à API publique (majoritairement Allemagne)."
    strict_country = True

    def fetch(self, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        for page in range(1, 4):
            data = http.get_json("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
            for item in data.get("data", []):
                if not query.is_relevant(item.get("title", "")):
                    continue
                yield RawJob(
                    source=self.key,
                    external_id=item["slug"],
                    title=item.get("title", "").strip(),
                    url=item.get("url", ""),
                    company=item.get("company_name"),
                    city=item.get("location"),
                    work_mode="remote" if item.get("remote") else None,
                    contract_raw=", ".join(item.get("job_types") or []) or None,
                    description=item.get("description"),
                    published_at=datetime.fromtimestamp(item["created_at"], UTC)
                    if item.get("created_at")
                    else None,
                    extra={"location_raw": item.get("location"), "tags": item.get("tags")},
                )
            if not (data.get("links") or {}).get("next"):
                break
