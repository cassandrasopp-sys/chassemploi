"""Collecte multi-sources : exécution des connecteurs, normalisation, upsert, déduplication.

La collecte est idempotente : relancer après une interruption ne crée aucun
doublon (clé unique source + identifiant externe) et reprend là où elle peut.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.connectors.base import Connector, ConnectorError, HttpClient, RawJob, SearchQuery
from app.connectors.registry import build_connectors
from app.core.config import Settings, get_settings
from app.core.time import utcnow
from app.models import Job, SearchCriteria, SourceRun, TaskRun
from app.services import normalization as norm
from app.services.public_data import eur_rate

logger = logging.getLogger(__name__)

# Villes fréquentes des pays ciblés, pour les sources qui n'indiquent que la ville.
_CITY_COUNTRY = {
    "FR": "paris lyon marseille toulouse lille nantes bordeaux strasbourg rennes montpellier nice grenoble "
    "aix-en-provence toulon sophia-antipolis la defense levallois-perret courbevoie nanterre puteaux "
    "boulogne-billancourt issy-les-moulineaux saint-denis massy velizy rouen reims dijon angers tours "
    "clermont-ferrand orleans metz nancy brest",
    "BE": "bruxelles brussels brussel anvers antwerpen antwerp gand gent liege charleroi namur louvain leuven "
    "mons louvain-la-neuve wavre zaventem diegem mechelen",
    "LU": "luxembourg esch-sur-alzette kirchberg bertrange leudelange strassen capellen munsbach",
    "CH": "geneve geneva lausanne zurich berne bern bale basel neuchatel fribourg nyon morges sion",
}
_CITY_LOOKUP = {city: country for country, cities in _CITY_COUNTRY.items() for city in cities.split()}

_LANGUAGE_NAMES = {
    "francais": "fr", "french": "fr", "anglais": "en", "english": "en", "neerlandais": "nl", "dutch": "nl",
    "allemand": "de", "german": "de", "luxembourgeois": "lb", "italien": "it", "espagnol": "es",
}  # fmt: skip

# Termes distinctifs toujours acceptés par le pré-filtre d'intitulés des tableaux d'entreprise.
_RELEVANT_TERMS = (
    "data bi analyst analyste developpeu developer projet project pmo amoa moa iot digital power "
    "fonctionnel functional business intelligence logiciel software sharepoint transformation coordinat "
    "product owner scrum si it"
)
# Mots trop génériques pour qualifier un métier : « consultant » ou « ingénieur » seuls
# laisseraient passer la quasi-totalité des offres d'une société de conseil.
_NON_DISTINCTIVE = {
    "ingenieur", "ingenieure", "engineer", "consultant", "consultante", "chef", "cheffe", "junior", "senior",
    "des", "les", "and", "the", "solutions", "etudes", "developpement", "developpeuse",
}  # fmt: skip


@dataclass
class IngestOutcome:
    status: str  # created | updated | unchanged | filtered | invalid
    job: Job | None = None


def build_query(criteria: SearchCriteria) -> SearchQuery:
    countries = [c["code"] for c in criteria.countries if c.get("code")]
    terms = set(_RELEVANT_TERMS.split())
    for phrase in [*criteria.target_roles, *criteria.search_keywords]:
        terms.update(t for t in re.findall(r"[a-z0-9]+", norm.fold(phrase)) if len(t) >= 3)
    terms -= _NON_DISTINCTIVE
    # Sigles courts (SI, BI, IT, IoT…) : mot entier ; termes longs : début de mot (« analyst » ⇒ « analyste »).
    alternatives = [re.escape(t) + (r"\b" if len(t) <= 3 else "") for t in sorted(terms)]
    pattern = re.compile(r"\b(?:" + "|".join(alternatives) + ")")
    return SearchQuery(
        keywords=list(criteria.search_keywords),
        countries=countries,
        boards={k: list(v) for k, v in (criteria.ats_boards or {}).items()},
        relevance_pattern=pattern,
    )


def _resolve_location(raw: RawJob) -> tuple[str | None, str | None]:
    """(pays ISO-2, ville) à partir des indices fournis par la source."""
    city = raw.city.strip() if raw.city else None
    country = norm.normalize_country(raw.country)
    candidates = [city, raw.extra.get("location_raw"), *(raw.extra.get("location_hints") or [])]
    if not country:
        country = next((c for text in candidates if (c := norm.normalize_country(text))), None)
    if not country:
        for text in candidates:
            for token in re.split(r"[,/|;()]", norm.fold(text)):
                key = token.strip().replace(" ", "-")
                if key in _CITY_LOOKUP:
                    country = _CITY_LOOKUP[key]
                    break
            if country:
                break
    if city and "," in city:
        city = city.split(",")[0].strip()
    return country, city or None


def _normalize_languages(raw: RawJob, text: str) -> list[dict]:
    if raw.languages:
        normalized = []
        for item in raw.languages:
            code = _LANGUAGE_NAMES.get(norm.fold(str(item.get("language"))).split(" ")[0])
            if code:
                normalized.append({**item, "language": code})
        if normalized:
            return normalized
    return norm.extract_languages(text)


def ingest(
    db: Session, raw: RawJob, *, countries: set[str], strict_country: bool, now: datetime
) -> IngestOutcome:
    """Normalise une offre brute et l'insère ou la met à jour."""
    title = " ".join((raw.title or "").split())
    if not title or not raw.url.startswith(("http://", "https://")) or not raw.external_id:
        return IngestOutcome("invalid")

    country, city = _resolve_location(raw)
    if (country and country not in countries) or (country is None and strict_country):
        return IngestOutcome("filtered")

    description = norm.html_to_text(raw.description) or None
    full_text = f"{title}\n{description or ''}"
    extra = {k: v for k, v in raw.extra.items() if v not in (None, [], {})}

    contract = norm.normalize_contract(raw.contract_raw)
    # Déduction prudente depuis le texte : uniquement des mentions non ambiguës.
    if (
        contract is None
        and description
        and (
            match := re.search(
                r"\b(CDI|CDD)\b|\b(stage|alternance|apprentissage|internship)\b", full_text, re.IGNORECASE
            )
        )
    ):
        contract = norm.normalize_contract(match.group(0))
        extra["contract_inferred"] = True

    exp_min, exp_max, exp_raw = raw.experience_min_years, raw.experience_max_years, raw.experience_raw
    if exp_min is None and exp_max is None:
        exp_min, exp_max, evidence = norm.extract_experience(raw.experience_raw or "")
        if exp_min is None and exp_max is None:
            exp_min, exp_max, evidence = norm.extract_experience(description)
            # Une mention « première expérience » dans le texte ne fait pas d'un poste classé
            # senior par la source un poste débutant : dans le doute, l'expérience reste inconnue.
            if exp_min == 0 and "senior" in norm.fold(raw.experience_raw):
                exp_min = exp_max = evidence = None
        exp_raw = exp_raw or evidence

    salary_min, salary_max = raw.salary_min, raw.salary_max
    currency, period = raw.salary_currency, raw.salary_period
    factor: float | None = None
    if salary_min is None and raw.salary_raw and (parsed := norm.parse_salary(raw.salary_raw)):
        salary_min, salary_max = parsed["min"], parsed["max"]  # type: ignore[assignment]
        currency = currency or parsed["currency"] or ("EUR" if country in {"FR", "BE", "LU"} else None)  # type: ignore[assignment]
        period, factor = parsed["period"], parsed["annual_factor"]  # type: ignore[assignment]
    annual_min = annual_max = None
    if salary_min and period:
        factor = factor or norm.ANNUAL_FACTORS.get(period)
        rate = eur_rate(db, currency)
        if factor and rate:
            annual_min = round(salary_min * factor * rate)
            annual_max = round(salary_max * factor * rate) if salary_max else None
            if period in ("day", "hour"):
                # Annualisation conventionnelle (218 jours / 1 607 heures) : valeur indicative.
                extra["salary_annualized_estimate"] = True

    if text_language := norm.detect_text_language(description):
        extra["text_language"] = text_language
    skills = norm.extract_skills(full_text + "\n" + " ".join(extra.get("source_skills", [])))

    values = {
        "title": title[:400],
        "company": (raw.company or "").strip()[:300] or None,
        "country": country,
        "city": (city or "")[:200] or None,
        "work_mode": raw.work_mode or norm.detect_work_mode(full_text),
        "contract_type": contract,
        "contract_raw": (raw.contract_raw or "")[:200] or None,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": (str(currency)[:3].upper() if currency and salary_min else None),
        "salary_period": period if salary_min else None,
        "salary_raw": (raw.salary_raw or "")[:300] or None,
        "salary_annual_eur_min": annual_min,
        "salary_annual_eur_max": annual_max,
        "experience_min_years": exp_min,
        "experience_max_years": exp_max,
        "experience_raw": (exp_raw or "")[:300] or None,
        "languages": _normalize_languages(raw, description or ""),
        "skills": skills,
        "description": description,
        "url": raw.url[:1000],
        "apply_url": (raw.apply_url or "")[:1000] or None,
        "extra": extra,
        "published_at": raw.published_at,
    }
    content_hash = norm.sha(
        title, values["company"], city, contract, description, raw.salary_raw, salary_min, salary_max, exp_min
    )

    job = db.scalar(select(Job).where(Job.source == raw.source, Job.external_id == raw.external_id))
    if job is None:
        job = Job(source=raw.source, external_id=raw.external_id[:200], content_hash=content_hash,
                  fingerprint=norm.fingerprint(title, raw.company, city), collected_at=now, last_seen_at=now,
                  **values)  # fmt: skip
        db.add(job)
        db.flush()
        _link_duplicate(db, job)
        return IngestOutcome("created", job)

    job.last_seen_at = now
    if job.status == "expired":
        job.status = "active"  # l'offre est réapparue dans la source
    if job.content_hash == content_hash:
        return IngestOutcome("unchanged", job)
    for key, value in values.items():
        setattr(job, key, value)
    job.content_hash = content_hash
    job.fingerprint = norm.fingerprint(title, raw.company, city)
    return IngestOutcome("updated", job)


