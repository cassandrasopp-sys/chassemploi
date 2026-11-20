"""Filtres impératifs puis score de compatibilité explicable (0–100).

1. Les contraintes impératives (pays, contrat, métiers exclus, expérience
   minimale explicite) sont appliquées AVANT tout calcul : une offre écartée
   n'est pas « mal notée », elle est inéligible, avec le motif.
2. Le score heuristique est déterministe et reproductible ; il sert de base et
   de pré-filtre économique avant l'analyse sémantique par Claude.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import Job, JobMatch, Profile, SearchCriteria
from app.services import normalization as norm
from app.services.defaults import DEFAULT_WEIGHTS

SCORING_VERSION = "h3"

CONTRACT_LABELS = {
    "cdi": "CDI", "cdd": "CDD", "interim": "Intérim", "internship": "Stage",
    "apprenticeship": "Alternance", "freelance": "Freelance",
}  # fmt: skip
DIMENSION_LABELS = {
    "skills": "Compétences techniques",
    "experience": "Expérience",
    "role": "Métier et missions",
    "languages": "Langues",
    "contract_location": "Contrat et localisation",
    "salary": "Salaire",
}
LANGUAGE_LABELS = {"fr": "français", "en": "anglais", "nl": "néerlandais", "de": "allemand",
                   "lb": "luxembourgeois", "it": "italien", "es": "espagnol"}  # fmt: skip
_PROFILE_LANGUAGE_CODES = {"francais": "fr", "anglais": "en", "neerlandais": "nl", "allemand": "de",
                           "luxembourgeois": "lb", "italien": "it", "espagnol": "es", "english": "en",
                           "french": "fr", "dutch": "nl", "german": "de"}  # fmt: skip

# Équivalences FR/EN et formes féminines, pour comparer intitulés et métiers visés.
_TOKEN_ALIASES = {
    "ingenieure": "ingenieur", "engineer": "ingenieur", "developpeuse": "developpeur", "developer": "developpeur",
    "consultante": "consultant", "cheffe": "chef", "fonctionnelle": "fonctionnel", "functional": "fonctionnel",
    "analyst": "analyste", "project": "projet", "projets": "projet", "software": "logiciel",
    "coordinator": "coordinateur", "coordinatrice": "coordinateur", "manager": "chef", "digitale": "digital",
    "numerique": "digital", "digitalisation": "digital", "informatique": "it", "solutions": "solution",
    "etude": "etudes", "development": "developpement", "bi": "bi", "decisionnel": "bi",
}  # fmt: skip
_ROLE_STOPWORDS = {"de", "des", "du", "et", "en", "la", "le", "les", "a", "h", "f", "x", "m", "w", "d", "and",
                   "of", "junior", "confirme", "senior", "stage", "cdi", "cdd"}  # fmt: skip
_SENIOR = re.compile(
    r"\b(senior|lead|principal|head of|directeur|directrice|director|expert|staff|manager)\b"
)
_JUNIOR = re.compile(r"\b(junior|debutant|jeune diplome|graduate|entry)\b")


@dataclass
class Dimension:
    score: int
    details: list[str] = field(default_factory=list)


@dataclass
class MatchResult:
    eligible: bool
    exclusion_reasons: list[str]
    score: int
    breakdown: dict[str, Any]


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9#+]+", norm.fold(text))
    return {_TOKEN_ALIASES.get(w, w) for w in words if w not in _ROLE_STOPWORDS and len(w) > 1}


def _country_rule(criteria: SearchCriteria, code: str | None) -> dict[str, Any] | None:
    return next((c for c in criteria.countries if c.get("code") == code), None)


def hard_filters(job: Job, criteria: SearchCriteria) -> list[str]:
    """Motifs d'inéligibilité. Une information absente n'exclut jamais : elle est signalée dans le score."""
    reasons: list[str] = []
    rule = _country_rule(criteria, job.country)
    if job.country and rule is None:
        reasons.append(f"Pays hors périmètre ({job.country}).")
    if rule and job.contract_type and job.contract_type not in (rule.get("contracts") or []):
        accepted = ", ".join(CONTRACT_LABELS.get(c, c) for c in rule.get("contracts") or [])
        reasons.append(
            f"Contrat {CONTRACT_LABELS.get(job.contract_type, job.contract_type)} non accepté pour "
            f"{rule.get('label', job.country)} (accepté : {accepted})."
        )
    folded_title = norm.fold(job.title)
    for keyword in criteria.excluded_keywords or []:
        if (term := norm.fold(keyword).strip()) and re.search(rf"\b{re.escape(term)}", folded_title):
            reasons.append(f"Métier exclu : l'intitulé contient « {keyword} ».")
            break
    if job.experience_min_years is not None and job.experience_min_years > criteria.experience_max_years:
        reasons.append(
            f"Expérience minimale explicite de {job.experience_min_years} ans "
            f"(plafond fixé à {criteria.experience_max_years} ans)."
        )
    return reasons


def all_profile_skills(profile: Profile) -> list[str]:
    """Compétences du profil : liste principale plus celles saisies dans les catégories du CV."""
    grouped = [item for group in profile.skill_groups or [] for item in group.get("items", [])]
    return list(dict.fromkeys([*(profile.skills or []), *grouped]))


def _score_skills(job: Job, profile: Profile) -> tuple[Dimension, list[str], list[str]]:
    profile_skills = {norm.canonical_skill(s) for s in all_profile_skills(profile)}
    job_skills = list(job.skills or [])
    if not job_skills:
        return Dimension(50, ["Aucune compétence identifiable dans l'annonce : note neutre."]), [], []
    matched = [s for s in job_skills if s in profile_skills]
    missing = [s for s in job_skills if s not in profile_skills]
    coverage = len(matched) / len(job_skills)
    raw = 20 + 80 * coverage
    # Peu de compétences détectées = signal faible : la note est rapprochée du neutre (50),
    # pour qu'une seule compétence générique commune ne vaille pas 100.
    confidence = min(1.0, len(job_skills) / 3)
    details = [
        f"{len(matched)} compétence(s) sur {len(job_skills)} détectées dans l'annonce figurent au profil."
    ]
    if confidence < 1:
        details.append("Peu de compétences identifiables dans l'annonce : note pondérée avec prudence.")
    return Dimension(round(50 + (raw - 50) * confidence), details), matched, missing


def _score_experience(job: Job, criteria: SearchCriteria) -> Dimension:
    low = job.experience_min_years
    if low is None:
        note = "Expérience non chiffrée dans l'annonce"
        if job.experience_raw:
            note += f" (« {job.experience_raw} »)"
        return Dimension(70, [note + " : aucune exclusion, note prudente."])
    score = max(30, 100 - 14 * low)
    if low == 0:
        return Dimension(100, ["Poste ouvert aux profils débutants."])
    return Dimension(
        score,
        [
            f"{low} an(s) d'expérience minimum demandés (fourchette acceptée : 0–{criteria.experience_max_years} ans)."
        ],
    )


_GENERIC_ROLE_TOKENS = {"chef", "projet", "ingenieur", "consultant", "solution", "etudes"}


def _token_in(token: str, title_tokens: set[str]) -> bool:
    """Correspondance exacte ou par racine (« developpeur » / « developpement »)."""
    return token in title_tokens or (
        len(token) >= 6 and any(len(t) >= 6 and t[:6] == token[:6] for t in title_tokens)
    )


def _score_role(job: Job, criteria: SearchCriteria) -> Dimension:
    title_tokens = _tokens(job.title)
    best_role, best = None, 0.0
    for role in criteria.target_roles or []:
        role_tokens = _tokens(role)
        if not role_tokens:
            continue
        hits = sum(1 for rt in role_tokens if _token_in(rt, title_tokens))
        similarity = hits / len(role_tokens)
        # Sans aucun terme distinctif en commun (« chef de projet » seul, sans « IT »),
        # la proximité reste plafonnée : le métier n'est pas établi.
        distinctive = role_tokens - _GENERIC_ROLE_TOKENS
        if distinctive and not any(_token_in(rt, title_tokens) for rt in distinctive):
            similarity = min(similarity, 0.4)
        if similarity > best:
            best_role, best = role, similarity
    if best == 0:
        dimension = Dimension(15, ["L'intitulé ne correspond à aucun métier visé."])
    else:
        dimension = Dimension(
            round(35 + 65 * best),
            [f"Proche du métier visé « {best_role} » ({round(best * 100)} % des termes)."],
        )
    folded = norm.fold(job.title)
    if _SENIOR.search(folded):
        dimension.score = max(0, dimension.score - 25)
        dimension.details.append("Intitulé de niveau senior ou encadrant.")
    elif _JUNIOR.search(folded):
        dimension.score = min(100, dimension.score + 5)
        dimension.details.append("Poste explicitement junior.")
    return dimension


def _profile_languages(profile: Profile) -> dict[str, int]:
    levels: dict[str, int] = {}
    for item in profile.languages or []:
        code = _PROFILE_LANGUAGE_CODES.get(norm.fold(item.get("name", "")).strip())
        if not code:
            continue
        level = (item.get("level") or "").upper().split("/")[-1].strip()
        levels[code] = (
            len(norm.CEFR_ORDER) if "NATI" in level or "MATER" in level else norm._level_rank(level)
        )
    return levels


def _score_languages(job: Job, profile: Profile) -> tuple[Dimension, list[str]]:
    levels = _profile_languages(profile)
    score, details, risks = 100, [], []
    for requirement in job.languages or []:
        code, level, required = (
            requirement.get("language"),
            requirement.get("level"),
            requirement.get("required", True),
        )
        label = LANGUAGE_LABELS.get(str(code), str(code))
        if not required:
            details.append(f"{label.capitalize()} apprécié mais non obligatoire.")
            continue
        if code not in levels:
            score = min(score, 15)
            risks.append(f"Langue obligatoire non maîtrisée : {label}.")
            continue
        gap = norm._level_rank(level) - levels[code] if level else 0
        if gap >= 2:
            score = min(score, 30)
            risks.append(f"Niveau {level} exigé en {label}, nettement au-dessus du profil.")
        elif gap == 1:
            score = min(score, 55)
            risks.append(f"Niveau {level} exigé en {label}, légèrement au-dessus du profil.")
        else:
            details.append(
                f"{label.capitalize()} demandé{f' ({level})' if level else ''} : compatible avec le profil."
            )
    text_language = (job.extra or {}).get("text_language")
    mentions_french = any(r.get("language") == "fr" for r in job.languages or [])
    if text_language in ("nl", "de"):
        score = min(score, 25)
        risks.append(
            f"Annonce rédigée en {LANGUAGE_LABELS[text_language]} : environnement probablement non francophone."
        )
    elif text_language == "en" and not mentions_french:
        score = min(score, 70)
        risks.append("Annonce rédigée en anglais sans mention du français : langue de travail à vérifier.")
    elif text_language == "fr":
        details.append("Annonce rédigée en français.")
    if not job.languages and not text_language:
        details.append("Aucune exigence linguistique détectée.")
    return Dimension(score, details + risks), risks


def _score_contract_location(job: Job, criteria: SearchCriteria) -> Dimension:
    rule = _country_rule(criteria, job.country)
    details: list[str] = []
    if rule is None:
        score = 55
        details.append("Pays non précisé par la source.")
    else:
        score = 100 if rule.get("priority", 1) == 1 else 80
        details.append(
            f"{rule.get('label', job.country)} : pays {'prioritaire' if score == 100 else 'secondaire'}."
        )
    if job.contract_type is None:
        score -= 20
        details.append("Type de contrat non précisé : à vérifier dans l'annonce.")
    else:
        details.append(f"Contrat {CONTRACT_LABELS.get(job.contract_type, job.contract_type)} accepté.")
    return Dimension(max(score, 0), details)


def _score_salary(job: Job, criteria: SearchCriteria) -> tuple[Dimension, list[str]]:
    """Note le salaire publié au regard du seuil souhaité pour le pays.

    Le minimum publié fait foi : le haut d'une fourchette n'est pas un salaire garanti.
    Seuil respecté → 100 ; fourchette chevauchant le seuil → 70, signalée « à vérifier » ;
    plafond sous le seuil → 35, signalé comme exception ; salaire absent → 50 (neutre).
    """
    from app.services.kpi import classify_salary

    rule = _country_rule(criteria, job.country) or {}
    threshold = rule.get("min_salary_eur")
    low, high = job.salary_annual_eur_min, job.salary_annual_eur_max
    status = classify_salary(low, high, threshold)
    if status == "unknown" or low is None:
        return Dimension(50, ["Salaire non communiqué : note neutre."]), []
    published = _euros(low) if not high or high == low else f"{_euros(low)} à {_euros(high)}"
    if status == "no_threshold":
        return Dimension(75, [f"{published} brut/an publiés (pas de seuil défini pour ce pays)."]), []
    if status == "met":
        return Dimension(
            100, [f"{published} brut/an : le minimum publié atteint le seuil de {_euros(threshold)}."]
        ), []
    if status == "to_verify":
        risk = f"Salaire à vérifier : {published} brut/an, la fourchette chevauche le seuil de {_euros(threshold)}."
        return Dimension(70, [risk]), [risk]
    risk = f"Exception salariale : {published} brut/an, sous le seuil de {_euros(threshold)}."
    return Dimension(35, [risk]), [risk]


def _euros(value: float | None) -> str:
    return f"{value or 0:,.0f} €".replace(",", " ")


def score_job(job: Job, profile: Profile, criteria: SearchCriteria) -> MatchResult:
    reasons = hard_filters(job, criteria)
    skills, matched, missing = _score_skills(job, profile)
    languages, language_risks = _score_languages(job, profile)
    salary, salary_risks = _score_salary(job, criteria)
    dimensions = {
        "skills": skills,
        "experience": _score_experience(job, criteria),
        "role": _score_role(job, criteria),
        "languages": languages,
        "contract_location": _score_contract_location(job, criteria),
        "salary": salary,
    }
    weights = {k: max(0, int((criteria.weights or {}).get(k, DEFAULT_WEIGHTS[k]))) for k in DEFAULT_WEIGHTS}
    total_weight = sum(weights.values()) or 1
    score = round(sum(dimensions[k].score * weights[k] for k in dimensions) / total_weight)

    strengths = []
    if matched:
        strengths.append("Compétences communes : " + ", ".join(matched[:8]) + ".")
    for key in ("role", "experience", "contract_location"):
        if dimensions[key].score >= 80:
            strengths.append(dimensions[key].details[0])
    risks = [*language_risks, *salary_risks]
    if dimensions["experience"].score <= 60 and job.experience_min_years:
        risks.append(f"{job.experience_min_years} ans d'expérience demandés.")
    if _SENIOR.search(norm.fold(job.title)):
        risks.append("Niveau de séniorité de l'intitulé supérieur au profil.")
    if (job.extra or {}).get("description_unavailable"):
        risks.append("Texte de l'annonce non fourni par la source : analyse limitée à l'intitulé.")
    recommendations = []
    if missing:
        recommendations.append(
            "Compétences à travailler ou à nuancer dans la candidature : " + ", ".join(missing[:5]) + "."
        )
    if job.salary_annual_eur_min is None:
        recommendations.append("Demander la fourchette de rémunération dès le premier échange.")
    if job.contract_type is None:
        recommendations.append("Confirmer le type de contrat avant de candidater.")

    breakdown = {
        "method": "heuristic",
        "version": SCORING_VERSION,
        "dimensions": {
            key: {
                "label": DIMENSION_LABELS[key],
                "score": dim.score,
                "weight": weights[key],
                "details": dim.details,
            }
            for key, dim in dimensions.items()
        },
        "matched_skills": matched,
        "missing_skills": missing,
        "strengths": strengths,
        "risks": risks,
        "recommendations": recommendations,
    }
    return MatchResult(not reasons, reasons, 0 if reasons else score, breakdown)


def profile_hash(profile: Profile, criteria: SearchCriteria) -> str:
    return norm.sha(
        sorted(all_profile_skills(profile)), profile.languages, profile.experiences, profile.education,
        criteria.target_roles, criteria.excluded_keywords, criteria.countries, criteria.weights,
        criteria.experience_max_years,
    )  # fmt: skip


def score_all(
    db: Session, user_id: int, profile: Profile, criteria: SearchCriteria, *, force: bool = False
) -> dict[str, int]:
    """(Re)calcule les correspondances. Les offres dont ni le contenu ni le profil n'ont changé sont ignorées."""
    p_hash = profile_hash(profile, criteria)
    existing = {m.job_id: m for m in db.scalars(select(JobMatch).where(JobMatch.user_id == user_id))}
    stats = {"scored": 0, "skipped": 0, "eligible": 0}
    jobs = db.scalars(select(Job).where(Job.duplicate_of_id.is_(None)))
    for job in jobs:
        input_hash = norm.sha(job.content_hash, p_hash, SCORING_VERSION)
        match = existing.get(job.id)
        if match is not None and match.input_hash == input_hash and not force:
            stats["skipped"] += 1
            stats["eligible"] += int(match.eligible)
            continue
        result = score_job(job, profile, criteria)
        if match is None:
            match = JobMatch(user_id=user_id, job_id=job.id)
            db.add(match)
        match.eligible = result.eligible
        match.exclusion_reasons = result.exclusion_reasons
        match.heuristic_score = result.score
        match.breakdown = result.breakdown
        match.input_hash = input_hash
        match.computed_at = utcnow()
        # Le score IA reste affiché tant que son entrée (offre + profil) n'a pas changé.
        ai_still_valid = match.ai_status == "done" and match.ai_input_hash == input_hash
        match.score = (match.ai_score or 0) if ai_still_valid and result.eligible else result.score
        stats["scored"] += 1
        stats["eligible"] += int(result.eligible)
    db.commit()
    return stats
