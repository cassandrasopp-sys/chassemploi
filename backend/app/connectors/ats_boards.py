"""ATS à interface publique documentée : Greenhouse, Lever, SmartRecruiters, Recruitee.

Ces éditeurs exposent officiellement les offres des pages carrières de leurs
clients via des API JSON publiques en lecture. On interroge uniquement les
entreprises listées dans Paramètres > Sources (identifiant de leur page carrière).
Une entreprise en erreur (identifiant invalide, page fermée) n'interrompt pas les autres.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from datetime import UTC, datetime

from app.connectors.base import Connector, ConnectorError, HttpClient, RawJob, SearchQuery
from app.connectors.france_travail import _parse_date

logger = logging.getLogger(__name__)
_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")


class BoardConnector(Connector):
    uses_boards = True
    strict_country = True

    def availability(self, query: SearchQuery | None = None) -> tuple[bool, str]:
        if query is not None and not query.boards.get(self.key):
            return (
                False,
                "Aucune entreprise suivie : ajoutez des identifiants de page carrière dans Paramètres.",
            )
        return True, "API publique en lecture, aucune clé requise."

    def fetch(self, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        failures: list[str] = []
        boards = [b for b in query.boards.get(self.key, []) if _SLUG.match(b)]
        for board in boards:
            try:
                yield from self.fetch_board(board, query, http)
            except (ConnectorError, KeyError, TypeError, ValueError) as exc:
                logger.warning("%s : échec pour le tableau %s (%s)", self.key, board, exc)
                failures.append(board)
        # Échec global seulement si aucune entreprise n'a répondu.
        if boards and len(failures) == len(boards):
            raise ConnectorError(f"Aucun tableau accessible ({', '.join(failures)}).")
        self.failed_boards = failures

    def fetch_board(self, board: str, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        raise NotImplementedError


class GreenhouseConnector(BoardConnector):
    key = "greenhouse"
    label = "Greenhouse"
    homepage = "https://developers.greenhouse.io/job-board.html"
    description = "Pages carrières hébergées par Greenhouse (Job Board API publique)."

    def fetch_board(self, board: str, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        data = http.get_json(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"}
        )
        for item in data.get("jobs", []):
            if not query.is_relevant(item.get("title", "")):
                continue
            location = (item.get("location") or {}).get("name")
            offices = [o.get("location") for o in item.get("offices") or [] if o.get("location")]
            yield RawJob(
                source=self.key,
                external_id=f"{board}:{item['id']}",
                title=item.get("title", "").strip(),
                url=item.get("absolute_url", ""),
                company=item.get("company_name") or board,
                city=location,
                description=item.get("content"),
                published_at=_parse_date(item.get("first_published") or item.get("updated_at")),
                extra={
                    "board": board,
                    "ats_job_id": item["id"],
                    "location_raw": location,
                    "location_hints": offices,
                    "departments": [d.get("name") for d in item.get("departments") or []],
                },
            )


class LeverConnector(BoardConnector):
    key = "lever"
    label = "Lever"
    homepage = "https://github.com/lever/postings-api"
    description = "Pages carrières hébergées par Lever (Postings API publique)."

    def fetch_board(self, board: str, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        data = http.get_json(f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"})
        for item in data:
            if not query.is_relevant(item.get("text", "")):
                continue
            categories = item.get("categories") or {}
            sections = "\n\n".join(
                f"{s.get('text', '')}\n{s.get('content', '')}" for s in item.get("lists") or []
            )
            salary = item.get("salaryRange") or {}
            period = {"per-year-salary": "year", "per-month-salary": "month", "per-hour-wage": "hour"}.get(
                salary.get("interval", "")
            )
            workplace = {"remote": "remote", "hybrid": "hybrid", "on-site": "onsite"}.get(
                item.get("workplaceType", "")
            )
            yield RawJob(
                source=self.key,
                external_id=f"{board}:{item['id']}",
                title=item.get("text", "").strip(),
                url=item.get("hostedUrl", ""),
                apply_url=item.get("applyUrl"),
                company=board,
                country=item.get("country"),
                city=categories.get("location"),
                work_mode=workplace,
                contract_raw=categories.get("commitment"),
                salary_min=salary.get("min") if period else None,
                salary_max=salary.get("max") if period else None,
                salary_currency=salary.get("currency") if period else None,
                salary_period=period,
                description="\n\n".join(
                    filter(None, [item.get("description"), sections, item.get("additional")])
                ),
                published_at=datetime.fromtimestamp(item["createdAt"] / 1000, UTC)
                if item.get("createdAt")
                else None,
                extra={
                    "board": board,
                    "ats_job_id": item["id"],
                    "location_raw": categories.get("location"),
                    "company_is_slug": True,
                },  # fmt: skip
            )


class SmartRecruitersConnector(BoardConnector):
    key = "smartrecruiters"
    label = "SmartRecruiters"
    homepage = "https://developers.smartrecruiters.com/docs/posting-api"
    description = "Pages carrières hébergées par SmartRecruiters (Posting API publique)."
    API = "https://api.smartrecruiters.com/v1/companies"
    # Un appel de détail par offre : plafond par entreprise et par exécution pour rester raisonnable.
    MAX_DETAILS_PER_BOARD = 150

    def fetch_board(self, board: str, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        count = 0
        # L'API filtre par pays côté serveur : on ne parcourt que les pays ciblés.
        for country in query.countries:
            offset = 0
            while count < self.MAX_DETAILS_PER_BOARD:
                page = http.get_json(
                    f"{self.API}/{board}/postings",
                    params={"country": country.lower(), "limit": 100, "offset": offset},
                )
                items = page.get("content", [])
                for item in items:
                    if not query.is_relevant(item.get("name", "")):
                        continue
                    if count >= self.MAX_DETAILS_PER_BOARD:
                        break
                    # Le détail (texte de l'annonce) nécessite un appel par offre.
                    detail = http.get_json(f"{self.API}/{board}/postings/{item['id']}")
                    count += 1
                    yield self._map(board, detail)
                offset += 100
                if offset >= page.get("totalFound", 0) or not items:
                    break

    def _map(self, board: str, item: dict) -> RawJob:
        location = item.get("location") or {}
        sections = (item.get("jobAd") or {}).get("sections") or {}
        description = "\n\n".join(
            f"<h3>{section.get('title', '')}</h3>{section.get('text', '')}"
            for name in ("jobDescription", "qualifications", "additionalInformation")
            if (section := sections.get(name)) and section.get("text")
        )
        employment = item.get("typeOfEmployment") or {}
        return RawJob(
            source=self.key,
            external_id=f"{board}:{item['id']}",
            title=item.get("name", "").strip(),
            url=item.get("postingUrl") or f"https://jobs.smartrecruiters.com/{board}/{item['id']}",
            apply_url=item.get("applyUrl"),
            company=(item.get("company") or {}).get("name") or board,
            country=(location.get("country") or "").upper() or None,
            city=location.get("city"),
            work_mode="remote" if location.get("remote") else "hybrid" if location.get("hybrid") else None,
            contract_raw=" ".join(filter(None, [employment.get("id"), employment.get("label")])) or None,
            experience_raw=(item.get("experienceLevel") or {}).get("label"),
            description=description or None,
            published_at=_parse_date(item.get("releasedDate")),
            extra={
                "board": board,
                "ats_job_id": item["id"],
                "department": (item.get("department") or {}).get("label"),
            },
        )


class RecruiteeConnector(BoardConnector):
    key = "recruitee"
    label = "Recruitee"
    homepage = "https://docs.recruitee.com/reference/offers"
    description = "Pages carrières hébergées par Recruitee (Careers Site API publique)."

    def fetch_board(self, board: str, query: SearchQuery, http: HttpClient) -> Iterator[RawJob]:
        data = http.get_json(f"https://{board}.recruitee.com/api/offers/")
        for item in data.get("offers", []):
            if not query.is_relevant(item.get("title", "")):
                continue
            salary = item.get("salary") or {}
            period = {"year": "year", "month": "month", "hour": "hour"}.get(str(salary.get("period") or ""))
            published = (item.get("published_at") or "").replace(" UTC", "+00:00").replace(" ", "T", 1)
            yield RawJob(
                source=self.key,
                external_id=f"{board}:{item['id']}",
                title=item.get("title", "").strip(),
                url=item.get("careers_url", ""),
                apply_url=item.get("careers_apply_url"),
                company=item.get("company_name") or board,
                country=item.get("country_code"),
                city=item.get("city") or item.get("location"),
                work_mode="remote" if item.get("remote") else "hybrid" if item.get("hybrid") else None,
                contract_raw=(item.get("employment_type_code") or "").replace("_", " ") or None,
                salary_min=_number(salary.get("min")) if period else None,
                salary_max=_number(salary.get("max")) if period else None,
                salary_currency=salary.get("currency") if period else None,
                salary_period=period,
                experience_raw=(item.get("experience_code") or "").replace("_", " ") or None,
                description="\n\n".join(filter(None, [item.get("description"), item.get("requirements")])),
                published_at=_parse_date(published),
                extra={"board": board, "ats_job_id": item["id"]},
            )


def _number(value: object) -> float | None:
    try:
        return float(value) if value not in (None, "") else None  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