def _link_duplicate(db: Session, job: Job) -> None:
    """Rattache l'offre à son original si la même annonce existe déjà via une autre source."""
    original = db.scalar(
        select(Job)
        .where(Job.fingerprint == job.fingerprint, Job.id != job.id, Job.duplicate_of_id.is_(None))
        .order_by(Job.collected_at, Job.id)
    )
    if original is not None:
        job.duplicate_of_id = original.id


def run_connector(
    db: Session, connector: Connector, query: SearchQuery, task_run: TaskRun, settings: Settings,
    transport: httpx.BaseTransport | None = None,
) -> SourceRun:  # fmt: skip
    """Exécute un connecteur et enregistre son historique. Ne lève jamais : l'erreur est tracée."""
    started = time.monotonic()
    now = utcnow()
    # Compteurs initialisés explicitement : les valeurs par défaut SQL ne s'appliquent qu'à l'insertion.
    record = SourceRun(
        task_run_id=task_run.id, source=connector.key, status="success",
        fetched=0, created=0, updated=0, unchanged=0, filtered_out=0, duplicates=0,
    )  # fmt: skip
    available, reason = connector.availability(query)
    if not available:
        record.status, record.message = "skipped", reason
        db.add(record)
        db.commit()
        return record

    http = HttpClient(settings, transport=transport)
    if transport is not None:
        http._min_interval, http.backoff_factor = 0, 0
    countries = set(query.countries)
    last_commit = time.monotonic()
    try:
        for raw in connector.fetch(query, http):
            record.fetched += 1
            outcome = ingest(db, raw, countries=countries, strict_country=connector.strict_country, now=now)
            if outcome.status == "created":
                record.created += 1
                if outcome.job is not None and outcome.job.duplicate_of_id:
                    record.duplicates += 1
            elif outcome.status == "updated":
                record.updated += 1
            elif outcome.status == "unchanged":
                record.unchanged += 1
            else:
                record.filtered_out += 1
            if record.fetched % 20 == 0 or time.monotonic() - last_commit > 1.5:
                # Commits fréquents : une interruption ne perd que le lot en cours, et la
                # transaction d'écriture reste courte (sous SQLite, elle bloque les autres écritures).
                task_run.heartbeat_at = utcnow()
                db.commit()
                last_commit = time.monotonic()
            if record.fetched >= query.max_per_source * 3:
                break
        failed = getattr(connector, "failed_boards", [])
        if failed:
            record.message = "Tableaux inaccessibles : " + ", ".join(failed)
        # Offres disparues de la source : expirées après 3 jours d'absence (une offre peut
        # sortir temporairement des résultats paginés sans avoir été retirée).
        db.execute(
            update(Job)
            .where(
                Job.source == connector.key,
                Job.status == "active",
                Job.last_seen_at < now - timedelta(days=3),
            )
            .values(status="expired")
        )
    except ConnectorError as exc:
        record.status, record.message = "error", str(exc)[:500]
    except Exception as exc:  # noqa: BLE001 — un connecteur défaillant ne doit pas arrêter la collecte
        logger.exception("Connecteur %s : erreur inattendue", connector.key)
        record.status, record.message = "error", f"Erreur inattendue : {type(exc).__name__}"
    finally:
        http.close()
    record.duration_ms = int((time.monotonic() - started) * 1000)
    db.add(record)
    db.commit()
    return record


def collect(
    db: Session, criteria: SearchCriteria, task_run: TaskRun, only: list[str] | None = None
) -> list[SourceRun]:
    settings = get_settings()
    query = build_query(criteria)
    runs: list[SourceRun] = []
    for key, connector in build_connectors(settings).items():
        if only is not None and key not in only:
            continue
        if not (criteria.enabled_sources or {}).get(key, False):
            continue
        task_run.step = f"Collecte — {connector.label}"
        db.commit()
        runs.append(run_connector(db, connector, query, task_run, settings))
    return runs
